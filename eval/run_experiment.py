"""Run one retrieval experiment end to end and log it to MLflow.

Steps:
1. Index the chunk file (embed every chunk and store it in pgvector).
2. Ask all questions in eval/testset.csv and time each retrieval call.
3. Write the run file eval/runs/<name>.jsonl (format: eval/evaluate.py).
4. Score the chosen split with eval/evaluate.py (docs/eval_rules.md).
5. Log parameters, metrics and the run/score files to MLflow.

Tune on dev only; use --split test once, for the final numbers.

Usage (from the repo root):
    python -m eval.run_experiment --name baseline_fixed --chunks data/processed/chunks_fixed.jsonl
"""

import argparse
import csv
import json
import time
from pathlib import Path

import mlflow

from eval.evaluate import METRICS, SCORED_TYPES, evaluate, load_chunk_articles, print_summary, write_per_question
from src import dense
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


def main():
    parser = argparse.ArgumentParser(description="Run and log one retrieval experiment.")
    parser.add_argument("--name", required=True, help="experiment name, e.g. baseline_fixed")
    parser.add_argument("--chunks", type=Path, required=True)
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    args = parser.parse_args()

    chunks = load_chunks(args.chunks)
    questions = load_questions()
    model = dense.load_model()
    conn = connect()
    table = f"emb_{args.name}"

    start = time.perf_counter()
    dense.index_chunks(conn, model, table, chunks)
    index_seconds = time.perf_counter() - start
    print(f"indexed {len(chunks)} chunks in {index_seconds:.1f} s")

    dense.search(conn, model, table, "ısınma", TOP_K)  # warm-up: the first call is slow and is not a real query

    run = []
    for qid, question in questions:
        start = time.perf_counter()  # rule 6: time the retrieval call only
        chunk_ids = dense.search(conn, model, table, question, TOP_K)
        latency_ms = (time.perf_counter() - start) * 1000
        run.append({"question_id": qid, "chunk_ids": chunk_ids, "latency_ms": round(latency_ms, 1)})
    conn.close()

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
        mlflow.log_params({
            "chunks_file": str(args.chunks),
            "n_chunks": len(chunks),
            "retriever": "dense",
            "model": dense.MODEL_NAME,
            "top_k": TOP_K,
            "split": args.split,
        })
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
