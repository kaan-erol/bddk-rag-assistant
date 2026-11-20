"""Check that every evidence quote appears verbatim in the source it cites.

Reads eval/evidence.csv (one row per quote) and eval/testset.csv, and compares
each quote with the chunk text of the cited document and article. Only
whitespace is normalized, because PDF line breaks are not part of the wording.
Run after every batch of drafts; fix all failures before the batch is reviewed.

Usage:
    python eval/check_quotes.py                    # checks eval/evidence.csv
    python eval/check_quotes.py path/to/file.csv   # checks another evidence file
"""

import csv
import json
import sys
from pathlib import Path

CHUNKS_PATH = Path("data/processed/chunks.jsonl")
TESTSET_PATH = Path("eval/testset.csv")
EVIDENCE_PATH = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("eval/evidence.csv")

ROLES = {"gold", "old"}  # gold: source the answer is based on; old: superseded provision (type D)


def normalize(text):
    """Collapse all whitespace so a quote matches across PDF line breaks."""
    return " ".join(text.split())


def load_texts():
    """Return {doc_id: text} and {(doc_id, article_no): text}, chunk bodies only.

    The first line of each chunk is the header written by the chunker, not
    regulation text, so it is left out. Parts of a split article are joined.
    """
    doc_texts, article_texts, doc_types = {}, {}, {}
    with open(CHUNKS_PATH, encoding="utf-8") as f:
        for line in f:
            chunk = json.loads(line)
            doc_id = chunk["source_file"].removesuffix(".pdf")
            body = normalize(chunk["text"].split("\n", 1)[1])
            doc_texts[doc_id] = (doc_texts.get(doc_id, "") + " " + body).strip()
            doc_types[doc_id] = chunk["doc_type"]
            if chunk["doc_type"] != "kurul_karari":
                key = (doc_id, chunk["article_no"])
                article_texts[key] = (article_texts.get(key, "") + " " + body).strip()
    return doc_texts, article_texts, doc_types


def check_row(row, questions, doc_texts, article_texts, doc_types):
    """Return a list of problems for one evidence row (empty list = OK)."""
    qid, doc_id, article_no = row["question_id"], row["doc_id"], row["article_no"]
    quote = normalize(row["evidence_quote"])

    if qid not in questions:
        return ["unknown question_id"]
    if row["role"] not in ROLES:
        return [f"role must be one of {sorted(ROLES)}"]
    if doc_id not in doc_texts:
        return [f"unknown doc_id {doc_id!r}"]
    if not quote:
        return ["empty evidence_quote"]

    if doc_types[doc_id] == "kurul_karari":
        if article_no:
            return ["Board Decisions have no articles; leave article_no empty"]
        return [] if quote in doc_texts[doc_id] else ["quote not found in the decision"]

    if (doc_id, article_no) not in article_texts:
        return [f"unknown article_no {article_no!r} in {doc_id}"]
    if quote in article_texts[(doc_id, article_no)]:
        return []
    # Not in the cited article: say where it is, if anywhere, to make the fix easy
    found_in = [no for (d, no), text in article_texts.items() if d == doc_id and quote in text]
    if found_in:
        return [f"quote is in article {', '.join(found_in)}, not in {article_no}"]
    return ["quote not found in the document"]


def check_questions(questions, evidence_rows):
    """Problems at question level: E has no quotes, answered A-D questions have a gold quote."""
    problems = []
    roles_by_question = {}
    for row in evidence_rows:
        roles_by_question.setdefault(row["question_id"], set()).add(row["role"])
    for qid, question in questions.items():
        roles = roles_by_question.get(qid, set())
        if question["type"] == "E" and roles:
            problems.append(f"{qid}: type E must have no evidence rows")
        if question["type"] != "E" and question["reference_answer"] and "gold" not in roles:
            problems.append(f"{qid}: has an answer but no gold evidence")
        if question["type"] == "D" and question["reference_answer"] and "old" not in roles:
            problems.append(f"{qid}: type D should also quote the old provision (role 'old')")
    return problems


def main():
    doc_texts, article_texts, doc_types = load_texts()
    with open(TESTSET_PATH, encoding="utf-8", newline="") as f:
        questions = {row["id"]: row for row in csv.DictReader(f)}
    with open(EVIDENCE_PATH, encoding="utf-8", newline="") as f:
        evidence_rows = list(csv.DictReader(f))

    bad_quotes = 0
    for row_no, row in enumerate(evidence_rows, start=1):
        problems = check_row(row, questions, doc_texts, article_texts, doc_types)
        if problems:
            bad_quotes += 1
            print(f"FAIL row {row_no} ({row['question_id']}, {row['doc_id']} {row['article_no']}): {problems[0]}")
    question_problems = check_questions(questions, evidence_rows)
    for problem in question_problems:
        print(f"FAIL {problem}")

    print(f"Quotes: {len(evidence_rows) - bad_quotes} OK, {bad_quotes} failed. Question checks: {len(question_problems)} problems.")
    sys.exit(1 if bad_quotes or question_problems else 0)


if __name__ == "__main__":
    main()
