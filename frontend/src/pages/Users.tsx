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

  return (
    <section>
      <h1>Users</h1>
      {error && <p role="alert">{error}</p>}
      <table>
        <thead>
          <tr><th>Email</th><th>Role</th><th>Status</th><th>Actions</th></tr>
        </thead>
        <tbody>
          {users.map((u) => {
            const self = u.id === me?.id
            return (
              <tr key={u.id}>
                <td>{u.email}</td>
                <td>{u.role}</td>
                <td>{u.is_active ? 'Active' : 'Inactive'}</td>
                <td>
                  <button disabled={busy || self} onClick={() => patch(u.id, { role: u.role === 'admin' ? 'member' : 'admin' })}>
                    Make {u.role === 'admin' ? 'member' : 'admin'}
                  </button>
                  <button disabled={busy || self} onClick={() => patch(u.id, { is_active: !u.is_active })}>
                    {u.is_active ? 'Deactivate' : 'Activate'}
                  </button>
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
      <form onSubmit={onAdd}>
        <h2>Add user</h2>
        <label>
          Email
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
        </label>
        <label>
          Password
          <input type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
        </label>
        <label>
          Role
          <select value={role} onChange={(e) => setRole(e.target.value as 'member' | 'admin')}>
            <option value="member">member</option>
            <option value="admin">admin</option>
          </select>
        </label>
        <button type="submit" disabled={busy}>Add user</button>
      </form>
    </section>
  )
}
