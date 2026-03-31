# app.py
from flask import Flask, request, jsonify
from services.github_service import fetch_repository
from services.chunker_service import chunk_repository      # ← NEW

app = Flask(__name__)


@app.route("/")
def index():
    return jsonify({"message": "GitInsight AI is running ✅", "version": "Day 2"})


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


# ── NEW ROUTE — DAY 2 ──────────────────────────────────────
@app.route("/api/chunk-repo", methods=["POST"])
def chunk_repo():
    """
    POST /api/chunk-repo
    Body: { "url": "https://github.com/owner/repo" }

    Fetches the repo AND chunks all files.
    Day 3 will embed these chunks and store them in Milvus.
    """
    data = request.get_json()
    if not data or "url" not in data:
        return jsonify({"error": "Missing 'url' in request body"}), 400

    github_url = data["url"].strip()

    try:
        # Step 1: Fetch (Day 1)
        fetch_result = fetch_repository(github_url)

        # Step 2: Chunk (Day 2)
        chunk_result = chunk_repository(fetch_result)

        # Return stats + a sample chunk so you can verify output
        sample_chunk = chunk_result["chunks"][0] if chunk_result["chunks"] else None

        return jsonify({
            "success": True,
            "repo_info": chunk_result["repo_info"],
            "total_files": chunk_result["total_files"],
            "total_chunks": chunk_result["total_chunks"],
            "file_chunk_counts": chunk_result["file_chunk_counts"],
            "sample_chunk": sample_chunk   # Preview first chunk
        })

    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        return jsonify({"error": f"Unexpected error: {str(e)}"}), 500


if __name__ == "__main__":
    app.run(debug=True, port=5000)