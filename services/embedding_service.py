# services/embedding_service.py
# PURPOSE: Generates vector embeddings from text using SentenceTransformers.
# CHANGE: Using all-mpnet-base-v2 (768-dim) instead of all-MiniLM-L6-v2 (384-dim)
# Better accuracy for code semantic search.

from sentence_transformers import SentenceTransformer

# Load model once at module level — expensive to reload every request
# WHY all-mpnet-base-v2: Stronger model, 768-dim vectors, better code understanding
print("[Embeddings] Loading model...")
model = SentenceTransformer("all-mpnet-base-v2")
print("[Embeddings] Model loaded ✅")


def embed_text(text: str) -> list:
    """
    Converts a single string into a 768-dimension vector.
    Used at query time to embed the user's question.
    """
    embedding = model.encode(text, normalize_embeddings=True)
    return embedding.tolist()


def embed_chunks(chunks: list, batch_size: int = 32) -> list:
    """
    Converts a list of chunk dicts into embeddings.
    
    WHY BATCH PROCESSING?
    Processing 32 chunks at once is much faster than one by one.
    The model can parallelize computation within a batch.
    
    Returns list of embedding vectors (same order as input chunks).
    """
    texts = [chunk["content"] for chunk in chunks]
    all_embeddings = []

    for i in range(0, len(texts), batch_size):
        batch = texts[i:i + batch_size]
        print(f"[Embeddings] Embedding batch {i//batch_size + 1}"
              f"/{(len(texts) + batch_size - 1)//batch_size}...")
        batch_embeddings = model.encode(batch, normalize_embeddings=True)
        all_embeddings.extend(batch_embeddings.tolist())

    print(f"[Embeddings] {len(all_embeddings)} embeddings generated ✅")
    return all_embeddings