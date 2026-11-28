import json

import pytest

from app.core import db, erasure, vector_store


def seed_case(conn, case_id, user_id, marker):
    conn.execute(
        "INSERT INTO case_profile (case_id, user_id, litigant_name, role, vintage)"
        " VALUES (?, ?, ?, 'wife', 'post_bns')",
        (case_id, user_id, marker),
    )
    conn.execute(
        "INSERT INTO chronology (case_id, user_id, description) VALUES (?, ?, ?)",
        (case_id, user_id, f"{marker} hearing on maintenance"),
    )
    conn.execute(
        "INSERT INTO allegations_facts_evidence (case_id, user_id, kind, content)"
        " VALUES (?, ?, 'fact', ?)",
        (case_id, user_id, f"{marker} residence was in Pune"),
    )
    conn.execute(
        "INSERT INTO deadlines (case_id, user_id, due_date, description)"
        " VALUES (?, ?, '2026-12-01', ?)",
        (case_id, user_id, f"{marker} written statement due"),
    )
    conn.commit()
    for base in (erasure.config.RAW_FILES_DIR, erasure.config.OCR_DIR):
        d = erasure._case_subdir(base, case_id)
        d.mkdir(parents=True, exist_ok=True)
        (d / "scan_001.pdf").write_text(f"raw data for {marker}")


def seed_vectors(case_id, user_id, marker, dim_index):
    vc = vector_store.get_client()
    try:
        vector_store.upsert_chunks(vc, case_id, user_id, [
            {"chunk_id": f"chunk_{marker}", "text": f"{marker} embedded document",
             "vector": [1.0 if i == dim_index else 0.0 for i in range(8)]},
        ])
    finally:
        vc.close()


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(erasure.config, "RAW_FILES_DIR", tmp_path / "lraw")
    monkeypatch.setattr(erasure.config, "OCR_DIR", tmp_path / "locr")
    monkeypatch.setattr(erasure.config, "SNAPSHOT_DIR", tmp_path / "lsnap")
    monkeypatch.setattr(erasure.config, "VECTOR_DIR", tmp_path / "lqdrant")
    conn = db.get_conn(tmp_path / "test.db")
    db.init_db(conn)
    yield conn
    conn.close()


def test_wipe_refuses_wrong_confirmation(env):
    seed_case(env, "CASE-A", "u1", "Alpha")
    with pytest.raises(erasure.ResetConfirmationError):
        erasure.full_reset(env, "CASE-A", "reset")
    assert any(db.row_counts_by_case(env, "CASE-A").values())


def test_snapshot_written_before_wipe(env):
    seed_case(env, "CASE-A", "u1", "Alpha")
    result = erasure.full_reset(env, "CASE-A", "RESET")
    snap = json.loads(open(result["snapshot"]).read())
    assert snap["case_id"] == "CASE-A"
    assert len(snap["tables"]["chronology"]) == 1


def test_full_reset_leaves_zero_rows_v1_and_files(env):
    seed_case(env, "CASE-A", "u1", "Alpha")
    seed_vectors("CASE-A", "u1", "Alpha", 0)
    result = erasure.full_reset(env, "CASE-A", "RESET")
    assert result["verified_clean"] is True
    counts = db.row_counts_by_case(env, "CASE-A")
    assert all(v == 0 for v in counts.values()), counts
    vc = vector_store.get_client()
    try:
        assert vector_store.count_points_by_case(vc, "CASE-A") == 0
    finally:
        vc.close()
    for base in (erasure.config.RAW_FILES_DIR, erasure.config.OCR_DIR):
        assert not erasure._case_subdir(base, "CASE-A").exists()


def test_fts_and_vectors_cleared_on_wipe(env):
    seed_case(env, "CASE-A", "u1", "Alpha")
    seed_vectors("CASE-A", "u1", "Alpha", 0)
    erasure.full_reset(env, "CASE-A", "RESET")
    assert db.search_case_text(env, "Alpha", "CASE-A") == []
    vc = vector_store.get_client()
    try:
        assert vector_store.count_points_by_case(vc, "CASE-A") == 0
    finally:
        vc.close()


def test_other_cases_untouched(env):
    seed_case(env, "CASE-A", "u1", "Alpha")
    seed_case(env, "CASE-B", "u2", "Bravo")
    seed_vectors("CASE-B", "u2", "Bravo", 1)
    erasure.full_reset(env, "CASE-A", "RESET")
    assert all(db.row_counts_by_case(env, "CASE-A").values()) == False
    counts_b = db.row_counts_by_case(env, "CASE-B")
    assert counts_b["case_profile"] == 1 and counts_b["chronology"] == 1
    assert len(db.search_case_text(env, "Bravo", "CASE-B")) == 2
    vc = vector_store.get_client()
    try:
        assert vector_store.count_points_by_case(vc, "CASE-B") == 1
    finally:
        vc.close()
