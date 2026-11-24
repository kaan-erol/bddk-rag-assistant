"""Generate answers for one split and score them (rules: docs/generation_rules.md).

For every question of the split, the top 5 articles of the frozen phase 3 run
eval/runs/full_pipeline.jsonl become the sources; src/generate.py asks Claude
Haiku for {answer, cited_sources, answerable}. Each run is written to
    eval/runs/generation_<split>_run<N>.jsonl
with one line per question (answer, citations, the 5 source articles, tokens).

Answers differ between runs (no temperature), so metrics are the mean over runs.
A run file that already exists is not generated again: `--runs 1` and later
`--runs 3` costs only the two missing runs. Scoring never calls the API.

Usage (from the repo root):
    python -m eval.evaluate_generation --split dev --runs 1
    python -m eval.evaluate_generation --split dev --runs 3
"""

import argparse
import csv
import json
from pathlib import Path

import anthropic
import mlflow
from dotenv import load_dotenv

from eval.evaluate import load_chunk_articles, load_questions, load_targets, to_article_ranking
from src import generate

RUNS_DIR = Path("eval/runs")
RETRIEVAL_RUN = RUNS_DIR / "full_pipeline.jsonl"
CHUNKS_PATH = "data/processed/chunks_with_validity.jsonl"
EXPERIMENT = "generation"

ANSWERED_TYPES = ["A", "B", "C", "D"]  # types with a gold article
GROUPS = ["overall", "A", "B", "C", "D", "E"]
METRICS = ["citation_hit", "citation_hit_given_gold", "correct_provision",
           "correct_refusal", "false_refusal", "refusal_format_mismatch"]


def load_retrieval_run():
    with open(RETRIEVAL_RUN, encoding="utf-8") as f:
        return {line["question_id"]: line["chunk_ids"] for line in map(json.loads, f)}


def generate_run(path, question_ids, texts, rankings):
    """Ask the model every question once and write the run file."""
    chunks_by_id, chunk_article, parts_of = generate.load_chunks(CHUNKS_PATH)
    eval_articles = load_chunk_articles(CHUNKS_PATH)  # same articles, in the (doc_id, article_no) form of evidence.csv
    load_dotenv()  # ANTHROPIC_API_KEY from .env
    client = anthropic.Anthropic()
    partial = path.with_name(path.name + ".partial")  # renamed only when the run is complete
    with open(partial, "w", encoding="utf-8") as f:
        for number, qid in enumerate(question_ids, start=1):
            chunk_ids = rankings[qid]
            sources = generate.build_sources(chunk_ids, chunks_by_id, chunk_article, parts_of)
            # the same top articles in the same order as the numbered sources [1]..[5]
            source_articles = to_article_ranking(chunk_ids, eval_articles)[:generate.N_SOURCES]
            line = {"question_id": qid, "sources": source_articles}
            try:
                line.update(generate.generate(client, texts[qid], sources))
            except RuntimeError as error:  # stop_reason was not end_turn; scored as missing
                line["error"] = str(error)
            f.write(json.dumps(line, ensure_ascii=False) + "\n")
            print(f"{number}/{len(question_ids)} {qid} {'ERROR' if 'error' in line else 'ok'}")
    partial.replace(path)


def score_answer(line, qtype, gold):
    """Score one answer. A metric is None when it does not apply to the question."""
    sources = [tuple(article) for article in line["sources"]]
    valid = [n for n in line["cited_sources"] if 1 <= n <= len(sources)]
    cited = {sources[n - 1] for n in valid}
    gold_in_sources = bool(gold & set(sources))
    refused = not line["answerable"]
    starts_fixed = line["answer"].strip().startswith(generate.NO_ANSWER)

    scores = {metric: None for metric in METRICS}
    if qtype in ANSWERED_TYPES:
        hit = 1 if cited & gold else 0
        scores["citation_hit"] = hit
        if gold_in_sources:
            scores["citation_hit_given_gold"] = hit
            scores["false_refusal"] = 1 if refused else 0
        if qtype == "D":
            scores["correct_provision"] = hit  # citing the old article as well is allowed
    else:  # type E
        scores["correct_refusal"] = 1 if refused else 0
    scores["refusal_format_mismatch"] = 1 if refused != starts_fixed else 0
    scores["invalid_citations"] = len(line["cited_sources"]) - len(valid)
    scores["gold_in_sources"] = gold_in_sources
    return scores


