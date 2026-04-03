# app.py
from flask import Flask, request, jsonify
from services.github_service import fetch_repository
from services.chunker_service import chunk_repository
from services.embedding_service import embed_chunks
from services.rag_service import chat_with_repo
from services.advanced_service import (                          # ← NEW
    generate_architecture_explanation,
    generate_readme,
    format_chat_response
)
from database.postgres_client import (
    init_tables, save_repo, save_chunks, get_repo
)
from database.milvus_client import init_collection, save_embeddings

app = Flask(__name__)

init_tables()
init_collection()


@app.route("/")
def index():
    return jsonify({"message": "GitInsight AI is running ✅", "version": "Day 5"})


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


@app.route("/api/index-repo", methods=["POST"])
def index_repo():
    data = request.get_json()
    if not data or "url" not in data:
        return jsonify({"error": "Missing 'url' in request body"}), 400
    github_url = data["url"].strip()
    try:
        print("[Pipeline] Step 1: Fetching repo...")
        fetch_result = fetch_repository(github_url)
        owner = fetch_result["owner"]
        repo_name = fetch_result["repo"]

        existing = get_repo(f"{owner}/{repo_name}")
        if existing:
            return jsonify({
                "success": True,
                "message": f"Repo '{owner}/{repo_name}' already indexed.",
                "repo_info": existing,
                "already_indexed": True
            })

        print("[Pipeline] Step 2: Chunking...")
        chunk_result = chunk_repository(fetch_result)
        chunks = chunk_result["chunks"]

        print("[Pipeline] Step 3: Generating embeddings...")
        embeddings = embed_chunks(chunks)

        print("[Pipeline] Step 4: Saving to PostgreSQL...")
        save_repo(
            repo_info=fetch_result["repo_info"],
            owner=owner,
            repo_name=repo_name,
            total_files=chunk_result["total_files"],
            total_chunks=chunk_result["total_chunks"]
        )
        save_chunks(chunks)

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


@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json()
    if not data or "query" not in data or "repo_full_name" not in data:
        return jsonify({
            "error": "Missing 'query' or 'repo_full_name' in request body"
        }), 400

    query = data["query"].strip()
    repo_full_name = data["repo_full_name"].strip()

    if not query:
        return jsonify({"error": "Query cannot be empty"}), 400

    repo = get_repo(repo_full_name)
    if not repo:
        return jsonify({
            "error": f"Repo '{repo_full_name}' is not indexed yet."
        }), 404

    try:
        result = chat_with_repo(query, repo_full_name)
        # Use improved formatter from Day 5
        formatted = format_chat_response(
            result["answer"],
            result["file_references"]
        )
        return jsonify({
            "success": True,
            "query": query,
            "answer": formatted["answer"],
            "file_references": formatted["file_references"],
            "total_references": formatted["total_references"],
            "chunks_used": result["chunks_used"]
        })
    except Exception as e:
        return jsonify({"error": f"Chat error: {str(e)}"}), 500


# ── NEW ROUTES — DAY 5 ─────────────────────────────────────

@app.route("/api/architecture", methods=["POST"])
def architecture():
    """
    POST /api/architecture
    Body: { "repo_full_name": "pallets/flask" }

    Returns a detailed architecture explanation of the repo.
    """
    data = request.get_json()
    if not data or "repo_full_name" not in data:
        return jsonify({"error": "Missing 'repo_full_name'"}), 400

    repo_full_name = data["repo_full_name"].strip()

    repo = get_repo(repo_full_name)
    if not repo:
        return jsonify({
            "error": f"Repo '{repo_full_name}' is not indexed yet."
        }), 404

    try:
        result = generate_architecture_explanation(repo_full_name)
        return jsonify({"success": True, **result})
    except Exception as e:
        return jsonify({"error": f"Architecture error: {str(e)}"}), 500


@app.route("/api/generate-readme", methods=["POST"])
def generate_readme_route():
    """
    POST /api/generate-readme
    Body: { "repo_full_name": "pallets/flask" }

    Generates a professional README.md for the repo.
    """
    data = request.get_json()
    if not data or "repo_full_name" not in data:
        return jsonify({"error": "Missing 'repo_full_name'"}), 400

    repo_full_name = data["repo_full_name"].strip()

    repo = get_repo(repo_full_name)
    if not repo:
        return jsonify({
            "error": f"Repo '{repo_full_name}' is not indexed yet."
        }), 404

    try:
        result = generate_readme(repo_full_name)
        return jsonify({"success": True, **result})
    except Exception as e:
        return jsonify({"error": f"README generation error: {str(e)}"}), 500


if __name__ == "__main__":
    app.run(debug=True, port=5000)