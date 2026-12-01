
"""H7 and generation: Notebook 10 offline adapters; verification: Notebook 12 V3 Adaptive.
Single immutable runtime per process; use pipeline.HybriNewsPipeline.
No corpus, training, references, metrics or network calls at inference.
"""
import re, json, math, time, gc, hashlib, unicodedata
from pathlib import Path
from collections import Counter
import numpy as np
import torch
import spacy
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS
from transformers import AutoTokenizer, AutoModel, AutoModelForSeq2SeqLM, AutoModelForSequenceClassification
def clean(s): return re.sub(r'\s+',' ',str(s)).strip()
def text_hash(s): return hashlib.sha256(clean(unicodedata.normalize('NFC',s)).casefold().encode()).hexdigest()
def sync():
    if DEVICE=='cuda': torch.cuda.synchronize()
def cleanup():
    gc.collect()
    if DEVICE=='cuda': torch.cuda.empty_cache()
WORD_RE=re.compile(r"[a-z]+(?:'[a-z]+)?|\d+(?:[.,]\d+)*",re.I)
KEYS=['semantic','position','bm25']
ENTITY_LABELS={'PERSON','ORG','GPE','LOC','FAC','NORP'}
DATE_LABELS={'DATE','TIME'}
METHOD_VAR={'E2-70K':'H7'}
LENGTH_BUCKETING=True
OOM_RECOVERY=True
full_lengths={}



def reset_peak():
    if DEVICE=='cuda': torch.cuda.reset_peak_memory_stats()
def peak_gib():
    return torch.cuda.max_memory_allocated()/2**30 if DEVICE=='cuda' else 0.
def initialize(bundle, device):
    global MODEL_ROOT, DEVICE, AMP_DTYPE, BF16, GPU_KEY, tok, idf, segmenter, ner, fg_parser
    global EMBED_MAX_TOKENS,PYRAMID_ALPHA,PYRAMID_FLOOR,BM25_K1,BM25_B,BM25_QUERY_TOP_K,GEN_KWARGS
    global FG_TOP_K,FG_NLI_BATCH,FG_MAX_TOKENS,FG_EXPAND_K,FG_EXPAND_RADIUS
    c=json.loads((Path(bundle)/'pipeline_config.json').read_text(encoding='utf-8'))
    h=c['extractor']; f=c['verification_runtime']; MODEL_ROOT=Path(bundle)/'models'/'EN'
    DEVICE=device; BF16=device=='cuda'; AMP_DTYPE=torch.bfloat16 if BF16 else torch.float32
    if BF16 and (not torch.cuda.is_available() or not torch.cuda.is_bf16_supported()):
        raise RuntimeError('GPU BF16 required (L4/A100 or compatible). CPU is unvalidated FP32 only.')
    GPU_KEY=torch.cuda.get_device_name(0) if BF16 else 'CPU-FP32'
    if BF16:
        torch.backends.cuda.matmul.allow_tf32=True; torch.backends.cudnn.allow_tf32=True
    EMBED_MAX_TOKENS=h['embed_max']; PYRAMID_ALPHA=h['pyramid_alpha']; PYRAMID_FLOOR=h['pyramid_floor']
    BM25_K1=h['k1']; BM25_B=h['b']; BM25_QUERY_TOP_K=h['query_k']; GEN_KWARGS=c['generation']
    FG_TOP_K=f['top_k']; FG_NLI_BATCH=f['nli_batch']; FG_MAX_TOKENS=f['max_tokens']; FG_EXPAND_K=f['expand_k']; FG_EXPAND_RADIUS=f['expand_radius']
    segmenter=spacy.blank('en'); segmenter.add_pipe('sentencizer'); segmenter.max_length=5_000_000
    spacy_path=str(MODEL_ROOT/'spacy')
    ner=spacy.load(spacy_path,exclude=['tagger','parser','attribute_ruler','lemmatizer']); ner.max_length=5_000_000
    fg_parser=spacy.load(spacy_path,exclude=['ner'])
    idf=json.loads((MODEL_ROOT/'extractor'/'idf.json').read_text(encoding='utf-8'))
    tok=AutoTokenizer.from_pretrained(str(MODEL_ROOT/'summarizer'),local_files_only=True,trust_remote_code=False)
    tok.padding_side='right'; tok.truncation_side='right'; assert tok.is_fast
    gtok=AutoTokenizer.from_pretrained(str(MODEL_ROOT/'extractor'),local_files_only=True,trust_remote_code=False)
    gmodel=AutoModel.from_pretrained(str(MODEL_ROOT/'extractor'),local_files_only=True,trust_remote_code=False,dtype=AMP_DTYPE).to(DEVICE).eval()
    assert gmodel.config.hidden_size==768
    model=AutoModelForSeq2SeqLM.from_pretrained(str(MODEL_ROOT/'summarizer'),local_files_only=True,trust_remote_code=False,dtype=torch.float32).to(DEVICE).eval()
    assert model.config.model_type=='bart' and model.config.max_position_embeddings>=1024
    gmodel.requires_grad_(False); model.requires_grad_(False)
    verifier=FGVerifier(); verifier.model.requires_grad_(False)
    return c,gtok,gmodel,model,verifier

