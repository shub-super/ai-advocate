"""Phase 4: Case Profile wizard (Blueprint V7 Section 3)."""
import streamlit as st

from app.core import case_manager
from app.core.db import get_conn


def cases_exist() -> bool:
    conn = get_conn()
    try:
        return bool(conn.execute("SELECT COUNT(*) FROM case_profile").fetchone()[0])
    finally:
        conn.close()

PERSONAL_LAWS = [
    "Hindu Marriage Act 1955",
    "Special Marriage Act 1954",
    "Muslim Personal Law (Shariat) Application Act 1937 / Dissolution of Muslim Marriages Act 1939",
    "Divorce Act 1869",
    "Parsi Marriage and Divorce Act 1936",
    "Foreign Marriage Act 1969",
]

VINTAGE_OPTIONS = {
    "Post-BNS / BNSS / BSA (proceedings filed after 1 July 2024)": "post_bns",
    "Pre-BNS track (IPC / CrPC / IEA predecessor codes)": "predecessor",
}


def render_wizard():
    st.header("🆕 New Case Profile")
    st.caption(
        "Zero carryover: this profile starts a fresh chronology, sub-ledgers "
        "and vector namespace for a new litigant / new matter."
    )
    if cases_exist() and st.button("✖️ Cancel"):
        st.session_state.show_wizard = False
        st.rerun()
    with st.form("new_case_profile"):
        litigant_name = st.text_input("Litigant name")
        role = st.selectbox("Role in the marriage", ["", "husband", "wife"])
        marriage_date = st.date_input("Marriage date", value=None)
        children_count = st.number_input("Children (if any)", min_value=0, max_value=20, value=0)
        personal_law = st.selectbox("Governing personal law", [""] + PERSONAL_LAWS)
        forums = st.text_area("Forums / courts (one per line)", height=80)
        parallel_cases = st.text_area("Parallel proceedings: court + case number (one per line)", height=80)
        counsel_details = st.text_area("Counsel details")
        vintage_label = st.radio("Vintage baseline", list(VINTAGE_OPTIONS.keys()))
        submitted = st.form_submit_button("Create Case Profile")

    if not submitted:
        return

    errors = []
    if not litigant_name.strip():
        errors.append("Litigant name is required.")
    if role not in ("husband", "wife"):
        errors.append("Role must be husband or wife.")
    if not personal_law:
        errors.append("Select the governing personal law.")
    if errors:
        for e in errors:
            st.error(e)
        return

    case_id = case_manager.create_case({
        "user_id": "user-000",
        "litigant_name": litigant_name.strip(),
        "role": role,
        "marriage_date": marriage_date.isoformat() if marriage_date else None,
        "children_count": int(children_count),
        "personal_law": personal_law,
        "forums": [l.strip() for l in forums.splitlines() if l.strip()],
        "parallel_cases": [l.strip() for l in parallel_cases.splitlines() if l.strip()],
        "counsel_details": counsel_details.strip(),
        "vintage": VINTAGE_OPTIONS[vintage_label],
    })
    st.session_state.show_wizard = False
    st.success("Case profile created: {}".format(case_id))
    st.rerun()
