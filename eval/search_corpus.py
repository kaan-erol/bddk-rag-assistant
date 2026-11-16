"""Plain keyword search over the chunks, to help while annotating the test set.

Lists every chunk that contains all the given words, with a short snippet around
the first match. Deliberately simple (no ranking, no BM25, no embeddings), so the
gold sources are not found with the same tools the experiments will evaluate.

Usage:
    python eval/search_corpus.py itiraz
    python eval/search_corpus.py "hesap özeti" itiraz
"""

import json
import sys
from pathlib import Path

CHUNKS_PATH = Path("data/processed/chunks.jsonl")
SNIPPET_WIDTH = 80


def turkish_lower(text):
    """Lowercase with the Turkish dotted/dotless i rules ("İ" -> "i", "I" -> "ı")."""
    return text.replace("İ", "i").replace("I", "ı").lower()


def main():
    words = [turkish_lower(word) for word in sys.argv[1:]]
    if not words:
        print(__doc__)
        return

    with open(CHUNKS_PATH, encoding="utf-8") as f:
        chunks = [json.loads(line) for line in f]

    hits = 0
    for chunk in chunks:
        # Join PDF line breaks so a phrase split over two lines is still found
        text = " ".join(chunk["text"].split())
        lowered = turkish_lower(text)
        if not all(word in lowered for word in words):
            continue
        hits += 1
        start = lowered.find(words[0])
        snippet = text[max(0, start - SNIPPET_WIDTH):start + len(words[0]) + SNIPPET_WIDTH]
        print(f"{chunk['chunk_id']}  |  {chunk['article_heading'] or chunk['doc_title']}")
        print(f"    ...{snippet}...\n")

    print(f"{hits} chunks contain: {', '.join(sys.argv[1:])}")


if __name__ == "__main__":
    main()
