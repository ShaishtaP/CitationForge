import { useCallback, useEffect, useState } from 'react'
import { getHealth, listDocuments } from './api.js'
import ChatPanel from './components/ChatPanel.jsx'
import DocumentList from './components/DocumentList.jsx'
import UploadForm from './components/UploadForm.jsx'
import './App.css'

function App() {
  // 'checking' -> ('waking' ->) 'online' or 'offline'
  const [status, setStatus] = useState('checking')
  const [health, setHealth] = useState(null)

  // The documents list lives here (not inside DocumentList) so that the upload form
  // can ask for a refresh after an upload.
  const [documents, setDocuments] = useState([])
  const [docsError, setDocsError] = useState(null)
  // true until the first answer arrives, so an empty list says "Loading…", not "No documents".
  const [docsLoading, setDocsLoading] = useState(true)

  // Runs once when the page loads: ask the server if it's alive.
  useEffect(() => {
    // Free hosting puts the server to sleep; if it's slow to answer, say so.
    const wakingTimer = setTimeout(() => setStatus('waking'), 3000)

    getHealth()
      .then((data) => {
        setStatus('online')
        setHealth(data)
      })
      .catch(() => setStatus('offline'))
      .finally(() => clearTimeout(wakingTimer))

    return () => clearTimeout(wakingTimer)
  }, [])

  // useCallback keeps the same function between renders, so the effect below runs only once.
  const refreshDocuments = useCallback(() => {
    listDocuments()
      .then((docs) => {
        setDocuments(docs)
        setDocsError(null)
      })
      .catch((err) => setDocsError(err.message)) // e.g. "Database not connected…"
      .finally(() => setDocsLoading(false))
  }, [])

  // Load the list once the server is known to be online.
  useEffect(() => {
    if (status === 'online') refreshDocuments()
  }, [status, refreshDocuments])

  return (
    <main className="page">
      <h1>CitationForge</h1>
      <p className="tagline">
        A document assistant that answers with evidence and abstains when support is missing.
      </p>

      <div className={`status status-${status}`}>
        <span className="dot" />
        {status === 'checking' && 'Connecting to server…'}
        {status === 'waking' && 'Waking up the free server, this can take up to a minute…'}
        {status === 'online' && `Server online (${new Date(health.time).toLocaleTimeString()})`}
        {status === 'offline' && 'Server offline. Is the Express server running?'}
      </div>

      {status === 'online' && (
        <div className={`status status-${health.database === 'connected' ? 'online' : 'offline'}`}>
          <span className="dot" />
          Database: {health.database}
        </div>
      )}

      {status === 'online' && (
        <>
          <ChatPanel documents={documents} />
          <UploadForm onUploaded={refreshDocuments} />
          <DocumentList documents={documents} error={docsError} loading={docsLoading} />
        </>
      )}
    </main>
  )
}

export default App
