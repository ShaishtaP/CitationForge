"""The evaluation runner, with a fake pipeline: we control every reply, so the scores are exact."""

import sys

import httpx
import pytest

import cli_eval
from app import llm as llm_module
from app.evaluation import page_found, run_questions, summarise
from app.llm import GroqLLM, LLMError, LLMRateLimited

QUESTIONS = [
    {"id": "a1", "doc": "nist", "question": "Q1?", "pages": [8], "answerable": True, "type": "list"},
    {"id": "a2", "doc": "nist", "question": "Q2?", "pages": [12], "answerable": True, "type": "fact"},
    {"id": "u1", "doc": "any", "question": "Q3?", "answerable": False, "kind": "off_topic"},
    {"id": "u2", "doc": "nasa", "question": "Q4?", "answerable": False, "kind": "near_miss"},
]


def reply(abstained, passages, reason=None, tokens=(0, 0), total=100.0, llm=0.0):
    return {
        "abstained": abstained,
        "abstain_reason": reason,
        "answer": "text [1]" if not abstained else "won't guess",
        "top_score": 0.7,
        "passages": passages,
        "citations": [] if abstained else [{"page_start": passages[0]["page_start"], "page_end": passages[0]["page_end"]}],
        "usage": {"prompt_tokens": tokens[0], "completion_tokens": tokens[1]},
        "latency_ms": {"retrieval": 5.0, "llm": llm, "total": total},
    }


def passage(doc, start, end):
    return {"doc_id": doc, "page_start": start, "page_end": end}


# a1: answered, right page found. a2: refused although answerable (and the page was missed).
# u1: refused at gate 1 (correct). u2: answered although unanswerable (a false answer).
REPLIES = {
    "Q1?": reply(False, [passage("nist", 7, 8)], tokens=(1000, 200), total=900, llm=800),
    "Q2?": reply(True, [passage("nist", 3, 4)], reason="insufficient_evidence", tokens=(900, 50), total=700, llm=600),
    "Q3?": reply(True, [passage("nasa", 50, 50)], reason="low_retrieval_score", total=10),
    "Q4?": reply(False, [passage("nasa", 90, 91)], tokens=(1100, 150), total=1200, llm=1100),
}


def fake_ask(question, **settings):
    return REPLIES[question]


def test_page_found_needs_the_right_document_and_an_overlapping_page():
    q = {"doc": "nist", "pages": [8, 9]}
    assert page_found(q, [passage("nist", 7, 8)])
    assert page_found(q, [passage("nist", 9, 11)])
    assert not page_found(q, [passage("nasa", 8, 8)])  # right page, wrong manual
    assert not page_found(q, [passage("nist", 10, 12)])


def test_run_questions_records_each_outcome():
    rows = run_questions(QUESTIONS, {"k": 5}, ask=fake_ask)
    by_id = {r["id"]: r for r in rows}
    assert by_id["a1"]["found_page"] is True and by_id["a1"]["abstained"] is False
    assert by_id["a2"]["found_page"] is False and by_id["a2"]["abstain_reason"] == "insufficient_evidence"
    assert by_id["u1"]["found_page"] is None  # recall isn't measured on unanswerable questions
    assert by_id["a1"]["cited_pages"] == [[7, 8]]
    assert by_id["u2"]["kind"] == "near_miss" and by_id["a1"]["kind"] == "list"


def test_summary_numbers():
    s = summarise(run_questions(QUESTIONS, {"k": 5}, ask=fake_ask))
    assert s["recall_at_k"] == 0.5  # a1 found, a2 missed
    assert s["abstention_accuracy"] == 0.5  # a1 and u1 right; a2 and u2 wrong
    assert s["answered_when_answerable"] == 0.5 and s["false_refusals"] == 1
    assert s["refused_when_unanswerable"] == 0.5 and s["false_answers"] == 1
    assert s["refusal_reasons"] == {"insufficient_evidence": 1, "low_retrieval_score": 1}
    assert s["latency_ms"]["median"] in (700, 900)  # the middle of 10, 700, 900, 1200
    assert s["latency_ms"]["p95"] == 1200
    assert s["tokens"] == {"prompt": 3000, "completion": 400, "per_question": 850.0}
    assert s["llm_calls"] == 3  # gate 1 stopped u1 before the LLM
    assert s["estimated_cost_usd"]["free_tier"] == 0.0


