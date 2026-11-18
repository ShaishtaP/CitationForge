// Talks to the Python retrieval service. Keeping every call in one file means the routes
// never need to know its URL or how it wants the data sent.

// Read the URL when called (not at import time) so tests and .env changes are picked up.
function retrievalUrl() {
  return (process.env.RETRIEVAL_URL || "http://localhost:8000").replace(/\/+$/, "");
}

// Sends a PDF to Python's /ingest, which parses it, splits it into chunks and saves them.
// Returns Python's JSON reply ({ page_count, chunk_count, saved, ... }).
export async function ingestPdf(buffer, filename, docId) {
  // FormData + Blob are built into Node, so no extra library is needed.
  const form = new FormData();
  form.append("file", new Blob([buffer], { type: "application/pdf" }), filename);
  form.append("doc_id", docId);

  let res;
  try {
    res = await fetch(`${retrievalUrl()}/ingest`, {
      method: "POST",
      body: form,
      // Big manuals take a while, and free hosts may need to wake up first.
      signal: AbortSignal.timeout(180_000),
    });
  } catch (err) {
    throw new Error(`Retrieval service unreachable at ${retrievalUrl()} (${err.message})`);
  }

  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    // FastAPI puts its error message in "detail".
    throw new Error(`Retrieval service error ${res.status}: ${body.detail ?? "unknown"}`);
  }
  return body;
}
