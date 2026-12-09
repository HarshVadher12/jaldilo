import { Link, NavLink, Route, Routes } from 'react-router-dom'
import { Empty, RequireRole } from './components/ui'
import AdminDashboard from './pages/Admin'
import { Login, Register } from './pages/Auth'
import Compare from './pages/Compare'
import { Cart, Orders } from './pages/Orders'
import { ProductDetail, Shop } from './pages/Shop'
import VendorDashboard from './pages/Vendor'
import { useAuth, useCart } from './state'

function Nav() {
  const { user, logout } = useAuth()
  const { count } = useCart()
  return (
    <header className="nav">
      <Link to="/" className="logo">⚡ Quick<span>Kart</span></Link>
      <nav className="nav-links">
        <NavLink to="/" end>Compare prices</NavLink>
        <NavLink to="/shop">Marketplace</NavLink>
        {user?.role === 'customer' && <NavLink to="/orders">My orders</NavLink>}
        {user?.role === 'vendor' && <NavLink to="/vendor">Seller dashboard</NavLink>}
        {user?.role === 'admin' && <NavLink to="/admin">Admin</NavLink>}
      </nav>
      <div className="nav-right">
        {(!user || user.role === 'customer') && (
          <NavLink to="/cart" className="cart-btn" aria-label={`Cart, ${count} items`}>🛒{count > 0 && <span className="count">{count}</span>}</NavLink>
        )}
        {user ? (
          <>
            <span className="who" title={user.email}>{user.full_name.split(' ')[0]} <span className="role">{user.role}</span></span>
            <button className="btn btn-sm" onClick={logout}>Log out</button>
          </>
        ) : (
          <>
            <Link to="/login" className="btn btn-sm">Log in</Link>
            <Link to="/register?as=vendor" className="btn btn-sm btn-primary">Sell</Link>
          </>
        )}
      </div>
    </header>
  )
}

export default function App() {
  return (
    <>
      <Nav />
      <main>
        <Routes>
          <Route path="/" element={<Compare />} />
          <Route path="/shop" element={<Shop />} />
          <Route path="/shop/product/:id" element={<ProductDetail />} />
          <Route path="/cart" element={<Cart />} />
          <Route path="/orders" element={<RequireRole role="customer"><Orders /></RequireRole>} />
          <Route path="/login" element={<Login />} />
          <Route path="/register" element={<Register />} />
          <Route path="/vendor" element={<RequireRole role="vendor"><VendorDashboard /></RequireRole>} />
          <Route path="/admin" element={<RequireRole role="admin"><AdminDashboard /></RequireRole>} />
          <Route path="*" element={<div className="page"><Empty icon="🧭" title="Page not found"><Link className="link" to="/">Go home</Link></Empty></div>} />
        </Routes>
      </main>
      <footer className="foot muted tiny">QuickKart · price data refreshed by a scheduled pipeline; marketplace payments are simulated.</footer>
    </>
  )
}
