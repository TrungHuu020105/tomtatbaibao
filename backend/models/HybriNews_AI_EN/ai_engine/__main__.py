
"""Offline CLI: python -m ai_engine --input articles.jsonl --output results.jsonl"""
import os
os.environ['HF_HUB_OFFLINE']='1'
os.environ['TRANSFORMERS_OFFLINE']='1'
import argparse, json, time
try:
    import resource
except ImportError:
    resource=None
import torch
from .pipeline import HybriNewsPipeline
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--input',required=True)
    p.add_argument('--output',required=True)
    p.add_argument('--bundle',default=None)
    p.add_argument('--device',choices=['cuda','cpu'],default='cuda')
    p.add_argument('--batch',type=int,default=8)
    p.add_argument('--benchmark-json',default=None)
    args=p.parse_args()
    started=time.perf_counter()
    engine=HybriNewsPipeline(bundle=args.bundle,device=args.device,gen_batch=args.batch,chunk_size=args.batch)
    loaded=time.perf_counter()
    with open(args.input,encoding='utf-8') as fi,open(args.output,'w',encoding='utf-8') as fo:
        rows=[]
        for line in fi:
            if not line.strip(): continue
            rows.append(json.loads(line))
            if len(rows)>=args.batch:
                for r in engine.summarize_many(rows): fo.write(json.dumps(r,ensure_ascii=False,allow_nan=False)+'\n')
                fo.flush(); rows=[]
        if rows:
            for r in engine.summarize_many(rows): fo.write(json.dumps(r,ensure_ascii=False,allow_nan=False)+'\n')
    if args.benchmark_json:
        with open(args.benchmark_json,'w',encoding='utf-8') as f:
            json.dump({'load_seconds':loaded-started,'inference_seconds':time.perf_counter()-loaded,'peak_rss_mib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/(1024**2 if os.sys.platform=='darwin' else 1024) if resource else None,'cuda_reserved_gib':torch.cuda.memory_reserved()/2**30 if args.device=='cuda' else None},f)
if __name__=='__main__': main()
