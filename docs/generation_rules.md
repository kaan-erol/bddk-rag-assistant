# Generation rules

Rules for turning retrieved sources into an answer (phase 4). Decided by Kaan before the generation code was written.

## Model

- Claude Haiku 5.5 (`claude-haiku-5-5`) via the Anthropic API.
- `temperature` cannot be set on this model (non-default values are rejected), so answers can differ between runs. Faithfulness is therefore averaged over 2–3 runs.

## Input to the model

1. **Sources:** the top **5** articles of the final retrieval pipeline (hybrid with article-level RRF → cross-encoder reranker → validity-aware ranking). On dev the gold article is in the top 5 for 97.5% of the scored questions.
   *Why:* questions with two gold sources (Law + Card Regulation) and type D questions (old and new provision) need more than one source; with Haiku the extra tokens cost almost nothing.
2. **Each source is numbered** (`[1]` … `[5]`) and starts with:
   - its name: document title and article (`Banka Kartları ve Kredi Kartları Hakkında Yönetmelik – MADDE 22`) or Board Decision number and date (`01.10.2026 tarihli ve 11581 sayılı Kurul Kararı`);
   - **a status line in Turkish** built from the validity metadata (`docs/validity_rules.md`):
     - `in_force` → `Durum: yürürlükte`
     - `superseded` → `Durum: <date> tarihli ve <no> sayılı Kurul Kararıyla değiştirildi`
     - `partially_superseded` → `Durum: bazı hükümleri <date> tarihli ve <no> sayılı Kurul Kararıyla değiştirildi`
     - `expired` → `Durum: süresi <date> tarihinde doldu`
   *Why:* the model should not have to guess which provision is in force; the validity work of phase 1 is passed on explicitly.
   Then the full text of every part of the article.

## Instructions (system prompt, written in English, answer in Turkish)

- Answer only from the sources; no outside knowledge, no advice that is not in the sources.
- Cite the source of every claim by its name and article (e.g. `(Banka Kartları ve Kredi Kartları Hakkında Yönetmelik, MADDE 22)`).
- If sources conflict, use the provision that is in force (status line) and the most recent one; say that the older provision was changed if it helps the user.
- An expired or replaced provision is an answer ("Hayır, süresi doldu"), not a missing answer. *Added after dev run 1: on D08 the model refused although it had found that the decision had expired.*
- If the sources do not answer the question: start with the fixed sentence **"Bu sorunun cevabı mevcut BDDK kaynaklarında bulunmuyor."** and then say briefly what the sources do cover.
- Answer in Turkish.

## Output: structured JSON

The model returns, through the API's structured output format:

| Field | Type | Meaning |
|-------|------|---------|
| `answer` | string | The Turkish answer, with citations in the text |
| `cited_sources` | list of integers | Numbers (`1`–`5`) of the sources the answer relies on; empty if none |
| `answerable` | boolean | `false` if the sources do not answer the question |

*Why:* type E refusals (`answerable == false`) and type D provision choice (`cited_sources` contains the gold article, not only the old one) can be measured in code instead of parsing free text.

## Evaluation rules (phase 4)

Decided by Kaan before the evaluation script was written.

**Input:** the sources are the top 5 articles of the frozen phase 3 run `eval/runs/full_pipeline.jsonl` (retrieval is not re-run). For every question we record whether a gold article is among the 5 sources (`gold_in_sources`). Gold and old articles come from `eval/evidence.csv`, with the same rule as retrieval: an article that is both gold and old counts as gold only.

**Cited articles:** the numbers in `cited_sources` are mapped back to the articles of the sources given to the model. Numbers outside 1–5 are ignored and counted.

| Metric | Questions | Per question |
|--------|-----------|--------------|
| `citation_hit` | A–D, all | 1 if a cited article is a gold article |
| `citation_hit_given_gold` | A–D with `gold_in_sources` | same, only where the model could cite gold |
| `correct_provision` | D | same as `citation_hit` (old articles may also be cited, e.g. to say they were changed) |
| `correct_refusal` | E | 1 if `answerable == false` |
| `false_refusal` | A–D with `gold_in_sources` | 1 if `answerable == false` |
| `refusal_format_mismatch` | all | 1 if `answerable == false` but the answer does not start with the fixed sentence, or the reverse |
| `faithfulness` | A–D with `answerable == true` | share of the answer's claims supported by the sources (see below) |