def words(text): return [w for w in WORD_RE.findall(text.casefold()) if w not in ENGLISH_STOP_WORDS]

def split_sentences(text):
    text=clean(text)
    sentences=[]; last_end=0
    for span in segmenter(text).sents:
        part=span.text.strip()
        if not part: continue
        if sentences and not text[last_end:span.start_char].isspace():
            sentences[-1]+=part
        else: sentences.append(part)
        last_end=span.end_char
    assert sentences and clean(' '.join(sentences))==text, 'Tách câu làm mất nội dung'
    return sentences

def bm25_scores(sentences):
    tokens=[words(s) for s in sentences]; tf=Counter(w for ts in tokens for w in ts)
    query=sorted((w for w in tf if w in idf),key=lambda w:(-tf[w]*idf[w],w))[:BM25_QUERY_TOP_K]
    avg=max(float(np.mean([len(t) for t in tokens])),1e-9)
    scores=[]
    for ts in tokens:
        counts=Counter(ts); norm=BM25_K1*(1-BM25_B+BM25_B*len(ts)/avg)
        scores.append(sum(idf[w]*counts[w]*(BM25_K1+1)/(counts[w]+norm) for w in query if counts[w]))
    return np.array(scores,dtype=np.float32),query

def scale(x):
    x=np.asarray(x,dtype=np.float32)
    span=float(x.max()-x.min())
    return (x-x.min())/span if span>1e-8 else np.full_like(x,.5)

def position_scores(n): return PYRAMID_FLOOR+(1-PYRAMID_FLOOR)*np.exp(-PYRAMID_ALPHA*np.arange(n)/max(n-1,1))

def encode(text): return tok.encode(text,add_special_tokens=True,verbose=False)

def direct_ids(text,budget): return tok.encode(text,add_special_tokens=True,truncation=True,max_length=budget,verbose=False)

def make_context(row,feat):
    article=clean(row['document_text']); n=full_lengths[row['record_id']]
    ctx={'article':article,'full':n,'f':feat,'memo':{}}
    if feat is not None:
        s=feat['sentences']; enc=tok(s+[' '+x for x in s],add_special_tokens=False,verbose=False)['input_ids']
        m=len(s); ctx['initial']=np.array([len(x) for x in enc[:m]],dtype=int); ctx['space']=np.array([len(x) for x in enc[m:]],dtype=int)
        ctx['special']=tok.num_special_tokens_to_add(pair=False)
        ctx['fast']=(ctx['special']+ctx['initial'][0]+sum(ctx['space'][1:])==n)
        ctx['matrix']=np.asarray([feat[k] for k in KEYS],dtype=np.float64)
        ctx['sim']=np.maximum(0.,np.asarray(feat['similarity'],dtype=np.float64))
        assert np.isfinite(ctx['matrix']).all() and np.isfinite(ctx['sim']).all()
    return ctx

def select_evidence_indices(ctx,c,force_exact=False,preferred_index=None):
    assert ctx['f'] is not None
    s=ctx['f']['sentences']; n=len(s); budget=c['budget']
    scores=np.asarray(c['weights'])@ctx['matrix']; selected=[]; active=np.ones(n,bool); redundancy=np.zeros(n)
    def measure(ix):
        if not force_exact and ctx['fast']:
            return int(ctx['special']+ctx['initial'][ix[0]]+ctx['space'][ix[1:]].sum())
        key=tuple(ix)
        if key not in ctx['memo']: ctx['memo'][key]=len(encode(' '.join(s[i] for i in ix)))
        return ctx['memo'][key]
    if preferred_index is not None and measure([preferred_index])<=budget:
        selected=[preferred_index]
        active[preferred_index]=False
        if c['family']=='H8': redundancy=ctx['sim'][preferred_index].copy()
    while active.any():
        priority=scores if c['family']=='H7' or not selected else c['mmr_lambda']*scores-(1-c['mmr_lambda'])*redundancy
        i=int(np.argmax(np.where(active,priority,-np.inf))); active[i]=False
        ix=sorted(selected+[i])
        if measure(ix)<=budget:
            selected=ix
            if c['family']=='H8': redundancy=np.maximum(redundancy,ctx['sim'][i])
    if selected and not force_exact and ctx['fast'] and len(encode(' '.join(s[i] for i in selected)))!=measure(selected):
        return select_evidence_indices(ctx,c,True,preferred_index)
    return selected

