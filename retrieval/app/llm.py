"""Talk to a free hosted LLM over plain HTTP. No SDKs: one small function per provider.

LLM_PROVIDER picks one (in .env):
- groq   (default): GROQ_API_KEY,   model GROQ_MODEL   (default openai/gpt-oss-20b)
- gemini:           GEMINI_API_KEY, model GEMINI_MODEL (default gemini-3.8-flash)

Model names change often (Groq retired its Llama 3 models in August 2026), so they're
settings, not code. Both are asked for JSON output so the answer is easy to read back.

Gate 3 uses a second model as a judge: GROQ_JUDGE_MODEL (default openai/gpt-oss-120b) or
GEMINI_JUDGE_MODEL (default: the same Gemini model). On Groq each model has its own free limits.
"""

import math
import os
from dataclasses import dataclass

import httpx

TIMEOUT_SECONDS = 60


class LLMNotConfigured(Exception):
    """No API key: the user still has to create a free account and paste the key in .env."""


class LLMError(Exception):
    """The provider answered with an error (rate limit, bad key, outage...)."""


class LLMRateLimited(LLMError):
    """Too many requests for the free tier. `retry_after` = seconds the provider asked us to wait."""

    def __init__(self, message: str, retry_after: float = 0.0):
        super().__init__(message)
        self.retry_after = retry_after


@dataclass
class LLMReply:
    text: str  # the model's reply (a JSON string, because we ask for JSON)
    model: str
    prompt_tokens: int
    completion_tokens: int


def _post(url: str, headers: dict, payload: dict, provider: str) -> dict:
    try:
        res = httpx.post(url, headers=headers, json=payload, timeout=TIMEOUT_SECONDS)
    except httpx.HTTPError as err:
        raise LLMError(f"Could not reach {provider}: {err}") from err
    if res.status_code == 429:
        try:
            wait = float(res.headers.get("retry-after", 0))
        except ValueError:
            wait = 0.0
        # Per-minute limits clear in seconds; daily ones can take many minutes. Say which it is.
        when = f"in about {math.ceil(wait / 60)} minutes" if wait > 90 else "in a minute"
        raise LLMRateLimited(f"{provider} free-tier rate limit reached. Try again {when}.", wait)
    if res.status_code in (401, 403):
        raise LLMError(f"{provider} rejected the API key. Check it in retrieval/.env.")
    if res.status_code >= 400:
        raise LLMError(f"{provider} error {res.status_code}: {res.text[:300]}")
    return res.json()


class GroqLLM:
    provider = "groq"

    def __init__(self, api_key: str, model: str):
        self.api_key, self.model = api_key, model

    def complete(self, system: str, user: str) -> LLMReply:
        # Groq speaks the same format as OpenAI's chat API.
        data = _post(
            "https://api.groq.com/openai/v1/chat/completions",
            {"Authorization": f"Bearer {self.api_key}"},
            {
                "model": self.model,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "temperature": 0,  # same question -> same answer, as far as possible
                "response_format": {"type": "json_object"},
            },
            "Groq",
        )
        usage = data.get("usage", {})
        return LLMReply(
            text=data["choices"][0]["message"]["content"],
            model=data.get("model", self.model),
            prompt_tokens=usage.get("prompt_tokens", 0),
            completion_tokens=usage.get("completion_tokens", 0),
        )


class GeminiLLM:
    provider = "gemini"

    def __init__(self, api_key: str, model: str):
        self.api_key, self.model = api_key, model

    def complete(self, system: str, user: str) -> LLMReply:
        data = _post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
            # The key goes in a header, not the URL, so it never shows up in logs.
            {"x-goog-api-key": self.api_key},
            {
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
            },
            "Gemini",
        )
        try:
            text = data["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError) as err:
            raise LLMError(f"Gemini returned no answer: {str(data)[:300]}") from err
        usage = data.get("usageMetadata", {})
        return LLMReply(
            text=text,
            model=self.model,
            prompt_tokens=usage.get("promptTokenCount", 0),
            completion_tokens=usage.get("candidatesTokenCount", 0),
        )


_override = None
_judge_override = None


def get_judge():
    """The model that checks citations (gate 3). None in tests that use a fake LLM but no judge."""
    if _override is not None:
        return _judge_override
    llm = get_llm()
    if isinstance(llm, GroqLLM):
        return GroqLLM(llm.api_key, os.getenv("GROQ_JUDGE_MODEL") or "openai/gpt-oss-120b")
    return GeminiLLM(llm.api_key, os.getenv("GEMINI_JUDGE_MODEL") or llm.model)


def get_llm():
    """The LLM chosen in .env. Raises LLMNotConfigured if its API key is missing."""
    if _override is not None:
        return _override
    provider = os.getenv("LLM_PROVIDER", "groq").lower()
    if provider == "gemini":
        key = os.getenv("GEMINI_API_KEY")
        if not key:
            raise LLMNotConfigured("GEMINI_API_KEY is not set in retrieval/.env.")
        return GeminiLLM(key, os.getenv("GEMINI_MODEL", "gemini-3.8-flash"))
    if provider == "groq":
        key = os.getenv("GROQ_API_KEY")
        if not key:
            raise LLMNotConfigured("GROQ_API_KEY is not set in retrieval/.env (free key: console.groq.com).")
        return GroqLLM(key, os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"))
    raise LLMNotConfigured(f"LLM_PROVIDER must be groq or gemini, not '{provider}'.")


def set_llm(llm, judge=None) -> None:
    """Use a fake LLM, and optionally a fake judge (tests). None goes back to .env."""
    global _override, _judge_override
    _override, _judge_override = llm, judge


def llm_status() -> str:
    try:
        llm = get_llm()
        return f"{llm.provider} ({llm.model})"
    except LLMNotConfigured:
        return "not configured"
