import type { ReactNode } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { useAuth } from './auth'
import Login from './pages/Login'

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
      <Route path="/search" element={<RequireAuth><h1>Search</h1></RequireAuth>} />
      <Route path="/upload" element={<RequireAuth><RequireAdmin><h1>Upload</h1></RequireAdmin></RequireAuth>} />
      <Route path="/users" element={<RequireAuth><RequireAdmin><h1>Users</h1></RequireAdmin></RequireAuth>} />
      <Route path="*" element={<Navigate to="/search" replace />} />
    </Routes>
  )
}
