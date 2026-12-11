"""Answer a question from the documents, with [n] citations, or abstain (refuse) when the
documents don't support an answer.

Steps:
1. Search: find the best k chunks.
2. Gate 1: if even the best chunk scores below `min_score`, abstain without asking the LLM
   (saves free-tier tokens on questions the documents clearly don't cover).
3. Ask the LLM with the chunks numbered [1]..[k]; it must answer only from them, in JSON.
4. Gate 2: if the LLM says the passages are not enough, abstain.
5. Keep only citations that point to a real passage; with none left, abstain.
6. Gate 3: a second model checks that each citation supports its sentence. Unsupported
   sentences are removed; with nothing left, abstain. (See support.py.)
"""

import json
import os
import re
import time

from .embeddings import get_embedder
from .llm import LLMError, get_judge, get_llm
from .search import DEFAULT_CONFIG, default_mode, search
from .support import check_support as run_support_check
from .support import support_check_default

SYSTEM_PROMPT = """You answer questions about documents using ONLY the numbered passages you are given.

Rules:
- Use only facts stated in the passages. Never use outside knowledge, even if you know the answer.
- After every sentence, cite the passage(s) it comes from, like [2] or [1][3].
- If the passages do not contain enough information to answer, do not guess: set
  "insufficient_evidence" to true and leave "answer" empty.
- Be concise: at most 5 sentences.

Reply with JSON only, in exactly this shape:
{"answer": "text with [n] citations", "citations": [1, 2], "insufficient_evidence": false}"""

# What the user sees for each reason we abstain.
ABSTAIN_MESSAGES = {
    "no_passages": "There are no documents to search yet. Upload a PDF first.",
    "low_retrieval_score": "I couldn't find anything in the documents about this, so I won't guess.",
    "insufficient_evidence": "The closest passages don't contain enough to answer this, so I won't guess.",
    "no_valid_citations": "I couldn't back an answer with the documents, so I won't guess.",
    "unsupported_citations": "I drafted an answer, but the cited pages didn't back it up, so I won't guess.",
}

_CITATION = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")  # [2], [1, 3]


def min_score_default() -> float:
    """ABSTAIN_MIN_SCORE from .env, or a sensible value for the embedder in use."""
    value = os.getenv("ABSTAIN_MIN_SCORE")
    return float(value) if value else get_embedder().default_min_score


def build_prompt(question: str, hits: list[dict]) -> str:
    passages = "\n\n".join(
        f"[{n}] (pages {h['page_start']}-{h['page_end']})\n{h['text']}" for n, h in enumerate(hits, start=1)
    )
    return f"Passages:\n\n{passages}\n\nQuestion: {question}"


def parse_reply(text: str) -> dict:
    """Read the LLM's JSON. Some models wrap it in ```json fences, so strip those first."""
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as err:
        raise LLMError(f"The LLM did not reply with valid JSON: {text[:200]}") from err
    if not isinstance(data, dict):
        raise LLMError(f"The LLM reply is not a JSON object: {text[:200]}")
    return data


def clean_citations(answer: str, passage_count: int) -> tuple[str, list[int]]:
    """Remove citations to passages that don't exist (e.g. [7] when there were 5).
    Returns the cleaned answer and the passage numbers it really cites, in order."""
    cited: list[int] = []

    def keep_valid(match: re.Match) -> str:
        numbers = [int(n) for n in re.split(r"\s*,\s*", match.group(1))]
        valid = [n for n in numbers if 1 <= n <= passage_count]
        cited.extend(n for n in valid if n not in cited)
        return "".join(f"[{n}]" for n in valid)

    cleaned = _CITATION.sub(keep_valid, answer)
    cleaned = re.sub(r"[ \t]+([.,;:])", r"\1", cleaned).strip()  # tidy "text [9]." -> "text."
    return cleaned, cited


def _as_numbers(value) -> list[int]:
    """The LLM's "citations" list as whole numbers; anything else (text, junk) is ignored."""
    if not isinstance(value, list):
        return []
    return [n for n in value if isinstance(n, int) and not isinstance(n, bool)]


def _numbered(hits: list[dict]) -> list[dict]:
    return [{"n": n, **h} for n, h in enumerate(hits, start=1)]


