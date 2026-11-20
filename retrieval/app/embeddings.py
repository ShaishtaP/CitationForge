"""Turn text into vectors (lists of numbers) so we can find chunks that mean the same as a question.

Two embedders share the same two methods:
- FastEmbedder: the real one. BAAI/bge-small-en-v1.5 through fastembed: free, runs on the CPU,
  no API key. Needs Python 3.12 (its engine, onnxruntime, has no Python 3.15 build yet).
  The model (~130 MB) downloads automatically the first time it's used.
- HashEmbedder: a simple stand-in that only matches shared words (no understanding of meaning).
  Used by the tests, and as a fallback so everything still runs when fastembed isn't installed.

Every vector is normalised to length 1, so a dot product between two vectors is their
cosine similarity: 1.0 = same direction (same meaning), around 0 = unrelated.
"""

import logging
import os
import re
import zlib

import numpy as np

log = logging.getLogger(__name__)


def _normalise(vectors: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(vectors, axis=-1, keepdims=True)
    return vectors / np.where(norms == 0, 1, norms)  # avoid dividing by zero for empty text


class HashEmbedder:
    """Counts words into a fixed number of buckets ("feature hashing")."""

    name = "hash-512"
    # Word overlap gives lower scores than a real model, so its "too weak to answer" line is lower.
    # 0.24: on both manuals, off-topic questions topped out at 0.21 and real ones started at 0.25
    # (8 hand-picked questions, 20 Nov). Proper tuning happens on the dev set (Day 24).
    default_min_score = 0.24

    _WORD = re.compile(r"[a-z0-9]+")
    _STOPWORDS = frozenset("a an and are as at be by for from how in is it of on or that the this to what when where which who why with".split())

    def __init__(self, dim: int = 512):
        self.dim = dim

    def _embed(self, text: str) -> np.ndarray:
        vector = np.zeros(self.dim, dtype=np.float32)
        for word in self._WORD.findall(text.lower()):
            if word in self._STOPWORDS:
                continue
            # crc32 gives the same number for a word on every run and machine (Python's hash() doesn't).
            vector[zlib.crc32(word.encode()) % self.dim] += 1.0
        return np.log1p(vector)  # dampen words repeated many times

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        return _normalise(np.stack([self._embed(t) for t in texts]))

    def embed_query(self, text: str) -> np.ndarray:
        return _normalise(self._embed(text))


class FastEmbedder:
    name = "bge-small-en-v1.5"
    # Real-model scores: related passages usually land above ~0.6. Tuned later on the dev set.
    default_min_score = 0.6

    def __init__(self, model_name: str = "BAAI/bge-small-en-v1.5"):
        from fastembed import TextEmbedding  # imported here so the app still starts without it

        self._model = TextEmbedding(model_name=model_name)
        self.dim = 384

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        return _normalise(np.array(list(self._model.embed(texts, batch_size=32)), dtype=np.float32))

    def embed_query(self, text: str) -> np.ndarray:
        # query_embed adds the short instruction bge expects in front of questions.
        return _normalise(np.array(next(iter(self._model.query_embed(text))), dtype=np.float32))


_embedder = None


def get_embedder():
    """The embedder chosen by EMBEDDER in .env: auto (default), fastembed or hash. Created once."""
    global _embedder
    if _embedder is None:
        choice = os.getenv("EMBEDDER", "auto").lower()
        if choice == "hash":
            _embedder = HashEmbedder()
        else:
            try:
                _embedder = FastEmbedder()
            except ImportError:
                if choice == "fastembed":
                    raise
                log.warning("fastembed is not installed (needs Python 3.12). Using the word-matching fallback.")
                _embedder = HashEmbedder()
    return _embedder


def set_embedder(embedder) -> None:
    """Swap the embedder (tests use this to pick the fast fallback)."""
    global _embedder
    _embedder = embedder
