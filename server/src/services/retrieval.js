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

// An error that remembers which HTTP status to pass on to the browser.
export class RetrievalError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

// Calls Python and returns its JSON, or throws a RetrievalError the visitor can understand.
async function callPython(path, options, timeoutMs) {
  let res;
  try {
    res = await fetch(`${retrievalUrl()}${path}`, { ...options, signal: AbortSignal.timeout(timeoutMs) });
  } catch (err) {
    // The address is for us (the log); the visitor needs to know what to do.
    console.error(`Python service at ${retrievalUrl()}${path}: ${err.message}`);
    if (err.name === "TimeoutError") {
      throw new RetrievalError("The document service took too long. Try again in a minute.", 504);
    }
    throw new RetrievalError("The document service is unreachable. Try again in a minute.", 502);
  }

  const body = await res.json().catch(() => null);
  if (res.ok && body) return body;

  // Our own service explains errors in "detail". Without one, the reply came from the free
  // host itself, which answers with a web page while it wakes the service up.
  if (typeof body?.detail !== "string") {
    console.error(`Python service at ${retrievalUrl()}${path}: status ${res.status} without details`);
    throw new RetrievalError("The document service is waking up. Try again in a minute.", 503);
  }
  // 400 and 413 = something about the file or question. 503 = a missing API key.
  // Anything else (e.g. a wrong X-API-Key) is our problem, not the visitor's: 502.
  throw new RetrievalError(body.detail, [400, 413, 503].includes(res.status) ? res.status : 502);
}

// True when Python answers its health check and has its search index ready.
export async function isRetrievalAwake() {
  try {
    const res = await fetch(`${retrievalUrl()}/health`, { signal: AbortSignal.timeout(8_000) });
    const health = await res.json();
    return res.ok && health.status === "ok" && health.search !== "loading";
  } catch {
    return false;
  }
}

// Sends a PDF to Python's /ingest, which parses it, splits it into chunks and saves them.
// Returns Python's JSON reply ({ page_count, chunk_count, saved, ... }).
export async function ingestPdf(buffer, filename, docId) {
  // FormData + Blob are built into Node, so no extra library is needed.
  const form = new FormData();
  form.append("file", new Blob([buffer], { type: "application/pdf" }), filename);
  form.append("doc_id", docId);

  // Big manuals take a while, and free hosts may need to wake up first.
  return callPython("/ingest", { method: "POST", headers: authHeaders(), body: form }, 180_000);
}

// Asks Python's /answer: search, LLM, abstention gates. Returns Python's JSON reply.
export async function askQuestion(question, docIds) {
  const options = {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify({ question, doc_ids: docIds?.length ? docIds : null }),
  };
  return callPython("/answer", options, 90_000); // the LLM can be slow on a free tier
}
