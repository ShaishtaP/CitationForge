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
