import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { AuthProvider } from './auth'

function mockMe(status: number, body: unknown = {}) {
  vi.stubGlobal(
    'fetch',
    vi.fn((url: string) =>
      Promise.resolve(
        url === '/api/admin/users'
          ? new Response('[]', { status: 200 })
          : new Response(JSON.stringify(body), { status }),
      ),
    ),
  )
}

async function renderAt(path: string) {
  render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider>
        <App />
      </AuthProvider>
    </MemoryRouter>,
  )
}

const me = (role: string) => ({ id: '1', email: 'a@x.com', role, is_active: true })

describe('routing', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('sends anonymous users to login', async () => {
    mockMe(401)
    await renderAt('/search')
    expect(await screen.findByRole('heading', { name: 'Login' })).toBeInTheDocument()
  })

  it('keeps members out of admin pages', async () => {
    mockMe(200, me('member'))
    await renderAt('/users')
    expect(await screen.findByRole('heading', { name: 'Ask' })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Users' })).toBeNull()
  })

  it('keeps members out of raw search', async () => {
    mockMe(200, me('member'))
    await renderAt('/search')
    expect(await screen.findByRole('heading', { name: 'Ask' })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Search' })).toBeNull()
  })

  it('lets admins into admin pages', async () => {
    mockMe(200, me('admin'))
    await renderAt('/users')
    expect(await screen.findByRole('heading', { name: 'Users' })).toBeInTheDocument()
  })
})
