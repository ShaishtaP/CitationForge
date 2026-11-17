import pymupdf

from app.cleanup import (
    Paragraph,
    edge_key,
    find_repeated_edges,
    in_margin,
    is_dot_leader,
    strip_headers_footers,
)
from app.parsing import _clean_block, parse_pdf


def top(text: str) -> Paragraph:
    """A paragraph in the page's header/footer band."""
    return Paragraph(text, in_margin=True)


def body(text: str) -> Paragraph:
    """A paragraph in the main body of the page."""
    return Paragraph(text, in_margin=False)


def _manual_page(n: int) -> list[Paragraph]:
    return [top("FM 21-76 Survival"), body(f"Lesson {n}: water."), body(f"More advice {n}."), top(f"Page {n}")]


def test_edge_key_ignores_page_numbers():
    assert edge_key("Page 12") == edge_key("page 13") == "page #"
    assert edge_key("FM 21-76  3-4") == "fm #-#  #-#"


def test_soft_hyphens_are_joined():
    assert _clean_block("devel\xad\nopment of the man\xadagement plan") == "development of the management plan"


def test_dot_leaders_are_detected():
    assert is_dot_leader("Preface. . . . . . . . . . viii")
    assert is_dot_leader("3.10 Funding ............ 42")
    assert not is_dot_leader("Wait... then boil it. See section 6.8.")


def test_table_of_contents_is_skipped(make_pdf):
    doc = parse_pdf(make_pdf([["Contents", "Water . . . . . . . . . . 3"], ["Water must be boiled."]]))
    assert "Water . ." not in doc.text
    assert "Water must be boiled." in doc.text


def test_in_margin_uses_top_and_bottom_bands():
    assert in_margin(30, 45, 792)  # header area
    assert in_margin(750, 760, 792)  # footer area
    assert not in_margin(300, 320, 792)  # body


def test_strips_repeated_header_and_numbered_footer():
    pages = [_manual_page(n) for n in range(1, 6)]
    cleaned, stripped = strip_headers_footers(pages)

    assert stripped == ["fm #-# survival", "page #"]
    assert cleaned[0] == ["Lesson 1: water.", "More advice 1."]
    assert len(cleaned) == len(pages)  # page count never changes, so page numbers stay correct


def test_body_text_is_kept_even_when_it_repeats():
    # "Lesson n" repeats on every page (after digits become #), but it is body text, so it stays.
    pages = [_manual_page(n) for n in range(1, 6)]
    cleaned, _ = strip_headers_footers(pages)
    assert all(f"Lesson {n}: water." in page for n, page in enumerate(cleaned, start=1))


def test_needs_enough_pages():
    # Two pages with the same title are not enough evidence of a running header.
    pages = [[top("Same title"), body("a")], [top("Same title"), body("b")]]
    assert find_repeated_edges(pages) == set()


def test_alternating_left_right_headers_are_both_found():
    pages = [[top("Chapter 2 Water" if n % 2 else "FM 21-76"), body(f"text {n}")] for n in range(1, 11)]
    assert find_repeated_edges(pages) == {"chapter # water", "fm #-#"}


def test_long_repeated_margin_paragraphs_are_kept():
    notice = "This long notice repeats in the margin of every page but it is real content " * 2
    pages = [[top(notice), body(f"body {n}")] for n in range(1, 6)]
    assert find_repeated_edges(pages) == set()


def _pdf_with_header_footer(page_count: int) -> bytes:
    pdf = pymupdf.open()
    for n in range(1, page_count + 1):
        page = pdf.new_page(width=612, height=792)  # US Letter, like most US manuals
        page.insert_textbox(pymupdf.Rect(72, 30, 540, 60), "U.S. Army Survival Manual", fontsize=9)
        page.insert_textbox(pymupdf.Rect(72, 200, 540, 400), f"Lesson {n}: keep water clean and safe.", fontsize=10)
        page.insert_textbox(pymupdf.Rect(72, 740, 540, 770), f"{n}-1", fontsize=9)
    data = pdf.tobytes()
    pdf.close()
    return data


def test_parse_pdf_strips_headers_and_keeps_page_mapping():
    doc = parse_pdf(_pdf_with_header_footer(4))

    assert "Survival Manual" not in doc.text
    assert "4-1" not in doc.text
    assert doc.stripped_lines == ["#-#", "u.s. army survival manual"]
    for n in range(1, 5):
        assert doc.page_at(doc.text.index(f"Lesson {n}:")) == n
