"""Build fixed-size chunks for the retrieval baseline.

The baseline should differ from article chunking only in where chunks are cut.
So it uses the same cleaned text: the article chunk bodies from chunks.jsonl
(header line removed), joined document by document in their original order.
Each document is then cut into windows of CHUNK_WORDS words that overlap by
OVERLAP_WORDS words. Windows never cross document boundaries and get no header.

Every word remembers the article it came from, so each window is labelled with
the article that holds most of its words (docs/eval_rules.md, rule 7). All
articles a window touches are kept in `articles` for error analysis.

Usage (from the repo root):
    python src/fixed_chunker.py
"""

import json
from collections import Counter
from pathlib import Path

CHUNKS_PATH = Path("data/processed/chunks.jsonl")
OUT_PATH = Path("data/processed/chunks_fixed.jsonl")

CHUNK_WORDS = 200
OVERLAP_WORDS = 50
STEP = CHUNK_WORDS - OVERLAP_WORDS  # a new window starts every 150 words


def load_documents():
    """Return {source_file: {"doc_type": ..., "words": [(word, article_no), ...]}} in file order."""
    documents = {}
    with open(CHUNKS_PATH, encoding="utf-8") as f:
        for line in f:
            chunk = json.loads(line)
            body = chunk["text"].split("\n", 1)[1]  # drop the header line written by the chunker
            doc = documents.setdefault(chunk["source_file"], {"doc_type": chunk["doc_type"], "words": []})
            doc["words"].extend((word, chunk["article_no"]) for word in body.split())
    return documents


def window_starts(n_words):
    """Start positions of the windows; the last window ends at the end of the document."""
    starts = [0]
    while starts[-1] + CHUNK_WORDS < n_words:
        starts.append(starts[-1] + STEP)
    return starts


def make_chunks(source_file, doc):
    """Cut one document into overlapping windows and label each with its majority article."""
    doc_id = source_file.removesuffix(".pdf")
    chunks = []
    for i, start in enumerate(window_starts(len(doc["words"])), start=1):
        window = doc["words"][start:start + CHUNK_WORDS]
        counts = Counter(article for _, article in window)  # insertion order breaks ties: earlier article wins
        chunks.append({
            "chunk_id": f"{doc_id}:fixed:{i}",
            "source_file": source_file,
            "doc_type": doc["doc_type"],
            "article_no": counts.most_common(1)[0][0],
            "articles": [{"article_no": a, "words": n} for a, n in counts.items()],
            "word_count": len(window),
            "text": " ".join(word for word, _ in window),
        })
    return chunks


def main():
    documents = load_documents()
    chunks = [c for source_file, doc in documents.items() for c in make_chunks(source_file, doc)]
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        for chunk in chunks:
            f.write(json.dumps(chunk, ensure_ascii=False) + "\n")

    spanning = sum(len(c["articles"]) > 1 for c in chunks)
    print(f"documents: {len(documents)}, fixed-size chunks: {len(chunks)}")
    print(f"chunks spanning more than one article: {spanning}")
    print(f"written: {OUT_PATH}")


if __name__ == "__main__":
    main()
