import { useEffect, useRef, useState } from 'react'
import { askQuestion, getConversation } from '../api.js'
import AnswerCard from './AnswerCard.jsx'

// The browser remembers the current chat's id, so a page refresh shows it again
// (when the database is connected). Storage can be blocked, so every access is guarded.
const STORAGE_KEY = 'citationforge.conversationId'
function readSavedId() {
  try {
    return localStorage.getItem(STORAGE_KEY)
  } catch {
    return null
  }
}
function saveId(id) {
  try {
    if (id) localStorage.setItem(STORAGE_KEY, id)
    else localStorage.removeItem(STORAGE_KEY)
  } catch {
    // Not saved: the chat still works, it just won't come back after a refresh.
  }
}

export default function ChatPanel({ documents }) {
  const [messages, setMessages] = useState([]) // { id, question, answer?, error? }
  const [conversationId, setConversationId] = useState(readSavedId)
  const [question, setQuestion] = useState('')
  const [selected, setSelected] = useState([]) // docIds to search; empty = all
  const [busy, setBusy] = useState(false)
  const endRef = useRef(null)

  const readyDocs = documents.filter((d) => d.status === 'ready')

  // Once, on page load: bring back the earlier chat if there is one.
  useEffect(() => {
    const id = readSavedId()
    if (!id) return
    getConversation(id)
      .then((history) =>
        setMessages(history.map((m) => ({ id: m._id, question: m.question, answer: m }))),
      )
      .catch(() => {}) // no database yet, or an old id: just start empty
  }, [])

  // Keep the newest message in view.
  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  }, [messages])

  async function handleSubmit(event) {
    event.preventDefault()
    const text = question.trim()
    if (!text || busy) return

    const id = crypto.randomUUID() // a key for React's list, until the server's answer arrives
    setMessages((list) => [...list, { id, question: text }])
    setQuestion('')
    setBusy(true)
    try {
      const reply = await askQuestion(text, { docIds: selected, conversationId })
      setConversationId(reply.conversationId)
      saveId(reply.conversationId)
      setMessages((list) => list.map((m) => (m.id === id ? { ...m, answer: reply } : m)))
    } catch (err) {
      // e.g. "GROQ_API_KEY is not set": show it next to the question it belongs to.
      setMessages((list) => list.map((m) => (m.id === id ? { ...m, error: err.message } : m)))
    } finally {
      setBusy(false)
    }
  }

  function newChat() {
    setMessages([])
    setConversationId(null)
    saveId(null)
  }

  function toggleDoc(docId) {
    setSelected((ids) => (ids.includes(docId) ? ids.filter((x) => x !== docId) : [...ids, docId]))
  }

  return (
    <section className="card chat">
      <div className="chat-head">
        <h2>Ask the documents</h2>
        {messages.length > 0 && (
          <button type="button" className="link-button" onClick={newChat} disabled={busy}>
            New chat
          </button>
        )}
      </div>

      {readyDocs.length > 1 && (
        <fieldset className="doc-filter">
          <legend className="small muted">Search in (none ticked = all documents)</legend>
          {readyDocs.map((d) => (
            <label key={d.docId} className="small">
              <input type="checkbox" checked={selected.includes(d.docId)} onChange={() => toggleDoc(d.docId)} />
              {d.title}
            </label>
          ))}
        </fieldset>
      )}

      <div className="messages">
        {messages.length === 0 && (
          <p className="muted small">
            Ask something the documents cover. Every answer cites its pages, and the assistant says so
            when the documents don't support an answer.
          </p>
        )}
        {messages.map((m) => (
          <div key={m.id} className="exchange">
            <div className="question">{m.question}</div>
            {m.answer && <AnswerCard message={m.answer} />}
            {m.error && <p className="message message-error">{m.error}</p>}
            {!m.answer && !m.error && <p className="muted small">Searching the documents…</p>}
          </div>
        ))}
        <div ref={endRef} />
      </div>

      <form className="ask" onSubmit={handleSubmit}>
        <textarea
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => {
            // Enter sends, Shift+Enter makes a new line (like most chat apps).
            if (e.key === 'Enter' && !e.shiftKey) handleSubmit(e)
          }}
          placeholder="e.g. What are the six Functions of the Cybersecurity Framework?"
          rows={2}
          maxLength={1000}
          disabled={busy}
          aria-label="Your question"
        />
        <button type="submit" disabled={busy || !question.trim()}>
          {busy ? 'Thinking…' : 'Ask'}
        </button>
      </form>
    </section>
  )
}
