// Talks to the Python retrieval service. Keeping every call in one file means the routes
// never need to know its URL or how it wants the data sent.

// Read the URL when called (not at import time) so tests and .env changes are picked up.
function retrievalUrl() {
  return (process.env.RETRIEVAL_URL || "http://localhost:8000").replace(/\/+$/, "");
}

// The deployed Python service is public, so it only answers callers that know RETRIEVAL_API_KEY.
// Locally the key is usually empty and no header is sent.
function authHeaders() {
  const key = process.env.RETRIEVAL_API_KEY;
  return key ? { "X-API-Key": key } : {};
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
      headers: authHeaders(),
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

// An error that remembers which HTTP status to pass on to the browser.
export class RetrievalError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

// Asks Python's /answer: search, LLM, abstention gates. Returns Python's JSON reply.
export async function askQuestion(question, docIds) {
  let res;
  try {
    res = await fetch(`${retrievalUrl()}/answer`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify({ question, doc_ids: docIds?.length ? docIds : null }),
      signal: AbortSignal.timeout(90_000), // the LLM can be slow on a free tier
    });
  } catch (err) {
    throw new RetrievalError(`Retrieval service unreachable at ${retrievalUrl()} (${err.message})`, 502);
  }

  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    // Keep Python's status: 503 = "add your API key" (fixable), 502 = the LLM failed.
    const detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail ?? "unknown");
    throw new RetrievalError(detail, res.status === 503 ? 503 : 502);
  }
  return body;
}
