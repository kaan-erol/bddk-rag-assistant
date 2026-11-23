"""Score a retrieval run with the rules in docs/eval_rules.md.

A run file is JSONL with one line per question:
    {"question_id": "A01", "chunk_ids": ["kanun_banka_kredi:9:1", ...], "latency_ms": 42.1}
chunk_ids is the retriever's ranked list, best first.

Each chunk is mapped to its article, duplicates are dropped and the top 10
articles are scored against the gold (and, for type D, old) articles in
eval/evidence.csv. Results are printed per type and written per question to CSV.

Usage:
    python eval/evaluate.py RUN_FILE [--split dev|test|all] [--chunks CHUNKS_FILE] [--out CSV]
"""

import argparse
import csv
import json
import statistics
from collections import defaultdict
from pathlib import Path

TESTSET_PATH = Path("eval/testset.csv")
EVIDENCE_PATH = Path("eval/evidence.csv")
DEFAULT_CHUNKS_PATH = Path("data/processed/chunks.jsonl")

CUTOFF = 10  # only the top 10 articles are scored
SCORED_TYPES = ["A", "B", "C", "D"]  # type E has no gold article (rule 2)
METRICS = ["recall@1", "recall@5", "mrr@10", "old_above_gold"]


def load_questions():
    """Return {question_id: {"type": ..., "split": ...}}."""
    with open(TESTSET_PATH, encoding="utf-8", newline="") as f:
        return {row["id"]: {"type": row["type"], "split": row["split"]} for row in csv.DictReader(f)}


def load_targets():
    """Return {question_id: set of gold articles} and {question_id: set of old articles}.

    An article is (doc_id, article_no); article_no is "" for Board Decisions.
    An article that is both gold and old for a question counts as gold only (rule 5).
    """
    gold, old = defaultdict(set), defaultdict(set)
    with open(EVIDENCE_PATH, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            article = (row["doc_id"], row["article_no"])
            (gold if row["role"] == "gold" else old)[row["question_id"]].add(article)
    for qid in old:
        old[qid] -= gold[qid]
    return gold, old


def load_chunk_articles(chunks_path):
    """Return {chunk_id: (doc_id, article_no)} for every chunk in the chunk file."""
    chunk_articles = {}
    with open(chunks_path, encoding="utf-8") as f:
        for line in f:
            chunk = json.loads(line)
            doc_id = chunk["source_file"].removesuffix(".pdf")
            chunk_articles[chunk["chunk_id"]] = (doc_id, chunk["article_no"] or "")
    return chunk_articles


def to_article_ranking(chunk_ids, chunk_articles):
    """Turn a ranked chunk list into a ranked article list (rule 1).

    Each article keeps the position of its highest-ranked chunk; the list is cut at CUTOFF.
    """
    ranking = []
    for chunk_id in chunk_ids:
        article = chunk_articles[chunk_id]  # KeyError = the run uses a chunk the file does not know
        if article not in ranking:
            ranking.append(article)
        if len(ranking) == CUTOFF:
            break
    return ranking


def first_rank(ranking, articles):
    """Return the 1-based rank of the highest-ranked article in `articles`, or None."""
    for position, article in enumerate(ranking, start=1):
        if article in articles:
            return position
    return None


def score_question(ranking, gold, old):
    """Score one question (rules 3-5). old_above_gold is None when it does not apply."""
    rank = first_rank(ranking, gold)
    scores = {
        "rank": rank,
        "recall@1": 1 if rank == 1 else 0,
        "recall@5": 1 if rank is not None and rank <= 5 else 0,
        "mrr@10": 1 / rank if rank is not None else 0.0,
        "old_above_gold": None,
    }
    if old:
        old_rank = first_rank(ranking, old)
        old_wins = old_rank is not None and (rank is None or old_rank < rank)
        scores["old_above_gold"] = 1 if old_wins else 0
    return scores


def p95(values):
    """95th percentile; the inclusive method keeps it within the observed values."""
    if len(values) < 2:
        return values[0]
    return statistics.quantiles(values, n=20, method="inclusive")[-1]


def evaluate(run, split, chunk_articles):
    """Score a run (list of dicts read from the run file) on one split.

    Returns (per_question, summary):
      per_question: one dict per scored question (types A-D)
      summary: {"overall"|"A"|"B"|"C"|"D": {metric: mean, "n": count}, "latency": {...}}
    """
    questions = load_questions()
    gold, old = load_targets()
    by_id = {line["question_id"]: line for line in run}

    selected = [qid for qid, q in questions.items() if split == "all" or q["split"] == split]
    missing = [qid for qid in selected if qid not in by_id]
    if missing:
        raise ValueError(f"run has no result for {len(missing)} questions, e.g. {missing[:5]}")

    per_question = []
    for qid in selected:
        if questions[qid]["type"] not in SCORED_TYPES:
            continue
        ranking = to_article_ranking(by_id[qid]["chunk_ids"], chunk_articles)
        scores = score_question(ranking, gold[qid], old[qid])
        top3 = [f"{doc}:{art}" if art else doc for doc, art in ranking[:3]]
        per_question.append({"question_id": qid, **questions[qid], **scores, "top3": " | ".join(top3)})

    summary = {}
    for group in ["overall"] + SCORED_TYPES:
        rows = [r for r in per_question if group == "overall" or r["type"] == group]
        summary[group] = {"n": len(rows)}
        for metric in METRICS:
            values = [r[metric] for r in rows if r[metric] is not None]
            summary[group][metric] = statistics.mean(values) if values else None

    # Latency covers every query in the split, type E included: each is one retrieval call.
    latencies = [by_id[qid]["latency_ms"] for qid in selected]
    summary["latency"] = {"mean_ms": statistics.mean(latencies), "p95_ms": p95(latencies)}
    return per_question, summary


def print_summary(summary, split):
    print(f"split: {split}")
    print(f"{'group':<8}{'n':>4}" + "".join(f"{m:>16}" for m in METRICS))
    for group in ["overall"] + SCORED_TYPES:
        row = summary[group]
        cells = "".join(f"{'-' if row[m] is None else f'{row[m]:.3f}':>16}" for m in METRICS)
        print(f"{group:<8}{row['n']:>4}{cells}")
    lat = summary["latency"]
    print(f"latency: mean {lat['mean_ms']:.1f} ms, p95 {lat['p95_ms']:.1f} ms")


def write_per_question(per_question, out_path):
    fields = ["question_id", "type", "split", "rank"] + METRICS + ["top3"]
    with open(out_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(per_question)


def main():
    parser = argparse.ArgumentParser(description="Score a retrieval run (docs/eval_rules.md).")
    parser.add_argument("run_file", type=Path)
    parser.add_argument("--split", choices=["dev", "test", "all"], default="dev")
    parser.add_argument("--chunks", type=Path, default=DEFAULT_CHUNKS_PATH)
    parser.add_argument("--out", type=Path, help="per-question CSV (default: <run_file>_scores.csv)")
    args = parser.parse_args()

    with open(args.run_file, encoding="utf-8") as f:
        run = [json.loads(line) for line in f if line.strip()]
    per_question, summary = evaluate(run, args.split, load_chunk_articles(args.chunks))

    out_path = args.out or args.run_file.with_name(args.run_file.stem + "_scores.csv")
    write_per_question(per_question, out_path)
    print_summary(summary, args.split)
    print(f"per-question scores: {out_path}")


if __name__ == "__main__":
    main()
