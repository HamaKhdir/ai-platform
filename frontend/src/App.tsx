import type { ReactNode } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { useAuth } from './auth'
import Layout from './Layout'
import Login from './pages/Login'
import Ask from './pages/Ask'
import Search from './pages/Search'
import Activity from './pages/Activity'
import Documents from './pages/Documents'
import Upload from './pages/Upload'
import Users from './pages/Users'

function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth()
  if (loading) return <p>Loading…</p>
  if (!user) return <Navigate to="/login" replace />
  return <>{children}</>
}

function RequireAdmin({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth()
  if (loading) return <p>Loading…</p>
  // UI convenience only: the backend enforces admin access.
  if (user?.role !== 'admin') return <Navigate to="/ask" replace />
  return <>{children}</>
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route element={<RequireAuth><Layout /></RequireAuth>}>
        <Route path="/ask" element={<Ask />} />
        <Route path="/search" element={<RequireAdmin><Search /></RequireAdmin>} />
        <Route path="/upload" element={<RequireAdmin><Upload /></RequireAdmin>} />
        <Route path="/documents" element={<RequireAdmin><Documents /></RequireAdmin>} />
        <Route path="/activity" element={<RequireAdmin><Activity /></RequireAdmin>} />
        <Route path="/users" element={<RequireAdmin><Users /></RequireAdmin>} />
      </Route>
      <Route path="*" element={<Navigate to="/ask" replace />} />
    </Routes>
  )
}
