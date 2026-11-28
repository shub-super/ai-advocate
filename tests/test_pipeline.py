import pytest

from app.core import config, db, embeddings, pipeline, vector_store


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "RAW_FILES_DIR", tmp_path / "lraw")
    monkeypatch.setattr(config, "OCR_DIR", tmp_path / "locr")
    monkeypatch.setattr(config, "SNAPSHOT_DIR", tmp_path / "lsnap")
    monkeypatch.setattr(config, "VECTOR_DIR", tmp_path / "lqdrant")
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "case_state.db")
    conn = db.get_conn()
    db.init_db(conn)
    yield conn
    conn.close()


def test_hash_embedder_deterministic_and_normalized():
    v1, backend = embeddings.embed_texts(["maintenance order"], force_hash=True)
    v2, _ = embeddings.embed_texts(["maintenance order"], force_hash=True)
    assert backend == "hash"
    assert v1 == v2
    assert abs(sum(x * x for x in v1[0]) - 1.0) < 1e-6


def test_ingest_document_end_to_end(env):
    doc = ("The Family Court granted interim maintenance of ₹25,000 per month.\n\n"
           "The matter was listed for mediation on 12 March 2025.\n\n"
           "Respondent resides in Pune and filed a counter petition.")
    result = pipeline.ingest_document(env, "CASE-A", "u1", "order.txt", doc.encode())
    assert result["status"] == "embedded"
    assert result["chunk_count"] >= 1
    row = env.execute(
        "SELECT * FROM documents WHERE doc_id = ?", (result["doc"]["doc_id"],)
    ).fetchone()
    assert row["status"] == "embedded"
    vc = vector_store.get_client()
    try:
        assert vector_store.count_points_by_case(vc, "CASE-A") == result["chunk_count"]
    finally:
        vc.close()


def test_scan_is_queued_for_ocr_not_embedded(env):
    result = pipeline.ingest_document(env, "CASE-A", "u1", "scan.pdf", b"%PDF-1.4 trick")
    assert result["status"] == "ocr_pending"
    assert result["chunk_count"] == 0
    vc = vector_store.get_client()
    try:
        assert vector_store.count_points_by_case(vc, "CASE-A") == 0
    finally:
        vc.close()


def test_vectors_stay_scoped_per_case(env):
    pipeline.ingest_document(env, "CASE-A", "u1", "a.txt", "Alpha maintenance".encode())
    pipeline.ingest_document(env, "CASE-B", "u2", "b.txt", "Bravo maintenance".encode())
    vc = vector_store.get_client()
    try:
        assert vector_store.count_points_by_case(vc, "CASE-A") == 1
        assert vector_store.count_points_by_case(vc, "CASE-B") == 1
    finally:
        vc.close()
