import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, mediaUrl } from '../api'

export const nice = (rule) => rule.replace('_', ' ').replace(/^./, (c) => c.toUpperCase())
export const when = (iso) => new Date(iso).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'medium' })

export function Badge({ sev }) {
  return <span className={`badge ${sev?.toLowerCase()}`}>{sev}</span>
}

export function EventCard({ e, compact }) {
  return (
    <Link to={`/events/${e.id}`} className={`card event-card ${compact ? 'compact' : ''}`}>
      <img src={mediaUrl(e.snapshot_url)} alt="" />
      <div className="event-body">
        <div className="row">
          <Badge sev={e.final_severity} />
          <strong>{nice(e.rule)}</strong>
          {e.zone && <span className="muted">· {e.zone}</span>}
        </div>
        <div className="muted small">{when(e.time)} · {e.camera_id}</div>
        {!compact && e.ai?.summary && <p className="ai">🤖 {e.ai.summary}</p>}
        <div className="row small">
          {e.muted ? <span className="tag">🔕 muted by AI</span> : e.alert_sent ? <span className="tag">📱 sent {e.alert_delay_s?.toFixed(1)}s</span> : null}
          {e.feedback === 'correct' && <span className="tag good">✅ correct</span>}
          {e.feedback === 'false_alarm' && <span className="tag bad">❌ false alarm</span>}
        </div>
      </div>
    </Link>
  )
}

const PAGE = 12

export default function Events() {
  const [data, setData] = useState({ items: [], total: 0 })
  const [f, setF] = useState({ severity: '', rule: '', feedback: '', days: '' })
  const [page, setPage] = useState(0)

  useEffect(() => {
    const params = new URLSearchParams({ limit: PAGE, offset: page * PAGE })
    Object.entries(f).forEach(([k, v]) => v && params.set(k, v))
    const load = () => api(`/events?${params}`).then(setData).catch(() => {})
    load()
    const t = setInterval(load, 5000)
    return () => clearInterval(t)
  }, [f, page])

  const set = (k) => (e) => { setPage(0); setF({ ...f, [k]: e.target.value }) }
  const pages = Math.max(1, Math.ceil(data.total / PAGE))

  return (
    <div>
      <h2>Events <span className="muted">({data.total})</span></h2>
      <div className="filters">
        <select value={f.severity} onChange={set('severity')}>
          <option value="">All severities</option><option>HIGH</option><option>MEDIUM</option><option>LOW</option>
        </select>
        <select value={f.rule} onChange={set('rule')}>
          <option value="">All rules</option>
          <option value="intrusion">Intrusion</option><option value="loitering">Loitering</option>
          <option value="night_presence">Night presence</option>
        </select>
        <select value={f.feedback} onChange={set('feedback')}>
          <option value="">Any feedback</option><option value="none">Not reviewed</option>
          <option value="correct">Correct</option><option value="false_alarm">False alarm</option>
        </select>
        <select value={f.days} onChange={set('days')}>
          <option value="">All time</option><option value="1">Last 24 h</option>
          <option value="7">Last 7 days</option><option value="30">Last 30 days</option>
        </select>
      </div>
      {data.items.length === 0 && <p className="muted">No events match these filters.</p>}
      <div className="event-grid">
        {data.items.map((e) => <EventCard key={e.id} e={e} />)}
      </div>
      <div className="pager">
        <button className="ghost" disabled={page === 0} onClick={() => setPage(page - 1)}>← Newer</button>
        <span className="muted">Page {page + 1} of {pages}</span>
        <button className="ghost" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>Older →</button>
      </div>
    </div>
  )
}
