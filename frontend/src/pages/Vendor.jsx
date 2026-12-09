import { useEffect, useState } from 'react'
import { api, fmtDate, rupee } from '../api'
import { Alert, Empty, ProductImage, Spinner, StatusPill } from '../components/ui'
import { useAuth } from '../state'

const NEXT = { pending: ['confirmed', 'cancelled'], confirmed: ['packed', 'cancelled'], packed: ['shipped', 'cancelled'], shipped: ['delivered'] }
const EMPTY = { name: '', brand: '', quantity_label: '', category_id: '', price: '', mrp: '', stock: 0, image_url: '', description: '', is_active: true }

export default function VendorDashboard() {
  const { user } = useAuth()
  const [tab, setTab] = useState('products')
  const status = user?.vendor?.status

  if (status !== 'approved') {
    return (
      <div className="page narrow">
        <Empty icon={status === 'rejected' ? '⛔' : '⏳'} title={status === 'rejected' ? 'Application rejected' : 'Awaiting approval'}>
          {status === 'rejected'
            ? <>Reason: {user.vendor.rejection_reason}</>
            : <>Thanks for registering <b>{user?.vendor?.store_name}</b>. An admin will review your store shortly — you can add products once approved.</>}
        </Empty>
      </div>
    )
  }
  return (
    <div className="page">
      <div className="dash-head">
        <div><h1>{user.vendor.store_name}</h1><p className="muted">Seller dashboard</p></div>
        <div className="seg">{['products', 'orders', 'earnings'].map((t) => <button key={t} className={tab === t ? 'on' : ''} onClick={() => setTab(t)}>{t[0].toUpperCase() + t.slice(1)}</button>)}</div>
      </div>
      {tab === 'products' && <Products />}
      {tab === 'orders' && <VendorOrders />}
      {tab === 'earnings' && <Earnings />}
    </div>
  )
}

