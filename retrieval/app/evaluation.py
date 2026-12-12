"""The evaluation runner: ask every question in a set and mark the replies against the answer key.

For each question we run the real pipeline (search -> gate 1 -> LLM -> gate 2 -> gate 3)
and record what happened. Then we score:

- recall@k (answerable questions): did a passage from the right page reach the LLM?
- abstention accuracy (all questions): answered the answerable ones, refused the unanswerable ones?
  Split into "answered when it should" (coverage) and "refused when it should".
- citation support rate (gate 3): of all the citations the LLM wrote, how many point to a passage
  that really backs their sentence? Counted before unsupported ones are removed.
- latency: how long each question took (median and 95th percentile; p95 = the slow tail).
- tokens and estimated cost: Groq's free tier costs nothing, so the cost uses example prices you
  can set (EVAL_PRICE_IN / EVAL_PRICE_OUT, US dollars per million tokens) to show what it would
  cost on a paid plan.

Run it from the command line with cli_eval.py (see that file).
"""

import os
import statistics
import time
from collections import Counter
from typing import Callable

from .answer import answer_question
from .llm import LLMError, LLMRateLimited

Ask = Callable[..., dict]


def page_found(question: dict, passages: list[dict]) -> bool:
    """True if any passage comes from the question's document and covers one of its pages."""
    return any(
        p["doc_id"] == question["doc"] and p["page_start"] <= page <= p["page_end"]
        for p in passages
        for page in question["pages"]
    )


def _ask_with_retries(ask: Ask, question: str, settings: dict, sleep=time.sleep, tries: int = 5,
                      progress: Callable[[str], None] | None = None) -> dict:
    """Free tiers allow only so many requests a minute: on a rate limit, wait and try again."""
    for attempt in range(tries):
        try:
            return ask(question, **settings)
        except LLMRateLimited as err:
            if attempt == tries - 1:
                raise
            wait = max(err.retry_after, 5 * 2**attempt)  # what the provider asked, or 5, 10, 20... s
            if progress and wait > 60:  # a long silence would look like a crash
                progress(f"  waiting {wait / 60:.0f} min: probably the free daily token limit")
            sleep(wait)
    raise AssertionError("unreachable")


def run_questions(questions: list[dict], settings: dict, ask: Ask = answer_question, sleep=time.sleep,
                  progress: Callable[[str], None] | None = None, done: list[dict] | None = None,
                  checkpoint: Callable[[list[dict]], None] | None = None) -> list[dict]:
    """Ask each question with the same settings (k, mode, min_score...) and record the outcome.

    `checkpoint` receives all rows so far after each question. Passing them back as `done` later
    continues an interrupted run instead of asking everything again."""
    results = []
    finished = {row["id"]: row for row in done or []}
    for n, q in enumerate(questions, start=1):
        if q["id"] in finished:
            results.append(finished[q["id"]])
            continue
        started = time.perf_counter()
        try:
            reply = _ask_with_retries(ask, q["question"], settings, sleep, progress=progress)
            error = None
        except LLMError as err:  # an outage shouldn't throw away the whole run
            reply, error = None, str(err)
        row = {
            "id": q["id"],
            "question": q["question"],
            "doc": q["doc"],
            # The answer key, so a report can be read on its own later.
            "expected_pages": q.get("pages", []),
            "expected_facts": q.get("facts", []),
            "answerable": q["answerable"],
            "kind": q.get("type") if q["answerable"] else q.get("kind"),
            "error": error,
            "wall_ms": round((time.perf_counter() - started) * 1000, 1),
        }
        if reply:
            row.update(
                abstained=reply["abstained"],
                abstain_reason=reply["abstain_reason"],
                answer=reply["answer"],
                top_score=reply["top_score"],
                found_page=page_found(q, reply["passages"]) if q["answerable"] else None,
                passage_pages=[[p["doc_id"], p["page_start"], p["page_end"]] for p in reply["passages"]],
                support=reply.get("support"),
                model=reply.get("model"),
                cited_pages=[[c["page_start"], c["page_end"]] for c in reply["citations"]],
                prompt_tokens=reply["usage"]["prompt_tokens"],
                completion_tokens=reply["usage"]["completion_tokens"],
                latency_ms=reply["latency_ms"],
            )
        results.append(row)
        if checkpoint:
            checkpoint(results)
        if progress:
            outcome = "error" if error else ("refused" if row["abstained"] else "answered")
            progress(f"[{n}/{len(questions)}] {q['id']}: {outcome}")
    return results


def _percent(part: int, whole: int) -> float | None:
    return round(part / whole, 3) if whole else None


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return round(ordered[min(len(ordered) - 1, int(round(pct / 100 * (len(ordered) - 1))))], 1)


def summarise(results: list[dict]) -> dict:
    """Turn per-question rows into the headline numbers."""
    ok = [r for r in results if not r["error"]]
    answerable = [r for r in ok if r["answerable"]]
    unanswerable = [r for r in ok if not r["answerable"]]

    answered_right = sum(not r["abstained"] for r in answerable)  # answered an answerable question
    refused_right = sum(r["abstained"] for r in unanswerable)  # refused an unanswerable one
    totals = [r["latency_ms"]["total"] for r in ok]
    prompt = sum(r["prompt_tokens"] for r in ok)
    completion = sum(r["completion_tokens"] for r in ok)
    # Only answers gate 3 really checked count towards the support rate.
    checked = [r["support"] for r in ok if (r.get("support") or {}).get("status") == "checked"]
    citations = sum(s["citations_total"] for s in checked)
    price_in = float(os.getenv("EVAL_PRICE_IN", "0.10"))  # example paid prices, $ per million tokens
    price_out = float(os.getenv("EVAL_PRICE_OUT", "0.50"))

    return {
        "questions": len(results),
        "errors": len(results) - len(ok),
        "recall_at_k": _percent(sum(r["found_page"] for r in answerable), len(answerable)),
        "abstention_accuracy": _percent(answered_right + refused_right, len(ok)),
        "answered_when_answerable": _percent(answered_right, len(answerable)),
        "refused_when_unanswerable": _percent(refused_right, len(unanswerable)),
        "false_refusals": len(answerable) - answered_right,  # refused although the answer was there
        "false_answers": len(unanswerable) - refused_right,  # answered although it shouldn't have
        "refusal_reasons": dict(Counter(r["abstain_reason"] for r in ok if r["abstained"])),
        "citation_support_rate": _percent(sum(s["citations_supported"] for s in checked), citations),
        "citations_checked": citations,
        "claims_removed": sum(not c["supported"] for s in checked for c in s["claims"]),
        "support_check_failures": sum((r.get("support") or {}).get("status") == "failed" for r in ok),
        "latency_ms": {
            "median": _percentile(totals, 50),
            "p95": _percentile(totals, 95),
            "mean_llm": round(statistics.mean(r["latency_ms"]["llm"] for r in ok), 1) if ok else None,
        },
        "tokens": {
            "prompt": prompt,
            "completion": completion,
            "per_question": round((prompt + completion) / len(ok), 1) if ok else None,
        },
        "llm_calls": sum(1 for r in ok if r["prompt_tokens"]),
        "estimated_cost_usd": {
            "free_tier": 0.0,
            "at_example_prices": round(prompt / 1e6 * price_in + completion / 1e6 * price_out, 5),
            "example_prices_per_million": {"input": price_in, "output": price_out},
        },
    }
