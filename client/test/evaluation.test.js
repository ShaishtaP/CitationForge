import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  bestColumns,
  diagnose,
  firstSlots,
  METRICS,
  PROBLEM_TYPES,
  runLabel,
  toggleSlot,
  withDiagnosis,
} from '../src/evaluation.js'

const metric = (key) => METRICS.find((m) => m.key === key)
const run = (summary) => ({ summary })
const answered = { answerable: true, abstained: false, foundPage: true }

test('labels a run by its settings', () => {
  assert.equal(runLabel({ settings: { mode: 'hybrid', k: 5, checkSupport: true } }), 'hybrid · 5 passages · gate 3 on')
  assert.equal(runLabel({ settings: { mode: 'vector', k: 3 } }), 'vector · 3 passages · gate 3 off') // older runs
})

test('picks the best run, in the right direction', () => {
  assert.deepEqual(bestColumns(metric('recall'), [run({ recallAtK: 0.83 }), run({ recallAtK: 0.93 })]), [1])
  assert.deepEqual(bestColumns(metric('falseAnswers'), [run({ falseAnswers: 0 }), run({ falseAnswers: 2 })]), [0])
})

test('no winner on a tie, a tie after rounding, or a single measured run', () => {
  assert.deepEqual(bestColumns(metric('recall'), [run({ recallAtK: 0.9 }), run({ recallAtK: 0.9 })]), [])
  assert.deepEqual(bestColumns(metric('recall'), [run({ recallAtK: 0.931 }), run({ recallAtK: 0.929 })]), [])
  assert.deepEqual(bestColumns(metric('support'), [run({ citationSupportRate: 0.9 }), run({})]), [])
})

test('every metric copes with a run that did not measure it', () => {
  for (const m of METRICS) assert.equal(m.format(m.value({})), '–')
})

test('diagnoses what happened to a question', () => {
  assert.equal(diagnose(answered).type, 'ok')
  assert.equal(diagnose({ answerable: false, abstained: true, abstainReason: 'low_retrieval_score' }).type, 'ok')
  assert.equal(diagnose({ answerable: false, abstained: false }).type, 'falseAnswer')
  assert.match(diagnose({ answerable: true, abstained: true, foundPage: true }).why, /too strict/)
  assert.match(diagnose({ answerable: true, abstained: true, foundPage: false }).why, /nothing to answer from/)
  assert.equal(diagnose({ ...answered, foundPage: false }).type, 'missedPage')
  assert.equal(diagnose({ ...answered, support: { claims: [{ supported: false }] } }).type, 'removed')
  assert.equal(diagnose({ error: 'Groq error 500' }).type, 'error')
})

test('problems come first, worst at the top', () => {
  const rows = withDiagnosis([
    { id: 'a', ...answered },
    { id: 'b', ...answered, foundPage: false },
    { id: 'c', answerable: false, abstained: false },
  ])
  assert.deepEqual(rows.map((r) => r.id), ['c', 'b', 'a'])
  assert.ok(!PROBLEM_TYPES.includes('ok'))
})

test('a run keeps its colour when another is unticked', () => {
  let slots = firstSlots([{ runId: 'a' }, { runId: 'b' }])
  assert.deepEqual(slots, ['a', 'b', null])
  slots = toggleSlot(slots, 'a')
  assert.deepEqual(slots, [null, 'b', null]) // b stays in slot 2
  slots = toggleSlot(toggleSlot(slots, 'c'), 'd')
  assert.deepEqual(slots, ['c', 'b', 'd'])
  assert.deepEqual(toggleSlot(slots, 'e'), slots) // full: nothing is pushed out
})
