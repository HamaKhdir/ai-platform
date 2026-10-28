import { useEffect, useState } from 'react'
import { ApiError, request } from '../api'

type Entry = {
  id: string
  user_email: string | null
  action: string
  target_title: string | null
  created_at: string
}

function messageFor(e: unknown): string {
  if (e instanceof ApiError && e.status === 429) return 'Too many requests, try again later'
  if (e instanceof ApiError && e.status === 503) return 'Service temporarily unavailable'
  return 'Something went wrong'
}

const label = (a: string) => (a === 'document.delete' ? 'Deleted document' : a)

export default function Activity() {
  const [rows, setRows] = useState<Entry[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let live = true
    request<Entry[]>('GET', '/audit')
      .then((l) => { if (live) setRows(l ?? []) })
      .catch((e) => { if (live) setError(messageFor(e)) })
    return () => { live = false }
  }, [])

  return (
    <section>
      <h1 className="text-2xl font-semibold text-slate-900">Activity</h1>
      {error && <p role="alert" className="mt-4 rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
      {rows === null && !error && <p className="mt-4 text-sm text-slate-500">Loading…</p>}
      {rows !== null && rows.length === 0 && <p className="mt-4 text-sm text-slate-500">No activity yet. Deleted documents will appear here.</p>}
      {rows !== null && rows.length > 0 && (
        <div className="mt-4 overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
          <table className="min-w-full divide-y divide-slate-200 text-sm">
            <thead className="bg-slate-50 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
              <tr><th className="px-4 py-3">Date</th><th className="px-4 py-3">User</th><th className="px-4 py-3">Action</th><th className="px-4 py-3">Document</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {rows.map((r) => (
                <tr key={r.id}>
                  <td className="whitespace-nowrap px-4 py-3 text-slate-600">{new Date(r.created_at).toLocaleString('en-GB')}</td>
                  <td className="px-4 py-3 text-slate-900 break-all">{r.user_email ?? 'Deleted user'}</td>
                  <td className="px-4 py-3 text-slate-600">{label(r.action)}</td>
                  <td className="px-4 py-3 text-slate-900 break-words">{r.target_title ?? '-'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
