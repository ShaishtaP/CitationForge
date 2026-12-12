// Run with: npm test (uses Node's built-in test runner, nothing to install).
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { examplesFor } from '../src/examples.js'
import {
  abstainLabel,
  checkPdfFile,
  formatBytes,
  formatPages,
  MAX_UPLOAD_BYTES,
  splitCitations,
  supportNote,
} from '../src/utils.js'

// A plain object is enough: checkPdfFile only reads name, type and size.
const fakeFile = (name, type, size) => ({ name, type, size })

test('accepts a normal PDF', () => {
  assert.equal(checkPdfFile(fakeFile('manual.pdf', 'application/pdf', 1000)), null)
})

test('accepts a .pdf name even when the browser gives no type', () => {
  assert.equal(checkPdfFile(fakeFile('MANUAL.PDF', '', 1000)), null)
})

test('asks for a file when none is chosen', () => {
  assert.equal(checkPdfFile(null), 'Choose a PDF first.')
})

test('rejects files that are not PDFs', () => {
  assert.equal(checkPdfFile(fakeFile('notes.txt', 'text/plain', 10)), 'That file is not a PDF.')
})

test('rejects PDFs over 20 MB', () => {
  const big = fakeFile('big.pdf', 'application/pdf', MAX_UPLOAD_BYTES + 1)
  assert.equal(checkPdfFile(big), 'PDF is larger than 20 MB.')
})

test('formats sizes for people', () => {
  assert.equal(formatBytes(500), '500 B')
  assert.equal(formatBytes(2048), '2 KB')
  assert.equal(formatBytes(1.5 * 1024 * 1024), '1.5 MB')
})

test('splits an answer into text and citation numbers', () => {
  assert.deepEqual(splitCitations('Boil it [1][3]. Then cool [2]'), [
    { text: 'Boil it ' },
    { cite: 1 },
    { cite: 3 },
    { text: '. Then cool ' },
    { cite: 2 },
  ])
  assert.deepEqual(splitCitations('No citations.'), [{ text: 'No citations.' }])
  assert.deepEqual(splitCitations(''), [])
})

test('formats page ranges', () => {
  assert.equal(formatPages(8, 8), 'p. 8')
  assert.equal(formatPages(8, 9), 'pp. 8–9')
})

test('explains abstain reasons in words', () => {
  assert.match(abstainLabel('low_retrieval_score'), /gate 1/)
  assert.equal(abstainLabel('something_new'), 'something_new')
})

test('explains the citation check (gate 3)', () => {
  const claim = (supported) => ({ text: 'x', supported })
  assert.equal(supportNote(undefined), null) // answers saved before gate 3
  assert.equal(supportNote({ status: 'off' }), null)
  assert.equal(supportNote({ status: 'failed', claims: [] }).ok, false)
  assert.match(supportNote({ status: 'checked', claims: [claim(true)] }).text, /second model/)
  assert.match(supportNote({ status: 'checked', claims: [claim(true), claim(false)] }).text, /1 sentence removed/)
  assert.match(supportNote({ status: 'checked', claims: [claim(false), claim(false)] }).text, /2 sentences removed/)
})

test('example questions only appear when their manual is ready', () => {
  assert.deepEqual(examplesFor([]), [])
  const nist = { filename: 'nist_cybersecurity_framework_2.0.pdf', status: 'ready' }
  assert.equal(examplesFor([{ ...nist, status: 'processing' }]).length, 0)
  const examples = examplesFor([nist])
  assert.equal(examples.length, 2)
  assert.ok(examples.some((e) => e.unanswerable))
})
