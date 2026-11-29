import json

import pytest

from app.core import advice, config, db, embeddings, vector_store


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "RAW_FILES_DIR", tmp_path / "lraw")
    monkeypatch.setattr(config, "OCR_DIR", tmp_path / "locr")
    monkeypatch.setattr(config, "SNAPSHOT_DIR", tmp_path / "lsnap")
    monkeypatch.setattr(config, "VECTOR_DIR", tmp_path / "lqdrant")
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "case_state.db")
    monkeypatch.setattr(
        advice.embeddings, "embed_texts",
        lambda texts, force_hash=False: (
            embeddings._hash_embed(texts, embeddings.EMBED_DIM_HASH), "hash"))
    conn = db.get_conn()
    db.init_db(conn)
    yield conn
    conn.close()


def seed_profile(conn, case_id):
    conn.execute(
        "INSERT INTO case_profile (case_id, user_id, litigant_name, personal_law,"
        " vintage) VALUES (?,?,?,?,?)",
        (case_id, "u1", "Test Litigant", "hindu", "post_bns"))
    conn.execute(
        "INSERT INTO chronology (case_id, user_id, event_date, description,"
        " source_doc, provenance) VALUES (?,?,?,?,?,?)",
        (case_id, "u1", "2025-03-12", "Mediation failed.", "order.txt", "order.txt"))
    conn.commit()


def seed_vector(case_id, text):
    vec, _ = embeddings.embed_texts([text], force_hash=True)
    vc = vector_store.get_client()
    try:
        vector_store.upsert_chunks(vc, case_id, "u1",
                                   [{"chunk_id": "c1", "text": text,
                                     "vector": vec[0]}])
    finally:
        vc.close()


def fake_chat(position="Retain the position.", extra_section=""):
    payload = {"position": position + extra_section, "options": ["File reply."],
               "risks": ["Delay risk."], "recommendation": "File the reply."}
    return lambda msgs, max_tokens=0: {"text": json.dumps(payload),
                                       "provider": "openrouter"}


def test_answer_is_logged_and_case_scoped(env, monkeypatch):
    seed_profile(env, "CASE-A")
    seed_vector("CASE-A", "The Family Court granted interim maintenance.")
    monkeypatch.setattr(advice.llm, "chat", fake_chat())
    out = advice.answer_question(env, "CASE-A", "u1", "What should I do next?")
    assert out["position"] and out["recommendation"] == "File the reply."
    assert out["provider"] == "openrouter"
    rows = [dict(r) for r in env.execute(
        "SELECT * FROM advice_log WHERE case_id='CASE-A'")]
    assert len(rows) == 1 and json.loads(rows[0]["options"])[0] == "File reply."


def test_uncited_statute_is_stripped_not_shown(env, monkeypatch):
    seed_profile(env, "CASE-A")
    seed_vector("CASE-A", "FIR context text without any legal sections.")
    monkeypatch.setattr(advice.llm, "chat", fake_chat(" ok. ", " Under Section 498A IPC."))
    out = advice.answer_question(env, "CASE-A", "u1", "Any risk under law?")
    assert out["citations_ok"] is False
    assert "498a" not in out["position"].lower()


def test_cross_case_vectors_are_invisible(env, monkeypatch):
    seed_profile(env, "CASE-A")
    seed_vector("CASE-B", "Secret document from the other case entirely.")
    monkeypatch.setattr(advice.llm, "chat", fake_chat())
    out = advice.answer_question(env, "CASE-A", "u1", "Secret document?")
    blob = json.dumps(out).lower()
    assert "secret document" not in blob
