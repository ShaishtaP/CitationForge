"""FastAPI app for the Python retrieval service.

Run locally:  uvicorn app.main:app --reload --port 8000
Docs:         http://localhost:8000/docs
"""

import hashlib
import os
import secrets
import threading
import time
from contextlib import asynccontextmanager
from typing import Literal

from dotenv import load_dotenv
from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from pydantic import BaseModel, Field

load_dotenv()

from .answer import answer_question  # noqa: E402
from .chunking import STRATEGIES, chunk_document, config_id  # noqa: E402
from .embeddings import get_embedder  # noqa: E402
from .llm import LLMError, LLMNotConfigured, llm_status  # noqa: E402
from .parsing import parse_pdf  # noqa: E402
from .search import DEFAULT_CONFIG, MODES, default_mode, search, search_status, warm_up  # noqa: E402
from .storage import db_status, get_store  # noqa: E402

MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # 20 MB keeps the free tier healthy

# PyMuPDF must not be used by two threads at once, so uploads take turns reading their PDF.
_pdf_lock = threading.Lock()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Everything before `yield` runs at startup. A thread, so /health answers straight away.
    threading.Thread(target=warm_up, daemon=True).start()
    yield


app = FastAPI(title="CitationForge retrieval service", lifespan=lifespan)


def require_api_key(x_api_key: str | None = Header(None)):
    """When RETRIEVAL_API_KEY is set (on the public Hugging Face Space), only callers that send it in
    the X-API-Key header (our Express server) may use the service. Otherwise strangers could spend
    the free Groq quota or fill the database. Locally it's usually unset, so nothing is checked."""
    expected = os.getenv("RETRIEVAL_API_KEY")
    # compare_digest takes the same time whatever the input, so the key can't be guessed by timing.
    if expected and not secrets.compare_digest(x_api_key or "", expected):
        raise HTTPException(401, "Missing or wrong X-API-Key header")


protected = [Depends(require_api_key)]  # every route except /health


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "citationforge-retrieval",
        "database": db_status(),
        "embedder": get_embedder().name,
        "search": search_status(),  # "loading" until the index is in memory
        "llm": llm_status(),
    }


@app.post("/ingest", dependencies=protected)
def ingest(
    background: BackgroundTasks,
    file: UploadFile = File(..., description="A PDF file"),
    strategy: str = Form("paragraph"),
    size: int = Form(200, ge=20, le=2000, description="Max words per chunk"),
    overlap: int = Form(40, ge=0, description="Words shared by neighbouring chunks (fixed only)"),
    doc_id: str | None = Form(None, description="Defaults to a hash of the file"),
    save: bool = Form(True, description="Embed and store the chunks (MongoDB, or memory without it)"),
):
    if strategy not in STRATEGIES:
        raise HTTPException(400, f"strategy must be one of: {', '.join(sorted(STRATEGIES))}")
    if strategy == "fixed" and overlap >= size:
        raise HTTPException(400, "overlap must be smaller than size")

    # A plain `def` route runs in its own thread. As `async def`, embedding a big manual blocked
    # everything else (questions, even /health) for a minute.
    data = file.file.read()
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "PDF is larger than 20 MB")

    try:
        with _pdf_lock:
            doc = parse_pdf(data)
    except ValueError as err:
        raise HTTPException(400, str(err)) from err

    chunks = chunk_document(doc, strategy, size, overlap)
    if not chunks:
        # Scanned pages are pictures of text. Saving them as "ready" would promise answers we can't give.
        raise HTTPException(400, "No readable text in this PDF. Scanned pages don't work yet.")
    doc_id = doc_id or hashlib.sha256(data).hexdigest()[:16]
    config = config_id(strategy, size, overlap)

    stored_in = None
    if save:
        # Embed every chunk now, once, so searching later only has to embed the question.
        embedder = get_embedder()
        vectors = embedder.embed_documents([c.text for c in chunks])
        store = get_store()
        store.save_chunks(doc_id, config, embedder.name, chunks, vectors)
        stored_in = store.kind
        background.add_task(warm_up)  # after the reply is sent: load the new chunks for searching

    return {
        "doc_id": doc_id,
        "filename": file.filename,
        "page_count": doc.page_count,
        "empty_pages": doc.empty_pages,
        "stripped_lines": doc.stripped_lines,  # running headers/footers removed before chunking
        "config_id": config,
        "chunk_count": len(chunks),
        "avg_words": round(sum(c.word_count for c in chunks) / len(chunks), 1),
        # "saved" means kept for good (in MongoDB). Express treats anything else as not saved.
        "saved": stored_in == "mongodb",
        "stored_in": stored_in,  # "mongodb", "memory" (lost on restart) or None (save=false)
        "embedding_model": get_embedder().name if save else None,
        "preview": [c.to_dict() for c in chunks[:3]],
    }


@app.post("/reembed", dependencies=protected)
def reembed():
    """Re-embed chunks made with a different model, e.g. after switching to Python 3.12 and
    the real model. Without this, search would skip them (vectors from different models
    can't be compared)."""
    embedder = get_embedder()
    store = get_store()
    rows = store.stale(embedder.name)
    for i in range(0, len(rows), 64):  # in batches, so memory stays small
        batch = rows[i : i + 64]
        store.set_embeddings(batch, embedder.embed_documents([r["text"] for r in batch]), embedder.name)
    return {"embedding_model": embedder.name, "reembedded": len(rows)}


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    k: int = Field(5, ge=1, le=20, description="How many chunks to return")
    doc_ids: list[str] | None = Field(None, description="Only search these documents (default: all)")
    config_id: str = Field(DEFAULT_CONFIG, description="Which chunking setup to search")
    mode: Literal[MODES] | None = Field(None, description="vector, bm25 or hybrid (default: SEARCH_MODE, else vector)")


@app.post("/search", dependencies=protected)
def search_chunks(req: SearchRequest):
    started = time.perf_counter()
    mode = req.mode or default_mode()
    hits = search(req.query, req.k, req.config_id, req.doc_ids, mode)
    return {
        "query": req.query,
        "config_id": req.config_id,
        "mode": mode,
        "embedding_model": get_embedder().name,
        "hits": hits,
        "took_ms": round((time.perf_counter() - started) * 1000, 1),
    }


class AnswerRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    k: int = Field(5, ge=1, le=10, description="How many passages the LLM sees")
    doc_ids: list[str] | None = Field(None, description="Only use these documents (default: all)")
    config_id: str = Field(DEFAULT_CONFIG, description="Which chunking setup to search")
    min_score: float | None = Field(None, description="Gate 1 threshold (default: ABSTAIN_MIN_SCORE or the embedder's)")
    mode: Literal[MODES] | None = Field(None, description="vector, bm25 or hybrid (default: SEARCH_MODE, else vector)")
    check_support: bool | None = Field(None, description="Gate 3 on or off (default: SUPPORT_CHECK, else on)")


@app.post("/answer", dependencies=protected)
def answer(req: AnswerRequest):
    try:
        return answer_question(req.question, req.k, req.doc_ids, req.config_id, req.min_score, req.mode,
                               req.check_support)
    except LLMNotConfigured as err:
        raise HTTPException(503, str(err)) from err  # 503: works once the key is added
    except LLMError as err:
        raise HTTPException(502, str(err)) from err  # 502: the LLM service behind us failed
