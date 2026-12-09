// Thin fetch wrapper: adds the JWT, parses JSON, turns API errors into readable messages.
const BASE = import.meta.env.VITE_API_URL || ''

export class ApiError extends Error {
  constructor(status, body) {
    super(formatError(body) || `Request failed (${status})`)
    this.status = status
    this.body = body
  }
}

function formatError(body) {
  if (!body) return ''
  const d = body.detail
  if (body.errors && Array.isArray(body.errors)) {
    return body.errors.map((e) => (typeof e === 'string' ? e : `${e.field || ''} ${e.message}`.trim())).join(' · ')
  }
  if (typeof d === 'string') return d
  if (d && d.errors) return `${d.message}: ${d.errors.join(' · ')}`
  if (d && d.message) return d.message
  return ''
}

export async function api(path, { method = 'GET', body, params } = {}) {
  const url = new URL(BASE + path, window.location.origin)
  if (params) Object.entries(params).forEach(([k, v]) => v !== '' && v != null && url.searchParams.set(k, v))
  const headers = { Accept: 'application/json' }
  const token = localStorage.getItem('qk_token')
  if (token) headers.Authorization = `Bearer ${token}`
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  const res = await fetch(url, { method, headers, body: body !== undefined ? JSON.stringify(body) : undefined })
  if (res.status === 204) return null
  const data = await res.json().catch(() => null)
  if (!res.ok) {
    if (res.status === 401 && token) {
      localStorage.removeItem('qk_token')
      window.dispatchEvent(new Event('qk:logout'))
    }
    throw new ApiError(res.status, data)
  }
  return data
}

export const rupee = (v) =>
  v == null ? '—' : '₹' + Number(v).toLocaleString('en-IN', { maximumFractionDigits: 2, minimumFractionDigits: Number(v) % 1 ? 2 : 0 })

export function timeAgo(iso) {
  if (!iso) return ''
  const t = new Date(iso.endsWith('Z') || iso.includes('+') ? iso : iso + 'Z')
  const s = Math.max(0, (Date.now() - t.getTime()) / 1000)
  if (s < 60) return 'just now'
  if (s < 3600) return `${Math.floor(s / 60)} min ago`
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`
  return t.toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })
}

export const fmtDate = (iso) =>
  new Date(iso.endsWith('Z') || iso.includes('+') ? iso : iso + 'Z').toLocaleString('en-IN', {
    day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit',
  })
