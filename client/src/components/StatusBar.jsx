// One line that says whether the app is ready, and what to do if it isn't.
export default function StatusBar({ status, health, retrievalAwake, onRetry }) {
  let kind = 'busy'
  let text = 'Connecting to the server…'

  if (status === 'waking') text = 'Waking up the free server. This can take up to a minute…'
  if (status === 'offline') {
    kind = 'offline'
    text = "Can't reach the server."
  }
  if (status === 'online') {
    if (health.database !== 'connected') {
      kind = 'offline'
      text = `The database is ${health.database}, so documents and history are unavailable.`
    } else if (retrievalAwake === false) {
      text = 'Waking up the answering service. The first answer may take a minute or two…'
    } else if (retrievalAwake) {
      kind = 'online'
      text = 'Ready'
    } else {
      text = 'Checking the answering service…'
    }
  }

  return (
    <div className={`status status-${kind}`} role="status">
      <span className="dot" />
      {text}
      {status === 'offline' && (
        <button type="button" className="link-button" onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  )
}