- **Manual check of type D:** the automatic `correct_provision` only checks the citation. Kaan also reads the type D answers of the test split and marks each one correct or wrong; that result is reported next to the automatic one.
- **Runs:** answers differ between runs (no `temperature`), so each metric is the mean over 3 runs, reported overall and per type, on dev while developing and once on test at the end.

## Faithfulness (phase 4)

Decided by Kaan before the faithfulness code was written.

**Method:** the RAGAS faithfulness method, implemented in our own code with the Anthropic SDK (no `ragas` package: it requires `langchain`, `langchain-core`, `langchain-community` and `langchain_openai`, and this project uses no LangChain). Two steps per answer:

1. **Claims:** the judge splits the answer into short, self-contained claims.
2. **Verdicts:** the judge decides for each claim whether it can be inferred from the 5 sources the answering model received (same text, same numbering): supported or not.

`faithfulness` = supported claims / all claims, per answer. It is averaged over answers per run, then over the 3 runs, overall and per type.

- **Judge model:** Claude Sonnet 5.5 (`claude-sonnet-5-5`), a stronger model than the one that wrote the answers, so the answering model does not grade itself.
- **Which answers:** types A–D where `answerable == true`. Refusals (type E, or any `answerable == false`) have no claims to check.
- **Strict judge:** the judge gets only the sources: no as-of date and no statement that the sources are the whole corpus. Decided by Kaan after a trial on 3 dev answers: on D08 the judge rejected "şu anda yararlanılamaz" (the sources hold no current date) and "en son karar 11366'dır" (the sources do not say no later decision exists). Kept strict because (1) it is the standard RAGAS definition, (2) the answering model does not receive the date either, so such claims are inferences beyond its input, and (3) a looser judge would also go easier on types A–C. Expected effect: lower faithfulness on type D, explained in the error analysis. Phase 5 option: pass the as-of date to the answering model.
- **Wording:** the README calls this "RAGAS-style faithfulness" and cites the RAGAS paper, because the `ragas` package itself is not used.

## Known issue: refusal format

In dev run 3, E10 was refused correctly (`answerable == false`) but the answer did not start with the fixed sentence (1 of 141 dev answers, `refusal_format_mismatch` 0.007). Kept as is so the metric shows the model's real behaviour. Phase 5 option: when `answerable == false`, add the fixed sentence in code instead of relying on the model.

## Results (phase 4)

Test split (23 questions), mean over 3 runs; the prompt and the judge were frozen before the test split was run. Full table, dev included: `eval/results/generation.csv` (`python -m eval.report_generation`).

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

**Findings:**

- **Citation errors come from retrieval only.** Whenever a gold article was among the 5 sources, the model cited it (`citation_hit_given_gold` 1.000 on dev and test).
- **A retrieval miss did not become a hallucination.** C11 and C12 (the known validity risk in `docs/validity_rules.md`: the gold article fell out of the top 5) were refused in all 3 runs instead of answered with a wrong number. This is why `citation_hit` on C is 0.600.
- **Type D:** every answer gave the provision in force, both by the automatic check and by Kaan's manual check of all 15 test answers (`eval/results/d_manual_check_test.csv`).
- **Faithfulness is below the correctness numbers** because it checks every claim, not the conclusion. Unsupported claims are of two kinds: over-general statements of a rule (e.g. A02 "yalnızca gecikme faizi", B09, D06), and strict-judge effects (claims about "now", restated user assumptions, values computed from the sources, e.g. D08, D09, D14). On dev, D13 had a real contradiction ("Hayır… uygulanmamaktadır", then "3 aydır") that the citation metric missed and faithfulness caught.
- **Small test set:** 5 questions per type, so one answer moves a type mean by up to 0.2 (A02 alone takes test faithfulness on A from about 0.94 to 0.85). Read the per-type numbers as indications.
- **Cost:** about $5.5 in total for phase 4 (answers with Haiku ≈ $0.6, judge with Sonnet ≈ $4.9).
