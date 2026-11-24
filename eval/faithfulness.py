"""RAGAS-style faithfulness of generated answers (rules: docs/generation_rules.md).

For every answered question (types A-D, answerable == true) the judge model:
1. splits the answer into short, self-contained claims;
2. decides for each claim whether it can be inferred from the same 5 sources
   the answering model received.
faithfulness = supported claims / all claims, per answer.

Reads  eval/runs/generation_<split>_run<N>.jsonl
Writes eval/runs/faithfulness_<split>_run<N>.jsonl (an existing file is not judged again)

Usage (from the repo root):
    python -m eval.faithfulness --demo D08 A01      # judge run 1 answers, print, write nothing
    python -m eval.faithfulness --split dev --runs 3
"""

import argparse
import csv
import json
from pathlib import Path

import anthropic
import mlflow
from dotenv import load_dotenv

from eval.evaluate import load_questions
from eval.evaluate_generation import EXPERIMENT, GROUPS, RUNS_DIR, load_retrieval_run
from src import generate

JUDGE_MODEL = "claude-sonnet-5-5"
MAX_TOKENS = 16000

CLAIMS_PROMPT = """You split an answer into claims for a fact-checking step.

Rules:
- Each claim is one short, self-contained statement of fact taken from the answer. Replace pronouns with the things they refer to.
- Keep every fact the answer states: numbers, durations, conditions and exceptions each become their own claim.
- Do not add anything that is not in the answer, and leave out the source citations in parentheses.
- Write the claims in Turkish, the language of the answer."""

VERDICT_PROMPT = """You check whether claims are supported by numbered sources about Turkish banking regulations.

For each claim, in the given order:
- "supported" is true only if the claim can be directly inferred from the sources, including their status lines ("Durum"). Otherwise it is false, also when the claim is plausible or generally known but not in the sources.
- "reason" explains the decision in one short English sentence."""

CLAIMS_SCHEMA = {
    "type": "object",
    "properties": {"claims": {"type": "array", "items": {"type": "string"}}},
    "required": ["claims"],
    "additionalProperties": False,
}

