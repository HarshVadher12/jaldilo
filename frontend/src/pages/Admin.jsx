import { useEffect, useState } from 'react'
import { api, fmtDate, rupee, timeAgo } from '../api'
import { Alert, Empty, Spinner, StatusPill } from '../components/ui'
import { Stat } from './Vendor'

const TABS = ['overview', 'vendors', 'products', 'categories', 'orders', 'payouts', 'scraper']

export default function AdminDashboard() {
  const [tab, setTab] = useState('overview')
  return (
    <div className="page">
      <div className="dash-head">
        <div><h1>Admin</h1><p className="muted">Marketplace operations</p></div>
        <div className="seg seg-wrap">{TABS.map((t) => <button key={t} className={tab === t ? 'on' : ''} onClick={() => setTab(t)}>{t[0].toUpperCase() + t.slice(1)}</button>)}</div>
      </div>
      {{ overview: <Overview />, vendors: <Vendors />, products: <AllProducts />, categories: <Categories />, orders: <AllOrders />, payouts: <Payouts />, scraper: <Scraper /> }[tab]}
    </div>
  )
}

function useLoad(path, deps = []) {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const load = () => api(path).then(setData).catch((e) => setError(e.message))
  useEffect(() => { load() }, deps)
  return [data, load, error, setError]
}

function Overview() {
  const [s] = useLoad('/api/admin/stats')
  if (!s) return <Spinner />
  return (
    <div className="stats">
      <Stat label="GMV (non-cancelled)" value={rupee(s.gmv)} />
      <Stat label="Commission earned" value={rupee(s.commission_earned)} />
      <Stat label="Orders" value={s.orders} />
      <Stat label="Customers" value={s.customers} />
      <Stat label="Vendor listings" value={s.products} />
      <Stat label="Vendors" value={Object.values(s.vendors).reduce((a, b) => a + b, 0)} sub={Object.entries(s.vendors).map(([k, v]) => `${v} ${k}`).join(' · ')} />
    </div>
  )
}

function Vendors() {
  const [filter, setFilter] = useState('')
  const [vs, load, error, setError] = useLoad(`/api/admin/vendors${filter ? `?status=${filter}` : ''}`, [filter])
  const decide = async (v, approve) => {
    let reason = null
    if (!approve) { reason = prompt(`Reason for rejecting ${v.store_name}?`); if (!reason) return }
    try { await api(`/api/admin/vendors/${v.id}/decision`, { method: 'POST', body: { approve, reason } }); load() } catch (e) { setError(e.message) }
  }
  return (
    <>
      <div className="row-between"><h2>Vendors</h2>
        <select className="input" value={filter} onChange={(e) => setFilter(e.target.value)} aria-label="Filter">
          <option value="">All</option><option>pending</option><option>approved</option><option>rejected</option>
        </select></div>
      <Alert onClose={() => setError('')}>{error}</Alert>
      {!vs ? <Spinner /> : vs.length === 0 ? <Empty title="No vendors" /> : (
        <div className="table-wrap"><table className="table">
          <thead><tr><th>Store</th><th>Owner</th><th>Products</th><th>Commission</th><th>Status</th><th>Joined</th><th /></tr></thead>
          <tbody>{vs.map((v) => (
            <tr key={v.id}>
              <td><b>{v.store_name}</b>{v.gstin && <div className="tiny muted">GSTIN {v.gstin}</div>}</td>
              <td>{v.owner_name}<div className="tiny muted">{v.owner_email}</div></td>
              <td>{v.product_count}</td>
              <td>{(Number(v.commission_rate) * 100).toFixed(0)}%</td>
              <td><StatusPill status={v.status} />{v.rejection_reason && <div className="tiny muted">{v.rejection_reason}</div>}</td>
              <td className="tiny">{fmtDate(v.created_at)}</td>
              <td className="actions">
                {v.status !== 'approved' && <button className="btn btn-sm btn-primary" onClick={() => decide(v, true)}>Approve</button>}
                {v.status !== 'rejected' && <button className="btn btn-sm btn-danger" onClick={() => decide(v, false)}>Reject</button>}
              </td>
            </tr>))}
          </tbody></table></div>
      )}
    </>
  )
}