def evidence_for(ctx,c,force_exact=False,preferred_index=None):
    budget=c['budget']; article=ctx['article']; full=ctx['full']
    if full<=budget: return article,encode(article),[],False,False
    if c['family']=='H0':
        ids=direct_ids(article,budget); return tok.decode(ids,skip_special_tokens=True,clean_up_tokenization_spaces=False),ids,[],False,False
    selected=select_evidence_indices(ctx,c,force_exact,preferred_index)
    if not selected:
        ids=direct_ids(article,budget); return tok.decode(ids,skip_special_tokens=True,clean_up_tokenization_spaces=False),ids,[],True,True
    ev=' '.join(ctx['f']['sentences'][i] for i in selected); ids=encode(ev)
    assert 0<len(ids)<=budget
    return ev,ids,selected,False,True

def embed_once(texts,gtok,gmodel):
    inputs=gtok(texts,padding=True,truncation=True,max_length=EMBED_MAX_TOKENS,return_tensors='pt')
    inputs={k:v.to(DEVICE) for k,v in inputs.items()}
    with torch.inference_mode():
        h=gmodel(**inputs).last_hidden_state[:,0].float()
        h=torch.nn.functional.normalize(h,p=2,dim=1)
    return h.cpu().numpy()

def embed_safe(texts,gtok,gmodel):
    try: return embed_once(texts,gtok,gmodel)
    except torch.cuda.OutOfMemoryError:
        if not OOM_RECOVERY or len(texts)==1: raise
    cleanup(); mid=len(texts)//2
    return np.concatenate([embed_safe(texts[:mid],gtok,gmodel),embed_safe(texts[mid:],gtok,gmodel)])

def fresh_features(rows,gtok,gmodel,batch_size):
    # Caller filters short articles; all sentences share batches across articles.
    if not rows: return {},0.,0.
    sync(); reset_peak(); t0=time.perf_counter()
    partial=[]; texts=[]
    for row in rows:
        t=time.perf_counter(); s=split_sentences(row['document_text']); split_s=time.perf_counter()-t
        t=time.perf_counter(); pos=position_scores(len(s)); pos_s=time.perf_counter()-t
        t=time.perf_counter(); raw_b,q=bm25_scores(s); bm_s=time.perf_counter()-t
        partial.append((row,s,pos,raw_b,q,split_s,pos_s,bm_s,len(texts))); texts.extend(s)
    lens=[len(x) for x in gtok(texts,add_special_tokens=True,truncation=False,verbose=False)['input_ids']]
    order=sorted(range(len(texts)),key=lambda i:lens[i]) if LENGTH_BUCKETING else list(range(len(texts)))
    em=np.empty((len(texts),768),np.float32)
    sync(); t=time.perf_counter()
    for start in range(0,len(order),batch_size):
        ix=order[start:start+batch_size]; em[ix]=embed_safe([texts[i] for i in ix],gtok,gmodel)
    sync(); embedding_elapsed=time.perf_counter()-t
    result={}
    for row,s,pos,raw_b,q,split_s,pos_s,bm_s,start in partial:
        x=em[start:start+len(s)]; centroid=x.mean(0); centroid/=max(np.linalg.norm(centroid),1e-12)
        raw_s=x@centroid; pair=np.clip(x@x.T,-1,1)
        assert np.isfinite(x).all() and np.isfinite(pair).all()
        result[row['record_id']]=dict(record_id=row['record_id'],source_hash=text_hash(row['document_text']),sentences=s,semantic=scale(raw_s).tolist(),semantic_raw=raw_s.tolist(),position=pos.tolist(),bm25=scale(raw_b).tolist(),bm25_raw=raw_b.tolist(),query=q,similarity=pair.tolist(),split_s=split_s,position_s=pos_s,bm25_s=bm_s,semantic_s=embedding_elapsed*len(s)/len(texts),embedding_truncated=sum(l>EMBED_MAX_TOKENS for l in lens[start:start+len(s)]))
    sync(); return result,time.perf_counter()-t0,peak_gib()

