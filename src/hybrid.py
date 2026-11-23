"""Hybrid retrieval: merge ranked lists with Reciprocal Rank Fusion (RRF).

Each chunk gets sum(1 / (RRF_K + rank)) over the lists it appears in (rank starts at 1).
RRF uses ranks only, so BM25 scores (e.g. 14.2) and cosine scores (e.g. 0.87)
never have to be put on the same scale.
"""

RRF_K = 60  # standard value from the RRF paper; not tuned


def rrf(rankings, top_n):
    """Merge several ranked lists of chunk ids; return the top_n ids, best first."""
    scores = {}
    for ranking in rankings:
        for rank, chunk_id in enumerate(ranking, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1 / (RRF_K + rank)
    return sorted(scores, key=lambda chunk_id: -scores[chunk_id])[:top_n]
