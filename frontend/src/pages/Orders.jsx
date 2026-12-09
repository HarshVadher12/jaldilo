import { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { api, fmtDate, rupee } from '../api'
import { Alert, Empty, ProductImage, Spinner, StatusPill } from '../components/ui'
import { useAuth, useCart } from '../state'

const FREE_DELIVERY = 199
const DELIVERY_FEE = 25

export function Cart() {
  const { lines, setQty, clear, subtotal } = useCart()
  const { user } = useAuth()
  const nav = useNavigate()
  const [form, setForm] = useState({ shipping_name: '', shipping_address: '', shipping_phone: '', payment_method: 'upi' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => { if (user && !form.shipping_name) setForm((f) => ({ ...f, shipping_name: user.full_name })) }, [user])

  if (!lines.length) return <div className="page"><Empty icon="🛒" title="Your cart is empty"><Link to="/shop" className="link">Browse the marketplace →</Link></Empty></div>

  // group by vendor so the customer sees how the order will be split
  const byVendor = lines.reduce((acc, l) => {
    const k = l.product.vendor?.store_name || 'Seller'
    ;(acc[k] ||= []).push(l)
    return acc
  }, {})
  const fee = subtotal >= FREE_DELIVERY ? 0 : DELIVERY_FEE

  const placeOrder = async (e) => {
    e.preventDefault()
    if (!user) return nav('/login?next=/cart')
    setBusy(true); setError('')
    try {
      const order = await api('/api/orders/checkout', {
        method: 'POST',
        body: { ...form, items: lines.map((l) => ({ product_id: l.product.id, quantity: l.qty })) },
      })
      clear()
      nav(`/orders?placed=${order.order_number}`)
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  return (
    <div className="page">
      <h1>Cart & checkout</h1>
      <div className="checkout">
        <div>
          {Object.entries(byVendor).map(([store, ls]) => (
            <section key={store} className="card vendor-box">
              <h3>📦 {store}</h3>
              {ls.map((l) => (
                <div className="cart-line" key={l.product.id}>
                  <ProductImage src={l.product.image_url} name={l.product.name} brand={l.product.brand} category={l.product.category?.name} size="sm" />
                  <div className="grow"><b>{l.product.name}</b><div className="muted tiny">{l.product.quantity_label} · {rupee(l.product.price)} each</div></div>
                  <div className="qty">
                    <button onClick={() => setQty(l.product.id, l.qty - 1)} aria-label="Decrease">−</button>
                    <span>{l.qty}</span>
                    <button onClick={() => setQty(l.product.id, Math.min(l.product.stock, l.qty + 1))} aria-label="Increase">+</button>
                  </div>
                  <b className="line-total">{rupee(Number(l.product.price) * l.qty)}</b>
                </div>
              ))}
            </section>
          ))}
          {Object.keys(byVendor).length > 1 && <p className="muted tiny">Items from {Object.keys(byVendor).length} sellers – you pay once, each seller ships their part.</p>}
        </div>
        <form className="card summary" onSubmit={placeOrder}>
          <h3>Delivery details</h3>
          <input className="input" required minLength={2} placeholder="Full name" value={form.shipping_name} onChange={(e) => setForm({ ...form, shipping_name: e.target.value })} />
          <textarea className="input" required minLength={10} rows={3} placeholder="Address with pincode" value={form.shipping_address} onChange={(e) => setForm({ ...form, shipping_address: e.target.value })} />
          <input className="input" required pattern="[6-9][0-9]{9}" title="10-digit Indian mobile number" placeholder="Mobile (10 digits)" value={form.shipping_phone} onChange={(e) => setForm({ ...form, shipping_phone: e.target.value })} />
          <div className="pay">
            {[['upi', 'UPI'], ['card', 'Card'], ['cod', 'Cash on delivery']].map(([v, l]) => (
              <label key={v} className={`toggle ${form.payment_method === v ? 'on' : ''}`}>
                <input type="radio" name="pm" checked={form.payment_method === v} onChange={() => setForm({ ...form, payment_method: v })} />{l}
              </label>
            ))}
          </div>
          <dl className="totals">
            <dt>Subtotal</dt><dd>{rupee(subtotal)}</dd>
            <dt>Delivery</dt><dd>{fee ? rupee(fee) : 'Free'}</dd>
            <dt className="grand">Total</dt><dd className="grand">{rupee(subtotal + fee)}</dd>
          </dl>
          {fee > 0 && <p className="muted tiny">Add {rupee(FREE_DELIVERY - subtotal)} more for free delivery.</p>}
          <Alert onClose={() => setError('')}>{error}</Alert>
          <button className="btn btn-primary btn-block" disabled={busy}>{busy ? 'Placing order…' : user ? `Pay ${rupee(subtotal + fee)}` : 'Log in to place order'}</button>
          <p className="muted tiny center">Payments are simulated (mock gateway).</p>
        </form>
      </div>
    </div>
  )
}

export function Orders() {
  const [orders, setOrders] = useState(null)
  const [error, setError] = useState('')
  const [sp] = useSearchParams()
  const placed = sp.get('placed')
  const load = () => api('/api/orders').then(setOrders).catch((e) => setError(e.message))
  useEffect(() => { load() }, [])

  const cancel = async (id) => {
    if (!confirm('Cancel all items that have not shipped yet?')) return
    try { await api(`/api/orders/${id}/cancel`, { method: 'POST' }); load() } catch (e) { setError(e.message) }
  }

  return (
    <div className="page narrow">
      <h1>My orders</h1>
      {placed && <Alert kind="success">Order {placed} placed! Each seller will update their part below.</Alert>}
      <Alert onClose={() => setError('')}>{error}</Alert>
      {!orders ? <Spinner /> : orders.length === 0 ? <Empty icon="🧾" title="No orders yet" /> : orders.map((o) => (
        <article key={o.id} className="card order">
          <header className="order-head">
            <div><b>{o.order_number}</b><div className="muted tiny">{fmtDate(o.created_at)} · {o.payments[0]?.method.toUpperCase()} · payment {o.payments[0]?.status}</div></div>
            <div className="right"><StatusPill status={o.status} /><div><b>{rupee(o.total)}</b></div></div>
          </header>
          {o.sub_orders.map((s) => (
            <div key={s.id} className="suborder">
              <div className="suborder-head"><span>📦 {s.vendor?.store_name}</span><StatusPill status={s.status} /></div>
              <Tracker status={s.status} />
              <ul className="items">
                {s.items.map((i) => <li key={i.id}><span>{i.quantity} × {i.product_name}</span><span>{rupee(i.line_total)}</span></li>)}
              </ul>
            </div>
          ))}
          {o.sub_orders.some((s) => ['pending', 'confirmed', 'packed'].includes(s.status)) && (
            <button className="link danger" onClick={() => cancel(o.id)}>Cancel order</button>
          )}
        </article>
      ))}
    </div>
  )
}

const STEPS = ['confirmed', 'packed', 'shipped', 'delivered']
function Tracker({ status }) {
  if (status === 'cancelled') return null
  const at = STEPS.indexOf(status)
  return (
    <ol className="tracker">
      {STEPS.map((s, i) => <li key={s} className={i <= at ? 'done' : ''}>{s}</li>)}
    </ol>
  )
}
