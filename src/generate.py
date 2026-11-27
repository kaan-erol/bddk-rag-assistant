"""Grounded answer generation with Claude Haiku (rules: docs/generation_rules.md).

The top retrieved articles are numbered [1]..[5]; each starts with its name and
a Turkish status line from the validity metadata, then its full text. The model
must answer only from these sources and returns JSON:
    {"answer": str, "cited_sources": [int], "answerable": bool}

Demo (from the repo root; one API call, uses the frozen full_pipeline run):
    python -m src.generate D03
"""

import json
import sys

import anthropic
from dotenv import load_dotenv

MODEL = "claude-haiku-5-5"
N_SOURCES = 5
MAX_TOKENS = 16000  # room for adaptive thinking plus the answer
NO_ANSWER = "Bu sorunun cevabı mevcut BDDK kaynaklarında bulunmuyor."

SYSTEM_PROMPT = f"""You are an assistant that answers questions about Turkish banking regulations (BDDK).

You receive a question and numbered sources [1]..[{N_SOURCES}]. Each source starts with its name and a status line ("Durum") telling whether it is in force, was changed by a later decision, or has expired.

Rules:
- Answer only from the sources. Do not use outside knowledge and do not give advice that is not in the sources.
- Cite every claim with the source name and article in parentheses, e.g. "(Banka Kartları ve Kredi Kartları Hakkında Yönetmelik, MADDE 22)" or "(01.10.2026 tarihli ve 11581 sayılı Kurul Kararı)".
- If sources conflict, follow the provision that is in force according to its status line, and prefer the most recent one. You may mention that an older provision was changed.
- If a provision existed but has expired or was replaced, that is an answer (e.g. "Hayır, süresi doldu"), not a missing answer.
- If the sources do not answer the question, set "answerable" to false and start the answer with exactly: "{NO_ANSWER}" Then say in one or two sentences what the sources do cover.
- "cited_sources" lists the numbers of the sources your answer relies on (empty if none).
- Write the answer in Turkish, clearly and briefly."""

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "answer": {"type": "string"},
        "cited_sources": {"type": "array", "items": {"type": "integer"}},
        "answerable": {"type": "boolean"},
    },
    "required": ["answer", "cited_sources", "answerable"],
    "additionalProperties": False,
}


def turkish_date(iso_date):
    """'2026-10-01' -> '01.10.2026'."""
    year, month, day = iso_date.split("-")
    return f"{day}.{month}.{year}"


def decision_name(chunk):
    return f"{turkish_date(chunk['decision_date'])} tarihli ve {chunk['decision_no']} sayılı Kurul Kararı"


def source_name(chunk):
    if chunk["doc_type"] == "kurul_karari":
        return f"{decision_name(chunk)} – {chunk['doc_title']}"
    return f"{chunk['doc_title']} – MADDE {chunk['article_no']}"


def status_line(chunk, chunks_by_id):
    """Turkish status line built from the validity fields (docs/generation_rules.md)."""
    status = chunk["status"]
    replacements = ", ".join(dict.fromkeys(decision_name(chunks_by_id[c]) for c in chunk["superseded_by"]))
    if status == "superseded":
        return f"Durum: {replacements} ile değiştirildi"
    if status == "partially_superseded":
        return f"Durum: bazı hükümleri {replacements} ile değiştirildi"
    if status == "expired":
        return f"Durum: süresi {turkish_date(chunk['valid_until'])} tarihinde doldu"
    return "Durum: yürürlükte"


def top_sources(chunk_ids, chunks_by_id, chunk_article, parts_of):
    """Return [{"name", "status", "text"}] for the top N_SOURCES articles of a ranking, best first."""
    articles = []
    for chunk_id in chunk_ids:
        article = chunk_article[chunk_id]
        if article not in articles:
            articles.append(article)
    sources = []
    for article in articles[:N_SOURCES]:
        parts = [chunks_by_id[c] for c in parts_of[article]]
        body = "\n".join(part["text"].split("\n", 1)[1] for part in parts)  # drop each part's header line
        sources.append({"name": source_name(parts[0]), "status": status_line(parts[0], chunks_by_id), "text": body})
    return sources


def build_sources(chunk_ids, chunks_by_id, chunk_article, parts_of):
    """Return the numbered source block for the top N_SOURCES articles of a ranking."""
    sources = top_sources(chunk_ids, chunks_by_id, chunk_article, parts_of)
    return "\n\n".join(f"[{number}] {s['name']}\n{s['status']}\n{s['text']}"
                       for number, s in enumerate(sources, start=1))


def generate(client, question, sources, as_of=None):
    """Ask the model; return the parsed JSON answer plus token usage.

    as_of (e.g. "15.11.2026") tells the model the date the sources are current as of.
    Only the API passes it; phase 4 was measured without it (docs/serving_rules.md).
    """
    content = f"Kaynaklar:\n\n{sources}\n\nSoru: {question}"
    if as_of:
        content = f"Kaynaklar {as_of} itibarıyla günceldir.\n\n" + content
    response = client.messages.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": content}],
        output_config={"format": {"type": "json_schema", "schema": OUTPUT_SCHEMA}},
    )
    if response.stop_reason != "end_turn":  # refusal or max_tokens: no valid JSON to read
        raise RuntimeError(f"generation stopped with {response.stop_reason!r}")
    text = next(block.text for block in response.content if block.type == "text")
    result = json.loads(text)
    result["input_tokens"] = response.usage.input_tokens
    result["output_tokens"] = response.usage.output_tokens
    return result


def load_chunks(path="data/processed/chunks_with_validity.jsonl"):
    """Return chunks_by_id, chunk_article and parts_of for building sources."""
    with open(path, encoding="utf-8") as f:
        chunks = [json.loads(line) for line in f]
    chunks_by_id = {c["chunk_id"]: c for c in chunks}
    chunk_article = {c["chunk_id"]: (c["source_file"], c["article_no"]) for c in chunks}
    parts_of = {}
    for c in chunks:
        parts_of.setdefault(chunk_article[c["chunk_id"]], []).append(c["chunk_id"])
    return chunks_by_id, chunk_article, parts_of


def main():
    import csv

    question_id = sys.argv[1]
    with open("eval/testset.csv", encoding="utf-8", newline="") as f:
        question = next(row["question"] for row in csv.DictReader(f) if row["id"] == question_id)
    with open("eval/runs/full_pipeline.jsonl", encoding="utf-8") as f:
        chunk_ids = next(json.loads(l)["chunk_ids"] for l in f if json.loads(l)["question_id"] == question_id)

    chunks_by_id, chunk_article, parts_of = load_chunks()
    sources = build_sources(chunk_ids, chunks_by_id, chunk_article, parts_of)
    print("=== SOURCES (user message) ===\n" + sources + f"\n\nSoru: {question}\n")

    load_dotenv()  # ANTHROPIC_API_KEY from .env
    result = generate(anthropic.Anthropic(), question, sources)
    print("=== ANSWER ===")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
