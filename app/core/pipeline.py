"""Phase 5b: end-to-end document pipeline.

stage → extract → chunk → embed → index in Qdrant, all case-scoped.
Scanned PDFs exit early with status 'ocr_pending' for Phase 5c's
confirmation queue.
"""
from app.core import embeddings, ingestion, vector_store


def ingest_document(conn, case_id: str, user_id: str, filename: str,
                    content: bytes, doc_kind=None) -> dict:
    doc = ingestion.stage_upload(case_id, user_id, filename, content)
    record = dict(doc, doc_kind=doc_kind)
    text, method = ingestion.extract_text(doc["stored_path"])

    if method == "needs_ocr":
        ingestion.record_extracted_document(conn, record, text or "", "needs_ocr")
        return {"doc": doc, "method": "needs_ocr", "status": "ocr_pending",
                "chunk_count": 0, "embed_backend": None}

    chunks = ingestion.chunk_text(text)
    backend = None
    if chunks:
        vectors, backend = embeddings.embed_texts(chunks)
        vc = vector_store.get_client()
        try:
            vector_store.upsert_chunks(vc, case_id, user_id, [
                {
                    "chunk_id": "{}#{}".format(doc["doc_id"], i),
                    "text": chunk,
                    "vector": vector,
                    "metadata": {"doc_id": doc["doc_id"],
                                 "doc_kind": doc_kind,
                                 "chunk_index": i},
                }
                for i, (chunk, vector) in enumerate(zip(chunks, vectors))
            ])
        finally:
            vc.close()

    ingestion.record_extracted_document(conn, record, text, method, status="embedded")
    return {"doc": doc, "method": method, "status": "embedded",
            "chunk_count": len(chunks), "embed_backend": backend}
