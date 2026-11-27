"""FastAPI service: POST /ask answers a question from the BDDK corpus (rules: docs/serving_rules.md).

At startup the models and indexes are loaded once:
- the retrieval pipeline chosen in phase 5 (hybrid with article-level RRF -> reranker
  with 10 candidates, best part only, 256 tokens -> validity-aware ranking),
  which re-embeds the chunks into pgvector (about a minute);
- the Anthropic client (ANTHROPIC_API_KEY from .env).

Each request: retrieve -> top 5 articles as sources -> Claude Haiku -> JSON answer.

Run (from the repo root, with the pgvector container up):
    uvicorn api.main:app --port 8000
"""

import json
import threading
import time
from contextlib import asynccontextmanager

import anthropic
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from src import generate
from src.pipeline import build_retriever

CHUNKS_PATH = "data/processed/chunks_with_validity.jsonl"
AS_OF = "15.11.2026"  # the corpus and its validity statuses are current as of this date

# the serving setting chosen on dev (docs/serving_rules.md)
RERANK_CANDIDATES = 10
RERANK_BEST_PART = True
RERANK_MAX_LENGTH = 256

state = {}  # filled once at startup
retrieval_lock = threading.Lock()  # one database connection and one model: retrieve one question at a time


@asynccontextmanager
async def lifespan(app):
    with open(CHUNKS_PATH, encoding="utf-8") as f:
        chunks = [json.loads(line) for line in f]
    state["retrieve"], _ = build_retriever("hybrid_article", "serving", chunks, use_rerank=True, use_validity=True,
                                           rerank_candidates=RERANK_CANDIDATES, rerank_best_part=RERANK_BEST_PART,
                                           rerank_max_length=RERANK_MAX_LENGTH)
    state["retrieve"]("ısınma")  # warm-up: the first call is slow
    state["chunks"] = generate.load_chunks(CHUNKS_PATH)  # chunks_by_id, chunk_article, parts_of
    load_dotenv()
    state["client"] = anthropic.Anthropic()
    yield
    state.clear()


app = FastAPI(title="BDDK RAG Assistant", lifespan=lifespan)


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)


class Source(BaseModel):
    number: int   # [1]..[5], as the model saw it
    name: str     # document and article, or Board Decision
    status: str   # Turkish status line, e.g. "Durum: yürürlükte"
    text: str
    cited: bool   # the answer relies on this source


class Latency(BaseModel):
    retrieval_ms: float
    generation_ms: float
    total_ms: float


class AskResponse(BaseModel):
    answer: str
    answerable: bool
    sources: list[Source]
    latency: Latency


@app.get("/health")
def health():
    return {"status": "ok" if "retrieve" in state else "loading"}


@app.post("/ask", response_model=AskResponse)
def ask(request: AskRequest):
    start = time.perf_counter()
    with retrieval_lock:
        chunk_ids = state["retrieve"](request.question)
    sources = generate.top_sources(chunk_ids, *state["chunks"])
    sources_text = generate.build_sources(chunk_ids, *state["chunks"])
    retrieved = time.perf_counter()

    try:
        result = generate.generate(state["client"], request.question, sources_text, as_of=AS_OF)
    except (RuntimeError, anthropic.APIError) as error:
        raise HTTPException(status_code=502, detail=f"answer generation failed: {error}")
    done = time.perf_counter()

    answer = result["answer"].strip()
    if not result["answerable"] and not answer.startswith(generate.NO_ANSWER):
        answer = f"{generate.NO_ANSWER} {answer}"  # the model refused but left out the fixed sentence

    cited = set(result["cited_sources"])
    return AskResponse(
        answer=answer,
        answerable=result["answerable"],
        sources=[Source(number=n, cited=n in cited, **s) for n, s in enumerate(sources, start=1)],
        latency=Latency(retrieval_ms=round((retrieved - start) * 1000, 1),
                        generation_ms=round((done - retrieved) * 1000, 1),
                        total_ms=round((done - start) * 1000, 1)),
    )
