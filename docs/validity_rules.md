# Validity rules

These rules decide which provisions are in force. They were decided before writing `src/validity.py`. Each rule lists the reason.

## Why "the newest decision wins" is not enough

Reading the 22 Board Decisions showed five kinds of relationships between provisions:

| Relationship | Example | Does the newest win? |
|---|---|---|
| Full replacement | Minimum payment: 10222 → 10970 → 11581 | Yes |
| Partial replacement | 9322 and 9646 change the installment period of some spending types set by 8198; the rest of 8198 stays | No, 8198 is still partly valid |
| Exception | 10654 makes an exception (KKTC) to 10631 | No, both are valid |
| Different scope | 10880 and 11158 are newer than 9646 but cover only electric vehicles; 9646 covers all vehicles | No, 9646 still applies to other vehicles |
| Time-limited window | Restructuring decisions 10972, 11240, 11366 each allow applications only within a period after the decision date | No, the newest may have expired too |

Also:
- 11364 sets new housing loan ratios and says that 10656 continues to apply on top of them.
- 2022–2023 decisions refer to article 12/A of the old credit regulation (2006), which was repealed. MADDE 18(2) of the new regulation says references to the old one count as references to the new one, so these references do not make a decision invalid.

## Fields added to every chunk

| Field | Values | Meaning |
|---|---|---|
| `effective_date` | `YYYY-MM-DD` | Date the provision starts to apply |
| `status` | `in_force`, `partially_superseded`, `superseded`, `expired` | See rules below |
| `superseded_by` | list of chunk ids | Chunks that replace this chunk fully or partly |
| `valid_until` | `YYYY-MM-DD` or empty | End of a time-limited provision |
| `validity_notes` | text | Short explanation, e.g. which part was replaced |

## Rules

1. **Level of detail: medium.** The fields above, no typed relationship graph.
   *Why:* enough to filter in Phase 3 and to explain errors, without the extra manual work of typing every relationship.
2. **Statuses**
   - `superseded`: every provision in the chunk is replaced by later chunks.
   - `partially_superseded`: some provisions in the chunk are replaced; `validity_notes` says which.
   - `expired`: `valid_until` is before the as-of date (rule 5).
   - `in_force`: everything else.
   Exceptions, different scope and decisions that continue alongside each other do **not** change status: both chunks stay `in_force`, and the note explains the relationship. The generation step resolves them using dates and text.
   *Why:* partial replacement is common in this corpus; marking it separately keeps the still-valid part available and makes error analysis clear.
3. **Status is set per chunk.** Parts of the same article or decision can have different statuses.
4. **`effective_date` is the date the provision comes into force.**
   - Board Decisions: the decision date, unless the text gives another date for a provision (e.g. 11365 item 3: `1/4/2026 tarihinden itibaren`).
   - Laws and regulations: the date in the document's "Yürürlük" article (e.g. the credit regulation: 1/1/2024; its MADDE 9(4): 1/7/2024).
   *Why:* this is the legally correct date. The publication date can be days or months earlier.
5. **As-of date: 2026-11-15**, the date the corpus was frozen. A chunk with `valid_until` before this date is `expired`.
   *Why:* the test set and experiments must give the same result every time they run. The README will say "corpus as of 15.11.2026".
6. **Closed world.** Status is decided only from documents in the corpus. If nothing in the corpus replaces a provision, it is `in_force`. Known gaps (see `data/sources.md`) go into `validity_notes` and the README limitations.
   *Why:* consistent and defensible; the test set is written under the same assumption.
7. **Consolidated texts are current.** The law and the regulations are consolidated versions; amendment tags inside them do not make an article superseded.
8. **A Board Decision does not supersede the regulation article it is based on.** E.g. the card regulation MADDE 22 lets the Board set the minimum payment; the decisions that set it and the article itself are all `in_force`.
9. **One-off restructuring campaigns without a deadline are `expired`.** If a restructuring provision gives no application period but covers only debts that existed on a past date (e.g. 10972 credit card part, card regulation GEÇİCİ 2), it is treated as ended.
   *Why:* it can no longer apply to anyone who did not qualify on that date; treating it as `in_force` would let the assistant offer a 2016 or 2024 campaign as current.
10. **A chunk is `superseded` only if every provision in it is explicitly replaced.** A provision that no later decision mentions keeps the chunk `partially_superseded` (e.g. 10222: minimum payment and general maturity are replaced, the restructuring rule for older loans is not).
    *Why:* follows rule 6 (closed world); we do not guess that a provision lapsed.
11. **Mixed dates inside one chunk: the latest date is the chunk's `effective_date`.** The other dates go into `validity_notes` (e.g. card regulation MADDE 27/A, credit regulation MADDE 9 part 2).
    *Why:* from that date on, everything in the chunk is in force; the field cannot hold several dates.

## Where the data lives

- **Defaults in code:** `status = in_force`, `effective_date` = decision date (Board Decisions) or the document's in-force date (laws and regulations), other fields empty.
- **Exceptions in `data/validity.csv`:** one row per chunk that differs from the defaults, with an `evidence` column quoting the text that justifies it. Drafted by Claude, every row checked and approved by Kaan.
- **`src/validity.py`** reads `data/processed/chunks.jsonl` and `data/validity.csv` and writes the chunks with the validity fields. The chunker stays purely structural.

## Use in retrieval (phase 3)

Decided by Kaan after a dry run of the options on the dev split (`src/validity_rank.py`):

- **Rule:** a chunk with status `superseded` or `partially_superseded` is moved directly below its replacement (`superseded_by`, compared at article level), but only if the replacement is also in the ranked list. Applied last, to the final ranking (after reranking).
- **Nothing is removed.** Removing `superseded` + `expired` chunks was tried in the dry run and dropped: the gold source of D08, D09 and D15 is `kurul_29.01.2026_11366`, which is `expired`. Questions like "can I still apply?" are answered by the expired provision itself ("no, the application period ended on 29.04.2026"), so it must stay retrievable. Whether a provision is still valid is for the generation step to say, using the status metadata.
- **`expired` chunks are not moved.** They have no replacement; they are simply no longer valid.
- **Known risk:** `partially_superseded` chunks still contain provisions in force. `C11` and `C12` (test split) use `kurul_11.01.2019_8198` (partially superseded) as gold; if one of its replacements is retrieved too, 8198 moves below it. The test run will show whether this costs anything.
  **Test result:** it did. 8198 has four replacements, and on the test split C11 fell from rank 1 to 6 and C12 out of the top 10, while old_above_gold dropped from 0.250 to 0.000. The rule was not changed after seeing this, to keep the test split clean; splitting Board Decisions into individual provisions (so only the replaced provision moves) is listed as future work.

Dry run on the dev reranker run (recall@1 / MRR@10 / old_above_gold): no rule 0.750 / 0.844 / 0.300; remove superseded + expired 0.750 / 0.827 / 0.100 (D08, D09 lost); below replacement, superseded only 0.775 / 0.860 / 0.200; **below replacement, superseded + partially superseded 0.825 / 0.885 / 0.100**.
