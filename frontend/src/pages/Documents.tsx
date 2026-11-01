import { useCallback, useEffect, useState } from 'react'
import { ApiError, request } from '../api'

type Doc = {
  id: string; title: string; source_type: string | null; char_count: number | null
  created_at: string; status: string; error: string | null
}

const FAILURES: Record<string, string> = {
  scanned_pdf: 'No selectable text (scanned PDF)',
  too_many_pages: 'Too many pages (max 200)',
  unreadable: 'Could not be read',
  no_text: 'No text found',
  embedding_failed: 'Temporarily failed, upload again',
  storage_failed: 'Temporarily failed, upload again',
}

function statusLabel(d: Doc): string {
  if (d.status === 'processing') return 'Processing…'
  if (d.status === 'failed') return `Failed: ${FAILURES[d.error ?? ''] ?? 'Failed'}`
  return 'Ready'
}

function messageFor(e: unknown): string {
  if (e instanceof ApiError) {
    if (e.status === 404) return 'Document not found'
    if (e.status === 429) return 'Too many requests, try again later'
    if (e.status === 503) return 'Service temporarily unavailable'
  }
  return 'Something went wrong'
}

export default function Documents() {
  const [docs, setDocs] = useState<Doc[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [confirming, setConfirming] = useState<string | null>(null)

  const load = useCallback(async () => {
    setDocs((await request<Doc[]>('GET', '/documents')) ?? [])
  }, [])

  useEffect(() => {
    let live = true
    request<Doc[]>('GET', '/documents')
      .then((l) => { if (live) setDocs(l ?? []) })
      .catch((e) => { if (live) setError(messageFor(e)) })
    return () => { live = false }
  }, [])

  const pending = docs?.some((d) => d.status === 'processing') ?? false
  useEffect(() => {
    if (!pending) return
    const t = setInterval(() => { void load().catch(() => undefined) }, 3000)
    return () => clearInterval(t)
  }, [pending, load])

  async function remove(id: string) {
    setBusy(true)
    setError(null)
    try {
      await request('DELETE', `/documents/${id}`)
      setDocs((d) => (d ?? []).filter((x) => x.id !== id))
    } catch (e) {
      setError(messageFor(e))
      if (e instanceof ApiError && e.status === 404) await load().catch(() => undefined)
    } finally {
      setConfirming(null)
      setBusy(false)
    }
  }

  const act =
    'rounded-md border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50'

  return (
    <section>
      <h1 className="text-2xl font-semibold text-slate-900">Documents</h1>
      {error && <p role="alert" className="mt-4 rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
      {docs === null && !error && <p className="mt-4 text-sm text-slate-500">Loading…</p>}
      {docs !== null && docs.length === 0 && <p className="mt-4 text-sm text-slate-500">No documents yet.</p>}
      {docs !== null && docs.length > 0 && (
        <div className="mt-4 overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
          <table className="min-w-full divide-y divide-slate-200 text-sm">
            <thead className="bg-slate-50 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
              <tr><th className="px-4 py-3">Title</th><th className="px-4 py-3">Type</th><th className="px-4 py-3">Size</th><th className="px-4 py-3">Status</th><th className="px-4 py-3">Uploaded</th><th className="px-4 py-3">Actions</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {docs.map((d) => (
                <tr key={d.id}>
                  <td className="px-4 py-3 text-slate-900 break-words">{d.title}</td>
                  <td className="px-4 py-3 text-slate-600">{d.source_type ?? '-'}</td>
                  <td className="px-4 py-3 text-slate-600">{d.char_count === null ? '-' : `${d.char_count} characters`}</td>
                  <td className="px-4 py-3 text-slate-600">{statusLabel(d)}</td>
                  <td className="px-4 py-3 text-slate-600">{new Date(d.created_at).toLocaleDateString('en-GB')}</td>
                  <td className="space-x-2 whitespace-nowrap px-4 py-3">
                    {confirming === d.id ? (
                      <>
                        <button className={act} disabled={busy} onClick={() => void remove(d.id)}>Confirm delete</button>
                        <button className={act} disabled={busy} onClick={() => setConfirming(null)}>Cancel</button>
                      </>
                    ) : (
                      <button className={act} disabled={busy} onClick={() => setConfirming(d.id)}>Delete</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
