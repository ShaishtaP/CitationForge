"""The evaluation question set: questions with a known answer key.

Each line of eval/questions_*.jsonl is one question:
  {"id": "nist-01", "doc": "nist", "question": "...", "pages": [8],
   "facts": ["GOVERN", ...], "type": "list"}

- pages: the PDF page(s) (1 = first page of the file) that contain the answer. Search counts
  as a hit when a returned chunk overlaps one of these pages (recall@k, Day 18).
- facts: short phrases copied word for word from those pages. A test checks every fact really
  appears there, so the answer key can't silently drift from the manuals.
"""

import json
import re
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent.parent / "eval"
MANUALS_DIR = Path(__file__).resolve().parent.parent / "data" / "manuals"

# Short names used in the question files -> the PDF they refer to.
DOC_FILES = {
    "nist": "nist_cybersecurity_framework_2.0.pdf",
    "nasa": "nasa_systems_engineering_handbook.pdf",
}
TYPES = {"fact", "definition", "list", "purpose", "comparison", "reasoning"}


def load_questions(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def normalise(text: str) -> str:
    """Lowercase, straight quotes, single spaces: so a fact matches however the PDF laid it out."""
    text = text.replace("’", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", text).strip().lower()


def problems(questions: list[dict]) -> list[str]:
    """Shape checks that don't need the PDFs. Returns a list of readable problems (empty = fine)."""
    found, seen = [], set()
    for q in questions:
        qid = q.get("id", "?")
        if qid in seen:
            found.append(f"{qid}: duplicate id")
        seen.add(qid)
        if q.get("doc") not in DOC_FILES:
            found.append(f"{qid}: unknown doc {q.get('doc')!r}")
        if not str(q.get("question", "")).strip().endswith("?"):
            found.append(f"{qid}: question should end with '?'")
        pages = q.get("pages")
        if not pages or not all(isinstance(p, int) and p >= 1 for p in pages):
            found.append(f"{qid}: pages must be a non-empty list of page numbers")
        if not q.get("facts") or not all(isinstance(f, str) and f.strip() for f in q["facts"]):
            found.append(f"{qid}: needs at least one fact")
        if q.get("type") not in TYPES:
            found.append(f"{qid}: type must be one of {sorted(TYPES)}")
    return found


def missing_facts(question: dict, page_texts: dict[int, str]) -> list[str]:
    """Facts that don't appear on the question's pages. page_texts maps page number -> text."""
    text = normalise(" ".join(page_texts.get(p, "") for p in question["pages"]))
    return [f for f in question["facts"] if normalise(f) not in text]
