import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, pretty, when } from '../api.js'

const FILTERS = [
  { key: 'open', label: 'Open' },
  { key: 'review', label: 'Needs review' },
  { key: 'replied', label: 'Replied' },
  { key: 'all', label: 'All' },
]

export default function Inbox() {
  const [messages, setMessages] = useState([])
  const [filter, setFilter] = useState('open')
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const navigate = useNavigate()

  async function load() {
    try {
      setMessages(await api.listMessages())
      setError('')
    } catch (e) {
      setError(`Could not load messages (${e.message}). Is the backend running?`)
    }
  }

  useEffect(() => {
    load()
  }, [])

  async function addMessage(event) {
    event.preventDefault()
    if (!text.trim()) return
    setBusy(true)
    try {
      const msg = await api.createMessage(text)
      setText('')
      navigate(`/messages/${msg.id}`)
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  const shown = messages.filter((m) => {
    if (filter === 'open') return m.status === 'open'
    if (filter === 'replied') return m.status === 'replied'
    if (filter === 'review') return m.status === 'open' && m.needs_review
    return true
  })
  const count = (key) =>
    messages.filter((m) =>
      key === 'all' ? true : key === 'review' ? m.status === 'open' && m.needs_review : m.status === key,
    ).length

  return (
    <section>
      <form className="card new-message" onSubmit={addMessage}>
        <label htmlFor="new-text">New customer message</label>
        <textarea
          id="new-text"
          rows={3}
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="e.g. I ordered a card two weeks ago and it still hasn't arrived."
        />
        <button type="submit" disabled={busy || !text.trim()}>
          {busy ? 'Sorting…' : 'Add and sort'}
        </button>
      </form>

      {error && <p className="error">{error}</p>}

      <div className="tabs">
        {FILTERS.map((f) => (
          <button key={f.key} className={filter === f.key ? 'tab active' : 'tab'} onClick={() => setFilter(f.key)}>
            {f.label} <span className="count">{count(f.key)}</span>
          </button>
        ))}
      </div>

      {shown.length === 0 ? (
        <p className="muted">No messages here.</p>
      ) : (
        <ul className="inbox">
          {shown.map((m) => (
            <li key={m.id}>
              <Link to={`/messages/${m.id}`} className="row">
                <span className={`pill ${m.status}`}>{m.status}</span>
                <span className="type">
                  {pretty(m.predicted_label)}
                  {m.needs_review && m.status === 'open' && <span className="pill review">needs review</span>}
                </span>
                <span className="snippet">{m.text}</span>
                <span className="muted small">{Math.round(m.confidence * 100)}%</span>
                <span className="muted small">{when(m.created_at)}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
