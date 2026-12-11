import { useEffect, useState } from 'react'
import { listRuns } from '../api.js'
import { firstSlots, MAX_COMPARED, runDate, runLabel, toggleSlot } from '../evaluation.js'
import CompareCharts from './CompareCharts.jsx'
import CompareTable from './CompareTable.jsx'
import RunQuestions from './RunQuestions.jsx'
import './evaluation.css'

// Days 22–23: how well does the assistant do, and which settings do better?
export default function EvaluationPage() {
  const [runs, setRuns] = useState(null) // null = still loading
  const [error, setError] = useState(null)
  const [split, setSplit] = useState('dev')
  const [slots, setSlots] = useState(firstSlots([]))

  useEffect(() => {
    listRuns()
      .then((list) => {
        setRuns(list)
        // Open on the test results once they exist (Day 24): those are the honest final numbers.
        const start = list.some((r) => r.split === 'test') ? 'test' : 'dev'
        setSplit(start)
        setSlots(firstSlots(list.filter((r) => r.split === start)))
      })
      .catch((err) => setError(err.message))
  }, [])

  if (error) {
    return (
      <section className="card">
        <p className="message message-error">{error}</p>
      </section>
    )
  }
  if (!runs) return <section className="card muted">Loading evaluation runs…</section>
  if (runs.length === 0) {
    return (
      <section className="card">
        <h2>No evaluation runs yet</h2>
        <p className="muted small">
          Run one from the <code>retrieval</code> folder: <code>.venv\Scripts\python cli_eval.py --save</code>
        </p>
      </section>
    )
  }

  const inSplit = runs.filter((r) => r.split === split)
  const splits = new Set(runs.map((r) => r.split))
  const full = slots.every(Boolean)
  // Each compared run with its slot number, which picks its colour.
  const compared = slots.flatMap((id, slot) => {
    const run = inSplit.find((r) => r.runId === id)
    return run ? [{ ...run, slot }] : []
  })

  function changeSplit(next) {
    setSplit(next)
    setSlots(firstSlots(runs.filter((r) => r.split === next)))
  }

  return (
    <>
      <section className="card">
        <h2>Compare settings</h2>
        <p className="muted small">
          The same questions, asked with different settings. Some have an answer in the manuals; the others don’t, and
          the assistant should refuse them.
        </p>

        {splits.size > 1 && (
          <label className="small split-choice">
            Question set{' '}
            <select value={split} onChange={(e) => changeSplit(e.target.value)}>
              <option value="dev">Development (used for tuning)</option>
              <option value="test">Test (run once, at the end)</option>
            </select>
          </label>
        )}

        <fieldset className="run-picker">
          <legend className="small muted">Runs to compare (up to {MAX_COMPARED})</legend>
          {inSplit.map((r) => {
            const slot = slots.indexOf(r.runId)
            return (
              <label key={r.runId} className="small">
                <input
                  type="checkbox"
                  checked={slot !== -1}
                  disabled={slot === -1 && full}
                  onChange={() => setSlots((s) => toggleSlot(s, r.runId))}
                />
                <span className={`swatch ${slot === -1 ? '' : `series-${slot + 1}`}`} aria-hidden="true" />
                {runLabel(r)}
                <span className="muted">
                  {runDate(r)} · {r.summary.questions} questions
                </span>
              </label>
            )
          })}
        </fieldset>

        {compared.length > 0 ? (
          <CompareTable runs={compared} />
        ) : (
          <p className="muted small">Tick a run to see its scores.</p>
        )}
      </section>

      {compared.length > 0 && (
        <>
          <CompareCharts runs={compared} />
          <RunQuestions runs={compared} />
        </>
      )}
    </>
  )
}
