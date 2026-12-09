import { useEffect, useState } from 'react'
import { Navigate } from 'react-router-dom'
import { useAuth } from '../state'

const CAT_ICON = {
  dairy: '🥛', staples: '🌾', snacks: '🍪', bakery: '🍞', household: '🧴', beverages: '🥤',
  'fruits & vegetables': '🥬', 'personal care': '🧼',
}
const TINTS = ['#E8F5E9', '#FFF3E0', '#EDE7F6', '#E3F2FD', '#FCE4EC', '#F1F8E9', '#FFFDE7']

// Shows the real image when we have one; otherwise a tidy generated tile, so a missing
// CDN image never leaves a broken-image icon in the grid.
export function ProductImage({ src, name, brand, category, size = 'md' }) {
  const [failed, setFailed] = useState(false)
  useEffect(() => setFailed(false), [src])
  const key = (category || '').toLowerCase()
  const icon = CAT_ICON[key] || '🛒'
  const tint = TINTS[[...(name || '')].reduce((a, c) => a + c.charCodeAt(0), 0) % TINTS.length]
  if (src && !failed) return <img className={`pimg pimg-${size}`} src={src} alt={name} loading="lazy" onError={() => setFailed(true)} />
  return (
    <div className={`pimg pimg-${size} pimg-fallback`} style={{ background: tint }} role="img" aria-label={name}>
      <span className="pimg-icon">{icon}</span>
      {brand && <span className="pimg-brand">{brand}</span>}
    </div>
  )
}

export function Spinner({ label = 'Loading…' }) {
  return <div className="spinner" role="status"><span className="dot" />{label}</div>
}

export function Empty({ icon = '🔍', title, children }) {
  return (
    <div className="empty">
      <div className="empty-icon">{icon}</div>
      <h3>{title}</h3>
      {children && <div className="muted">{children}</div>}
    </div>
  )
}

export function Alert({ kind = 'error', children, onClose }) {
  if (!children) return null
  return (
    <div className={`alert alert-${kind}`} role="alert">
      <span>{children}</span>
      {onClose && <button className="link" onClick={onClose} aria-label="Dismiss">✕</button>}
    </div>
  )
}

export function StatusPill({ status }) {
  return <span className={`pill pill-${status}`}>{status}</span>
}

export function RequireRole({ role, children }) {
  const { user, ready } = useAuth()
  if (!ready) return <Spinner />
  if (!user) return <Navigate to={`/login?next=${encodeURIComponent(location.pathname)}`} replace />
  if (role && user.role !== role) return <Empty icon="🔒" title="Not allowed">This page is for {role}s.</Empty>
  return children
}
