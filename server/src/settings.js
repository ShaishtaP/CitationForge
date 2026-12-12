// Limits that keep the free hosting healthy. Each can be changed in .env (see .env.example).
// Read when called, not at import time, so tests and .env changes are picked up.
function number(name, fallback) {
  const value = Number(process.env[name]);
  return Number.isInteger(value) && value > 0 ? value : fallback;
}

export const maxDocuments = () => number("MAX_DOCUMENTS", 20); // PDFs kept in total
export const questionsPer10Min = () => number("QUESTIONS_PER_10_MIN", 20); // per visitor
export const uploadsPerHour = () => number("UPLOADS_PER_HOUR", 5); // per visitor
