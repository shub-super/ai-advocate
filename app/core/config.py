from pathlib import Path

LITIGATION_DATA_DIR = Path.home() / "litigation_data"
DB_PATH = LITIGATION_DATA_DIR / "case_state.db"
VECTOR_DIR = LITIGATION_DATA_DIR / "qdrant"
RAW_FILES_DIR = LITIGATION_DATA_DIR / "raw_files"
OCR_DIR = LITIGATION_DATA_DIR / "ocr_json"
SNAPSHOT_DIR = LITIGATION_DATA_DIR / "export_snapshots"

for _d in (LITIGATION_DATA_DIR, VECTOR_DIR, RAW_FILES_DIR, OCR_DIR, SNAPSHOT_DIR):
    _d.mkdir(parents=True, exist_ok=True)