function AllProducts() {
  const [ps, load, error, setError] = useLoad('/api/admin/products')
  const act = async (fn) => { try { await fn(); load() } catch (e) { setError(e.message) } }
  return (
    <>
      <h2>All vendor products</h2>
      <Alert onClose={() => setError('')}>{error}</Alert>
      {!ps ? <Spinner /> : (
        <div className="table-wrap"><table className="table">
          <thead><tr><th>Product</th><th>Vendor</th><th>Category</th><th>Price</th><th>Stock</th><th>Visible</th><th /></tr></thead>
          <tbody>{ps.map((p) => (
            <tr key={p.id}>
              <td><b>{p.name}</b><div className="tiny muted">{p.quantity_label}</div></td>
              <td>{p.vendor?.store_name}</td><td>{p.category?.name || '—'}</td><td>{rupee(p.price)}</td><td>{p.stock}</td>
              <td><label className="switch"><input type="checkbox" checked={p.is_active} onChange={(e) => act(() => api(`/api/admin/products/${p.id}/active?active=${e.target.checked}`, { method: 'PATCH' }))} /><span /></label></td>
              <td><button className="link danger" onClick={() => confirm(`Remove "${p.name}"?`) && act(() => api(`/api/admin/products/${p.id}`, { method: 'DELETE' }))}>Remove</button></td>
            </tr>))}
          </tbody></table></div>
      )}
    </>
  )
}

function Categories() {
  const [cs, load, error, setError] = useLoad('/api/categories')
  const [name, setName] = useState('')
  const act = async (fn) => { try { await fn(); load() } catch (e) { setError(e.message) } }
  return (
    <div className="narrow-left">
      <h2>Categories</h2>
      <form className="row" onSubmit={(e) => { e.preventDefault(); act(() => api('/api/admin/categories', { method: 'POST', body: { name } })); setName('') }}>
        <input className="input" required minLength={2} placeholder="New category" value={name} onChange={(e) => setName(e.target.value)} />
        <button className="btn btn-primary">Add</button>
      </form>
      <Alert onClose={() => setError('')}>{error}</Alert>
      {!cs ? <Spinner /> : (
        <ul className="items">{cs.map((c) => (
          <li key={c.id}><span>{c.name} <span className="tiny muted">/{c.slug}</span></span>
            <span className="actions">
              <button className="link" onClick={() => { const n = prompt('Rename category', c.name); n && act(() => api(`/api/admin/categories/${c.id}`, { method: 'PUT', body: { name: n } })) }}>Rename</button>
              <button className="link danger" onClick={() => confirm(`Delete ${c.name}? Products stay, uncategorised.`) && act(() => api(`/api/admin/categories/${c.id}`, { method: 'DELETE' }))}>Delete</button>
            </span></li>))}
        </ul>
      )}
    </div>
  )
}

function AllOrders() {
  const [os] = useLoad('/api/admin/orders')
  if (!os) return <Spinner />
  return (
    <>
      <h2>All orders</h2>
      {os.length === 0 ? <Empty icon="🧾" title="No orders yet" /> : (
        <div className="table-wrap"><table className="table">
          <thead><tr><th>Order</th><th>Placed</th><th>Customer</th><th>Vendor parts</th><th>Payment</th><th>Total</th><th>Status</th></tr></thead>
          <tbody>{os.map((o) => (
            <tr key={o.id}>
              <td><b>{o.order_number}</b></td><td className="tiny">{fmtDate(o.created_at)}</td><td>{o.shipping_name}</td>
              <td>{o.sub_orders.map((s) => <div key={s.id} className="tiny">{s.vendor?.store_name}: {rupee(s.subtotal)} <StatusPill status={s.status} /></div>)}</td>
              <td className="tiny">{o.payments[0]?.method.toUpperCase()} · {o.payments[0]?.status}</td>
              <td><b>{rupee(o.total)}</b></td><td><StatusPill status={o.status} /></td>
            </tr>))}
          </tbody></table></div>
      )}
    </>
  )
}

