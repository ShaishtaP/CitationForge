import { useRef, useState } from 'react'
import { uploadDocument } from '../api.js'
import { checkPdfFile } from '../utils.js'
import Waiting from './Waiting.jsx'

const WAITING_STEPS = [
  { after: 0, text: 'Uploading and reading the PDF…' },
  { after: 10, text: 'Preparing it for search. A 300-page manual takes a minute or two…' },
  { after: 90, text: 'Still working. The free services are slow with big files…' },
]

// Pick a PDF, optionally give it a title, send it to Express.
// onUploaded() lets the parent refresh the documents list afterwards.
export default function UploadForm({ onUploaded }) {
  const [file, setFile] = useState(null)
  const [title, setTitle] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState(null) // { kind: 'ok' | 'error', text }
  const fileInput = useRef(null)

  async function handleSubmit(event) {
    event.preventDefault() // stop the browser from reloading the page (a form's default)

    const problem = checkPdfFile(file)
    if (problem) return setMessage({ kind: 'error', text: problem })

    setBusy(true)
    setMessage(null)
    try {
      const doc = await uploadDocument(file, title.trim())
      setMessage({
        kind: 'ok',
        text: doc.duplicate
          ? `"${doc.title}" was already uploaded.`
          : `"${doc.title}" is ready: ${doc.pageCount} pages, ${doc.chunkCount} chunks.`,
      })
      // Clear the form for the next upload. A file input can only be cleared through the DOM.
      setFile(null)
      setTitle('')
      fileInput.current.value = ''
    } catch (err) {
      setMessage({ kind: 'error', text: err.message })
    } finally {
      setBusy(false)
      onUploaded?.() // refresh the list, also after a failure (it then shows "failed")
    }
  }

  return (
    <form className="card upload" onSubmit={handleSubmit}>
      <h2>Upload a PDF</h2>
      <p className="muted small">
        This is a shared demo without accounts: everyone can see and ask about what you upload, so don't use
        private files.
      </p>

      <label>
        PDF file (up to 20 MB and 400 pages, with real text rather than scans)
        <input
          ref={fileInput}
          type="file"
          accept="application/pdf,.pdf"
          onChange={(e) => setFile(e.target.files[0] || null)}
          disabled={busy}
        />
      </label>

      <label>
        Title (optional, defaults to the file name)
        <input
          type="text"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          maxLength={120}
          placeholder="e.g. NIST Cybersecurity Framework"
          disabled={busy}
        />
      </label>

      <button type="submit" disabled={busy || !file}>
        {busy ? 'Uploading…' : 'Upload'}
      </button>

      {busy && <Waiting steps={WAITING_STEPS} />}
      {message && <p role="status" className={`message message-${message.kind}`}>{message.text}</p>}
    </form>
  )
}
