import pytest

from app.chunking import chunk_document, chunk_fixed, chunk_paragraphs, config_id
from app.parsing import ParsedDocument, parse_pdf


def make_doc(pages: list[str]) -> ParsedDocument:
    """A ParsedDocument built from plain strings, without a PDF."""
    text, starts = "", []
    for page in pages:
        if starts:
            text += "\n\n"
        starts.append(len(text))
        text += page
    return ParsedDocument(text, starts, len(pages), [])


def words(n: int, prefix: str = "w") -> str:
    return " ".join(f"{prefix}{i}" for i in range(n))


def test_fixed_windows_overlap():
    doc = make_doc([words(10)])
    chunks = chunk_fixed(doc, size=4, overlap=1)

    assert [c.text for c in chunks] == ["w0 w1 w2 w3", "w3 w4 w5 w6", "w6 w7 w8 w9"]
    assert all(c.word_count == 4 for c in chunks)


def test_fixed_last_window_is_not_duplicated():
    chunks = chunk_fixed(make_doc([words(5)]), size=4, overlap=1)
    assert [c.text for c in chunks] == ["w0 w1 w2 w3", "w3 w4"]


def test_chunk_text_matches_its_span():
    doc = make_doc([words(30, "a"), words(30, "b")])
    for c in chunk_fixed(doc, size=7, overlap=2) + chunk_paragraphs(doc, size=7):
        assert doc.text[c.start : c.end] == c.text


def test_chunks_know_their_pages():
    doc = make_doc([words(6, "a"), words(6, "b")])
    chunks = chunk_fixed(doc, size=4, overlap=0)

    assert (chunks[0].page_start, chunks[0].page_end) == (1, 1)
    assert (chunks[1].page_start, chunks[1].page_end) == (1, 2)  # a4 a5 b0 b1 crosses the page break
    assert (chunks[2].page_start, chunks[2].page_end) == (2, 2)


def test_paragraphs_are_packed_up_to_size():
    doc = make_doc(["one two\n\nthree four\n\nfive six seven"])
    chunks = chunk_paragraphs(doc, size=4)

    assert [c.text for c in chunks] == ["one two\n\nthree four", "five six seven"]


def test_long_paragraph_is_split():
    chunks = chunk_paragraphs(make_doc([words(10)]), size=4)
    assert [c.word_count for c in chunks] == [4, 4, 2]


def test_empty_document_has_no_chunks():
    doc = make_doc([""])
    assert chunk_fixed(doc) == []
    assert chunk_paragraphs(doc) == []


def test_invalid_settings_are_rejected():
    doc = make_doc([words(5)])
    with pytest.raises(ValueError):
        chunk_fixed(doc, size=4, overlap=4)
    with pytest.raises(ValueError):
        chunk_document(doc, "magic")


def test_config_ids():
    assert config_id("fixed", 200, 40) == "fixed-s200-o40"
    assert config_id("paragraph", 150, 40) == "paragraph-s150"


def test_real_pdf_chunks_point_to_right_pages(make_pdf):
    doc = parse_pdf(make_pdf([["Alpha paragraph on page one."], ["Beta paragraph on page two."]]))
    chunks = chunk_paragraphs(doc, size=5)

    assert [(c.text, c.page_start) for c in chunks] == [
        ("Alpha paragraph on page one.", 1),
        ("Beta paragraph on page two.", 2),
    ]
