# ⚖️ AI Advocate

A local-first, multi-case matrimonial litigation assistant built on
Blueprint V7. Documents go in, structured facts come out into case
ledgers, and an LLM answers questions using *only* your case record,
with every citation verified against it (citation-or-silence).

> **Disclaimer:** this is a personal record-keeping and drafting aid.
> It is not legal advice; verify everything with your advocate.

## How it works

1. **Ingest** — upload documents (text, PDF; scanned PDFs fall back to OCR).
2. **Confirm & File** — proposed chronology / deadline / allegation /
   fact / evidence entries; nothing enters the ledgers without your tick.
3. **Advice** — retrieval-augmented answers structured as
   Position / Options / Risks / Recommendation, guardrailed so no statute,
   section or article is shown unless it appears in your sources.
4. **Dossier** — export the whole case as Markdown.
5. **Reset** — case-scoped erasure with snapshot and verification
   (SQLite rows, vector points, local artifacts).

## Privacy model

- All data lives under `~/litigation_data/` (SQLite + FTS5, Qdrant
  vectors, raw files, snapshots). Nothing is in the repo.
- Embeddings run **on-device** (bge-m3 via ONNX); no document leaves your
  machine for retrieval.
- Document text reaches an LLM only when you use AI extraction (opt-in
  per session) or the Advice page. Choose providers accordingly.

## Prerequisites

- macOS or Linux, Python 3.9+
- ~3 GB free disk for the embedding model
- Optional: `poppler` for OCR of scanned PDFs (`brew install poppler`)

## Setup

```bash
git clone <your-repo-url> ai-advocate
cd ai-advocate
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

python -c "from app.core import embeddings; embeddings.download_bge_m3_onnx(); print('done')"
python -c "from app.core import embeddings; print(embeddings.backend())"
The check above should print `onnx`.

## API keys

The LLM chain is **Groq → Mistral → OpenRouter → local Ollama**; the first
configured, enabled provider is used. Keys live in
`~/litigation_data/llm_keys.json` (outside the repo, never committed):

    {
      "groq": "gsk_...",
      "mistral": "...",
      "openrouter": "sk-or-..."
    }

- Groq: free key at console.groq.com
- Mistral: console.mistral.ai (free Experiment plan; note its
  data-training default)
- OpenRouter: openrouter.ai
- Environment variables `GROQ_API_KEY` / `MISTRAL_API_KEY` /
  `OPENROUTER_API_KEY` also work.
- No keys at all? Install Ollama (ollama.com), run `ollama pull llama3.1`,
  and the app works fully offline via the fallback link.
- Providers can be disabled in-app on the 🔑 Settings page.

## Run

    ./run.sh

or:

    source .venv/bin/activate && streamlit run app/main.py

The browser opens at http://localhost:8501. First stop: create a case
profile (the wizard runs automatically), then start with Ingestion.

## Tests

    pytest -q

Covers schema, case isolation, vector scoping, erasure, ingestion,
embeddings, the confirmation queue, the LLM router, advice guardrails,
temporal statute mapping, and the dossier export.

## Data locations

- `~/litigation_data/case_state.db` — SQLite: profiles, ledgers, advice log
- `~/litigation_data/qdrant/` — case-scoped vector index
- `~/litigation_data/raw/` — uploaded documents
- `~/litigation_data/models/bge-m3-onnx/` — local embedding model
- `~/litigation_data/llm_keys.json` — LLM API keys (never commit)

## Erasure

Every case can be wiped from the Reset page: vectors only, or a full wipe
(snapshot first, then DB rows, vector points, and local artifacts),
followed by automated verification.