def gen_once(ids,model):
    sync(); reset_peak(); t=time.perf_counter()
    batch=tok.pad({'input_ids':ids},padding=True,return_attention_mask=True,return_tensors='pt')
    batch={k:v.to(DEVICE) for k,v in batch.items() if k in ['input_ids','attention_mask']}
    with torch.inference_mode(),torch.autocast(DEVICE,dtype=AMP_DTYPE,enabled=BF16): output=model.generate(**batch,**GEN_KWARGS)
    pred=[x.strip() for x in tok.batch_decode(output.cpu(),skip_special_tokens=True,clean_up_tokenization_spaces=False)]
    sync(); elapsed=time.perf_counter()-t; peak=peak_gib()
    return [(s,elapsed/len(ids),peak,len(ids)) for s in pred]

def gen_safe(ids,model):
    try: return gen_once(ids,model)
    except torch.cuda.OutOfMemoryError:
        if not OOM_RECOVERY or len(ids)==1: raise
    cleanup(); mid=len(ids)//2; return gen_safe(ids[:mid],model)+gen_safe(ids[mid:],model)


# 15b. Các phép kiểm tra deterministic và truy xuất evidence theo từng claim.
from decimal import Decimal, InvalidOperation

FG_NUM=re.compile(r'(?<![\w.])[-+]?\d+(?:,\d{3})*(?:\.\d+)?(?:\s*%)?(?!\w)')
def fg_norm(t):
    return clean(unicodedata.normalize('NFKC',t)).casefold().replace('’',"'").strip()
def fg_num_value(s):
    s=s.replace(',','').replace(' ','')
    pct=s.endswith('%')
    try: v=format(Decimal(s.rstrip('%')).normalize(),'f')
    except InvalidOperation: v=s.rstrip('%')
    return v+('%' if pct else '')
def fg_number_sequence(t):
    return tuple(fg_num_value(m.group()) for m in FG_NUM.finditer(fg_norm(t)))
def fg_numbers(t): return set(fg_number_sequence(t))
def fg_mask(t):
    return FG_NUM.sub(' NUMTOKEN ',fg_norm(t))
def fg_template(t):
    # Giữ từ và thứ tự từ, bỏ punctuation; chỉ dùng để nhận diện mẫu rất sát.
    return tuple(re.findall(r"\w+",fg_mask(t)))
def fg_terms(t): return set(words(fg_mask(t)))
def fg_overlap(a,b):
    x,y=fg_terms(a),fg_terms(b)
    return len(x&y)/max(1,len(x))
def fg_jaccard(a,b):
    x,y=fg_terms(a),fg_terms(b)
    return len(x&y)/max(1,len(x|y))
def fg_sentences(t):
    return [s.text.strip() for s in segmenter(clean(t)).sents if s.text.strip()]
def fg_context(source):
    ss=fg_sentences(source)
    windows=list(dict.fromkeys(ss+[' '.join(ss[max(0,i-1):i+2]) for i in range(len(ss))]))
    return dict(source=clean(source),sentences=ss,windows=windows,
                norm_sentences={clean(s):s for s in ss},
                window_terms=[fg_terms(w) for w in windows])
def fg_retrieve(claim,ctx):
    q=fg_terms(claim)
    def key(i):
        w=ctx['windows'][i]; v=ctx['window_terms'][i]
        return (len(q&v)/max(1,len(q)),len(q&v)/max(1,len(q|v)),
                len(fg_numbers(claim)&fg_numbers(w)),-i)
    return [ctx['windows'][i] for i in sorted(range(len(ctx['windows'])),key=key,reverse=True)[:FG_TOP_K]]
def fg_number_conflicts(claim,ctx):
    cn=fg_number_sequence(claim)
    if not cn: return []
    template=fg_template(claim)
    same=[s for s in ctx['sentences'] if fg_template(s)==template]
    # Nếu có nguồn đúng cùng mẫu, không coi sự xuất hiện của số khác ở nơi khác là lỗi cứng.
    if any(fg_number_sequence(s)==cn for s in same): return []
    return [s for s in same if fg_number_sequence(s) and fg_number_sequence(s)!=cn]
def fg_claim_facts(claim):
    d=ner(claim)
    return dict(numbers=sorted(fg_numbers(claim)),
                entities=sorted({fg_norm(e.text) for e in d.ents if e.label_ in ENTITY_LABELS}),
                dates=sorted({fg_norm(e.text) for e in d.ents if e.label_ in DATE_LABELS}))
