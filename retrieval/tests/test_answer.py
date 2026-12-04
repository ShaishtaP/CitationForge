import json

import pytest
from fastapi.testclient import TestClient

from app.answer import clean_citations, parse_reply
from app.llm import LLMError, LLMReply, set_llm
from app.main import app

client = TestClient(app)
CONFIG = "paragraph-s20"  # short test pages: small chunks so each page is its own chunk


class FakeLLM:
    """Returns a fixed reply and remembers what it was asked."""

    provider, model = "fake", "fake-model"

    def __init__(self, reply: dict | str):
        self.reply = reply if isinstance(reply, str) else json.dumps(reply)
        self.prompts: list[str] = []

    def complete(self, system: str, user: str) -> LLMReply:
        self.prompts.append(user)
        return LLMReply(self.reply, self.model, prompt_tokens=120, completion_tokens=30)


@pytest.fixture(autouse=True)
def survival_manual(make_pdf):
    pdf = make_pdf(
        [
            ["Water must be purified before drinking. Boil water for at least one minute to kill germs."],
            ["A shelter protects you from wind, rain and cold. Build the shelter on high, dry ground."],
        ]
    )
    client.post("/ingest", files={"file": ("m.pdf", pdf)}, data={"doc_id": "survival", "size": "20"})
    yield
    set_llm(None)


def ask(question: str, **extra):
    return client.post("/answer", json={"question": question, "config_id": CONFIG, **extra})


def test_answer_with_citations_and_pages():
    llm = FakeLLM({"answer": "Boil water for at least one minute [1].", "citations": [1], "insufficient_evidence": False})
    set_llm(llm)

    body = ask("How long should I boil water?").json()

    assert body["abstained"] is False
    assert body["answer"] == "Boil water for at least one minute [1]."
    assert body["citations"][0]["n"] == 1
    assert body["citations"][0]["page_start"] == 1
    assert "Boil water" in body["citations"][0]["snippet"]
    assert body["usage"] == {"prompt_tokens": 120, "completion_tokens": 30}
    assert body["model"] == "fake-model"
    assert body["latency_ms"]["total"] >= body["latency_ms"]["llm"]
    # The LLM saw numbered passages with their pages.
    assert "[1] (pages 1-1)" in llm.prompts[0]
    assert "Question: How long should I boil water?" in llm.prompts[0]


def test_gate1_low_score_abstains_without_calling_the_llm():
    llm = FakeLLM({"answer": "should not be used [1]"})
    set_llm(llm)

    body = ask("Who won the football world cup?").json()

    assert body["abstained"] is True
    assert body["abstain_reason"] == "low_retrieval_score"
    assert "won't guess" in body["answer"]
    assert body["citations"] == []
    assert llm.prompts == []  # no tokens spent
    assert body["passages"]  # still shown, so the user can see why


def test_gate1_threshold_can_be_overridden():
    set_llm(FakeLLM({"answer": "Shelter on high ground [2].", "insufficient_evidence": False}))
    body = ask("Who won the football world cup?", min_score=-1).json()
    assert body["abstained"] is False  # threshold below every score, so gate 1 lets it through


def test_gate2_llm_says_insufficient_evidence():
    set_llm(FakeLLM({"answer": "", "citations": [], "insufficient_evidence": True}))
    body = ask("How long should I boil water for tea at altitude?").json()
    assert body["abstained"] is True
    assert body["abstain_reason"] == "insufficient_evidence"


def test_answer_citing_only_missing_passages_abstains():
    set_llm(FakeLLM({"answer": "Boil it for an hour [9].", "citations": [9], "insufficient_evidence": False}))
    body = ask("How long should I boil water?").json()
    assert body["abstained"] is True
    assert body["abstain_reason"] == "no_valid_citations"


def test_citations_list_is_used_when_text_has_no_markers():
    # Seen with Groq's gpt-oss-20b: sources only in "citations", none in the text.
    set_llm(FakeLLM({"answer": "Boil water for at least one minute.", "citations": [1, 9, 1], "insufficient_evidence": False}))
    body = ask("How long should I boil water?").json()
    assert body["abstained"] is False
    assert body["answer"] == "Boil water for at least one minute. [1]"  # [9] doesn't exist, so it's dropped
    assert [c["n"] for c in body["citations"]] == [1]


def test_no_markers_and_no_citations_list_still_abstains():
    set_llm(FakeLLM({"answer": "Boil water for at least one minute.", "citations": ["one"], "insufficient_evidence": False}))
    body = ask("How long should I boil water?").json()
    assert body["abstained"] is True
    assert body["abstain_reason"] == "no_valid_citations"


def test_no_documents_abstains(fast_offline_services):
    fast_offline_services._rows.clear()
    fast_offline_services.version += 1
    body = ask("anything").json()
    assert body["abstain_reason"] == "no_passages"


def test_missing_api_key_gives_503(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    res = ask("How long should I boil water?")
    assert res.status_code == 503
    assert "GROQ_API_KEY" in res.json()["detail"]


def test_bad_llm_output_gives_502():
    set_llm(FakeLLM("Sure! The answer is one minute."))
    res = ask("How long should I boil water?")
    assert res.status_code == 502


def test_clean_citations_drops_unknown_numbers_and_keeps_order():
    text, cited = clean_citations("First fact [2]. Second [1, 7]. Bad one [9].", 3)
    assert text == "First fact [2]. Second [1]. Bad one."
    assert cited == [2, 1]


def test_parse_reply_accepts_code_fences():
    assert parse_reply('```json\n{"answer": "x [1]"}\n```') == {"answer": "x [1]"}
    with pytest.raises(LLMError):
        parse_reply("[1, 2]")  # JSON, but not an object


def test_answer_reports_mode_and_gate1_uses_best_cosine_of_all_passages():
    set_llm(FakeLLM({"answer": "Boil water for at least one minute [1].", "citations": [1], "insufficient_evidence": False}))
    body = ask("How long should I boil water?", mode="hybrid").json()
    assert body["search_mode"] == "hybrid"
    assert body["top_score"] == max(p["score"] for p in body["passages"])
