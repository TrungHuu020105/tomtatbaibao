
import re
from collections import Counter

NUMERIC_CORRECTION = re.compile(r'\b(?:actually|instead|correction|corrected|revised|final (?:count|tally))\b', re.I)

class MinimalFactGuard:
    def __init__(self, core, verifier, policy):
        self.c=core; self.v=verifier; self.p=policy
    def atoms(self, sentence):
        """Conservative, bounded decomposition; no invented actor, scope or attribution."""
        c=self.c
        if re.search(r'["“”]|\b(?:if|unless|although|because|not|never|no|may|might|could|would|should|according to|said|says|reported|reports|claimed|alleged|denied|expected|planned|either|neither|only|before|after|while|but|or|respectively)\b',sentence,re.I): return [sentence]
        parts=re.split(r';\s+|,?\s+and\s+',sentence,flags=re.I)
        if not 2<=len(parts)<=3: return [sentence]
        parts=[x.strip(' ,;') for x in parts]
        if not all(len(x.split())>=3 for x in parts): return [sentence]
        # Explicit independent clauses are preferred. For shared subject, accept only
        # plain verbal coordination without auxiliary, negation, or modifier scope.
        if not all(not c.fg_sentence_shape(x) and not c.FG_ORPHAN.search(x) for x in parts):
            if len(parts)!=2 or not hasattr(c,'fg_parser'): return [sentence]
            doc=c.fg_parser(sentence); roots=[t for t in doc if t.dep_=='ROOT' and t.pos_=='VERB']
            if len(roots)!=1: return [sentence]
            root=roots[0]; subjects=[t for t in root.children if t.dep_=='nsubj']
            conj=[t for t in root.children if t.dep_=='conj' and t.pos_=='VERB']
            if len(subjects)!=1 or len(conj)!=1: return [sentence]
            if any(t.dep_ in ('aux','auxpass','neg','advcl','advmod','prep','npadvmod','prt','ccomp','xcomp') for t in list(root.children)+list(conj[0].children)): return [sentence]
            if any(t.dep_ in ('nsubj','nsubjpass','csubj','expl') for t in conj[0].children): return [sentence]
            st=list(subjects[0].subtree)
            if any(t.pos_=='PRON' or t.dep_ in ('relcl','acl') for t in st): return [sentence]
            if max(t.i for t in st)>=root.i or conj[0].idx<=root.idx: return [sentence]
            subj=sentence[min(t.idx for t in st):max(t.idx+len(t.text) for t in st)]
            if not parts[1].casefold().startswith(conj[0].text.casefold()+' '): return [sentence]
            parts[1]=subj+' '+parts[1]
            if not all(not c.fg_sentence_shape(x) and not c.FG_ORPHAN.search(x) for x in parts): return [sentence]
        if c.fg_missing(c.fg_claim_facts(sentence),' '.join(parts)): return [sentence]
        # Source/summary decomposition must preserve every proposition in BOTH directions.
        joined=' '.join(x.rstrip('.!?')+'.' for x in parts)
        pairs=[(sentence,x) for x in parts]+[(joined,sentence)]
        if any(len(self.v.tokenizer(x,y,add_special_tokens=True,truncation=False,verbose=False)['input_ids'])>512 for x,y in pairs): return [sentence]
        scores=self.v.batched(pairs)
        if not all(q['entailment']>=.85 and q['contradiction']<=.10 for q in scores): return [sentence]
        return parts
    # Only explicit, bounded predicate oppositions; never infer arbitrary relations.
    RELATION_PAIRS=(('increased','decreased'),('rose','fell'),('rises','falls'),
                    ('increases','decreases'),('approved','rejected'),('approves','rejects'),
                    ('won','lost'),('wins','loses'),('opened','closed'),('opens','closes'))
    ENTITY_TYPES={'PERSON':'person','ORG':'organization','GPE':'location',
                  'LOC':'location','FAC':'location','DATE':'temporal','TIME':'temporal'}
    def span_candidates(self, text):
        # Use character offsets from the NER model; do not replace whole sentences.
        # DATE and TIME stay separate; GPE/LOC/FAC stay separate, despite shared action.
        if re.search(r'["“”‘’]|\'[^\n]+\'',text): return []
        out=[]; occupied=[]; allowed=set(self.p.get('span_repair_types',()))
        if not allowed: return out
        for e in self.c.ner(text).ents:
            label=e.label_; kind=self.ENTITY_TYPES.get(label)
            if kind not in allowed: continue
            value=e.text
            if not value.strip() or len(value.split())>self.p['span_max_words']: continue
            # Relative expressions and ranges require temporal/event resolution beyond this policy.
            if kind=='temporal' and re.search(r'\b(?:today|tomorrow|yesterday|last|next|ago|later|earlier|this|previous|following|between|until|before|after|since|around|about)\b',value,re.I): continue
            if kind!='temporal' and re.search(r'\d',value): continue
            out.append((kind,label,e.start_char,e.end_char,value)); occupied.append((e.start_char,e.end_char))
        # Strictly lexical relation pairs, no quoted, hedged or negated claims.
        if 'semantic' in allowed and not re.search(r'\b(?:not|never|no|may|might|could|would|should|if|unless|allegedly|reportedly|denied|claimed|said|according to|expected|planned|to)\b',text,re.I):
            for i,pair in enumerate(self.RELATION_PAIRS):
                for m in re.finditer(r'\b(?:'+ '|'.join(pair)+r')\b',text,re.I):
                    if any(m.start()<b and a<m.end() for a,b in occupied): continue
                    out.append(('semantic','relation_'+str(i),m.start(),m.end(),m.group()))
        return out
    @staticmethod
    def frame_text(text):
        return re.sub(r'\s+',' ',text).strip().casefold()
    def span_key(self, text, span):
        kind,label,a,b,_=span
        return (kind,label,self.frame_text(text[:a]),self.frame_text(text[b:]))
    def source_span_index(self, ctx):
        # Cached per article, never based on reference or another summary.
        if '_v2_multitype_span_index' not in ctx:
            index={}
            for sentence in ctx['sentences']:
                for span in self.span_candidates(sentence):
                    index.setdefault(self.span_key(sentence,span),[]).append((sentence,span))
            ctx['_v2_multitype_span_index']=index
        return ctx['_v2_multitype_span_index']
    def context_span_patch(self, claim, ctx):
        c=self.c; p=self.p; candidates=[]; index=self.source_span_index(ctx)
        # Do not repair if source contains the original sentence, even if a competing value exists.
        if any(self.frame_text(claim)==self.frame_text(s) for s in ctx['sentences']): return None
        if c.fg_sentence_shape(claim): return None
        for span in self.span_candidates(claim):
            kind,label,a,b,old=span
            outside=claim[:a]+' '+claim[b:]
            if len(re.findall(r'\b[a-zA-Z]+\b',outside))<p['span_min_context_words']: continue
            options=index.get(self.span_key(claim,span),[])
            if not options: continue
            values={self.frame_text(z[1][4]) for z in options}
            # Source must supply exactly one value in the same literal slot/frame.
            if len(values)!=1 or self.frame_text(old) in values: continue
            evidence,newspan=options[0]; new=newspan[4]
            if c.fg_sentence_shape(evidence): continue
            if kind in ('person','location','organization'):
                # Alias, abbreviation and partial-name differences are not proven errors.
                x,y=self.frame_text(old),self.frame_text(new)
                if x in y or y in x: continue
                def acronym(t): return ''.join(w[0] for w in re.findall(r'[A-Za-z]+',t) if w).casefold()
                if x.replace('.','')==acronym(new) or y.replace('.','')==acronym(old): continue
            trial=claim[:a]+new+claim[b:]
            if self.frame_text(trial)!=self.frame_text(evidence): continue
            if c.fg_missing(c.fg_claim_facts(trial),evidence): continue
            candidates.append(dict(claim=claim,start=a,end=b,before=old,after=new,evidence=evidence,
                                   action=kind+'_span_patch',entity_label=label,trial=trial))
        # Exactly one eligible edit. No cascading changes and no ambiguous frame.
        return candidates[0] if len(candidates)==1 else None
    def validate_context_patch(self, patch, raw_prob):
        if not patch or raw_prob is None or raw_prob['contradiction']<self.p['strong_contra']: return None
        evidence,trial=patch['evidence'],patch['trial']
        if len(self.v.tokenizer(evidence,trial,add_special_tokens=True,truncation=False,verbose=False)['input_ids'])>512: return None
        q=self.v.batched([(evidence,trial)])[0]
        if q['entailment']<self.p['span_min_entail'] or q['contradiction']>self.p['span_max_contra']: return None
        return dict(patch,pre_patch_nli=raw_prob,post_patch_nli=q)
    def local_patch(self, d):
        if d['status']!='contradicted': return None
        if d['basis']=='unique_context_span':
            return dict(d['context_patch']) if d.get('context_patch') else None
        return self.numeric_patch(d)
    def joint_windows(self, claim, ctx, facts, already):
        c=self.c; ss=ctx['sentences']; q=c.fg_literal_terms(claim)
        if not q: return []
        candidates=[]; seen=set(already)
        # Only contiguous windows, max 3 sentences. No arbitrary cross-event concatenation.
        for i in range(len(ss)):
            for size in (2,3):
                if i+size>len(ss): continue
                chunk=ss[i:i+size]; w=' '.join(chunk)
                if w in seen or len(w.split())>260: continue
                covered=len(q & c.fg_literal_terms(w)); single=max(len(q & c.fg_literal_terms(z)) for z in chunk)
                if covered<=single or covered/max(1,len(q))<.45: continue
                if c.fg_missing(facts,w): continue
                candidates.append((covered/max(1,len(q)),covered-single,-len(w),-i,w))
        return [x[-1] for x in sorted(candidates,reverse=True)[:self.p.get('joint_top_k',3)]]
    def check_claims(self, claims, ctx):
        import copy
        if not isinstance(ctx,dict): return self._check_claims_uncached(claims,ctx)
        cache=ctx.setdefault('_r3_claim_cache',{})
        unique=list(dict.fromkeys(x for x in claims if x not in cache))
        for d in self._check_claims_uncached(unique,ctx): cache[d['claim']]=d
        return [copy.deepcopy(cache[x]) for x in claims]

    def _confirm_numeric_opposition(self, claim, facts, comparable, rows):
        """Recheck a conflicting window where NLI may have mixed facts across sentences."""
        c = self.c
        windows = {row['premise']: c.fg_sentences(row['premise']) for row in comparable}
        sentences = dict.fromkeys(s for window in windows.values() if len(window) > 1 for s in window)
        scores = {row['premise']: row for row in rows}
        pairs = [(s, claim) for s in sentences if s not in scores]
        if pairs:
            scores.update((s, prob) for (s, _), prob in zip(pairs, self.v.batched(pairs)))

        confirmed = []
        for row in comparable:
            window = windows[row['premise']]
            # Keep the window when another sentence signals an inconsistency or
            # gives a different number whose subject depends on nearby context.
            if len(window) < 2 or any(
                scores[s]['contradiction'] > self.p['contra']
                or (c.fg_numbers(s).difference(facts['numbers'])
                    and (c.FG_ORPHAN.search(s) or NUMERIC_CORRECTION.search(s)))
                for s in window
            ):
                confirmed.append(row)
                continue
            if not any(scores[s]['entailment'] >= self.p['entail'] and not c.fg_missing(facts, s) for s in window):
                confirmed.append(row)
        return confirmed

    def _check_claims_uncached(self, claims, ctx):
        c=self.c; jobs=[]; layouts=[]
        for claim in claims:
            f=c.fg_claim_facts(claim); conflicts=c.fg_number_conflicts(claim,ctx)
            candidate=self.context_span_patch(claim,ctx)
            local=c.fg_retrieve(claim,ctx); extra=c.fg_retrieve_expanded(claim,ctx,f,local)
            premises=list(dict.fromkeys(([candidate['evidence']] if candidate else [])+local+extra))
            joint=self.joint_windows(claim,ctx,f,premises); premises+=joint
            premises=[p for p in premises if len(self.v.tokenizer(p,claim,add_special_tokens=True,truncation=False,verbose=False)['input_ids'])<=512]
            start=len(jobs); jobs.extend((p,claim) for p in premises)
            layouts.append((claim,f,conflicts,candidate,start,len(jobs),set(joint)))
        scores=self.v.batched(jobs); out=[]
        for claim,f,conflicts,candidate,lo,hi,joint in layouts:
            rows=[]
            for (premise,_),prob in zip(jobs[lo:hi],scores[lo:hi]):
                miss=c.fg_missing(f,premise); rel=c.fg_overlap(claim,premise)
                rows.append(dict(premise=premise,missing=miss,relevance=rel,evidence_kind='joint_contiguous' if premise in joint else 'local_or_expanded',**prob))
            accepted=[r for r in rows if not r['missing'] and r['entailment']>=self.p['entail'] and r['contradiction']<=self.p['contra']]
            exact=next((r for r in rows if c.fg_norm(r['premise'])==c.fg_norm(claim) and not r['missing'] and c.fg_source_usable(claim) and not re.search(r'["“”]|\b(?:said|reported|claimed|according to|alleged)\b',claim,re.I)),None)
            if exact and exact not in accepted and exact['contradiction']<=.10 and any(c.fg_norm(s)==c.fg_norm(claim) for s in ctx['sentences']): accepted.append(exact)
            comparable=[r for r in rows if r['relevance']>=self.p['relevance'] and r['contradiction']>=self.p['strong_contra'] and not r['missing'].get('entities') and not r['missing'].get('dates')]
            if accepted and comparable and f['numbers']:
                comparable = self._confirm_numeric_opposition(claim, f, comparable, rows)
            unique_numeric=bool(conflicts and len({c.fg_number_sequence(s) for s in conflicts})==1)
            # A typed mismatch is contradictory only with a strong same-frame NLI result.
            candidate_row=next((r for r in rows if candidate and r['premise']==candidate['evidence']),None)
            candidate_prob={k:candidate_row[k] for k in ('entailment','contradiction','neutral')} if candidate_row else None
            numeric_agrees=bool(candidate and all(self.frame_text(z)==self.frame_text(candidate['evidence']) for z in conflicts))
            patch=self.validate_context_patch(candidate,candidate_prob) if candidate and not accepted and numeric_agrees else None
            typed_conflict=bool(candidate_row and candidate_row['contradiction']>=self.p['strong_contra'])
            if accepted and (unique_numeric or comparable or typed_conflict):
                status='unverified'; best=max(accepted,key=lambda r:r['entailment']); basis='conflicting_evidence'
            elif accepted:
                status='supported'; best=max(accepted,key=lambda r:r['entailment']); basis='source_exact_self_contained' if best is exact else 'nli_expanded'
            elif patch:
                status='contradicted'; best=candidate_row; basis='unique_context_span'
            elif typed_conflict:
                status='contradicted'; best=candidate_row; basis='strong_context_span_unresolved'
            elif unique_numeric:
                status='contradicted'; best=dict(premise=conflicts[0],missing=c.fg_missing(f,conflicts[0]),entailment=None,contradiction=None,neutral=None); basis='unique_numeric_template'
            elif comparable:
                status='contradicted'; best=max(comparable,key=lambda r:r['contradiction']); basis='strong_relevant_nli'
            else:
                status='unverified'; best=max(rows,key=lambda r:r['entailment']) if rows else dict(premise='',missing=f,entailment=None,contradiction=None,neutral=None); basis='insufficient_evidence'
            out.append(dict(claim=claim,status=status,basis=basis,conflicts=conflicts,context_patch=patch,context_candidate_type=candidate['action'] if candidate else None,opposing_evidence=[r for r in comparable[:3]],evidence_candidates=len(rows),joint_candidates=sum(r['evidence_kind']=='joint_contiguous' for r in rows),**best))
        return out
    def verify(self,text,ctx):
        c=self.c; sentences=c.fg_sentences(text); checks=self.check_claims(sentences,ctx)
        if isinstance(ctx,dict): atom_cache=ctx.setdefault('_r3_atom_cache',{})
        else: atom_cache={}
        for d in checks:
            if d['claim'] not in atom_cache: atom_cache[d['claim']]=self.atoms(d['claim'])
            parts=atom_cache[d['claim']]
            d['sentence_status']=d['status']; d['sentence_basis']=d['basis']
            atoms=self.check_claims(parts,ctx) if len(parts)>1 else [dict(d)]
            d['atomic_claims']=atoms
            if len(parts)>1:
                if d['status']=='contradicted' or any(a['status']=='contradicted' for a in atoms):
                    if d['status']!='contradicted': d['basis']='atomic_contradiction'
                    d['status']='contradicted'
                elif d['basis']=='conflicting_evidence' or any(a['basis']=='conflicting_evidence' for a in atoms):
                    d['status']='unverified'; d['basis']='atomic_conflicting_evidence'
                elif all(a['status']=='supported' for a in atoms):
                    d['status']='supported'; d['basis']='all_conservative_atoms_supported'; d['premise']=' | '.join(a['premise'] for a in atoms)
                else:
                    d['status']='unverified'; d['basis']='atomic_insufficient_evidence'
        n=len(checks); ok=sum(d['status']=='supported' for d in checks)
        return dict(claims=checks,claim_count=n,supported_count=ok,support_rate=ok/n if n else 0.,passed=bool(n and ok==n),contradicted_count=sum(d['status']=='contradicted' for d in checks),unverified_count=sum(d['status']=='unverified' for d in checks))
    def atomic_records(self,check):
        # Preserve a sentence-level conflict even when constituent propositions pass.
        out=[]
        for d in check['claims']:
            parts=d.get('atomic_claims') or [d]
            out.extend(parts)
            if len(parts)>1 and d['status']!='supported':
                if all(a['status']=='supported' for a in parts) or (d['status']=='contradicted' and not any(a['status']=='contradicted' for a in parts)) or (d['basis'] in ('conflicting_evidence','atomic_conflicting_evidence') and not any(a.get('basis')=='conflicting_evidence' for a in parts)):
                    out.append(d)
        return out
    def supported_atoms(self, check):
        return list(dict.fromkeys(a['claim'] for a in self.atomic_records(check) if a['status']=='supported'))
    def retention(self, before, candidate):
        # Semantic retention proxy: only supported raw propositions are protected.
        c=self.c
        if not before: return 1.
        candidate_sents=c.fg_sentences(candidate); jobs=[]; owners=[]; kept=set()
        for i,a in enumerate(before):
            if any(c.fg_norm(a)==c.fg_norm(s) for s in candidate_sents): kept.add(i); continue
            f=c.fg_claim_facts(a)
            for w in candidate_sents+[candidate]:
                if c.fg_missing(f,w) or len(self.v.tokenizer(w,a,add_special_tokens=True,truncation=False,verbose=False)['input_ids'])>512: continue
                jobs.append((w,a)); owners.append(i)
        for i,p in zip(owners,self.v.batched(jobs)):
            if p['entailment']>=.80 and p['contradiction']<=.10: kept.add(i)
        return len(kept)/len(before)
    def numeric_patch(self,d):
        c=self.c
        if d['status']!='contradicted' or d['basis']!='unique_numeric_template': return None
        claim=d['claim']; options=d['conflicts']
        if not options or len({c.fg_number_sequence(x) for x in options})!=1: return None
        # Same nonnumeric wording AND punctuation, same units/percentage, one changed span.
        # Reject dates, times, quoted wording, ambiguous units and signed-value changes.
        def skeleton(t): return re.sub(r'\s+',' ',c.FG_NUM.sub('<NUM>',t).strip()).casefold()
        if any(skeleton(claim)!=skeleton(x) for x in options): return None
        if re.search(r'["“”]|\b(?:am|pm|a\.m\.|p\.m\.)\b',claim,re.I): return None
        if c.fg_claim_facts(claim)['dates']: return None
        a=list(c.FG_NUM.finditer(claim)); b=list(c.FG_NUM.finditer(options[0]))
        if not a or len(a)!=len(b): return None
        ix=[i for i,(x,y) in enumerate(zip(a,b)) if c.fg_num_value(x.group())!=c.fg_num_value(y.group())]
        if len(ix)!=1: return None
        i=ix[0]; x,y=a[i],b[i]
        old,new=x.group(),y.group()
        if ('%' in old)!=('%' in new) or old.startswith(('+','-')) or new.startswith(('+','-')): return None
        return dict(claim=claim,start=x.start(),end=x.end(),before=old,after=new,evidence=options[0],action='numeric_span_patch')
    def recovery(self,text,source,evidence,ctx,protected):
        c=self.c; p=self.p
        if not p['allow_recovery'] or not evidence: return None
        # Source-only, no reference, no generation. Consider short standalone sentences
        # from selected evidence or early article; require a new explicit fact and topic overlap.
        present=c.fg_claim_facts(text); pool=[]; original=c.extractive_stats(source,text)
        for i,s in enumerate(ctx['sentences']):
            if i>=8 and c.fg_norm(s) not in c.fg_norm(evidence): continue
            nt=c.fg_token_len(s)
            if not (6<=nt<=p['max_add_tokens']) or not c.fg_source_usable(s): continue
            if not re.search(r'[.!?]$',s) or re.search(r'["“”]',s): continue
            if re.search(r'\b(?:said|reported|claimed|alleged|according to|may|might|could|if|unless)\b',s,re.I): continue
            if c.fg_norm(s) in c.fg_norm(text): continue
            rel=c.fg_recall(s,text)
            if not p['recovery_min_related']<=rel<=p['recovery_max_overlap']: continue
            facts=c.fg_claim_facts(s)
            novel=sum(len(set(facts[k])-set(present[k])) for k in ('numbers','entities','dates'))
            if not novel: continue
            # Avoid adding a competing value for a near-identical proposition.
            if any(c.fg_template(s)==c.fg_template(z) or c.fg_literal_jaccard(s,z)>.70 for z in c.fg_sentences(text)): continue
            pool.append((rel+.03*min(novel,3)-.002*i,s))
        for _,s in sorted(pool,reverse=True)[:p['recovery_pool']]:
            trial=text+('' if text.endswith((' ','\n','\t')) else ' ')+s
            if c.fg_token_len(trial)>min(c.FG_MAX_TOKENS,c.fg_token_len(text)+p['max_growth']): continue
            if not c.fg_quality(trial)['ok']: continue
            stats=c.extractive_stats(source,trial)
            if stats['copy_coverage']>original['copy_coverage']+p['max_copy_growth'] or stats['copy_density']>original['copy_density']+p['max_density_growth']: continue
            # New sentence must not be entailed by existing summary (redundancy proxy).
            if len(self.v.tokenizer(text,s,add_special_tokens=True,truncation=False,verbose=False)['input_ids'])>512: continue
            sim=self.v.batched([(text,s)])[0]
            if sim['entailment']>=.60 or sim['contradiction']>=.25: continue
            check=self.verify(trial,ctx)
            if check['passed'] and self.retention(protected,trial)>=1.-1e-9:
                return trial,check,dict(action='append_short_source_fact',start=len(text),end=len(text),before='',after=trial[len(text):],evidence=s)
        return None
    # Adaptive final decision is distinct from strict NLI truth verification.
    # Never upgrade a weak claim to supported; no forced edit to improve gate rate.
    RISK_CUES=re.compile(r'\b(?:not|never|no|without|denied|denies|false|alleged|accused|accuses|claimed|claims|according to|said|says|reported|reports|may|might|could|if|unless|because|caused?|causes|due to|led to|leads to|resulted in|responsible for|killed|dead|death|deaths|died|injured|wounded|fatal|diagnosed|diagnosis|cure[ds]?|dosage|dose|convicted|arrested|guilty|illegal|approved|rejected|won|lost|increased|decreased)\b',re.I)
    def unresolved_risk(self,d):
        if d['status']=='supported': return 'supported'
        if d['status']=='contradicted': return 'contradicted'
        # Conflicting evidence, missing facts, or unscored claims are never low risk.
        if d.get('basis') not in ('insufficient_evidence','atomic_insufficient_evidence'): return 'high'
        if d.get('conflicts') or d.get('opposing_evidence') or d.get('missing') or not d.get('premise'): return 'high'
        f=self.c.fg_claim_facts(d['claim'])
        if f['numbers'] or f['dates'] or self.RISK_CUES.search(d['claim']): return 'high'
        # Named entities may be present, but only if all are present in this same premise.
        if self.c.fg_missing(f,d['premise']): return 'high'
        e,k,r=d.get('entailment'),d.get('contradiction'),d.get('relevance')
        if e is None or k is None or r is None: return 'high'
        if e>=self.p.get('caution_min_entail',.45) and k<=self.p.get('caution_max_contra',.10) and r>=self.p.get('caution_min_relevance',.40): return 'low'
        return 'high'
    def final_decision(self,text,check,quality,within):
        # Strict `publishable` remains comparable and never includes caution previews.
        risks=[dict(claim=d['claim'],basis=d.get('basis',''),risk=self.unresolved_risk(d))
               for d in self.atomic_records(check) if d['status']!='supported']
        high=sum(d['risk']=='high' for d in risks); low=sum(d['risk']=='low' for d in risks)
        if not text.strip(): status='review_empty'
        elif check['contradicted_count']: status='blocked_contradicted'
        elif not quality['ok'] or not within: status='review_quality'
        elif check['passed']: status='verified'
        elif self.p.get('adaptive_final',False) and low and not high and not any(d['risk']=='contradicted' for d in risks): status='usable_with_caution'
        else: status='review_unverified'
        return dict(publication_status=status,publishable=status=='verified',
                    review_required=status!='verified',display_eligible=status in ('verified','usable_with_caution'),
                    display_requires_notice=status=='usable_with_caution',
                    high_risk_unverified=high,low_risk_unverified=low,unresolved_risks=risks)
    def process(self,raw,source,evidence=None,ids=None,model=None,raw_check=None):
        c=self.c; p=self.p
        if getattr(self,'_active_source',None)!=source:
            self._active_source=source; self._active_ctx=c.fg_context(source)
        ctx=self._active_ctx; before=raw_check if raw_check is not None else self.verify(raw,ctx)
        protected=self.supported_atoms(before); text=raw; check=before; edits=[]
        if p['mode']=='minimal' and raw.strip():
            # Apply only exact span edits on raw text; never reconstruct or replace sentences.
            proposals=[]
            for d in list(before['claims'])+self.atomic_records(before):
                patch=self.local_patch(d)
                if patch and raw.count(patch['claim'])==1:
                    offset=raw.index(patch['claim']); patch['start']+=offset; patch['end']+=offset
                    if raw[patch['start']:patch['end']]==patch['before'] and not any(patch['start']<z['end'] and z['start']<patch['end'] for z in proposals): proposals.append(patch)
            # Try independent span repairs in source order. A partially repaired draft may
            # remain review-required. Every changed sentence must become supported and
            # all other unresolved sentences must be unchanged (or become supported).
            for e in sorted(proposals,key=lambda x:x['start'],reverse=True):
                if text[e['start']:e['end']]!=e['before']: continue
                trial=text[:e['start']]+e['after']+text[e['end']:]
                audit=self.verify(trial,ctx)
                patched=e['claim'][:e['start']-raw.index(e['claim'])]+e['after']+e['claim'][e['end']-raw.index(e['claim']):]
                if not any(d['status']=='supported' and c.fg_norm(d['claim'])==c.fg_norm(patched) for d in list(audit['claims'])+self.atomic_records(audit)): continue
                old_bad=Counter((c.fg_norm(d['claim']),d['status']) for d in self.atomic_records(check) if d['status']!='supported')
                new_bad=Counter((c.fg_norm(d['claim']),d['status']) for d in self.atomic_records(audit) if d['status']!='supported')
                if new_bad-old_bad or sum(new_bad.values())>=sum(old_bad.values()): continue
                keep=list(dict.fromkeys(protected+self.supported_atoms(check)))
                if (c.fg_quality(trial)['ok'] and c.fg_token_len(trial)<=min(c.FG_MAX_TOKENS,c.fg_token_len(raw)+p['max_growth'])
                    and self.retention(keep,trial)>=1.-1e-9):
                    text,check=trial,audit; edits.append(e)
            # Do not add content to unresolved/contradicted summaries. Preserve all text already accepted.
            if check['passed'] and c.fg_quality(text)['ok']:
                recovered=self.recovery(text,source,evidence,ctx,protected)
                if recovered:
                    t,q,e=recovered; oldstats=c.extractive_stats(source,raw); stats=c.extractive_stats(source,t)
                    if (c.fg_token_len(t)<=min(c.FG_MAX_TOKENS,c.fg_token_len(raw)+p['max_growth']) and stats['copy_coverage']<=oldstats['copy_coverage']+p['max_copy_growth'] and stats['copy_density']<=oldstats['copy_density']+p['max_density_growth']):
                        text,check=t,q; edits.append(e)
        quality=c.fg_quality(text); within=c.fg_token_len(text)<=c.FG_MAX_TOKENS
        decision=self.final_decision(text,check,quality,within); status=decision['publication_status']
        action='+'.join(e['action'] for e in edits) if edits else ('keep_supported' if status=='verified' else status)
        if p['mode']=='verify_only': assert text==raw and not edits
        # Audit edit offsets: span offsets refer to raw, append offset to post-patch text.
        return dict(raw_summary=raw,final_summary=text,action=action,raw_verification=before,final_verification=check,
                    claim_retention=self.retention(protected,text) if text.strip() else 0.,edits=edits,changed=text!=raw,
                    quality=quality,within_budget=within,**decision)

