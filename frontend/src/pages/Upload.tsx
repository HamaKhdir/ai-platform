import { useState } from 'react'
import type { FormEvent } from 'react'
import { ApiError, request } from '../api'

function messageFor(e: unknown, file = false): string {
  if (e instanceof ApiError) {
    if (e.status === 403) return 'Admin access required'
    if (file && e.status === 413) return 'File is too large (max 2 MB for text files, 25 MB for PDF)'
    if (file && e.status === 415) return 'Only .txt, .md, .docx and .pdf files are supported'
    if (file && e.status === 422) return 'The file could not be read as text, or has no text'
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
  const [queued, setQueued] = useState(false)
  const [busy, setBusy] = useState(false)
  const [mode, setMode] = useState<'text' | 'file'>('text')
  const [fileTitle, setFileTitle] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [fileKey, setFileKey] = useState(0)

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

  async function onSubmitFile(ev: FormEvent) {
    ev.preventDefault()
    if (!file) return
    setBusy(true)
    setError(null)
    setDone(false)
    try {
      const form = new FormData()
      form.append('file', file)
      if (fileTitle.trim()) form.append('title', fileTitle.trim())
      await request('POST', '/documents/file', form)
      setQueued(file.name.toLowerCase().endsWith('.pdf'))
      setDone(true)
      setFile(null)
      setFileTitle('')
      setFileKey((k) => k + 1)
    } catch (e) {
      setError(messageFor(e, true))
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
      <div role="tablist" className="mt-4 inline-flex rounded-md border border-slate-200 bg-white p-1 text-sm">
        {(['text', 'file'] as const).map((m) => (
          <button
            key={m}
            type="button"
            role="tab"
            aria-selected={mode === m}
            onClick={() => { setMode(m); setError(null); setDone(false) }}
            className={`rounded px-4 py-1.5 font-medium ${mode === m ? 'bg-brand-600 text-white' : 'text-slate-600 hover:bg-slate-50'}`}
          >
            {m === 'text' ? 'Text' : 'File'}
          </button>
        ))}
      </div>
      {mode === 'file' && (
        <form onSubmit={onSubmitFile} className="mt-4 space-y-4 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-6">
          <label className="block text-sm font-medium text-slate-700">
            File
            <input
              key={fileKey}
              type="file"
              accept=".txt,.md,.docx,.pdf"
              className="mt-1 block w-full text-sm text-slate-600 file:mr-3 file:cursor-pointer file:rounded-md file:border-0 file:bg-brand-600 file:px-4 file:py-2 file:text-sm file:font-semibold file:text-white hover:file:bg-brand-700"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
          </label>
          <p className="text-xs text-slate-500">Supported: TXT, MD, DOCX (up to 2 MB), PDF (up to 25 MB)</p>
          {!file && <p className="text-xs text-slate-500">Choose a file first.</p>}
          <label className="block text-sm font-medium text-slate-700">
            File title (optional)
            <input className={field} value={fileTitle} maxLength={500} onChange={(e) => setFileTitle(e.target.value)} />
          </label>
          <button
            type="submit"
            disabled={busy || !file}
            className="w-full rounded-md bg-brand-600 px-5 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-60 sm:w-auto"
          >
            {busy ? 'Uploading…' : 'Upload file'}
          </button>
          {error && <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
          {done && <p role="status" className="rounded-md bg-green-50 px-3 py-2 text-sm text-green-700">{queued ? 'Uploaded. It is being processed and will show as Ready in Documents.' : 'Document uploaded'}</p>}
        </form>
      )}
      {mode === 'text' && <form onSubmit={onSubmit} className="mt-4 space-y-4 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-6">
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
      </form>}
    </section>
  )
}
