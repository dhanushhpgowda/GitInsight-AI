# services/advanced_service.py
# PURPOSE: Advanced AI features built on top of the RAG pipeline.
# 1. Architecture explanation — understand how the repo is structured
# 2. README generation — generate professional README for any repo
# 3. Improved citation formatting

import os
from groq import Groq
from dotenv import load_dotenv
from database.postgres_client import get_repo, keyword_search

load_dotenv()

groq_client = Groq(api_key=os.getenv("GROQ_API_KEY"))
LLM_MODEL = "llama-3.3-70b-versatile"


def get_repo_file_structure(repo_full_name: str) -> list:
    """
    Fetches a sample of chunks to understand the repo structure.
    WHY: We use file paths from chunks to reconstruct folder structure
    without needing to call GitHub API again.
    """
    import psycopg2
    from database.postgres_client import get_connection

    conn = get_connection()
    cur = conn.cursor()

    # Get unique file paths — this gives us the folder structure
    cur.execute("""
        SELECT DISTINCT file_path, extension
        FROM chunks
        WHERE repo_full_name = %s
        ORDER BY file_path;
    """, (repo_full_name,))

    rows = cur.fetchall()
    cur.close()
    conn.close()

    return [{"file_path": r[0], "extension": r[1]} for r in rows]


def get_key_files_content(repo_full_name: str) -> str:
    """
    Fetches content of important files like README, main entry points,
    config files — these give the LLM the best understanding of the project.
    
    WHY: Architecture explanation needs to understand the project at a high
    level — entry points, configs, and structure matter most.
    """
    important_keywords = [
        "main", "app", "index", "config",
        "setup", "readme", "__init__", "server"
    ]

    seen_paths = set()
    content_parts = []
    total_chars = 0
    MAX_CHARS = 4000

    for keyword in important_keywords:
        if total_chars >= MAX_CHARS:
            break

        chunks = keyword_search(repo_full_name, keyword, limit=2)
        for chunk in chunks:
            if chunk["file_path"] not in seen_paths:
                seen_paths.add(chunk["file_path"])
                snippet = (
                    f"[{chunk['file_path']}]\n"
                    f"{chunk['raw_content'][:500]}\n"
                )
                content_parts.append(snippet)
                total_chars += len(snippet)

    return "\n---\n".join(content_parts)


def generate_architecture_explanation(repo_full_name: str) -> dict:
    """
    MAIN FUNCTION — Generates a detailed architecture explanation.

    WHY THIS APPROACH?
    Instead of asking the LLM to guess, we give it:
    1. The full file/folder structure
    2. Key file contents (entry points, configs)
    Then ask it to explain the architecture based on real code.
    """
    print(f"[Advanced] Generating architecture for {repo_full_name}...")

    # Step 1: Get file structure
    files = get_repo_file_structure(repo_full_name)
    repo_info = get_repo(repo_full_name)

    if not files:
        return {
            "error": f"No files found for {repo_full_name}. Index the repo first."
        }

    # Step 2: Format file tree for the prompt
    file_tree = "\n".join([f["file_path"] for f in files])

    # Step 3: Get key file contents
    key_content = get_key_files_content(repo_full_name)

    # Step 4: Build prompt
    prompt = f"""You are an expert software architect analyzing a GitHub repository.

Repository: {repo_full_name}
Language: {repo_info.get('language', 'Unknown')}
Description: {repo_info.get('description', 'No description')}

## File Structure:
{file_tree}

## Key File Contents:
{key_content}

## Your Task:
Provide a comprehensive architecture explanation covering:

1. **Project Overview** — What this project does and its purpose
2. **Folder Structure** — What each major folder/module contains
3. **Core Components** — The main classes, modules, or services
4. **Data Flow** — How data moves through the system
5. **Design Patterns** — Any patterns you can identify (MVC, Factory, etc.)
6. **Entry Points** — Where the application starts
7. **Dependencies & Integrations** — Key external libraries used

Be specific and reference actual file paths from the structure above.
Format your response with clear headers and bullet points."""

    # Step 5: Call Groq LLM
    response = groq_client.chat.completions.create(
        model=LLM_MODEL,
        messages=[
            {
                "role": "system",
                "content": "You are an expert software architect who explains "
                           "codebases clearly and accurately."
            },
            {
                "role": "user",
                "content": prompt
            }
        ],
        temperature=0.3,
        max_tokens=2048,
    )

    explanation = response.choices[0].message.content

    print(f"[Advanced] Architecture explanation generated ✅")

    return {
        "repo_full_name": repo_full_name,
        "explanation": explanation,
        "total_files_analyzed": len(files),
        "language": repo_info.get("language", "Unknown")
    }


