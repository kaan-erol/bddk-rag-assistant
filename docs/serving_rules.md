# Serving rules

Rules for serving the assistant (phase 5). Decided by Kaan before the serving code was written.

## Reranker latency experiment

The full phase 3 pipeline (hybrid with article-level RRF → cross-encoder reranker → validity-aware ranking) takes about 30 s per question on CPU, almost all of it in the reranker: it scores every part of the top 20 candidate articles (about 33 parts) at up to 512 tokens each. That is too slow for an interactive service, so we measure faster reranker settings on dev.

**Settings measured** (one change from the full pipeline each, plus their combinations):

| Change | Full pipeline | Faster setting | Risk |
|--------|---------------|----------------|------|
| Candidates | 20 articles | 10 articles | a gold article ranked 11–20 by the first stage can no longer be moved up |
| Parts per article | all parts | only the part the first stage ranked highest | the answer may sit in another part of the article |
| `max_length` | 512 tokens | 256 tokens | the end of long parts is not read (median part is about 229 tokens) |

Every combination of the three changes is measured: 7 settings plus the full pipeline. Everything else (first stage, validity-aware ranking, metrics) stays as in phase 3 (`docs/eval_rules.md`). Embeddings and the reranker run locally: no API calls.

**Selection rule (fixed before any result is seen):** among the settings whose dev MRR@10 is at most **0.02** below the full pipeline (0.885), choose the one with the lowest **p95 latency**. If none qualifies, keep the full pipeline.

**Test split:** only the chosen setting is scored on test, once, and added next to the phase 3 test table as the serving configuration. The choice is made on dev only.

**Phase 4 results** were measured with the sources of the full pipeline. They are not re-run; the README states which retrieval setting the service uses and how its retrieval numbers differ.
