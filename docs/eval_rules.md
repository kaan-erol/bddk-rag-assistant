# Retrieval evaluation rules

Rules for scoring retrieval on the test set (`eval/testset.csv`, `eval/evidence.csv`). Decided by Kaan before any experiment was run. All experiments in phase 3 use these rules unchanged.

## 1. Unit of ranking: the article

- Gold sources are at article level: `doc_id` + `article_no`, or `doc_id` alone for a Board Decision (`kurul_*`), which has no articles.
- A retriever returns a ranked list of chunks. Before scoring, each chunk is mapped to its article (`kanun_banka_kredi:3:1` and `kanun_banka_kredi:3:2` both become `kanun_banka_kredi` article `3`).
- Each article appears once in the ranked list, at the position of its highest-ranked chunk. Later chunks of the same article are dropped.
- Only the top **10** articles are scored. An article ranked below 10 counts as not retrieved.

## 2. Which questions are scored

- recall@k and MRR are computed over types **A–D** (60 questions).
- Type **E** (10 questions) has no gold source and is excluded from retrieval metrics. It is measured in phase 4 as the correct refusal rate.

## 3. Hit and rank

- A question can have several gold articles (often the same rule in the Law and in the Card Regulation).
- A question is a hit if **any** of its gold articles is retrieved.
- The rank of a question is the position of its highest-ranked gold article (1 = first).

## 4. Metrics

Each metric is reported overall (A–D) and per type (A, B, C, D), on the dev split during tuning and on the test split once at the end.

| Metric | Per question | Reported |
|--------|--------------|----------|
| `recall@1` | 1 if rank = 1, else 0 | mean |
| `recall@5` | 1 if rank ≤ 5, else 0 | mean |
| `mrr@10` | 1 / rank if rank ≤ 10, else 0 | mean |
| `old_above_gold` | type D only, see below | share of questions |
| `latency_ms` | wall-clock time of one retrieval call | mean and p95 |

`recall@5` is a helper: it separates "the right article is not found at all" from "it is found but ranked low".

## 5. `old_above_gold` (type D)

For a type D question, the old articles are the ones with role `old` in `evidence.csv`.

- An article that is both gold and old for the same question (e.g. `D14`, `kurul_24.08.2023_10656`, which has both a provision still in force and a superseded one) counts as gold only.
- A question with no old article left after this rule is excluded from the metric.
- `old_above_gold` = 1 if an old article is in the top 10 **and** either it is ranked above the best gold article or no gold article is in the top 10. Otherwise 0.
- Reported as the share of the remaining D questions. Lower is better.

## 6. Latency

- Measured with `time.perf_counter()` around the retrieval call only (query embedding + search + fusion + reranking, whichever the experiment uses).
- Model loading and database connection happen before timing starts.
- Reported in milliseconds, mean and p95, on the machine stated in the results table.

## 7. Fixed-size baseline

The baseline must differ from article chunking only in where the text is cut (`src/fixed_chunker.py`):

- **Source text:** the cleaned article texts from `chunks.jsonl` (header line removed), joined document by document. Same cleaning as the article chunks; windows never cross document boundaries.
- **Size:** 200 words with 50 words of overlap (a new window every 150 words). 156 chunks, close to the 177 article chunks.
- **No header line.** So the step from baseline to article chunking measures "article boundaries + article header" together.
- **Mapping to an article:** a chunk counts as the article that holds most of its words; on a tie, the earlier article. 84 of 156 chunks touch more than one article; all of them are listed in the chunk's `articles` field, but only the majority article is scored.
