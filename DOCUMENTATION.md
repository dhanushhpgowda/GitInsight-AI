GitInsight AI — Technical Documentation
Complete technical reference for developers, contributors, and reviewers.
Table of Contents
Project Overview
System Architecture
Component Breakdown
Database Design
API Reference
RAG Pipeline Deep Dive
Configuration Reference
Error Handling
Known Limitations
Future Improvements
1. Project Overview
GitInsight AI is a production-style AI system built on a Retrieval Augmented Generation (RAG)
architecture. It allows developers to interact with any public GitHub repository using natural
language — asking questions about code structure, logic, patterns, and more.
Problem It Solves
Reading and understanding an unfamiliar codebase takes hours. GitInsight AI reduces that to
seconds by letting you ask questions and get answers grounded in the actual source code.
Core Capabilities
Capability
Description
Repo Ingestion
Fetches and processes any public GitHub repo
Hybrid Search
Combines vector + keyword search for best retrieval
AI Chat
Answers questions using Groq LLM with code context
Architecture Analysis
Explains project structure and design patterns
README Generation
Generates professional README from source code
Multi-Repo Support
Index and switch between multiple repositories
2. System Architecture
┌─────────────────────────────────────────────────────┐
│                    FRONTEND                          │
│         Flask Templates (HTML + CSS + JS)            │
│    Home Page (index.html) │ Chat Page (chat.html)    │
└──────────────────┬──────────────────────────────────┘
                   │ HTTP Requests
┌──────────────────▼──────────────────────────────────┐
│                   FLASK BACKEND                      │
│                     app.py                           │
│   /api/index-repo  │  /api/chat  │  /api/architecture│
└──────┬─────────────┬─────────────┬───────────────────┘
       │             │             │
┌──────▼──────┐ ┌────▼─────┐ ┌────▼──────────┐
│   GitHub    │ │   RAG    │ │   Advanced    │
│  Service    │ │ Service  │ │   Service     │
│(fetch code) │ │(hybrid   │ │(arch+readme)  │
│             │ │ search)  │ │               │
└──────┬──────┘ └────┬─────┘ └───────────────┘
       │             │
┌──────▼─────────────▼──────────────────────────────┐
│              DATA LAYER                            │
│                                                    │
│   ┌─────────────────┐    ┌────────────────────┐   │
│   │     Milvus      │    │    PostgreSQL       │   │
│   │  Vector Store   │    │  Metadata Store     │   │
│   │  (embeddings)   │    │  (chunks + repos)   │   │
│   └─────────────────┘    └────────────────────┘   │
└───────────────────────────────────────────────────┘
3. Component Breakdown
app.py — Flask Entry Point
The main application file. Contains only route definitions — no business logic.
All logic is delegated to service files.
Routes:
Route
Method
Description
/
GET
Renders home page
/chat
GET
Renders chat page
/api/index-repo
POST
Full ingestion pipeline
/api/chat
POST
RAG chat endpoint
/api/architecture
POST
Architecture generation
/api/generate-readme
POST
README generation
/api/list-repos
GET
Lists all indexed repos
services/github_service.py — GitHub Fetcher
Responsible for all communication with the GitHub API.
Key Functions:
Function
Purpose
parse_github_url()
Extracts owner/repo from URL
get_repo_info()
Fetches repo metadata
get_file_tree()
Gets full file list in one API call
should_include_file()
Filters out noise files
fetch_file_content()
Downloads + decodes file content with retries
fetch_repository()
Main function — orchestrates full fetch
Retry Logic:
Every file fetch retries up to 3 times with a 2-second delay between attempts.
This handles SSL errors and GitHub API timeouts gracefully.
File Filtering:
Files are included only if their extension matches the supported list:
.py .js .ts .jsx .tsx .java .cpp .c .go .rb .php .rs .kt .html .css .md .json .yaml .sql
Excluded paths: node_modules .git __pycache__ .venv dist build .next vendor
services/chunker_service.py — Code Chunker
Splits raw file content into embeddable chunks.
Chunking Strategy:
Parameter
Value
Reason
Method
Sliding window (line-based)
Preserves code structure
Chunk size
60 lines
Captures complete functions
Overlap
10 lines
Prevents logic from being cut
Min chunk
5 lines
Skips trivially small fragments
Max chars
3000 characters
Stays within embedding token limits
File Context Injection:
Each chunk gets the file path prepended as a comment:
# File: src/flask/app.py
def create_app(config=None):
    ...
