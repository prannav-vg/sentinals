import { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Cell, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../api'
import { nice } from './Events'

const SEV_COLOR = { HIGH: '#e5484d', MEDIUM: '#f5a524', LOW: '#8b8d98' }
const pct = (x) => (x == null ? '—' : `${Math.round(x * 100)}%`)
const sec = (x) => (x == null ? '—' : `${x.toFixed(1)} s`)

function Stat({ label, value, sub }) {
  return <div className="card stat"><div className="muted small">{label}</div><div className="stat-value">{value}</div>{sub && <div className="muted small">{sub}</div>}</div>
}

function ChartCard({ title, children }) {
  return <div className="card"><h3>{title}</h3><ResponsiveContainer width="100%" height={220}>{children}</ResponsiveContainer></div>
}

export default function Analytics() {
  const [days, setDays] = useState(30)
  const [s, setS] = useState(null)

  useEffect(() => { api(`/stats?days=${days}`).then(setS).catch(() => {}) }, [days])

  if (!s) return <p className="muted">Loading…</p>

  const byHour = Array.from({ length: 24 }, (_, h) => ({ hour: `${h}`, events: s.by_hour?.[h] || 0 }))
  const byDay = Object.entries(s.by_day || {}).map(([day, events]) => ({ day: day.slice(5), events }))
  const byRule = Object.entries(s.by_rule || {}).map(([rule, events]) => ({ rule: nice(rule), events }))
  const bySev = ['HIGH', 'MEDIUM', 'LOW'].map((sev) => ({ sev, events: s.by_severity?.[sev] || 0 }))
  const delivery = [
    { name: 'Sent to phone', events: s.alerts_sent || 0 },
    { name: 'Muted by AI', events: s.muted || 0 },
  ]

  return (
    <div>
      <div className="row between">
        <h2>Analytics</h2>
        <select value={days} onChange={(e) => setDays(Number(e.target.value))}>
          <option value={1}>Last 24 h</option><option value={7}>Last 7 days</option>
          <option value={30}>Last 30 days</option><option value={365}>Last year</option>
        </select>
      </div>

      {s.total === 0 ? <p className="muted">No events in this period.</p> : (<>
        <div className="stats">
          <Stat label="Events" value={s.total} />
          <Stat label="Avg alert delay" value={sec(s.avg_alert_delay_s)} sub="event → phone" />
          <Stat label="Muted by AI" value={`${s.muted} of ${s.total}`} sub="false alarms filtered" />
          <Stat label="AI says suspicious" value={pct(s.ai_suspicious_rate)} sub={`${s.ai_reviewed} reviewed · ${s.ai_upgraded} upgraded`} />
          <Stat label="AI response time" value={sec(s.ai_avg_latency_s)} sub={s.ai_avg_tokens ? `${Math.round(s.ai_avg_tokens)} tokens/call` : ''} />
          <Stat label="False-alarm rate" value={pct(s.false_alarm_rate)} sub={`from ${s.feedback_count} feedback labels`} />
        </div>

        <div className="chart-grid">
          <ChartCard title="Events by hour of day (risky hours)">
            <BarChart data={byHour}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="hour" /><YAxis allowDecimals={false} /><Tooltip /><Bar dataKey="events" fill="#5b8def" /></BarChart>
          </ChartCard>
          <ChartCard title="Events per day">
            <LineChart data={byDay}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="day" /><YAxis allowDecimals={false} /><Tooltip /><Line dataKey="events" stroke="#5b8def" strokeWidth={2} /></LineChart>
          </ChartCard>
          <ChartCard title="Events by rule">
            <BarChart data={byRule} layout="vertical"><CartesianGrid strokeDasharray="3 3" horizontal={false} /><XAxis type="number" allowDecimals={false} /><YAxis type="category" dataKey="rule" width={110} /><Tooltip /><Bar dataKey="events" fill="#5b8def" /></BarChart>
          </ChartCard>
          <ChartCard title="Final severity (after AI)">
            <BarChart data={bySev}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="sev" /><YAxis allowDecimals={false} /><Tooltip />
              <Bar dataKey="events">{bySev.map((d) => <Cell key={d.sev} fill={SEV_COLOR[d.sev]} />)}</Bar></BarChart>
          </ChartCard>
          <ChartCard title="Alerts sent vs muted by AI">
            <BarChart data={delivery}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="name" /><YAxis allowDecimals={false} /><Tooltip />
              <Bar dataKey="events">{delivery.map((d, i) => <Cell key={d.name} fill={i === 0 ? '#5b8def' : '#8b8d98'} />)}</Bar></BarChart>
          </ChartCard>
        </div>
      </>)}
    </div>
  )
}
