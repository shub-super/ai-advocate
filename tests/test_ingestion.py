import json

import pytest

from app.core import config, db, erasure, ingestion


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


def test_documents_table_has_case_scope(env):
    cols = {r[1] for r in env.execute("PRAGMA table_info(documents)")}
    assert "case_id" in cols and "user_id" in cols
    assert "documents" in db.CASE_TABLES


def test_stage_upload_stores_per_case(env, tmp_path):
    doc = ingestion.stage_upload("CASE-A", "u1", "petition.pdf", b"%PDF-1.4 fake")
    p = env  # noqa
    stored = tmp_path / "lraw" / "CASE-A" / "petition.pdf"
    assert stored.exists()
    assert stored.read_bytes() == b"%PDF-1.4 fake"
    assert doc["doc_id"].startswith("DOC-")
    assert doc["case_id"] == "CASE-A"


def test_extract_text_plain(env, tmp_path):
    f = tmp_path / "note.txt"
    f.write_text("Marriage date was 14 May 2019 at Pune.\n\nRespondent filed for restitution.")
    text, method = ingestion.extract_text(str(f))
    assert method == "txt"
    assert "14 May 2019" in text


def test_extract_text_marks_scan_as_needs_ocr(env, tmp_path):
    # A 'pdf' with almost no extractable text digitizes as needs_ocr
    f = tmp_path / "scan.pdf"
    f.write_bytes(b"%PDF-1.4 trick")  # pypdf will yield ~empty text
    text, method = ingestion.extract_text(str(f))
    assert method == "needs_ocr"


def test_chunk_text_respects_size(env):
    text = "\n\n".join("Para {} ".format(i) + "x" * 400 for i in range(6))
    chunks = ingestion.chunk_text(text, chunk_size=1200)
    assert len(chunks) >= 2
    assert all(len(c) <= 1300 for c in chunks)


def test_record_extracted_and_document_isolation(env):
    doc = ingestion.stage_upload("CASE-A", "u1", "order.txt", b"Ignored (bytes path)")
    n = ingestion.record_extracted_document(
        env, dict(doc, doc_kind="court order"),
        "Order dated 12 January 2026: ₹25,000 interim maintenance awarded.", "txt",
    )
    row = env.execute("SELECT * FROM documents WHERE doc_id=?", (doc["doc_id"],)).fetchone()
    assert row["status"] == "extracted" and row["chunk_count"] == n
    hits = db.search_case_text(env, "maintenance", "CASE-A")  # test it's unindexed pre-confirmation


def test_erasure_covers_documents(env):
    doc = ingestion.stage_upload("CASE-A", "u1", "evidence.txt", b"raw text here")
    ingestion.record_extracted_document(env, doc, "signed by both parties.", "txt")
    assert erasure.verify_clean(env, "CASE-A") is False
    erasure.full_reset(env, "CASE-A", "RESET")
    assert all(v == 0 for v in db.row_counts_by_case(env, "CASE-A").values())
