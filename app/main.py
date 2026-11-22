import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))  # make repo root importable

import streamlit as st

from app.core import case_manager
from app.core.db import get_conn, init_db
from app.ui import wizard

st.set_page_config(page_title="AI Advocate", page_icon="⚖️")

conn = get_conn()
init_db(conn)

cases = case_manager.list_cases(conn)
active = case_manager.get_active_case_id()

with st.sidebar:
    st.title("⚖️ AI Advocate")
    if cases:
        ids = [c["case_id"] for c in cases]
        default = ids.index(active) if active in ids else 0
        choice = st.selectbox("Active case", ids, index=default)
        if choice != active:
            case_manager.set_active_case_id(choice)
            st.rerun()
        summary = case_manager.get_case_summary(conn, choice)
        if summary:
            st.caption("{} ({})".format(summary["litigant_name"], summary["role"] or "?"))
    if st.button("➕ New Case Profile"):
        st.session_state.show_wizard = True

if st.session_state.get("show_wizard", False) or not cases:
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
        st.write("**Forums:**", ", ".join(json.loads(summary["forums"] or "[]")) or "—")
        st.write(
            "**Parallel proceedings:**",
            ", ".join(json.loads(summary["parallel_cases"] or "[]")) or "—",
        )
        st.info("Intake queue is clean. Next: Phase 5 ingestion.")
