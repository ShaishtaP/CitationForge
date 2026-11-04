"""Turn a PDF into one clean text string that still knows which page every character came from.

All pages are joined into `ParsedDocument.text`. `page_starts[i]` is the character offset where
page i+1 begins, so any character offset (e.g. the start of a chunk) can be mapped back to a page.
"""

import re
from bisect import bisect_right
from dataclasses import dataclass

import pymupdf

# Pages and paragraphs are separated by a blank line, so chunkers can treat both as paragraph breaks.
PARAGRAPH_SEP = "\n\n"


@dataclass
class ParsedDocument:
    text: str
    page_starts: list[int]
    page_count: int
    empty_pages: list[int]  # pages with no extractable text (e.g. scanned images)

    def page_at(self, offset: int) -> int:
        """1-based page number for a character offset in `text`."""
        return max(bisect_right(self.page_starts, offset), 1)


def _clean_block(text: str) -> str:
    # A PyMuPDF block is roughly one paragraph; its line breaks are just visual wrapping.
    return re.sub(r"\s+", " ", text).strip()


def _page_text(page: pymupdf.Page) -> str:
    flags = pymupdf.TEXTFLAGS_BLOCKS | pymupdf.TEXT_DEHYPHENATE
    blocks = page.get_text("blocks", flags=flags, sort=True)
    # Each block is (x0, y0, x1, y1, text, block_no, block_type); block_type 1 is an image.
    paragraphs = [_clean_block(b[4]) for b in blocks if b[6] == 0]
    return PARAGRAPH_SEP.join(p for p in paragraphs if p)


def parse_pdf(data: bytes) -> ParsedDocument:
    """Parse PDF bytes. Raises ValueError if the bytes are not a readable PDF."""
    try:
        pdf = pymupdf.open(stream=data, filetype="pdf")
    except Exception as err:
        raise ValueError(f"Could not open PDF: {err}") from err

    parts: list[str] = []
    page_starts: list[int] = []
    empty_pages: list[int] = []
    offset = 0

    with pdf:
        for number, page in enumerate(pdf, start=1):
            if parts:
                parts.append(PARAGRAPH_SEP)
                offset += len(PARAGRAPH_SEP)
            page_starts.append(offset)
            text = _page_text(page)
            if not text:
                empty_pages.append(number)
            parts.append(text)
            offset += len(text)
        page_count = pdf.page_count

    return ParsedDocument("".join(parts), page_starts, page_count, empty_pages)