This helps the embedding model associate content with its source file.
services/embedding_service.py — Embedding Generator
Converts text chunks into 768-dimensional vectors.
Model: all-mpnet-base-v2 (SentenceTransformers)
Property
Value
Dimensions
768
Max Tokens
512
Similarity Metric
Cosine
Batch Size
32
Why this model?
all-mpnet-base-v2 offers the best balance of speed and accuracy for semantic
similarity tasks. It outperforms all-MiniLM-L6-v2 in retrieval benchmarks while
remaining practical for local use.
services/rag_service.py — RAG Pipeline
The core retrieval and generation logic.
Pipeline Steps:
1. embed_text(query)           → 768-dim query vector
2. semantic_search(Milvus)     → top 5 similar chunks
3. fetch_chunks_by_ids(PG)     → get full content from PostgreSQL
4. keyword_search(PostgreSQL)  → top 5 exact matches
5. combine + deduplicate       → up to 8 unique chunks
6. build_context()             → format chunks for LLM
7. build_prompt()              → construct full prompt
8. groq.chat.completions()     → LLM response
9. extract_file_references()   → parse citations
Hybrid Search Logic:
Semantic results are prioritized (higher quality), then keyword results are
appended if not already present. Final list is sorted by score descending.
LLM Settings:
Setting
Value
Model
llama-3.3-70b-versatile
Temperature
0.2 (factual, low creativity)
Max Tokens
1024
services/advanced_service.py — Advanced Features
Provides architecture explanation and README generation.
Architecture Explainer:
Fetches all unique file paths from PostgreSQL
Fetches content of key files (main, app, config, index)
Builds a structured prompt with file tree + key content
Sends to Groq LLM with architect system prompt
Returns structured markdown explanation
README Generator:
Gets repo metadata from PostgreSQL
Analyzes file extension distribution
Fetches key file contents
Prompts LLM to generate full README with all standard sections
Returns raw markdown
database/milvus_client.py — Vector Store
Manages all Milvus operations.
Collection Schema:
Field
Type
Purpose
id
INT64 (auto)
Primary key
chunk_id
VARCHAR(512)
Links to PostgreSQL
repo_full_name
VARCHAR(256)
Filter by repo
file_path
VARCHAR(512)
Source file
embedding
FLOAT_VECTOR(768)
The vector
Index: IVF_FLAT with COSINE metric, nlist=128
Search Parameters: nprobe=10 (balances speed vs accuracy)
database/postgres_client.py — Metadata Store
Manages all PostgreSQL operations.
repos table:
Column
Type
Purpose
id
SERIAL
Primary key
full_name
TEXT UNIQUE
owner/repo identifier
description
TEXT
Repo description
language
TEXT
Primary language
stars
INTEGER
Star count
total_files
INTEGER
Files indexed
total_chunks
INTEGER
Chunks stored
created_at
TIMESTAMP
Indexed date
chunks table:
Column
Type
Purpose
id
SERIAL
Primary key
chunk_id
TEXT UNIQUE
Unique identifier
repo_full_name
TEXT
Parent repo
file_path
TEXT
Source file path
file_name
TEXT
File name only
raw_content
TEXT
Chunk text content
start_line
INTEGER
Start line number
end_line
INTEGER
End line number
created_at
TIMESTAMP
Insert timestamp
4. Database Design
Why Two Databases?
Concern
Milvus
PostgreSQL
Semantic search
✅ Fast ANN search
❌ Not supported
Keyword search
❌ Not supported
✅ ILIKE queries
Full text storage
❌ Limited
✅ Ideal
Metadata queries
❌ Limited
✅ Full SQL
Vector storage
✅ Optimized
❌ Inefficient
Using both gives us the best of both worlds — this is the standard
pattern in production RAG systems.
Data Flow
Index Time:
GitHub Files → Chunks → Embeddings → Milvus (vectors)
                                   → PostgreSQL (content + metadata)

Query Time:
User Query → Embedding → Milvus (semantic hits: chunk_ids)
                      → PostgreSQL (fetch content by chunk_ids)
           → Keywords → PostgreSQL (keyword hits: content)
                     → Combine → LLM → Answer
