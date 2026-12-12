import pymupdf
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_ingest_pdf(three_page_pdf):
    res = client.post(
        "/ingest",
        files={"file": ("survival.pdf", three_page_pdf, "application/pdf")},
        data={"strategy": "fixed", "size": "50", "overlap": "5", "save": "false"},
    )
    body = res.json()

    assert res.status_code == 200, body
    assert body["page_count"] == 3
    assert body["empty_pages"] == [2]
    assert body["config_id"] == "fixed-s50-o5"
    assert body["chunk_count"] == 1
    assert body["saved"] is False
    assert body["preview"][0]["page_start"] == 1
    assert body["preview"][0]["page_end"] == 3


def test_ingest_rejects_bad_input(three_page_pdf):
    bad_strategy = client.post(
        "/ingest", files={"file": ("a.pdf", three_page_pdf)}, data={"strategy": "magic"}
    )
    not_a_pdf = client.post("/ingest", files={"file": ("a.pdf", b"hello")})

    assert bad_strategy.status_code == 400
    assert not_a_pdf.status_code == 400


def test_api_key_is_required_when_set(monkeypatch):
    monkeypatch.setenv("RETRIEVAL_API_KEY", "s3cret")
    payload = {"query": "boil water"}

    assert client.post("/search", json=payload).status_code == 401  # no key
    assert client.post("/search", json=payload, headers={"X-API-Key": "wrong"}).status_code == 401
    assert client.post("/search", json=payload, headers={"X-API-Key": "s3cret"}).status_code == 200
    assert client.get("/health").status_code == 200  # health stays open for uptime checks


def test_no_api_key_needed_when_unset(monkeypatch):
    monkeypatch.delenv("RETRIEVAL_API_KEY", raising=False)
    assert client.post("/search", json={"query": "boil water"}).status_code == 200


def test_ingest_explains_pdfs_it_cannot_use(make_pdf, monkeypatch):
    def error_for(pdf: bytes) -> str:
        res = client.post("/ingest", files={"file": ("a.pdf", pdf)})
        assert res.status_code == 400
        return res.json()["detail"]

    assert "No readable text" in error_for(make_pdf([[], []]))  # like a scan: pages, but no words

    locked = pymupdf.open(stream=make_pdf([["Secret."]]), filetype="pdf")
    locked = locked.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="pw", owner_pw="pw")
    assert "password-protected" in error_for(locked)

    monkeypatch.setattr("app.parsing.MAX_PAGES", 1)
    assert "has 2 pages. The limit is 1" in error_for(make_pdf([["One."], ["Two."]]))
