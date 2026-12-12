import { formatBytes } from '../utils.js'

// Shows the uploaded documents. The parent (App) loads them and passes them in,
// so the upload form and the list can share one copy of the data.
export default function DocumentList({ documents, error, loading }) {
  return (
    <section className="card">
      <h2>Documents</h2>

      {error && <p className="message message-error">{error}</p>}
      {!error && loading && documents.length === 0 && <p className="muted">Loading documents…</p>}
      {!error && !loading && documents.length === 0 && (
        <p className="muted">No documents yet. Upload a PDF above.</p>
      )}

      {documents.length > 0 && (
        <ul className="doc-list">
          {documents.map((doc) => (
            <li key={doc.docId} className="doc">
              <div>
                <strong>{doc.title}</strong>
                <div className="muted small">
                  {doc.filename} · {formatBytes(doc.size)}
                  {doc.status === 'ready' && ` · ${doc.pageCount} pages · ${doc.chunkCount} chunks`}
                  {' · '}
                  {new Date(doc.createdAt).toLocaleString()}
                </div>
                {doc.status === 'failed' && doc.error && (
                  <div className="message-error small">{doc.error}</div>
                )}
              </div>
              <span className={`badge badge-${doc.status}`}>{doc.status}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
