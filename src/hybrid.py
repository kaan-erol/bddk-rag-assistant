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


def rrf_articles(rankings, chunk_article, top_n):
    """RRF over articles instead of chunks.

    With chunk-level RRF, two retrievers that find different parts of the same
    article (e.g. part 1 and part 6) split their votes. Here each ranked list is
    first turned into a list of articles (an article takes the rank of its best
    part), and the votes are added per article.

    The result is still a list of chunk ids, one per article: the part with the
    best rank in any list (the first list wins a tie), so the run file format
    does not change.
    """
    scores, best_part = {}, {}
    for ranking in rankings:
        seen = set()
        for chunk_id in ranking:
            article = chunk_article[chunk_id]
            if article in seen:
                continue
            seen.add(article)
            rank = len(seen)  # rank among articles in this list, starting at 1
            scores[article] = scores.get(article, 0.0) + 1 / (RRF_K + rank)
            if article not in best_part or rank < best_part[article][0]:
                best_part[article] = (rank, chunk_id)
    order = sorted(scores, key=lambda article: -scores[article])[:top_n]
    return [best_part[article][1] for article in order]
