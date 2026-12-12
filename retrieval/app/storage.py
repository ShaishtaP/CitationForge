"""Where chunks (and their vectors) are kept.

- MongoStore: the real one, in the same MongoDB database the Express server uses.
- MemoryStore: used when MONGODB_URI is empty. Chunks live only until the service restarts,
  but upload -> search -> answer can be tried without a database (and tested).

Both have the same methods, so the rest of the code doesn't care which one it gets.
Each store keeps a `version` number that goes up on every save; search uses it to know
when its in-memory copy of the vectors is out of date.
"""

import os
from datetime import datetime, timezone

import numpy as np
from pymongo import ASCENDING, MongoClient
from pymongo.database import Database

from .chunking import Chunk


def pack_vector(vector) -> bytes:
    """A vector as 2 bytes per number instead of about 11 in a MongoDB list. All vectors are downloaded
    when the service wakes up, and the free Atlas tier can be slow, so smaller means ready sooner.
    float16 keeps 3 decimals, which is plenty: the scores we compare differ by more than that."""
    return np.asarray(vector, dtype="<f2").tobytes()


def unpack_vector(stored) -> np.ndarray:
    if isinstance(stored, bytes):
        return np.frombuffer(stored, dtype="<f2").astype(np.float32)
    return np.asarray(stored, dtype=np.float32)  # a plain list, saved before 12 Dec 2026


def _rows(doc_id: str, config: str, model: str, chunks: list[Chunk], vectors: np.ndarray) -> list[dict]:
    now = datetime.now(timezone.utc)
    return [
        {
            "doc_id": doc_id,
            "config_id": config,
            "created_at": now,
            **chunk.to_dict(),
            "embedding": vector,
            "embedding_model": model,
        }
        for chunk, vector in zip(chunks, vectors)
    ]


class MemoryStore:
    kind = "memory"

    def __init__(self):
        self._rows: list[dict] = []
        self.version = 0

    def save_chunks(self, doc_id, config, model, chunks, vectors) -> None:
        # Replace this document's chunks for this config (re-uploading shouldn't duplicate them).
        self._rows = [r for r in self._rows if not (r["doc_id"] == doc_id and r["config_id"] == config)]
        self._rows.extend(_rows(doc_id, config, model, chunks, vectors))
        self.version += 1

    def load(self, config: str, model: str) -> list[dict]:
        return [r for r in self._rows if r["config_id"] == config and r["embedding_model"] == model]

    def stale(self, model: str) -> list[dict]:
        """Chunks embedded with a different model (e.g. the fallback, before Python 3.12)."""
        return [r for r in self._rows if r.get("embedding_model") != model]

    def set_embeddings(self, rows: list[dict], vectors: np.ndarray, model: str) -> None:
        for row, vector in zip(rows, vectors):
            row["embedding"] = vector
            row["embedding_model"] = model
        self.version += 1


class MongoStore:
    kind = "mongodb"

    def __init__(self, db: Database):
        self.db = db
        self.version = 0

    def save_chunks(self, doc_id, config, model, chunks, vectors) -> None:
        # Indexes make lookups fast; creating one that already exists does nothing.
        self.db.chunks.create_index([("doc_id", ASCENDING), ("config_id", ASCENDING), ("index", ASCENDING)])
        self.db.chunks.create_index([("config_id", ASCENDING), ("embedding_model", ASCENDING)])
        self.db.chunks.delete_many({"doc_id": doc_id, "config_id": config})
        if chunks:
            rows = _rows(doc_id, config, model, chunks, vectors)
            self.db.chunks.insert_many([{**r, "embedding": pack_vector(r["embedding"])} for r in rows])
        self.version += 1

    def load(self, config: str, model: str) -> list[dict]:
        rows = self.db.chunks.find({"config_id": config, "embedding_model": model}, {"_id": 0})
        return [{**r, "embedding": unpack_vector(r["embedding"])} for r in rows]

    def stale(self, model: str) -> list[dict]:
        return list(self.db.chunks.find({"embedding_model": {"$ne": model}}, {"_id": 1, "text": 1}))

    def set_embeddings(self, rows: list[dict], vectors: np.ndarray, model: str) -> None:
        for row, vector in zip(rows, vectors):
            self.db.chunks.update_one(
                {"_id": row["_id"]}, {"$set": {"embedding": pack_vector(vector), "embedding_model": model}}
            )
        self.version += 1


_client: MongoClient | None = None
_store = None


def get_db() -> Database | None:
    global _client
    uri = os.getenv("MONGODB_URI")
    if not uri:
        return None
    if _client is None:
        # All chunks are downloaded at once when the service starts, so compress them on the way.
        _client = MongoClient(uri, serverSelectionTimeoutMS=10000, compressors="zlib")
    return _client[os.getenv("MONGODB_DB", "citationforge")]


def get_store():
    """MongoStore when MONGODB_URI is set, otherwise MemoryStore. Created once."""
    global _store
    if _store is None:
        db = get_db()
        _store = MongoStore(db) if db is not None else MemoryStore()
    return _store


def set_store(store) -> None:
    """Swap the store (tests use a fresh MemoryStore each time)."""
    global _store
    _store = store


def db_status() -> str:
    db = get_db()
    if db is None:
        return "not configured"
    try:
        db.command("ping")
        return "connected"
    except Exception:
        return "error"
