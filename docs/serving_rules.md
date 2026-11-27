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

## Results on dev (phase 5)

All 8 settings on the dev split (40 scored questions), local CPU, 10 threads. Run files: `eval/runs/serving_c<candidates>_<all|best>_<max_length>.jsonl`.

| Setting | recall@1 | MRR@10 | old_above_gold | p95 latency (s) |
|---------|----------|--------|----------------|-----------------|
| c20_all_512 (full pipeline) | 0.825 | 0.885 | 0.100 | 33.2 |
| c20_all_256 | 0.875 | 0.915 | 0.300 | 17.3 |
| c20_best_512 | 0.825 | 0.885 | 0.100 | 19.0 |
| c20_best_256 | 0.875 | 0.915 | 0.300 | 9.9 |
| c10_all_512 | 0.825 | 0.888 | 0.100 | 21.7 |
| c10_all_256 | 0.875 | 0.917 | 0.300 | 11.9 |
| c10_best_512 | 0.825 | 0.888 | 0.100 | 10.5 |
| **c10_best_256** | 0.875 | 0.917 | 0.300 | **5.3** |

**Choice:** every setting is within 0.02 of the full pipeline's MRR@10, so the rule picks the lowest p95: **c10_best_256** (10 candidates, best part only, `max_length` 256), about 6× faster than the full pipeline.

**Known trade-off: validity ranking.** With `max_length` 256, `old_above_gold` on dev rises from 0.100 to 0.300 (2 more of 10 type D questions):
- D05: the old decision 9993 moves to rank 1, the gold article falls from rank 3 to 4.
- D08: the gold article moves up from rank 3 to 2, but an old decision is now above it.

Almost all of the difference comes from `max_length`; 10 candidates and the best part only barely change the ranking. In both questions the gold article stays in the top 5 sources, so the answering model still sees the old and the new provision with their status lines (in phase 4 it chose the provision in force in every type D answer). Kaan kept the selection rule as fixed before the results were seen, rather than adding a validity condition after seeing them; the README reports this trade-off.

## Result on test (phase 5)

The chosen setting scored once on the test split (20 scored questions), next to the full pipeline. Full table: `eval/results/retrieval_test.csv` (`python -m eval.report_test`).

| Setting | recall@1 | recall@5 | MRR@10 | old_above_gold | p95 latency (s) |
|---------|----------|----------|--------|----------------|-----------------|
| full pipeline (phase 3) | 0.750 | 0.900 | 0.817 | 0.000 | 34.5 |
| serving (c10_best_256) | 0.700 | 0.900 | 0.790 | 0.000 | 5.4 |

- MRR@10 is 0.027 lower on test (on dev it was 0.032 higher): the dev gain did not carry over, which is expected with 20 test questions.
- Changed ranks: A02 falls from 1 to 10 (the only large loss), C10 from 1 to 2; C09 rises from 3 to 1, and C12 enters the top 5 (rank 5, missing before).
- recall@5, which decides what the answering model sees, is the same (0.900), and no old provision is ranked above the gold article on test.

## The `/ask` endpoint (phase 5)

Decided by Kaan before the API code was written.

- **Retrieval:** the setting chosen above (c10_best_256), built by the same `src/pipeline.py` code as the experiments. The chunks are embedded into pgvector again at every start (about a minute): simple, and the corpus is small and fixed. Reusing an existing table is future work.
- **As-of date:** the user message starts with "Kaynaklar 15.11.2026 itibarıyla günceldir." The validity statuses are computed as of that date, so the model can say what holds "now" without contradicting them. Phase 4 was measured without this line; the README states the difference.
- **Refusal format:** when the model sets `answerable` to false but leaves out the fixed sentence (the E10 case in `docs/generation_rules.md`), the service adds it to the start of the answer. The model's short note on what the sources do cover is kept.
- **Response:** `answer`, `answerable`, all 5 sources the model received (number, name, status line, text, `cited`) and latency (`retrieval_ms`, `generation_ms`, `total_ms`).
- **One question at a time:** retrieval uses one database connection and one reranker, so a lock lets only one request retrieve at a time. Enough for a demo; scaling, authentication and rate limits are future work.
