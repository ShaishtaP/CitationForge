// The evaluation screen's logic, with no React in it, so it can be tested with plain Node.
import { abstainLabel } from './utils.js'

// Three colours stay easy to tell apart (colour-blind readers included), so compare up to three runs.
export const MAX_COMPARED = 3

// "hybrid · 5 passages · gate 3 on": the settings that make one run different from another.
export function runLabel(run) {
  const { mode, k, checkSupport } = run.settings
  return `${mode} · ${k} passages · gate 3 ${checkSupport ? 'on' : 'off'}`
}

export function runDate(run) {
  return new Date(run.startedAt).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })
}

export const percent = (v) => (v == null ? '–' : `${Math.round(v * 100)}%`)
export const seconds = (ms) => (ms == null ? '–' : `${(ms / 1000).toFixed(1)} s`)
const count = (v) => (v == null ? '–' : Math.round(v).toLocaleString())

// One row of the table per metric. `better` says which direction wins.
export const METRICS = [
  {
    key: 'recall',
    name: 'Right page found',
    hint: 'Recall: a passage from the answer’s page reached the AI',
    value: (s) => s.recallAtK,
    format: percent,
    better: 'high',
  },
  {
    key: 'abstention',
    name: 'Right decision to answer or refuse',
    hint: 'Abstention accuracy, over all questions',
    value: (s) => s.abstentionAccuracy,
    format: percent,
    better: 'high',
  },
  {
    key: 'support',
    name: 'Citations that back their sentence',
    hint: 'Citation support rate, judged by a second model before bad ones are removed',
    value: (s) => s.citationSupportRate,
    format: percent,
    better: 'high',
  },
  {
    key: 'falseAnswers',
    name: 'Answered but should have refused',
    hint: 'The dangerous mistake: a possible made-up answer',
    value: (s) => s.falseAnswers,
    format: count,
    better: 'low',
  },
  {
    key: 'falseRefusals',
    name: 'Refused but could have answered',
    hint: 'Safe, but unhelpful',
    value: (s) => s.falseRefusals,
    format: count,
    better: 'low',
  },
  {
    key: 'median',
    name: 'Typical time per question',
    hint: 'Median: half the questions were faster',
    value: (s) => s.latencyMs?.median,
    format: seconds,
    better: 'low',
  },
  {
    key: 'p95',
    name: 'Slow time per question',
    hint: '95th percentile: only 1 in 20 was slower',
    value: (s) => s.latencyMs?.p95,
    format: seconds,
    better: 'low',
  },
  {
    key: 'tokens',
    name: 'Tokens per question',
    hint: 'The AI’s unit of work: more tokens use up the free limits sooner',
    value: (s) => s.tokens?.perQuestion,
    format: (v) => count(v == null ? null : Math.round(v / 10) * 10), // to the nearest 10: 3 tokens isn't a win
    better: 'low',
  },
  {
    key: 'cost',
    name: 'Cost at example paid prices',
    hint: 'The whole run. It really cost $0, on the free tier',
    value: (s) => s.estimatedCostUsd?.atExamplePrices,
    format: (v) => (v == null ? '–' : `$${v.toFixed(3)}`),
    better: 'low',
  },
]

// Which columns win a row. Compares what's *shown*: 93.1% and 92.9% both read "93%", so neither wins.
// Nobody wins when all runs tie or only one has a value.
export function bestColumns(metric, runs) {
  const values = runs.map((r) => metric.value(r.summary))
  const known = values.filter((v) => v != null)
  if (known.length < 2) return []
  const target = metric.format(metric.better === 'high' ? Math.max(...known) : Math.min(...known))
  const winners = values.flatMap((v, i) => (v != null && metric.format(v) === target ? [i] : []))
  return winners.length === known.length ? [] : winners
}

// What happened to one question, and whether that's a problem worth looking at.
export function diagnose(row) {
  if (row.error) {
    return { type: 'error', label: 'Error', why: `The question couldn’t be asked: ${row.error}` }
  }
  if (!row.answerable) {
    if (row.abstained) return { type: 'ok', label: 'Refused, correctly', why: abstainLabel(row.abstainReason) }
    return {
      type: 'falseAnswer',
      label: 'Should have refused',
      why: 'The manuals don’t answer this question, but the assistant answered anyway.',
    }
  }
  if (row.abstained) {
    const cause = row.foundPage
      ? 'The right page was found, so search worked. A later gate was too strict.'
      : 'Search didn’t find the right page, so the AI had nothing to answer from.'
    return { type: 'falseRefusal', label: 'Should have answered', why: `${cause} ${abstainLabel(row.abstainReason)}.` }
  }
  const removed = row.support?.claims?.filter((c) => !c.supported).length ?? 0
  if (removed > 0) {
    return {
      type: 'removed',
      label: 'Sentence removed',
      why: `Answered, but gate 3 took out ${removed} ${removed === 1 ? 'sentence' : 'sentences'} the cited pages didn’t back.`,
    }
  }
  if (!row.foundPage) {
    return {
      type: 'missedPage',
      label: 'Expected page not found',
      why: 'Answered from another page than the answer key lists. It can still be right: manuals repeat facts.',
    }
  }
  return { type: 'ok', label: 'Answered', why: 'The right page was found and the answer kept its citations.' }
}

// Worst first, so the list opens on what matters.
export const PROBLEM_TYPES = ['falseAnswer', 'falseRefusal', 'error', 'removed', 'missedPage']

function rank(row) {
  const i = PROBLEM_TYPES.indexOf(row.diagnosis.type)
  return i === -1 ? PROBLEM_TYPES.length : i
}

export function withDiagnosis(results) {
  return results
    .map((row) => ({ ...row, diagnosis: diagnose(row) }))
    .sort((a, b) => rank(a) - rank(b)) // sort keeps the original order within a group
}

// The compared runs sit in fixed slots, and the slot decides the colour. Unticking one run
// must not change the colour of the others.
export function toggleSlot(slots, runId) {
  if (slots.includes(runId)) return slots.map((id) => (id === runId ? null : id))
  const free = slots.indexOf(null)
  return free === -1 ? slots : slots.map((id, i) => (i === free ? runId : id))
}

export function firstSlots(runs) {
  return Array.from({ length: MAX_COMPARED }, (_, i) => runs[i]?.runId ?? null)
}
