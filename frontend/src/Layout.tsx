import { useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { APP_NAME } from './brand'
import { useAuth } from './auth'

const link = ({ isActive }: { isActive: boolean }) =>
  `rounded-md px-3 py-2 text-sm font-medium ${
    isActive ? 'bg-brand-50 text-brand-700' : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
  }`

export default function Layout() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)

  async function onLogout() {
    try {
      await logout()
    } finally {
      navigate('/login')
    }
  }

  const links = (
    <>
      <NavLink to="/ask" className={link} onClick={() => setOpen(false)}>Ask</NavLink>
      {user?.role === 'admin' && <NavLink to="/upload" className={link} onClick={() => setOpen(false)}>Upload</NavLink>}
      {user?.role === 'admin' && <NavLink to="/documents" className={link} onClick={() => setOpen(false)}>Documents</NavLink>}
      {user?.role === 'admin' && <NavLink to="/activity" className={link} onClick={() => setOpen(false)}>Activity</NavLink>}
      {user?.role === 'admin' && <NavLink to="/search" className={link} onClick={() => setOpen(false)}>Raw search</NavLink>}
      {user?.role === 'admin' && <NavLink to="/users" className={link} onClick={() => setOpen(false)}>Users</NavLink>}
    </>
  )

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <span className="text-base font-semibold text-brand-700">{APP_NAME}</span>
          <nav className="hidden items-center gap-1 md:flex">{links}</nav>
          <div className="flex items-center gap-3">
            <span className="hidden text-sm text-slate-500 sm:inline">{user?.email}</span>
            <button
              onClick={() => void onLogout()}
              className="rounded-md border border-slate-300 px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-100"
            >
              Log out
            </button>
            <button
              aria-label="Menu"
              aria-expanded={open}
              onClick={() => setOpen((o) => !o)}
              className="rounded-md border border-slate-300 px-2.5 py-1.5 text-sm md:hidden"
            >
              ☰
            </button>
          </div>
        </div>
        {open && <nav className="flex flex-col gap-1 border-t border-slate-200 px-4 py-2 md:hidden">{links}</nav>}
      </header>
      <main className="mx-auto max-w-5xl px-4 py-6 sm:px-6">
        <Outlet />
      </main>
    </div>
  )
}
