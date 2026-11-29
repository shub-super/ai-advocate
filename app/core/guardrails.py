"""Phase 6b/7: citation-or-silence guardrail.

Blueprint V7 hard rule: the assistant may never show a statute, section,
article, order or rule that is not present in the retrieved sources or the
user's own case record. citations_ok() checks; strip_uncited() removes the
offending sentences so nothing uncited is displayed as law.
"""
import re

CITE_RE = re.compile(
    r"\b(section|sec\.?|u/s|article|art\.?|order|rule|clause|schedule)"
    r"\s*([0-9]{1,4}[A-Z]{0,2}(?:[-.][0-9]{1,3})?)",
    re.IGNORECASE,
)

_CANON = {"sec": "section", "u/s": "section", "art": "article"}


def _canon(word: str) -> str:
    w = word.lower().rstrip(".")
    return _CANON.get(w, w)


def extract_citations(text: str) -> list:
    """Normalized citations, e.g. 'section 125', 'article 21'."""
    return ["{} {}".format(_canon(m.group(1)), m.group(2).lower())
            for m in CITE_RE.finditer(text or "")]


def citations_ok(response_text: str, sources: list) -> dict:
    """Every citation in the response must appear in the sources."""
    blob = " ".join(sources or []).lower()
    uncited = [c for c in extract_citations(response_text) if c not in blob]
    return {"ok": not uncited, "uncited": uncited}


def strip_uncited(text: str, sources: list):
    """Returns (clean_text, removed_citations). Sentences containing an
    uncited citation are dropped entirely, per citation-or-silence."""
    check = citations_ok(text, sources)
    if check["ok"]:
        return text, []
    uncited = set(check["uncited"])
    sentences = re.split(r"(?<=[.!?])\s+", text or "")
    kept = [s for s in sentences if not (set(extract_citations(s)) & uncited)]
    return " ".join(kept), check["uncited"]
