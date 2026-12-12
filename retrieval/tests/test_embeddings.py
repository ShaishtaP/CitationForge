import numpy as np
from fastapi.testclient import TestClient

from app.embeddings import FastEmbedder, HashEmbedder, set_embedder
from app.main import app
from app.storage import pack_vector, unpack_vector

client = TestClient(app)


def test_vectors_have_length_one():
    vectors = HashEmbedder().embed_documents(["Boil water for one minute.", "Shelter from the wind."])
    assert vectors.shape == (2, 512)
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1.0)


def test_shared_words_score_higher_than_unrelated_text():
    e = HashEmbedder()
    query = e.embed_query("How long should I boil water?")
    related, unrelated = e.embed_documents(["Boil water for at least one minute.", "Shelter protects from rain."])
    assert query @ related > query @ unrelated


def test_empty_text_does_not_crash():
    e = HashEmbedder()
    assert np.all(e.embed_query("") == 0)
    assert e.embed_documents([]).shape == (0, 512)


def test_ingest_embeds_and_stores_every_chunk(three_page_pdf, fast_offline_services):
    res = client.post("/ingest", files={"file": ("s.pdf", three_page_pdf)}, data={"doc_id": "doc1", "size": "20"})
    body = res.json()

    assert res.status_code == 200, body
    assert body["stored_in"] == "memory"
    assert body["saved"] is False  # memory is not permanent, so Express won't call it saved
    assert body["embedding_model"] == "hash-512"
    rows = fast_offline_services.load(body["config_id"], "hash-512")
    assert len(rows) == body["chunk_count"] >= 2
    assert all(len(r["embedding"]) == 512 and r["doc_id"] == "doc1" for r in rows)


def test_reuploading_replaces_chunks_instead_of_duplicating(three_page_pdf, fast_offline_services):
    for _ in range(2):
        body = client.post("/ingest", files={"file": ("s.pdf", three_page_pdf)}, data={"doc_id": "doc1"}).json()
    assert len(fast_offline_services.load(body["config_id"], "hash-512")) == body["chunk_count"]


def test_reembed_updates_chunks_from_an_older_model(three_page_pdf, fast_offline_services):
    body = client.post("/ingest", files={"file": ("s.pdf", three_page_pdf)}).json()

    class OtherModel(HashEmbedder):
        name = "other-model"

    set_embedder(OtherModel(dim=8))
    res = client.post("/reembed").json()

    assert res == {"embedding_model": "other-model", "reembedded": body["chunk_count"]}
    rows = fast_offline_services.load(body["config_id"], "other-model")
    assert len(rows) == body["chunk_count"]
    assert len(rows[0]["embedding"]) == 8
    assert client.post("/reembed").json()["reembedded"] == 0  # nothing left to update


def test_health_reports_the_embedder():
    assert client.get("/health").json()["embedder"] == "hash-512"


def test_fastembed_model_settings():
    # The real model can't run here without Python 3.12; this just pins its name and threshold.
    assert FastEmbedder.name == "bge-small-en-v1.5"
    assert 0 < FastEmbedder.default_min_score < 1


def test_packed_vectors_are_small_and_keep_their_scores():
    rng = np.random.default_rng(1)
    a, b = (v / np.linalg.norm(v) for v in rng.normal(size=(2, 384)).astype(np.float32))
    packed = pack_vector(a)
    assert len(packed) == 768
    assert abs(unpack_vector(packed) @ b - a @ b) < 0.001
    assert np.allclose(unpack_vector(a.tolist()), a)  # the older list format still loads
