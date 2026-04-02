# services/rag_service.py
# PURPOSE: The core RAG (Retrieval Augmented Generation) logic.
# This is the brain of GitInsight AI.
#
# FLOW:
# 1. Embed the user's query
# 2. Semantic search in Milvus (meaning-based)
# 3. Keyword search in PostgreSQL (exact match)
# 4. Combine + deduplicate results
# 5. Build prompt with context
# 6. Send to Groq LLM
# 7. Return answer + file references

import os
from groq import Groq
from dotenv import load_dotenv

from services.embedding_service import embed_text
from database.milvus_client import semantic_search
from database.postgres_client import keyword_search, fetch_chunks_by_ids

load_dotenv()

# Initialize Groq client once
groq_client = Groq(api_key=os.getenv("GROQ_API_KEY"))

# LLM settings
LLM_MODEL = "llama-3.3-70b-versatile"   # Best Groq model for code understanding
MAX_CONTEXT_CHUNKS = 8           # How many chunks to send to LLM
MAX_CONTEXT_CHARS = 6000         # Total character limit for context


def hybrid_search(query: str, repo_full_name: str) -> list:
    """
    Combines semantic search (Milvus) + keyword search (PostgreSQL).
    
    WHY HYBRID?
    - Semantic search finds conceptually similar code
      e.g. "how does login work" → finds auth functions
    - Keyword search finds exact matches
      e.g. "create_app" → finds that exact function name
    - Together they cover both types of queries much better.
    """
    # Step 1: Embed the query into a vector
    query_embedding = embed_text(query)

    # Step 2: Semantic search in Milvus — top 5 by meaning
    semantic_hits = semantic_search(
        query_embedding=query_embedding,
        repo_full_name=repo_full_name,
        limit=5
    )

    # Step 3: Fetch full content for semantic hits from PostgreSQL
    semantic_chunk_ids = [h["chunk_id"] for h in semantic_hits]
    semantic_chunks = fetch_chunks_by_ids(semantic_chunk_ids)

    # Attach similarity scores to semantic chunks
    score_map = {h["chunk_id"]: h["score"] for h in semantic_hits}
    for chunk in semantic_chunks:
        chunk["score"] = score_map.get(chunk["chunk_id"], 0.0)
        chunk["source"] = "semantic"

    # Step 4: Keyword search in PostgreSQL — top 5 by exact match
    keyword_chunks = keyword_search(
        repo_full_name=repo_full_name,
        query=query,
        limit=5
    )
    for chunk in keyword_chunks:
        chunk["score"] = 1.0  # Keyword matches get high fixed score
        chunk["source"] = "keyword"

    # Step 5: Combine + deduplicate by chunk_id
    seen_ids = set()
    combined = []

    # Semantic results first (usually higher quality)
    for chunk in semantic_chunks:
        if chunk["chunk_id"] not in seen_ids:
            seen_ids.add(chunk["chunk_id"])
            combined.append(chunk)

    # Then keyword results
    for chunk in keyword_chunks:
        if chunk["chunk_id"] not in seen_ids:
            seen_ids.add(chunk["chunk_id"])
            combined.append(chunk)

    # Sort by score descending
    combined.sort(key=lambda x: x.get("score", 0), reverse=True)

    print(f"[RAG] Hybrid search: {len(semantic_chunks)} semantic "
          f"+ {len(keyword_chunks)} keyword = {len(combined)} unique chunks")

    return combined[:MAX_CONTEXT_CHUNKS]


def build_context(chunks: list) -> str:
    """
    Formats retrieved chunks into a context string for the LLM.
    
    WHY FORMAT THIS WAY?
    The LLM needs to know which file each chunk came from
    so it can include file references in its answer.
    """
    context_parts = []
    total_chars = 0

    for i, chunk in enumerate(chunks):
        file_ref = f"[{chunk['file_path']} | Lines {chunk['start_line']}-{chunk['end_line']}]"
        chunk_text = f"{file_ref}\n{chunk['raw_content']}"

        # Stop adding if we exceed character limit
        if total_chars + len(chunk_text) > MAX_CONTEXT_CHARS:
            break

        context_parts.append(chunk_text)
        total_chars += len(chunk_text)

    return "\n\n---\n\n".join(context_parts)


def build_prompt(query: str, context: str, repo_name: str) -> str:
    """
    Builds the full prompt sent to the LLM.
    
    WHY THIS STRUCTURE?
    - Clear role definition helps the model stay focused
    - Numbered file references make citations easy
    - Explicit instruction to cite files improves answer quality
    """
    return f"""You are GitInsight AI, an expert code analyst assistant.
You are analyzing the GitHub repository: {repo_name}

You have been provided with relevant code chunks retrieved from this repository.
Use ONLY the provided code context to answer the question.
Always mention which files the relevant code is in.
If you cannot find the answer in the context, say so clearly.

## Retrieved Code Context:
{context}

## User Question:
{query}

## Instructions:
- Give a clear, structured answer
- Reference specific files using their paths
- If showing code examples, use markdown code blocks
- Be concise but complete

## Answer:"""


def extract_file_references(chunks: list) -> list:
    """
    Extracts unique file references from retrieved chunks.
    These are displayed in the UI as clickable citations.
    """
    seen = set()
    references = []

    for chunk in chunks:
        file_path = chunk["file_path"]
        if file_path not in seen:
            seen.add(file_path)
            references.append({
                "file_path": file_path,
                "file_name": chunk["file_name"],
                "start_line": chunk["start_line"],
                "end_line": chunk["end_line"],
                "source": chunk.get("source", "semantic")
            })

    return references


def chat_with_repo(query: str, repo_full_name: str) -> dict:
    """
    MAIN FUNCTION — Called by Flask chat route.
    
    Takes a user question + repo identifier,
    runs hybrid search, calls Groq LLM,
    returns answer + file references.
    """
    print(f"[RAG] Query: '{query}' | Repo: {repo_full_name}")

    # Step 1: Hybrid search
    chunks = hybrid_search(query, repo_full_name)

    if not chunks:
        return {
            "answer": "I couldn't find relevant code for your question. "
                      "Make sure the repository is indexed first.",
            "file_references": [],
            "chunks_used": 0
        }

    # Step 2: Build context from chunks
    context = build_context(chunks)

    # Step 3: Build prompt
    prompt = build_prompt(query, context, repo_full_name)

    # Step 4: Call Groq LLM
    print(f"[RAG] Sending to Groq LLM ({LLM_MODEL})...")
    response = groq_client.chat.completions.create(
        model=LLM_MODEL,
        messages=[
            {
                "role": "system",
                "content": "You are GitInsight AI, an expert at analyzing "
                           "and explaining code repositories."
            },
            {
                "role": "user",
                "content": prompt
            }
        ],
        temperature=0.2,      # Low temperature = more factual, less creative
        max_tokens=1024,
    )

    answer = response.choices[0].message.content

    # Step 5: Extract file references for UI display
    file_references = extract_file_references(chunks)

    print(f"[RAG] Answer generated ✅ | Files referenced: {len(file_references)}")

    return {
        "answer": answer,
        "file_references": file_references,
        "chunks_used": len(chunks)
    }