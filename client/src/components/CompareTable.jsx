import { bestColumns, METRICS, runDate, runLabel } from '../evaluation.js'

// Metrics down the side, runs across the top, so each row reads as one comparison.
export default function CompareTable({ runs }) {
  const sizes = runs.map((r) => r.summary.questions)
  const fewest = Math.min(...sizes)
  const sameSize = new Set(sizes).size === 1

  return (
    <>
      {/* The wrapper scrolls sideways on phones, so the page itself doesn't. */}
      <div className="table-wrap" tabIndex={0} role="region" aria-label="Comparison of runs">
        <table className="compare">
          <thead>
            <tr>
              <th scope="col">Metric</th>
              {runs.map((r) => (
                <th key={r.runId} scope="col">
                  <span className={`swatch series-${r.slot + 1}`} aria-hidden="true" /> {runLabel(r)}
                  <div className="muted small">{runDate(r)}</div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {METRICS.map((m) => {
              const best = bestColumns(m, runs)
              return (
                <tr key={m.key}>
                  <th scope="row">
                    {m.name}
                    <div className="muted small">{m.hint}</div>
                  </th>
                  {runs.map((r, i) => (
                    <td key={r.runId} className={best.includes(i) ? 'best' : ''}>
                      {m.format(m.value(r.summary))}
                      {best.includes(i) && <span className="best-tag">best</span>}
                    </td>
                  ))}
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <p className="muted small">
        “–” means that run didn’t measure it. With {fewest} questions, a single question moves a score by{' '}
        {Math.round(100 / fewest)} points or more, so treat small differences as ties.
        {!sameSize && ' These runs used different numbers of questions, so they aren’t directly comparable.'}
      </p>
    </>
  )
}
