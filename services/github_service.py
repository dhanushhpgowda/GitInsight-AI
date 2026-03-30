# services/github_service.py
# PURPOSE: Everything related to fetching code from GitHub lives here.
# This is the only file that talks to the GitHub API.

import os
import requests
import base64
from dotenv import load_dotenv

load_dotenv()

# Your GitHub token from .env — gives us higher rate limits
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")

# These are the file extensions we care about (code files only)
# We skip images, fonts, lock files, etc.
SUPPORTED_EXTENSIONS = {
    ".py", ".js", ".ts", ".jsx", ".tsx",
    ".java", ".cpp", ".c", ".h", ".cs",
    ".go", ".rb", ".php", ".rs", ".kt",
    ".html", ".css", ".md", ".json", ".yaml", ".yml",
    ".sh", ".sql", ".env.example", ".txt"
}

# Files/folders we always skip — they add noise, not value
SKIP_PATHS = {
    "node_modules", ".git", "__pycache__", ".venv",
    "venv", "dist", "build", ".next", "vendor",
    "package-lock.json", "yarn.lock", "poetry.lock"
}


def parse_github_url(url: str) -> dict:
    """
    Takes a GitHub URL like:
      https://github.com/username/reponame
    and returns:
      { "owner": "username", "repo": "reponame" }
    
    WHY: We need owner + repo separately to call GitHub's API.
    """
    url = url.rstrip("/").replace("https://github.com/", "")
    parts = url.split("/")
    
    if len(parts) < 2:
        raise ValueError("Invalid GitHub URL. Format: https://github.com/owner/repo")
    
    return {
        "owner": parts[0],
        "repo": parts[1]
    }


def get_headers() -> dict:
    """
    Returns auth headers for GitHub API requests.
    WHY: Authenticated requests get 5000 req/hr vs 60 without token.
    """
    headers = {"Accept": "application/vnd.github.v3+json"}
    if GITHUB_TOKEN:
        headers["Authorization"] = f"token {GITHUB_TOKEN}"
    return headers


def get_repo_info(owner: str, repo: str) -> dict:
    """
    Fetches basic repo metadata — name, description, language, stars.
    WHY: We show this on the UI and use description for README generation later.
    """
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
    """
    Fetches the full file tree of the repo recursively.
    Returns a flat list of all file paths and their metadata.
    
    WHY: GitHub's /git/trees?recursive=1 gives us EVERY file path
    in one single API call — much faster than crawling folders.
    """
    url = f"https://api.github.com/repos/{owner}/{repo}/git/trees/{branch}?recursive=1"
    response = requests.get(url, headers=get_headers())
    
    if response.status_code == 404:
        # Try 'master' branch if 'main' doesn't work
        url = url.replace(f"/{branch}?", "/master?")
        response = requests.get(url, headers=get_headers())
    
    response.raise_for_status()
    data = response.json()
    
    # Filter: only blobs (files), not trees (folders)
    return [item for item in data.get("tree", []) if item["type"] == "blob"]


def should_include_file(path: str) -> bool:
    """
    Decides if a file is worth fetching.
    WHY: We don't want to embed node_modules or binary files.
    Returns True if the file should be included.
    """
    # Check if any skip path is in the file path
    for skip in SKIP_PATHS:
        if skip in path:
            return False
    
    # Check if file extension is in our supported list
    ext = os.path.splitext(path)[1].lower()
    return ext in SUPPORTED_EXTENSIONS


def fetch_file_content(owner: str, repo: str, path: str) -> str | None:
    """
    Fetches the raw content of a single file from GitHub.
    WHY: GitHub returns file content as base64 encoded — we decode it here.
    Returns the file content as a string, or None if it fails.
    """
    url = f"https://api.github.com/repos/{owner}/{repo}/contents/{path}"
    response = requests.get(url, headers=get_headers())
    
    if response.status_code != 200:
        return None
    
    data = response.json()
    
    # GitHub returns content as base64 — decode it
    if data.get("encoding") == "base64":
        try:
            content = base64.b64decode(data["content"]).decode("utf-8", errors="ignore")
            return content
        except Exception:
            return None  # Skip binary files that fail to decode
    
    return None


def fetch_repository(github_url: str, max_files: int = 80) -> dict:
    """
    MAIN FUNCTION — Called by Flask routes.
    
    Takes a GitHub URL, fetches all relevant code files,
    and returns a structured dict ready for chunking (Day 2).
    
    WHY max_files=80: Large repos can have thousands of files.
    We cap it to avoid hitting API limits and keeping processing fast.
    """
    # Step 1: Parse the URL
    parsed = parse_github_url(github_url)
    owner, repo = parsed["owner"], parsed["repo"]
    
    # Step 2: Get repo metadata
    print(f"[GitHub] Fetching repo info for {owner}/{repo}...")
    repo_info = get_repo_info(owner, repo)
    branch = repo_info["default_branch"]
    
    # Step 3: Get full file tree
    print(f"[GitHub] Fetching file tree (branch: {branch})...")
    all_files = get_file_tree(owner, repo, branch)
    
    # Step 4: Filter to only code files
    code_files = [f for f in all_files if should_include_file(f["path"])]
    print(f"[GitHub] Found {len(code_files)} code files (filtered from {len(all_files)} total)")
    
    # Step 5: Limit file count to avoid API overload
    if len(code_files) > max_files:
        print(f"[GitHub] Capping at {max_files} files...")
        code_files = code_files[:max_files]
    
    # Step 6: Fetch actual file contents
    fetched_files = []
    for i, file in enumerate(code_files):
        print(f"[GitHub] Fetching {i+1}/{len(code_files)}: {file['path']}")
        content = fetch_file_content(owner, repo, file["path"])
        
        if content and len(content.strip()) > 10:  # Skip empty/tiny files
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