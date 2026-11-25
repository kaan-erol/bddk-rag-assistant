"""Collect the phase 4 results into one table (no API calls).

Reads the committed run files of both splits:
- eval/runs/generation_<split>_run<N>.jsonl     answers -> automatic metrics
- eval/runs/faithfulness_<split>_run<N>.jsonl   judge verdicts -> faithfulness
- eval/results/d_manual_check_test.csv          Kaan's marks of the test type D answers
Every metric is the mean over the 3 runs (docs/generation_rules.md).

Writes eval/results/generation.csv: one row per (split, metric), one column per question type.

Usage (from the repo root):
    python -m eval.report_generation
"""

import csv
import json
from pathlib import Path

from eval import evaluate_generation, faithfulness
from eval.evaluate import load_questions, load_targets

RUNS_DIR = Path("eval/runs")
MANUAL_PATH = Path("eval/results/d_manual_check_test.csv")
RESULTS_PATH = Path("eval/results/generation.csv")
N_RUNS = 3
GROUPS = evaluate_generation.GROUPS


def read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def split_rows(split, questions, gold):
    """Rows for one split: the automatic metrics and faithfulness, mean over the runs."""
    generation = [evaluate_generation.score_run(read_jsonl(RUNS_DIR / f"generation_{split}_run{n}.jsonl"),
                                                questions, gold) for n in range(1, N_RUNS + 1)]
    mean = evaluate_generation.mean_over_runs(generation)
    rows = [{"split": split, "metric": metric, **{g: mean[g][metric] for g in GROUPS}}
            for metric in evaluate_generation.METRICS]

    judged = [faithfulness.score_run(read_jsonl(RUNS_DIR / f"faithfulness_{split}_run{n}.jsonl"), questions)
              for n in range(1, N_RUNS + 1)]
    row = {"split": split, "metric": "faithfulness"}
    for group in GROUPS:
        values = [s[group] for s in judged if s[group] is not None]
        row[group] = sum(values) / len(values) if values else None
    rows.append(row)
    return rows


def manual_row():
    """Share of test type D answers Kaan marked correct (all runs together)."""
    with open(MANUAL_PATH, encoding="utf-8", newline="") as f:
        marks = [row["mark"] for row in csv.DictReader(f)]
    share = sum(mark == "correct" for mark in marks) / len(marks)
    return {"split": "test", "metric": "correct_provision_manual", "overall": share, "D": share}


def main():
    questions = load_questions()
    gold, _ = load_targets()
    rows = split_rows("dev", questions, gold) + split_rows("test", questions, gold) + [manual_row()]

    fields = ["split", "metric"] + GROUPS
    with open(RESULTS_PATH, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: (round(v, 3) if isinstance(v, float) else v) for k, v in row.items()})

    print(f"{'split':<6}{'metric':<26}" + "".join(f"{g:>9}" for g in GROUPS))
    for row in rows:
        cells = ["-" if row.get(g) is None else f"{row[g]:.3f}" for g in GROUPS]
        print(f"{row['split']:<6}{row['metric']:<26}" + "".join(f"{c:>9}" for c in cells))
    print(f"\nresults table: {RESULTS_PATH}")


if __name__ == "__main__":
    main()
