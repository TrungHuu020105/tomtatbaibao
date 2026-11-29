import time
from collections import Counter

class FeedbackController:
    """Inference-only routing. No reference text, model update or automatic publication."""
    def __init__(self, core, guard, generate, policy):
        self.c, self.guard, self.generate, self.p = core, guard, generate, policy

    def contains(self,target,text):
        if not target or not text.strip(): return False
        c=self.c; norm=c.fg_norm
        if norm(target)==norm(text): return True
        if any(norm(target)==norm(s) for s in c.fg_sentences(text)): return True
        if c.fg_missing(c.fg_claim_facts(target),text): return False
        ss=c.fg_sentences(text); windows=list(dict.fromkeys(ss+[' '.join(ss[i:i+2]) for i in range(len(ss)-1)]+[text]))
        windows=[w for w in windows if not c.fg_missing(c.fg_claim_facts(target),w) and len(self.guard.v.tokenizer(w,target,add_special_tokens=True,truncation=False,verbose=False)['input_ids'])<=512]
        return any(q['entailment']>=.80 and q['contradiction']<=.10 for q in self.guard.v.batched([(w,target) for w in windows]))
    def atomic_records(self,check):
        return self.guard.atomic_records(check) if hasattr(self.guard,'atomic_records') else check['claims']
    def atoms(self,s):
        cache=getattr(self,'_source_atom_cache',None)
        if cache is None: cache={}; self._source_atom_cache=cache
        if s not in cache: cache[s]=self.guard.atoms(s) if hasattr(self.guard,'atoms') else [s]
        return cache[s]
    def supported_text(self,result):
        return ' '.join(self.guard.supported_atoms(result['final_verification']))

    def targets(self,source,evidence,result):
        """Only actionable, short source-grounded atomic hypotheses; no blind retry."""
        c=self.c; p=self.p; text=result['final_summary']; check=result['final_verification']
        if getattr(self,'_source_for_atoms',None)!=source:
            self._source_for_atoms=source; self._source_atom_cache={}
        ss=c.split_sentences(source); old=c.fg_norm(evidence); short=len(c.encode(source))<=768
        known=c.fg_claim_facts(text); supported=self.supported_text(result); pool={}; hypotheses=[]
        def offer(s,atom,i,score,reason,claim=''):
            if not 4<=c.fg_token_len(atom)<=p.get('atomic_target_max_tokens',28): return
            if not c.fg_source_usable(atom): return
            route='generation' if short or c.fg_norm(s) in old else 'evidence'
            key=(route,c.fg_norm(atom)); item=dict(route=route,target=atom,anchor=s,reason=reason,claim=claim,priority=score)
            if key not in pool or score>pool[key]['priority']: pool[key]=item
        unresolved=[d for d in self.atomic_records(check) if d['status']!='supported']
        for d in unresolved:
            # Do not trigger corrective regeneration merely for weak low-risk NLI.
            if hasattr(self.guard,'unresolved_risk') and self.guard.unresolved_risk(d)=='low': continue
            claim=d['claim']; premise=d.get('premise','') or ''; ranked=[]
            for i,s in enumerate(ss):
                if not c.fg_source_usable(s) or not 6<=c.fg_token_len(s)<=p['target_max_tokens']: continue
                if c.fg_norm(s)==c.fg_norm(claim) or c.fg_norm(s) in c.fg_norm(supported): continue
                overlap=c.fg_overlap(claim,s); shared=len(c.fg_literal_terms(claim)&c.fg_literal_terms(s))
                if overlap<p['minimum_claim_overlap'] or shared<p['minimum_content_words']: continue
                bonus=.20 if premise and c.fg_norm(s) in c.fg_norm(premise) else 0.
                ranked.append((overlap+bonus-.002*i,i,s))
            for score,i,s in sorted(ranked,reverse=True)[:p.get('corrective_scan',4)]:
                for atom in self.atoms(s):
                    if not 4<=c.fg_token_len(atom)<=p.get('atomic_target_max_tokens',28) or c.fg_overlap(claim,atom)<p['minimum_claim_overlap'] or c.fg_norm(atom)==c.fg_norm(claim): continue
                    if len(self.guard.v.tokenizer(atom,claim,add_special_tokens=True,truncation=False,verbose=False)['input_ids'])>512: continue
                    hypotheses.append((score,i,s,atom,claim))
        # A source hypothesis is actionable only when relation evidence actually opposes
        # the unresolved claim, or a known fact slot differs in a highly aligned frame.
        for (score,i,s,atom,claim),q in zip(hypotheses,self.guard.v.batched([(h[3],h[4]) for h in hypotheses])):
            same_frame=c.fg_template(atom)==c.fg_template(claim) and bool(c.fg_missing(c.fg_claim_facts(claim),atom))
            if q['contradiction']>=.70 or same_frame:
                offer(s,atom,i,2.+score,'unresolved_claim_source_hypothesis',claim)
        related=sorted(range(len(ss)),key=lambda i:(c.fg_recall(ss[i],text),-i),reverse=True)[:p['source_scan']]
        scan=sorted(set(range(min(len(ss),p['source_scan'])))|set(related)); ranked=[]
        for i in scan:
            s=ss[i]
            if not c.fg_source_usable(s) or not 7<=c.fg_token_len(s)<=p['target_max_tokens']: continue
            if c.fg_norm(s) in c.fg_norm(text): continue
            rel=c.fg_recall(s,text)
            if not p['minimum_topic_overlap']<=rel<=.85: continue
            if len(c.fg_literal_terms(s)&c.fg_literal_terms(text))<p['minimum_content_words']: continue
            f=c.fg_claim_facts(s); novel=sum(len(set(f[k])-set(known[k])) for k in ('numbers','entities','dates'))
            if novel: ranked.append((rel+.03*min(novel,3)-.002*i,i,s))
        for score,i,s in sorted(ranked,reverse=True)[:p.get('salience_scan',6)]:
            for atom in self.atoms(s):
                f=c.fg_claim_facts(atom); novel=sum(len(set(f[k])-set(known[k])) for k in ('numbers','entities','dates'))
                if not novel or self.contains(atom,supported): continue
                if any(c.fg_template(atom)==c.fg_template(z) or c.fg_literal_jaccard(atom,z)>.80 for z in c.fg_sentences(text)): continue
                offer(s,atom,i,1.+score,'salient_missing_fact_proxy')
        ranked=[]
        for route in ('evidence','generation'):
            ranked.extend(sorted((x for x in pool.values() if x['route']==route),key=lambda x:(-x['priority'],x['target']))[:p['target_pool']])
        return sorted(ranked,key=lambda x:(-x['priority'],x['route'],x['target']))
    def retrieve(self,source,evidence,target,protected):
        """Reserve target and evidence for supported claims; retain source order and exact token budget."""
        c=self.c; ss=c.split_sentences(source); norm=c.fg_norm; old=norm(evidence)
        if len(c.encode(source))<=768: return evidence,c.encode(evidence)
        hits=[i for i,s in enumerate(ss) if norm(s)==norm(target)]
        if len(hits)!=1 or norm(target) in old: return evidence,c.encode(evidence)
        chosen=[hits[0]]
        if len(c.encode(ss[chosen[0]]))>768: return evidence,c.encode(evidence)
        def add(i):
            if i in chosen: return
            trial=sorted(chosen+[i]); t=' '.join(ss[j] for j in trial)
            if len(c.encode(t))<=768: chosen.append(i)
        # Prefer a source sentence aligned to each already supported claim.
        for claim in protected:
            eligible=[i for i,s in enumerate(ss) if norm(s) in old and c.fg_overlap(claim,s)>=.45]
            if eligible: add(max(eligible,key=lambda i:(c.fg_overlap(claim,ss[i]),-i)))
        rank=sorted(range(len(ss)),key=lambda i:(norm(ss[i]) in old,.6*c.fg_recall(ss[i],target)+.4*c.fg_recall(ss[i],evidence),-i),reverse=True)
        for i in rank: add(i)
        t=' '.join(ss[j] for j in sorted(chosen)); ids=c.encode(t)
        assert 0<len(ids)<=768 and norm(target) in norm(t)
        return t,ids

    def bad(self,result):
        return Counter((self.c.fg_norm(d['claim']),d['status']) for d in self.atomic_records(result['final_verification']) if d['status']!='supported')
    def unresolved_match(self,current,candidate):
        """Injective matching; identical facts + bidirectional entailment for paraphrases."""
        c=self.c; old=[d for d in self.atomic_records(current['final_verification']) if d['status']!='supported']; new=[d for d in self.atomic_records(candidate['final_verification']) if d['status']!='supported']
        severity={'unverified':1,'contradicted':2}; edges={i:[] for i in range(len(new))}; jobs=[]; keys=[]
        if len(new)>len(old): return False,False
        for i,a in enumerate(new):
            for j,b in enumerate(old):
                if severity[a['status']]>severity[b['status']]: continue
                x,y=a['claim'],b['claim']
                if c.fg_norm(x)==c.fg_norm(y): edges[i].append(j); continue
                if c.fg_missing(c.fg_claim_facts(x),y) or c.fg_missing(c.fg_claim_facts(y),x): continue
                if any(len(self.guard.v.tokenizer(p,h,add_special_tokens=True,truncation=False,verbose=False)['input_ids'])>512 for p,h in [(x,y),(y,x)]): continue
                keys.append((i,j)); jobs.extend([(x,y),(y,x)])
        scores=self.guard.v.batched(jobs)
        for k,(i,j) in enumerate(keys):
            if all(q['entailment']>=self.p.get('semantic_match_entail',.85) and q['contradiction']<=.10 for q in scores[2*k:2*k+2]): edges[i].append(j)
        matched={}
        def augment(i,seen):
            for j in edges[i]:
                if j in seen: continue
                seen.add(j)
                if j not in matched or augment(matched[j],seen): matched[j]=i; return True
            return False
        if not all(augment(i,set()) for i in sorted(edges,key=lambda i:len(edges[i]))): return False,False
        reduced=sum(severity[d['status']] for d in new)<sum(severity[d['status']] for d in old)
        return True,reduced
    def accept(self,raw,source,current,candidate,decision,protected):
        c=self.c; a=current['final_summary']; b=candidate['final_summary']; target=decision['target']
        if not b or c.fg_norm(a)==c.fg_norm(b): return False,'unchanged'
        if not candidate['quality']['ok'] or not candidate['within_budget']: return False,'candidate_quality_or_budget'
        old_bad=self.bad(current); new_bad=self.bad(candidate)
        matched,reduced=self.unresolved_match(current,candidate)
        if not matched: return False,'new_or_changed_unresolved_claim'
        if current['publishable'] and not candidate['publishable']: return False,'publication_regression'
        if current.get('display_eligible',False) and not candidate.get('display_eligible',False): return False,'adaptive_usability_regression'
        if candidate.get('high_risk_unverified',0)>current.get('high_risk_unverified',0): return False,'increased_high_risk_uncertainty'
        if self.guard.retention(protected,b)<1.-1e-9: return False,'lost_supported_claim'
        if c.fg_token_len(b)>min(142,c.fg_token_len(raw)+self.p['max_growth'],c.fg_token_len(a)+self.p['max_growth']): return False,'length_growth'
        orig=c.extractive_stats(source,raw); old=c.extractive_stats(source,a); new=c.extractive_stats(source,b)
        if any(new[k]>min(orig[k],old[k])+self.p[m]+1e-9 for k,m in [('copy_coverage','max_copy_growth'),('copy_density','max_density_growth')]): return False,'copy_growth'
        if c.redundant(b)>c.redundant(a)+self.p['max_redundancy_growth']: return False,'redundancy_growth'
        old_supported=self.supported_text(current); new_supported=self.supported_text(candidate)
        recovered=bool(target and not self.contains(target,old_supported) and self.contains(target,new_supported))
        quality_gain=not current['quality']['ok'] and candidate['quality']['ok']
        if decision['reason']=='salient_missing_fact_proxy' and not recovered: return False,'target_not_recovered'
        if decision['reason']=='unresolved_claim_source_hypothesis' and not recovered: return False,'corrective_anchor_not_recovered'
        if not (recovered or reduced or quality_gain): return False,'no_demonstrable_gain'
        # Do not reward merely deleting unsupported content on a blind retry.
        if reduced and not recovered:
            new_atoms=self.guard.supported_atoms(candidate['final_verification']); old_atoms=self.guard.supported_atoms(current['final_verification'])
            novel=[s for s in new_atoms if not self.contains(s,' '.join(old_atoms))]
            fixed=[d['claim'] for d in current['final_verification']['claims'] if d['status']!='supported' and (c.fg_norm(d['claim']),d['status']) not in new_bad]
            if not any(c.fg_overlap(f,s)>=.50 for f in fixed for s in novel): return False,'unresolved_dropped_without_supported_replacement'
        return True,'verified_improvement' if candidate['publishable'] else 'progressive_review_required'

    def targeted_candidate(self,source,current,generated,decision):
        c=self.c; target=decision.get('target',''); claim=decision.get('claim','')
        if not target or not claim or decision['reason']!='unresolved_claim_source_hypothesis': return None
        text=current['final_summary']; source_sentences={c.fg_norm(s) for s in c.fg_sentences(source)}
        old=[d['claim'] for d in current['final_verification']['claims'] if d['status']!='supported' and (c.fg_norm(claim)==c.fg_norm(d['claim']) or any(c.fg_norm(claim)==c.fg_norm(a['claim']) for a in d.get('atomic_claims',[]))) and text.count(d['claim'])==1]
        if len(old)!=1: return None
        for s in c.fg_sentences(generated):
            if c.fg_norm(s) in source_sentences or not c.fg_source_usable(s) or not self.contains(target,s): continue
            if c.fg_overlap(old[0],s)<.40: continue
            return text.replace(old[0],s,1)
        return None
    def run(self,raw,source,evidence,ids,initial,enabled_routes,cache=None):
        c=self.c; result=initial; active_ev=evidence; active_ids=ids; trace=[]; used=set(); elapsed=0.
        base_protected=self.guard.supported_atoms(initial['raw_verification']); cache={} if cache is None else cache
        for _ in range(self.p['max_rounds']):
            t0=time.perf_counter()
            protected=list(dict.fromkeys(base_protected+self.guard.supported_atoms(result['final_verification'])))
            ds=self.targets(source,active_ev,result); d=None
            # Filter disabled/exhausted routes BEFORE choosing; if target is infeasible try next.
            for item in ds:
                route=item['route']; target=item['target']
                if route not in enabled_routes or route in used: continue
                if target and self.contains(target,self.supported_text(result)): continue
                ev,ix=(self.retrieve(source,active_ev,item.get('anchor',target),protected) if route=='evidence' else (active_ev,active_ids))
                if route=='evidence' and list(ix)==list(active_ids):
                    trace.append(dict(**item,attempted=False,accepted=False,outcome='no_evidence_change')); continue
                d=item; break
            elapsed+=time.perf_counter()-t0
            if d is None: break
            route=d['route']; target=d['target']; used.add(route)
            key=(tuple(ix),route)
            if key not in cache:
                st=time.perf_counter(); generated=self.generate(ix,route)
                if isinstance(generated,str): generated=[generated]
                generated=list(dict.fromkeys(x for x in generated if x.strip()))
                candidates=[(g,self.guard.process(g,source,ev)) for g in generated]
                cache[key]=(candidates,time.perf_counter()-st)
            base_candidates,cost=cache[key]; elapsed+=cost
            t1=time.perf_counter(); candidates=list(base_candidates); accepted_candidates=[]; outcomes=[]
            # At most one generated-sentence splice, never a source sentence fallback.
            for g,_ in base_candidates:
                focused=self.targeted_candidate(source,result,g,d)
                if focused and focused not in [x[0] for x in candidates]:
                    candidates.append((focused,self.guard.process(focused,source,ev))); break
            for regenerated,cand in candidates:
                ok,reason=self.accept(raw,source,result,cand,d,protected)
                outcomes.append(dict(summary=cand['final_summary'],status=cand['publication_status'],accepted=ok,outcome=reason,candidate_kind='targeted_generated_sentence' if regenerated not in [x[0] for x in base_candidates] else 'full_generation'))
                if ok:
                    recovered=bool(target and self.contains(target,self.supported_text(cand)))
                    stats=c.extractive_stats(source,cand['final_summary'])
                    score=(bool(cand['publishable']),-cand['final_verification']['contradicted_count'],-cand.get('high_risk_unverified',0),-sum(self.bad(cand).values()),recovered,-stats['copy_density'])
                    accepted_candidates.append((score,regenerated,cand,reason,recovered))
            if accepted_candidates:
                _,regenerated,cand,reason,recovered=max(accepted_candidates,key=lambda x:x[0]); accepted=True
            else:
                regenerated,cand=candidates[0] if candidates else ('',result)
                reason=outcomes[0]['outcome'] if outcomes else 'no_nonempty_candidate'; recovered=False; accepted=False
            elapsed+=time.perf_counter()-t1
            trace.append(dict(**d,attempted=True,accepted=accepted,outcome=reason,evidence_before=active_ev,evidence_after=ev,candidate_raw=regenerated,candidate_summary=cand['final_summary'],candidate_status=cand['publication_status'],candidate_edits=cand['edits'],candidate_generation_and_verify_s=cost,candidate_count=len(candidates),candidate_kind='targeted_generated_sentence' if regenerated and regenerated not in [x[0] for x in base_candidates] else 'full_generation',candidate_outcomes=outcomes,candidate_publishable=bool(cand['publishable']),target_in_evidence=bool(target and c.fg_norm(d.get('anchor',target)) in c.fg_norm(ev)),target_recovered=recovered))
            if accepted: result=cand; active_ev=ev; active_ids=ix
        out=dict(result); out['feedback_trace']=trace; out['selected_evidence']=active_ev; out['selected_input_ids']=active_ids; out['feedback_s']=elapsed; out['feedback_attempts']=sum(x['attempted'] for x in trace); out['feedback_accepted']=sum(x['accepted'] for x in trace); out['initial_raw_summary']=raw; out['changed']=out['final_summary']!=raw; out['claim_retention']=self.guard.retention(base_protected,out['final_summary']); out['action']='feedback_'+out['action'] if out['feedback_accepted'] else out['action']
        assert not out['publishable'] or (out['final_verification']['passed'] and out['quality']['ok'] and out['within_budget'])
        return out
