"""Connect to the local Postgres + pgvector database (docker-compose.yml).

Connection values come from .env (see .env.example); they are never printed.
"""

import os

import psycopg
from dotenv import load_dotenv
from pgvector.psycopg import register_vector


def connect():
    """Open a connection with the pgvector extension enabled and registered."""
    load_dotenv()
    conn = psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),  # "db" inside Docker Compose
        port=os.getenv("POSTGRES_PORT", "5432"),
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        autocommit=True,
    )
    conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    register_vector(conn)  # lets psycopg send and receive numpy arrays as vectors
    return conn
