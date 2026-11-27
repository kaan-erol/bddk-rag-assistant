"""Run one retrieval experiment end to end and log it to MLflow.

Steps:
1. Index the chunk file: embeddings in pgvector (dense), a BM25 index in memory (bm25), or both (hybrid).
2. Ask all questions in eval/testset.csv and time each retrieval call.
3. Write the run file eval/runs/<name>.jsonl (format: eval/evaluate.py).
4. Score the chosen split with eval/evaluate.py (docs/eval_rules.md).
5. Log parameters, metrics and the run/score files to MLflow.

Tune on dev only; use --split test once, for the final numbers.

Usage (from the repo root):
    python -m eval.run_experiment --name baseline_fixed --chunks data/processed/chunks_fixed.jsonl
    python -m eval.run_experiment --name article_hybrid --chunks data/processed/chunks.jsonl --retriever hybrid
"""

import argparse
import csv
import json
import time
from pathlib import Path

import mlflow

from eval.evaluate import METRICS, SCORED_TYPES, evaluate, load_chunk_articles, print_summary, write_per_question
from src import bm25, dense, hybrid, rerank, validity_rank
from src.db import connect

TESTSET_PATH = Path("eval/testset.csv")
RUNS_DIR = Path("eval/runs")
EXPERIMENT = "retrieval"
TOP_K = 20  # chunks returned per question; enough to fill the top 10 articles after merging parts


