"""Phase 5c + 6b: confirmation queue.

Extracted content never auto-enters the Case State. Proposals are
rule-based, or AI-assisted when the user opts in (doc text goes to the
configured LLM provider). Only user-ticked entries reach the ledgers,
each with provenance pointing at the source document.
"""
import json
import re

from app.core import ingestion, llm
from app.core.db import init_db

DATE_RE = re.compile(
    r"\b(\d{1,2} [A-Z][a-z]+ \d{4}|\d{1,2}[./-]\d{1,2}[./-]\d{4}|\d{4}-\d{2}-\d{2})\b"
)
DEADLINE_WORDS = ("last date", "on or before", "deadline", "next date of hearing",
                  "to appear", "returnable on", "time to file")

PROPOSAL_GROUPS = ("chronology", "deadlines", "allegations", "facts", "evidence")


def pending_documents(conn, case_id: str) -> list:
    rows = conn.execute(
        "SELECT * FROM documents WHERE case_id = ? AND status != 'confirmed' "
        "ORDER BY created_at", (case_id,)
    ).fetchall()
    return [dict(r) for r in rows]


def run_ocr_for_doc(conn, doc_id: str) -> dict:
    """OCR a scanned document, re-chunk, re-embed, update its record."""
    from app.core import embeddings, vector_store

    row = conn.execute("SELECT * FROM documents WHERE doc_id = ?", (doc_id,)).fetchone()
    if not row or row["extraction_method"] != "needs_ocr":
        raise ValueError("Doc not found or not marked needs_ocr: " + doc_id)
    text, method = ingestion.ocr_pdf(row["stored_path"])
    chunks = ingestion.chunk_text(text)
    backend = None
    if chunks:
        vectors, backend = embeddings.embed_texts(chunks)
        vc = vector_store.get_client()
        try:
            vector_store.upsert_chunks(vc, row["case_id"], row["user_id"], [
                {"chunk_id": "{}#{}".format(row["doc_id"], i),
                 "text": chunk, "vector": vector,
                 "metadata": {"doc_id": row["doc_id"], "chunk_index": i,
                              "doc_kind": row["doc_kind"]}}
                for i, (chunk, vector) in enumerate(zip(chunks, vectors))
            ])
        finally:
            vc.close()
    conn.execute(
        "UPDATE documents SET raw_text = ?, extraction_method = ?, "
        "chunk_count = ?, status = 'embedded' WHERE doc_id = ?",
        (text, method, len(chunks), doc_id),
    )
    conn.commit()
    return {"doc_id": doc_id, "chunk_count": len(chunks),
            "embed_backend": backend, "method": method}


def propose_entries(raw_text: str, filename: str) -> dict:
    """Rule-based provisional extracts (always available, zero network)."""
    proposals = {g: [] for g in PROPOSAL_GROUPS}
    filename = filename or "unknown document"
    paras = [p.strip() for p in (raw_text or "").split("\n\n") if p.strip()]
    for para in paras:
        dates = DATE_RE.findall(para)
        if not dates:
            continue
        low = para.lower()
        if any(w in low for w in DEADLINE_WORDS):
            proposals["deadlines"].append({
                "due_date": dates[0], "description": para[:280],
                "provenance": filename})
        else:
            proposals["chronology"].append({
                "event_date": dates[0], "description": para[:280],
                "source_doc": filename, "provenance": filename})
    return proposals


EXTRACT_SYSTEM = (
    "You are a legal data-extraction assistant for Indian matrimonial "
    "litigation. Extract ONLY information present in the given text; never "
    "invent names, dates, or events. Respond with STRICT JSON only, no "
    "commentary, no markdown fences. Schema: "
    '{"chronology": [{"event_date": "date or original form", "description": "..."}],'
    ' "deadlines": [{"due_date": "...", "description": "..."}],'
    ' "allegations": [{"content": "...", "disputed": 1}],'
    ' "facts": [{"content": "..."}],'
    ' "evidence": [{"description": "..."}]} '
    "Keep each description under 280 characters. Empty arrays are fine."
)


def _parse_json_block(text: str) -> dict:
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("no JSON object in model output")
    data = json.loads(text[start:end + 1])
    return {g: data.get(g, []) for g in PROPOSAL_GROUPS
            if isinstance(data.get(g, []), list)}


