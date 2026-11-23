"""Use validity metadata in retrieval: put a replaced provision below its replacement.

Rule (decided before the validity experiment, see docs/validity_rules.md):
- A chunk whose status is "superseded" or "partially_superseded" is moved
  directly below the lowest-ranked of its replacements (`superseded_by`),
  but only if a replacement is in the list and ranked below it.
- Nothing is removed, and "expired" chunks are not touched: questions like
  "is this campaign still open?" are answered by the expired provision itself.
- Applied last, to the final ranking (after reranking, if any).
"""

DEMOTED_STATUSES = {"superseded", "partially_superseded"}


def place_below_replacements(chunk_ids, chunk_info, chunk_article):
    """Return a new ranking where each replaced chunk sits right below its replacement.

    chunk_info: {chunk_id: {"status": ..., "superseded_by": [chunk_id, ...]}}
    chunk_article: {chunk_id: article}; replacements are compared at article level.
    """
    ranking = list(chunk_ids)
    for chunk_id in chunk_ids:  # original order, so the result does not depend on earlier moves
        info = chunk_info[chunk_id]
        if info["status"] not in DEMOTED_STATUSES:
            continue
        replacement_articles = {chunk_article[r] for r in info["superseded_by"]}
        positions = [i for i, c in enumerate(ranking) if chunk_article[c] in replacement_articles]
        if not positions or ranking.index(chunk_id) > max(positions):
            continue  # no replacement in the list, or it is already below the replacement
        ranking.remove(chunk_id)
        last_replacement = max(i for i, c in enumerate(ranking) if chunk_article[c] in replacement_articles)
        ranking.insert(last_replacement + 1, chunk_id)
    return ranking
