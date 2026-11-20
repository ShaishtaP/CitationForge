// Run with: npm test (uses Node's built-in test runner, nothing to install).
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { checkPdfFile, formatBytes, MAX_UPLOAD_BYTES } from '../src/utils.js'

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
