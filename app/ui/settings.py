"""Phase 6: LLM provider settings."""
import streamlit as st

from app.core import llm


def render_settings():
    st.header("🔑 LLM Settings")
    st.caption("Keys are stored in llm_keys.json under your litigation data "
               "folder, never in the repository. Free keys: console.groq.com, "
               "console.mistral.ai, openrouter.ai")
    st.write("**Active chain:** " + " → ".join(llm.available_providers()))
    for name, label in [("groq", "Groq"), ("mistral", "Mistral"),
                        ("openrouter", "OpenRouter")]:
        has = bool(llm.load_keys().get(name))
        st.write(("✅ " if has else "⬜ ") + label)
        val = st.text_input("Set {} key".format(label), value="",
                            type="password", key="key-" + name)
        if val and st.button("Save {}".format(label), key="save-" + name):
            llm.save_key(name, val)
            st.success("{} key saved.".format(label))
            st.rerun()
    st.info("No cloud keys? Install Ollama (ollama.com) and run "
            "'ollama pull llama3.1' for a fully offline fallback.")
