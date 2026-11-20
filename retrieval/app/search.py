"""Find the chunks that best match a question.

How: embed the question, then compare it with every chunk's vector in one NumPy step
(a matrix times a vector = one similarity score per chunk), and keep the top k.

With a few thousand chunks this takes milliseconds, so we don't need a vector database.
Loading the vectors from MongoDB is the slow part, so they're kept in memory and only
reloaded when the store says something changed (its `version` went up).
"""

import numpy as np

from .chunking import config_id
from .embeddings import get_embedder
from .storage import get_store

# What /ingest uses when Express doesn't pick a chunking setup.
DEFAULT_CONFIG = config_id("paragraph", 200, 40)  # "paragraph-s200"

# (config, model) -> (store, store version, matrix of vectors, matching chunk rows)
_cache: dict[tuple[str, str], tuple[object, int, np.ndarray, list[dict]]] = {}


def _load(config: str, model: str) -> tuple[np.ndarray, list[dict]]:
    store = get_store()
    cached = _cache.get((config, model))
    if cached and cached[0] is store and cached[1] == store.version:
        return cached[2], cached[3]

    rows = store.load(config, model)
    matrix = np.array([r["embedding"] for r in rows], dtype=np.float32) if rows else np.zeros((0, 1))
    # Keep everything except the vector itself: that's what we send back.
    rows = [{k: v for k, v in r.items() if k != "embedding"} for r in rows]
    _cache[(config, model)] = (store, store.version, matrix, rows)
    return matrix, rows


def search(query: str, k: int = 5, config: str = DEFAULT_CONFIG, doc_ids: list[str] | None = None) -> list[dict]:
    """The k best chunks for `query`, best first, each with its similarity `score` and pages."""
    embedder = get_embedder()
    matrix, rows = _load(config, embedder.name)
    if not rows:
        return []

    scores = matrix @ embedder.embed_query(query)  # one cosine similarity per chunk

    if doc_ids:
        # Only search inside the chosen documents: hide the others with a score of -inf.
        allowed = np.array([r["doc_id"] in doc_ids for r in rows])
        scores = np.where(allowed, scores, -np.inf)

    best = np.argsort(-scores)[:k]  # indexes of the highest scores
    hits = []
    for rank, i in enumerate(best, start=1):
        if not np.isfinite(scores[i]):
            break  # we ran out of chunks in the chosen documents
        row = rows[i]
        hits.append(
            {
                "rank": rank,
                "score": round(float(scores[i]), 4),
                "doc_id": row["doc_id"],
                "chunk_index": row["index"],
                "page_start": row["page_start"],
                "page_end": row["page_end"],
                "text": row["text"],
            }
        )
    return hits
