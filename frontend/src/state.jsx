// App-wide state: the signed-in user and the shopping cart.
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { api } from './api'

const AuthCtx = createContext(null)
const CartCtx = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [ready, setReady] = useState(false)

  const refresh = useCallback(async () => {
    if (!localStorage.getItem('qk_token')) { setUser(null); setReady(true); return }
    try { setUser(await api('/api/auth/me')) } catch { setUser(null) } finally { setReady(true) }
  }, [])

  useEffect(() => {
    refresh()
    const onLogout = () => setUser(null)
    window.addEventListener('qk:logout', onLogout)
    return () => window.removeEventListener('qk:logout', onLogout)
  }, [refresh])

  const signIn = async (path, body) => {
    const res = await api(path, { method: 'POST', body })
    localStorage.setItem('qk_token', res.access_token)
    await refresh()
    return res.user
  }
  const logout = () => { localStorage.removeItem('qk_token'); setUser(null) }

  return <AuthCtx.Provider value={{ user, ready, signIn, logout, refresh }}>{children}</AuthCtx.Provider>
}

export function CartProvider({ children }) {
  // Cart lives client-side; the server re-validates price and stock at checkout.
  const [lines, setLines] = useState(() => {
    try { return JSON.parse(localStorage.getItem('qk_cart')) || [] } catch { return [] }
  })
  useEffect(() => localStorage.setItem('qk_cart', JSON.stringify(lines)), [lines])

  const add = (product, qty = 1) =>
    setLines((ls) => {
      const found = ls.find((l) => l.product.id === product.id)
      if (found) return ls.map((l) => (l.product.id === product.id ? { ...l, qty: Math.min(l.qty + qty, product.stock) } : l))
      return [...ls, { product, qty: Math.min(qty, product.stock) }]
    })
  const setQty = (id, qty) => setLines((ls) => (qty <= 0 ? ls.filter((l) => l.product.id !== id) : ls.map((l) => (l.product.id === id ? { ...l, qty } : l))))
  const clear = () => setLines([])
  const count = lines.reduce((n, l) => n + l.qty, 0)
  const subtotal = lines.reduce((s, l) => s + Number(l.product.price) * l.qty, 0)

  const value = useMemo(() => ({ lines, add, setQty, clear, count, subtotal }), [lines])
  return <CartCtx.Provider value={value}>{children}</CartCtx.Provider>
}

export const useAuth = () => useContext(AuthCtx)
export const useCart = () => useContext(CartCtx)
