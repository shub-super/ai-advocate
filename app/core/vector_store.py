"""Phase 3 + 5b: embedded Qdrant vector store.

Blueprint V7 rule #2: every vector point's payload carries case_id and
user_id. Search is always scoped to one case; erasure deletes all points
matching the case filter, so nothing stale stays retrievable.

Point IDs are deterministic UUIDv5 derived from (case_id, chunk_id):
re-uploading a chunk updates its point instead of duplicating it.
"""
import uuid

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchValue,
    PointStruct,
    VectorParams,
)

from app.core import config

COLLECTION = "case_chunks"
DEFAULT_VECTOR_DIM = 1024  # bge-m3 dense dimension


def point_id(case_id: str, chunk_id: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "{}/{}".format(case_id, chunk_id)))


def get_client(path=None) -> QdrantClient:
    return QdrantClient(path=str(path or config.VECTOR_DIR))


def ensure_collection(client: QdrantClient, dim: int = DEFAULT_VECTOR_DIM) -> bool:
    """Create the collection; rebuild it if the embedding dimension changed.

    Returns True if the collection was (re)created fresh. A rebuild happens
    when switching embedders (e.g. dev hash -> bge-m3); old vectors must be
    re-ingested afterwards.
    """
    if client.collection_exists(COLLECTION):
        info = client.get_collection(COLLECTION)
        current = info.config.params.vectors.size
        if current == dim:
            return False
        client.delete_collection(COLLECTION)  # dimension changed: rebuild
    client.create_collection(
        COLLECTION,
        vectors_config=VectorParams(size=dim, distance=Distance.COSINE),
    )
    return True


def upsert_chunks(client: QdrantClient, case_id: str, user_id: str, chunks: list) -> None:
    """chunks: [{'chunk_id': str, 'text': str, 'vector': list[float],
                'metadata': dict (optional)}]"""
    ensure_collection(client, dim=len(chunks[0]["vector"]))
    points = [
        PointStruct(
            id=point_id(case_id, c["chunk_id"]),
            vector=c["vector"],
            payload={
                "case_id": case_id,
                "user_id": user_id,
                "text": c["text"],
                **c.get("metadata", {}),
            },
        )
        for c in chunks
    ]
    client.upsert(COLLECTION, points=points)


def _case_filter(case_id: str) -> Filter:
    return Filter(must=[FieldCondition(key="case_id", match=MatchValue(value=case_id))])


def search_scoped(client: QdrantClient, case_id: str, query_vector: list,
                  top_k: int = 5) -> list:
    """Similarity search restricted to one case. Cross-case hits are impossible."""
    if not client.collection_exists(COLLECTION):
        return []
    result = client.query_points(
        COLLECTION,
        query=query_vector,
        limit=top_k,
        query_filter=_case_filter(case_id),
    )
    return result.points


def count_points_by_case(client: QdrantClient, case_id: str) -> int:
    if not client.collection_exists(COLLECTION):
        return 0
    return client.count(COLLECTION, count_filter=_case_filter(case_id), exact=True).count


def wipe_points_by_case(client: QdrantClient, case_id: str) -> None:
    """Section 2.1.2: delete all points for this case. No-op if collection missing."""
    if not client.collection_exists(COLLECTION):
        return
    client.delete(COLLECTION, points_selector=_case_filter(case_id))
