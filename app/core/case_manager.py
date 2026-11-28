"""Phase 4: case lifecycle (create, list, switch active).

Blueprint V7 Section 3: creating a case initializes a blank profile with
zero carryover. The active case is a single pointer in active_case.json.
"""
import json
import uuid
from datetime import datetime
from typing import Optional

from app.core import config
from app.core.db import get_conn, init_db


def new_case_id() -> str:
    return "CASE-{}-{}".format(
        datetime.now().strftime("%Y%m%d"), uuid.uuid4().hex[:4].upper()
    )


def _active_file():
    return config.LITIGATION_DATA_DIR / "active_case.json"


def get_active_case_id() -> Optional[str]:
    p = _active_file()
    if p.exists():
        return json.loads(p.read_text()).get("case_id")
    return None


def set_active_case_id(case_id: str) -> None:
    _active_file().write_text(json.dumps({"case_id": case_id}))


def create_case(profile: dict) -> str:
    """Insert a fresh case_profile row and make it the active case."""
    case_id = new_case_id()
    conn = get_conn()
    try:
        init_db(conn)
        conn.execute(
            "INSERT INTO case_profile (case_id, user_id, litigant_name, role,"
            " marriage_date, children_count, personal_law, forums, parallel_cases,"
            " counsel_details, vintage) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                case_id,
                profile["user_id"],
                profile["litigant_name"],
                profile["role"],
                profile.get("marriage_date"),
                profile.get("children_count"),
                profile.get("personal_law"),
                json.dumps(profile.get("forums", [])),
                json.dumps(profile.get("parallel_cases", [])),
                profile.get("counsel_details"),
                profile.get("vintage"),
            ),
        )
        conn.commit()
    finally:
        conn.close()
    set_active_case_id(case_id)
    return case_id


def list_cases(conn) -> list:
    rows = conn.execute("SELECT * FROM case_profile ORDER BY created_at").fetchall()
    return [dict(r) for r in rows]


def get_case_summary(conn, case_id: str) -> Optional[dict]:
    row = conn.execute(
        "SELECT * FROM case_profile WHERE case_id = ?", (case_id,)
    ).fetchone()
    return dict(row) if row else None
