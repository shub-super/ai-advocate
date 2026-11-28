"""Phase 5b: document upload & embedding intake page."""
import streamlit as st

from app.core import embeddings, pipeline
from app.core.db import get_conn

DOC_KINDS = ["petition", "FIR / complaint", "court order", "notice", "affidavit", "other"]


def render_intake(active_case_id: str):
    st.header("📤 Document Ingestion")
    st.caption("All uploads are scoped to the active case only.")
    uploaded = st.file_uploader(
        "Petition / FIR / order / notice / affidavit",
        type=["pdf", "txt", "md"],
        accept_multiple_files=True,
    )
    doc_kind = st.selectbox("Document type", DOC_KINDS)

    if embeddings.backend() == "hash":
        st.warning(
            "Using the dev hash embedder (bge-m3 ONNX not downloaded yet). "
            "Plumbing works; retrieval quality is not real until the model is downloaded."
        )

    if uploaded and st.button("Ingest into active case"):
        conn = get_conn()
        try:
            for f in uploaded:
                result = pipeline.ingest_document(
                    conn, active_case_id, "user-000", f.name, f.getvalue(), doc_kind
                )
                if result["status"] == "ocr_pending":
                    st.warning(
                        "{}: scanned or unreadable PDF, queued for OCR (Phase 5c).".format(f.name)
                    )
                else:
                    st.success(
                        "{}: {} chunk(s) embedded via {}.".format(
                            f.name, result["chunk_count"], result["embed_backend"]
                        )
                    )
        finally:
            conn.close()

    st.subheader("Pending confirmation queue")
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT doc_id, filename, doc_kind, extraction_method, chunk_count, status "
            "FROM documents WHERE case_id = ? ORDER BY created_at DESC",
            (active_case_id,),
        ).fetchall()
    finally:
        conn.close()
    if not rows:
        st.info("No documents for this case yet.")
    for r in rows:
        st.write(
            "📄 **{}** — {} · {} · {} chunk(s) · status: {}".format(
                r["filename"], r["doc_kind"] or "untyped",
                r["extraction_method"], r["chunk_count"], r["status"],
            )
        )
