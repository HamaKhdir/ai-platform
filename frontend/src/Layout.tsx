import { Link, Outlet, useNavigate } from 'react-router-dom'
import { useAuth } from './auth'

export default function Layout() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()

  async function onLogout() {
    try {
      await logout()
    } finally {
      navigate('/login')
    }
  }

  return (
    <>
      <nav>
        <Link to="/search">Search</Link>
        {user?.role === 'admin' && <Link to="/upload">Upload</Link>}
        {user?.role === 'admin' && <Link to="/users">Users</Link>}
        <span>{user?.email}</span>
        <button onClick={() => void onLogout()}>Log out</button>
      </nav>
      <Outlet />
    </>
  )
}
