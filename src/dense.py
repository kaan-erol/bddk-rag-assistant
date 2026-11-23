"""Dense retrieval: multilingual-e5-base embeddings stored and searched in pgvector.

e5 was trained with prefixes: documents start with "passage: " and questions
with "query: ". Leaving them out lowers retrieval quality.
Embeddings are L2-normalized, so cosine distance (pgvector's <=> operator)
ranks chunks by cosine similarity.
"""

from psycopg import sql
from sentence_transformers import SentenceTransformer

MODEL_NAME = "intfloat/multilingual-e5-base"
DIM = 768  # size of one e5-base embedding


def load_model():
    return SentenceTransformer(MODEL_NAME)


def index_chunks(conn, model, table, chunks):
    """Embed all chunks and (re)create `table` with one row per chunk."""
    texts = ["passage: " + chunk["text"] for chunk in chunks]
    embeddings = model.encode(texts, batch_size=16, normalize_embeddings=True)

    name = sql.Identifier(table)
    conn.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(name))
    conn.execute(sql.SQL("CREATE TABLE {} (chunk_id text PRIMARY KEY, embedding vector({}))")
                 .format(name, sql.Literal(DIM)))
    with conn.cursor() as cur:
        cur.executemany(sql.SQL("INSERT INTO {} (chunk_id, embedding) VALUES (%s, %s)").format(name),
                        [(chunk["chunk_id"], emb) for chunk, emb in zip(chunks, embeddings)])


def search(conn, model, table, question, k):
    """Return the ids of the k chunks closest to the question, best first."""
    query = model.encode("query: " + question, normalize_embeddings=True)
    rows = conn.execute(
        sql.SQL("SELECT chunk_id FROM {} ORDER BY embedding <=> %s LIMIT %s").format(sql.Identifier(table)),
        (query, k),
    ).fetchall()
    return [row[0] for row in rows]
