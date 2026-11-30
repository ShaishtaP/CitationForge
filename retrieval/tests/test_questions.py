"""Checks the evaluation answer key. The shape checks always run; the "is each fact really on
that page" check needs the manuals, which aren't in git, so it's skipped where they're missing."""

import json

import pytest

from app.parsing import parse_pdf
from app.questions import (
    DOC_FILES,
    EVAL_DIR,
    KINDS,
    MANUALS_DIR,
    all_questions,
    fingerprint,
    load_questions,
    load_split,
    make_split,
    missing_facts,
    normalise,
    present_terms,
    problems,
    unanswerable_problems,
)

ANSWERABLE = load_questions(EVAL_DIR / "questions_answerable.jsonl")
UNANSWERABLE = load_questions(EVAL_DIR / "questions_unanswerable.jsonl")

# The frozen test set's fingerprint (Day 16). If this test fails, a test question was edited,
# added or removed. Don't just update the number: the test set must stay the same so the final
# results (Day 24) are honest. Fix questions in the dev set instead.
FROZEN_TEST_FINGERPRINT = "e20c7b8be3014c86"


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


# ---- Day 16: unanswerable questions, dev/test split, frozen test set ----

def test_unanswerable_set_is_well_formed():
    assert unanswerable_problems(UNANSWERABLE) == []
    assert len(UNANSWERABLE) >= 25
    assert {q["kind"] for q in UNANSWERABLE} == KINDS
    assert not {q["id"] for q in UNANSWERABLE} & {q["id"] for q in ANSWERABLE}  # ids unique overall


def test_absent_terms_really_are_absent_from_both_manuals():
    paths = [MANUALS_DIR / f for f in DOC_FILES.values()]
    if not all(p.exists() for p in paths):
        pytest.skip("manuals are not downloaded (they're git-ignored)")
    texts = [parse_pdf(p.read_bytes()).text for p in paths]
    found = {q["id"]: present_terms(q, texts) for q in UNANSWERABLE}
    assert {k: v for k, v in found.items() if v} == {}


def test_present_terms_finds_words_in_the_text():
    q = {"absent": ["HIPAA", "zero trust"]}
    assert present_terms(q, ["We follow Zero\nTrust."]) == ["zero trust"]
    # Whole words only: "phase g" is not in "phase gate", but "c++" is found next to punctuation.
    assert present_terms({"absent": ["phase g", "c++"]}, ["A phase gate review.", "Written in C++."]) == ["c++"]


def test_split_covers_every_question_exactly_once():
    split = json.loads((EVAL_DIR / "split.json").read_text(encoding="utf-8"))
    dev, test = set(split["dev"]), set(split["test"])
    assert not dev & test
    assert dev | test == {q["id"] for q in all_questions()}
    assert abs(len(dev) - len(test)) <= 2  # roughly half and half


def test_split_file_matches_the_seeded_split():
    # split.json is generated, not hand-edited: the same seed always gives the same halves.
    split = json.loads((EVAL_DIR / "split.json").read_text(encoding="utf-8"))
    assert make_split(ANSWERABLE, UNANSWERABLE, seed=split["seed"]) == {"dev": split["dev"], "test": split["test"]}


def test_both_halves_get_a_fair_mix():
    for name in ("dev", "test"):
        qs = load_split(name)
        assert {q["doc"] for q in qs if q["answerable"]} == set(DOC_FILES)
        unanswerable = [q for q in qs if not q["answerable"]]
        assert 0.25 <= len(unanswerable) / len(qs) <= 0.45
        assert {q["kind"] for q in unanswerable} == KINDS


def test_frozen_test_set_has_not_changed():
    assert fingerprint(load_split("test")) == FROZEN_TEST_FINGERPRINT
