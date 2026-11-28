import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import streamlit as st

from app.core import case_manager
from app.core.db import get_conn, init_db
from app.ui import confirm, intake, settings, wizard

st.set_page_config(page_title="AI Advocate", page_icon="⚖️")

conn = get_conn()
init_db(conn)

cases = case_manager.list_cases(conn)
active = case_manager.get_active_case_id()

with st.sidebar:
    st.title("⚖️ AI Advocate")
    page = st.radio("Go to", ["🏠 Dashboard", "📤 Ingestion", "🧾 Confirm & File", "🔑 Settings"])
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

if page == "📤 Ingestion":
    if active:
        intake.render_intake(active)
    else:
        st.warning("Create a case profile first; ingestion is scoped per case.")
elif page == "🧾 Confirm & File":
    if active:
        confirm.render_confirm(active)
    else:
        st.warning("Create a case profile first.")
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
        st.write("**Forums:**", ", ".join(json.loads(summary["forums"] or "[]")) or "—")
        st.write("**Parallel proceedings:**",
                 ", ".join(json.loads(summary["parallel_cases"] or "[]")) or "—")
        st.info("Pipeline ready: upload documents on the Ingestion page.")
