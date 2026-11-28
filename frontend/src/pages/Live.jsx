import { useEffect, useState } from 'react'
import { api, mediaUrl } from '../api'
import { EventCard } from './Events'

const MODES = [
  { id: 'home', label: '🏠 Home', hint: 'Family is in: lower severity' },
  { id: 'away', label: '🚪 Away', hint: 'Nobody home: higher severity' },
  { id: 'night', label: '🌙 Night', hint: 'Sleeping: normal severity' },
]

export default function Live() {
  const [mode, setMode] = useState(null)
  const [recent, setRecent] = useState([])
  const [msg, setMsg] = useState('')

  useEffect(() => {
    api('/settings').then((s) => setMode(s.home_mode)).catch(() => {})
    const load = () => api('/events?limit=4').then((r) => setRecent(r.items)).catch(() => {})
    load()
    const t = setInterval(load, 5000)          // new events appear without refreshing
    return () => clearInterval(t)
  }, [])

  async function changeMode(m) {
    await api('/settings', { method: 'PUT', body: { home_mode: m } })
    setMode(m)
    setMsg(`Mode set to ${m}. The camera applies it within 3 seconds.`)
    setTimeout(() => setMsg(''), 4000)
  }

  return (
    <div>
      <h2>Live camera</h2>
      <div className="live-grid">
        <div className="card live-card">
          <img className="live" src={mediaUrl('/live')} alt="Live camera feed" />
          <p className="muted small">If the picture is blank, start the camera pipeline (python -m app.main).</p>
        </div>
        <div>
          <div className="card">
            <h3>Home mode</h3>
            <div className="modes">
              {MODES.map((m) => (
                <button key={m.id} className={mode === m.id ? 'mode active' : 'mode'} onClick={() => changeMode(m.id)}>
                  {m.label}<span>{m.hint}</span>
                </button>
              ))}
            </div>
            {msg && <div className="ok">{msg}</div>}
          </div>
          <h3>Latest events</h3>
          {recent.length === 0 && <p className="muted">No events yet.</p>}
          {recent.map((e) => <EventCard key={e.id} e={e} compact />)}
        </div>
      </div>
    </div>
  )
}
