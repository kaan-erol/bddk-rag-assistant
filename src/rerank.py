"""Second-stage reranking with a cross-encoder (bge-reranker-v2-m3, local CPU).

A cross-encoder reads the question and a chunk together and returns one
relevance score, so it can compare their words directly. It is much slower
than the first stage, so it only reorders the first stage's top candidates.

Rules (decided before the reranker experiment):
- Candidates: the top CANDIDATES articles of the first-stage ranking.
- Every part of a candidate article is scored; an article's score is the score
  of its best part (the answer may sit in a part the first stage did not pick).
- Input is cut at MAX_LENGTH tokens (question + chunk).
"""

from sentence_transformers import CrossEncoder

MODEL_NAME = "BAAI/bge-reranker-v2-m3"
CANDIDATES = 20  # articles passed to the reranker
MAX_LENGTH = 512  # tokens, question + chunk together


def load_model():
    return CrossEncoder(MODEL_NAME, max_length=MAX_LENGTH)


def rerank(model, question, chunk_ids, chunk_article, parts_of, chunk_text):
    """Rerank a first-stage chunk ranking at article level.

    chunk_article: {chunk_id: article}; parts_of: {article: [chunk_id, ...]};
    chunk_text: {chunk_id: text}. Returns chunk ids, one per article (its best part), best first.
    """
    articles = []
    for chunk_id in chunk_ids:  # first-stage order, one entry per article
        article = chunk_article[chunk_id]
        if article not in articles:
            articles.append(article)
    articles = articles[:CANDIDATES]

    parts = [part for article in articles for part in parts_of[article]]
    scores = model.predict([(question, chunk_text[part]) for part in parts])

    best = {}  # article -> (score, chunk_id) of its best part
    for part, score in zip(parts, scores):
        article = chunk_article[part]
        if article not in best or score > best[article][0]:
            best[article] = (score, part)
    order = sorted(articles, key=lambda article: -best[article][0])  # stable: ties keep first-stage order
    return [best[article][1] for article in order]
