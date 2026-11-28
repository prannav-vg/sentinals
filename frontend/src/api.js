// All calls to the FastAPI backend go through here.
export const API = import.meta.env.VITE_API_URL || 'http://localhost:8000'

export const getToken = () => localStorage.getItem('token')
export const setToken = (t) => localStorage.setItem('token', t)
export const logout = () => { localStorage.removeItem('token'); window.location.href = '/login' }

// <img> tags can't send headers, so images and the live stream get ?token=
export const mediaUrl = (path) => (path ? `${API}${path}?token=${getToken()}` : null)

export async function api(path, { method = 'GET', body } = {}) {
  const res = await fetch(`${API}${path}`, {
    method,
    headers: {
      Authorization: `Bearer ${getToken()}`,
      ...(body ? { 'Content-Type': 'application/json' } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  })
  if (res.status === 401) { logout(); throw new Error('logged out') }
  if (!res.ok) throw new Error((await res.json()).detail || res.statusText)
  return res.json()
}

export async function login(username, password) {
  const form = new URLSearchParams({ username, password })
  const res = await fetch(`${API}/auth/login`, { method: 'POST', body: form })
  if (!res.ok) throw new Error('Wrong username or password')
  setToken((await res.json()).access_token)
}
