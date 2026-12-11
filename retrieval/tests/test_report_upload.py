"""Sending evaluation reports to Express, without a real server."""

import json
import sys

import httpx
import pytest

import cli_eval
from app import report_upload
from app.report_upload import UploadError, to_payload, upload

REPORT = {
    "split": "dev",
    "settings": {"k": 5, "mode": "vector", "min_score": 0.6},
    "started_at": "20261204-104600",
    "summary": {"recall_at_k": 0.83},
    "results": [{"id": "nist-01", "answer": "x [1]", "support": {"model": "judge"}, "model": "writer"}],
}


def test_payload_has_an_id_a_real_date_and_the_question_text():
    body = to_payload(REPORT, "run-1")
    assert body["run_id"] == "run-1" and body["started_at"] == "2026-12-04T10:46:00+00:00"
    assert body["answer_model"] == "writer" and body["judge_model"] == "judge"
    row = body["results"][0]
    assert row["question"] and row["expected_pages"] and row["answer"] == "x [1]"  # filled in from the answer key


def fake_post(status, sent):
    def post(url, json, headers, timeout):
        sent.append((url, json, headers))
        return httpx.Response(status, json={"error": "no"})

    return post


def test_upload_sends_the_secret(monkeypatch):
    sent = []
    monkeypatch.setattr(report_upload.httpx, "post", fake_post(201, sent))
    monkeypatch.setenv("SERVER_URL", "https://example.test/")
    monkeypatch.setenv("RETRIEVAL_API_KEY", "s3cret")
    upload(REPORT, "run-1")
    assert sent[0][0] == "https://example.test/api/evaluations" and sent[0][2] == {"X-API-Key": "s3cret"}


def test_upload_problems_are_readable(monkeypatch):
    monkeypatch.setattr(report_upload.httpx, "post", fake_post(401, []))
    with pytest.raises(UploadError, match="401"):
        upload(REPORT, "run-1")


def test_cli_uploads_existing_files_and_uses_the_file_name_as_id(monkeypatch, tmp_path):
    (tmp_path / "run-a.json").write_text(json.dumps(REPORT), encoding="utf-8")
    (tmp_path / "run-b.json").write_text(json.dumps(REPORT), encoding="utf-8")
    ids = []
    monkeypatch.setattr(cli_eval, "upload", lambda report, run_id: ids.append(run_id))
    monkeypatch.setattr(sys, "argv", ["cli_eval.py", "--upload", str(tmp_path / "*.json")])
    assert cli_eval.main() == 0 and ids == ["run-a", "run-b"]
