"""Check that every chunk fits in the embedding model's input.

multilingual-e5-base reads at most 512 tokens and silently cuts the rest, so
text past that point would never be embedded. The chunker splits articles at
250 words, assuming that stays under the limit; this script measures it with
the model's own tokenizer, on the text exactly as it will be embedded
("passage: " + chunk text).

Usage (from the repo root):
    python src/check_tokens.py
"""

import json
import statistics
from pathlib import Path

from sentence_transformers import SentenceTransformer

CHUNKS_PATH = Path("data/processed/chunks.jsonl")
MODEL_NAME = "intfloat/multilingual-e5-base"
MAX_TOKENS = 512  # e5 limit, including the special tokens added by the tokenizer
PASSAGE_PREFIX = "passage: "  # e5 expects this before every document text


def main():
    tokenizer = SentenceTransformer(MODEL_NAME).tokenizer  # the same tokenizer the model uses
    with open(CHUNKS_PATH, encoding="utf-8") as f:
        chunks = [json.loads(line) for line in f]

    rows = []
    for chunk in chunks:
        n_tokens = len(tokenizer(PASSAGE_PREFIX + chunk["text"])["input_ids"])
        rows.append((n_tokens, chunk["word_count"], chunk["chunk_id"]))
    tokens = [r[0] for r in rows]
    ratios = [r[0] / r[1] for r in rows if r[1]]

    print(f"chunks: {len(rows)}")
    print(f"tokens: median {statistics.median(tokens):.0f}, max {max(tokens)}")
    print(f"tokens per word: median {statistics.median(ratios):.2f}, max {max(ratios):.2f}")
    print(f"over {MAX_TOKENS}: {sum(t > MAX_TOKENS for t in tokens)}")

    print("\nlongest chunks:")
    for n_tokens, words, chunk_id in sorted(rows, reverse=True)[:10]:
        flag = "  <-- cut" if n_tokens > MAX_TOKENS else ""
        print(f"  {n_tokens:>4} tokens  {words:>4} words  {chunk_id}{flag}")


if __name__ == "__main__":
    main()
