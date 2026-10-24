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
      <h1>Search</h1>
      <form onSubmit={onSubmit}>
        <label>
          Question
          <input value={q} maxLength={1000} onChange={(e) => setQ(e.target.value)} required />
        </label>
        <button type="submit" disabled={busy}>{busy ? 'Searching…' : 'Search'}</button>
      </form>
      {error && <p role="alert">{error}</p>}
      {hits && hits.length === 0 && <p>No results</p>}
      {hits && hits.length > 0 && (
        <ol>
          {hits.map((h) => (
            <li key={`${h.document_id}-${h.position}`}>
              <p>{h.content}</p>
              <small>Score {h.score.toFixed(3)} · document {h.document_id} · chunk {h.position}</small>
            </li>
          ))}
        </ol>
      )}
    </section>
  )
}