def test_example_cost_uses_the_prices_you_set(monkeypatch):
    monkeypatch.setenv("EVAL_PRICE_IN", "1")
    monkeypatch.setenv("EVAL_PRICE_OUT", "2")
    s = summarise(run_questions(QUESTIONS, {"k": 5}, ask=fake_ask))
    assert s["estimated_cost_usd"]["at_example_prices"] == pytest.approx(3000 / 1e6 * 1 + 400 / 1e6 * 2)


def test_rate_limits_are_waited_out_and_other_errors_are_recorded():
    calls, waits = [], []

    def flaky(question, **settings):
        calls.append(question)
        if question == "Q1?" and calls.count("Q1?") < 3:
            raise LLMRateLimited("slow down", retry_after=7)
        if question == "Q2?":
            raise LLMError("Groq error 500")
        return REPLIES[question]

    rows = run_questions(QUESTIONS, {"k": 5}, ask=flaky, sleep=waits.append)
    assert calls.count("Q1?") == 3 and waits == [7, 10]  # waited 7 s (asked), then 10 s (backoff)
    assert rows[0]["abstained"] is False
    assert rows[1]["error"] == "Groq error 500"
    s = summarise(rows)
    assert s["errors"] == 1 and s["questions"] == 4  # errors are left out of the scores


def test_groq_rate_limit_carries_the_wait_time(monkeypatch):
    def post(url, headers, json, timeout):
        return httpx.Response(429, headers={"retry-after": "12"}, json={})

    monkeypatch.setattr(llm_module.httpx, "post", post)
    with pytest.raises(LLMRateLimited) as err:
        GroqLLM("k", "m").complete("s", "u")
    assert err.value.retry_after == 12
    assert "in a minute" in str(err.value)


def test_a_daily_limit_says_how_long_to_wait(monkeypatch):
    monkeypatch.setattr(llm_module.httpx, "post", lambda *a, **kw: httpx.Response(429, headers={"retry-after": "666"}, json={}))
    with pytest.raises(LLMRateLimited, match="in about 12 minutes"):
        GroqLLM("k", "m").complete("s", "u")
    lines = []
    replies = iter([LLMRateLimited("limit", 666), REPLIES["Q1?"]])

    def ask(question, **settings):
        reply = next(replies)
        if isinstance(reply, Exception):
            raise reply
        return reply

    run_questions(QUESTIONS[:1], {}, ask=ask, sleep=lambda s: None, progress=lines.append)
    assert "waiting 11 min" in lines[0]


def test_cli_refuses_the_frozen_test_set(monkeypatch, capsys):
    import cli_eval

    monkeypatch.setattr(sys, "argv", ["cli_eval.py", "--split", "test"])
    assert cli_eval.main() == 2
    assert "frozen" in capsys.readouterr().out


def test_an_interrupted_run_continues_where_it_stopped():
    saved = []
    with pytest.raises(KeyboardInterrupt):  # e.g. the laptop was closed after two questions

        def interrupted(question, **settings):
            if question == "Q3?":
                raise KeyboardInterrupt
            return REPLIES[question]

        run_questions(QUESTIONS, {"k": 5}, ask=interrupted, checkpoint=lambda rows: saved.append(list(rows)))

    asked = []

    def rest(question, **settings):
        asked.append(question)
        return REPLIES[question]

    rows = run_questions(QUESTIONS, {"k": 5}, ask=rest, done=saved[-1])
    assert asked == ["Q3?", "Q4?"]
    assert [r["id"] for r in rows] == ["a1", "a2", "u1", "u2"]


def test_the_test_set_runs_only_once(monkeypatch, tmp_path, capsys):
    (tmp_path / "20261212-150000-test-hybrid-k5.json").write_text("{}")
    monkeypatch.setattr(cli_eval, "RUNS_DIR", tmp_path)
    monkeypatch.setattr(sys, "argv", ["cli_eval.py", "--split", "test", "--i-am-done-tuning"])
    assert cli_eval.main() == 2
    assert "already run" in capsys.readouterr().out
