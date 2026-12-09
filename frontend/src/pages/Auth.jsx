import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { Alert } from '../components/ui'
import { useAuth } from '../state'

const HOME = { admin: '/admin', vendor: '/vendor', customer: '/shop' }
const DEMO = [
  ['Customer', 'priya@example.com', 'Customer@123'],
  ['Vendor', 'ravi@freshmart.in', 'Vendor@123'],
  ['Admin', 'admin@quickkart.dev', 'Admin@123'],
]

export function Login() {
  const { signIn } = useAuth()
  const nav = useNavigate()
  const [sp] = useSearchParams()
  const [form, setForm] = useState({ email: '', password: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true); setError('')
    try {
      const u = await signIn('/api/auth/login', form)
      nav(sp.get('next') || HOME[u.role] || '/')
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  return (
    <div className="page auth">
      <form className="card auth-card" onSubmit={submit}>
        <h1>Welcome back</h1>
        <label>Email<input className="input" type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></label>
        <label>Password<input className="input" type="password" required value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></label>
        <Alert>{error}</Alert>
        <button className="btn btn-primary btn-block" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
        <p className="muted tiny center">New here? <Link className="link" to="/register">Create an account</Link> · <Link className="link" to="/register?as=vendor">Sell on QuickKart</Link></p>
        <div className="demo">
          <div className="tiny muted">Demo accounts</div>
          {DEMO.map(([role, email, pw]) => (
            <button type="button" key={role} className="chip" onClick={() => setForm({ email, password: pw })}>{role}</button>
          ))}
        </div>
      </form>
    </div>
  )
}

export function Register() {
  const { signIn } = useAuth()
  const nav = useNavigate()
  const [sp] = useSearchParams()
  const [asVendor, setAsVendor] = useState(sp.get('as') === 'vendor')
  const [form, setForm] = useState({ full_name: '', email: '', password: '', store_name: '', phone: '', gstin: '', description: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true); setError('')
    const base = { full_name: form.full_name, email: form.email, password: form.password }
    const body = asVendor
      ? { ...base, store_name: form.store_name, phone: form.phone || null, gstin: form.gstin || null, description: form.description || null }
      : base
    try {
      const u = await signIn(asVendor ? '/api/auth/register-vendor' : '/api/auth/register', body)
      nav(HOME[u.role])
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  return (
    <div className="page auth">
      <form className="card auth-card" onSubmit={submit}>
        <div className="seg seg-block">
          <button type="button" className={!asVendor ? 'on' : ''} onClick={() => setAsVendor(false)}>I want to shop</button>
          <button type="button" className={asVendor ? 'on' : ''} onClick={() => setAsVendor(true)}>I want to sell</button>
        </div>
        <h1>{asVendor ? 'Register your store' : 'Create account'}</h1>
        <label>Full name<input className="input" required minLength={2} value={form.full_name} onChange={set('full_name')} /></label>
        <label>Email<input className="input" type="email" required value={form.email} onChange={set('email')} /></label>
        <label>Password<input className="input" type="password" required minLength={8} value={form.password} onChange={set('password')} />
          <span className="tiny muted">8+ characters, with a letter and a digit</span></label>
        {asVendor && (
          <>
            <label>Store name<input className="input" required minLength={2} value={form.store_name} onChange={set('store_name')} /></label>
            <div className="two">
              <label>Phone<input className="input" pattern="[6-9][0-9]{9}" value={form.phone} onChange={set('phone')} /></label>
              <label>GSTIN (optional)<input className="input" value={form.gstin} onChange={(e) => setForm({ ...form, gstin: e.target.value.toUpperCase() })} /></label>
            </div>
            <label>About your store<textarea className="input" rows={2} value={form.description} onChange={set('description')} /></label>
            <p className="tiny muted">An admin reviews new stores before they can list products.</p>
          </>
        )}
        <Alert>{error}</Alert>
        <button className="btn btn-primary btn-block" disabled={busy}>{busy ? 'Creating…' : asVendor ? 'Submit for approval' : 'Create account'}</button>
      </form>
    </div>
  )
}
