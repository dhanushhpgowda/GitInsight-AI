# ⬡ GitInsight AI

> Chat with any GitHub repository using Hybrid RAG — powered by Groq, Milvus, and SentenceTransformers.

![Python](https://img.shields.io/badge/Python-3.14-blue?style=flat-square)
![Flask](https://img.shields.io/badge/Flask-3.x-lightgrey?style=flat-square)
![Milvus](https://img.shields.io/badge/Milvus-2.4-00d4aa?style=flat-square)
![Groq](https://img.shields.io/badge/Groq-LLaMA_3.3_70B-orange?style=flat-square)
![License](https://img.shields.io/badge/License-MIT-green?style=flat-square)

---

## 🧠 What is GitInsight AI?

GitInsight AI is a full-stack AI system that lets you **chat with any public GitHub repository**.

Paste a GitHub URL → it fetches, chunks, and embeds all the code → then you can ask natural language questions and get intelligent answers with **exact file references**.

---

## ✨ Features

- 🔍 **Hybrid Search** — Combines semantic search (Milvus) + keyword search (PostgreSQL) for best retrieval accuracy
- 🧩 **Smart Chunking** — Sliding window chunking with overlap so no function gets cut in half
- 📁 **File Citations** — Every answer includes the exact files and line numbers the answer came from
- 🏗️ **Architecture Explainer** — AI-generated explanation of any repo's structure and design patterns
- 📄 **README Generator** — Generates a professional README.md for any indexed repository
- ⚡ **Fast LLM** — Powered by Groq's LLaMA 3.3 70B — blazing fast responses
- 🌐 **Clean UI** — Dark theme, no React, pure HTML/CSS/JS
- 🗂️ **Multi-Repo Support** — Index and switch between multiple repositories

---

## 🛠️ Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend | Python, Flask |
| LLM | Groq API (LLaMA 3.3 70B) |
| Embeddings | SentenceTransformers (all-mpnet-base-v2) |
| Vector DB | Milvus 2.4 |
| Relational DB | PostgreSQL |
| Frontend | HTML + CSS + Vanilla JS |
| Containerization | Docker + Docker Compose |

---

## 📁 Project Structure

```
gitinsight-ai/
├── app.py                      # Flask entry point + all routes
├── docker-compose.yml          # Milvus + dependencies
├── requirements.txt
├── .env                        # API keys (never commit this)
├── .env.example                # Safe template for .env
├── services/
│   ├── github_service.py       # GitHub API fetching + retry logic
│   ├── chunker_service.py      # Sliding window code chunking
│   ├── embedding_service.py    # SentenceTransformer embeddings
│   ├── rag_service.py          # Hybrid RAG pipeline
│   └── advanced_service.py     # Architecture + README generation
├── database/
│   ├── milvus_client.py        # Vector storage + semantic search
│   └── postgres_client.py      # Metadata storage + keyword search
├── templates/
│   ├── base.html
│   ├── index.html              # Home page
│   ├── chat.html               # Chat interface
│   └── 404.html                # Error page
└── static/
    ├── css/style.css
    └── js/main.js
```

---

## ⚙️ Installation

### Prerequisites
- Python 3.10+
- Docker Desktop
- PostgreSQL
- Groq API key → [console.groq.com](https://console.groq.com)
- GitHub Personal Access Token → [github.com/settings/tokens](https://github.com/settings/tokens)

### 1. Clone the Repository

```bash
git clone https://github.com/dhanushhpgowda/gitinsight-ai.git
cd gitinsight-ai
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Set Up Environment Variables

```bash
cp .env.example .env
```

Edit `.env` with your actual values:

```env
GITHUB_TOKEN=your_github_token
GROQ_API_KEY=your_groq_api_key

POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_DB=gitinsight
POSTGRES_USER=postgres
POSTGRES_PASSWORD=your_password

MILVUS_HOST=localhost
MILVUS_PORT=19530
```

### 4. Start Milvus

```bash
docker-compose up -d
```

### 5. Create PostgreSQL Database

Open pgAdmin or psql and run:

```sql
CREATE DATABASE gitinsight;
```

### 6. Run the App

```bash
python app.py
```

Visit `http://localhost:5000` 🚀

---

## 🚀 Usage

### Index a Repository

1. Go to `http://localhost:5000`
2. Paste any public GitHub URL:
   ```
   https://github.com/pallets/flask
   ```
3. Click **Analyze Repository**
4. Wait 1-2 minutes for indexing to complete
5. You'll be redirected to the chat page automatically

### Chat with the Repository

Ask anything about the codebase:

- `How does routing work in this project?`
- `What design patterns are used?`
- `Explain the authentication system`
- `What are the main entry points?`
- `How is the database structured?`

### Advanced Features

From the chat sidebar:
- Click **🏗️ Architecture** → Get a detailed architecture explanation
- Click **📄 Generate README** → Generate a professional README for the repo

---

## 🔌 API Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/index-repo` | Fetch, chunk, embed and store a repo |
| `POST` | `/api/chat` | Ask a question about an indexed repo |
| `POST` | `/api/architecture` | Generate architecture explanation |
| `POST` | `/api/generate-readme` | Generate README for a repo |
| `GET`  | `/api/list-repos` | List all indexed repositories |

### Example: Index a Repo

```bash
curl -X POST http://localhost:5000/api/index-repo \
  -H "Content-Type: application/json" \
  -d '{"url": "https://github.com/pallets/flask"}'
```

### Example: Chat

```bash
curl -X POST http://localhost:5000/api/chat \
  -H "Content-Type: application/json" \
  -d '{
    "query": "How does Flask handle routing?",
    "repo_full_name": "pallets/flask"
  }'
```

---

## 🧠 How the RAG Pipeline Works

```
GitHub URL
    ↓
Fetch files (GitHub API + retry logic)
    ↓
Chunk code (sliding window, 60 lines, 10-line overlap)
    ↓
Embed chunks (all-mpnet-base-v2, 768-dim vectors)
    ↓
Store vectors → Milvus
Store metadata → PostgreSQL
    ↓
User Query
    ↓
Semantic Search (Milvus) + Keyword Search (PostgreSQL)
    ↓
Combine + Deduplicate results
    ↓
Build context + Send to Groq LLM
    ↓
Answer + File References
```

---

## 🤝 Contributing

1. Fork the repository
2. Create your feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

---

## 📄 License

This project is licensed under the MIT License.

---

## 🙏 Acknowledgements

- [Groq](https://groq.com) — Ultra-fast LLM inference
- [Milvus](https://milvus.io) — Open source vector database
- [SentenceTransformers](https://www.sbert.net) — State-of-the-art embeddings
- [Flask](https://flask.palletsprojects.com) — Lightweight Python web framework

---

<p align="center">Built with ❤️ by Dhanush P Gowda</p>
