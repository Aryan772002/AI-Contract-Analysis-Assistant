"""Dense embedding retrieval backed by an ephemeral Chroma vector database."""

from __future__ import annotations

from functools import lru_cache
from uuid import uuid4

from .ingest import TextChunk
from .retrieval import retrieve_chunks

EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"


@lru_cache(maxsize=1)
def _embedding_model():
    """Load and reuse the compact sentence encoder within the API process."""
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(EMBEDDING_MODEL, device="cpu")


def retrieve_semantic_chunks(
    question: str, chunks: list[TextChunk], top_k: int = 3
) -> tuple[list[tuple[TextChunk, float]], str]:
    """Embed chunks and query their nearest neighbors in an ephemeral DB.

    Chroma stores normalized vectors using cosine distance. The collection is
    request-scoped because uploaded PDFs are intentionally not persisted. If
    vector packages are unavailable, return TF-IDF results with a clear method
    label so the API and UI can report the fallback honestly.
    """
    if not chunks or top_k < 1:
        return [], "chroma"

    try:
        import chromadb
        import numpy as np
        model = _embedding_model()
    except ImportError:
        return retrieve_chunks(question, chunks, top_k), "tfidf-fallback"

    texts = [chunk.text for chunk in chunks]
    vectors = model.encode(
        texts + [question],
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=False,
    ).astype("float32")

    client = chromadb.EphemeralClient()
    collection = client.create_collection(
        name=f"contract_{uuid4().hex}", metadata={"hnsw:space": "cosine"}
    )
    collection.add(
        ids=[str(position) for position in range(len(chunks))],
        embeddings=np.asarray(vectors[:-1]).tolist(),
        documents=texts,
        metadatas=[
            {"page_number": chunk.page_number, "chunk_id": chunk.chunk_id}
            for chunk in chunks
        ],
    )
    result = collection.query(
        query_embeddings=[np.asarray(vectors[-1]).tolist()],
        n_results=min(top_k, len(chunks)),
        include=["distances"],
    )
    ids = result["ids"][0]
    distances = result["distances"][0]
    matches = [
        (chunks[int(chunk_id)], max(0.0, 1.0 - float(distance)))
        for chunk_id, distance in zip(ids, distances)
    ]
    return matches, "chroma"
