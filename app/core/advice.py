"""Phase 7: advice mode (retrieval-augmented, guardrailed).

Pipeline: question -> embed -> case-scoped vector recall + ledger context
-> LLM structured answer (Position / Options / Risks / Recommendation)
-> citation-or-silence enforcement -> advice_log entry.
"""
import json

from app.core import embeddings, guardrails, llm, temporal, vector_store
from app.core.db import init_db

ADVICE_SYSTEM = (
    "You are a senior Indian family-law advocate advising a litigant. "
    "Use ONLY the case record and retrieved excerpts below. Never cite any "
    "statute, section, article, order or rule that is not present in that "
    "context. If the record is insufficient, say exactly what is missing. "
    "Respond with STRICT JSON only, no markdown fences: "
    '{"position": "2-4 sentence factual/strategic position",'
    ' "options": ["..."], "risks": ["..."], "recommendation": "one paragraph"}'
)


def _ledger_context(conn, case_id: str, limit: int = 8) -> list:
    lines = []
    for r in conn.execute(
            "SELECT event_date, description, source_doc FROM chronology "
            "WHERE case_id = ? ORDER BY event_date DESC LIMIT ?",
            (case_id, limit)):
        lines.append("[chronology {}] {} (from {})".format(
            r["event_date"], r["description"], r["source_doc"]))
    for r in conn.execute(
            "SELECT kind, content, disputed FROM allegations_facts_evidence "
            "WHERE case_id = ? ORDER BY ref_id DESC LIMIT ?", (case_id, limit)):
        lines.append("[{}{}] {}".format(
            r["kind"], ", disputed" if r["disputed"] else "", r["content"]))
    for r in conn.execute(
            "SELECT due_date, description, status FROM deadlines "
            "WHERE case_id = ? AND status = 'open' ORDER BY due_date LIMIT ?",
            (case_id, limit)):
        lines.append("[deadline {}] {}".format(r["due_date"], r["description"]))
    return lines


def _retrieved_chunks(case_id: str, question: str, top_k: int = 5) -> list:
    vectors, _backend = embeddings.embed_texts([question])
    vec = vectors[0]
    vc = vector_store.get_client()
    try:
        hits = vector_store.search_scoped(vc, case_id, vec, top_k=top_k)
        return [(h.payload.get("text") or "", h.payload.get("doc_id") or "?")
                for h in hits]
    finally:
        vc.close()


def _parse_json_block(text: str) -> dict:
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("no JSON object in model output")
    return json.loads(text[start:end + 1])


def answer_question(conn, case_id: str, user_id: str, question: str) -> dict:
    init_db(conn)
    profile = conn.execute(
        "SELECT * FROM case_profile WHERE case_id = ?", (case_id,)).fetchone()
    ledger = _ledger_context(conn, case_id)
    chunks = _retrieved_chunks(case_id, question)
    sources = [t for t, _ in chunks] + ledger
    if profile:
        sources.append("profile: {} {} {}".format(
            profile["litigant_name"], profile["personal_law"],
            profile["vintage"]))

    context = "\n".join(
        ["CASE PROFILE: " + (s if s else "n/a") for s in sources[:0]]
        + ledger
        + ["[excerpt from doc {}] {}".format(d, t) for t, d in chunks]
        + (["profile: {} | law: {} | vintage: {}".format(
            profile["litigant_name"], profile["personal_law"],
            profile["vintage"])] if profile else []))
    user_prompt = "CASE CONTEXT:\n{}\n\nQUESTION: {}\n\nJSON answer:".format(
        context, question)
    system = ADVICE_SYSTEM
    if profile:
        system += "\n" + temporal.statute_prompt_line(profile["vintage"])
    out = llm.chat([{"role": "system", "content": system},
                    {"role": "user", "content": user_prompt}], max_tokens=1100)
    try:
        data = _parse_json_block(out["text"])
        data = {
            "position": str(data.get("position", "")),
            "options": [str(o) for o in data.get("options", [])][:8],
            "risks": [str(r) for r in data.get("risks", [])][:8],
            "recommendation": str(data.get("recommendation", "")),
        }
    except Exception:
        data = {"position": out["text"], "options": [], "risks": [],
                "recommendation": ""}

    full_text = " ".join([data["position"], data["recommendation"]]
                         + data["options"] + data["risks"])
    clean, removed = guardrails.strip_uncited(full_text, sources)
    data["citations_ok"] = not removed
    data["uncited_removed"] = removed
    if removed:
        data["position"] = clean
        data["recommendation"] = ""

    conn.execute(
        "INSERT INTO advice_log (case_id, user_id, mode, question, response,"
        " citations, position, options, risks, recommendation)"
        " VALUES (?,?,?,?,?,?,?,?,?,?)",
        (case_id, user_id, "advice", question,
         json.dumps(data), json.dumps({"uncited": removed, "n_sources": len(sources)}),
         data["position"], json.dumps(data["options"]),
         json.dumps(data["risks"]), data["recommendation"]))
    conn.commit()
    data["provider"] = out.get("provider")
    return data


def recent_advice(conn, case_id: str, limit: int = 5) -> list:
    return [dict(r) for r in conn.execute(
        "SELECT timestamp, question, response FROM advice_log "
        "WHERE case_id = ? ORDER BY advice_id DESC LIMIT ?", (case_id, limit))]
