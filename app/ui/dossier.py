"""Phase 9: dossier page."""
import streamlit as st

from app.core import dossier
from app.core.db import get_conn


def render_dossier(case_id: str):
    st.header("📚 Case Dossier")
    st.caption("Everything filed for this case, as Markdown. Entries come "
               "only from confirmed ledger data.")
    conn = get_conn()
    try:
        md = dossier.build_dossier(conn, case_id)
    finally:
        conn.close()
    st.download_button("⬇️ Download dossier (Markdown)", md,
                       file_name="dossier-{}.md".format(case_id),
                       mime="text/markdown")
    st.markdown(md)
