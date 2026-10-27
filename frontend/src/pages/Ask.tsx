import { useState } from 'react'
import type { FormEvent } from 'react'
import { ApiError, request } from '../api'
import UsageBar from './UsageBar'

type Source = { document_id: string; title: string; position: number; score: number }
type Answer = { answer: string; sources: Source[] }

function messageFor(e: unknown): string {
  if (e instanceof ApiError) {
    if (e.code === 'budget_exceeded') return 'Monthly question limit reached'
    if (e.status === 429) return 'Too many questions, try again later'
    if (e.status === 502 || e.status === 503) return 'The assistant is temporarily unavailable'
  }
  return 'Something went wrong'
}

export default function Ask() {
  const [q, setQ] = useState('')
  const [result, setResult] = useState<Answer | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [usageKey, setUsageKey] = useState(0)

  async function onSubmit(ev: FormEvent) {
    ev.preventDefault()
    setBusy(true)
    setError(null)
    try {
      setResult(await request<Answer>('POST', '/ask', { q: q.trim() }))
      setUsageKey((k) => k + 1)
    } catch (e) {
      setResult(null)
      setError(messageFor(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section>
      <h1 className="text-2xl font-semibold text-slate-900">Ask</h1>
      <UsageBar refreshKey={usageKey} />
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
          {busy ? 'Thinking…' : 'Ask'}
        </button>
      </form>
      {error && <p role="alert" className="mt-4 rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
      {result && (
        <div className="mt-6 space-y-3">
          <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
            <p className="whitespace-pre-wrap break-words text-sm text-slate-800">{result.answer}</p>
          </div>
          {result.sources.length > 0 && (
            <div>
              <h2 className="text-sm font-semibold text-slate-700">Sources</h2>
              <ol className="mt-2 space-y-1 text-xs text-slate-500">
                {result.sources.map((s, i) => (
                  <li key={`${s.document_id}-${s.position}`} className="break-all">
                    [{i + 1}] {s.title} · chunk {s.position} · Score {s.score.toFixed(3)}
                  </li>
                ))}
              </ol>
            </div>
          )}
        </div>
      )}
    </section>
  )
}
