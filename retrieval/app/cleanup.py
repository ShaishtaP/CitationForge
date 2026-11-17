"""Remove running headers and footers (e.g. "FM 21-76 ... Page 3-4") from parsed pages.

Manuals repeat the same lines at the top or bottom of almost every page. Left in, they end up in
many chunks, add noise to search, and can even split a sentence that runs across a page break.

How we spot them, using two clues together:
1. Position: only paragraphs sitting in the top or bottom margin band of the page are candidates.
   Body text is never touched, even if it repeats (like "Step 1", "Step 2" on every page).
2. Repetition: candidates are compared after replacing every digit with "#", so "Page 12" and
   "Page 13" count as the same line. A line that repeats in the margins of many pages is removed.
"""

import math
import re
from collections import Counter
from dataclasses import dataclass

MARGIN_SHARE = 0.1  # top and bottom 10% of the page height count as header/footer zones
MIN_PAGES = 3  # a line must repeat on at least this many pages...
MIN_SHARE = 0.4  # ...and on at least this share of pages with text (0.4, not 0.5: books often
#                  alternate left/right page headers, so each one appears on about half the pages)
MAX_WORDS = 15  # headers are short; a long paragraph is content even if it repeats


@dataclass
class Paragraph:
    text: str
    in_margin: bool  # True if it sits in the top or bottom margin band of its page


# Six or more dots in a row (spaces allowed), like "Preface . . . . . . viii". Only tables of
# contents, lists of figures and indexes look like this, and they would only pollute search.
_DOT_LEADER = re.compile(r"(?:\.\s?){6,}")


def is_dot_leader(text: str) -> bool:
    """Is this paragraph a table-of-contents style line that should be skipped?"""
    return bool(_DOT_LEADER.search(text))


def in_margin(y0: float, y1: float, page_height: float) -> bool:
    """Is a block (top y0, bottom y1, measured from the top of the page) inside a margin band?"""
    band = page_height * MARGIN_SHARE
    return y1 <= band or y0 >= page_height - band


def edge_key(text: str) -> str:
    """Normalise a line so page-number changes don't make lines look different."""
    return re.sub(r"\d+", "#", text.lower()).strip()


def _candidates(paragraphs: list[Paragraph]) -> set[str]:
    # A set per page, so a line repeated twice on the same page counts once.
    return {
        edge_key(p.text) for p in paragraphs if p.in_margin and len(p.text.split()) <= MAX_WORDS
    }


def find_repeated_edges(pages: list[list[Paragraph]]) -> set[str]:
    """Return the margin lines (as edge keys) that repeat on enough pages to be headers/footers."""
    text_pages = [p for p in pages if p]
    if len(text_pages) < MIN_PAGES:
        return set()  # too few pages to tell a header from content

    counts: Counter[str] = Counter()
    for paragraphs in text_pages:
        counts.update(_candidates(paragraphs))

    needed = max(MIN_PAGES, math.ceil(MIN_SHARE * len(text_pages)))
    return {key for key, n in counts.items() if n >= needed}


def strip_headers_footers(pages: list[list[Paragraph]]) -> tuple[list[list[str]], list[str]]:
    """Drop repeated margin lines from every page and return plain paragraph text.

    Returns the cleaned pages (same count and order, so page numbers stay correct) and a sorted list
    of the removed lines in their normalised form, so the CLI can show what was taken out.
    """
    repeated = find_repeated_edges(pages)
    cleaned = [
        [p.text for p in paragraphs if not (p.in_margin and edge_key(p.text) in repeated)]
        for paragraphs in pages
    ]
    return cleaned, sorted(repeated)
