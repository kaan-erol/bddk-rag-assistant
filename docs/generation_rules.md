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

## Metrics (phase 4)

- **Faithfulness** (RAGAS): are the claims in `answer` supported by the sources given to the model? Averaged over 2–3 runs.
- **Correct refusal rate (type E):** share of E questions with `answerable == false`. Also reported: false refusals on types A–D (`answerable == false` when a gold source was given).
- **Correct provision rate (type D):** exact rule to be decided before the evaluation script is written.
