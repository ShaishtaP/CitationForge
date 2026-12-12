"""Turn a PDF into one clean text string that still knows which page every character came from.

All pages are joined into `ParsedDocument.text`. `page_starts[i]` is the character offset where
page i+1 begins, so any character offset (e.g. the start of a chunk) can be mapped back to a page.
"""

import re
from bisect import bisect_right
from dataclasses import dataclass, field

import pymupdf

from .cleanup import Paragraph, in_margin, is_dot_leader, strip_headers_footers

# Pages and paragraphs are separated by a blank line, so chunkers can treat both as paragraph breaks.
PARAGRAPH_SEP = "\n\n"

# The file-size limit alone isn't enough: 20 MB of plain text can be thousands of pages, which
# would keep the free server busy for many minutes. The NASA handbook has 297.
MAX_PAGES = 400


@dataclass
class ParsedDocument:
    text: str
    page_starts: list[int]
    page_count: int
    empty_pages: list[int]  # pages with no extractable text (e.g. scanned images)
    # Running headers/footers removed from page edges (digits shown as "#"). Empty if none found.
    stripped_lines: list[str] = field(default_factory=list)

    def page_at(self, offset: int) -> int:
        """1-based page number for a character offset in `text`."""
        return max(bisect_right(self.page_starts, offset), 1)


def _clean_block(text: str) -> str:
    # Some PDFs (e.g. NASA's) break words with an invisible "soft hyphen" (\xad) at the end of a line.
    # Join those halves first, or search sees "devel opment" instead of "development".
    text = re.sub("\xad\\s*", "", text)
    # A PyMuPDF block is roughly one paragraph; its line breaks are just visual wrapping.
    return re.sub(r"\s+", " ", text).strip()


def _page_paragraphs(page: pymupdf.Page) -> list[Paragraph]:
    flags = pymupdf.TEXTFLAGS_BLOCKS | pymupdf.TEXT_DEHYPHENATE
    blocks = page.get_text("blocks", flags=flags, sort=True)
    height = page.rect.height
    paragraphs = []
    # Each block is (x0, y0, x1, y1, text, block_no, block_type); block_type 1 is an image.
    for x0, y0, x1, y1, text, _, block_type in blocks:
        text = _clean_block(text)
        if block_type == 0 and text and not is_dot_leader(text):
            # Remember where it sits: headers/footers live in the top and bottom margins.
            paragraphs.append(Paragraph(text, in_margin(y0, y1, height)))
    return paragraphs


def parse_pdf(data: bytes) -> ParsedDocument:
    """Parse PDF bytes. Raises ValueError if the bytes are not a readable PDF."""
    try:
        pdf = pymupdf.open(stream=data, filetype="pdf")
    except Exception as err:
        raise ValueError("This PDF can't be opened. It may be damaged.") from err

    with pdf:
        # Check these before reading anything, so a hopeless file is refused straight away.
        if pdf.needs_pass:
            raise ValueError("This PDF is password-protected. Remove the password and try again.")
        if pdf.page_count > MAX_PAGES:
            raise ValueError(f"This PDF has {pdf.page_count} pages. The limit is {MAX_PAGES}.")
        # Read every page first: spotting headers/footers needs to compare pages with each other.
        pages = [_page_paragraphs(page) for page in pdf]
        page_count = pdf.page_count

    pages, stripped = strip_headers_footers(pages)

    parts: list[str] = []
    page_starts: list[int] = []
    empty_pages: list[int] = []
    offset = 0
    for number, paragraphs in enumerate(pages, start=1):
        if parts:
            parts.append(PARAGRAPH_SEP)
            offset += len(PARAGRAPH_SEP)
        page_starts.append(offset)  # recorded after cleanup, so offsets still map to the right page
        text = PARAGRAPH_SEP.join(paragraphs)
        if not text:
            empty_pages.append(number)
        parts.append(text)
        offset += len(text)

    return ParsedDocument("".join(parts), page_starts, page_count, empty_pages, stripped)
