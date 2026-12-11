"""Gate 3: splitting answers into claims, reading the judge, and what happens to the answer."""

import json

import pytest
from fastapi.testclient import TestClient
from test_answer import CONFIG, FakeLLM, survival_manual  # noqa: F401 (a fixture: pytest uses it by name)

from app.evaluation import run_questions, summarise
from app.llm import GroqLLM, LLMError, LLMRateLimited, get_judge, set_llm
from app.main import app
from app.support import build_judge_prompt, count_citations, keep_supported, read_verdicts, split_claims

client = TestClient(app)
QUESTION = "How long should I boil water?"


def verdict(id, supported, passages, reason="because"):
    return {"id": id, "supported": supported, "supporting_passages": passages, "reason": reason}


def ask_with(answer: str, claims, **extra) -> dict:
    set_llm(FakeLLM({"answer": answer, "insufficient_evidence": False}), judge=FakeLLM({"claims": claims}))
    return client.post("/answer", json={"question": QUESTION, "config_id": CONFIG, **extra}).json()


@pytest.mark.parametrize(
    "answer, expected",
    [
        ("Boil it [1]. Build high [2].", [("Boil it [1].", [1]), (" Build high [2].", [2])]),
        ("Boil it. [1] Build high. [2][3]", [("Boil it. [1]", [1]), (" Build high. [2][3]", [2, 3])]),
        # Sentences without their own citation share the next one; at the very end, the last one.
        ("First. Second [1]. Third.", [("First.", [1]), (" Second [1].", [1]), (" Third.", [1])]),
        # Not every dot ends a sentence.
        ("Uses methods, e.g. NASA ones [1].", [("Uses methods, e.g. NASA ones [1].", [1])]),
        ("See NPR 7123.1 Rev. C [1].", [("See NPR 7123.1 Rev. C [1].", [1])]),
        ("Steps:\n1. Boil\n2. Cool [2]", [("Steps:\n1. Boil", [2]), ("\n2. Cool [2]", [2])]),
    ],
)
def test_split_claims(answer, expected):
    claims = split_claims(answer)
    assert [(c["text"], c["citations"]) for c in claims] == expected
    assert "".join(c["text"] for c in claims) == answer  # nothing is lost


def test_one_bad_sentence_does_not_remove_the_others():
    # Seen on question nist-13: all the citations came after the last sentence.
    claims = split_claims("True one. False one. True two. [1][3]")
    reply = {"claims": [verdict(1, True, [1]), verdict(2, False, []), verdict(3, True, [3])]}
    checked = read_verdicts(json.dumps(reply), claims)
    assert keep_supported(claims, checked) == "True one. [1] True two. [3]"
    assert count_citations(checked) == (2, 2)  # [1] and [3] each back a sentence, and count once


def test_judge_sees_only_cited_passages():
    passages = [{"text": "alpha"}, {"text": "beta"}, {"text": "gamma"}]
    prompt = build_judge_prompt(split_claims("A is here [1]. G is here [3]."), passages)
    assert "alpha" in prompt and "gamma" in prompt and "beta" not in prompt
    assert "Claim 2 (cites 3): G is here" in prompt


def test_unsupported_claim_and_citation_are_removed():
    claims = split_claims("One [1][2]. Two [2].")
    checked = read_verdicts(json.dumps({"claims": [verdict(1, True, [1]), verdict(2, False, [])]}), claims)
    assert keep_supported(claims, checked) == "One [1]."


@pytest.mark.parametrize("reply", ["not json", "[]", '{"claims": []}', '{"claims": [{"id": 1, "supported": "yes"}]}'])
def test_unclear_verdicts_are_errors_not_passes(reply):
    with pytest.raises(LLMError):
        read_verdicts(reply, split_claims("One [1]."))


def test_judge_cannot_add_a_citation_the_answer_did_not_make():
    checked = read_verdicts(json.dumps({"claims": [verdict(1, True, [2])]}), split_claims("One [1]."))
    assert checked[0]["supporting"] == [] and checked[0]["supported"] is False


def test_supported_answer_passes_and_counts_both_models_tokens():
    body = ask_with("Boil water for at least one minute [1].", [verdict(1, True, [1])])
    assert body["abstained"] is False and body["support"]["status"] == "checked"
    assert body["support"]["citations_supported"] == body["support"]["citations_total"] == 1
    assert body["usage"] == {"prompt_tokens": 240, "completion_tokens": 60}


def test_unsupported_sentence_is_dropped_from_the_answer():
    body = ask_with("Boil water for one minute [1]. Add salt [2].", [verdict(1, True, [1]), verdict(2, False, [])])
    assert body["answer"] == "Boil water for one minute [1]."
    assert [c["n"] for c in body["citations"]] == [1]
    assert body["support"]["claims"][1]["supported"] is False  # still reported, so the UI can say so


def test_half_supported_claim_does_not_count_towards_the_rate():
    body = ask_with("Boil water for one minute [1]. Add salt and boil [1].", [verdict(1, True, [1]), verdict(2, False, [1])])
    assert body["support"]["citations_total"] == 2
    assert body["support"]["citations_supported"] == 1


def test_nothing_supported_abstains():
    body = ask_with("Boil water for an hour [1].", [verdict(1, False, [])])
    assert body["abstained"] is True and body["abstain_reason"] == "unsupported_citations"
    assert body["citations"] == []
    assert body["support"]["claims"][0]["reason"] == "because"


def test_busy_judge_keeps_the_answer_but_says_unchecked():
    class Busy(FakeLLM):
        def complete(self, system, user):
            raise LLMRateLimited("slow down", 5)

    set_llm(FakeLLM({"answer": "Boil water [1]."}), judge=Busy({}))
    body = client.post("/answer", json={"question": QUESTION, "config_id": CONFIG}).json()
    assert body["abstained"] is False and body["support"]["status"] == "failed"


def test_gate3_can_be_switched_off(monkeypatch):
    assert ask_with("Boil it for an hour [1].", [verdict(1, False, [])], check_support=False)["support"]["status"] == "off"
    monkeypatch.setenv("SUPPORT_CHECK", "off")
    assert ask_with("Boil it for an hour [1].", [verdict(1, False, [])])["abstained"] is False


def test_judge_is_a_different_model_by_default(monkeypatch):
    for name in ("GROQ_MODEL", "GROQ_JUDGE_MODEL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "k")
    set_llm(None)
    judge = get_judge()
    assert isinstance(judge, GroqLLM) and judge.model == "openai/gpt-oss-120b"


def test_support_rate_counts_only_checked_answers():
    def reply(support):
        return {"abstained": False, "abstain_reason": None, "answer": "x [1]", "top_score": 0.7, "passages": [],
                "citations": [], "support": support, "usage": {"prompt_tokens": 1, "completion_tokens": 1},
                "latency_ms": {"llm": 1.0, "total": 2.0}}

    checked = {"status": "checked", "citations_total": 4, "citations_supported": 3,
               "claims": [{"supported": True}, {"supported": False}]}
    replies = iter([reply(checked), reply({"status": "failed"}), reply({"status": "off"})])
    questions = [{"id": str(i), "doc": "nist", "question": "q", "pages": [1], "answerable": True} for i in range(3)]
    s = summarise(run_questions(questions, {}, ask=lambda q, **kw: next(replies)))
    assert s["citation_support_rate"] == 0.75 and s["citations_checked"] == 4
    assert s["claims_removed"] == 1 and s["support_check_failures"] == 1
