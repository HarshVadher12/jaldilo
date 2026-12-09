import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api, rupee, timeAgo } from '../api'
import { Alert, Empty, ProductImage, Spinner } from '../components/ui'

const SUGGESTIONS = ['Amul milk', 'Tata salt', 'Aashirvaad atta', 'Fortune oil', 'Maggi', 'Eggs']

export default function Compare() {
  const [sp, setSp] = useSearchParams()
  const [platforms, setPlatforms] = useState([])
  const [health, setHealth] = useState(null)
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [draft, setDraft] = useState(sp.get('q') || '')
  const [view, setView] = useState(sp.get('view') || 'cards')

  const q = sp.get('q') || ''
  const sort = sp.get('sort') || 'price_asc'
  const inStock = sp.get('in_stock') === 'true'
  const minPrice = sp.get('min_price') || ''
  const maxPrice = sp.get('max_price') || ''
  const selected = useMemo(() => (sp.get('platforms') ? sp.get('platforms').split(',') : []), [sp])

  const update = (patch) => {
    const next = new URLSearchParams(sp)
    Object.entries(patch).forEach(([k, v]) => (v === '' || v == null || v === false ? next.delete(k) : next.set(k, v)))
    setSp(next, { replace: true })
  }

  useEffect(() => {
    api('/api/compare/platforms').then(setPlatforms).catch(() => {})
    api('/api/health').then(setHealth).catch(() => {})
  }, [])

  useEffect(() => {
    setLoading(true)
    setError('')
    api('/api/compare/search', {
      params: { q, sort, in_stock: inStock || '', min_price: minPrice, max_price: maxPrice, platforms: selected.join(',') },
    })
      .then(setData)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false))
  }, [q, sort, inStock, minPrice, maxPrice, selected])

  const togglePlatform = (slug) => {
    const next = selected.includes(slug) ? selected.filter((s) => s !== slug) : [...selected, slug]
    update({ platforms: next.join(',') })
  }
  const shownPlatforms = platforms.filter((p) => !selected.length || selected.includes(p.slug))
  const totalSavings = data?.results.reduce((s, r) => s + Number(r.savings || 0), 0) || 0

  return (
    <div className="page">
      <section className="hero">
        <h1>Same groceries. <span className="hl">Lowest price.</span></h1>
        <p className="muted">Compare Blinkit, Zepto and Instamart side by side — price, discount, stock and delivery time.</p>
        <form className="searchbar" onSubmit={(e) => { e.preventDefault(); update({ q: draft.trim() }) }}>
          <span aria-hidden>🔎</span>
          <input value={draft} onChange={(e) => setDraft(e.target.value)} placeholder="Search milk, atta, Maggi…" aria-label="Search products" />
          {draft && <button type="button" className="link" onClick={() => { setDraft(''); update({ q: '' }) }} aria-label="Clear">✕</button>}
          <button className="btn btn-primary">Compare</button>
        </form>
        <div className="chips">
          {SUGGESTIONS.map((s) => (
            <button key={s} className="chip" onClick={() => { setDraft(s); update({ q: s }) }}>{s}</button>
          ))}
        </div>
      </section>

      <div className="platform-strip">
        {platforms.map((p) => (
          <div key={p.slug} className="pstatus" title={p.last_error || 'Healthy'}>
            <span className="pdot" style={{ background: p.last_error ? '#d97706' : '#16a34a' }} />
            <b>{p.name}</b>
            <span className="muted">refreshed {p.last_success_at ? timeAgo(p.last_success_at) : 'never'}</span>
          </div>
        ))}
        {health?.data_source === 'demo' && (
          <span className="badge badge-warn" title="SCRAPE_ADAPTERS=mock – sample data run through the real pipeline">Demo data</span>
        )}
      </div>

      <div className="toolbar">
        <div className="toolbar-group">
          {platforms.map((p) => (
            <label key={p.slug} className={`toggle ${selected.includes(p.slug) ? 'on' : ''}`} style={{ '--pc': p.brand_color }}>
              <input type="checkbox" checked={selected.includes(p.slug)} onChange={() => togglePlatform(p.slug)} />
              {p.name}
            </label>
          ))}
          <label className={`toggle ${inStock ? 'on' : ''}`}>
            <input type="checkbox" checked={inStock} onChange={(e) => update({ in_stock: e.target.checked ? 'true' : '' })} />
            In stock only
          </label>
        </div>
        <div className="toolbar-group">
          <input className="input input-sm" type="number" min="0" placeholder="Min ₹" value={minPrice} onChange={(e) => update({ min_price: e.target.value })} aria-label="Minimum price" />
          <input className="input input-sm" type="number" min="0" placeholder="Max ₹" value={maxPrice} onChange={(e) => update({ max_price: e.target.value })} aria-label="Maximum price" />
          <select className="input" value={sort} onChange={(e) => update({ sort: e.target.value })} aria-label="Sort">
            <option value="price_asc">Price: low → high</option>
            <option value="price_desc">Price: high → low</option>
            <option value="savings">Biggest price gap</option>
            <option value="name">Name A–Z</option>
            <option value="updated">Recently updated</option>
          </select>
          <div className="seg" role="tablist">
            {['cards', 'table'].map((v) => (
              <button key={v} className={view === v ? 'on' : ''} onClick={() => { setView(v); update({ view: v === 'cards' ? '' : v }) }}>{v === 'cards' ? 'Cards' : 'Table'}</button>
            ))}
          </div>
        </div>
      </div>

      <Alert onClose={() => setError('')}>{error}</Alert>
      {loading && !data ? <Spinner /> : data && (
        <>
          <div className="result-meta">
            <span>{data.count} product{data.count === 1 ? '' : 's'}{q && <> for “<b>{q}</b>”</>}</span>
            {data.fuzzy && <span className="badge">Showing close matches</span>}
            {totalSavings > 0 && <span className="muted">Picking the cheapest app for each saves up to <b>{rupee(totalSavings)}</b></span>}
          </div>
          {data.count === 0 ? (
            <Empty title="No matching products">Try a broader term like “milk” or clear the filters.</Empty>
          ) : view === 'table' ? (
            <CompareTable results={data.results} platforms={shownPlatforms} />
          ) : (
            <div className="cmp-grid">{data.results.map((r) => <CompareCard key={r.id} r={r} />)}</div>
          )}
        </>
      )}
    </div>
  )
}

