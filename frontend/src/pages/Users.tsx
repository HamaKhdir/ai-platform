import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { ApiError, request } from '../api'
import { useAuth } from '../auth'
import type { User } from '../auth'

function messageFor(e: unknown): string {
  if (e instanceof ApiError) {
    if (e.code === 'exists') return 'User already exists'
    if (e.code === 'last_admin') return 'Cannot remove the last admin'
    if (e.code === 'not_found') return 'User not found'
    if (e.code === 'weak_password') return 'Password is too weak'
    if (e.status === 429) return 'Too many requests, try again later'
    if (e.status === 503) return 'Service temporarily unavailable'
  }
  return 'Something went wrong'
}

export default function Users() {
  const { user: me } = useAuth()
  const [users, setUsers] = useState<User[]>([])
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [role, setRole] = useState<'member' | 'admin'>('member')

  const load = useCallback(async () => {
    setUsers((await request<User[]>('GET', '/admin/users')) ?? [])
  }, [])

  useEffect(() => {
    let live = true
    request<User[]>('GET', '/admin/users')
      .then((list) => {
        if (live) setUsers(list ?? [])
      })
      .catch((e) => {
        if (live) setError(messageFor(e))
      })
    return () => {
      live = false
    }
  }, [])

  async function run(action: () => Promise<unknown>) {
    setBusy(true)
    setError(null)
    try {
      await action()
      await load()
    } catch (e) {
      setError(messageFor(e))
    } finally {
      setBusy(false)
    }
  }

  function onAdd(ev: FormEvent) {
    ev.preventDefault()
    void run(async () => {
      await request('POST', '/admin/users', { email: email.trim(), password, role })
      setEmail('')
      setPassword('')
    })
  }

  const patch = (id: string, body: Record<string, unknown>) =>
    run(() => request('PATCH', `/admin/users/${id}`, body))

  const field =
    'mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 text-sm shadow-sm focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-100'
  const act =
    'rounded-md border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50'

  return (
    <section>
      <h1 className="text-2xl font-semibold text-slate-900">Users</h1>
      {error && <p role="alert" className="mt-4 rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
      <div className="mt-4 overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
        <table className="min-w-full divide-y divide-slate-200 text-sm">
          <thead className="bg-slate-50 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
            <tr><th className="px-4 py-3">Email</th><th className="px-4 py-3">Role</th><th className="px-4 py-3">Status</th><th className="px-4 py-3">Actions</th></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {users.map((u) => {
              const self = u.id === me?.id
              return (
                <tr key={u.id}>
                  <td className="px-4 py-3 text-slate-900">{u.email}</td>
                  <td className="px-4 py-3 text-slate-600">{u.role}</td>
                  <td className="px-4 py-3">
                    <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${u.is_active ? 'bg-green-50 text-green-700' : 'bg-slate-100 text-slate-500'}`}>
                      {u.is_active ? 'Active' : 'Inactive'}
                    </span>
                  </td>
                  <td className="space-x-2 whitespace-nowrap px-4 py-3">
                    <button className={act} disabled={busy || self} onClick={() => patch(u.id, { role: u.role === 'admin' ? 'member' : 'admin' })}>
                      Make {u.role === 'admin' ? 'member' : 'admin'}
                    </button>
                    <button className={act} disabled={busy || self} onClick={() => patch(u.id, { is_active: !u.is_active })}>
                      {u.is_active ? 'Deactivate' : 'Activate'}
                    </button>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <form onSubmit={onAdd} className="mt-6 space-y-4 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-6">
        <h2 className="text-lg font-semibold text-slate-900">Add user</h2>
        <label className="block text-sm font-medium text-slate-700">
          Email
          <input className={field} type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
        </label>
        <label className="block text-sm font-medium text-slate-700">
          Password
          <input className={field} type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
        </label>
        <label className="block text-sm font-medium text-slate-700">
          Role
          <select className={field} value={role} onChange={(e) => setRole(e.target.value as 'member' | 'admin')}>
            <option value="member">member</option>
            <option value="admin">admin</option>
          </select>
        </label>
        <button type="submit" disabled={busy} className="w-full rounded-md bg-brand-600 px-5 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-60 sm:w-auto">
          Add user
        </button>
      </form>
    </section>
  )
}