function Products() {
  const [items, setItems] = useState(null)
  const [cats, setCats] = useState([])
  const [editing, setEditing] = useState(null)
  const [error, setError] = useState('')
  const load = () => api('/api/vendor/products').then(setItems).catch((e) => setError(e.message))
  useEffect(() => { load(); api('/api/categories').then(setCats) }, [])

  const save = async (form) => {
    const body = { ...form, category_id: form.category_id ? Number(form.category_id) : null, stock: Number(form.stock),
      mrp: form.mrp === '' ? null : form.mrp, image_url: form.image_url || null }
    try {
      if (form.id) await api(`/api/vendor/products/${form.id}`, { method: 'PATCH', body })
      else await api('/api/vendor/products', { method: 'POST', body })
      setEditing(null); load()
    } catch (e) { return e.message }
  }
  const remove = async (p) => {
    if (!confirm(`Delete "${p.name}"? Past orders keep their copy of the item.`)) return
    try { await api(`/api/vendor/products/${p.id}`, { method: 'DELETE' }); load() } catch (e) { setError(e.message) }
  }
  const quickStock = async (p, stock) => {
    try { await api(`/api/vendor/products/${p.id}`, { method: 'PATCH', body: { stock } }); load() } catch (e) { setError(e.message) }
  }

  return (
    <>
      <div className="row-between"><h2>Products</h2><button className="btn btn-primary" onClick={() => setEditing(EMPTY)}>+ Add product</button></div>
      <Alert onClose={() => setError('')}>{error}</Alert>
      {editing && <ProductForm initial={editing} cats={cats} onSave={save} onCancel={() => setEditing(null)} />}
      {!items ? <Spinner /> : items.length === 0 ? <Empty icon="📦" title="No products yet">Add your first product to start selling.</Empty> : (
        <div className="table-wrap">
          <table className="table">
            <thead><tr><th>Product</th><th>Category</th><th>Price</th><th>Stock</th><th>Status</th><th /></tr></thead>
            <tbody>
              {items.map((p) => (
                <tr key={p.id}>
                  <td><div className="row-prod"><ProductImage src={p.image_url} name={p.name} brand={p.brand} category={p.category?.name} size="sm" /><div><b>{p.name}</b><div className="muted tiny">{p.quantity_label}</div></div></div></td>
                  <td>{p.category?.name || '—'}</td>
                  <td>{rupee(p.price)} {p.mrp && <s className="muted tiny">{rupee(p.mrp)}</s>}</td>
                  <td>
                    <input className={`input input-xs ${p.stock <= 5 ? 'warn-border' : ''}`} type="number" min="0" defaultValue={p.stock}
                      onBlur={(e) => Number(e.target.value) !== p.stock && quickStock(p, Number(e.target.value))} aria-label="Stock" />
                  </td>
                  <td>{p.is_active ? <span className="pill pill-delivered">active</span> : <span className="pill pill-cancelled">hidden</span>}</td>
                  <td className="actions">
                    <button className="link" onClick={() => setEditing({ ...p, category_id: p.category?.id || '', mrp: p.mrp ?? '', image_url: p.image_url ?? '' })}>Edit</button>
                    <button className="link danger" onClick={() => remove(p)}>Delete</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}

function ProductForm({ initial, cats, onSave, onCancel }) {
  const [f, setF] = useState(initial)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })
  const submit = async (e) => {
    e.preventDefault(); setBusy(true)
    const err = await onSave(f)
    setBusy(false); if (err) setError(err)
  }
  return (
    <form className="card form-grid" onSubmit={submit}>
      <h3 className="span2">{f.id ? 'Edit product' : 'New product'}</h3>
      <label className="span2">Name<input className="input" required minLength={2} value={f.name} onChange={set('name')} /></label>
      <label>Brand<input className="input" value={f.brand || ''} onChange={set('brand')} /></label>
      <label>Pack size<input className="input" placeholder="500 g" value={f.quantity_label || ''} onChange={set('quantity_label')} /></label>
      <label>Category<select className="input" value={f.category_id} onChange={set('category_id')}><option value="">—</option>{cats.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
      <label>Stock<input className="input" type="number" min="0" required value={f.stock} onChange={set('stock')} /></label>
      <label>Selling price (₹)<input className="input" type="number" step="0.01" min="0.01" required value={f.price} onChange={set('price')} /></label>
      <label>MRP (₹)<input className="input" type="number" step="0.01" min="0.01" value={f.mrp} onChange={set('mrp')} /></label>
      <label className="span2">Image URL<input className="input" type="url" value={f.image_url} onChange={set('image_url')} /></label>
      <label className="span2">Description<textarea className="input" rows={2} value={f.description || ''} onChange={set('description')} /></label>
      <label className="check"><input type="checkbox" checked={f.is_active} onChange={set('is_active')} /> Visible in store</label>
      <div className="span2"><Alert onClose={() => setError('')}>{error}</Alert></div>
      <div className="span2 row-end"><button type="button" className="btn" onClick={onCancel}>Cancel</button><button className="btn btn-primary" disabled={busy}>{busy ? 'Saving…' : 'Save'}</button></div>
    </form>
  )
}

function VendorOrders() {
  const [orders, setOrders] = useState(null)
  const [filter, setFilter] = useState('')
  const [error, setError] = useState('')
  const load = () => api('/api/vendor/orders', { params: { status: filter } }).then(setOrders).catch((e) => setError(e.message))
  useEffect(() => { load() }, [filter])
  const move = async (o, status) => {
    try { await api(`/api/vendor/orders/${o.id}/status`, { method: 'PATCH', body: { status } }); load() } catch (e) { setError(e.message) }
  }
  return (
    <>
      <div className="row-between"><h2>Orders</h2>
        <select className="input" value={filter} onChange={(e) => setFilter(e.target.value)} aria-label="Filter by status">
          <option value="">All statuses</option>{['pending', 'confirmed', 'packed', 'shipped', 'delivered', 'cancelled'].map((s) => <option key={s}>{s}</option>)}
        </select></div>
      <Alert onClose={() => setError('')}>{error}</Alert>
      {!orders ? <Spinner /> : orders.length === 0 ? <Empty icon="🧾" title="No orders" /> : orders.map((o) => (
        <article key={o.id} className="card order">
          <header className="order-head">
            <div><b>{o.order_number}</b><div className="muted tiny">{fmtDate(o.created_at)} · {o.customer_name} · {o.shipping_phone}</div><div className="tiny">{o.shipping_address}</div></div>
            <div className="right"><StatusPill status={o.status} /><div><b>{rupee(o.subtotal)}</b></div>
              {o.commission && <div className="tiny muted">You earn {rupee(o.commission.vendor_payout)} (fee {rupee(o.commission.commission_amount)})</div>}</div>
          </header>
          <ul className="items">{o.items.map((i) => <li key={i.id}><span>{i.quantity} × {i.product_name}</span><span>{rupee(i.line_total)}</span></li>)}</ul>
          {NEXT[o.status] && (
            <div className="row-end">
              {NEXT[o.status].map((s) => (
                <button key={s} className={`btn btn-sm ${s === 'cancelled' ? 'btn-danger' : 'btn-primary'}`} onClick={() => move(o, s)}>
                  {s === 'cancelled' ? 'Cancel' : `Mark ${s}`}
                </button>
              ))}
            </div>
          )}
        </article>
      ))}
    </>
  )
}

function Earnings() {
  const [e, setE] = useState(null)
  useEffect(() => { api('/api/vendor/earnings').then(setE) }, [])
  if (!e) return <Spinner />
  const s = e.by_status
  return (
    <>
      <div className="stats">
        <Stat label="Awaiting delivery" value={rupee(s.pending.payout)} sub={`${s.pending.orders} orders`} />
        <Stat label="Payable next cycle" value={rupee(s.payable.payout)} sub={`${s.payable.orders} orders`} />
        <Stat label="Paid out" value={rupee(s.settled.payout)} sub={`${s.settled.orders} orders`} />
        <Stat label="Commission rate" value={`${(Number(e.commission_rate) * 100).toFixed(0)}%`} sub="of item subtotal" />
      </div>
      <h3>Low stock</h3>
      {e.low_stock.length === 0 ? <p className="muted">All products are well stocked.</p> : (
        <ul className="items">{e.low_stock.map((p) => <li key={p.product_id}><span>{p.name}</span><span className={p.quantity ? 'warn' : 'oos'}>{p.quantity} left</span></li>)}</ul>
      )}
    </>
  )
}

export function Stat({ label, value, sub }) {
  return <div className="card stat"><div className="muted tiny">{label}</div><div className="stat-v">{value}</div>{sub && <div className="tiny muted">{sub}</div>}</div>
}
