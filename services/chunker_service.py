# services/chunker_service.py
# PURPOSE: Takes raw file content from github_service and splits it
# into embeddable chunks with full metadata attached to each chunk.

import os

# --- CHUNKING CONFIGURATION ---
CHUNK_SIZE = 60        # Lines per chunk
CHUNK_OVERLAP = 10     # Overlap between chunks to avoid cutting logic mid-way
MIN_CHUNK_LINES = 5    # Skip chunks smaller than this
MAX_CHUNK_CHARS = 3000 # Hard cap to stay within embedding model limits


def split_into_chunks(content: str) -> list:
    """
    Splits file content into overlapping line-based chunks.
    
    WHY LINES INSTEAD OF CHARACTERS?
    Code is structured by lines — functions, classes, logic blocks.
    Splitting by lines keeps code semantically intact.
    
    Returns list of (chunk_text, start_line, end_line) tuples.
    """
    lines = content.splitlines()
    chunks = []

    start = 0
    while start < len(lines):
        end = start + CHUNK_SIZE
        chunk_lines = lines[start:end]
        chunk_text = "\n".join(chunk_lines).strip()

        if len(chunk_lines) >= MIN_CHUNK_LINES and len(chunk_text) > 20:
            if len(chunk_text) > MAX_CHUNK_CHARS:
                chunk_text = chunk_text[:MAX_CHUNK_CHARS]
            chunks.append((chunk_text, start + 1, min(end, len(lines))))

        # Sliding window — move forward by (CHUNK_SIZE - OVERLAP)
        start += CHUNK_SIZE - CHUNK_OVERLAP

    return chunks


def add_file_context(chunk_text: str, file_path: str, extension: str) -> str:
    """
    Prepends the file path as a comment to each chunk.
    
    WHY: When the embedding model encodes this chunk, it also encodes
    the file path — so queries like 'authentication logic' can match
    chunks from 'auth.py' more strongly.
    """
    prefixes = {
        ".py": "#", ".rb": "#", ".sh": "#",
        ".js": "//", ".ts": "//", ".jsx": "//", ".tsx": "//",
        ".java": "//", ".cpp": "//", ".c": "//", ".cs": "//",
        ".go": "//", ".rs": "//", ".kt": "//",
        ".html": "<!--", ".css": "/*",
        ".sql": "--",
        ".md": "", ".json": "", ".yaml": "", ".yml": "", ".txt": ""
    }
    prefix = prefixes.get(extension, "#")

    if prefix == "<!--":
        header = f"<!-- File: {file_path} -->\n"
    elif prefix == "/*":
        header = f"/* File: {file_path} */\n"
    elif prefix == "":
        header = f"[File: {file_path}]\n"
    else:
        header = f"{prefix} File: {file_path}\n"

    return header + chunk_text


def chunk_file(file: dict, owner: str, repo_name: str) -> list:
    """
    Processes a single file and returns a list of chunk dicts
    with full metadata attached to each chunk.
    """
    path = file["path"]
    content = file["content"]
    extension = file.get("extension", "")
    file_name = os.path.basename(path)

    raw_chunks = split_into_chunks(content)

    if not raw_chunks:
        return []

    result = []
    for i, (chunk_text, start_line, end_line) in enumerate(raw_chunks):
        enriched_text = add_file_context(chunk_text, path, extension)

        # Unique ID for this chunk — used as primary key in DB later
        chunk_id = f"{owner}/{repo_name}::{path}::{i}"

        result.append({
            "chunk_id": chunk_id,
            "content": enriched_text,       # Goes into embedding model
            "raw_content": chunk_text,       # Original without header
            "file_path": path,
            "file_name": file_name,
            "extension": extension,
            "repo_name": repo_name,
            "owner": owner,
            "chunk_index": i,
            "total_chunks_in_file": len(raw_chunks),
            "start_line": start_line,
            "end_line": end_line,
        })

    return result


def chunk_repository(fetch_result: dict) -> dict:
    """
    MAIN FUNCTION — Called by Flask routes.
    
    Takes the full output from fetch_repository() (Day 1)
    and processes ALL files into chunks.
    """
    files = fetch_result["files"]
    owner = fetch_result["owner"]
    repo_name = fetch_result["repo"]
    repo_info = fetch_result["repo_info"]

    all_chunks = []
    file_chunk_counts = {}

    print(f"[Chunker] Processing {len(files)} files...")

    for file in files:
        chunks = chunk_file(file, owner, repo_name)
        all_chunks.extend(chunks)
        file_chunk_counts[file["path"]] = len(chunks)
        print(f"[Chunker] {file['path']} → {len(chunks)} chunks")

    print(f"[Chunker] Total chunks: {len(all_chunks)}")

    return {
        "repo_info": repo_info,
        "owner": owner,
        "repo_name": repo_name,
        "chunks": all_chunks,
        "total_chunks": len(all_chunks),
        "total_files": len(files),
        "file_chunk_counts": file_chunk_counts
    }