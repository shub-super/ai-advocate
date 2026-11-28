"""Phase 7: advice mode UI."""
import json

import streamlit as st

from app.core import advice
from app.core.db import get_conn


def render_advice(case_id: str):
    st.header("💬 Advice")
    st.caption("Answers use only your case record and cited documents. "
               "Questions and context go to your configured LLM provider.")
    question = st.text_area("Your question", height=80,
                            placeholder="e.g. What are my options if the "
                                        "next hearing is adjourned again?")
    if st.button("Get advice") and question.strip():
        conn = get_conn()
        try:
            with st.spinner("Consulting the case record..."):
                res = advice.answer_question(conn, case_id, "user-000",
                                             question.strip())
        finally:
            conn.close()
        if not res["citations_ok"]:
            st.warning("Removed unsupported legal citations: "
                       + ", ".join(res["uncited_removed"]))
        st.subheader("Position")
        st.write(res["position"] or "—")
        st.subheader("Options")
        for o in res["options"]:
            st.write("- " + o)
        st.subheader("Risks")
        for r in res["risks"]:
            st.write("- " + r)
        st.subheader("Recommendation")
        st.write(res["recommendation"] or "—")
        st.caption("Generated via {}.".format(res.get("provider") or "llm"))

        with st.expander("🕘 Recent advice"):
            hconn = get_conn()
            try:
                history = advice.recent_advice(hconn, case_id)
            finally:
                hconn.close()
            for row in history:
                st.markdown("**{}** — {}".format(row["timestamp"], row["question"]))