function CompareCard({ r }) {
  return (
    <article className="cmp-card">
      <header className="cmp-head">
        <ProductImage src={r.image_url} name={r.name} brand={r.brand} category={r.category} />
        <div className="cmp-title">
          <h3>{r.name}</h3>
          <div className="muted">{[r.brand, r.quantity_label].filter(Boolean).join(' · ')}</div>
          {r.lowest_price != null ? (
            <div className="best">
              Best <b>{rupee(r.lowest_price)}</b> on <b>{r.lowest_platform}</b>
              {Number(r.savings) > 0 && <span className="save">save {rupee(r.savings)}</span>}
            </div>
          ) : <div className="best oos">Out of stock everywhere</div>}
        </div>
      </header>
      <ul className="offers">
        {r.offers.map((o) => (
          <li key={o.platform_slug} className={`offer ${o.is_lowest ? 'lowest' : ''} ${!o.in_stock ? 'oos' : ''}`}>
            <span className="plat" style={{ '--pc': o.brand_color }}>{o.platform}</span>
            <span className="price">
              {rupee(o.price)}
              {o.mrp && Number(o.mrp) > Number(o.price) && <s>{rupee(o.mrp)}</s>}
            </span>
            <span className="disc">{o.discount_pct ? `${o.discount_pct}% off` : ''}</span>
            <span className="avail">{o.in_stock ? (o.delivery_eta_minutes ? `⚡ ${o.delivery_eta_minutes} min` : 'In stock') : 'Out of stock'}</span>
            <span className="tag">{o.is_lowest && <span className="badge badge-best">Lowest</span>}</span>
            {o.product_url && <a className="go" href={o.product_url} target="_blank" rel="noreferrer" aria-label={`Open on ${o.platform}`}>↗</a>}
          </li>
        ))}
      </ul>
      <footer className="cmp-foot muted">Updated {timeAgo(r.last_updated)}</footer>
    </article>
  )
}

function CompareTable({ results, platforms }) {
  return (
    <div className="table-wrap">
      <table className="table cmp-table">
        <thead>
          <tr>
            <th>Product</th>
            {platforms.map((p) => <th key={p.slug} style={{ color: p.brand_color }}>{p.name}</th>)}
            <th>Best</th>
            <th>Updated</th>
          </tr>
        </thead>
        <tbody>
          {results.map((r) => (
            <tr key={r.id}>
              <td>
                <div className="row-prod">
                  <ProductImage src={r.image_url} name={r.name} brand={r.brand} category={r.category} size="sm" />
                  <div><b>{r.name}</b><div className="muted">{r.quantity_label}</div></div>
                </div>
              </td>
              {platforms.map((p) => {
                const o = r.offers.find((x) => x.platform_slug === p.slug)
                if (!o) return <td key={p.slug} className="muted">—</td>
                return (
                  <td key={p.slug} className={o.is_lowest ? 'cell-best' : !o.in_stock ? 'cell-oos' : ''}>
                    <b>{rupee(o.price)}</b>
                    <div className="tiny">
                      {!o.in_stock ? 'Out of stock' : [o.discount_pct && `${o.discount_pct}% off`, o.delivery_eta_minutes && `⚡${o.delivery_eta_minutes}m`].filter(Boolean).join(' · ')}
                    </div>
                  </td>
                )
              })}
              <td>{r.lowest_platform ? <><b>{rupee(r.lowest_price)}</b><div className="tiny">{r.lowest_platform}</div></> : '—'}</td>
              <td className="muted tiny">{timeAgo(r.last_updated)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