def answer_question(
    question: str,
    k: int = 5,
    doc_ids: list[str] | None = None,
    config: str = DEFAULT_CONFIG,
    min_score: float | None = None,
    mode: str | None = None,
    check_support: bool | None = None,
) -> dict:
    started = time.perf_counter()
    min_score = min_score_default() if min_score is None else min_score
    mode = mode or default_mode()
    check_support = support_check_default() if check_support is None else check_support
    hits = search(question, k, config, doc_ids, mode)
    retrieval_ms = (time.perf_counter() - started) * 1000
    # The best meaning match among the passages. In bm25/hybrid mode the first passage isn't
    # necessarily the closest in meaning, so take the highest cosine score of all of them.
    top_score = max(h["score"] for h in hits) if hits else None

    result = {
        "question": question,
        "answer": "",
        "abstained": False,
        "abstain_reason": None,
        "citations": [],
        "passages": _numbered(hits),  # everything the LLM saw, for the "why" panel
        "top_score": top_score,
        "min_score": min_score,
        "embedding_model": get_embedder().name,
        "search_mode": mode,
        "model": None,
        # What gate 3 found. status: off, not_needed (refused before gate 3), checked, or failed
        # (the judge was unreachable: the answer is shown, marked as unchecked).
        "support": {"status": "not_needed" if check_support else "off", "claims": [], "model": None,
                    "citations_total": 0, "citations_supported": 0},
        "usage": {"prompt_tokens": 0, "completion_tokens": 0},  # both models together
        "latency_ms": {"retrieval": round(retrieval_ms, 1), "llm": 0.0, "support": 0.0, "total": 0.0},
    }

    def finish(abstain_reason: str | None = None) -> dict:
        if abstain_reason:
            result.update(abstained=True, abstain_reason=abstain_reason, answer=ABSTAIN_MESSAGES[abstain_reason])
            result["citations"] = []
        result["latency_ms"]["total"] = round((time.perf_counter() - started) * 1000, 1)
        return result

    # Gate 1: nothing relevant enough was found.
    if not hits:
        return finish("no_passages")
    if top_score < min_score:
        return finish("low_retrieval_score")

    llm = get_llm()  # raises LLMNotConfigured if there's no API key
    llm_started = time.perf_counter()
    reply = llm.complete(SYSTEM_PROMPT, build_prompt(question, hits))
    result["latency_ms"]["llm"] = round((time.perf_counter() - llm_started) * 1000, 1)
    result["model"] = reply.model
    result["usage"] = {"prompt_tokens": reply.prompt_tokens, "completion_tokens": reply.completion_tokens}

    data = parse_reply(reply.text)

    # Gate 2: the LLM itself says the passages are not enough.
    if data.get("insufficient_evidence") or not str(data.get("answer", "")).strip():
        return finish("insufficient_evidence")

    answer, cited = clean_citations(str(data["answer"]), len(hits))
    if not cited:
        # Some models (e.g. gpt-oss-20b) list sources only in "citations" and leave the [n] markers
        # out of the text. Use that list then, keeping only numbers that point to real passages.
        cited = list(dict.fromkeys(n for n in _as_numbers(data.get("citations")) if 1 <= n <= len(hits)))
        if cited:
            answer = answer.rstrip() + " " + "".join(f"[{n}]" for n in cited)
    if not cited:
        return finish("no_valid_citations")

    # Gate 3: do the cited passages really say this?
    judge = get_judge() if check_support else None
    if judge:
        support_started = time.perf_counter()
        try:
            checked = run_support_check(answer, hits, judge)
        except LLMError as err:
            # A busy judge shouldn't lose a good answer, but the user is told it's unchecked.
            result["support"].update(status="failed", error=str(err))
        else:
            answer = checked.pop("answer")
            for key, tokens in checked.pop("usage").items():
                result["usage"][key] += tokens
            result["support"].update(status="checked", **checked)
            _, cited = clean_citations(answer, len(hits))
        result["latency_ms"]["support"] = round((time.perf_counter() - support_started) * 1000, 1)
        if not cited:
            return finish("unsupported_citations")

    result["answer"] = answer
    result["citations"] = [
        {
            "n": n,
            "doc_id": hits[n - 1]["doc_id"],
            "page_start": hits[n - 1]["page_start"],
            "page_end": hits[n - 1]["page_end"],
            "score": hits[n - 1]["score"],
            "snippet": hits[n - 1]["text"][:300],
        }
        for n in cited
    ]
    return finish()
