"""Checks the evaluation answer key. The shape checks always run; the "is each fact really on
that page" check needs the manuals, which aren't in git, so it's skipped where they're missing."""

import pytest

from app.parsing import parse_pdf
from app.questions import DOC_FILES, EVAL_DIR, MANUALS_DIR, load_questions, missing_facts, normalise, problems

ANSWERABLE = load_questions(EVAL_DIR / "questions_answerable.jsonl")


def test_answerable_set_is_well_formed():
    assert problems(ANSWERABLE) == []
    assert len(ANSWERABLE) >= 50
    assert {q["doc"] for q in ANSWERABLE} == set(DOC_FILES)  # both manuals are covered


def test_problems_spots_mistakes():
    bad = [
        {"id": "x", "doc": "nist", "question": "Ok?", "pages": [3], "facts": ["a"], "type": "fact"},
        {"id": "x", "doc": "moon", "question": "No mark", "pages": [0], "facts": [], "type": "poem"},
    ]
    found = problems(bad)
    assert len(found) == 6  # duplicate id, doc, '?', pages, facts, type
    assert any("duplicate" in p for p in found)


def test_missing_facts_ignores_case_quotes_and_line_breaks():
    q = {"pages": [2], "facts": ["the organization's  Risk", "not there"]}
    assert missing_facts(q, {2: "The organization’s\nrisk"}) == ["not there"]
    assert normalise("A \n B") == "a b"


def _page_texts(doc: str) -> dict[int, str]:
    parsed = parse_pdf((MANUALS_DIR / DOC_FILES[doc]).read_bytes())
    ends = parsed.page_starts[1:] + [len(parsed.text)]
    return {n: parsed.text[a:b] for n, (a, b) in enumerate(zip(parsed.page_starts, ends), start=1)}


@pytest.mark.parametrize("doc", sorted(DOC_FILES))
def test_every_fact_is_on_its_pages(doc):
    if not (MANUALS_DIR / DOC_FILES[doc]).exists():
        pytest.skip(f"{DOC_FILES[doc]} is not downloaded (manuals are git-ignored)")
    pages = _page_texts(doc)
    wrong = {q["id"]: missing_facts(q, pages) for q in ANSWERABLE if q["doc"] == doc}
    assert {k: v for k, v in wrong.items() if v} == {}
