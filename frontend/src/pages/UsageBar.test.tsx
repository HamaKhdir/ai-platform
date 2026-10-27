import { render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import UsageBar from './UsageBar'

const auth = vi.hoisted(() => ({ role: 'admin' as 'admin' | 'member' }))
vi.mock('../auth', () => ({ useAuth: () => ({ user: { role: auth.role } }) }))

function setup(status = 200, body: unknown = { questions: 42, limit: 500 }) {
  const f = vi.fn<(url: string) => Promise<Response>>(() =>
    Promise.resolve(new Response(JSON.stringify(body), { status })))
  vi.stubGlobal('fetch', f)
  return f
}

describe('UsageBar', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    auth.role = 'admin'
  })

  it('shows this month usage to admins', async () => {
    const f = setup()
    render(<UsageBar refreshKey={0} />)
    expect(await screen.findByText('Questions this month: 42 / 500')).toBeInTheDocument()
    expect(f.mock.calls[0][0]).toBe('/api/usage')
  })

  it('does not call the api or render anything for members', () => {
    auth.role = 'member'
    const f = setup()
    const { container } = render(<UsageBar refreshKey={0} />)
    expect(f).not.toHaveBeenCalled()
    expect(container).toBeEmptyDOMElement()
  })

  it('warns at 90 percent', async () => {
    setup(200, { questions: 450, limit: 500 })
    render(<UsageBar refreshKey={0} />)
    expect(await screen.findByText('Questions this month: 450 / 500')).toHaveClass('text-amber-700')
  })

  it('stays silent when the request fails', async () => {
    const f = setup(500, { detail: 'x' })
    const { container } = render(<UsageBar refreshKey={0} />)
    await vi.waitFor(() => expect(f).toHaveBeenCalled())
    expect(container).toBeEmptyDOMElement()
  })

  it('reloads when the refresh key changes', async () => {
    const f = setup()
    const { rerender } = render(<UsageBar refreshKey={0} />)
    await screen.findByText('Questions this month: 42 / 500')
    f.mockImplementation(() =>
      Promise.resolve(new Response(JSON.stringify({ questions: 43, limit: 500 }), { status: 200 })))
    rerender(<UsageBar refreshKey={1} />)
    expect(await screen.findByText('Questions this month: 43 / 500')).toBeInTheDocument()
    expect(f).toHaveBeenCalledTimes(2)
  })
})
