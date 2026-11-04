import pytest

from app.parsing import parse_pdf


def test_pages_are_joined_and_mapped_back(three_page_pdf):
    doc = parse_pdf(three_page_pdf)

    assert doc.page_count == 3
    assert doc.empty_pages == [2]
    assert doc.text.startswith("Water must be purified")

    boil = doc.text.index("Boil it")
    shelter = doc.text.index("Shelter")
    assert doc.page_at(boil) == 1
    assert doc.page_at(shelter) == 3


def test_paragraphs_are_separated_by_blank_lines(three_page_pdf):
    doc = parse_pdf(three_page_pdf)
    assert "drinking.\n\nBoil it" in doc.text


def test_rejects_non_pdf():
    with pytest.raises(ValueError):
        parse_pdf(b"definitely not a pdf")
