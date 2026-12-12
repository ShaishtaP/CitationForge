import { useCallback, useEffect, useState } from 'react'
import { getHealth, isRetrievalAwake, listDocuments } from './api.js'
import ChatPanel from './components/ChatPanel.jsx'
import DocumentList from './components/DocumentList.jsx'
import EvaluationPage from './components/EvaluationPage.jsx'
import StatusBar from './components/StatusBar.jsx'
import UploadForm from './components/UploadForm.jsx'
import './App.css'

// Two screens, chosen by the end of the address (#evaluation). The back button and shared
// links then work without adding a routing library.
const readPage = () => (window.location.hash === '#evaluation' ? 'evaluation' : 'ask')

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

function App() {
  const [page, setPage] = useState(readPage)
  useEffect(() => {
    const onChange = () => setPage(readPage())
    window.addEventListener('hashchange', onChange)
    return () => window.removeEventListener('hashchange', onChange)
  }, [])

  // 'checking' -> ('waking' ->) 'online' or 'offline'
  const [status, setStatus] = useState('checking')
  const [health, setHealth] = useState(null)

  // The documents list lives here (not inside DocumentList) so that the upload form
  // can ask for a refresh after an upload.
  const [documents, setDocuments] = useState([])
  const [docsError, setDocsError] = useState(null)
  // true until the first answer arrives, so an empty list says "Loading…", not "No documents".
  const [docsLoading, setDocsLoading] = useState(true)

  // Goes up when "Try again" is clicked, which runs the effect below again.
  const [attempt, setAttempt] = useState(0)

  // When the page loads: ask the server if it's alive.
  useEffect(() => {
    let stopped = false // true once the effect is cleaned up, so late replies are ignored
    // Free hosting puts the server to sleep; if it's slow to answer, say so.
    const wakingTimer = setTimeout(() => setStatus('waking'), 3000)

    async function check() {
      try {
        let data = await getHealth()
        // A server that just woke up answers before it has reached the database. Loading the
        // documents now would fail, so give it up to 20 seconds.
        for (let i = 0; i < 10 && data.database === 'connecting' && !stopped; i++) {
          await sleep(2000)
          data = await getHealth()
        }
        if (stopped) return
        clearTimeout(wakingTimer)
        setHealth(data)
        setStatus('online')
        // Show the page anyway if the database is down, and keep looking: the server retries too.
        while (!stopped && !['connected', 'not configured'].includes(data.database)) {
          await sleep(10_000)
          data = await getHealth()
          if (!stopped) setHealth(data)
        }
      } catch {
        if (!stopped) setStatus('offline')
      }
      clearTimeout(wakingTimer)
    }
    check()

    return () => {
      stopped = true
      clearTimeout(wakingTimer)
    }
  }, [attempt])

  // null = not checked yet. The Python service sleeps separately from the Express server, so
  // wake it while the visitor is still reading, and keep checking until it answers.
  const [retrievalAwake, setRetrievalAwake] = useState(null)
  useEffect(() => {
    if (status !== 'online') return
    let stopped = false
    async function check() {
      while (!stopped) {
        const awake = await isRetrievalAwake().catch(() => false)
        if (stopped) return
        setRetrievalAwake(awake)
        if (awake) return
        await sleep(10_000)
      }
    }
    check()
    return () => {
      stopped = true
    }
  }, [status])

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

  // Load the list once the server is online, and again if the database comes back later.
  const database = health?.database
  useEffect(() => {
    if (status === 'online') refreshDocuments()
  }, [status, database, refreshDocuments])

  // A PDF someone is uploading right now: look again every few seconds until it's done.
  const processing = documents.some((d) => d.status === 'processing')
  useEffect(() => {
    if (!processing) return
    const timer = setInterval(refreshDocuments, 5000)
    return () => clearInterval(timer)
  }, [processing, refreshDocuments])

  return (
    <main className={page === 'evaluation' ? 'page page-wide' : 'page'}>
      <h1>CitationForge</h1>
      <p className="tagline">
        A document assistant that answers with evidence and abstains when support is missing.
      </p>

      <nav className="tabs">
        <a href="#ask" aria-current={page === 'ask' ? 'page' : undefined}>Ask</a>
        <a href="#evaluation" aria-current={page === 'evaluation' ? 'page' : undefined}>Evaluation</a>
      </nav>

      <StatusBar
        status={status}
        health={health}
        retrievalAwake={retrievalAwake}
        onRetry={() => {
          setStatus('checking')
          setAttempt((n) => n + 1)
        }}
      />

      {status === 'online' && page === 'evaluation' && <EvaluationPage />}

      {/* Hidden rather than removed, so a question in progress survives a look at the other tab. */}
      {status === 'online' && (
        <div hidden={page !== 'ask'}>
          <ChatPanel documents={documents} />
          <UploadForm onUploaded={refreshDocuments} />
          <DocumentList documents={documents} error={docsError} loading={docsLoading} />
        </div>
      )}
    </main>
  )
}

export default App
