# app.py
from flask import Flask, request, jsonify
from services.github_service import fetch_repository
from services.chunker_service import chunk_repository
from services.embedding_service import embed_chunks          # ← NEW
from database.postgres_client import (                       # ← NEW
    init_tables, save_repo, save_chunks, get_repo
)
from database.milvus_client import init_collection, save_embeddings  # ← NEW

app = Flask(__name__)

# Initialize DB tables when app starts
init_tables()
init_collection()


@app.route("/")
def index():
    return jsonify({"message": "GitInsight AI is running ✅", "version": "Day 3"})


@app.route("/api/fetch-repo", methods=["POST"])
def fetch_repo():
    data = request.get_json()
    if not data or "url" not in data:
        return jsonify({"error": "Missing 'url' in request body"}), 400
    github_url = data["url"].strip()
    try:
        result = fetch_repository(github_url)
        return jsonify({
            "success": True,
            "repo_info": result["repo_info"],
            "total_files": result["total_files"],
            "files_preview": [
                {"path": f["path"], "size": f["size"], "extension": f["extension"]}
                for f in result["files"]
            ]
        })
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        return jsonify({"error": f"Unexpected error: {str(e)}"}), 500


@app.route("/api/chunk-repo", methods=["POST"])
def chunk_repo():
    data = request.get_json()
    if not data or "url" not in data:
        return jsonify({"error": "Missing 'url' in request body"}), 400
    github_url = data["url"].strip()
    try:
        fetch_result = fetch_repository(github_url)
        chunk_result = chunk_repository(fetch_result)
        sample_chunk = chunk_result["chunks"][0] if chunk_result["chunks"] else None
        return jsonify({
            "success": True,
            "repo_info": chunk_result["repo_info"],
            "total_files": chunk_result["total_files"],
            "total_chunks": chunk_result["total_chunks"],
            "sample_chunk": sample_chunk
        })
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        return jsonify({"error": f"Unexpected error: {str(e)}"}), 500


# ── NEW ROUTE — DAY 3 ──────────────────────────────────────
@app.route("/api/index-repo", methods=["POST"])
def index_repo():
    """
    POST /api/index-repo
    Body: { "url": "https://github.com/owner/repo" }

    Full pipeline: Fetch → Chunk → Embed → Store in Milvus + PostgreSQL
    This is the main ingestion endpoint. Day 4 will query from this.
    """
    data = request.get_json()
    if not data or "url" not in data:
        return jsonify({"error": "Missing 'url' in request body"}), 400

    github_url = data["url"].strip()

    try:
        # Step 1: Fetch
        print("[Pipeline] Step 1: Fetching repo...")
        fetch_result = fetch_repository(github_url)
        owner = fetch_result["owner"]
        repo_name = fetch_result["repo"]

        # Check if already indexed
        existing = get_repo(f"{owner}/{repo_name}")
        if existing:
            return jsonify({
                "success": True,
                "message": f"Repo '{owner}/{repo_name}' already indexed.",
                "repo_info": existing,
                "already_indexed": True
            })

        # Step 2: Chunk
        print("[Pipeline] Step 2: Chunking...")
        chunk_result = chunk_repository(fetch_result)
        chunks = chunk_result["chunks"]

        # Step 3: Embed
        print("[Pipeline] Step 3: Generating embeddings...")
        embeddings = embed_chunks(chunks)

        # Step 4: Store in PostgreSQL
        print("[Pipeline] Step 4: Saving to PostgreSQL...")
        save_repo(
            repo_info=fetch_result["repo_info"],
            owner=owner,
            repo_name=repo_name,
            total_files=chunk_result["total_files"],
            total_chunks=chunk_result["total_chunks"]
        )
        save_chunks(chunks)

        # Step 5: Store in Milvus
        print("[Pipeline] Step 5: Saving to Milvus...")
        save_embeddings(chunks, embeddings)

        return jsonify({
            "success": True,
            "message": f"Repo '{owner}/{repo_name}' indexed successfully!",
            "owner": owner,
            "repo_name": repo_name,
            "total_files": chunk_result["total_files"],
            "total_chunks": chunk_result["total_chunks"]
        })

    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        return jsonify({"error": f"Unexpected error: {str(e)}"}), 500


if __name__ == "__main__":
    app.run(debug=True, port=5000)