"""Score the frozen phase 3 runs on the test split, once, and write the results table.

Every run file already holds the ranking for all 70 questions (test included);
during tuning only the dev split was scored. Retrieval is deterministic, so
scoring these files on the test split gives the same numbers as re-running.

The list of configurations was fixed before any test number was seen.

Writes:
- eval/runs/<name>_test_scores.csv   per-question scores
- eval/results/retrieval_test.csv    one row per configuration (for the README)
and logs each configuration to MLflow as "<name>_test".

Usage (from the repo root):
    python -m eval.report_test
"""

import csv
import json
from pathlib import Path

import mlflow

from eval.evaluate import METRICS, SCORED_TYPES, evaluate, load_chunk_articles, print_summary, write_per_question

RUNS_DIR = Path("eval/runs")
RESULTS_PATH = Path("eval/results/retrieval_test.csv")

# (step label, run name, chunk file used by that run), in pipeline order
CONFIGS = [
    ("fixed-size + dense (baseline)", "baseline_fixed", "data/processed/chunks_fixed.jsonl"),
    ("article + dense", "article", "data/processed/chunks.jsonl"),
    ("+ hybrid (BM25, article-level RRF)", "article_hybrid_art", "data/processed/chunks.jsonl"),
    ("+ cross-encoder reranker", "article_hybrid_art_rerank", "data/processed/chunks.jsonl"),
    ("+ validity-aware ranking", "full_pipeline", "data/processed/chunks_with_validity.jsonl"),
    # phase 5: faster reranker chosen on dev (docs/serving_rules.md)
    ("serving: reranker 10 candidates, best part, 256 tokens", "serving_c10_best_256",
     "data/processed/chunks_with_validity.jsonl"),
]


def main():
    rows = []
    mlflow.set_experiment("retrieval")
    for label, name, chunks_file in CONFIGS:
        with open(RUNS_DIR / f"{name}.jsonl", encoding="utf-8") as f:
            run = [json.loads(line) for line in f]
        per_question, summary = evaluate(run, "test", load_chunk_articles(chunks_file))
        scores_path = RUNS_DIR / f"{name}_test_scores.csv"
        write_per_question(per_question, scores_path)
        print(f"\n== {label}")
        print_summary(summary, "test")

        row = {"step": label, "run": name}
        for group in ["overall"] + SCORED_TYPES:
            for metric in METRICS:
                value = summary[group][metric]
                if value is not None:
                    row[f"{metric}_{group}"] = round(value, 3)
        row["latency_mean_ms"] = round(summary["latency"]["mean_ms"], 1)
        row["latency_p95_ms"] = round(summary["latency"]["p95_ms"], 1)
        rows.append(row)

        with mlflow.start_run(run_name=f"{name}_test"):
            mlflow.log_params({"run_file": f"{name}.jsonl", "chunks_file": chunks_file, "split": "test"})
            mlflow.log_metrics({k.replace("@", "_at_"): v for k, v in row.items() if k not in ("step", "run")})
            mlflow.log_artifact(str(scores_path))

    RESULTS_PATH.parent.mkdir(exist_ok=True)
    fields = list(dict.fromkeys(key for row in rows for key in row))  # all columns, first-seen order
    with open(RESULTS_PATH, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"\nresults table: {RESULTS_PATH}")


if __name__ == "__main__":
    main()
