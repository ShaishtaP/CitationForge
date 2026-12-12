import { useEffect, useState } from 'react'

// A "please wait" line that changes the longer it takes, so a slow free server doesn't look stuck.
// steps: [{ after: seconds, text }], earliest first.
export default function Waiting({ steps }) {
  const [seconds, setSeconds] = useState(0)

  useEffect(() => {
    const timer = setInterval(() => setSeconds((s) => s + 1), 1000)
    return () => clearInterval(timer)
  }, [])

  const { text } = steps.findLast((step) => step.after <= seconds)
  return (
    <p className="waiting muted small" role="status">
      <span className="spinner" aria-hidden="true" />
      {text}
    </p>
  )
}
