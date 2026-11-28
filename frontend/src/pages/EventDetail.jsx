import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, mediaUrl } from '../api'
import { Badge, nice, when } from './Events'

export default function EventDetail() {
  const { id } = useParams()
  const [e, setE] = useState(null)
  const [error, setError] = useState('')

  const load = () => api(`/events/${id}`).then(setE).catch((err) => setError(err.message))
  useEffect(() => { load() }, [id])

  async function feedback(label) {
    await api(`/events/${id}/feedback`, { method: 'POST', body: { label } })
    load()
  }

  if (error) return <p className="error">{error}</p>
  if (!e) return <p className="muted">Loading…</p>

  return (
    <div>
      <Link to="/events" className="muted">← All events</Link>
      <h2 className="row"><Badge sev={e.final_severity} /> {nice(e.rule)} <span className="muted">#{e.id}</span></h2>
      <div className="detail-grid">
        <div>
          <img className="snapshot" src={mediaUrl(e.snapshot_url)} alt="Event snapshot" />
          {e.strip_url && (<>
            <h3>Seconds before the event</h3>
            <img className="strip" src={mediaUrl(e.strip_url)} alt="Frames before the event" />
          </>)}
        </div>
        <div>
          <div className="card">
            <h3>Was this alert right?</h3>
            <div className="row">
              <button className={e.feedback === 'correct' ? 'good active' : 'good'} onClick={() => feedback('correct')}>✅ Correct</button>
              <button className={e.feedback === 'false_alarm' ? 'bad active' : 'bad'} onClick={() => feedback('false_alarm')}>❌ False alarm</button>
            </div>
            {e.feedback && <p className="muted small">Saved from {e.feedback_source}. This label trains the future ML model.</p>}
          </div>

          {e.ai ? (
            <div className="card">
              <h3>🤖 AI review</h3>
              <p className="ai big">{e.ai.summary}</p>
              <p>👉 {e.ai.action}</p>
              <p className="muted small">
                Verdict: {e.ai.suspicious ? 'suspicious' : 'looks normal'} · AI severity {e.ai.severity} ·
                {' '}{e.ai.latency_s?.toFixed(1)} s · {e.ai.tokens} tokens
              </p>
            </div>
          ) : <div className="card muted">No AI review for this event{e.error ? ` (${e.error})` : ''}.</div>}

          <div className="card">
            <h3>Details</h3>
            <table className="kv"><tbody>
              <tr><td>Time</td><td>{when(e.time)}</td></tr>
              <tr><td>Camera</td><td>{e.camera_id}</td></tr>
              <tr><td>Zone</td><td>{e.zone || '—'}</td></tr>
              <tr><td>Person (track)</td><td>#{e.track_id}</td></tr>
              <tr><td>Rule score</td><td>{e.risk_score}/100 → {e.severity}</td></tr>
              <tr><td>Final severity</td><td>{e.final_severity}</td></tr>
              <tr><td>Reasons</td><td>{e.reasons.join(', ')}</td></tr>
              <tr><td>Phone alert</td><td>{e.muted ? 'Muted' : e.alert_sent ? `Sent in ${e.alert_delay_s?.toFixed(1)} s` : 'Not sent'}</td></tr>
            </tbody></table>
          </div>
        </div>
      </div>
    </div>
  )
}
