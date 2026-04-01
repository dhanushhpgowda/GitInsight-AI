# database/postgres_client.py
# PURPOSE: Handles all PostgreSQL operations.
# We store chunk metadata here so we can do keyword search
# and retrieve full content + file references later.

import os
import psycopg2
from psycopg2.extras import execute_values
from dotenv import load_dotenv

load_dotenv()


def get_connection():
    """
    Creates and returns a PostgreSQL connection.
    WHY: We create a fresh connection per operation to keep it simple.
    In production you'd use a connection pool (e.g. psycopg2.pool).
    """
    return psycopg2.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=os.getenv("POSTGRES_PORT", 5432),
        dbname=os.getenv("POSTGRES_DB", "gitinsight"),
        user=os.getenv("POSTGRES_USER", "postgres"),
        password=os.getenv("POSTGRES_PASSWORD", "admin")
    )


def init_tables():
    """
    Creates the tables if they don't exist yet.
    Call this once when the app starts.
    
    WHY TWO TABLES?
    - repos: stores one row per repository (metadata)
    - chunks: stores one row per chunk (content + file info)
    """
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS repos (
            id SERIAL PRIMARY KEY,
            owner TEXT NOT NULL,
            repo_name TEXT NOT NULL,
            full_name TEXT UNIQUE NOT NULL,
            description TEXT,
            language TEXT,
            stars INTEGER DEFAULT 0,
            total_files INTEGER DEFAULT 0,
            total_chunks INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS chunks (
            id SERIAL PRIMARY KEY,
            chunk_id TEXT UNIQUE NOT NULL,
            repo_full_name TEXT NOT NULL,
            file_path TEXT NOT NULL,
            file_name TEXT NOT NULL,
            extension TEXT,
            raw_content TEXT NOT NULL,
            chunk_index INTEGER,
            start_line INTEGER,
            end_line INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)

    # Index for fast keyword search on content
    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_chunks_repo
        ON chunks(repo_full_name);
    """)

    conn.commit()
    cur.close()
    conn.close()
    print("[PostgreSQL] Tables ready ✅")


def save_repo(repo_info: dict, owner: str, repo_name: str,
              total_files: int, total_chunks: int):
    """
    Saves or updates repo metadata in the repos table.
    WHY: We track which repos have been indexed so we don't re-process them.
    """
    conn = get_connection()
    cur = conn.cursor()

    full_name = f"{owner}/{repo_name}"

    cur.execute("""
        INSERT INTO repos (owner, repo_name, full_name, description, language,
                           stars, total_files, total_chunks)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (full_name) DO UPDATE SET
            total_files = EXCLUDED.total_files,
            total_chunks = EXCLUDED.total_chunks;
    """, (
        owner, repo_name, full_name,
        repo_info.get("description", ""),
        repo_info.get("language", ""),
        repo_info.get("stars", 0),
        total_files, total_chunks
    ))

    conn.commit()
    cur.close()
    conn.close()
    print(f"[PostgreSQL] Repo saved: {full_name} ✅")


def save_chunks(chunks: list):
    """
    Bulk inserts all chunks into the chunks table.
    WHY BULK INSERT: Much faster than inserting one by one.
    execute_values() sends all rows in a single SQL statement.
    """
    if not chunks:
        return

    conn = get_connection()
    cur = conn.cursor()

    # Delete existing chunks for this repo first (re-indexing)
    repo_full_name = f"{chunks[0]['owner']}/{chunks[0]['repo_name']}"
    cur.execute("DELETE FROM chunks WHERE repo_full_name = %s", (repo_full_name,))

    rows = [
        (
            chunk["chunk_id"],
            repo_full_name,
            chunk["file_path"],
            chunk["file_name"],
            chunk["extension"],
            chunk["raw_content"],
            chunk["chunk_index"],
            chunk["start_line"],
            chunk["end_line"]
        )
        for chunk in chunks
    ]

    execute_values(cur, """
        INSERT INTO chunks (chunk_id, repo_full_name, file_path, file_name,
                            extension, raw_content, chunk_index, start_line, end_line)
        VALUES %s
        ON CONFLICT (chunk_id) DO NOTHING;
    """, rows)

    conn.commit()
    cur.close()
    conn.close()
    print(f"[PostgreSQL] {len(chunks)} chunks saved ✅")


def keyword_search(repo_full_name: str, query: str, limit: int = 5) -> list:
    """
    Searches chunks using PostgreSQL full-text search.
    WHY: Semantic search is great for meaning, but sometimes you want
    exact keyword matches (function names, variable names, etc.).
    Combining both = Hybrid RAG (Day 4).
    """
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT chunk_id, file_path, file_name, raw_content,
               start_line, end_line
        FROM chunks
        WHERE repo_full_name = %s
          AND raw_content ILIKE %s
        LIMIT %s;
    """, (repo_full_name, f"%{query}%", limit))

    rows = cur.fetchall()
    cur.close()
    conn.close()

    return [
        {
            "chunk_id": r[0],
            "file_path": r[1],
            "file_name": r[2],
            "raw_content": r[3],
            "start_line": r[4],
            "end_line": r[5],
            "source": "keyword"
        }
        for r in rows
    ]


def get_repo(repo_full_name: str) -> dict | None:
    """
    Fetches repo metadata from PostgreSQL.
    Used to check if a repo is already indexed.
    """
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT owner, repo_name, full_name, description,
               language, stars, total_files, total_chunks
        FROM repos WHERE full_name = %s;
    """, (repo_full_name,))

    row = cur.fetchone()
    cur.close()
    conn.close()

    if not row:
        return None

    return {
        "owner": row[0], "repo_name": row[1],
        "full_name": row[2], "description": row[3],
        "language": row[4], "stars": row[5],
        "total_files": row[6], "total_chunks": row[7]
    }