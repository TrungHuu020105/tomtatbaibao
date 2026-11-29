# HybriNews AI EN — C3 offline demo
H7 adaptive (20/60/20, 768 tokens) → D768-70K epoch 3 (142 tokens) → FactGuard V3 Adaptive + both feedback routes (max 2 rounds).
Chosen by project owner for demo. NB12 FULL 400 validation articles; local_pass=False, feedback_pass=False, deployment_approved=False. No scored human audit; one historical manifest missing. Technical export does not certify production. Verification means source support, not real-world truth.

Install the appropriate PyTorch for your GPU/Python, then `pip install -r requirements.txt`. BF16 GPU required for parity; CPU FP32 optional, not quality-validated. No Drive, HF connection, corpus, Spark, reference, training or F4 runtime needed. One engine per process; reuse and do not fork initialized CUDA.

```python
from ai_engine import HybriNewsPipeline
engine = HybriNewsPipeline(device="cuda")
r = engine.summarize("The complete English article body goes here.")
if r["display_eligible"]:
    print(r["final_summary"])
    if r["display_requires_notice"]:
        print(r["notice"])
else:
    print("Manual review required")
```
`publishable`/`internal_gate_pass` indicates strict internal source support only, not production approval. `usable_with_caution` is not verified; never remove its notice. Review-only text is preserved in `candidate_summary` for authorized audit, never render that or `raw_summary` as public fallback. `verification_status` compatible labels: VERIFIED, USABLE_WITH_CAUTION, REVIEW_REQUIRED. `publication_status` is the exact NB12 status. `evidence` is the initial H7 input; `selected_evidence` is the final feedback input. Trace may contain article text: avoid logging it publicly. No online training.

Batch: `engine.summarize_many([{"record_id":"news-1","document_text":"..."}])`. Pass full clean English article body. Use unique IDs and upstream language checks. CLI: `python -m ai_engine --input articles.jsonl --output results.jsonl --device cuda --batch 8`.
