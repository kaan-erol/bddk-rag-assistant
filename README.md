# Turkish Banking Regulation RAG Assistant

A retrieval-augmented assistant that answers questions about Turkish retail banking regulations (BDDK: credit cards, consumer loans) with **article-level citations**, and that knows **which provision is in force** when old and new rules conflict. Evaluated per question type on a manually verified test set and served with FastAPI, Streamlit and Docker Compose.

Corpus as of **15.11.2026**. Answers come only from the corpus; this is not legal advice.

## Results at a glance (test split)

| | Baseline (fixed-size chunks + dense) | Final pipeline |
|---|---|---|
| recall@1 | 0.55 | **0.75** |
| MRR@10 | 0.672 | **0.817** |
| Old provision ranked above the new one (type D) | 0.50 | **0.00** |

| Generation (Claude Haiku, mean of 3 runs) | |
|---|---|
| Cites a gold article when it is among the sources | **1.000** |
| Gives the provision in force (type D, automatic and manual check) | **1.000** |
| Correct refusal on unanswerable questions (type E) | **1.000** |
| False refusals | **0.000** |
| Faithfulness (RAGAS-style, Claude Sonnet as judge) | **0.903** |

The served configuration uses a faster reranker setting: p95 retrieval latency **33 s → 5.4 s** on CPU, MRR@10 0.817 → 0.790 on test.

## The problem

Banking regulation questions are a poor fit for a generic RAG demo:

- **Answers live in articles.** A useful answer cites "Banka Kartları ve Kredi Kartları Hakkında Yönetmelik, MADDE 22", not "page 14". Fixed-size chunks cut articles in half and lose that reference.
- **Rules change.** The BDDK Board changes limits through decisions: the minimum credit card payment was set by 10222 (2022), replaced by 10970 (2024), replaced by 11581 (2026). A retriever that returns the old decision first produces a confident, outdated answer.
- **"Newest wins" is not enough.** Reading the 22 Board Decisions showed partial replacements, exceptions, decisions that cover only electric vehicles, and time-limited restructuring windows that expire (`docs/validity_rules.md`).
- **Users don't use the regulation's words.** "Kartımın borcunu taksitlendirebilir miyim?" shares few words with the text that answers it.

## Architecture

```
                 data/raw/*.pdf (25 BDDK documents)
                          │  src/chunker.py      article-level chunks (MADDE X; Board Decisions as a whole)
                          │  src/validity.py     status, effective date, superseded_by (data/validity.csv, hand-checked)
                          ▼
             data/processed/chunks_with_validity.jsonl (177 chunks)
                          │
 question ──► BM25 (src/bm25.py) ─┐
          └─► e5 dense in pgvector ┴─► RRF at article level (src/hybrid.py)
                          │
                          ▼  cross-encoder bge-reranker-v2-m3 (src/rerank.py)
                          ▼  validity-aware ranking: a replaced provision moves below its replacement (src/validity_rank.py)
                          ▼  top 5 articles, each with a Turkish status line ("Durum: yürürlükte" / "… ile değiştirildi" / "süresi … doldu")
                 Claude Haiku (src/generate.py) ──► {answer, cited_sources, answerable}
                          │
              FastAPI POST /ask (api/main.py) ──► Streamlit UI (app/app.py)
```

- **Chunking** (`docs/chunking_rules.md`): one chunk per article; long articles split at paragraph boundaries `(1)`, `(2)`; Board Decisions split only when long. Each chunk starts with a header (document title, article, heading) so a short paragraph still says where it comes from.
- **Validity metadata** (`docs/validity_rules.md`): every chunk has `status` (`in_force`, `partially_superseded`, `superseded`, `expired`), `effective_date`, `superseded_by` and `valid_until`. Defaults come from code; the 5 relationship types above are recorded as exceptions in `data/validity.csv`, each with a quote as evidence.
- **Retrieval:** BM25 (Turkish lowercasing, 5-letter prefixes) and `multilingual-e5-base` (pgvector) are fused with reciprocal rank fusion at article level, reranked with `bge-reranker-v2-m3`, then replaced provisions are moved below their replacement. Nothing is removed: an expired provision is still the answer to "can I still apply?".
- **Generation** (`docs/generation_rules.md`): the model answers only from the 5 numbered sources, cites article numbers, follows the status lines, and starts with a fixed sentence when the sources do not answer the question. Output is structured JSON, so refusals and citations are measured in code.
- **Serving** (`docs/serving_rules.md`): models are loaded once at startup; the response contains the answer, all 5 sources (with `cited` flags and status lines) and the latency split into retrieval and generation.

Embeddings and the reranker run locally on CPU; the LLM API is used only for generation and evaluation.

## Test set

70 Turkish questions in five types (`eval/README.md`):

