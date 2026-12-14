import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, pretty, when } from '../api.js'

export default function MessageView() {
  const { id } = useParams()
  const [message, setMessage] = useState(null)
  const [labels, setLabels] = useState([])
  const [draft, setDraft] = useState('')
  const [busy, setBusy] = useState('')
  const [note, setNote] = useState('')
  const [error, setError] = useState('')

  async function load() {
    try {
      const m = await api.getMessage(id)
      setMessage(m)
      setDraft(m.reply?.final_text || m.reply?.draft_text || '')
      setError('')
    } catch (e) {
      setError(e.message)
    }
  }

  useEffect(() => {
    load()
    api.labels().then(setLabels).catch(() => {})
  }, [id])

  async function run(what, fn) {
    setBusy(what)
    setError('')
    setNote('')
    try {
      await fn()
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy('')
    }
  }

  const makeDraft = () =>
    run('draft', async () => {
      const result = await api.draft(id)
      setDraft(result.draft_text)
      setNote(result.cached ? 'Saved draft reused (no new LLM call).' : 'Draft written by the LLM. Check it before sending.')
    })

  const changeLabel = (label) =>
    run('label', async () => {
      await api.correctLabel(id, label)
      setMessage(await api.getMessage(id)) // refresh the type and FAQ, keep what the agent has typed
      setNote('Query type updated. Draft again to use the FAQ for the new type.')
    })

  const send = () =>
    run('send', async () => {
      await api.sendReply(id, draft)
      await load()
      setNote('Reply sent. Status is now "replied".')
    })

  if (error && !message) return <p className="error">{error}</p>
  if (!message) return <p className="muted">Loading…</p>

  const replied = message.status === 'replied'
  const unclassified = !labels.includes(message.predicted_label) && labels.length > 0

  return (
    <section className="detail">
      <Link to="/" className="back">← Inbox</Link>

      <div className="card">
        <div className="meta">
          <span className={`pill ${message.status}`}>{message.status}</span>
          <span className="muted small">#{message.id} · {when(message.created_at)}</span>
        </div>
        <p className="message-text">{message.text}</p>

        <div className="classification">
          <div>
            <span className="muted small">Query type</span>
            <strong>{pretty(message.predicted_label)}</strong>
            <span className="muted small"> · model confidence {Math.round(message.confidence * 100)}%</span>
          </div>
          {message.needs_review && !replied && (
            <p className="warning">
              {unclassified
                ? 'The model could not be reached, so this message was not sorted. Please choose the query type.'
                : 'The model is unsure about this one. Please check the query type.'}
            </p>
          )}
          {!replied && labels.length > 0 && (
            <label className="relabel">
              Change type:{' '}
              <select value={message.predicted_label} onChange={(e) => changeLabel(e.target.value)} disabled={!!busy}>
                {unclassified && (
                  <option value={message.predicted_label} disabled>Choose a type…</option>
                )}
                {labels.map((l) => (
                  <option key={l} value={l}>{pretty(l)}</option>
                ))}
              </select>
            </label>
          )}
        </div>
      </div>

      <div className="columns">
        <div className="card reply">
          <h3>Reply</h3>
          {replied ? (
            <>
              <p className="sent-text">{message.reply?.final_text}</p>
              <p className="muted small">Sent {message.reply?.sent_at && when(message.reply.sent_at)}</p>
            </>
          ) : (
            <>
              <textarea rows={10} value={draft} onChange={(e) => setDraft(e.target.value)}
                placeholder="Click “Draft reply”, or write your own." />
              <div className="actions">
                <button onClick={makeDraft} disabled={!!busy} className="secondary">
                  {busy === 'draft' ? 'Drafting…' : 'Draft reply'}
                </button>
                <button onClick={send} disabled={!!busy || !draft.trim()}>
                  {busy === 'send' ? 'Sending…' : 'Approve and send'}
                </button>
              </div>
            </>
          )}
          {note && <p className="note">{note}</p>}
          {error && <p className="error">{error}</p>}
        </div>

        <aside className="card faq">
          <h3>FAQ for this type</h3>
          {message.faq.length === 0 && <p className="muted">No FAQ entry.</p>}
          {message.faq.map((f) => (
            <div key={f.group}>
              <p className="faq-q">{f.question}</p>
              <p className="small">{f.answer}</p>
            </div>
          ))}
        </aside>
      </div>
    </section>
  )
}
