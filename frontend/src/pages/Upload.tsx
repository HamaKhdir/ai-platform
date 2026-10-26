import { useState } from 'react'
import type { FormEvent } from 'react'
import { ApiError, request } from '../api'

function messageFor(e: unknown): string {
  if (e instanceof ApiError) {
    if (e.status === 403) return 'Admin access required'
    if (e.status === 422) return 'Document has no text'
    if (e.status === 429) return 'Too many uploads, try again later'
    if (e.status === 502 || e.status === 503) return 'Upload is temporarily unavailable'
  }
  return 'Something went wrong'
}

export default function Upload() {
  const [title, setTitle] = useState('')
  const [text, setText] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState(false)
  const [busy, setBusy] = useState(false)

  async function onSubmit(ev: FormEvent) {
    ev.preventDefault()
    setBusy(true)
    setError(null)
    setDone(false)
    try {
      await request('POST', '/documents', { title: title.trim(), text })
      setDone(true)
      setTitle('')
      setText('')
    } catch (e) {
      setError(messageFor(e))
    } finally {
      setBusy(false)
    }
  }

  const field =
    'mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 text-sm shadow-sm focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-100'

  return (
    <section>
      <h1 className="text-2xl font-semibold text-slate-900">Upload</h1>
      <p className="mt-1 text-sm text-slate-500">Add a document so it can be searched.</p>
      <form onSubmit={onSubmit} className="mt-4 space-y-4 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-6">
        <label className="block text-sm font-medium text-slate-700">
          Title
          <input className={field} value={title} maxLength={500} onChange={(e) => setTitle(e.target.value)} required />
        </label>
        <label className="block text-sm font-medium text-slate-700">
          Text
          <textarea className={`${field} min-h-48`} value={text} maxLength={200000} onChange={(e) => setText(e.target.value)} required />
        </label>
        <button
          type="submit"
          disabled={busy}
          className="w-full rounded-md bg-brand-600 px-5 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-60 sm:w-auto"
        >
          {busy ? 'Uploading…' : 'Upload'}
        </button>
        {error && <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
        {done && <p role="status" className="rounded-md bg-green-50 px-3 py-2 text-sm text-green-700">Document uploaded</p>}
      </form>
    </section>
  )
}
