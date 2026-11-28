import { useEffect, useState } from 'react'
import { NavLink, Navigate, Route, Routes } from 'react-router-dom'
import { api, getToken, logout } from './api'
import Login from './pages/Login'
import Live from './pages/Live'
import Events from './pages/Events'
import EventDetail from './pages/EventDetail'
import Analytics from './pages/Analytics'

function Protected({ children }) {
  return getToken() ? children : <Navigate to="/login" replace />
}

function Layout({ children }) {
  const [health, setHealth] = useState(null)
  useEffect(() => {
    const load = () => api('/health').then(setHealth).catch(() => setHealth(null))
    load()
    const t = setInterval(load, 5000)
    return () => clearInterval(t)
  }, [])
  const running = health?.pipeline_running
  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">🛡️ Sentinel</div>
        <nav>
          <NavLink to="/live">📹 Live</NavLink>
          <NavLink to="/events">🚨 Events</NavLink>
          <NavLink to="/analytics">📊 Analytics</NavLink>
        </nav>
        <div className="status">
          <span className={`dot ${running ? 'on' : 'off'}`} />
          {health ? (running ? 'Camera online' : 'Camera offline') : 'API offline'}
        </div>
        <button className="ghost" onClick={logout}>Log out</button>
      </aside>
      <main className="content">{children}</main>
    </div>
  )
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/live" element={<Protected><Layout><Live /></Layout></Protected>} />
      <Route path="/events" element={<Protected><Layout><Events /></Layout></Protected>} />
      <Route path="/events/:id" element={<Protected><Layout><EventDetail /></Layout></Protected>} />
      <Route path="/analytics" element={<Protected><Layout><Analytics /></Layout></Protected>} />
      <Route path="*" element={<Navigate to="/live" replace />} />
    </Routes>
  )
}
