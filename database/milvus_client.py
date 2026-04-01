# database/milvus_client.py
# PURPOSE: Handles all Milvus vector database operations.
# CHANGE: VECTOR_DIM updated to 768 to match all-mpnet-base-v2 output.

import os
from pymilvus import (
    connections, Collection, CollectionSchema,
    FieldSchema, DataType, utility
)
from dotenv import load_dotenv

load_dotenv()

COLLECTION_NAME = "gitinsight_chunks"
VECTOR_DIM = 768  # ← CHANGED: matches all-mpnet-base-v2 (was 384 for MiniLM)


def connect_milvus():
    """
    Connects to Milvus. Call before any other Milvus operation.
    """
    connections.connect(
        host=os.getenv("MILVUS_HOST", "localhost"),
        port=os.getenv("MILVUS_PORT", "19530")
    )
    print("[Milvus] Connected ✅")


def init_collection():
    """
    Creates the Milvus collection (like a table) if it doesn't exist.
    
    WHY THESE FIELDS?
    - chunk_id: links back to PostgreSQL for full metadata
    - repo_full_name: lets us filter search to one repo
    - embedding: the actual vector (768 dimensions)
    """
    connect_milvus()

    if utility.has_collection(COLLECTION_NAME):
        print(f"[Milvus] Collection '{COLLECTION_NAME}' already exists ✅")
        return Collection(COLLECTION_NAME)

    fields = [
        FieldSchema(name="id", dtype=DataType.INT64,
                    is_primary=True, auto_id=True),
        FieldSchema(name="chunk_id", dtype=DataType.VARCHAR, max_length=512),
        FieldSchema(name="repo_full_name", dtype=DataType.VARCHAR, max_length=256),
        FieldSchema(name="file_path", dtype=DataType.VARCHAR, max_length=512),
        FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=VECTOR_DIM),
    ]

    schema = CollectionSchema(
        fields=fields,
        description="GitInsight code chunk embeddings"
    )

    collection = Collection(name=COLLECTION_NAME, schema=schema)

    # Create index for fast approximate nearest neighbor search
    # WHY IVF_FLAT + COSINE: Good balance of speed and accuracy for code search
    collection.create_index(
        field_name="embedding",
        index_params={
            "metric_type": "COSINE",
            "index_type": "IVF_FLAT",
            "params": {"nlist": 128}
        }
    )

    print(f"[Milvus] Collection '{COLLECTION_NAME}' created ✅")
    return collection


def save_embeddings(chunks: list, embeddings: list):
    """
    Stores embeddings + chunk references in Milvus.
    
    WHY: Milvus only stores what it needs for vector search.
    Full content stays in PostgreSQL — we join them at query time.
    """
    connect_milvus()
    collection = Collection(COLLECTION_NAME)

    repo_full_name = f"{chunks[0]['owner']}/{chunks[0]['repo_name']}"
    collection.load()

    try:
        collection.delete(f'repo_full_name == "{repo_full_name}"')
    except Exception:
        pass  # Collection might be empty on first run

    data = [
        [chunk["chunk_id"] for chunk in chunks],
        [repo_full_name] * len(chunks),
        [chunk["file_path"] for chunk in chunks],
        embeddings
    ]

    collection.insert(data)
    collection.flush()
    print(f"[Milvus] {len(chunks)} embeddings saved ✅")


def semantic_search(query_embedding: list, repo_full_name: str,
                    limit: int = 5) -> list:
    """
    Finds the most semantically similar chunks to a query.
    
    WHY COSINE SIMILARITY: Measures the angle between vectors.
    Similar meaning = vectors point in the same direction = high score.
    """
    connect_milvus()
    collection = Collection(COLLECTION_NAME)
    collection.load()

    results = collection.search(
        data=[query_embedding],
        anns_field="embedding",
        param={"metric_type": "COSINE", "params": {"nprobe": 10}},
        limit=limit,
        expr=f'repo_full_name == "{repo_full_name}"',
        output_fields=["chunk_id", "file_path"]
    )

    hits = []
    for hit in results[0]:
        hits.append({
            "chunk_id": hit.entity.get("chunk_id"),
            "file_path": hit.entity.get("file_path"),
            "score": round(hit.score, 4),
            "source": "semantic"
        })

    return hits