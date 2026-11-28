import json

import pytest

from app.core import config, confirm, db, guardrails, ingestion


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


def test_guardrail_blocks_uncited_section():
    sources = ["FIR registered under Section 498A of the IPC."]
    bad = "The husband may face Section 125 CrPC proceedings."
    assert guardrails.citations_ok(bad, sources) == {
        "ok": False, "uncited": ["section 125"]}
    good = "An FIR stands under Section 498A."
    assert guardrails.citations_ok(good, sources)["ok"] is True


def test_propose_entries_ai_parses_llm_json(env, monkeypatch):
    fake = {"text": json.dumps({
        "chronology": [{"event_date": "2025-03-12", "description": "Mediation failed."}],
        "deadlines": [], "allegations": [{"content": "Cruelty alleged.", "disputed": 1}],
        "facts": [], "evidence": []}) + " ignore trailing text", "provider": "openrouter"}
    monkeypatch.setattr(confirm.llm, "chat", lambda msgs, max_tokens=0: fake)
    out = confirm.propose_entries_ai("raw", "doc.txt", use_llm=True)
    assert out["ai_used"] and out["provider"] == "openrouter"
    assert out["proposals"]["chronology"][0]["event_date"] == "2025-03-12"
    assert out["proposals"]["allegations"][0]["disputed"] == 1


def test_propose_entries_ai_falls_back_on_bad_output(env, monkeypatch):
    monkeypatch.setattr(confirm.llm, "chat",
                        lambda msgs, max_tokens=0: {"text": "not json", "provider": "x"})
    out = confirm.propose_entries_ai("On 12 March 2025 mediation failed.",
                                     "doc.txt", use_llm=True)
    assert out["ai_used"] is False
    assert len(out["proposals"]["chronology"]) == 1


def test_apply_confirmed_files_allegations_with_disputed_flag(env):
    doc = ingestion.stage_upload("CASE-A", "u1", "w.txt", b"x")
    ingestion.record_extracted_document(env, doc, "content", "txt")
    counts = confirm.apply_confirmed(
        env, "CASE-A", "u1", doc["doc_id"],
        {"allegations": [{"content": "Cruelty alleged.", "disputed": 1,
                          "source_doc": "w.txt", "provenance": "w.txt"}]})
    assert counts["allegations"] == 1
    row = env.execute("SELECT * FROM allegations_facts_evidence").fetchone()
    assert row["kind"] == "allegation" and row["disputed"] == 1
    assert row["provenance"] == "w.txt"
