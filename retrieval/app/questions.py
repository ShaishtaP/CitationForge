"""The evaluation question set: questions with a known answer key.

Each line of eval/questions_*.jsonl is one question:
  {"id": "nist-01", "doc": "nist", "question": "...", "pages": [8],
   "facts": ["GOVERN", ...], "type": "list"}

- pages: the PDF page(s) (1 = first page of the file) that contain the answer. Search counts
  as a hit when a returned chunk overlaps one of these pages (recall@k, Day 18).
- facts: short phrases copied word for word from those pages. A test checks every fact really
  appears there, so the answer key can't silently drift from the manuals.

eval/questions_unanswerable.jsonl holds questions the manuals do NOT answer (the right reply is to
abstain):
  {"id": "u-01", "doc": "nist", "question": "...", "absent": ["hipaa"], "kind": "near_miss"}
- absent: words an answer would need that appear nowhere in either manual (a test checks this).
- kind: near_miss (sounds on-topic), false_premise (assumes something untrue), off_topic.

eval/split.json says which questions are "dev" (free to look at while tuning) and which are
"test" (run once at the very end, Day 24). Keeping them apart stops us from tuning the system
to the exact questions we report, which would make the final numbers look better than they are.
"""

import hashlib
import json
import random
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
KINDS = {"near_miss", "false_premise", "off_topic"}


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


def unanswerable_problems(questions: list[dict]) -> list[str]:
    """Shape checks for the unanswerable set."""
    found, seen = [], set()
    for q in questions:
        qid = q.get("id", "?")
        if qid in seen:
            found.append(f"{qid}: duplicate id")
        seen.add(qid)
        if q.get("doc") not in {*DOC_FILES, "any"}:
            found.append(f"{qid}: unknown doc {q.get('doc')!r}")
        if not str(q.get("question", "")).strip().endswith("?"):
            found.append(f"{qid}: question should end with '?'")
        if not q.get("absent") or not all(isinstance(t, str) and t.strip() for t in q["absent"]):
            found.append(f"{qid}: needs at least one absent term")
        if q.get("kind") not in KINDS:
            found.append(f"{qid}: kind must be one of {sorted(KINDS)}")
    return found


def present_terms(question: dict, full_texts: list[str]) -> list[str]:
    """Absent terms that DO appear in one of the manuals (so the question may be answerable)."""
    text = " ".join(normalise(t) for t in full_texts)

    def whole_words(term: str) -> re.Pattern:
        # Whole words only, so "phase g" doesn't match "phase gate". (Not \b: it fails on "c++".)
        return re.compile(rf"(?<![a-z0-9]){re.escape(normalise(term))}(?![a-z0-9])")

    return [t for t in question["absent"] if whole_words(t).search(text)]


# ---- dev / test split -------------------------------------------------------------------

def make_split(answerable: list[dict], unanswerable: list[dict], seed: int = 16) -> dict:
    """Half the questions to dev, half to test, balanced so both halves get a similar mix of
    documents, question types and unanswerable kinds. Same seed -> same split, every time."""
    groups: dict[tuple, list[str]] = {}
    for q in answerable:
        groups.setdefault(("answerable", q["doc"], q["type"]), []).append(q["id"])
    for q in unanswerable:
        groups.setdefault(("unanswerable", q["kind"], q["doc"]), []).append(q["id"])

    rng = random.Random(seed)
    split, turn = {"dev": [], "test": []}, 0
    for key in sorted(groups):
        ids = sorted(groups[key])
        rng.shuffle(ids)
        for qid in ids:  # alternate across groups too, so odd-sized groups don't all favour dev
            split["dev" if turn % 2 == 0 else "test"].append(qid)
            turn += 1
    return {name: sorted(ids) for name, ids in split.items()}


def all_questions() -> list[dict]:
    """Both sets together, each marked answerable True/False."""
    answerable = [{**q, "answerable": True} for q in load_questions(EVAL_DIR / "questions_answerable.jsonl")]
    unanswerable = [{**q, "answerable": False} for q in load_questions(EVAL_DIR / "questions_unanswerable.jsonl")]
    return answerable + unanswerable


def load_split(name: str) -> list[dict]:
    """The questions in "dev" or "test", in a stable order."""
    with open(EVAL_DIR / "split.json", encoding="utf-8") as f:
        ids = set(json.load(f)[name])
    return [q for q in all_questions() if q["id"] in ids]


def fingerprint(questions: list[dict]) -> str:
    """A short hash of the questions' exact content. Changing any test question changes it,
    which is how a test can tell the frozen test set was edited."""
    canonical = json.dumps(sorted(questions, key=lambda q: q["id"]), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]
