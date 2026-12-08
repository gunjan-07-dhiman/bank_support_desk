import { useEffect, useState } from 'react'
import { api, pretty } from '../api.js'

// Stretch page: how many messages of each type arrived each day.
export default function Stats() {
  const [rows, setRows] = useState([])
  const [error, setError] = useState('')

  useEffect(() => {
    api.dailyStats().then(setRows).catch((e) => setError(e.message))
  }, [])

  const days = [...new Set(rows.map((r) => r.day))].sort().reverse()
  const totals = {}
  rows.forEach((r) => (totals[r.label] = (totals[r.label] || 0) + r.count))
  const topTypes = Object.entries(totals).sort((a, b) => b[1] - a[1])
  const max = Math.max(1, ...topTypes.map(([, n]) => n))

  return (
    <section>
      <h2>Messages per type per day</h2>
      <p className="muted small">Days are counted in UTC (India time minus 5½ hours).</p>
      {error && <p className="error">{error}</p>}
      {rows.length === 0 && !error && <p className="muted">No messages yet.</p>}

      {topTypes.length > 0 && (
        <div className="card">
          <h3>All days</h3>
          <ul className="bars">
            {topTypes.map(([label, n]) => (
              <li key={label}>
                <span className="bar-label">{pretty(label)}</span>
                <span className="bar" style={{ width: `${(n / max) * 100}%` }} />
                <span className="bar-value">{n}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {days.map((day) => {
        const dayRows = rows.filter((r) => r.day === day).sort((a, b) => b.count - a.count)
        const total = dayRows.reduce((s, r) => s + r.count, 0)
        return (
          <div className="card" key={day}>
            <h3>
              {day} <span className="muted small">· {total} messages</span>
            </h3>
            <table>
              <tbody>
                {dayRows.map((r) => (
                  <tr key={r.label}>
                    <td>{pretty(r.label)}</td>
                    <td className="num">{r.count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )
      })}
    </section>
  )
}
