import { render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import Documents from './Documents'

const base = { source_type: 'pdf', char_count: 10, created_at: '2026-02-01T10:00:00Z' }

function doc(id: string, title: string, status: string, error: string | null = null) {
  return { id, title, status, error, ...base }
}

function setup(...lists: unknown[][]) {
  const f = vi.fn<(url: string) => Promise<Response>>()
  lists.forEach((l, i) => {
    const r = () => Promise.resolve(new Response(JSON.stringify(l), { status: 200 }))
    if (i === lists.length - 1) f.mockImplementation(r)
    else f.mockImplementationOnce(r)
  })
  vi.stubGlobal('fetch', f)
  render(<Documents />)
  return f
}

describe('Documents status', () => {
  afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals() })

  it('shows ready, processing and failed states', async () => {
    setup([
      doc('a', 'A', 'ready'),
      doc('b', 'B', 'processing'),
      doc('c', 'C', 'failed', 'scanned_pdf'),
      doc('d', 'D', 'failed', 'something_new'),
    ])
    expect(await screen.findByText('Ready')).toBeInTheDocument()
    expect(screen.getByText('Processing…')).toBeInTheDocument()
    expect(screen.getByText('Failed: No selectable text (scanned PDF)')).toBeInTheDocument()
    expect(screen.getByText('Failed: Failed')).toBeInTheDocument()
  })

  it('refreshes every 3 seconds while something is processing, then stops', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const f = setup([doc('a', 'A', 'processing')], [doc('a', 'A', 'ready')])
    expect(await screen.findByText('Processing…')).toBeInTheDocument()
    expect(f).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(3100)
    expect(await screen.findByText('Ready')).toBeInTheDocument()
    expect(f).toHaveBeenCalledTimes(2)
    await vi.advanceTimersByTimeAsync(10000)
    expect(f).toHaveBeenCalledTimes(2)
  })

  it('does not poll when nothing is processing', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const f = setup([doc('a', 'A', 'ready')])
    expect(await screen.findByText('Ready')).toBeInTheDocument()
    await vi.advanceTimersByTimeAsync(10000)
    expect(f).toHaveBeenCalledTimes(1)
  })
})
