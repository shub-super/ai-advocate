import json

import pytest

from app.core import case_manager, config
from app.core import db as dbmod


PROFILE = {
    "user_id": "u1",
    "litigant_name": "Test Litigant",
    "role": "wife",
    "marriage_date": "2020-01-01",
    "children_count": 1,
    "personal_law": "Hindu Marriage Act 1955",
    "forums": ["Pune Family Court"],
    "parallel_cases": ["MC 123/2025"],
    "counsel_details": "Advocate X",
    "vintage": "post_bns",
}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "LITIGATION_DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "case_state.db")
    conn = dbmod.get_conn()
    dbmod.init_db(conn)
    return conn


def test_create_case_writes_profile_and_sets_active(env):
    case_id = case_manager.create_case(PROFILE)
    row = env.execute(
        "SELECT * FROM case_profile WHERE case_id = ?", (case_id,)
    ).fetchone()
    assert row["litigant_name"] == "Test Litigant"
    assert json.loads(row["forums"]) == ["Pune Family Court"]
    assert json.loads(row["parallel_cases"]) == ["MC 123/2025"]
    assert case_manager.get_active_case_id() == case_id


def test_case_ids_are_unique_and_listed(env):
    a = case_manager.create_case(dict(PROFILE))
    b = case_manager.create_case(dict(PROFILE))
    assert a != b
    assert [c["case_id"] for c in case_manager.list_cases(env)] == [a, b]


def test_active_pointer_switches(env):
    a = case_manager.create_case(dict(PROFILE))
    b = case_manager.create_case(dict(PROFILE))
    case_manager.set_active_case_id(b)
    assert case_manager.get_active_case_id() == b