def fg_missing(f,premise):
    norm=fg_norm(premise)
    # Kiểm tra cùng một premise, không so tập hợp toàn bài.
    missing={'numbers':sorted(set(f['numbers'])-fg_numbers(premise)),
             'entities':[], 'dates':[]}
    for k in ('entities','dates'):
        missing[k]=[v for v in f[k] if not re.search(r'(?<!\w)'+re.escape(v)+r'(?!\w)',norm)]
    return {k:v for k,v in missing.items() if v}
def fg_token_len(t):
    return len(tok.encode(t,add_special_tokens=False,verbose=False))

# Enhanced utilities: independent from the frozen H7 splitter / E2-70K cache.
from functools import lru_cache
FG_BAD_END=re.compile(r"\b(?:the|a|an|of|to|into|for|with|from|and|or|but|that|which|whose|in|on|at)\s*[.!?\s'\"]*$",re.I)
FG_ORPHAN=re.compile(r"^[\s'\"‘’“”]*(?:he|she|they|his|her|their|him|them|it|its|this|these|those|the pair|the couple|the latter|the former)\b",re.I)
FG_CLICK=re.compile(r"^(?:scroll down|click here|read more|watch the video|read:|for more|pictured:)",re.I)
FG_FRAGMENT_START=re.compile(r"^[\s'\"‘’“”]*(?:accuses|comes after|called on|said that|adding that|according to him|according to her)\b",re.I)
FG_RELATIVE=re.compile(r",\s*which\s+(?:is|was|were|are)\s+(?:against|illegal|prohibited|banned|not allowed|responsible for|caused by)\b",re.I)
# Full POS/parser, used only in enhanced quality checks; keep original NER metric unchanged.

@lru_cache(maxsize=12000)
def fg_sentence_shape(s):
    if not s.strip(): return ('empty',)
    d=fg_parser(s); issues=[]
    if FG_BAD_END.search(s): issues.append('dangling_end')
    if FG_CLICK.search(s): issues.append('navigation')
    if FG_FRAGMENT_START.search(s): issues.append('fragment_start')
    if not any(t.pos_ in ('VERB','AUX') for t in d): issues.append('no_verb')
    if not any(t.dep_ in ('nsubj','nsubjpass','csubj','csubjpass','expl') for t in d): issues.append('no_subject')
    if s.lstrip().startswith(('\"','‘','’','\'')) and not any(t.pos_=='PROPN' for t in d):
        issues.append('unattributed_quote')
    return tuple(issues)
@lru_cache(maxsize=12000)
def fg_has_antecedent(s):
    d=fg_parser(s)
    return any(t.dep_ in ('nsubj','nsubjpass','csubj','csubjpass','pobj','dobj') and t.pos_ in ('PROPN','NOUN') for t in d)
@lru_cache(maxsize=12000)
def fg_quality(text):
    ss=fg_sentences(text); issues=[]; has_context=False
    for i,s in enumerate(ss):
        shape=fg_sentence_shape(s)
        issues.extend((i,x) for x in shape)
        if FG_ORPHAN.search(s) and not has_context: issues.append((i,'unresolved_opening'))
        if fg_has_antecedent(s): has_context=True
    return dict(ok=bool(ss) and not issues,issues=issues,score=max(0.,1.-len(issues)/max(1,len(ss))))
def fg_source_usable(s):
    return not fg_sentence_shape(s) and not FG_ORPHAN.search(s) and not FG_RELATIVE.search(s)
def fg_literal_terms(t): return set(words(fg_norm(t)))
def fg_recall(a,b):
    x,y=fg_literal_terms(a),fg_literal_terms(b); return len(x&y)/max(1,len(x))
def fg_literal_jaccard(a,b):
    x,y=fg_literal_terms(a),fg_literal_terms(b); return len(x&y)/max(1,len(x|y))