| Type | Meaning | dev | test |
|------|---------|-----|------|
| A | Direct: uses the regulation's wording | 10 | 5 |
| B | Customer language: shares few words with the text | 10 | 5 |
| C | Numbers, rates, durations | 10 | 5 |
| D | Validity: an old and a new provision conflict | 10 | 5 |
| E | Unanswerable: the corpus has no answer | 7 | 3 |

**Manually verified:** questions and reference answers were drafted by an LLM with a verbatim evidence quote and the source article; a script checked every quote against the corpus; every question was then reviewed and accepted, fixed or rejected by hand. All tuning was done on dev; the test split was scored once per phase, after the rules were frozen.

## Results

All numbers on the **test split** (20 questions with a gold article, 23 for generation). With 5 questions per type, one question moves a type's score by up to 0.2: read per-type numbers as indications. Full tables: `eval/results/`.

### Retrieval (one change at a time)

| Step | recall@1 | recall@5 | MRR@10 | old_above_gold (D) | p95 latency |
|------|----------|----------|--------|--------------------|-------------|
| Fixed-size chunks + dense (baseline) | 0.55 | 0.85 | 0.672 | 0.50 | 39 ms |
| Article chunks + dense | 0.70 | 1.00 | 0.825 | 0.75 | 34 ms |
| + hybrid (BM25, article-level RRF) | 0.75 | 1.00 | 0.867 | 0.75 | 40 ms |
| + cross-encoder reranker | **0.80** | 1.00 | **0.875** | 0.25 | 33.3 s |
| + validity-aware ranking (final) | 0.75 | 0.90 | 0.817 | **0.00** | 34.5 s |
| Served: reranker with 10 candidates, best part, 256 tokens | 0.70 | 0.90 | 0.790 | 0.00 | 5.4 s |

MRR@10 per type, baseline → final: A 0.750 → 1.000, B 0.622 → 1.000, C 0.650 → 0.500, D 0.667 → 0.767.

- **Article chunking** gives the largest single gain (MRR +0.15): every article is found in the top 5.
- **Hybrid search** helps type A, where the question uses the regulation's words (A: 0.867 → 1.000).
- **The reranker** is what fixes type D: old provisions above the new one drop from 0.75 to 0.25.
- **Validity-aware ranking** removes the rest (0.25 → 0.00) but costs type C: C11 and C12 use a Board Decision that is *partially* replaced, and the rule moves the whole decision below its replacements (see error analysis). The rule was fixed on dev and not changed after the test result.
- **Serving trade-off** (`docs/serving_rules.md`): scoring only the best part of 10 candidates at 256 tokens is 6× faster. The setting was chosen on dev by a rule fixed beforehand (lowest p95 among settings within 0.02 MRR of the full pipeline); on test it costs 0.027 MRR, mostly A02. recall@5, which decides what the answering model sees, is unchanged.

### Generation

Claude Haiku with the top 5 articles of the final pipeline; each metric is the mean over 3 runs (the model does not accept a `temperature`).

| Metric | Overall | A | B | C | D | E |
|--------|---------|---|---|---|---|---|
| `citation_hit` | 0.900 | 1.000 | 1.000 | 0.600 | 1.000 | – |
| `citation_hit_given_gold` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | – |
| `correct_provision` (automatic) | 1.000 | – | – | – | 1.000 | – |
| `correct_provision` (manual, 15 answers) | 1.000 | – | – | – | 1.000 | – |
| `correct_refusal` | 1.000 | – | – | – | – | 1.000 |
| `false_refusal` | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | – |
| `refusal_format_mismatch` | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| `faithfulness` | 0.903 | 0.850 | 0.946 | 0.974 | 0.871 | – |

- **Every citation miss is a retrieval miss.** When a gold article was among the sources, the model cited it (dev and test).
- **A retrieval miss did not become a hallucination.** On C11 and C12 the gold article was not in the top 5; the model refused in all runs instead of inventing a number.
- **The status lines work.** All 15 type D answers give the provision in force, checked automatically and by reading each answer.
- **Faithfulness** is the RAGAS method (claims → verdicts against the sources) implemented with the Anthropic SDK, because the `ragas` package requires LangChain. The judge (Claude Sonnet) is stricter than correctness: it rejects claims about "now" (the sources hold no date) and slightly over-general restatements of a rule. On dev it also caught a real contradiction that the citation metric missed (D13, in one of the two runs where it occurred).
- **Cost:** about $5.5 for all of phase 4 (answers ≈ $0.6, judge ≈ $4.9); one answer costs about $0.001.

## Error analysis

Eight questions, chosen to cover every stage where the system failed or nearly failed. Per question: what happened, why, and what would fix it.

