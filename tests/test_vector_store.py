import pytest

from app.core import vector_store as vs


DIM = 8


def unit(i):
    """Distinct-direction test vector (one hot dimension)."""
    v = [0.0] * DIM
    v[i % DIM] = 1.0
    return v


@pytest.fixture
def qdrant(tmp_path, monkeypatch):
    monkeypatch.setattr(vs.config, "VECTOR_DIR", tmp_path / "lqdrant")
    client = vs.get_client()
    yield client
    client.close()


def test_points_carry_case_payloads(qdrant):
    vs.upsert_chunks(qdrant, "CASE-A", "u1", [
        {"chunk_id": "a1", "text": "maintenance order 2025", "vector": unit(0)},
    ])
    points = qdrant.scroll(vs.COLLECTION, with_payload=True)[0]
    assert points[0].payload["case_id"] == "CASE-A"
    assert points[0].payload["user_id"] == "u1"


def test_search_never_crosses_cases(qdrant):
    vs.upsert_chunks(qdrant, "CASE-A", "u1", [
        {"chunk_id": "a1", "text": "Alpha petition", "vector": unit(0)},
    ])
    vs.upsert_chunks(qdrant, "CASE-B", "u2", [
        {"chunk_id": "b1", "text": "Bravo petition", "vector": unit(3)},
    ])
    hits = vs.search_scoped(qdrant, "CASE-A", unit(0), top_k=10)
    assert len(hits) == 1 and hits[0].payload["text"] == "Alpha petition"


def test_wipe_is_precise(qdrant):
    vs.upsert_chunks(qdrant, "CASE-A", "u1", [
        {"chunk_id": "a1", "text": "Alpha doc", "vector": unit(0)},
    ])
    vs.upsert_chunks(qdrant, "CASE-B", "u2", [
        {"chunk_id": "b1", "text": "Bravo doc", "vector": unit(1)},
    ])
    vs.wipe_points_by_case(qdrant, "CASE-A")
    assert vs.count_points_by_case(qdrant, "CASE-A") == 0
    assert vs.count_points_by_case(qdrant, "CASE-B") == 1


def test_point_ids_are_deterministic(qdrant):
    vs.upsert_chunks(qdrant, "CASE-A", "u1", [
        {"chunk_id": "a1", "text": "first", "vector": unit(0)},
    ])
    vs.upsert_chunks(qdrant, "CASE-A", "u1", [
        {"chunk_id": "a1", "text": "second", "vector": unit(1)},
    ])
    points = qdrant.scroll(vs.COLLECTION, with_payload=True)[0]
    assert len(points) == 1  # same chunk_id -> same UUID, updated not duplicated
    assert points[0].payload["text"] == "second"