5. API Reference
POST /api/index-repo
Indexes a GitHub repository end-to-end.
Request:
{
  "url": "https://github.com/owner/repo"
}
Response (success):
{
  "success": true,
  "message": "Repo 'owner/repo' indexed successfully!",
  "owner": "owner",
  "repo_name": "repo",
  "total_files": 79,
  "total_chunks": 267
}
Response (already indexed):
{
  "success": true,
  "already_indexed": true,
  "message": "Repo 'owner/repo' already indexed."
}
POST /api/chat
Asks a question about an indexed repository.
Request:
{
  "query": "How does authentication work?",
  "repo_full_name": "owner/repo"
}
Response:
{
  "success": true,
  "query": "How does authentication work?",
  "answer": "Authentication is handled by...",
  "file_references": [
    {
      "index": 1,
      "file_path": "src/auth/login.py",
      "file_name": "login.py",
      "lines": "1-60",
      "source": "semantic"
    }
  ],
  "total_references": 3,
  "chunks_used": 8
}
POST /api/architecture
Generates an architecture explanation.
Request:
{
  "repo_full_name": "owner/repo"
}
Response:
{
  "success": true,
  "repo_full_name": "owner/repo",
  "explanation": "## Project Overview\n...",
  "total_files_analyzed": 79,
  "language": "Python"
}
POST /api/generate-readme
Generates a README.md for the repository.
Request:
{
  "repo_full_name": "owner/repo"
}
Response:
{
  "success": true,
  "repo_full_name": "owner/repo",
  "readme": "# Project Name\n...",
  "total_files_analyzed": 79
}
GET /api/list-repos
Returns all indexed repositories.
Response:
{
  "success": true,
  "repos": [
    {
      "full_name": "pallets/flask",
      "description": "The Python micro framework",
      "language": "Python",
      "stars": 66000,
      "total_files": 79,
      "total_chunks": 267,
      "indexed_at": "2026-04-05 10:00:00"
    }
  ]
}
6. RAG Pipeline Deep Dive
What is RAG?
RAG (Retrieval Augmented Generation) is a technique where instead of asking
the LLM to answer from memory, we first retrieve relevant context from a
knowledge base and include it in the prompt.
Without RAG:  Question → LLM → Answer (from training data, may hallucinate)
With RAG:     Question → Retrieve context → Question + Context → LLM → Answer
Why Hybrid Search?
Pure semantic search is great for conceptual questions:
"How does login work?" → finds auth-related chunks
But fails for exact lookups:
"What does create_app() do?" → may miss the exact function name
Keyword search handles exact matches but misses conceptual queries.
Combining both covers all query types.
Chunk Overlap — Why It Matters
File (100 lines):
Chunk 1: lines 1–60
Chunk 2: lines 51–110  ← 10 lines overlap with Chunk 1
If a function spans lines 55–65, it appears fully in both chunks.
Without overlap, it might be split and missed entirely by retrieval.
7. Configuration Reference
.env Variables
Variable
Required
Default
Description
GITHUB_TOKEN
Recommended
None
GitHub API token (5000 req/hr vs 60)
GROQ_API_KEY
Required
None
Groq API key for LLM
POSTGRES_HOST
Required
localhost
PostgreSQL host
POSTGRES_PORT
Required
5432
PostgreSQL port
POSTGRES_DB
Required
gitinsight
Database name
POSTGRES_USER
Required
postgres
DB username
POSTGRES_PASSWORD
Required
—
DB password
MILVUS_HOST
Required
localhost
Milvus host
MILVUS_PORT
Required
19530
Milvus port
Chunking Parameters
Parameter
Default
Description
CHUNK_SIZE
60
Lines per chunk
CHUNK_OVERLAP
10
Overlap between chunks
MIN_CHUNK_LINES
5
Skip chunks smaller than this
MAX_CHUNK_CHARS
3000
Hard character cap per chunk
RAG Parameters
Parameter
Default
Description
LLM_MODEL
llama-3.3-70b-versatile
Groq model name
MAX_CONTEXT_CHUNKS
8
Chunks sent to LLM
MAX_CONTEXT_CHARS
6000
Total context character limit
8. Error Handling
GitHub API Errors
Error
Cause
Handling
404
Repo not found
Returns clear error message
403
Rate limit hit
Suggests adding GITHUB_TOKEN
SSL Error
Network drop
Retries 3 times with 2s delay
Timeout
Slow connection
15 second timeout per request
Application Errors
Error
Cause
Handling
Repo not indexed
Chat before indexing
Returns 404 with clear message
Empty query
Blank chat input
Returns 400 validation error
Milvus connection
Docker not running
Returns 500 with error details
PostgreSQL connection
DB not running
Returns 500 with error details
9. Known Limitations
Max 80 files per repo — Large repos are capped to avoid API rate limits
Public repos only — Private repos require additional OAuth setup
No streaming — Responses are returned all at once, not streamed
Re-indexing — Requires manual DB cleanup to re-index the same repo
Binary files — Images, fonts, and compiled files are skipped entirely
English-focused — LLM responses are in English regardless of code language
10. Future Improvements
[ ] Streaming LLM responses for better UX
[ ] OAuth support for private repositories
[ ] Re-index button in the UI
[ ] File tree visualization on chat page
[ ] Multi-turn conversation memory
[ ] Export chat as PDF
[ ] Deploy to cloud (Railway / Render / AWS)
[ ] Support for GitLab and Bitbucket URLs
[ ] Code diff analysis between repo versions
Documentation last updated: April 2026
Built by Dhanush P Gowda — GitInsight AI v1.0