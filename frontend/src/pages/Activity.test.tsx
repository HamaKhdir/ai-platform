import { render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import Activity from './Activity'

const ROWS = [
  { id: 'a', user_email: 'boss@x.com', action: 'document.delete', target_title: 'Policy', created_at: '2026-02-01T10:00:00Z' },
  { id: 'b', user_email: null, action: 'other.thing', target_title: null, created_at: '2026-01-01T10:00:00Z' },
]

function setup(status = 200, body: unknown = ROWS) {
  const f = vi.fn<(url: string) => Promise<Response>>(() =>
    Promise.resolve(new Response(JSON.stringify(body), { status })))
  vi.stubGlobal('fetch', f)
  render(<Activity />)
  return f
}

describe('Activity', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('lists who did what to which document', async () => {
    const f = setup()
    expect(await screen.findByText('boss@x.com')).toBeInTheDocument()
    expect(screen.getByText('Deleted document')).toBeInTheDocument()
    expect(screen.getByText('Policy')).toBeInTheDocument()
    expect(f.mock.calls[0][0]).toBe('/api/audit')
  })

  it('shows Deleted user, the raw action and a dash when data is missing', async () => {
    setup()
    expect(await screen.findByText('Deleted user')).toBeInTheDocument()
    expect(screen.getByText('other.thing')).toBeInTheDocument()
    expect(screen.getByText('-')).toBeInTheDocument()
  })

  it('shows an empty message', async () => {
    setup(200, [])
    expect(await screen.findByText('No activity yet. Deleted documents will appear here.')).toBeInTheDocument()
  })

  it('shows a safe message on failure', async () => {
    setup(500, { detail: 'internal secret' })
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Something went wrong')
    expect(alert).not.toHaveTextContent('secret')
  })
})
