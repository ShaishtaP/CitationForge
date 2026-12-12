"""Find the chunks that best match a question.

Three modes (the SEARCH_MODE setting, or `mode` per request):
- "vector": embed the question and compare it with every chunk's vector in one NumPy step
  (a matrix times a vector = one similarity score per chunk). Matches meaning.
- "bm25": classic keyword ranking (see bm25.py). Matches exact words.
- "hybrid": both rankings combined with reciprocal rank fusion (RRF): every chunk gets
  1 / (60 + its rank) from each list, added up. Ranks are used because the two scores are on
  different scales (cosine 0-1, BM25 0-20+), so adding the raw scores wouldn't be fair.

Every hit's `score` is always the cosine similarity, whatever the mode, so the "too weak to
answer" threshold (gate 1) means the same thing in all three.

With a few thousand chunks this takes milliseconds, so we don't need a vector database.
Loading from MongoDB is the slow part, so vectors and the BM25 index are kept in memory and
only rebuilt when the store says something changed (its `version` went up).
"""

import logging
import os
import threading

import numpy as np

from .bm25 import BM25Index
from .chunking import config_id
from .embeddings import get_embedder
from .storage import get_store

# What /ingest uses when Express doesn't pick a chunking setup.
DEFAULT_CONFIG = config_id("paragraph", 200, 40)  # "paragraph-s200"
MODES = ("vector", "bm25", "hybrid")
RRF_K = 60  # the usual constant: it stops the very top ranks from dominating the fusion

# (config, model) -> (store, store version, matrix of vectors, chunk rows, BM25 index)
_cache: dict[tuple[str, str], tuple] = {}
# Only one thread loads at a time; a question that arrives meanwhile waits and then finds it cached.
_load_lock = threading.Lock()
_warming_up = False


def warm_up() -> None:
    """Load the model and the default index before anyone asks, so the first question isn't slow.
    Runs when the service starts and after each upload."""
    global _warming_up
    _warming_up = True
    try:
        embedder = get_embedder()
        embedder.embed_query("warm up")
        _load(DEFAULT_CONFIG, embedder.name)
    except Exception:
        # E.g. the database is down. Don't stop the service: the next question tries again.
        logging.getLogger(__name__).exception("Could not prepare the search index")
    finally:
        _warming_up = False


def search_status() -> str:
    return "loading" if _warming_up else "ready"


def default_mode() -> str:
    # Hybrid found the right page most often on the development questions (Day 24).
    mode = os.getenv("SEARCH_MODE", "hybrid").lower()
    return mode if mode in MODES else "hybrid"


def _load(config: str, model: str) -> tuple[np.ndarray, list[dict], BM25Index]:
    with _load_lock:
        return _load_unlocked(config, model)


def _load_unlocked(config: str, model: str) -> tuple[np.ndarray, list[dict], BM25Index]:
    store = get_store()
    cached = _cache.get((config, model))
    if cached and cached[0] is store and cached[1] == store.version:
        return cached[2], cached[3], cached[4]

    rows = store.load(config, model)
    matrix = np.array([r["embedding"] for r in rows], dtype=np.float32) if rows else np.zeros((0, 1))
    # Keep everything except the vector itself: that's what we send back.
    rows = [{k: v for k, v in r.items() if k != "embedding"} for r in rows]
    index = BM25Index([r["text"] for r in rows])
    _cache[(config, model)] = (store, store.version, matrix, rows, index)
    return matrix, rows, index


def _ranks(scores: np.ndarray) -> np.ndarray:
    """1 for the best score, 2 for the next, ... (ties broken by position)."""
    ranks = np.empty(len(scores), dtype=np.int64)
    ranks[np.argsort(-scores, kind="stable")] = np.arange(1, len(scores) + 1)
    return ranks


def search(
    query: str,
    k: int = 5,
    config: str = DEFAULT_CONFIG,
    doc_ids: list[str] | None = None,
    mode: str | None = None,
) -> list[dict]:
    """The k best chunks for `query`, best first, each with its cosine `score` and pages."""
    mode = mode or default_mode()
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")

    embedder = get_embedder()
    matrix, rows, index = _load(config, embedder.name)
    if not rows:
        return []

    cosine = matrix @ embedder.embed_query(query)  # one cosine similarity per chunk
    keyword = index.scores(query) if mode != "vector" else np.zeros(len(rows), dtype=np.float32)

    if mode == "vector":
        ranking = cosine.astype(np.float64)
    elif mode == "bm25":
        ranking = keyword.astype(np.float64)
    else:
        # Chunks sharing no word with the question get nothing from the keyword list.
        fused = 1 / (RRF_K + _ranks(cosine)) + np.where(keyword > 0, 1 / (RRF_K + _ranks(keyword)), 0)
        ranking = fused

    if doc_ids:
        # Only search inside the chosen documents: hide the others with -inf.
        allowed = np.array([r["doc_id"] in doc_ids for r in rows])
        ranking = np.where(allowed, ranking, -np.inf)

    best = np.argsort(-ranking, kind="stable")[:k]  # indexes of the best-ranked chunks
    hits = []
    for rank, i in enumerate(best, start=1):
        if not np.isfinite(ranking[i]):
            break  # we ran out of chunks in the chosen documents
        row = rows[i]
        hit = {
            "rank": rank,
            "score": round(float(cosine[i]), 4),
            "doc_id": row["doc_id"],
            "chunk_index": row["index"],
            "page_start": row["page_start"],
            "page_end": row["page_end"],
            "text": row["text"],
        }
        if mode != "vector":
            hit["bm25"] = round(float(keyword[i]), 3)
        if mode == "hybrid":
            hit["fused"] = round(float(ranking[i]), 5)
        hits.append(hit)
    return hits