def propose_entries_ai(raw_text: str, filename: str, vintage: str = None,
                       use_llm: bool = True) -> dict:
    """AI-assisted proposals; falls back to rule-based on any failure."""
    filename = filename or "unknown document"
    if not use_llm:
        return {"proposals": propose_entries(raw_text, filename),
                "ai_used": False, "provider": None}
    hint = ""
    if vintage:
        hint = ("\nCase vintage context: {} (legal provision names should "
                "match the law in force).").format(vintage)
    try:
        out = llm.chat(
            [{"role": "system", "content": EXTRACT_SYSTEM},
             {"role": "user", "content": "Document: {}\n\n{}".format(filename, raw_text[:12000]) + hint}],
            max_tokens=1400,
        )
        data = _parse_json_block(out["text"])
    except Exception:
        return {"proposals": propose_entries(raw_text, filename),
                "ai_used": False, "provider": None}
    proposals = {g: [] for g in PROPOSAL_GROUPS}
    for item in data.get("chronology", [])[:60]:
        if item.get("description"):
            proposals["chronology"].append({
                "event_date": item.get("event_date") or "",
                "description": str(item["description"])[:280],
                "source_doc": filename, "provenance": filename})
    for item in data.get("deadlines", [])[:30]:
        if item.get("description"):
            proposals["deadlines"].append({
                "due_date": item.get("due_date") or "",
                "description": str(item["description"])[:280],
                "provenance": filename})
    for item in data.get("allegations", [])[:60]:
        if item.get("content"):
            proposals["allegations"].append({
                "content": str(item["content"])[:280],
                "disputed": 1,
                "source_doc": filename, "provenance": filename})
    for item in data.get("facts", [])[:60]:
        if item.get("content"):
            proposals["facts"].append({
                "content": str(item["content"])[:280],
                "disputed": 0,
                "source_doc": filename, "provenance": filename})
    for item in data.get("evidence", [])[:60]:
        if item.get("description"):
            proposals["evidence"].append({
                "content": str(item["description"])[:280],
                "disputed": 0,
                "source_doc": filename, "provenance": filename})
    return {"proposals": proposals, "ai_used": True,
            "provider": out.get("provider")}


def apply_confirmed(conn, case_id: str, user_id: str, doc_id: str,
                    selected: dict) -> dict:
    """Write user-confirmed entries into the ledgers, mark doc confirmed."""
    init_db(conn)
    counts = {g: 0 for g in PROPOSAL_GROUPS}
    filename = ""
    row = conn.execute("SELECT filename FROM documents WHERE doc_id = ?",
                       (doc_id,)).fetchone()
    if row:
        filename = row["filename"]
    for p in selected.get("chronology", []):
        conn.execute(
            "INSERT INTO chronology (case_id, user_id, event_date, description,"
            " source_doc, provenance) VALUES (?,?,?,?,?,?)",
            (case_id, user_id, p["event_date"], p["description"],
             p.get("source_doc") or filename, p.get("provenance") or filename))
        counts["chronology"] += 1
    for p in selected.get("deadlines", []):
        conn.execute(
            "INSERT INTO deadlines (case_id, user_id, due_date, description,"
            " provenance) VALUES (?,?,?,?,?)",
            (case_id, user_id, p["due_date"], p["description"],
             p.get("provenance") or filename))
        counts["deadlines"] += 1
    for kind in ("allegations", "facts", "evidence"):
        table_kind = {"allegations": "allegation", "facts": "fact",
                      "evidence": "evidence"}[kind]
        for p in selected.get(kind, []):
            conn.execute(
                "INSERT INTO allegations_facts_evidence (case_id, user_id, kind,"
                " content, disputed, source_doc, provenance) VALUES (?,?,?,?,?,?,?)",
                (case_id, user_id, table_kind, p["content"],
                 int(p.get("disputed", 0)),
                 p.get("source_doc") or filename, p.get("provenance") or filename))
            counts[kind] += 1
    conn.execute("UPDATE documents SET status = 'confirmed' WHERE doc_id = ?",
                 (doc_id,))
    conn.commit()
    return counts
