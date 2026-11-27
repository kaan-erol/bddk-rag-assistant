"""Build the retrieval pipeline: first stage, optional reranker, optional validity ranking.

Used by eval/run_experiment.py (experiments) and api/main.py (serving), so both
run exactly the same retrieval code.
"""

from src import bm25, dense, hybrid, rerank, validity_rank
from src.db import connect

TOP_K = 20  # chunks returned per question; enough to fill the top 10 articles after merging parts


def build_retriever(retriever, name, chunks, use_rerank=False, use_validity=False,
                    rerank_candidates=rerank.CANDIDATES, rerank_best_part=False, rerank_max_length=rerank.MAX_LENGTH):
    """Index the chunks and return retrieve(question) -> ranked chunk ids, plus the MLflow params."""
    params = {"retriever": retriever, "top_k": TOP_K}
    uses_dense = retriever in ("dense", "hybrid", "hybrid_article")
    uses_bm25 = retriever in ("bm25", "hybrid", "hybrid_article")
    if uses_dense:
        model = dense.load_model()
        conn = connect()
        table = f"emb_{name}"
        dense.index_chunks(conn, model, table, chunks)
        params["model"] = dense.MODEL_NAME
    if uses_bm25:
        index, chunk_ids = bm25.build_index(chunks)
        params["bm25_prefix_len"] = bm25.PREFIX_LEN
    if uses_dense and uses_bm25:
        params["rrf_k"] = hybrid.RRF_K
        params["candidates_per_retriever"] = TOP_K
        params["fusion_level"] = "article" if retriever == "hybrid_article" else "chunk"
    chunk_article = {c["chunk_id"]: (c["source_file"], c["article_no"]) for c in chunks}

    def first_stage(question):
        if retriever == "dense":
            return dense.search(conn, model, table, question, TOP_K)
        if retriever == "bm25":
            return bm25.search(index, chunk_ids, question, TOP_K)
        rankings = [dense.search(conn, model, table, question, TOP_K),
                    bm25.search(index, chunk_ids, question, TOP_K)]
        if retriever == "hybrid":
            return hybrid.rrf(rankings, TOP_K)
        return hybrid.rrf_articles(rankings, chunk_article, TOP_K)

    retrieve = first_stage

    if use_rerank:
        reranker = rerank.load_model(rerank_max_length)
        parts_of = {}
        for c in chunks:
            parts_of.setdefault(chunk_article[c["chunk_id"]], []).append(c["chunk_id"])
        chunk_text = {c["chunk_id"]: c["text"] for c in chunks}
        params.update({"reranker": rerank.MODEL_NAME, "rerank_candidates": rerank_candidates,
                       "rerank_max_length": rerank_max_length,
                       "rerank_unit": "best_part" if rerank_best_part else "all_parts"})

        def retrieve(question):
            return rerank.rerank(reranker, question, first_stage(question), chunk_article, parts_of, chunk_text,
                                 rerank_candidates, rerank_best_part)

    if use_validity:  # applied last, to the final ranking
        chunk_info = {c["chunk_id"]: {"status": c["status"], "superseded_by": c["superseded_by"]} for c in chunks}
        params["validity"] = "below_replacement"
        before_validity = retrieve

        def retrieve(question):
            return validity_rank.place_below_replacements(before_validity(question), chunk_info, chunk_article)

    return retrieve, params

