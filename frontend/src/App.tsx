import type { ReactNode } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { useAuth } from './auth'
import Login from './pages/Login'
import Search from './pages/Search'
import Upload from './pages/Upload'
import Users from './pages/Users'

function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth()
  if (loading) return <p>Loading…</p>
  if (!user) return <Navigate to="/login" replace />
  return <>{children}</>
}

function RequireAdmin({ children }: { children: ReactNode }) {
  const { user } = useAuth()
  // UI convenience only: the backend enforces admin access.
  if (user?.role !== 'admin') return <Navigate to="/search" replace />
  return <>{children}</>
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/search" element={<RequireAuth><Search /></RequireAuth>} />
      <Route path="/upload" element={<RequireAuth><RequireAdmin><Upload /></RequireAdmin></RequireAuth>} />
      <Route path="/users" element={<RequireAuth><RequireAdmin><Users /></RequireAdmin></RequireAuth>} />
      <Route path="*" element={<Navigate to="/search" replace />} />
    </Routes>
  )
}
