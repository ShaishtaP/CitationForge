// Small helpers with no React in them, so they can be tested with plain Node (npm test).

// Same limit as Express and Python. Checking it here too means the user hears "too big"
// straight away instead of after uploading 50 MB.
export const MAX_UPLOAD_BYTES = 20 * 1024 * 1024

// Returns an error message, or null if the file looks fine to send.
// The server still checks the real file contents; this is only a quick early check.
export function checkPdfFile(file) {
  if (!file) return 'Choose a PDF first.'
  const looksLikePdf = file.type === 'application/pdf' || /\.pdf$/i.test(file.name)
  if (!looksLikePdf) return 'That file is not a PDF.'
  if (file.size > MAX_UPLOAD_BYTES) return 'PDF is larger than 20 MB.'
  return null
}

// 1536000 -> "1.5 MB": easier to read than a raw byte count.
export function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

// "Boil it [1][3]." -> [{text: "Boil it "}, {cite: 1}, {cite: 3}, {text: "."}]
// The chat turns each {cite} into a clickable number that highlights its source.
export function splitCitations(answer) {
  const parts = []
  let last = 0
  for (const match of answer.matchAll(/\[(\d+)\]/g)) {
    if (match.index > last) parts.push({ text: answer.slice(last, match.index) })
    parts.push({ cite: Number(match[1]) })
    last = match.index + match[0].length
  }
  if (last < answer.length) parts.push({ text: answer.slice(last) })
  return parts
}

// 8, 8 -> "p. 8"   8, 9 -> "pp. 8–9"
export function formatPages(start, end) {
  return start === end ? `p. ${start}` : `pp. ${start}–${end}`
}

// Why the assistant didn't answer, in words (matches Python's abstain reasons).
const ABSTAIN_LABELS = {
  no_passages: 'No documents to search',
  low_retrieval_score: 'Nothing relevant found (gate 1: search score too low)',
  insufficient_evidence: 'Passages not enough (gate 2: the AI found no support)',
  no_valid_citations: 'Answer had no valid citations',
  unsupported_citations: "Cited pages didn't back the answer (gate 3)",
}

export function abstainLabel(reason) {
  return ABSTAIN_LABELS[reason] ?? reason
}

// Gate 3 in words, for under an answer. Returns null when there's nothing to say
// (older answers saved before gate 3 existed, or the check is switched off).
export function supportNote(support) {
  if (support?.status === 'failed') {
    return { ok: false, text: 'Citations not checked: the checking model was busy.' }
  }
  if (support?.status !== 'checked') return null
  const removed = support.claims.filter((c) => !c.supported).length
  if (removed === 0) return { ok: true, text: 'Citations checked by a second model.' }
  return {
    ok: true,
    text: `Citations checked: ${removed} ${removed === 1 ? 'sentence' : 'sentences'} removed because the cited pages didn't back ${removed === 1 ? 'it' : 'them'}.`,
  }
}
