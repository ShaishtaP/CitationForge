import { useEffect, useState } from 'react'
import { getRun } from '../api.js'
import { PROBLEM_TYPES, runLabel, withDiagnosis } from '../evaluation.js'
import { formatPages } from '../utils.js'

const MANUALS = { nist: 'NIST Cybersecurity Framework', nasa: 'NASA Systems Engineering Handbook' }
const ICONS = { ok: '✓', falseAnswer: '✕', falseRefusal: '✕', error: '✕', removed: '!', missedPage: '!' }

// Day 23: one run, question by question, so every score can be traced back to what happened.
export default function RunQuestions({ runs }) {
  const [chosen, setChosen] = useState(null)
  const [loaded, setLoaded] = useState({}) // runId -> questions, so switching back is instant
  const [failed, setFailed] = useState(null) // { runId, message }
  const [filter, setFilter] = useState('problems')

  // If the chosen run was unticked above, fall back to the first one.
  const runId = runs.some((r) => r.runId === chosen) ? chosen : runs[0].runId
  const rows = loaded[runId]
  const isLoaded = Boolean(rows)

  useEffect(() => {
    if (isLoaded) return
    getRun(runId)
      .then((run) => setLoaded((all) => ({ ...all, [runId]: withDiagnosis(run.results) })))
      .catch((err) => setFailed({ runId, message: err.message }))
  }, [runId, isLoaded])

  const problems = rows?.filter((r) => PROBLEM_TYPES.includes(r.diagnosis.type)) ?? []
  const shown = filter === 'problems' ? problems : (rows ?? [])
  const error = !rows && failed?.runId === runId ? failed.message : null

  return (
    <section className="card">
      <h2>Question by question</h2>
      <div className="question-controls">
        <label className="small">
          Run{' '}
          <select value={runId} onChange={(e) => setChosen(e.target.value)}>
            {runs.map((r) => (
              <option key={r.runId} value={r.runId}>
                {runLabel(r)}
              </option>
            ))}
          </select>
        </label>
        <label className="small">
          Show{' '}
          <select value={filter} onChange={(e) => setFilter(e.target.value)}>
            <option value="problems">Worth a look{rows ? ` (${problems.length})` : ''}</option>
            <option value="all">All questions{rows ? ` (${rows.length})` : ''}</option>
          </select>
        </label>
      </div>

      {error && <p className="message message-error">{error}</p>}
      {!rows && !error && <p className="muted small">Loading questions…</p>}
      {rows && shown.length === 0 && <p className="muted small">Nothing went wrong in this run.</p>}
      {shown.map((row) => (
        <Question key={`${runId}-${row.id}`} row={row} />
      ))}
    </section>
  )
}

function Question({ row }) {
  const { type, label, why } = row.diagnosis
  return (
    <details className="q">
      <summary>
        <span className={`outcome outcome-${type}`}>
          <span aria-hidden="true">{ICONS[type]}</span> {label}
        </span>
        <span className="q-text">{row.question ?? row.id}</span>
      </summary>

      <div className="q-body">
        <p>
          <strong>What happened:</strong> {why}
        </p>
        {row.answer && (
          <p>
            <strong>Reply:</strong> {row.answer}
          </p>
        )}

        <p className="small">
          <strong>Answer key:</strong>{' '}
          {row.answerable
            ? `${MANUALS[row.doc] ?? row.doc}, page ${row.expectedPages?.join(', ')}. It says: ${row.expectedFacts?.map((f) => `“${f}”`).join(', ')}`
            : 'the manuals don’t answer this, so the right reply is to refuse.'}
        </p>

        {row.passagePages?.length > 0 && (
          <p className="small">
            <strong>Pages the search found:</strong>{' '}
            {row.passagePages.map(([doc, start, end]) => `${doc.toUpperCase()} ${formatPages(start, end)}`).join(', ')}
          </p>
        )}

        {row.support?.claims?.length > 0 && (
          <>
            <strong className="small">Citation check, sentence by sentence</strong>
            <ul className="verdicts small">
              {row.support.claims.map((c, i) => (
                <li key={i}>
                  <span className={c.supported ? 'verdict-ok' : 'verdict-bad'}>
                    {c.supported ? '✓ Backed' : '✕ Not backed'}
                  </span>{' '}
                  {c.text} <span className="muted">{c.reason}</span>
                </li>
              ))}
            </ul>
          </>
        )}

        <p className="muted small">
          {row.id}
          {row.topScore != null && ` · best match ${row.topScore.toFixed(2)}`}
          {row.latencyMs && ` · ${(row.latencyMs.total / 1000).toFixed(1)} s`}
          {row.promptTokens != null && ` · ${(row.promptTokens + row.completionTokens).toLocaleString()} tokens`}
        </p>
      </div>
    </details>
  )
}
