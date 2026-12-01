
"""Public inference API. One loaded engine per process; thread-safe serialization."""
from pathlib import Path
import hashlib
import json
import threading
import time
from importlib.metadata import version
from . import core
from .factguard_v3_adaptive import MinimalFactGuard
from .feedback_controller import FeedbackController
from .lead_coverage import recover_lead, select_lead_index

_INIT_LOCK=threading.Lock()
_ACTIVE=False

def file_sha(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for block in iter(lambda:f.read(8*1024*1024),b''): h.update(block)
    return h.hexdigest()

def verify_bundle(bundle):
    bundle=Path(bundle).resolve()
    manifest=json.loads((bundle/'manifest.json').read_text(encoding='utf-8'))
    for rel,meta in manifest['files'].items():
        p=(bundle/rel).resolve()
        if not p.is_relative_to(bundle) or not p.is_file():
            raise RuntimeError(f'Missing/invalid artifact: {rel}')
        if p.stat().st_size!=meta['bytes'] or file_sha(p)!=meta['sha256']:
            raise RuntimeError(f'Artifact checksum mismatch: {rel}')
    return manifest

class HybriNewsPipeline:
    def __init__(self, bundle=None, language='en', device='cuda', verify=True,
                 embed_batch=64, gen_batch=8, chunk_size=8):
        global _ACTIVE
        if language!='en': raise ValueError('This bundle supports English only.')
        if device not in ('cuda','cpu'): raise ValueError('device must be cuda or cpu.')
        if min(embed_batch,gen_batch,chunk_size)<1: raise ValueError('Batch sizes must be positive.')
        self.bundle=Path(bundle or Path(__file__).resolve().parents[1]).resolve()
        self.lock=threading.RLock()
        with _INIT_LOCK:
            if _ACTIVE: raise RuntimeError('Only one engine per process; reuse the initialized instance.')
            if verify: verify_bundle(self.bundle)
            cfg=json.loads((self.bundle/'pipeline_config.json').read_text(encoding='utf-8'))
            for pkg,expected in cfg['required_packages'].items():
                # spaCy resource is copied into the bundle, not imported as an installed package.
                if version(pkg)!=expected:
                    raise RuntimeError(f'{pkg}: expected {expected}, got {version(pkg)}')
            self.cfg,self.gtok,self.gmodel,self.model,self.verifier=core.initialize(self.bundle,device)
            _ACTIVE=True
        self.embed_batch=int(embed_batch); self.gen_batch=int(gen_batch); self.chunk_size=int(chunk_size)
        self.device=device
    def _prepare(self,rows):
        ids=core.tok([r['document_text'] for r in rows],add_special_tokens=True,truncation=False,verbose=False)['input_ids']
        core.full_lengths.clear()
        core.full_lengths.update({r['record_id']:len(x) for r,x in zip(rows,ids)})
        long=[r for r in rows if core.full_lengths[r['record_id']]>768]
        # Refuse pathological input instead of silently truncating the full verification source.
        for r in long:
            if len(core.split_sentences(r['document_text']))>1000:
                raise ValueError('More than 1000 sentences; route to manual review.')
        fs,_,_=core.fresh_features(long,self.gtok,self.gmodel,self.embed_batch) if long else ({},0.,0.)
        out={}
        for r in rows:
            rid=r['record_id']
            features=fs.get(rid)
            ctx=core.make_context(r,features)
            lead_policy=self.cfg.get('lead_coverage')
            lead_index=None; lead=None; context_sentences=()
            if lead_policy:
                sentences=features['sentences'] if features is not None else core.split_sentences(r['document_text'])
                lead_index=select_lead_index(core,sentences,lead_policy)
                if lead_index is not None: lead=sentences[lead_index]
                context_sentences=sentences[:lead_policy['context_sentences']]
            ev,ii,ix,fallback,routed=core.evidence_for(ctx,self.cfg['h7'],force_exact=True,preferred_index=lead_index)
            assert 0<len(ii)<=768
            out[rid]={'full_len':ctx['full'],'source_hash':core.text_hash(r['document_text']),'lead':lead,
                      'context_sentences':context_sentences,
                      'variants':{'H7':{'evidence':ev,'input_ids':ii,'selected_indices':ix,
                                      'routed':bool(routed),'fallback':bool(fallback)}}}
        return out
    def _generate(self,rows,prepared):
        order=sorted([r['record_id'] for r in rows],key=lambda rid:len(prepared[rid]['variants']['H7']['input_ids']))
        out={}
        for i in range(0,len(order),self.gen_batch):
            kk=order[i:i+self.gen_batch]
            preds=core.gen_safe([prepared[k]['variants']['H7']['input_ids'] for k in kk],self.model)
            out.update({k:{'generated_summary':p[0]} for k,p in zip(kk,preds)})
        return out
    def summarize_many(self, articles):
        rows=[]
        for i,a in enumerate(articles):
            if isinstance(a,str): rid=str(i); txt=a
            elif isinstance(a,dict): rid=str(a.get('record_id',i)); txt=a['document_text']
            else: raise TypeError('Expected string or dict with document_text.')
            if not isinstance(txt,str) or not txt.strip(): raise ValueError(f'Empty article: {rid}')
            if len(txt)>100000: raise ValueError(f'Article {rid} exceeds 100,000 characters; manual review.')
            rows.append({'record_id':rid,'document_text':core.clean(txt)})
        if len({r['record_id'] for r in rows})!=len(rows): raise ValueError('Duplicate record_id.')
        results=[]
        with self.lock:
            try:
                for start in range(0,len(rows),self.chunk_size):
                    rr=rows[start:start+self.chunk_size]
                    core.sync(); t0=time.perf_counter(); prep=self._prepare(rr); core.sync(); t1=time.perf_counter()
                    peak=core.peak_gib(); pred=self._generate(rr,prep); core.sync(); t2=time.perf_counter(); peak=max(peak,core.peak_gib())
                    for r in rr:
                        rid=r['record_id']; pr=prep[rid]; v=pr['variants']['H7']; source=r['document_text']; raw=pred[rid]['generated_summary']
                        core.reset_peak(); st=time.perf_counter()
                        policy=self.cfg['factguard']; feedback=self.cfg['feedback']
                        local=MinimalFactGuard(core,self.verifier,policy)
                        verify_only=MinimalFactGuard(core,self.verifier,dict(policy,mode='verify_only',allow_recovery=False,adaptive_final=False))
                        vo=verify_only.process(raw,source)
                        b1=local.process(raw,source,v['evidence'],raw_check=vo['raw_verification'])
                        controller=FeedbackController(core,local,lambda ids,route:core.regenerate(ids,route,self.model,feedback),feedback)
                        rec=controller.run(raw,source,v['evidence'],v['input_ids'],b1,{'evidence','generation'}, {})
                        assert rec['feedback_attempts']<=2 and 0<len(rec['selected_input_ids'])<=768
                        assert len({x['route'] for x in rec['feedback_trace'] if x['attempted']})==rec['feedback_attempts']
                        if rec['feedback_accepted']: assert rec['claim_retention']>=1.-1e-9
                        else: assert rec['final_summary']==b1['final_summary']
                        rec=recover_lead(core,controller,verify_only,rec,source,pr['lead'],feedback['max_growth'],
                                         verify_only.supported_atoms(vo['raw_verification']),pr['context_sentences'])
                        core.sync(); dt=time.perf_counter()-st
                        strict=bool(rec['publishable']); display=bool(rec['display_eligible']); notice=bool(rec['display_requires_notice'])
                        assert not strict or (rec['final_verification']['passed'] and rec['quality']['ok'] and rec['within_budget'])
                        assert not display or (rec['quality']['ok'] and rec['within_budget'] and not rec['final_verification']['contradicted_count'] and not rec['high_risk_unverified'])
                        assert not notice or (display and not strict)
                        status=rec['publication_status']; public_status='VERIFIED' if strict else 'USABLE_WITH_CAUTION' if display else 'REVIEW_REQUIRED'
                        # Preserve NB12 candidate for audit; do not expose review-only text as publishable final.
                        candidate=rec['final_summary']; public=candidate if display else ''
                        results.append(dict(record_id=rid,source_hash=pr['source_hash'],evidence=v['evidence'],selected_indices=v['selected_indices'],
                            input_tokens=len(v['input_ids']),full_tokens=pr['full_len'],routed=v['routed'],extractor_fallback=v['fallback'],
                            selected_evidence=rec['selected_evidence'],selected_input_ids=rec['selected_input_ids'],selected_input_tokens=len(rec['selected_input_ids']),
                            raw_summary=raw,candidate_summary=candidate,final_summary=public,action=rec['action'],verification_status=public_status,
                            publication_status=status,internal_gate_pass=strict,publishable=strict,display_eligible=display,display_requires_notice=notice,review_required=rec['review_required'],
                            notice='Not fully verified against the supplied article; manual review recommended.' if notice else '',
                            high_risk_unverified=rec['high_risk_unverified'],low_risk_unverified=rec['low_risk_unverified'],
                            unresolved_risks=rec['unresolved_risks'],claims=rec['final_verification']['claims'],raw_verification=vo['raw_verification'],
                            final_verification=rec['final_verification'],raw_quality=core.fg_quality(raw),final_quality=rec['quality'],within_budget=rec['within_budget'],
                            edits=rec['edits'],claim_retention=rec['claim_retention'],feedback_trace=rec['feedback_trace'],feedback_attempts=rec['feedback_attempts'],feedback_accepted=rec['feedback_accepted'],
                            output_tokens=core.fg_token_len(candidate),model_version=self.cfg['model_version'],device=core.GPU_KEY,
                            deployment_approved=False,timing_s_per_article={'extract':(t1-t0)/len(rr),'generate':(t2-t1)/len(rr),'verify':dt,'total':(t2-t0)/len(rr)+dt},
                            peak_allocated_gib=max(peak,core.peak_gib())))
            finally:
                core.full_lengths.clear()
        return results
    def summarize(self, article_text):
        return self.summarize_many([article_text])[0]
