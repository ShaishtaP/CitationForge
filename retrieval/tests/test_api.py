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