def score_run(lines, questions, gold):
    """Return {group: {metric: mean or None}} plus counts for one run."""
    values = {group: {metric: [] for metric in METRICS} for group in GROUPS}
    errors, invalid, tokens_in, tokens_out = 0, 0, 0, 0
    for line in lines:
        if "error" in line:
            errors += 1
            continue
        qtype = questions[line["question_id"]]["type"]
        scores = score_answer(line, qtype, gold[line["question_id"]])
        for metric in METRICS:
            if scores[metric] is not None:
                values["overall"][metric].append(scores[metric])
                values[qtype][metric].append(scores[metric])
        invalid += scores["invalid_citations"]
        tokens_in += line["input_tokens"]
        tokens_out += line["output_tokens"]
    summary = {group: {metric: (sum(v) / len(v) if v else None) for metric, v in metrics.items()}
               for group, metrics in values.items()}
    summary["counts"] = {"errors": errors, "invalid_citations": invalid,
                         "input_tokens": tokens_in, "output_tokens": tokens_out}
    return summary


def mean_over_runs(summaries):
    """Average every metric over the runs (runs where it is None are skipped)."""
    result = {}
    for group in GROUPS:
        result[group] = {}
        for metric in METRICS:
            values = [s[group][metric] for s in summaries if s[group][metric] is not None]
            result[group][metric] = sum(values) / len(values) if values else None
    return result


def print_table(mean, split, n_runs):
    print(f"\nsplit: {split}, mean over {n_runs} run(s)")
    print(f"{'metric':<26}" + "".join(f"{group:>9}" for group in GROUPS))
    for metric in METRICS:
        cells = ["-" if mean[g][metric] is None else f"{mean[g][metric]:.3f}" for g in GROUPS]
        print(f"{metric:<26}" + "".join(f"{cell:>9}" for cell in cells))


def main():
    parser = argparse.ArgumentParser(description="Generate answers for a split and score them.")
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--runs", type=int, default=3, help="number of runs to score (missing ones are generated)")
    args = parser.parse_args()

    questions = load_questions()
    gold, _ = load_targets()  # old articles are not needed: citing them is allowed
    question_ids = [qid for qid, q in questions.items() if q["split"] == args.split]

    with open("eval/testset.csv", encoding="utf-8", newline="") as f:
        texts = {row["id"]: row["question"] for row in csv.DictReader(f)}
    rankings = load_retrieval_run()

    run_paths = [RUNS_DIR / f"generation_{args.split}_run{n}.jsonl" for n in range(1, args.runs + 1)]
    summaries = []
    for path in run_paths:
        if not path.exists():
            print(f"generating {path} ({len(question_ids)} API calls)")
            generate_run(path, question_ids, texts, rankings)
        with open(path, encoding="utf-8") as f:
            lines = [json.loads(line) for line in f]
        summary = score_run(lines, questions, gold)
        print(f"{path.name}: {summary['counts']}")
        summaries.append(summary)

    mean = mean_over_runs(summaries)
    print_table(mean, args.split, len(summaries))

    mlflow.set_experiment(EXPERIMENT)
    with mlflow.start_run(run_name=f"generation_{args.split}"):
        mlflow.log_params({"model": generate.MODEL, "n_sources": generate.N_SOURCES,
                           "retrieval_run": RETRIEVAL_RUN.name, "split": args.split, "n_runs": len(summaries)})
        for group in GROUPS:
            for metric in METRICS:
                if mean[group][metric] is not None:
                    mlflow.log_metric(f"{metric}_{group}", mean[group][metric])
        for key in summaries[0]["counts"]:
            mlflow.log_metric(f"{key}_total", sum(s["counts"][key] for s in summaries))
        for path in run_paths:
            mlflow.log_artifact(str(path))


if __name__ == "__main__":
    main()
