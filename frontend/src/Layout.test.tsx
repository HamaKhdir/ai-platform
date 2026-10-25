import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { AuthProvider } from './auth'
import Layout from './Layout'

const json = (body: unknown, status = 200) =>
  Promise.resolve(new Response(JSON.stringify(body), { status }))

function setup(role: string) {
  const fetchMock = vi.fn((url: string) => {
    if (url === '/api/me') return json({ id: '1', email: 'a@x.com', role, is_active: true })
    if (url === '/api/auth/logout') return Promise.resolve(new Response(null, { status: 204 }))
    return json({})
  })
  vi.stubGlobal('fetch', fetchMock)
  render(
    <MemoryRouter initialEntries={['/search']}>
      <AuthProvider>
        <Routes>
          <Route element={<Layout />}>
            <Route path="/search" element={<p>page</p>} />
          </Route>
          <Route path="/login" element={<h1>Login</h1>} />
        </Routes>
      </AuthProvider>
    </MemoryRouter>,
  )
  return fetchMock
}

describe('Layout', () => {
  beforeEach(() => {
    document.cookie = 'csrf_token=tok; path=/'
  })
  afterEach(() => {
    vi.unstubAllGlobals()
    document.cookie = 'csrf_token=; path=/; max-age=0'
  })

  it('shows only Search to members', async () => {
    setup('member')
    expect(await screen.findByText('a@x.com')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Search' })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Upload' })).toBeNull()
    expect(screen.queryByRole('link', { name: 'Users' })).toBeNull()
  })

  it('shows admin links to admins', async () => {
    setup('admin')
    expect(await screen.findByRole('link', { name: 'Upload' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Users' })).toBeInTheDocument()
  })

  it('logs out with the csrf header and goes to login', async () => {
    const f = setup('member')
    await userEvent.setup().click(await screen.findByRole('button', { name: 'Log out' }))
    expect(await screen.findByRole('heading', { name: 'Login' })).toBeInTheDocument()
    const call = f.mock.calls.find((c) => c[0] === '/api/auth/logout') as unknown as [string, { headers: Record<string, string> }]
    expect(call[1].headers['X-CSRF-Token']).toBe('tok')
  })
})
