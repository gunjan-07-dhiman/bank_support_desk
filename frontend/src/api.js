// Every call to the FastAPI backend goes through here.
const BASE = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/$/, '')

async function request(path, options = {}) {
  const response = await fetch(`${BASE}/api${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  })
  if (!response.ok) {
    let detail = response.statusText
    try {
      const body = await response.json()
      detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail)
    } catch {
      /* not JSON */
    }
    throw new Error(`${response.status}: ${detail}`)
  }
  return response.json()
}

export const api = {
  health: () => request('/health'),
  labels: () => request('/labels'),
  listMessages: (status) => request(`/messages${status ? `?status=${status}` : ''}`),
  getMessage: (id) => request(`/messages/${id}`),
  createMessage: (text) => request('/messages', { method: 'POST', body: JSON.stringify({ text }) }),
  correctLabel: (id, label) => request(`/messages/${id}`, { method: 'PATCH', body: JSON.stringify({ label }) }),
  draft: (id) => request(`/messages/${id}/draft`, { method: 'POST' }),
  sendReply: (id, finalText) =>
    request(`/messages/${id}/reply`, { method: 'POST', body: JSON.stringify({ final_text: finalText }) }),
  dailyStats: () => request('/stats/daily'),
}

export function pretty(label) {
  const text = label.replaceAll('_', ' ').replace('?', '').trim()
  return text.charAt(0).toUpperCase() + text.slice(1).toLowerCase()
}

export function when(iso) {
  // The backend sends UTC; SQLite drops the zone, so add it back.
  const d = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : `${iso}Z`)
  return d.toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
}
