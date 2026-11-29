"""Phase 1 + 5a: Case State database.

Blueprint V7 rule #2: every record is scoped by case_id (+ user_id),
so full erasure is a filtered DELETE and multi-case isolation is guaranteed.
"""
import sqlite3

from app.core import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS case_profile (
    case_id            TEXT PRIMARY KEY,
    user_id            TEXT NOT NULL,
    litigant_name      TEXT,
    role               TEXT CHECK (role IN ('husband','wife') OR role IS NULL),
    marriage_date      TEXT,
    children_count     INTEGER,
    personal_law       TEXT,
    forums             TEXT,
    parallel_cases     TEXT,
    counsel_details    TEXT,
    vintage            TEXT,
    created_at         TEXT DEFAULT (datetime('now')),
    updated_at         TEXT
);

CREATE TABLE IF NOT EXISTS documents (
    doc_id             TEXT PRIMARY KEY,
    case_id            TEXT NOT NULL,
    user_id            TEXT NOT NULL,
    filename           TEXT NOT NULL,
    stored_path        TEXT NOT NULL,
    doc_kind           TEXT,            -- petition / FIR / order / notice / affidavit / other
    extraction_method  TEXT,            -- pypdf / txt / ocr
    raw_text           TEXT,
    chunk_count        INTEGER,
    status             TEXT DEFAULT 'uploaded',  -- uploaded -> extracted -> confirmed
    created_at         TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS chronology (
    event_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id            TEXT NOT NULL,
    user_id            TEXT NOT NULL,
    event_date         TEXT,
    description        TEXT NOT NULL,
    source_doc         TEXT,
    provenance         TEXT,
    supersedes_order_id INTEGER REFERENCES chronology(event_id),
    created_at         TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS issues_reliefs (
    issue_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id            TEXT NOT NULL,
    user_id            TEXT NOT NULL,
    issue              TEXT NOT NULL,
    relief_sought      TEXT,
    forum              TEXT,
    status             TEXT,
    notes              TEXT,
    created_at         TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS allegations_facts_evidence (
    ref_id             INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id            TEXT NOT NULL,
    user_id            TEXT NOT NULL,
    kind               TEXT NOT NULL CHECK (kind IN ('allegation','fact','evidence')),
    content            TEXT NOT NULL,
    disputed           INTEGER DEFAULT 0,
    source_doc         TEXT,
    provenance         TEXT,
    created_at         TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS evidence_ledger (
    evidence_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id            TEXT NOT NULL,
    user_id            TEXT NOT NULL,
    exhibit            TEXT,
    description        TEXT NOT NULL,
    filed_on           TEXT,
    in_support_of      TEXT,
    file_location      TEXT,
    created_at         TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS financial_ledger (
    entry_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id            TEXT NOT NULL,
    user_id            TEXT NOT NULL,
    entry_date         TEXT,
    category           TEXT,
    amount_inr         REAL,
    currency           TEXT DEFAULT 'INR',
    direction          TEXT CHECK (direction IN ('paid','received','payable','receivable')
                                   OR direction IS NULL),
    notes              TEXT,
    created_at         TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS deadlines (
    deadline_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id            TEXT NOT NULL,
    user_id            TEXT NOT NULL,
    due_date           TEXT NOT NULL,
    description        TEXT NOT NULL,
    forum              TEXT,
    priority           TEXT,
    provenance         TEXT,
    status             TEXT DEFAULT 'open',
    created_at         TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS advice_log (
    advice_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id            TEXT NOT NULL,
    user_id            TEXT NOT NULL,
    timestamp          TEXT DEFAULT (datetime('now')),
    mode               TEXT,
    question           TEXT,
    response           TEXT,
    citations          TEXT,
    position           TEXT,
    options            TEXT,
    risks              TEXT,
    recommendation     TEXT
);

CREATE TABLE IF NOT EXISTS record_versions (
    version_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id            TEXT NOT NULL,
    user_id            TEXT NOT NULL,
    entity_type        TEXT NOT NULL,
    entity_id          INTEGER NOT NULL,
    version_no         INTEGER NOT NULL,
    payload            TEXT NOT NULL,
    reason             TEXT,
    supersedes_version_id INTEGER REFERENCES record_versions(version_id),
    created_at         TEXT DEFAULT (datetime('now'))
);

CREATE VIRTUAL TABLE IF NOT EXISTS fts_case_text USING fts5(
    text, entity_type UNINDEXED, entity_id UNINDEXED, case_id UNINDEXED, user_id UNINDEXED
);

CREATE TRIGGER IF NOT EXISTS chronology_ai AFTER INSERT ON chronology BEGIN
    INSERT INTO fts_case_text(text, entity_type, entity_id, case_id, user_id)
    VALUES (NEW.description, 'chronology', NEW.event_id, NEW.case_id, NEW.user_id);
END;
CREATE TRIGGER IF NOT EXISTS chronology_ad AFTER DELETE ON chronology BEGIN
    DELETE FROM fts_case_text WHERE entity_type='chronology' AND entity_id=OLD.event_id;
END;
CREATE TRIGGER IF NOT EXISTS alleg_ai AFTER INSERT ON allegations_facts_evidence BEGIN
    INSERT INTO fts_case_text(text, entity_type, entity_id, case_id, user_id)
    VALUES (NEW.content, 'allegations_facts_evidence', NEW.ref_id, NEW.case_id, NEW.user_id);
END;
CREATE TRIGGER IF NOT EXISTS alleg_ad AFTER DELETE ON allegations_facts_evidence BEGIN
    DELETE FROM fts_case_text WHERE entity_type='allegations_facts_evidence' AND entity_id=OLD.ref_id;
END;
CREATE TRIGGER IF NOT EXISTS evidence_ai AFTER INSERT ON evidence_ledger BEGIN
    INSERT INTO fts_case_text(text, entity_type, entity_id, case_id, user_id)
    VALUES (NEW.description, 'evidence_ledger', NEW.evidence_id, NEW.case_id, NEW.user_id);
END;
CREATE TRIGGER IF NOT EXISTS evidence_ad AFTER DELETE ON evidence_ledger BEGIN
    DELETE FROM fts_case_text WHERE entity_type='evidence_ledger' AND entity_id=OLD.evidence_id;
END;
"""

CASE_TABLES = [
    "case_profile", "documents", "chronology", "issues_reliefs",
    "allegations_facts_evidence", "evidence_ledger",
    "financial_ledger", "deadlines", "advice_log", "record_versions",
]


def get_conn(db_path=None) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path or config.DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def _migrate(conn: sqlite3.Connection) -> None:
    """Lightweight column migrations for databases created pre-5c."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(deadlines)")}
    if cols and "provenance" not in cols:
        conn.execute("ALTER TABLE deadlines ADD COLUMN provenance TEXT")


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    _migrate(conn)
    conn.commit()


def row_counts_by_case(conn: sqlite3.Connection, case_id: str) -> dict:
    """Used by Phase 2 erasure for post-wipe verification (Section 2.2)."""
    counts = {}
    for table in CASE_TABLES:
        counts[table] = conn.execute(
            f"SELECT COUNT(*) FROM {table} WHERE case_id = ?", (case_id,)
        ).fetchone()[0]
    counts["fts_case_text"] = conn.execute(
        "SELECT COUNT(*) FROM fts_case_text WHERE case_id = ?", (case_id,)
    ).fetchone()[0]
    return counts


def search_case_text(conn: sqlite3.Connection, query: str, case_id: str) -> list:
    """FTS5 search, always scoped to one case (rule #2)."""
    return conn.execute(
        "SELECT entity_type, entity_id, snippet(fts_case_text, 0, '[', ']', '…', 12) AS snippet "
        "FROM fts_case_text WHERE fts_case_text MATCH ? AND case_id = ?",
        (query, case_id),
    ).fetchall()
