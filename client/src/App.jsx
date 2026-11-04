import { useEffect, useState } from 'react'
import { getHealth } from './api.js'
import './App.css'

function App() {
  // 'checking' -> 'online' or 'offline'
  const [status, setStatus] = useState('checking')
  const [serverTime, setServerTime] = useState(null)

  // Runs once when the page loads: ask the server if it's alive.
  useEffect(() => {
    getHealth()
      .then((data) => {
        setStatus('online')
        setServerTime(data.time)
      })
      .catch(() => setStatus('offline'))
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
        {status === 'online' && `Server online (${new Date(serverTime).toLocaleTimeString()})`}
        {status === 'offline' && 'Server offline. Is the Express server running?'}
      </div>
    </main>
  )
}

export default App
