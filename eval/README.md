# Evaluation set

A manually verified test set of 70 Turkish questions over the BDDK corpus in `data/processed/`. It is used to measure retrieval (recall@1, MRR) and generation (faithfulness, refusals, correct provision) per question type.

## Question types

| Type | Meaning | dev | test | total |
|------|---------|-----|------|-------|
| A | Direct: uses the regulation's wording | 10 | 5 | 15 |
| B | Customer language: shares few words with the text | 10 | 5 | 15 |
| C | Numbers, rates, durations | 10 | 5 | 15 |
| D | Validity: an old and a new provision conflict | 10 | 5 | 15 |
| E | Unanswerable: the corpus has no answer | 7 | 3 | 10 |
| | | 47 | 23 | 70 |

All answers are judged against the corpus as of **2026-11-15** (closed world: a provision counts as in force unless a document in the corpus replaces it). See `docs/validity_rules.md`.

## Files

### `testset.csv` (one row per question)

| Column | Content |
|--------|---------|
| `id` | Type letter + number, e.g. `D04` |
| `type` | `A`–`E` |
| `split` | `dev` or `test` |
| `question` | The question (Turkish) |
| `reference_answer` | A full Turkish sentence answering it; empty for type E |
| `note` | Annotator notes: interpretation choices, related questions; for type E, why the corpus has no answer |
| `draft_confidence` | `high` or `low` (with the reason in `note`) |
| `status` | `draft`, `verified`, `fixed` or `rejected` |
| `review_note` | Reviewer's comment, if any |

### `evidence.csv` (one row per quote)

| Column | Content |
|--------|---------|
| `question_id` | Links to `testset.csv` `id` |
| `doc_id` | File stem of the source document, e.g. `kanun_banka_kredi` |
| `article_no` | Article number (`MADDE X`); empty for Board Decisions (`kurul_*`), which have no articles |
| `role` | `gold` or `old` (see below) |
| `evidence_quote` | The exact sentence(s) from the source, copied verbatim |

A question can have several quotes, for example when the same rule appears in the Law and in a Regulation.

**Roles**

- `gold`: a source the answer is based on. Retrieval is scored against gold sources at **article level** (`doc_id` + `article_no`, or `doc_id` alone for a Board Decision).
- `old`: a superseded provision. It appears only in type D questions and records the provision that a system should *not* answer from. Generation is checked against it for the "correct provision" metric.

Type E questions have no evidence rows.

## Split

`split_testset.py` picks a fixed number of questions per type for the test split at random (seed 42): A 5, B 5, C 5, D 5, E 3. The remaining 47 are dev. The script refuses to run if a `split` column already exists, so the split cannot be redrawn by accident.

Rule: **tune on dev only**. The test split is used once, for the final numbers.

## How the answers were made (draft and verify)

1. Questions were drafted by Claude.
2. For each question Claude drafted the reference answer, the source article and a verbatim quote, and set `status: draft`. Uncertain drafts were marked `draft_confidence: low` with the reason.
3. `check_quotes.py` checked every quote against the chunked corpus before review.
4. Kaan reviewed every question in batches of about 10 (test split, D and E first) and set the status. Only the reviewer changes `status`.

Current state: all 70 questions are `verified`. Two are `draft_confidence: low` and were verified with that interpretation (see their `note`):

- `D14`: "yüzde 75 azaltılarak" read multiplicatively (90% × 0.25 = 22.5%), not as percentage points (90% − 75 = 15%).
- `D15`: the question is phrased around the old provision (Card Regulation `GEÇİCİ 2`, role `old`), while the gold source is the newest restructuring decision (`kurul_29.01.2026_11366`). Retrieval will likely return the old article first, which does not count as a hit.

## Scripts

| Script | Purpose |
|--------|---------|
| `check_quotes.py` | Checks that every quote appears in the cited article (whitespace normalized only), that roles, doc_ids and article numbers are valid, and that each question has the evidence its type requires. Exits with 1 on any failure. |
| `split_testset.py` | One-time dev/test split (see above). |
| `search_corpus.py` | Keyword search over the chunks (all words must match, Turkish-aware lowercasing). Used to confirm that type E questions have no answer. Substring matching, so short words can match inside longer ones. |
| `make_reading_pack.py` | Builds `reading_pack.md` (not committed): the source articles grouped by topic, for the reviewer. |

Run from the repo root:

```
.venv/Scripts/python.exe -X utf8 eval/check_quotes.py
```

## Known limitations

- The corpus is missing the 2019–2020 chain of instalment-limit decisions; questions touching it (`C11`, `D11`, `D12`, `D13`) explain this in `note`.
- The quote check normalizes whitespace only. One source (`kurul_06.03.2025_11158`) uses U+037E (Greek question mark) instead of a semicolon, so quotes from it keep that character.
- One annotator verified the set; there is no inter-annotator agreement score.