VERDICT_SCHEMA = {
    "type": "object",
    "properties": {
        "verdicts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"claim": {"type": "string"}, "reason": {"type": "string"},
                               "supported": {"type": "boolean"}},
                "required": ["claim", "reason", "supported"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["verdicts"],
    "additionalProperties": False,
}


def ask_judge(client, system, user, schema):
    """One structured call to the judge; return the parsed JSON and the token usage."""
    response = client.messages.create(
        model=JUDGE_MODEL,
        max_tokens=MAX_TOKENS,
        system=system,
        messages=[{"role": "user", "content": user}],
        output_config={"format": {"type": "json_schema", "schema": schema}},
    )
    if response.stop_reason != "end_turn":
        raise RuntimeError(f"judge stopped with {response.stop_reason!r}")
    text = next(block.text for block in response.content if block.type == "text")
    return json.loads(text), response.usage.input_tokens, response.usage.output_tokens


def judge_answer(client, question, answer, sources):
    """Return {"claims", "verdicts", "faithfulness", tokens} for one answer."""
    claims, in1, out1 = ask_judge(client, CLAIMS_PROMPT, f"Soru: {question}\n\nCevap: {answer}", CLAIMS_SCHEMA)
    claims = claims["claims"]
    result = {"claims": claims, "verdicts": [], "faithfulness": None,
              "input_tokens": in1, "output_tokens": out1}
    if not claims:  # nothing to check
        return result
    numbered = "\n".join(f"{i}. {claim}" for i, claim in enumerate(claims, start=1))
    verdicts, in2, out2 = ask_judge(client, VERDICT_PROMPT,
                                    f"Kaynaklar:\n\n{sources}\n\nİddialar:\n{numbered}", VERDICT_SCHEMA)
    verdicts = verdicts["verdicts"]
    if len(verdicts) != len(claims):
        raise RuntimeError(f"{len(claims)} claims but {len(verdicts)} verdicts")
    result["verdicts"] = verdicts
    result["faithfulness"] = sum(v["supported"] for v in verdicts) / len(verdicts)
    result["input_tokens"] += in2
    result["output_tokens"] += out2
    return result


class Judge:
    """Holds what is needed to rebuild the sources and ask the judge."""

    def __init__(self):
        self.chunks_by_id, self.chunk_article, self.parts_of = generate.load_chunks()
        self.rankings = load_retrieval_run()
        with open("eval/testset.csv", encoding="utf-8", newline="") as f:
            self.texts = {row["id"]: row["question"] for row in csv.DictReader(f)}
        load_dotenv()  # ANTHROPIC_API_KEY from .env
        self.client = anthropic.Anthropic()

    def __call__(self, line):
        qid = line["question_id"]
        # the same numbered sources the answering model received
        sources = generate.build_sources(self.rankings[qid], self.chunks_by_id, self.chunk_article, self.parts_of)
        return judge_answer(self.client, self.texts[qid], line["answer"], sources)


def to_judge(lines, questions):
    """Answers that have claims to check: types A-D with answerable == true."""
    return [l for l in lines if "error" not in l and l["answerable"] and questions[l["question_id"]]["type"] != "E"]


def judge_run(judge, gen_path, out_path, questions):
    with open(gen_path, encoding="utf-8") as f:
        lines = to_judge([json.loads(line) for line in f], questions)
    partial = out_path.with_name(out_path.name + ".partial")  # renamed only when the run is complete
    with open(partial, "w", encoding="utf-8") as f:
        for number, line in enumerate(lines, start=1):
            result = {"question_id": line["question_id"]}
            try:
                result.update(judge(line))
            except RuntimeError as error:  # scored as missing, counted
                result["error"] = str(error)
            f.write(json.dumps(result, ensure_ascii=False) + "\n")
            print(f"{number}/{len(lines)} {line['question_id']} {result.get('faithfulness', 'ERROR')}")
    partial.replace(out_path)


def score_run(results, questions):
    """Mean faithfulness per group for one run, plus counts."""
    values = {group: [] for group in GROUPS}
    for r in results:
        if r.get("faithfulness") is not None:
            values["overall"].append(r["faithfulness"])
            values[questions[r["question_id"]]["type"]].append(r["faithfulness"])
    summary = {group: (sum(v) / len(v) if v else None) for group, v in values.items()}
    summary["counts"] = {"errors": sum("error" in r for r in results),
                         "input_tokens": sum(r.get("input_tokens", 0) for r in results),
                         "output_tokens": sum(r.get("output_tokens", 0) for r in results)}
    return summary


def demo(question_ids):
    """Judge the run 1 answers of a few questions and print everything."""
    judge = Judge()
    with open(RUNS_DIR / "generation_dev_run1.jsonl", encoding="utf-8") as f:
        lines = {l["question_id"]: l for l in map(json.loads, f)}
    for qid in question_ids:
        result = judge(lines[qid])
        print(f"\n=== {qid}  faithfulness {result['faithfulness']}  "
              f"tokens {result['input_tokens']} in / {result['output_tokens']} out")
        print("answer:", lines[qid]["answer"])
        for v in result["verdicts"]:
            print(f"  [{'+' if v['supported'] else '-'}] {v['claim']}\n      {v['reason']}")


def main():
    parser = argparse.ArgumentParser(description="RAGAS-style faithfulness of generated answers.")
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--demo", nargs="+", metavar="QUESTION_ID", help="judge a few dev run 1 answers and print")
    args = parser.parse_args()
    if args.demo:
        demo(args.demo)
        return

    questions = load_questions()
    judge = None
    summaries, out_paths = [], []
    for n in range(1, args.runs + 1):
        gen_path = RUNS_DIR / f"generation_{args.split}_run{n}.jsonl"
        out_path = RUNS_DIR / f"faithfulness_{args.split}_run{n}.jsonl"
        if not out_path.exists():
            judge = judge or Judge()
            print(f"judging {gen_path}")
            judge_run(judge, gen_path, out_path, questions)
        with open(out_path, encoding="utf-8") as f:
            summary = score_run([json.loads(line) for line in f], questions)
        print(f"{out_path.name}: {summary['counts']}")
        summaries.append(summary)
        out_paths.append(out_path)

    mean = {}
    print(f"\nfaithfulness, split {args.split}, mean over {len(summaries)} run(s)")
    for group in GROUPS:
        values = [s[group] for s in summaries if s[group] is not None]
        mean[group] = sum(values) / len(values) if values else None
        print(f"{group:<8} {'-' if mean[group] is None else f'{mean[group]:.3f}'}")

    mlflow.set_experiment(EXPERIMENT)
    with mlflow.start_run(run_name=f"faithfulness_{args.split}"):
        mlflow.log_params({"judge_model": JUDGE_MODEL, "answer_model": generate.MODEL,
                           "split": args.split, "n_runs": len(summaries)})
        for group, value in mean.items():
            if value is not None:
                mlflow.log_metric(f"faithfulness_{group}", value)
        for key in summaries[0]["counts"]:
            mlflow.log_metric(f"judge_{key}_total", sum(s["counts"][key] for s in summaries))
        for path in out_paths:
            mlflow.log_artifact(str(path))


if __name__ == "__main__":
    main()
