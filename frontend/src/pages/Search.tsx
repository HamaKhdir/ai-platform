import { useState } from 'react'
import type { FormEvent } from 'react'
import { ApiError, request } from '../api'

type Hit = { document_id: string; position: number; content: string; score: number }

function messageFor(e: unknown): string {
  if (e instanceof ApiError) {
    if (e.status === 429) return 'Too many searches, try again later'
    if (e.status === 502 || e.status === 503) return 'Search is temporarily unavailable'
  }
  return 'Something went wrong'
}

export default function Search() {
  const [q, setQ] = useState('')
  const [hits, setHits] = useState<Hit[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function onSubmit(ev: FormEvent) {
    ev.preventDefault()
    setBusy(true)
    setError(null)
    try {
      setHits((await request<Hit[]>('GET', `/search?q=${encodeURIComponent(q.trim())}`)) ?? [])
    } catch (e) {
      setHits(null)
      setError(messageFor(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section>
      <h1 className="text-2xl font-semibold text-slate-900">Search</h1>
      <form onSubmit={onSubmit} className="mt-4 flex flex-col gap-3 sm:flex-row sm:items-end">
        <label className="block flex-1 text-sm font-medium text-slate-700">
          Question
          <input
            className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 text-sm shadow-sm focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-100"
            value={q}
            maxLength={1000}
            onChange={(e) => setQ(e.target.value)}
            required
          />
        </label>
        <button
          type="submit"
          disabled={busy}
          className="rounded-md bg-brand-600 px-5 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-60"
        >
          {busy ? 'Searching…' : 'Search'}
        </button>
      </form>
      {error && <p role="alert" className="mt-4 rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
      {hits && hits.length === 0 && <p className="mt-6 text-sm text-slate-500">No results</p>}
      {hits && hits.length > 0 && (
        <ol className="mt-6 space-y-3">
          {hits.map((h) => (
            <li key={`${h.document_id}-${h.position}`} className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
              <p className="whitespace-pre-wrap break-words text-sm text-slate-800">{h.content}</p>
              <p className="mt-3 flex flex-wrap items-center gap-2 text-xs text-slate-500">
                <span className="rounded-full bg-brand-50 px-2 py-0.5 font-medium text-brand-700">Score {h.score.toFixed(3)}</span>
                <span className="break-all">document {h.document_id} · chunk {h.position}</span>
              </p>
            </li>
          ))}
        </ol>
      )}
    </section>
  )
}
