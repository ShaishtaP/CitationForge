import { METRICS, percent, runLabel } from '../evaluation.js'

const metricsFor = (...keys) => keys.map((key) => METRICS.find((m) => m.key === key))

// Two charts, because percentages and seconds don't share a scale. The table above has the same numbers.
export default function CompareCharts({ runs }) {
  const slowest = Math.max(1000, ...runs.map((r) => r.summary.latencyMs?.p95 ?? 0))
  const top = Math.ceil(slowest / 2000) * 2000 // an even number of seconds, so the middle tick is whole

  return (
    <section className="card">
      <h2>At a glance</h2>
      <ul className="legend small" aria-label="Colours">
        {runs.map((r) => (
          <li key={r.runId}>
            <span className={`swatch series-${r.slot + 1}`} aria-hidden="true" /> {runLabel(r)}
          </li>
        ))}
      </ul>
      <div className="charts">
        <BarChart
          title="Quality (higher is better)"
          runs={runs}
          metrics={metricsFor('recall', 'abstention', 'support')}
          max={1}
          ticks={[0, 0.5, 1].map(percent)}
        />
        <BarChart
          title="Time per question (lower is better)"
          runs={runs}
          metrics={metricsFor('median', 'p95')}
          max={top}
          ticks={[0, top / 2, top].map((ms) => `${ms / 1000} s`)}
        />
      </div>
    </section>
  )
}

// Horizontal bars in plain HTML and CSS: no chart library to download or learn.
function BarChart({ title, runs, metrics, max, ticks }) {
  return (
    <figure className="chart">
      <figcaption>{title}</figcaption>
      {metrics.map((m) => (
        <div key={m.key} className="bar-group">
          <div className="small">{m.name}</div>
          {runs.map((r) => {
            const value = m.value(r.summary)
            const text = value == null ? 'not measured' : m.format(value)
            return (
              <div
                key={r.runId}
                className="bar-row"
                tabIndex={0}
                role="img"
                aria-label={`${runLabel(r)}, ${m.name}: ${text}`}
              >
                <div className="bar-track">
                  {value != null && (
                    <div className={`bar series-${r.slot + 1}`} style={{ width: `${(value / max) * 100}%` }} />
                  )}
                </div>
                <span className={`bar-value small ${value == null ? 'muted' : ''}`}>{text}</span>
                <span className="tip" aria-hidden="true">
                  <strong>{text}</strong> {runLabel(r)}
                </span>
              </div>
            )
          })}
        </div>
      ))}
      <div className="bar-axis small muted" aria-hidden="true">
        {ticks.map((t) => (
          <span key={t}>{t}</span>
        ))}
      </div>
    </figure>
  )
}
