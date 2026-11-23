"""BM25 keyword retrieval with a simple Turkish tokenizer.

Tokenizer rules (decided before the hybrid experiment):
- Turkish-aware lowercasing: "İ" -> "i" and "I" -> "ı" (str.lower() alone turns "İ" into "i̇").
- Numbers stay whole: "100.000", "11.01.2019" and "7247/7" are single tokens.
- Punctuation and "%" are dropped: "%20" -> "20".
- Words are cut to their first PREFIX_LEN letters, a crude stand-in for stemming:
  "kartı", "kartının" -> "kartı"; "kredisi", "kredinin" -> "kredi". It is not perfect:
  "kartlarda" -> "kartl" still differs from "kartı".
"""

import re

from rank_bm25 import BM25Okapi

PREFIX_LEN = 5
TOKEN_RE = re.compile(r"\d+(?:[.,/]\d+)*|[^\W\d_]+")  # a number (with . , / inside) or a run of letters


def turkish_lower(text):
    return text.replace("İ", "i").replace("I", "ı").lower()


def tokenize(text):
    tokens = []
    for token in TOKEN_RE.findall(turkish_lower(text)):
        tokens.append(token if token[0].isdigit() else token[:PREFIX_LEN])
    return tokens


def build_index(chunks):
    """Return (BM25 index, chunk ids in the same order as the index)."""
    index = BM25Okapi([tokenize(chunk["text"]) for chunk in chunks])  # default k1=1.5, b=0.75
    return index, [chunk["chunk_id"] for chunk in chunks]


def search(index, chunk_ids, question, k):
    """Return the ids of the k chunks with the highest BM25 score, best first."""
    scores = index.get_scores(tokenize(question))
    order = sorted(range(len(chunk_ids)), key=lambda i: -scores[i])  # stable: ties keep corpus order
    return [chunk_ids[i] for i in order[:k]]