| Question | Split | Stage | Failure | Cost in the metrics |
|----------|-------|-------|---------|---------------------|
| C11, C12 | test | validity ranking | gold decision pushed out of the top 5 | `citation_hit` C 0.600; model refused |
| A02 | test | serving reranker | answer sentence beyond 256 tokens | rank 1 → 10 in the served setting |
| D05 | dev | validity ranking (served setting) | old decision ranked first | `old_above_gold`; answer still correct |
| D13 | dev | generation + judge | answer opens with "Hayır" but concludes "Evet" | caught in 1 of 2 wrong runs |
| A02, B09 | test, dev | generation | rule stated more generally than the source | faithfulness 0.50 / 0.63–0.71 |
| D08 | dev | judge | claims about "now" counted as unsupported | faithfulness 0.78–0.80 |
| E10 | dev | generation | refusal without the fixed sentence | `refusal_format_mismatch` 1 of 141 |

**C11, C12: the validity rule moves a whole decision.** Both answers are in Board Decision 8198 (2019): 12 months as the general instalment limit, 9 months for corporate cards. Four later decisions change *some* of its items (furniture, phones, travel), so 8198 is `partially_superseded`, and the validity rule moves it below each replacement that is also retrieved. Before the rule both questions were at rank 1; after it C11 fell to 6 and C12 out of the top 10. The answering model did the right thing with what it got: it refused in all 3 runs instead of inventing a limit. Interestingly, the served setting (shorter reranker input) puts C12 back at rank 5, and the served API then answers it correctly ("en fazla dokuz aya kadar", citing 8198, and noting the later changes do not touch corporate cards). *Fix:* split Board Decisions into their items, so only the replaced item moves; the rule was fixed on dev and deliberately not changed after the test result.

**A02: the answer is at the end of a long paragraph.** The answer ("gecikme faizi dışında bir yükümlülük altına sokulamaz") is in Law MADDE 24, part 1, starting at token 342 of 430. The full pipeline (512 tokens) ranks it first; the served reranker reads only 256 tokens and ranks it 10th, which is most of the test MRR lost by the faster setting. *Fix:* split long articles into shorter parts for the reranker (sentence windows), or keep 512 tokens for parts the first stage ranked highly.

**D05: the same rule, through a chain; a correct answer anyway.** "Yenilenmiş cep telefonu kaç ay taksit?" The gold 10479 (12 months, no amount limit) replaced the old 9993 (12 months only up to 5.000 TL). In the served setting the reranker returns 9993, 10479, 11582, 11022. The validity rule first moves 9993 below 10479, as intended. But 10479 is itself `partially_superseded` by 11022, which changed only the *consumer loan* maturity for phones, not the card instalments; so the rule then moves the whole of 10479 below 11022, back past 9993. Final order: 9993, 11582, 11022, 10479. Same root cause as C11/C12, plus an order effect: each move is made once, in the original order, so a later move can undo an earlier one. Because both decisions are in the top 5 with their status lines ("10479 … ile değiştirildi" on 9993), the model answered from 10479 in the served API as well as in all 3 phase 4 runs. This is why the dev increase in `old_above_gold` (0.10 → 0.30) was accepted for serving: the status lines are a second line of defence after ranking. *Fix:* the item-level split above; a rule that never moves a chunk above one of its own replaced chunks.

**D13: a wrong first word that a citation check cannot see.** "KKTC'deki otel ve uçak harcamalarında taksit yapılabilir mi?" The correct answer is yes: 10631 bans instalments for travel abroad and 10654 makes an exception for KKTC. In 2 of 3 runs the model opened with "Hayır" and then quoted the exception correctly. Both runs cite the gold decision, so `citation_hit` and `correct_provision` count them as correct. Faithfulness caught run 1 (the claim "KKTC harcamalarında taksitlendirme uygulanmamaktadır" was rejected) but not run 3, where the claim extraction kept only the correct conclusion. *Fix:* check the answer's first sentence (yes/no) against the reference answer for yes/no questions; ask the model for a short `verdict` field before the explanation.

**A02, B09: over-general restatements.** On A02 the model writes that the cardholder can be charged "yalnızca" late interest; the judge rejects this in all 3 runs because Law MADDE 8 also allows closing the card. On B09 ("limit aşım cezası alınabilir mi?") the answer is correct ("Hayır"), but it presents the conditions of one alternative in Regulation 17(5)(f) (20% of the limit, closed next period, twice a year) as general conditions. Both are legally close but not exactly what the source says. *Fix:* a prompt rule to keep conditions attached to the case they belong to; this was not tuned, to keep the prompt fixed after dev run 1.

**D08: the strict judge.** "Yapılandırma için şu anda başvurabilir miyim?" The answer ("Hayır, 11366'nın süresi 29.04.2026'da doldu") is correct, but the judge rejects "şu anda başvurulamaz" (the sources hold no current date) and "en son karar 11366'dır" (the sources do not say no later decision exists). This was a deliberate choice: the strict judge is the standard RAGAS definition, and the answering model in phase 4 had no date either. The served API now tells the model "Kaynaklar 15.11.2026 itibarıyla günceldir", which makes the first claim inferable.

