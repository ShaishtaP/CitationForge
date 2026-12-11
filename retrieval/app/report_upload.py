"""Send an evaluation report to Express, which saves it in MongoDB for the evaluation screen.

Python could write to MongoDB itself, but then two programs would decide how a run is stored.
Express owns the app's records (documents, chats, runs); Python only sends them.
"""

import os
from datetime import datetime, timezone

import httpx

from .questions import all_questions


class UploadError(Exception):
    """The report couldn't be saved. The file in eval/runs is still there, so it can be retried."""


def to_payload(report: dict, run_id: str) -> dict:
    """A report file, plus an id, a proper date, and the question texts older reports didn't have."""
    key = {q["id"]: q for q in all_questions()}
    rows = []
    for row in report["results"]:
        q = key.get(row["id"], {})
        extra = {"question": q.get("question"), "expected_pages": q.get("pages", []), "expected_facts": q.get("facts", [])}
        rows.append({**extra, **row})
    started = datetime.strptime(report["started_at"], "%Y%m%d-%H%M%S").replace(tzinfo=timezone.utc)
    judges = [(r.get("support") or {}).get("model") for r in rows]
    return {
        **report,
        "run_id": run_id,
        "started_at": started.isoformat(),
        "answer_model": next((r["model"] for r in rows if r.get("model")), None),
        "judge_model": next((j for j in judges if j), None),
        "results": rows,
    }


def upload(report: dict, run_id: str) -> None:
    url = os.getenv("SERVER_URL", "http://localhost:5000").rstrip("/") + "/api/evaluations"
    key = os.getenv("RETRIEVAL_API_KEY")
    try:
        res = httpx.post(url, json=to_payload(report, run_id), headers={"X-API-Key": key} if key else {}, timeout=90)
    except httpx.HTTPError as err:
        raise UploadError(f"Could not reach Express at {url}. Is the server running? ({err})") from err
    if res.status_code != 201:
        raise UploadError(f"Express answered {res.status_code}: {res.text[:200]}")
