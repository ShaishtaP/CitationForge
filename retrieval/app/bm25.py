"""BM25: classic keyword search, the formula behind most search engines.

The vector search matches *meaning*. BM25 matches *words*, which helps with exact terms the
embedding model may blur, like "SEMP", "PR.AA" or "Phase D". For every query word in a chunk:

    idf(word) * tf * (k1 + 1) / (tf + k1 * (1 - b + b * chunk_length / average_length))

- tf: how often the word appears in the chunk (with diminishing returns, controlled by k1).
- idf: rare words count much more than common ones ("SEMP" beats "system").
- b: long chunks are penalised a little, so they don't win just by containing more words.
"""

import math
import re
from collections import Counter

import numpy as np

_WORD = re.compile(r"[a-z0-9]+(?:\.[a-z0-9]+)*")  # keeps "pr.aa" and "7123.1" as one word
_STOPWORDS = frozenset(
    "a an and are as at be by can do does for from how in is it its of on or should that the "
    "this to was what when where which who why will with".split()
)


def tokenize(text: str) -> list[str]:
    return [w for w in _WORD.findall(text.lower()) if w not in _STOPWORDS]


class BM25Index:
    def __init__(self, texts: list[str], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.size = len(texts)
        counts = [Counter(tokenize(t)) for t in texts]
        self.lengths = np.array([sum(c.values()) for c in counts], dtype=np.float32)
        self.avg_length = float(self.lengths.mean()) if self.size else 0.0

        # For each word: which chunks contain it and how often (an "inverted index").
        postings: dict[str, tuple[list[int], list[int]]] = {}
        for i, c in enumerate(counts):
            for word, tf in c.items():
                docs, tfs = postings.setdefault(word, ([], []))
                docs.append(i)
                tfs.append(tf)
        self._postings = {w: (np.array(d), np.array(t, dtype=np.float32)) for w, (d, t) in postings.items()}

    def idf(self, word: str) -> float:
        n = len(self._postings[word][0]) if word in self._postings else 0
        return math.log(1 + (self.size - n + 0.5) / (n + 0.5))  # the "+1" keeps it positive

    def scores(self, query: str) -> np.ndarray:
        """One BM25 score per chunk (0 = shares no word with the query)."""
        result = np.zeros(self.size, dtype=np.float32)
        if not self.size:
            return result
        for word in set(tokenize(query)):
            if word not in self._postings:
                continue
            docs, tf = self._postings[word]
            norm = self.k1 * (1 - self.b + self.b * self.lengths[docs] / self.avg_length)
            result[docs] += self.idf(word) * tf * (self.k1 + 1) / (tf + norm)
        return result
