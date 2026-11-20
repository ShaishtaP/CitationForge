import pymupdf
import pytest

from app.embeddings import HashEmbedder, set_embedder
from app.storage import MemoryStore, set_store


@pytest.fixture(autouse=True)
def fast_offline_services():
    """Every test gets the quick word-matching embedder and an empty in-memory store,
    so tests never download a model or touch a real database."""
    store = MemoryStore()
    set_embedder(HashEmbedder())
    set_store(store)
    yield store
    set_store(None)
    set_embedder(None)


def _make_pdf(pages: list[list[str]]) -> bytes:
    """Build a PDF in memory. Each page is a list of paragraphs."""
    pdf = pymupdf.open()
    for paragraphs in pages:
        page = pdf.new_page()
        y = 72
        for paragraph in paragraphs:
            # Each paragraph is its own text box, which PyMuPDF reads back as one block.
            rect = pymupdf.Rect(72, y, 520, y + 200)
            page.insert_textbox(rect, paragraph, fontsize=10)
            y += 220
    data = pdf.tobytes()
    pdf.close()
    return data


@pytest.fixture
def make_pdf():
    return _make_pdf


@pytest.fixture
def three_page_pdf() -> bytes:
    return _make_pdf(
        [
            ["Water must be purified before drinking.", "Boil it for at least one minute."],
            [],  # an empty page, like a scanned image
            ["Shelter should protect you from wind and rain."],
        ]
    )
