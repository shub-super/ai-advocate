"""Phase 5a: document ingestion (upload, extract, chunk).

Blueprint V6/V7 ingestion loop, stage 1: stage the raw file per case,
extract text (pypdf for digital PDFs / plain text; OCR for scans),
and chunk it for embedding. Nothing reaches the Case State ledgers
until the confidence-and-confirmation loop (Phase 5c) approves it.
"""
import shutil
import uuid
from pathlib import Path

from pypdf import PdfReader

from app.core import config
from app.core.db import get_conn, init_db

OCR_MIN_CHARS = 200  # below this, a PDF is treated as a scan needing OCR


def new_doc_id() -> str:
    return "DOC-" + uuid.uuid4().hex[:8].upper()


def stage_upload(case_id: str, user_id: str, filename: str, content: bytes) -> dict:
    """Store the raw file under RAW_FILES_DIR/<case_id>/ and return its record."""
    safe_name = Path(filename).name
    doc_dir = config.RAW_FILES_DIR / case_id
    doc_dir.mkdir(parents=True, exist_ok=True)
    dest = doc_dir / safe_name
    dest.write_bytes(content)
    return {
        "doc_id": new_doc_id(),
        "case_id": case_id,
        "user_id": user_id,
        "filename": safe_name,
        "stored_path": str(dest),
    }


def extract_text(path: str):
    """Returns (text, method); method in ('pypdf','txt','needs_ocr')."""
    p = Path(path)
    if p.suffix.lower() in (".txt", ".md"):
        return p.read_text(encoding="utf-8", errors="replace"), "txt"
    if p.suffix.lower() == ".pdf":
        try:
            reader = PdfReader(str(p))
            text = "\n\n".join((page.extract_text() or "") for page in reader.pages)
        except Exception:
            # unreadable / malformed PDF: treat as a scan, route to OCR
            return "", "needs_ocr"
        if len(text.strip()) < OCR_MIN_CHARS:
            return text, "needs_ocr"
        return text, "pypdf"
    return "", "needs_ocr"


def ocr_pdf(path: str):
    """OCR a scanned PDF. Requires: pip install pytesseract pdf2image;
    brew install tesseract poppler. Returns (text, 'ocr')."""
    try:
        import pytesseract
        from pdf2image import convert_from_path
    except ImportError:
        raise RuntimeError(
            "OCR backend not installed. Run: pip install pytesseract pdf2image "
            "and: brew install tesseract poppler"
        )
    pages = convert_from_path(path, dpi=200)
    text = "\n\n".join(pytesseract.image_to_string(img) for img in pages)
    return text, "ocr"


def chunk_text(text: str, chunk_size: int = 1200, overlap: int = 150) -> list:
    """Paragraph-aware chunking with overlap, so citations keep context."""
    paras = [p.strip() for p in text.split("\n\n") if p.strip()]
    chunks, current, size = [], [], 0
    for para in paras:
        if size + len(para) > chunk_size and current:
            chunks.append("\n\n".join(current))
            tail = "\n\n".join(current)[-overlap:]
            current, size = [tail], len(tail)
        current.append(para)
        size += len(para)
    if current:
        chunks.append("\n\n".join(current))
    return chunks


def record_extracted_document(conn, doc: dict, raw_text: str, method: str, status: str = "extracted") -> int:
    """Write the extraction record with status 'extracted' (awaiting confirmation)."""
    init_db(conn)
    chunk_count = len(chunk_text(raw_text)) if raw_text else 0
    conn.execute(
        "INSERT INTO documents (doc_id, case_id, user_id, filename, stored_path,"
        " doc_kind, extraction_method, raw_text, chunk_count, status)"
        " VALUES (?,?,?,?,?,?,?,?,?,?)",
        (
            doc["doc_id"], doc["case_id"], doc["user_id"], doc["filename"],
            doc["stored_path"], doc.get("doc_kind"), method, raw_text, chunk_count,
            status,
        ),
    )
    conn.commit()
    return chunk_count
