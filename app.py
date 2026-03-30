# app.py
# PURPOSE: Flask entry point. Routes only — no logic here.
# Logic lives in services/

from flask import Flask, request, jsonify
from services.github_service import fetch_repository

app = Flask(__name__)


@app.route("/")
def index():
    return jsonify({"message": "GitInsight AI is running ✅", "version": "Day 1"})


@app.route("/api/fetch-repo", methods=["POST"])
def fetch_repo():
    """
    POST /api/fetch-repo
    Body: { "url": "https://github.com/owner/repo" }
    
    Returns repo info + all fetched code files.
    Day 2 will add chunking on top of this.
    """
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
            # Preview only — don't dump full content in response
            "files_preview": [
                {"path": f["path"], "size": f["size"], "extension": f["extension"]}
                for f in result["files"]
            ]
        })
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        return jsonify({"error": f"Unexpected error: {str(e)}"}), 500


if __name__ == "__main__":
    app.run(debug=True, port=5000)