def load_chunks(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def load_questions():
    with open(TESTSET_PATH, encoding="utf-8", newline="") as f:
        return [(row["id"], row["question"]) for row in csv.DictReader(f)]


def metric_name(metric, group):
    """MLflow metric names cannot contain '@': recall@1 -> recall_at_1_A."""
    return f"{metric.replace('@', '_at_')}_{group}"


def build_retriever(retriever, name, chunks, use_rerank=False, use_validity=False,
                    rerank_candidates=rerank.CANDIDATES, rerank_best_part=False, rerank_max_length=rerank.MAX_LENGTH):
    """Index the chunks and return retrieve(question) -> ranked chunk ids, plus the MLflow params."""
    params = {"retriever": retriever, "top_k": TOP_K}
    uses_dense = retriever in ("dense", "hybrid", "hybrid_article")
    uses_bm25 = retriever in ("bm25", "hybrid", "hybrid_article")
    if uses_dense:
        model = dense.load_model()
        conn = connect()
        table = f"emb_{name}"
        dense.index_chunks(conn, model, table, chunks)
        params["model"] = dense.MODEL_NAME
    if uses_bm25:
        index, chunk_ids = bm25.build_index(chunks)
        params["bm25_prefix_len"] = bm25.PREFIX_LEN
    if uses_dense and uses_bm25:
        params["rrf_k"] = hybrid.RRF_K
        params["candidates_per_retriever"] = TOP_K
        params["fusion_level"] = "article" if retriever == "hybrid_article" else "chunk"
    chunk_article = {c["chunk_id"]: (c["source_file"], c["article_no"]) for c in chunks}

    def first_stage(question):
        if retriever == "dense":
            return dense.search(conn, model, table, question, TOP_K)
        if retriever == "bm25":
            return bm25.search(index, chunk_ids, question, TOP_K)
        rankings = [dense.search(conn, model, table, question, TOP_K),
                    bm25.search(index, chunk_ids, question, TOP_K)]
        if retriever == "hybrid":
            return hybrid.rrf(rankings, TOP_K)
        return hybrid.rrf_articles(rankings, chunk_article, TOP_K)

    retrieve = first_stage

    if use_rerank:
        reranker = rerank.load_model(rerank_max_length)
        parts_of = {}
        for c in chunks:
            parts_of.setdefault(chunk_article[c["chunk_id"]], []).append(c["chunk_id"])
        chunk_text = {c["chunk_id"]: c["text"] for c in chunks}
        params.update({"reranker": rerank.MODEL_NAME, "rerank_candidates": rerank_candidates,
                       "rerank_max_length": rerank_max_length,
                       "rerank_unit": "best_part" if rerank_best_part else "all_parts"})

        def retrieve(question):
            return rerank.rerank(reranker, question, first_stage(question), chunk_article, parts_of, chunk_text,
                                 rerank_candidates, rerank_best_part)

    if use_validity:  # applied last, to the final ranking
        chunk_info = {c["chunk_id"]: {"status": c["status"], "superseded_by": c["superseded_by"]} for c in chunks}
        params["validity"] = "below_replacement"
        before_validity = retrieve

        def retrieve(question):
            return validity_rank.place_below_replacements(before_validity(question), chunk_info, chunk_article)

    return retrieve, params


def main():
    parser = argparse.ArgumentParser(description="Run and log one retrieval experiment.")
    parser.add_argument("--name", required=True, help="experiment name, e.g. baseline_fixed")
    parser.add_argument("--chunks", type=Path, required=True)
    parser.add_argument("--retriever", choices=["dense", "bm25", "hybrid", "hybrid_article"], default="dense")
    parser.add_argument("--rerank", action="store_true", help="rerank the first stage with the cross-encoder")
    parser.add_argument("--validity", action="store_true",
                        help="put replaced provisions below their replacement (needs chunks_with_validity.jsonl)")
    parser.add_argument("--rerank-candidates", type=int, default=rerank.CANDIDATES,
                        help="articles passed to the reranker (phase 5 experiment)")
    parser.add_argument("--rerank-best-part", action="store_true",
                        help="rerank only the best first-stage part of each article (phase 5 experiment)")
    parser.add_argument("--rerank-max-length", type=int, default=rerank.MAX_LENGTH,
                        help="reranker input length in tokens (phase 5 experiment)")
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    args = parser.parse_args()

    chunks = load_chunks(args.chunks)
    questions = load_questions()

    start = time.perf_counter()
    retrieve, params = build_retriever(args.retriever, args.name, chunks, args.rerank, args.validity,
                                       args.rerank_candidates, args.rerank_best_part, args.rerank_max_length)
    index_seconds = time.perf_counter() - start
    print(f"indexed {len(chunks)} chunks in {index_seconds:.1f} s")

    retrieve("ısınma")  # warm-up: the first call is slow and is not a real query

    run = []
    for qid, question in questions:
        start = time.perf_counter()  # rule 6: time the retrieval call only
        chunk_ids = retrieve(question)
        latency_ms = (time.perf_counter() - start) * 1000
        run.append({"question_id": qid, "chunk_ids": chunk_ids, "latency_ms": round(latency_ms, 1)})

    RUNS_DIR.mkdir(exist_ok=True)
    run_path = RUNS_DIR / f"{args.name}.jsonl"
    with open(run_path, "w", encoding="utf-8") as f:
        for line in run:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")

    per_question, summary = evaluate(run, args.split, load_chunk_articles(args.chunks))
    scores_path = RUNS_DIR / f"{args.name}_{args.split}_scores.csv"
    write_per_question(per_question, scores_path)
    print_summary(summary, args.split)

    mlflow.set_experiment(EXPERIMENT)
    with mlflow.start_run(run_name=f"{args.name}_{args.split}"):
        mlflow.log_params({"chunks_file": str(args.chunks), "n_chunks": len(chunks), "split": args.split, **params})
        for group in ["overall"] + SCORED_TYPES:
            for metric in METRICS:
                if summary[group][metric] is not None:
                    mlflow.log_metric(metric_name(metric, group), summary[group][metric])
        mlflow.log_metric("latency_mean_ms", summary["latency"]["mean_ms"])
        mlflow.log_metric("latency_p95_ms", summary["latency"]["p95_ms"])
        mlflow.log_metric("index_seconds", index_seconds)
        mlflow.log_artifact(str(run_path))
        mlflow.log_artifact(str(scores_path))
    print(f"run file: {run_path}, scores: {scores_path}")


if __name__ == "__main__":
    main()
