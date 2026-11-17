"""FastAPI app for the Python retrieval service.

Run locally:  uvicorn app.main:app --reload --port 8000
Docs:         http://localhost:8000/docs
"""

import hashlib

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile

load_dotenv()

from .chunking import STRATEGIES, chunk_document, config_id  # noqa: E402
from .parsing import parse_pdf  # noqa: E402
from .storage import db_status, save_chunks  # noqa: E402

MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # 20 MB keeps the free tier healthy

app = FastAPI(title="CitationForge retrieval service")


@app.get("/health")
def health():
    return {"status": "ok", "service": "citationforge-retrieval", "database": db_status()}


@app.post("/ingest")
async def ingest(
    file: UploadFile = File(..., description="A PDF file"),
    strategy: str = Form("paragraph"),
    size: int = Form(200, ge=20, le=2000, description="Max words per chunk"),
    overlap: int = Form(40, ge=0, description="Words shared by neighbouring chunks (fixed only)"),
    doc_id: str | None = Form(None, description="Defaults to a hash of the file"),
    save: bool = Form(True, description="Save chunks to MongoDB if configured"),
):
    if strategy not in STRATEGIES:
        raise HTTPException(400, f"strategy must be one of: {', '.join(sorted(STRATEGIES))}")
    if strategy == "fixed" and overlap >= size:
        raise HTTPException(400, "overlap must be smaller than size")

    data = await file.read()
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "PDF is larger than 20 MB")

    try:
        doc = parse_pdf(data)
    except ValueError as err:
        raise HTTPException(400, str(err)) from err

    chunks = chunk_document(doc, strategy, size, overlap)
    doc_id = doc_id or hashlib.sha256(data).hexdigest()[:16]
    config = config_id(strategy, size, overlap)
    saved = save and save_chunks(doc_id, config, chunks)

    return {
        "doc_id": doc_id,
        "filename": file.filename,
        "page_count": doc.page_count,
        "empty_pages": doc.empty_pages,
        "stripped_lines": doc.stripped_lines,  # running headers/footers removed before chunking
        "config_id": config,
        "chunk_count": len(chunks),
        "avg_words": round(sum(c.word_count for c in chunks) / len(chunks), 1) if chunks else 0,
        "saved": saved,
        "preview": [c.to_dict() for c in chunks[:3]],
    }
