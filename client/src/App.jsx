import { useEffect, useState } from 'react'
import { getHealth } from './api.js'
import './App.css'

function App() {
  // 'checking' -> ('waking' ->) 'online' or 'offline'
  const [status, setStatus] = useState('checking')
  const [health, setHealth] = useState(null)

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
    </main>
  )
}

export default App
