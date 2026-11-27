# CLAUDE.md

## About me

I'm Kaan, a recent Computer Engineering graduate aiming for data science / GenAI roles in banking and finance. I know Python, SQL, scikit-learn, MLflow, FastAPI, Docker, Airflow and PostgreSQL. I completed a 5-week GenAI/RAG learning plan in a separate repo (LLM APIs, embeddings, pgvector, hybrid search, reranking, RAGAS, LangChain, tool calling). This is my portfolio project.

## Project

A regulation-aware RAG assistant over Turkish banking regulations (BDDK). What makes it more than a generic RAG demo:

- Article-level chunking (`MADDE X` boundaries) and article-level citations
- Document metadata (type, article number, publication date, status: in force / repealed) used to resolve conflicts between old and new provisions
- A manually verified test set split by question type, with results reported per type

Target CV line (numbers filled in at the end):

> Turkish Banking Regulation RAG Assistant – Built a regulation-aware RAG system over BDDK legislation with article-level citations and validity-aware ranking; improved recall@1 from 0.55 to 0.75 and MRR from 0.67 to 0.82 over a fixed-size baseline via article-level chunking, hybrid search and cross-encoder reranking on a manually verified test set, evaluated answer faithfulness with a RAGAS-style LLM judge (0.90), and served it with FastAPI and Docker.

**Current phase: 6 – Report and README**
(I update this line myself. Don't move to a later phase unless I ask.)

## Language

- All code, comments, docstrings, variable names, commit messages, README and docs are in **English**.
- **Talk to me in Turkish.** Explanations, questions and summaries in chat are in Turkish; technical terms can stay in English.
- The data is Turkish and stays Turkish: regulation texts, test questions, reference answers and the assistant's answers to users. Field names in data files are English (e.g. `question`, `article_no`), values are Turkish.
- LLM system prompts may be written in English, but they must instruct the model to answer in Turkish.

## How we work

You write most of the code. I read it, understand it and make small changes. I don't write code from scratch, so don't expect me to.

- **Explain before and after.** Before a new piece, explain the idea briefly in Turkish. After writing it, summarize what it does in 2–3 sentences.
- **Small steps.** One logical step at a time. After each step, stop and ask before continuing.
- **I make the decisions in three core parts.** For the article chunker, the validity/metadata logic and the evaluation script, ask me for the rules first (e.g. "where should we split?", "which provision wins in a conflict?"), offer options with trade-offs if I'm unsure, then implement what I decide. Show me sample outputs so I can check them.
- **Suggest one small change.** Where it's useful, suggest one thing I can modify myself (a parameter, a prompt line) to see its effect.
- **Keep it simple.** Readable code, no unnecessary abstractions, no libraries outside the ones listed below unless we agree first.
- **Every line must be explainable.** If I ask about a line, explain it plainly. I should be able to defend all of this code in an interview.

## Phases

0. **Warm-up (optional):** I rebuild a minimal RAG from a blank file. Only when I ask. Do not write it for me; give hints.
1. **Corpus:** 15–25 BDDK documents on retail banking (loans, credit cards, consumer credit), downloaded manually into `data/raw/`. Article-level chunker; metadata per chunk; a check that numbers are not broken by PDF extraction.
2. **Test set (runs in parallel with phase 1):** 60–80 questions in five types:
   - A. Direct (uses the regulation's wording)
   - B. Customer language (shares few words with the text)
   - C. Numbers / rates / durations
   - D. Validity (old vs new provision conflicts)
   - E. Unanswerable (no answer in the corpus)

   You draft the questions. Answers follow a **draft-and-verify** workflow (see "Test set annotation" below): you draft each answer with a verbatim quote from the source, and I verify every one. Freeze the set before experiments and split it into dev (~70%) and test (~30%). Tune on dev only; report final numbers on test.
3. **Retrieval experiments:** One change at a time, each logged to MLflow: fixed-size chunking baseline → article chunking → hybrid (BM25 + embeddings, RRF) → reranker → validity filtering. Metrics: recall@1, MRR, latency per query, all broken down by question type.
4. **Generation:** Grounded prompt (answer only from sources, cite article numbers, no advice that isn't in the sources, prefer the most recent provision, say so when there is no answer). Measure faithfulness (RAGAS, averaged over 2–3 runs), correct refusal rate on type E, correct provision rate on type D.
5. **Serving:** FastAPI `/ask` endpoint returning answer, source articles and latency; Docker Compose (app + pgvector); a simple Streamlit UI. Rerank only the top ~20 candidates and measure the quality/latency trade-off.
6. **Report and README:** Problem, architecture, results per question type, error analysis of 5–10 failed questions, limitations, future work.

## Test set annotation

Reference answers are drafted by you and verified by me. Every answer must pass my review before it counts.

**Your draft, for each question:**
- `reference_answer`: a full Turkish sentence that answers the question
- `doc_id` and `article_no`: where the answer comes from
- `evidence_quote`: the exact sentence(s) from the source text the answer is based on, copied **verbatim**. Never paraphrase or merge sentences in this field.
- For type E (unanswerable): no answer or quote; write a short note on why the corpus does not contain the answer.
- For type D (validity): quote both the old and the new provision and state which one is in force and why (dates).
- If you are not confident, set `draft_confidence: low` and say why. Don't guess silently.
- `status: draft` (only I change it to `verified`, `fixed` or `rejected`).

**Automatic check:** `eval/check_quotes.py` verifies that every `evidence_quote` appears in the cited document (after normalizing whitespace). Run it after each batch of drafts and fix any failed quote before showing the batch to me.

**My review:**
- I review in batches of about 10 questions. Show me each one as: question, type, your answer, the quote, the article number.
- I mark each one `verified`, `fixed` (I correct it) or `rejected`. Record my decision exactly; never mark anything as verified yourself.
- Priority: the **test split** and **types D and E** get my careful review first.

The CV and README describe this as a **"manually verified test set"**, not "hand-annotated".

## Stack

Python, PostgreSQL + pgvector (Docker), `multilingual-e5-base` (local, remember the `query:` / `passage:` prefixes), `rank_bm25`, `bge-reranker-v2-m3` (local, CPU), Claude Haiku via API, RAGAS, MLflow, FastAPI, Streamlit. No LangChain in this project.

## Repo structure

```
bddk-rag-assistant/
├── CLAUDE.md
├── README.md
├── data/raw/          # downloaded PDFs (not committed)
├── data/processed/    # chunks + metadata
├── eval/              # test set and evaluation scripts
├── src/               # chunker, retrieval, generation
├── api/               # FastAPI
├── app/               # Streamlit
└── docker-compose.yml
```

## Git

- Commit after each completed step that works, not only at the end of a session. Small, focused commits.
- Commit messages in English, imperative mood, with a short prefix: `feat:`, `fix:`, `eval:`, `data:`, `docs:`, `refactor:`, `chore:` (e.g. `feat: add article-level chunker`).
- Before committing, show me the summary of what changed and the message. Never push without asking.
- Never commit `.env`, `data/raw/`, model files, `mlruns/` or large generated files. Keep a list of source documents with their URLs in `data/sources.md` instead of committing the PDFs.
- Experiment results that go into the README (tables, small CSVs) are committed.

## Security and cost

- API keys live in `.env`, which is in `.gitignore`.
- Before running anything that makes many API calls (e.g. RAGAS on the full set), tell me the estimated number of calls first.
- Embeddings and the reranker run locally; the LLM API is used only for generation and evaluation.

## Out of scope

Agents, caching, complaint triage and other new ideas go to a "Future work" list in the README. Don't build them unless I explicitly decide to.
