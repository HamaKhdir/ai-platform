import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, readCookie, request } from './api'

const ok = (body: unknown = {}, status = 200) =>
  Promise.resolve(new Response(status === 204 ? null : JSON.stringify(body), { status }))

describe('api.request', () => {
  const fetchMock = vi.fn()

  beforeEach(() => {
    vi.stubGlobal('fetch', fetchMock)
    document.cookie = 'csrf_token=abc123; path=/'
  })
  afterEach(() => {
    fetchMock.mockReset()
    vi.unstubAllGlobals()
    document.cookie = 'csrf_token=; path=/; max-age=0'
  })

  it('sends csrf header on unsafe methods only', async () => {
    fetchMock.mockImplementation(() => ok())
    await request('POST', '/documents', { a: 1 })
    await request('GET', '/me')
    expect(fetchMock.mock.calls[0][1].headers['X-CSRF-Token']).toBe('abc123')
    expect(fetchMock.mock.calls[1][1].headers['X-CSRF-Token']).toBeUndefined()
  })

  it('uses same-origin credentials and the /api prefix', async () => {
    fetchMock.mockImplementation(() => ok())
    await request('GET', '/me')
    expect(fetchMock.mock.calls[0][0]).toBe('/api/me')
    expect(fetchMock.mock.calls[0][1].credentials).toBe('same-origin')
  })

  it('never sends an Authorization header', async () => {
    fetchMock.mockImplementation(() => ok())
    await request('POST', '/auth/login', { x: 1 })
    expect(fetchMock.mock.calls[0][1].headers.Authorization).toBeUndefined()
  })

  it('sends FormData as is, without a json content type, and with csrf', async () => {
    fetchMock.mockImplementation(() => ok())
    const form = new FormData()
    form.append('file', new Blob(['hello']), 'a.txt')
    await request('POST', '/documents/file', form)
    const init = fetchMock.mock.calls[0][1]
    expect(init.body).toBe(form)
    expect(init.headers['Content-Type']).toBeUndefined()
    expect(init.headers['X-CSRF-Token']).toBe('abc123')
  })

  it('still sends plain objects as json', async () => {
    fetchMock.mockImplementation(() => ok())
    await request('POST', '/documents', { a: 1 })
    const init = fetchMock.mock.calls[0][1]
    expect(init.headers['Content-Type']).toBe('application/json')
    expect(init.body).toBe('{"a":1}')
  })

  it('maps 401 and 503 to ApiError with safe messages', async () => {
    fetchMock.mockImplementationOnce(() => ok({ detail: 'secret server text' }, 401))
    await expect(request('POST', '/auth/login', {})).rejects.toMatchObject({ status: 401, message: 'Not authenticated' })
    fetchMock.mockImplementationOnce(() => ok({ detail: 'redis down' }, 503))
    const err = await request('POST', '/auth/login', {}).catch((e) => e)
    expect(err).toBeInstanceOf(ApiError)
    if (err instanceof ApiError) {
      expect(err.message).toBe('Service temporarily unavailable')
      expect(err.status).toBe(503)
    }
  })

  it('never exposes server error text on other failures', async () => {
    fetchMock.mockImplementationOnce(() => ok({ detail: 'SQL: select * from users' }, 500))
    const err = await request('GET', '/me').catch((e) => e)
    expect(err).toBeInstanceOf(ApiError)
    if (err instanceof ApiError) {
      expect(err.status).toBe(500)
      expect(err.message).toBe('Request failed (500)')
      expect(err.message).not.toContain('SQL')
    }
  })

  it('exposes only known error codes', async () => {
    fetchMock.mockImplementationOnce(() => ok({ detail: 'last_admin' }, 409))
    await expect(request('PATCH', '/admin/users/1', {})).rejects.toMatchObject({ status: 409, code: 'last_admin' })
    fetchMock.mockImplementationOnce(() => ok({ detail: 'SQL: drop table users' }, 409))
    await expect(request('PATCH', '/admin/users/1', {})).rejects.toMatchObject({ status: 409, code: null })
    fetchMock.mockImplementationOnce(() => ok({ detail: { x: 1 } }, 422))
    await expect(request('POST', '/admin/users', {})).rejects.toMatchObject({ code: null })
  })

  it('returns null on 204', async () => {
    fetchMock.mockImplementation(() => ok(null, 204))
    expect(await request('POST', '/auth/logout', {})).toBeNull()
  })

  it('readCookie returns null when missing', () => {
    expect(readCookie('nope')).toBeNull()
  })
})

describe('api.request refresh', () => {
  const fm = vi.fn()
  beforeEach(() => {
    vi.stubGlobal('fetch', fm)
    document.cookie = 'csrf_token=abc123; path=/'
  })
  afterEach(() => {
    fm.mockReset()
    vi.unstubAllGlobals()
    document.cookie = 'csrf_token=; path=/; max-age=0'
  })

  it('refreshes once after a 401 and retries the request', async () => {
    fm.mockImplementation((url: string) => {
      if (url === '/api/auth/refresh') return ok({}, 200)
      return fm.mock.calls.filter((c) => c[0] === '/api/me').length === 1 ? ok({}, 401) : ok({ id: 1 })
    })
    expect(await request('GET', '/me')).toEqual({ id: 1 })
    expect(fm.mock.calls.map((c) => c[0])).toEqual(['/api/me', '/api/auth/refresh', '/api/me'])
    expect(fm.mock.calls[1][1].headers['X-CSRF-Token']).toBe('abc123')
  })

  it('shares one refresh between concurrent 401s', async () => {
    let me = 0
    fm.mockImplementation((url: string) => {
      if (url === '/api/auth/refresh') return ok({}, 200)
      me += 1
      return me <= 2 ? ok({}, 401) : ok({ ok: true })
    })
    await Promise.all([request('GET', '/me'), request('GET', '/search?q=a')])
    expect(fm.mock.calls.filter((c) => c[0] === '/api/auth/refresh')).toHaveLength(1)
  })

  it('does not refresh for /auth/ paths', async () => {
    fm.mockImplementation(() => ok({}, 401))
    await expect(request('POST', '/auth/login', {})).rejects.toMatchObject({ status: 401 })
    expect(fm.mock.calls.filter((c) => c[0] === '/api/auth/refresh')).toHaveLength(0)
  })

  it('gives up with 401 when the refresh fails', async () => {
    fm.mockImplementation(() => ok({}, 401))
    await expect(request('GET', '/me')).rejects.toMatchObject({ status: 401 })
    expect(fm.mock.calls).toHaveLength(2)
  })
})
