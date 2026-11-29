import pytest

from app.core import config, confirm, db, ingestion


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


def test_propose_entries_separates_chronology_and_deadline():
    text = ("On 12 March 2025 mediation failed.\n\n"
            "Last date to file written statement is 30 November 2026.\n\n"
            "No dates in this paragraph at all.")
    proposals = confirm.propose_entries(text, "order.txt")
    assert len(proposals["chronology"]) == 1
    assert proposals["chronology"][0]["event_date"] == "12 March 2025"
    assert len(proposals["deadlines"]) == 1
    assert proposals["deadlines"][0]["due_date"] == "30 November 2026"
    assert proposals["chronology"][0]["provenance"] == "order.txt"


def test_apply_confirmed_writes_ledgers_with_provenance(env):
    doc = ingestion.stage_upload("CASE-A", "u1", "court_order.txt", b"x")
    ingestion.record_extracted_document(
        env, dict(doc, doc_kind="court order"),
        "On 12 March 2025 mediation failed.\n\n"
        "Last date to file written statement is 30 November 2026.",
        "txt",
    )
    raw = env.execute("SELECT raw_text FROM documents WHERE doc_id=?",
                      (doc["doc_id"],)).fetchone()["raw_text"]
    proposals = confirm.propose_entries(raw, "court_order.txt")
    counts = confirm.apply_confirmed(env, "CASE-A", "u1", doc["doc_id"], proposals)
    assert counts["chronology"] == 1 and counts["deadlines"] == 1
    row = env.execute("SELECT * FROM chronology WHERE case_id='CASE-A'").fetchone()
    assert row["provenance"] == "court_order.txt"
    assert env.execute("SELECT status FROM documents WHERE doc_id=?",
                       (doc["doc_id"],)).fetchone()["status"] == "confirmed"
    assert confirm.pending_documents(env, "CASE-A") == []


def test_run_ocr_completes_pipeline(env, monkeypatch):
    doc = ingestion.stage_upload("CASE-A", "u1", "scan.pdf", b"%PDF-1.4")
    ingestion.record_extracted_document(env, doc, "", "needs_ocr")
    monkeypatch.setattr(
        ingestion, "ocr_pdf",
        lambda path, dpi=200: ("OCR para one about the marriage.\n\nPara two.", "ocr"),
    )
    result = confirm.run_ocr_for_doc(env, doc["doc_id"])
    assert result["chunk_count"] >= 1 and result["method"] == "ocr"
    row = env.execute("SELECT * FROM documents WHERE doc_id=?",
                      (doc["doc_id"],)).fetchone()
    assert row["status"] == "embedded" and row["extraction_method"] == "ocr"