def fg_retrieve_expanded(claim,ctx,facts,already):
    # Only same contiguous premise; no arbitrary concatenation of distant facts.
    if '_expanded' not in ctx:
        ss=ctx['sentences']; ww=list(ctx['windows'])
        for i in range(len(ss)):
            for radius in (2,FG_EXPAND_RADIUS):
                w=' '.join(ss[max(0,i-radius):i+radius+1])
                if len(w.split())<=360: ww.append(w)
        ctx['_expanded']=list(dict.fromkeys(ww))
    q=fg_literal_terms(claim); masked=fg_terms(claim)
    ranked=[]; seen=set(already)
    for i,w in enumerate(ctx['_expanded']):
        if w in seen: continue
        v=fg_literal_terms(w); mv=fg_terms(w)
        recall=len(q&v)/max(1,len(q)); masked_recall=len(masked&mv)/max(1,len(masked))
        if recall<.25 and masked_recall<.35: continue
        missing=fg_missing(facts,w)
        ranked.append(((not missing,recall,masked_recall,len(q&v)/max(1,len(q|v)),-len(w),-i),w))
    return [w for _,w in sorted(ranked,reverse=True)[:FG_EXPAND_K]]

from rouge_score import tokenizers
rt=tokenizers.DefaultTokenizer(use_stemmer=False)
def redundant(text):
    ts=rt.tokenize(text); tri=list(zip(ts,ts[1:],ts[2:])); return 1-len(set(tri))/len(tri) if tri else 0.
def extractive_stats(source,summary):
    # Greedy maximal contiguous extractive fragments (word tokens, casefold), Grusky-style coverage/density.
    a=re.findall(r"\w+",source.casefold()); b=re.findall(r"\w+",summary.casefold()); n=len(b)
    positions={}
    for i,w in enumerate(a): positions.setdefault(w,[]).append(i)
    lens=[]; i=0
    while i<n:
        longest=0
        for j in positions.get(b[i],[]):
            k=0
            while i+k<n and j+k<len(a) and b[i+k]==a[j+k]: k+=1
            longest=max(longest,k)
        if longest: lens.append(longest); i+=longest
        else: i+=1
    out=dict(copy_coverage=sum(lens)/max(1,n),copy_density=sum(k*k for k in lens)/max(1,n))
    for k in (1,2,3):
        src=set(zip(*(a[j:] for j in range(k)))); pred=list(zip(*(b[j:] for j in range(k))))
        out[f'novel_{k}gram']=sum(x not in src for x in pred)/max(1,len(pred))
    return out

class FGVerifier:
    def __init__(self):
        self.tokenizer=AutoTokenizer.from_pretrained(str(MODEL_ROOT/'verifier'),local_files_only=True,trust_remote_code=False)
        self.model=AutoModelForSequenceClassification.from_pretrained(
            str(MODEL_ROOT/'verifier'),local_files_only=True,trust_remote_code=False,dtype=AMP_DTYPE).to(DEVICE).eval()
        self.labels={str(v).lower():int(k) for k,v in self.model.config.id2label.items()}
        assert set(self.labels)=={'entailment','neutral','contradiction'},self.labels
    def predict(self,pairs):
        if not pairs: return []
        try:
            batch=self.tokenizer([p[0] for p in pairs],[p[1] for p in pairs],
                                 padding=True,truncation='longest_first',max_length=512,return_tensors='pt')
            batch={k:v.to(DEVICE) for k,v in batch.items()}
            with torch.inference_mode():
                arr=self.model(**batch).logits.float().softmax(-1).cpu().numpy()
            return [{k:float(row[i]) for k,i in self.labels.items()} for row in arr]
        except torch.cuda.OutOfMemoryError:
            if not OOM_RECOVERY or len(pairs)==1: raise
        cleanup(); mid=len(pairs)//2
        return self.predict(pairs[:mid])+self.predict(pairs[mid:])
    def batched(self,pairs):
        out=[]
        for i in range(0,len(pairs),FG_NLI_BATCH): out.extend(self.predict(pairs[i:i+FG_NLI_BATCH]))
        return out

def regenerate(ids,route,model,feedback_policy):
    assert 0<len(ids)<=768
    params=dict(GEN_KWARGS)
    if route=='generation': params.update(num_beams=feedback_policy['alternative_beams'],length_penalty=feedback_policy['alternative_length_penalty'],num_return_sequences=feedback_policy['alternative_candidates'])
    batch=tok.pad({'input_ids':[ids]},padding=True,return_attention_mask=True,return_tensors='pt')
    batch={k:v.to(DEVICE) for k,v in batch.items() if k in ('input_ids','attention_mask')}
    with torch.inference_mode(),torch.autocast(DEVICE,dtype=AMP_DTYPE,enabled=BF16):
        out=model.generate(**batch,**params)
    sync(); return list(dict.fromkeys(x.strip() for x in tok.batch_decode(out.cpu(),skip_special_tokens=True,clean_up_tokenization_spaces=False) if x.strip()))
