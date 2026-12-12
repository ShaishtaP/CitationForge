import { useRef, useState } from 'react'
import { abstainLabel, formatPages, splitCitations, supportNote } from '../utils.js'

// One answer: text with clickable [n] citations, the cited sources, and a "why" panel.
export default function AnswerCard({ message }) {
  // Which citation number is highlighted (after clicking [n] in the text).
  const [active, setActive] = useState(null)
  const sourceRefs = useRef({}) // citation number -> its source box on the page

  function showSource(n) {
    if (active === n) return setActive(null)
    setActive(n)
    // On a phone the source is often below the screen. 'nearest' does nothing if it's visible.
    sourceRefs.current[n]?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  }

  if (message.abstained) {
    return (
      <div className="answer abstained">
        <div className="abstain-title">Not answered</div>
        <p>{message.answer}</p>
        <p className="muted small">{abstainLabel(message.abstainReason)}</p>
        <WhyPanel message={message} />
      </div>
    )
  }

  const note = supportNote(message.support)

  return (
    <div className="answer">
      <p className="answer-text">
        {splitCitations(message.answer).map((part, i) =>
          part.cite ? (
            <button
              key={i}
              type="button"
              className={`cite ${active === part.cite ? 'cite-active' : ''}`}
              onClick={() => showSource(part.cite)}
              aria-label={`Show source ${part.cite}`}
            >
              {part.cite}
            </button>
          ) : (
            <span key={i}>{part.text}</span>
          ),
        )}
      </p>

      {note && (
        <p className={`small ${note.ok ? 'check-ok' : 'check-warn'}`}>
          <span aria-hidden="true">{note.ok ? '✓' : '!'}</span> {note.text}
        </p>
      )}

      <div className="sources">
        {message.citations.map((c) => (
          <div
            key={c.n}
            ref={(el) => {
              sourceRefs.current[c.n] = el
            }}
            className={`source ${active === c.n ? 'source-active' : ''}`}
          >
            <div className="source-head">
              <span className="cite cite-static">{c.n}</span>
              <strong>{c.title}</strong>
              <span className="muted small">{formatPages(c.pageStart, c.pageEnd)}</span>
            </div>
            <p className="snippet">{c.text}</p>
          </div>
        ))}
      </div>

      <WhyPanel message={message} />
    </div>
  )
}

// Day 12: everything the AI saw and the numbers behind the decision, folded away by default.
function WhyPanel({ message }) {
  const cited = new Set(message.citations.map((c) => c.n))
  const { topScore, minScore } = message
  // Show the best score against the "too weak to answer" line as a simple bar.
  const percent = (score) => `${Math.max(0, Math.min(1, score ?? 0)) * 100}%`

  return (
    <details className="why">
      <summary>Why this answer?</summary>

      {topScore != null && (
        <div className="score-row">
          <span className="small">
            Best match {topScore.toFixed(2)} · must reach {minScore.toFixed(2)} to answer
          </span>
          <div className="score-bar" aria-hidden="true">
            <div
              className={`score-fill ${topScore >= minScore ? 'score-pass' : 'score-fail'}`}
              style={{ width: percent(topScore) }}
            />
            <div className="score-line" style={{ left: percent(minScore) }} />
          </div>
        </div>
      )}

      <ol className="passages">
        {message.passages.map((p) => (
          <li key={p.n} className={cited.has(p.n) ? 'passage-cited' : ''}>
            <div className="small">
              <strong>[{p.n}]</strong> {p.title} · {formatPages(p.pageStart, p.pageEnd)} · score{' '}
              {p.score.toFixed(2)}
              {cited.has(p.n) && <span className="badge badge-ready">cited</span>}
            </div>
            <p className="snippet">{p.text}</p>
          </li>
        ))}
      </ol>

      <RemovedClaims support={message.support} />

      <p className="muted small">
        {message.model ? `${message.model} · ` : 'No AI call (stopped at gate 1) · '}
        {message.usage.promptTokens + message.usage.completionTokens} tokens ·{' '}
        {Math.round(message.latencyMs.total)} ms
      </p>
    </details>
  )
}

// Day 19: sentences gate 3 took out, with the checking model's reason, so nothing is hidden.
function RemovedClaims({ support }) {
  const removed = support?.claims?.filter((c) => !c.supported) ?? []
  if (removed.length === 0) return null
  return (
    <div className="removed">
      <strong className="small">Removed by the citation check</strong>
      <ul>
        {removed.map((c) => (
          <li key={c.text} className="small">
            <s>{c.text}</s> <span className="muted">{c.reason}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}
