"""Split a parsed document into chunks that remember their character span and pages.

Two strategies, so the evaluation screen can compare them later:
- fixed:     windows of `size` words, each overlapping the previous one by `overlap` words.
- paragraph: whole paragraphs packed together up to `size` words; longer paragraphs are split.
"""

import re
from dataclasses import asdict, dataclass

from .parsing import ParsedDocument

_WORD = re.compile(r"\S+")
_PARAGRAPH_BREAK = re.compile(r"\n\s*\n")

Span = tuple[int, int]  # (start, end) character offsets in ParsedDocument.text


@dataclass
class Chunk:
    index: int
    text: str
    start: int
    end: int
    page_start: int
    page_end: int
    word_count: int

    def to_dict(self) -> dict:
        return asdict(self)


def _words(text: str, start: int = 0, end: int | None = None) -> list[Span]:
    end = len(text) if end is None else end
    return [m.span() for m in _WORD.finditer(text, start, end)]


def _make_chunks(doc: ParsedDocument, groups: list[list[Span]]) -> list[Chunk]:
    chunks = []
    for index, words in enumerate(groups):
        start, end = words[0][0], words[-1][1]
        chunks.append(
            Chunk(
                index=index,
                text=doc.text[start:end],
                start=start,
                end=end,
                page_start=doc.page_at(start),
                page_end=doc.page_at(end - 1),
                word_count=len(words),
            )
        )
    return chunks


def chunk_fixed(doc: ParsedDocument, size: int = 200, overlap: int = 40) -> list[Chunk]:
    if size < 1 or not 0 <= overlap < size:
        raise ValueError("Need size >= 1 and 0 <= overlap < size")
    words = _words(doc.text)
    groups = []
    for i in range(0, len(words), size - overlap):
        groups.append(words[i : i + size])
        if i + size >= len(words):
            break
    return _make_chunks(doc, groups)


def _paragraph_spans(text: str) -> list[Span]:
    spans, pos = [], 0
    for m in _PARAGRAPH_BREAK.finditer(text):
        spans.append((pos, m.start()))
        pos = m.end()
    spans.append((pos, len(text)))
    return [(s, e) for s, e in spans if text[s:e].strip()]


def chunk_paragraphs(doc: ParsedDocument, size: int = 200) -> list[Chunk]:
    if size < 1:
        raise ValueError("Need size >= 1")

    # Each paragraph becomes one or more pieces of at most `size` words.
    pieces = []
    for start, end in _paragraph_spans(doc.text):
        words = _words(doc.text, start, end)
        pieces.extend(words[i : i + size] for i in range(0, len(words), size))

    # Pack consecutive pieces into chunks without going over `size` words.
    groups, current = [], []
    for piece in pieces:
        if current and len(current) + len(piece) > size:
            groups.append(current)
            current = []
        current = current + piece
    if current:
        groups.append(current)
    return _make_chunks(doc, groups)


STRATEGIES = {"fixed", "paragraph"}


def config_id(strategy: str, size: int, overlap: int) -> str:
    """A short name for a chunking setup, e.g. 'fixed-s200-o40' or 'paragraph-s200'."""
    if strategy == "fixed":
        return f"fixed-s{size}-o{overlap}"
    return f"paragraph-s{size}"


def chunk_document(doc: ParsedDocument, strategy: str, size: int = 200, overlap: int = 40) -> list[Chunk]:
    if strategy == "fixed":
        return chunk_fixed(doc, size, overlap)
    if strategy == "paragraph":
        return chunk_paragraphs(doc, size)
    raise ValueError(f"Unknown strategy '{strategy}'. Choose one of: {', '.join(sorted(STRATEGIES))}")
