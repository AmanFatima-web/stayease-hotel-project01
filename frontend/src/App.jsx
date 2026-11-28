import { useEffect, useState } from 'react'
import './stayease.css'

// Frontend mein koi secret ya cryptography nahi. Sirf relative URLs (/api/v1/...).
// JWT HttpOnly cookie mein hai, browser khud bhejta hai.
const API = '/api/v1'

const ROOMS = [
  { name: 'Standard Single Room', price: 6500 },
  { name: 'Deluxe Double Room', price: 9500 },
  { name: 'Executive Suite', price: 15000 },
]

async function api(path, options = {}) {
  const res = await fetch(API + path, {
    method: options.method || 'GET',
    headers: options.body ? { 'Content-Type': 'application/json' } : undefined,
    credentials: 'same-origin',
    body: options.body ? JSON.stringify(options.body) : undefined,
  })
  let json = null
  try { json = await res.json() } catch { /* body JSON nahi tha */ }
  if (!res.ok) {
    let msg = (json && (json.message || json.error || json.detail)) || `Request failed (${res.status})`
    if (res.status === 429) msg = 'Too many login attempts. Please wait a minute and try again.'
    const err = new Error(msg)
    err.status = res.status
    throw err
  }
  // Backend format: { success, data, message }. Seedha data bhi chalega.
  return json && json.data !== undefined ? json.data : json
}

function Alert({ type, text }) {
  if (!text) return null
  return <div className={`alert ${type}`}>{text}</div>
}

