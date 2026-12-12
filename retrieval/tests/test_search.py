import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.search import search_status, warm_up

client = TestClient(app)


@pytest.fixture
def topics_pdf(make_pdf) -> bytes:
    # One topic per page, so we know which page each question should find.
    return make_pdf(
        [
            ["Water must be purified before drinking. Boil water for at least one minute to kill germs."],
            ["A shelter protects you from wind, rain and cold. Build the shelter on high, dry ground."],
            ["Signal for rescue with a mirror, a whistle or three fires in a triangle."],
        ]
    )


# The test pages are short, so use 20-word chunks; with the default 200 words, all three
# pages would be packed into one chunk and every question would "find" page 1.
CONFIG = "paragraph-s20"


def ingest(pdf: bytes, doc_id: str) -> dict:
    res = client.post("/ingest", files={"file": ("m.pdf", pdf)}, data={"doc_id": doc_id, "size": "20"})
    assert res.status_code == 200, res.json()
    return res.json()


def ask(query: str, **extra) -> dict:
    res = client.post("/search", json={"query": query, "config_id": CONFIG, **extra})
    assert res.status_code == 200, res.json()
    return res.json()


@pytest.mark.parametrize(
    "question, page",
    [
        ("How long should I boil water?", 1),
        ("Where should I build a shelter?", 2),
        ("How do I signal for rescue?", 3),
    ],
)
def test_search_finds_the_right_page(topics_pdf, question, page):
    ingest(topics_pdf, "survival")
    top = ask(question)["hits"][0]
    assert top["page_start"] == page
    assert top["doc_id"] == "survival"


def test_hits_are_best_first_and_limited_to_k(topics_pdf):
    ingest(topics_pdf, "survival")
    hits = ask("boil water shelter", k=2)["hits"]
    assert len(hits) == 2
    assert [h["rank"] for h in hits] == [1, 2]
    assert hits[0]["score"] >= hits[1]["score"]
    assert "embedding" not in hits[0]  # vectors stay on the server


def test_search_can_be_limited_to_some_documents(topics_pdf, make_pdf):
    ingest(topics_pdf, "survival")
    ingest(make_pdf([["Boil the pasta in salted water for ten minutes."]]), "cookbook")

    only_cookbook = ask("boil water", doc_ids=["cookbook"])["hits"]
    assert {h["doc_id"] for h in only_cookbook} == {"cookbook"}
    assert len(only_cookbook) == 1  # it has one chunk; the rest are hidden, not padded


def test_new_uploads_are_searchable_straight_away(topics_pdf, make_pdf):
    ingest(topics_pdf, "survival")
    assert ask("compass navigation north")["hits"][0]["doc_id"] == "survival"  # nothing better yet
    ingest(make_pdf([["Use a compass to find north when navigating."]]), "navigation")
    assert ask("compass navigation north")["hits"][0]["doc_id"] == "navigation"


def test_empty_store_returns_no_hits():
    body = client.post("/search", json={"query": "anything"}).json()
    assert body["hits"] == []
    assert body["config_id"] == "paragraph-s200"  # the default, same as /ingest's


def test_search_rejects_empty_query_and_bad_k():
    assert client.post("/search", json={"query": ""}).status_code == 422
    assert client.post("/search", json={"query": "x", "k": 0}).status_code == 422


# ---- Day 17: search modes (vector, bm25, hybrid) ----

@pytest.mark.parametrize("mode", ["vector", "bm25", "hybrid"])
def test_every_mode_finds_the_right_pages(topics_pdf, mode):
    ingest(topics_pdf, "survival")
    for question, page in [("How long should I boil water?", 1), ("Where should I build a shelter?", 2),
                           ("How do I signal for rescue?", 3)]:
        body = ask(question, mode=mode)
        assert body["mode"] == mode
        assert body["hits"][0]["page_start"] == page, (mode, question)


def test_score_is_always_the_cosine_similarity(topics_pdf):
    # Gate 1 compares `score` with the threshold, so it must mean the same thing in every mode.
    ingest(topics_pdf, "survival")
    by_mode = {m: {h["chunk_index"]: h for h in ask("boil water shelter", mode=m, k=3)["hits"]}
               for m in ("vector", "bm25", "hybrid")}
    for chunk, hit in by_mode["hybrid"].items():
        assert hit["score"] == by_mode["vector"][chunk]["score"]
    assert all("bm25" in h and "fused" in h for h in by_mode["hybrid"].values())
    assert all("bm25" in h and "fused" not in h for h in by_mode["bm25"].values())
    assert all("bm25" not in h for h in by_mode["vector"].values())


def test_hybrid_respects_document_filter(topics_pdf, make_pdf):
    ingest(topics_pdf, "survival")
    ingest(make_pdf([["Boil the pasta in salted water for ten minutes."]]), "cookbook")
    hits = ask("boil water", mode="hybrid", doc_ids=["cookbook"])["hits"]
    assert [h["doc_id"] for h in hits] == ["cookbook"]


def test_search_mode_setting_and_validation(topics_pdf, monkeypatch):
    ingest(topics_pdf, "survival")
    assert ask("boil water")["mode"] == "vector"  # the default
    monkeypatch.setenv("SEARCH_MODE", "hybrid")
    assert ask("boil water")["mode"] == "hybrid"
    monkeypatch.setenv("SEARCH_MODE", "nonsense")
    assert ask("boil water")["mode"] == "vector"  # a typo in .env falls back safely
    assert client.post("/search", json={"query": "x", "mode": "magic"}).status_code == 422


def test_index_is_ready_before_the_first_question(topics_pdf, fast_offline_services, monkeypatch):
    res = client.post("/ingest", files={"file": ("m.pdf", topics_pdf)}, data={"doc_id": "survival"})
    assert res.status_code == 200

    def fail(*args):
        raise AssertionError("the upload should have loaded the index already")

    monkeypatch.setattr(fast_offline_services, "load", fail)
    hits = client.post("/search", json={"query": "boil water"}).json()["hits"]
    assert hits and client.get("/health").json()["search"] == "ready"


def test_warm_up_survives_a_broken_database(fast_offline_services, monkeypatch):
    def broken(*args):
        raise RuntimeError("database down")

    monkeypatch.setattr(fast_offline_services, "load", broken)
    warm_up()  # must not raise
    assert search_status() == "ready"