function Payouts() {
  const [rows, load] = useLoad('/api/admin/commissions')
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const run = async (dry) => {
    try { setResult({ dry, ...(await api(`/api/admin/settlements/run?dry_run=${dry}`, { method: 'POST' })) }); if (!dry) load() } catch (e) { setError(e.message) }
  }
  return (
    <>
      <div className="row-between"><h2>Commissions & vendor payouts</h2>
        <div className="row"><button className="btn" onClick={() => run(true)}>Preview settlement</button><button className="btn btn-primary" onClick={() => confirm('Pay out all payable vendor earnings?') && run(false)}>Run settlement</button></div></div>
      <p className="muted tiny">Commission is charged per vendor sub-order on the item subtotal. It becomes <i>payable</i> when that part is delivered, <i>void</i> if cancelled, and <i>settled</i> after a payout run.</p>
      <Alert onClose={() => setError('')}>{error}</Alert>
      {result && (
        <div className="card">
          <b>{result.dry ? 'Preview' : `Settlement ${result.settlement_ref || '(nothing to pay)'}`}</b> — vendors receive {rupee(result.total_payout)}, platform keeps {rupee(result.total_commission)}
          <ul className="items">{result.vendors.map((v) => <li key={v.vendor_id}><span>{v.store_name} · {v.orders} order(s) · gross {rupee(v.gross)}</span><span>pay {rupee(v.payout)}</span></li>)}</ul>
        </div>
      )}
      {!rows ? <Spinner /> : (
        <div className="table-wrap"><table className="table">
          <thead><tr><th>Sub-order</th><th>Vendor</th><th>Gross</th><th>Rate</th><th>Commission</th><th>Vendor payout</th><th>Status</th><th>Ref</th></tr></thead>
          <tbody>{rows.map((c) => (
            <tr key={c.id}><td>#{c.order_id}</td><td>{c.vendor?.store_name || c.vendor_id}</td><td>{rupee(c.gross_amount)}</td><td>{(Number(c.rate) * 100).toFixed(0)}%</td>
              <td>{rupee(c.commission_amount)}</td><td><b>{rupee(c.vendor_payout)}</b></td><td><StatusPill status={c.status} /></td><td className="tiny">{c.settlement_ref || '—'}</td></tr>))}
          </tbody></table></div>
      )}
    </>
  )
}

function Scraper() {
  const [runs, load] = useLoad('/api/admin/scrape/runs')
  const [msg, setMsg] = useState('')
  const trigger = async () => {
    const r = await api('/api/admin/scrape/run', { method: 'POST' })
    setMsg(r.message); setTimeout(load, 1500)
  }
  return (
    <>
      <div className="row-between"><h2>Price refresh pipeline</h2><button className="btn btn-primary" onClick={trigger}>Run price refresh now</button></div>
      <Alert kind="success" onClose={() => setMsg('')}>{msg}</Alert>
      {!runs ? <Spinner /> : (
        <div className="table-wrap"><table className="table">
          <thead><tr><th>#</th><th>Platform</th><th>Started</th><th>Status</th><th>Listings</th><th>Prices updated</th><th>New products</th><th>Error</th></tr></thead>
          <tbody>{runs.map((r) => (
            <tr key={r.id}><td>{r.id}</td><td>{r.platform_slug}</td><td className="tiny">{timeAgo(r.started_at)}</td><td><StatusPill status={r.status} /></td>
              <td>{r.listings_seen}</td><td>{r.prices_updated}</td><td>{r.products_created}</td><td className="tiny muted">{r.error || '—'}</td></tr>))}
          </tbody></table></div>
      )}
    </>
  )
}
