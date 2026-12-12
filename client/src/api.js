// All calls to the backend go through this file.
// In development VITE_API_URL is empty, so "/api/..." goes through the Vite proxy.
// In production (Vercel) we set VITE_API_URL to the Render server's URL.
const API_URL = import.meta.env.VITE_API_URL || ''

// fetch() only fails like this when no reply came at all, and browsers word it cryptically
// ("Failed to fetch"), so say it in plain words.
async function request(url, options) {
  try {
    return await fetch(url, options)
  } catch {
    throw new Error("Couldn't reach the server. Check your connection and try again.")
  }
}

// The server answers errors as JSON like { "error": "..." }. Show that message to the user
// instead of a bare status code, because it says what to fix (e.g. "Set MONGODB_URI").
async function readError(res) {
  try {
    const body = await res.json()
    if (body.error) return body.error
  } catch {
    // Not JSON (e.g. the proxy couldn't reach Express): fall through to the status code.
  }
  return `Something went wrong on the server (${res.status}). Try again in a minute.`
}

export async function getHealth() {
  const res = await request(`${API_URL}/api/health`)
  if (!res.ok) throw new Error(await readError(res))
  return res.json()
}

// GET /api/health/retrieval: is the Python service (search and answers) up? Asking wakes it.
export async function isRetrievalAwake() {
  const res = await request(`${API_URL}/api/health/retrieval`)
  if (!res.ok) return false
  return (await res.json()).awake
}

// GET /api/documents: the uploaded PDFs, newest first.
export async function listDocuments() {
  const res = await request(`${API_URL}/api/documents`)
  if (!res.ok) throw new Error(await readError(res))
  return res.json()
}

// POST /api/documents: send the PDF as a form upload (the same as an HTML <form> would).
// We don't set Content-Type ourselves: the browser adds it with the right "boundary".
export async function uploadDocument(file, title) {
  const form = new FormData()
  form.append('file', file)
  if (title) form.append('title', title)

  const res = await request(`${API_URL}/api/documents`, { method: 'POST', body: form })
  if (!res.ok) throw new Error(await readError(res))
  return res.json()
}

// POST /api/ask: ask about the documents. docIds limits the search (empty = all documents);
// conversationId keeps follow-up questions in the same chat.
export async function askQuestion(question, { docIds = [], conversationId } = {}) {
  const res = await request(`${API_URL}/api/ask`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question, docIds, conversationId }),
  })
  if (!res.ok) throw new Error(await readError(res))
  return res.json()
}

// GET /api/ask?conversationId=...: an earlier chat's messages (needs the database).
export async function getConversation(conversationId) {
  const res = await request(`${API_URL}/api/ask?conversationId=${encodeURIComponent(conversationId)}`)
  if (!res.ok) throw new Error(await readError(res))
  return res.json()
}

// GET /api/evaluations: saved evaluation runs with their scores, newest first.
export async function listRuns() {
  const res = await request(`${API_URL}/api/evaluations`)
  if (!res.ok) throw new Error(await readError(res))
  return res.json()
}

// GET /api/evaluations/:runId: one run with every question.
export async function getRun(runId) {
  const res = await request(`${API_URL}/api/evaluations/${encodeURIComponent(runId)}`)
  if (!res.ok) throw new Error(await readError(res))
  return res.json()
}
