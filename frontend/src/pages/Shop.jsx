import { useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { api, rupee } from '../api'
import { Alert, Empty, ProductImage, Spinner } from '../components/ui'
import { useAuth, useCart } from '../state'

export function Shop() {
  const [sp, setSp] = useSearchParams()
  const [cats, setCats] = useState([])
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [draft, setDraft] = useState(sp.get('q') || '')
  const q = sp.get('q') || ''
  const category = sp.get('category') || ''
  const sort = sp.get('sort') || 'relevance'

  const update = (patch) => {
    const n = new URLSearchParams(sp)
    Object.entries(patch).forEach(([k, v]) => (v ? n.set(k, v) : n.delete(k)))
    setSp(n, { replace: true })
  }

  useEffect(() => { api('/api/categories').then(setCats).catch(() => {}) }, [])
  useEffect(() => {
    api('/api/products', { params: { q, category, sort, page_size: 48 } }).then(setData).catch((e) => setError(e.message))
  }, [q, category, sort])

  return (
    <div className="page">
      <div className="shop-head">
        <div>
          <h1>Marketplace</h1>
          <p className="muted">Fresh picks from independent local sellers.</p>
        </div>
        <form className="searchbar searchbar-sm" onSubmit={(e) => { e.preventDefault(); update({ q: draft.trim() }) }}>
          <span aria-hidden>🔎</span>
          <input value={draft} onChange={(e) => setDraft(e.target.value)} placeholder="Search the marketplace" aria-label="Search marketplace" />
          <button className="btn btn-primary btn-sm">Search</button>
        </form>
      </div>
      <div className="toolbar">
        <div className="chips">
          <button className={`chip ${!category ? 'on' : ''}`} onClick={() => update({ category: '' })}>All</button>
          {cats.map((c) => (
            <button key={c.id} className={`chip ${category === c.slug ? 'on' : ''}`} onClick={() => update({ category: c.slug })}>{c.name}</button>
          ))}
        </div>
        <select className="input" value={sort} onChange={(e) => update({ sort: e.target.value })} aria-label="Sort">
          <option value="relevance">Featured</option>
          <option value="price_asc">Price: low → high</option>
          <option value="price_desc">Price: high → low</option>
          <option value="newest">Newest</option>
          <option value="name">Name A–Z</option>
        </select>
      </div>
      <Alert>{error}</Alert>
      {!data ? <Spinner /> : data.items.length === 0 ? (
        <Empty title="Nothing here yet">Try another category or search term.</Empty>
      ) : (
        <div className="grid">{data.items.map((p) => <ProductCard key={p.id} p={p} />)}</div>
      )}
    </div>
  )
}

function ProductCard({ p }) {
  const { add } = useCart()
  const { user } = useAuth()
  const canBuy = !user || user.role === 'customer'
  return (
    <article className="card pcard">
      <Link to={`/shop/product/${p.id}`} className="pcard-link">
        <ProductImage src={p.image_url} name={p.name} brand={p.brand} category={p.category?.name} />
        {p.discount_pct && <span className="badge badge-off">{p.discount_pct}% OFF</span>}
        <h3>{p.name}</h3>
        <div className="muted tiny">{p.quantity_label} · by {p.vendor?.store_name}</div>
      </Link>
      <div className="pcard-foot">
        <div><b>{rupee(p.price)}</b> {p.mrp && Number(p.mrp) > Number(p.price) && <s className="muted">{rupee(p.mrp)}</s>}</div>
        {p.stock > 0 ? (
          canBuy && <button className="btn btn-outline btn-sm" onClick={() => add(p)}>Add</button>
        ) : <span className="muted tiny">Sold out</span>}
      </div>
    </article>
  )
}

export function ProductDetail() {
  const { id } = useParams()
  const [p, setP] = useState(null)
  const [error, setError] = useState('')
  const [qty, setQty] = useState(1)
  const [added, setAdded] = useState(false)
  const { add } = useCart()
  const { user } = useAuth()

  useEffect(() => { api(`/api/products/${id}`).then(setP).catch((e) => setError(e.message)) }, [id])
  if (error) return <div className="page"><Empty icon="🥲" title="Product not found">{error}</Empty></div>
  if (!p) return <div className="page"><Spinner /></div>
  const canBuy = !user || user.role === 'customer'

  return (
    <div className="page">
      <Link to="/shop" className="link">← Back to marketplace</Link>
      <div className="detail">
        <ProductImage src={p.image_url} name={p.name} brand={p.brand} category={p.category?.name} size="lg" />
        <div className="detail-body">
          <div className="muted">{p.category?.name}</div>
          <h1>{p.name}</h1>
          <div className="muted">{[p.brand, p.quantity_label].filter(Boolean).join(' · ')}</div>
          <div className="detail-price">
            <b>{rupee(p.price)}</b>
            {p.mrp && Number(p.mrp) > Number(p.price) && <><s className="muted">MRP {rupee(p.mrp)}</s><span className="badge badge-off">{p.discount_pct}% OFF</span></>}
          </div>
          <p>{p.description}</p>
          <div className="seller">Sold by <b>{p.vendor?.store_name}</b></div>
          <div className={p.stock > 0 ? (p.stock <= 5 ? 'warn' : 'ok') : 'oos'}>
            {p.stock > 0 ? (p.stock <= 5 ? `Only ${p.stock} left` : 'In stock') : 'Out of stock'}
          </div>
          {p.stock > 0 && canBuy && (
            <div className="buy-row">
              <div className="qty">
                <button onClick={() => setQty(Math.max(1, qty - 1))} aria-label="Decrease">−</button>
                <span>{qty}</span>
                <button onClick={() => setQty(Math.min(p.stock, qty + 1))} aria-label="Increase">+</button>
              </div>
              <button className="btn btn-primary" onClick={() => { add(p, qty); setAdded(true) }}>Add to cart</button>
              {added && <Link to="/cart" className="link">Added ✓ View cart →</Link>}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
