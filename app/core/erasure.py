"""Phase 2 + 3: Complete User Data Erasure & New-Litigation Reset.

Blueprint V7, Section 2: wipes SQLite Case State, FTS index entries,
vector points, and raw/derived artifacts for one case_id, behind a
mandatory "RESET" confirmation, with optional pre-wipe JSON snapshot
and post-wipe clean-state verification.
"""
import json
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

from app.core import config, vector_store
from app.core.db import CASE_TABLES, row_counts_by_case


class ResetConfirmationError(Exception):
    """Raised when the mandatory two-step confirmation is not satisfied."""


def _case_subdir(base: Path, case_id: str) -> Path:
    return base / case_id


def export_snapshot(conn: sqlite3.Connection, case_id: str) -> Path:
    """Section 2.2: export the Case State as JSON before erasing."""
    config.SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    snapshot = {
        "case_id": case_id,
        "exported_at": datetime.now().isoformat(),
        "tables": {},
    }
    for table in CASE_TABLES:
        rows = conn.execute(
            f"SELECT * FROM {table} WHERE case_id = ?", (case_id,)
        ).fetchall()
        snapshot["tables"][table] = [dict(r) for r in rows]
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = config.SNAPSHOT_DIR / f"snapshot_{case_id}_{stamp}.json"
    path.write_text(json.dumps(snapshot, indent=2, default=str), encoding="utf-8")
    return path


def wipe_sqlite_case_state(conn: sqlite3.Connection, case_id: str) -> None:
    """Deletes every row for this case across all Case State tables.

    FTS5 trigger tables are cleared automatically by the delete triggers.
    """
    conn.execute("PRAGMA foreign_keys = OFF")  # avoid self-reference FK blocks mid-delete
    try:
        for table in CASE_TABLES:
            conn.execute(f"DELETE FROM {table} WHERE case_id = ?", (case_id,))
    finally:
        conn.execute("PRAGMA foreign_keys = ON")
    conn.commit()


def wipe_local_artifacts(case_id: str) -> None:
    """Section 2.1.4: delete raw uploads and OCR/entity outputs for this case.

    Shared static assets (bare acts, base models) are kept untouched.
    """
    for base in (config.RAW_FILES_DIR, config.OCR_DIR):
        case_dir = _case_subdir(base, case_id)
        if case_dir.exists():
            shutil.rmtree(case_dir)


def wipe_vector_points(case_id: str) -> None:
    """Section 2.1.2: drop all vectors matching the case filter."""
    vc = vector_store.get_client()
    try:
        vector_store.wipe_points_by_case(vc, case_id)
    finally:
        vc.close()


def verify_clean(conn: sqlite3.Connection, case_id: str) -> bool:
    """Section 2.2: SQL rows = 0, FTS = 0, vectors = 0, raw artifact dirs gone."""
    counts = row_counts_by_case(conn, case_id)
    if any(counts.values()):
        return False
    if any(
        _case_subdir(base, case_id).exists()
        for base in (config.RAW_FILES_DIR, config.OCR_DIR)
    ):
        return False
    vc = vector_store.get_client()
    try:
        return vector_store.count_points_by_case(vc, case_id) == 0
    finally:
        vc.close()


def full_reset(
    conn: sqlite3.Connection,
    case_id: str,
    confirm_text: str,
    export_before_wipe: bool = True,
) -> dict:
    """Full Data Erasure & New Litigation Reset.

    Two-step confirmation: the caller (UI or CLI) must pass the literal
    confirm text "RESET", matching an explicit typed prompt.
    """
    if confirm_text != "RESET":
        raise ResetConfirmationError(
            'Confirmation failed: type "RESET" exactly to proceed with full erasure.'
        )

    result = {"case_id": case_id, "snapshot": None, "verified_clean": False}

    if export_before_wipe:
        result["snapshot"] = str(export_snapshot(conn, case_id))

    wipe_sqlite_case_state(conn, case_id)
    wipe_local_artifacts(case_id)
    wipe_vector_points(case_id)
    result["verified_clean"] = verify_clean(conn, case_id)

    if not result["verified_clean"]:
        raise RuntimeError(
            f"Post-wipe verification FAILED for case {case_id}: residual data remains."
        )
    return result