def generate_readme(repo_full_name: str) -> dict:
    """
    MAIN FUNCTION — Generates a professional README.md for the repo.

    WHY: Many repos have missing or poor READMEs.
    We analyze the actual code to generate an accurate one.
    """
    print(f"[Advanced] Generating README for {repo_full_name}...")

    # Get repo info + file structure + key content
    repo_info = get_repo(repo_full_name)
    files = get_repo_file_structure(repo_full_name)
    key_content = get_key_files_content(repo_full_name)

    if not files:
        return {
            "error": f"No files found for {repo_full_name}. Index the repo first."
        }

    file_tree = "\n".join([f["file_path"] for f in files[:40]])

    # Detect language breakdown
    from collections import Counter
    ext_counts = Counter([f["extension"] for f in files if f["extension"]])
    top_languages = ", ".join(
        [f"{ext}({count})" for ext, count in ext_counts.most_common(5)]
    )

    prompt = f"""You are a technical writer generating a professional README.md file.

Repository: {repo_full_name}
Description: {repo_info.get('description', 'No description available')}
Primary Language: {repo_info.get('language', 'Unknown')}
File Extensions Found: {top_languages}
Total Files: {repo_info.get('total_files', 0)}

## File Structure:
{file_tree}

## Key File Contents:
{key_content}

## Generate a complete, professional README.md with these sections:

# {repo_full_name.split('/')[1]}

Include ALL of these sections:
1. **Project Title + Badges** (language, license if detected)
2. **Description** — Clear explanation of what this project does
3. **Features** — Key features as bullet points
4. **Tech Stack** — Technologies and frameworks used
5. **Project Structure** — Folder structure explanation
6. **Installation** — Step by step setup instructions
7. **Usage** — How to run and use the project
8. **API Reference** — If it has APIs, document them
9. **Contributing** — How to contribute
10. **License** — License info if found

Use proper markdown formatting. Be specific based on the actual code.
Generate ONLY the README content, no extra commentary."""

    response = groq_client.chat.completions.create(
        model=LLM_MODEL,
        messages=[
            {
                "role": "system",
                "content": "You are an expert technical writer who creates "
                           "clear, professional README files for software projects."
            },
            {
                "role": "user",
                "content": prompt
            }
        ],
        temperature=0.3,
        max_tokens=2048,
    )

    readme_content = response.choices[0].message.content

    print(f"[Advanced] README generated ✅")

    return {
        "repo_full_name": repo_full_name,
        "readme": readme_content,
        "total_files_analyzed": len(files)
    }


def format_chat_response(answer: str, file_references: list) -> dict:
    """
    Improves the formatting of chat responses for the UI.

    WHY: Raw LLM output needs to be structured properly
    so the frontend can display it cleanly with citations.
    """
    # Format file references with line numbers
    formatted_refs = []
    for i, ref in enumerate(file_references, 1):
        formatted_refs.append({
            "index": i,
            "file_path": ref["file_path"],
            "file_name": ref["file_name"],
            "lines": f"{ref.get('start_line', '?')}-{ref.get('end_line', '?')}",
            "source": ref.get("source", "semantic"),
            # GitHub URL for direct file linking (Day 6 frontend)
            "github_url": None  # Will be filled when we have repo URL
        })

    return {
        "answer": answer,
        "file_references": formatted_refs,
        "total_references": len(formatted_refs)
    }