function AuthForm({ mode, onDone, onSwitch }) {
  const isLogin = mode === 'login'
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [info, setInfo] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit() {
    setError(''); setInfo(''); setBusy(true)
    try {
      if (!username.trim() || !password) throw new Error('Username and password are required.')
      if (isLogin) {
        await api('/auth/login', { method: 'POST', body: { username: username.trim(), password } })
        onDone()
      } else {
        if (password.length < 8) throw new Error('Password must be at least 8 characters.')
        await api('/auth/register', { method: 'POST', body: { username: username.trim(), password } })
        setInfo('Account created. You can log in now.')
        setPassword('')
      }
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="card narrow">
      <h2>{isLogin ? 'Staff Login' : 'Create Account'}</h2>
      <Alert type="error" text={error} />
      <Alert type="ok" text={info} />
      <div className="field">
        <label>Username</label>
        <input value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" />
      </div>
      <div className="field">
        <label>Password</label>
        <input
          type="password" value={password} autoComplete={isLogin ? 'current-password' : 'new-password'}
          onChange={(e) => setPassword(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && submit()}
        />
      </div>
      <button className="btn" onClick={submit} disabled={busy}>
        {busy ? 'Please wait...' : isLogin ? 'Sign in' : 'Create account'}
      </button>
      <p className="switch">
        {isLogin ? 'No account yet? ' : 'Already registered? '}
        <button className="link" onClick={onSwitch}>{isLogin ? 'Register' : 'Log in'}</button>
      </p>
    </div>
  )
}

function Reservations() {
  const [items, setItems] = useState([])
  const [form, setForm] = useState({
    guest_name: '', contact: '', room_category: ROOMS[0].name, check_in_date: '', nights: 1,
  })
  const [error, setError] = useState('')
  const [info, setInfo] = useState('')

  const room = ROOMS.find((r) => r.name === form.room_category) || ROOMS[0]
  const nights = Math.max(1, Number(form.nights) || 1)
  const total = room.price * nights

  async function load() {
    try {
      const data = await api('/reservations')
      setItems(Array.isArray(data) ? data : data?.items || [])
    } catch (e) {
      setError(e.message)
    }
  }
  useEffect(() => { load() }, [])

  function set(key, value) { setForm((f) => ({ ...f, [key]: value })) }

  async function save() {
    setError(''); setInfo('')
    if (!form.guest_name.trim() || !form.contact.trim() || !form.check_in_date) {
      setError('Guest name, contact/CNIC and check-in date are required.')
      return
    }
    try {
      await api('/reservations', {
        method: 'POST',
        body: {
          guest_name: form.guest_name.trim(),
          contact: form.contact.trim(),
          room_category: form.room_category,
          check_in_date: form.check_in_date,
          nights,
          total_bill: total,
        },
      })
      setInfo('Reservation confirmed.')
      setForm({ guest_name: '', contact: '', room_category: ROOMS[0].name, check_in_date: '', nights: 1 })
      load()
    } catch (e) {
      setError(e.message)
    }
  }

  async function remove(id) {
    setError(''); setInfo('')
    try {
      await api(`/reservations/${id}`, { method: 'DELETE' })
      load()
    } catch (e) {
      setError(e.message)
    }
  }

  return (
    <div className="grid">
      <div className="card">
        <h2>Book a Room</h2>
        <Alert type="error" text={error} />
        <Alert type="ok" text={info} />
        <div className="field">
          <label>Guest Full Name</label>
          <input placeholder="e.g. Zara Chaudhry" value={form.guest_name} onChange={(e) => set('guest_name', e.target.value)} />
        </div>
        <div className="field">
          <label>Contact Number / CNIC</label>
          <input placeholder="e.g. 0300-1234567" value={form.contact} onChange={(e) => set('contact', e.target.value)} />
        </div>
        <div className="field">
          <label>Room Category</label>
          <select value={form.room_category} onChange={(e) => set('room_category', e.target.value)}>
            {ROOMS.map((r) => (
              <option key={r.name} value={r.name}>{r.name} — PKR {r.price.toLocaleString()}/night</option>
            ))}
          </select>
        </div>
        <div className="row">
          <div className="field">
            <label>Check-In Date</label>
            <input type="date" value={form.check_in_date} onChange={(e) => set('check_in_date', e.target.value)} />
          </div>
          <div className="field">
            <label>Nights</label>
            <input type="number" min="1" max="60" value={form.nights} onChange={(e) => set('nights', e.target.value)} />
          </div>
        </div>
        <div className="bill"><span>Estimated Total Bill:</span><strong>PKR {total.toLocaleString()}</strong></div>
        <button className="btn" onClick={save}>Confirm Reservation</button>
      </div>

      <div className="card">
        <div className="card-head">
          <h2>Confirmed Reservations</h2>
          <span className="badge">{items.length} Active</span>
        </div>
        {items.length === 0 && <p className="empty">No active room reservations yet.</p>}
        {items.map((r) => (
          <div className="res-item" key={r.id}>
            <div className="res-top">
              <span>{r.guest_name}</span>
              <button className="btn-del" onClick={() => remove(r.id)}>Cancel</button>
            </div>
            <div className="res-meta">
              {r.room_category} • Check-in {r.check_in_date} • {r.nights} night(s)<br />
              Contact: {r.contact} • Total: PKR {Number(r.total_bill).toLocaleString()}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

function ChangePassword() {
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [error, setError] = useState('')
  const [info, setInfo] = useState('')

  async function submit() {
    setError(''); setInfo('')
    if (next.length < 8) { setError('New password must be at least 8 characters.'); return }
    try {
      await api('/auth/change-password', { method: 'POST', body: { current_password: current, new_password: next } })
      setInfo('Password changed.')
      setCurrent(''); setNext('')
    } catch (e) {
      setError(e.message)
    }
  }

  return (
    <div className="card narrow">
      <h2>Change Password</h2>
      <Alert type="error" text={error} />
      <Alert type="ok" text={info} />
      <div className="field">
        <label>Current Password</label>
        <input type="password" value={current} autoComplete="current-password" onChange={(e) => setCurrent(e.target.value)} />
      </div>
      <div className="field">
        <label>New Password</label>
        <input type="password" value={next} autoComplete="new-password" onChange={(e) => setNext(e.target.value)} />
      </div>
      <button className="btn" onClick={submit}>Update password</button>
    </div>
  )
}

function AdminPanel() {
  const [users, setUsers] = useState([])
  const [error, setError] = useState('')

  useEffect(() => {
    api('/admin/users')
      .then((d) => setUsers(Array.isArray(d) ? d : d?.items || []))
      .catch((e) => setError(`${e.message}${e.status ? ` (HTTP ${e.status})` : ''}`))
  }, [])

  return (
    <div className="card">
      <h2>Admin: Registered Users</h2>
      <Alert type="error" text={error} />
      <table>
        <thead><tr><th>ID</th><th>Username</th><th>Role</th></tr></thead>
        <tbody>
          {users.map((u) => (
            <tr key={u.id}><td>{u.id}</td><td>{u.username}</td><td>{u.role}</td></tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Health() {
  const [out, setOut] = useState('Loading...')

  async function check() {
    setOut('Loading...')
    try {
      const res = await fetch(API + '/health')
      const json = await res.json()
      setOut(`HTTP ${res.status}\n` + JSON.stringify(json, null, 2))
    } catch (e) {
      setOut('Request failed: ' + e.message)
    }
  }
  useEffect(() => { check() }, [])

  return (
    <div className="card">
      <div className="card-head">
        <h2>API Health</h2>
        <button className="tab" style={{ color: '#1e3a8a', borderColor: '#93c5fd' }} onClick={check}>Refresh</button>
      </div>
      <pre className="json">{out}</pre>
    </div>
  )
}

export default function App() {
  const [user, setUser] = useState(null)     // { username, role }
  const [ready, setReady] = useState(false)
  const [mode, setMode] = useState('login')  // login | register
  const [tab, setTab] = useState('reservations')

  async function loadMe() {
    try {
      const me = await api('/auth/me')
      setUser(me?.user || me)
    } catch {
      setUser(null)
    } finally {
      setReady(true)
    }
  }
  useEffect(() => { loadMe() }, [])

  async function logout() {
    try { await api('/auth/logout', { method: 'POST' }) } catch { /* ignore */ }
    setUser(null)
    setMode('login')
  }

  return (
    <div className="app">
      <header className="hero">
        <h1>StayEase Hotel &amp; Suites</h1>
        <p>Online Room Reservation &amp; Front-Desk Portal • BSCS-25075</p>
      </header>

      {!ready && <p className="empty">Loading...</p>}

      {ready && !user && (
        <div className="main">
          <AuthForm
            mode={mode}
            onDone={loadMe}
            onSwitch={() => setMode(mode === 'login' ? 'register' : 'login')}
          />
          <Health />
        </div>
      )}

      {ready && user && (
        <>
          <nav className="topbar">
            <div className="tabs">
              <button className={`tab ${tab === 'reservations' ? 'active' : ''}`} onClick={() => setTab('reservations')}>Reservations</button>
              <button className={`tab ${tab === 'password' ? 'active' : ''}`} onClick={() => setTab('password')}>Change Password</button>
              {user.role === 'admin' && (
                <button className={`tab ${tab === 'admin' ? 'active' : ''}`} onClick={() => setTab('admin')}>Admin</button>
              )}
              <button className={`tab ${tab === 'health' ? 'active' : ''}`} onClick={() => setTab('health')}>API Health</button>
            </div>
            <div className="who">
              <span>{user.username} ({user.role})</span>
              <button className="tab logout" onClick={logout}>Logout</button>
            </div>
          </nav>
          <div className="main">
            {tab === 'reservations' && <Reservations />}
            {tab === 'password' && <ChangePassword />}
            {tab === 'admin' && user.role === 'admin' && <AdminPanel />}
            {tab === 'health' && <Health />}
          </div>
        </>
      )}
    </div>
  )
}