"""Save chunks to MongoDB, in the same database the Express server uses.

Everything here is optional: without MONGODB_URI the service still parses and chunks,
it just doesn't save anything.
"""

import os
from datetime import datetime, timezone

from pymongo import ASCENDING, MongoClient
from pymongo.database import Database

from .chunking import Chunk

_client: MongoClient | None = None


def get_db() -> Database | None:
    global _client
    uri = os.getenv("MONGODB_URI")
    if not uri:
        return None
    if _client is None:
        _client = MongoClient(uri, serverSelectionTimeoutMS=10000)
    return _client[os.getenv("MONGODB_DB", "citationforge")]


def db_status() -> str:
    db = get_db()
    if db is None:
        return "not configured"
    try:
        db.command("ping")
        return "connected"
    except Exception:
        return "error"


def save_chunks(doc_id: str, config: str, chunks: list[Chunk]) -> bool:
    """Replace this document's chunks for one chunking config. Returns False if no database."""
    db = get_db()
    if db is None:
        return False

    collection = db.chunks
    collection.create_index([("doc_id", ASCENDING), ("config_id", ASCENDING), ("index", ASCENDING)])
    collection.delete_many({"doc_id": doc_id, "config_id": config})
    if chunks:
        now = datetime.now(timezone.utc)
        collection.insert_many(
            [{"doc_id": doc_id, "config_id": config, "created_at": now, **c.to_dict()} for c in chunks]
        )
    return True
