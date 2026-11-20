"""The provider classes, with the network faked: we check what they send and how they read replies."""

import httpx
import pytest

from app import llm as llm_module
from app.llm import GeminiLLM, GroqLLM, LLMError, LLMNotConfigured, get_llm


class FakePost:
    def __init__(self, status: int, body: dict):
        self.status, self.body, self.calls = status, body, []

    def __call__(self, url, headers, json, timeout):
        self.calls.append({"url": url, "headers": headers, "json": json})
        return httpx.Response(self.status, json=self.body)


def test_groq_request_and_reply(monkeypatch):
    post = FakePost(200, {
        "model": "openai/gpt-oss-20b",
        "choices": [{"message": {"content": '{"answer": "hi [1]"}'}}],
        "usage": {"prompt_tokens": 50, "completion_tokens": 7},
    })
    monkeypatch.setattr(llm_module.httpx, "post", post)

    reply = GroqLLM("key123", "openai/gpt-oss-20b").complete("system text", "user text")

    sent = post.calls[0]
    assert sent["url"] == "https://api.groq.com/openai/v1/chat/completions"
    assert sent["headers"]["Authorization"] == "Bearer key123"
    assert sent["json"]["response_format"] == {"type": "json_object"}
    assert sent["json"]["messages"][0] == {"role": "system", "content": "system text"}
    assert reply.text == '{"answer": "hi [1]"}'
    assert (reply.prompt_tokens, reply.completion_tokens) == (50, 7)


def test_gemini_request_and_reply(monkeypatch):
    post = FakePost(200, {
        "candidates": [{"content": {"parts": [{"text": '{"answer": "hi [1]"}'}]}}],
        "usageMetadata": {"promptTokenCount": 40, "candidatesTokenCount": 5},
    })
    monkeypatch.setattr(llm_module.httpx, "post", post)

    reply = GeminiLLM("key456", "gemini-3.8-flash").complete("system text", "user text")

    sent = post.calls[0]
    assert sent["url"].endswith("/models/gemini-3.8-flash:generateContent")
    assert "key456" not in sent["url"]  # the key travels in a header, not the URL
    assert sent["headers"] == {"x-goog-api-key": "key456"}
    assert sent["json"]["generationConfig"]["responseMimeType"] == "application/json"
    assert reply.text == '{"answer": "hi [1]"}'
    assert (reply.prompt_tokens, reply.completion_tokens) == (40, 5)


@pytest.mark.parametrize("status, message", [(429, "rate limit"), (401, "API key"), (500, "error 500")])
def test_provider_errors_become_readable(monkeypatch, status, message):
    monkeypatch.setattr(llm_module.httpx, "post", FakePost(status, {"error": "x"}))
    with pytest.raises(LLMError, match=message):
        GroqLLM("k", "m").complete("s", "u")


def test_get_llm_picks_provider_from_env(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "g")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    llm = get_llm()
    assert isinstance(llm, GeminiLLM) and llm.model == "gemini-3.8-flash"

    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(LLMNotConfigured, match="GROQ_API_KEY"):
        get_llm()

    monkeypatch.setenv("LLM_PROVIDER", "openai")
    with pytest.raises(LLMNotConfigured, match="groq or gemini"):
        get_llm()
