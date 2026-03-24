from typing import List, Dict, Any
import os
from pathlib import Path

from qdrant_client import QdrantClient
from qdrant_client.models import VectorParams, Distance, PointStruct


_DEFAULT_COLLECTION = os.getenv("QDRANT_COLLECTION", "codebase_analyzer")
_DEFAULT_EMBEDDING_SIZE = int(os.getenv("EMBEDDING_SIZE", "384"))


def _make_client() -> QdrantClient:
    """
    Create a Qdrant client.

    - If QDRANT_URL is set, use remote Qdrant.
    - Otherwise use a local persistent Qdrant store at QDRANT_PATH.
    """
    url = os.getenv("QDRANT_URL")
    if url:
        api_key = os.getenv("QDRANT_API_KEY")
        return QdrantClient(url=url, api_key=api_key)

    # Local persistent store
    path = os.getenv("QDRANT_PATH", str(Path(__file__).resolve().parent / ".qdrant"))
    return QdrantClient(path=path)

_client = None

def get_client() -> QdrantClient:
    global _client
    if _client is None:
        _client = _make_client()
        import atexit
        atexit.register(lambda: getattr(_client, "close", lambda: None)())
    return _client


def create_collection(collection_name: str = _DEFAULT_COLLECTION) -> None:
    """Create (or recreate) a collection to store embeddings."""
    get_client().recreate_collection(
        collection_name=collection_name,
        vectors_config=VectorParams(size=_DEFAULT_EMBEDDING_SIZE, distance=Distance.COSINE),
    )


def ensure_collection(collection_name: str = _DEFAULT_COLLECTION) -> None:
    """
    Ensure a collection exists. Creates it if missing.
    """
    existing = {c.name for c in get_client().get_collections().collections}
    if collection_name not in existing:
        get_client().create_collection(
            collection_name=collection_name,
            vectors_config=VectorParams(size=_DEFAULT_EMBEDDING_SIZE, distance=Distance.COSINE),
        )


def store_embedding(
    id: int,
    embedding,
    code: str,
    file_path: str,
    function_name: str,
    collection_name: str = _DEFAULT_COLLECTION,
) -> None:
    """Store a single embedding in the collection with some metadata."""
    ensure_collection(collection_name)
    point = PointStruct(
        id=id,
        vector=embedding,
        payload={
            "code": code,
            "file_path": file_path,
            "function_name": function_name,
        },
    )
    get_client().upsert(collection_name=collection_name, points=[point])


def search_similar(
    embedding,
    top_k: int = 3,
    collection_name: str = _DEFAULT_COLLECTION,
) -> List[Dict[str, Any]]:
    """
    Search for points similar to the given embedding using `query_points`.
    """
    ensure_collection(collection_name)
    search_result = get_client().query_points(
        collection_name=collection_name,
        query=embedding,
        limit=top_k,
        with_payload=True,
    )

    hits: List[Dict[str, Any]] = []
    for point in search_result.points:
        hits.append(
            {
                "id": point.id,
                "score": point.score,
                "payload": point.payload,
            }
        )

    return hits