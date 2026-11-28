"""Phase 5c + 6b: confirmation queue UI."""
import streamlit as st

from app.core import case_manager, confirm
from app.core.db import get_conn

GROUPS = [("chronology", "📅"), ("deadlines", "⏰"), ("allegations", "⚖️"),
          ("facts", "📌"), ("evidence", "🗂️")]


def _proposal_label(group: str, p: dict) -> str:
    if group == "chronology":
        return "{} — {}".format(p.get("event_date") or "?", p["description"][:60])
    if group == "deadlines":
        return "{} — {}".format(p.get("due_date") or "?", p["description"][:60])
    return p["content"][:70]


def render_confirm(case_id: str):
    st.header("🧾 Confirm & File")
    st.caption("Nothing enters the case ledgers without your explicit tick.")

    use_ai = st.checkbox(
        "🤖 AI-assisted extraction (sends document text to your configured LLM)",
        value=False,
    )
    conn = get_conn()
    try:
        docs = confirm.pending_documents(conn, case_id)
        if not docs:
            st.info("Queue is empty: every extracted document is confirmed.")
            return
        for doc in docs:
            doc_id = doc["doc_id"]
            with st.expander("📄 {} ({})".format(doc["filename"], doc["status"])):
                if doc["extraction_method"] == "needs_ocr":
                    st.warning("Scanned or unreadable PDF; OCR not run yet.")
                    if st.button("🔍 Run OCR", key="ocr-" + doc_id):
                        confirm.run_ocr_for_doc(conn, doc_id)
                        st.rerun()
                if use_ai:
                    result = confirm.propose_entries_ai(
                        doc["raw_text"] or "", doc["filename"],
                        vintage=None, use_llm=True)
                    proposals = result["proposals"]
                    if result["ai_used"]:
                        st.caption("AI extraction via {} — review every line "
                                   "before filing.".format(result["provider"]))
                    else:
                        st.caption("AI unavailable; showing rule-based proposals.")
                else:
                    proposals = confirm.propose_entries(doc["raw_text"] or "",
                                                        doc["filename"])
                total = sum(len(proposals[g]) for g, _ in GROUPS)
                if total == 0:
                    st.write("No extractable entries proposed for this document.")
                    continue
                selected = {}
                for group, icon in GROUPS:
                    for i, p in enumerate(proposals.get(group, [])):
                        label = "{} {}".format(icon, _proposal_label(group, p))
                        if st.checkbox(label, key="{}-{}-{}".format(doc_id, group, i)):
                            selected.setdefault(group, []).append(p)
                if st.button("File confirmed entries", key="file-" + doc_id):
                    counts = confirm.apply_confirmed(
                        conn, case_id, "user-000", doc_id, selected)
                    filed = ", ".join("{} {}".format(v, k) for k, v in counts.items() if v)
                    st.success("Filed: {}.".format(filed or "nothing"))
                    st.rerun()
    finally:
        conn.close()
