const KNOWN_CODES = new Set(['exists', 'last_admin', 'not_found', 'weak_password', 'budget_exceeded'])

export class ApiError extends Error {
  status: number
  code: string | null

  constructor(status: number, message: string, code: string | null = null) {
    super(message)
    this.status = status
    this.code = code
  }
}

const UNSAFE = new Set(['POST', 'PUT', 'PATCH', 'DELETE'])

export function readCookie(name: string): string | null {
  const hit = document.cookie.split('; ').find((c) => c.startsWith(`${name}=`))
  return hit ? decodeURIComponent(hit.slice(name.length + 1)) : null
}

async function send<T>(method: string, path: string, body?: unknown): Promise<T | null> {
  const headers: Record<string, string> = {}
  const isForm = body instanceof FormData
  if (body !== undefined && !isForm) headers['Content-Type'] = 'application/json'
  if (UNSAFE.has(method)) {
    const csrf = readCookie('csrf_token')
    if (csrf) headers['X-CSRF-Token'] = csrf
  }
  const res = await fetch(`/api${path}`, {
    method,
    headers,
    credentials: 'same-origin',
    body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
  })
  if (res.status === 204) return null
  if (res.status === 503) throw new ApiError(503, 'Service temporarily unavailable')
  if (!res.ok) {
    const detail = await res.json().then((j: { detail?: unknown }) => j.detail).catch(() => null)
    const code = typeof detail === 'string' && KNOWN_CODES.has(detail) ? detail : null
    throw new ApiError(res.status, res.status === 401 ? 'Not authenticated' : `Request failed (${res.status})`, code)
  }
  return (await res.json()) as T
}

let inflight: Promise<boolean> | null = null

function refreshOnce(): Promise<boolean> {
  if (!inflight) {
    const csrf = readCookie('csrf_token')
    inflight = fetch('/api/auth/refresh', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...(csrf ? { 'X-CSRF-Token': csrf } : {}) },
      credentials: 'same-origin',
      body: '{}',
    })
      .then((r) => r.ok)
      .catch(() => false)
      .finally(() => {
        inflight = null
      })
  }
  return inflight
}

export async function request<T>(method: string, path: string, body?: unknown): Promise<T | null> {
  try {
    return await send<T>(method, path, body)
  } catch (e) {
    if (e instanceof ApiError && e.status === 401 && !path.startsWith('/auth/') && (await refreshOnce())) {
      return send<T>(method, path, body)
    }
    throw e
  }
}