**E10: right decision, wrong format.** "Taşıt kredisi faiz oranları şu anda ne kadar?" was refused correctly in all runs, but in run 3 the answer started with a garbled word ("Bese kaynaklarda …") instead of the fixed refusal sentence. The served API now adds the fixed sentence in code whenever `answerable` is false.

**What the errors have in common.** Ranking failures come from the unit of text: a whole Board Decision (C11, C12, D05) or a whole paragraph (A02) is too coarse. Generation failures are not hallucinated facts but imprecise framing (a wrong yes/no, a condition stated too generally), which citation-based metrics do not see and an LLM judge sees only some of the time.

## Running it

Requirements: Docker, an Anthropic API key.

```
cp .env.example .env        # fill in POSTGRES_PASSWORD and ANTHROPIC_API_KEY
docker compose up --build
```

- UI: http://localhost:8501
- API: `POST http://localhost:8000/ask` with `{"question": "..."}`; docs at http://localhost:8000/docs

The first start builds the images, downloads the two local models (~3.3 GB, kept in a Docker volume) and embeds the corpus: about 5–10 minutes, depending on the connection. Later starts take about a minute. Tested from a clean clone.

The corpus PDFs are not committed; `data/sources.md` lists every document with its URL. The processed chunks in `data/processed/` are enough to run the service.

### Reproducing the evaluation

With a local Python 3.12 environment (`pip install -r requirements.txt`) and the `db` service running:

```
python -m eval.run_experiment --name full_pipeline --chunks data/processed/chunks_with_validity.jsonl --retriever hybrid_article --rerank --validity --split dev
python -m eval.report_test               # retrieval, test split
python -m eval.evaluate_generation --split dev --runs 3   # 47 API calls per run
python -m eval.faithfulness --split dev --runs 3          # judge calls, ~$0.03 per answer
python -m eval.report_generation
```

Run files for every experiment are committed in `eval/runs/`; experiments are logged to MLflow.

## Repository

```
src/     chunker, validity metadata, BM25, dense, hybrid, reranker, validity ranking, generation, pipeline
eval/    test set, evidence quotes, evaluation scripts, run files, results tables
docs/    the rules decided before each phase (chunking, validity, evaluation, generation, serving)
api/     FastAPI service          app/   Streamlit UI
data/    sources list, validity exceptions, processed chunks
```

## Limitations

- **Small test set:** 20 retrieval and 23 generation questions on test; differences of one question per type are not significant.
- **One annotator** verified the test set; there is no inter-annotator agreement.
- **Closed world:** a provision counts as in force unless a document in the corpus replaces it. The corpus has 25 documents and known gaps (the 2019–2020 instalment decisions, three referenced decisions; `data/sources.md`).
- **Frozen as of 15.11.2026:** statuses are computed for that date; a provision that expires later still shows as in force.
- **Board Decisions are one unit:** a partially replaced decision moves as a whole in the validity ranking, which costs C11 and C12.
- **Strict faithfulness judge:** an LLM judge, not validated against human labels; claims about "now" count as unsupported.
- **Served numbers differ from measured ones:** phase 4 was measured with the full-pipeline sources and without the as-of date line the service adds.
- **CPU latency:** about 5 s retrieval plus 2–7 s generation per question; one request retrieves at a time.
- One chunk of 177 is longer than e5's 512-token limit; its last 38 tokens are not embedded.

## Future work

- Split Board Decisions into individual provisions, so only the replaced provision moves (C11, C12, D05), and make the validity rule independent of the order of moves.
- Shorter reranker windows for long paragraphs, so a 256-token reranker still reads the end of a paragraph (A02).
- A yes/no check of the answer's first sentence for yes/no questions (D13).
- Validate the faithfulness judge against a sample of human labels.
- Reuse the stored embeddings at startup instead of re-embedding.
- Authentication and rate limiting for the API; more than one request at a time.
- Caching of repeated questions; a larger corpus (all retail banking regulations, with automatic updates).
- Agents or complaint triage built on the same retrieval.

## License

Copyright (C) 2026 Kaan Erol. Licensed under the GNU Affero General Public License v3.0 (`LICENSE`), the same license as PyMuPDF, which the chunker uses to read the PDFs.

The regulation texts in `data/processed/` are official BDDK and legislation texts (see `data/sources.md`). The local models keep their own licenses: `multilingual-e5-base` (MIT) and `bge-reranker-v2-m3` (Apache-2.0).

## References

- Es et al., *RAGAS: Automated Evaluation of Retrieval Augmented Generation*, 2023 (faithfulness method).
- Cormack et al., *Reciprocal Rank Fusion outperforms Condorcet and individual rank learning methods*, SIGIR 2009.
