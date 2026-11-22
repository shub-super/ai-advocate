import pytest

from app.core import db


@pytest.fixture
def conn(tmp_path):
    conn = db.get_conn(tmp_path / "test.db")
    db.init_db(conn)
    yield conn
    conn.close()


def test_all_tables_have_case_id(conn):
    for table in db.CASE_TABLES:
        cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        assert "case_id" in cols, f"{table} missing case_id"
        assert "user_id" in cols, f"{table} missing user_id"


def test_create_and_count_case(conn):
    conn.execute(
        "INSERT INTO case_profile (case_id, user_id, litigant_name, role, vintage)"
        " VALUES ('CASE-A', 'user1', 'Test A', 'wife', 'post_bns')"
    )
    conn.execute(
        "INSERT INTO chronology (case_id, user_id, event_date, description)"
        " VALUES ('CASE-A', 'user1', '2025-03-10', 'First mediation hearing')"
    )
    conn.commit()
    counts = db.row_counts_by_case(conn, "CASE-A")
    assert counts["case_profile"] == 1
    assert counts["chronology"] == 1
    assert counts["deadlines"] == 0


def test_cases_do_not_leak(conn):
    conn.execute(
        "INSERT INTO chronology (case_id, user_id, description)"
        " VALUES ('CASE-A', 'user1', 'maintenance order passed')"
    )
    conn.execute(
        "INSERT INTO chronology (case_id, user_id, description)"
        " VALUES ('CASE-B', 'user2', 'marriage solemnised in Delhi')"
    )
    conn.commit()
    hits_a = db.search_case_text(conn, "maintenance", "CASE-A")
    hits_b = db.search_case_text(conn, "maintenance", "CASE-B")
    assert len(hits_a) == 1 and len(hits_b) == 0
