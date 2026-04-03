# services/github_service.py
# PURPOSE: Everything related to fetching code from GitHub lives here.

import os
import time
import requests
import base64
from dotenv import load_dotenv

load_dotenv()

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")

SUPPORTED_EXTENSIONS = {
    ".py", ".js", ".ts", ".jsx", ".tsx",
    ".java", ".cpp", ".c", ".h", ".cs",
    ".go", ".rb", ".php", ".rs", ".kt",
    ".html", ".css", ".md", ".json", ".yaml", ".yml",
    ".sh", ".sql", ".env.example", ".txt"
}

SKIP_PATHS = {
    "node_modules", ".git", "__pycache__", ".venv",
    "venv", "dist", "build", ".next", "vendor",
    "package-lock.json", "yarn.lock", "poetry.lock"
}


def parse_github_url(url: str) -> dict:
    url = url.rstrip("/").replace("https://github.com/", "")
    parts = url.split("/")
    if len(parts) < 2:
        raise ValueError("Invalid GitHub URL. Format: https://github.com/owner/repo")
    return {"owner": parts[0], "repo": parts[1]}


def get_headers() -> dict:
    headers = {"Accept": "application/vnd.github.v3+json"}
    if GITHUB_TOKEN:
        headers["Authorization"] = f"token {GITHUB_TOKEN}"
    return headers


def get_repo_info(owner: str, repo: str) -> dict:
    url = f"https://api.github.com/repos/{owner}/{repo}"
    response = requests.get(url, headers=get_headers())
    if response.status_code == 404:
        raise ValueError(f"Repository '{owner}/{repo}' not found.")
    if response.status_code == 403:
        raise ValueError("GitHub rate limit hit. Add a GITHUB_TOKEN in .env")
    response.raise_for_status()
    data = response.json()
    return {
        "name": data.get("name"),
        "full_name": data.get("full_name"),
        "description": data.get("description", ""),
        "language": data.get("language", ""),
        "stars": data.get("stargazers_count", 0),
        "default_branch": data.get("default_branch", "main"),
        "topics": data.get("topics", [])
    }


def get_file_tree(owner: str, repo: str, branch: str = "main") -> list:
    url = f"https://api.github.com/repos/{owner}/{repo}/git/trees/{branch}?recursive=1"
    response = requests.get(url, headers=get_headers())
    if response.status_code == 404:
        url = url.replace(f"/{branch}?", "/master?")
        response = requests.get(url, headers=get_headers())
    response.raise_for_status()
    data = response.json()
    return [item for item in data.get("tree", []) if item["type"] == "blob"]


def should_include_file(path: str) -> bool:
    for skip in SKIP_PATHS:
        if skip in path:
            return False
    ext = os.path.splitext(path)[1].lower()
    return ext in SUPPORTED_EXTENSIONS


def fetch_file_content(owner: str, repo: str, path: str, retries: int = 3) -> str | None:
    """
    Fetches file content with retry logic.
    
    WHY RETRIES: SSL errors and network drops are common with GitHub API
    when fetching many files. Retrying with a small delay fixes 99% of cases.
    """
    url = f"https://api.github.com/repos/{owner}/{repo}/contents/{path}"

    for attempt in range(retries):
        try:
            response = requests.get(
                url,
                headers=get_headers(),
                timeout=15  # ← Timeout prevents hanging forever
            )

            if response.status_code != 200:
                return None

            data = response.json()

            if data.get("encoding") == "base64":
                try:
                    content = base64.b64decode(data["content"]).decode("utf-8", errors="ignore")
                    return content
                except Exception:
                    return None

        except Exception as e:
            print(f"[GitHub] Attempt {attempt + 1}/{retries} failed for {path}: {e}")
            if attempt < retries - 1:
                time.sleep(2)  # Wait 2 seconds before retrying
            else:
                print(f"[GitHub] Skipping {path} after {retries} failed attempts")
                return None

    return None


def fetch_repository(github_url: str, max_files: int = 80) -> dict:
    parsed = parse_github_url(github_url)
    owner, repo = parsed["owner"], parsed["repo"]

    print(f"[GitHub] Fetching repo info for {owner}/{repo}...")
    repo_info = get_repo_info(owner, repo)
    branch = repo_info["default_branch"]

    print(f"[GitHub] Fetching file tree (branch: {branch})...")
    all_files = get_file_tree(owner, repo, branch)

    code_files = [f for f in all_files if should_include_file(f["path"])]
    print(f"[GitHub] Found {len(code_files)} code files (filtered from {len(all_files)} total)")

    if len(code_files) > max_files:
        print(f"[GitHub] Capping at {max_files} files...")
        code_files = code_files[:max_files]

    fetched_files = []
    for i, file in enumerate(code_files):
        print(f"[GitHub] Fetching {i+1}/{len(code_files)}: {file['path']}")
        content = fetch_file_content(owner, repo, file["path"])

        if content and len(content.strip()) > 10:
            fetched_files.append({
                "path": file["path"],
                "content": content,
                "size": file.get("size", 0),
                "extension": os.path.splitext(file["path"])[1].lower()
            })

    print(f"[GitHub] Successfully fetched {len(fetched_files)} files")

    return {
        "repo_info": repo_info,
        "files": fetched_files,
        "total_files": len(fetched_files),
        "owner": owner,
        "repo": repo
    }