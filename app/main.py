import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import streamlit as st

from app.core import case_manager
from app.core.db import get_conn, init_db
from app.ui import advice, confirm, dossier, intake, settings, wizard

st.set_page_config(page_title="AI Advocate", page_icon="⚖️")

conn = get_conn()
init_db(conn)

cases = case_manager.list_cases(conn)
active = case_manager.get_active_case_id()

with st.sidebar:
    st.title("⚖️ AI Advocate")
    page = st.radio("Go to", ["🏠 Dashboard", "📤 Ingestion", "🧾 Confirm & File",
                              "💬 Advice", "📚 Dossier", "🔑 Settings"])
    if cases:
        ids = [c["case_id"] for c in cases]
        default = ids.index(active) if active in ids else 0
        choice = st.selectbox("Active case", ids, index=default)
        if choice != active:
            case_manager.set_active_case_id(choice)
            st.rerun()
        active = choice
        summary = case_manager.get_case_summary(conn, choice)
        if summary:
            st.caption("{} ({})".format(summary["litigant_name"], summary["role"] or "?"))
    if st.button("➕ New Case Profile"):
        st.session_state.show_wizard = True
        st.rerun()

show_wizard = st.session_state.get("show_wizard", False)


def _require_case(page_fn, msg="Create a case profile first."):
    if active:
        page_fn(active)
    else:
        st.warning(msg)


if page == "📤 Ingestion":
    _require_case(intake.render_intake)
elif page == "🧾 Confirm & File":
    _require_case(confirm.render_confirm)
elif page == "💬 Advice":
    _require_case(advice.render_advice)
elif page == "📚 Dossier":
    _require_case(dossier.render_dossier)
elif page == "🔑 Settings":
    settings.render_settings()
elif not cases:
    wizard.render_wizard()
elif show_wizard:
    wizard.render_wizard()
else:
    summary = case_manager.get_case_summary(conn, active)
    st.title("⚖️ AI Advocate")
    st.write("Blueprint V7: Multi-Case Matrimonial Litigation Assistant")
    if summary:
        st.subheader("Case {} — {}".format(summary["case_id"], summary["litigant_name"]))
        col1, col2, col3 = st.columns(3)
        col1.metric("Personal law", summary["personal_law"] or "—")
        col2.metric("Vintage", (summary["vintage"] or "—").replace("_", " "))
        col3.metric("Children", summary["children_count"] or 0)
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Chronology", conn.execute(
            "SELECT COUNT(*) FROM chronology WHERE case_id=?", (active,)).fetchone()[0])
        c2.metric("Allegations/Facts", conn.execute(
            "SELECT COUNT(*) FROM allegations_facts_evidence WHERE case_id=?",
            (active,)).fetchone()[0])
        c3.metric("Open deadlines", conn.execute(
            "SELECT COUNT(*) FROM deadlines WHERE case_id=? AND status='open'",
            (active,)).fetchone()[0])
        c4.metric("Documents", conn.execute(
            "SELECT COUNT(*) FROM documents WHERE case_id=?",
            (active,)).fetchone()[0])
        st.info("Ingest on 📤, confirm on 🧾, ask on 💬, export on 📚.")
