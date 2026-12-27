import type { ApiErrorEnvelope } from '@/types/auth'
import { ApiError } from '@/utils/errors'

const rawBaseUrl = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim() ?? ''

/**
 * Resolves the API origin without trailing slash.
 * In development defaults to http://127.0.0.1:8000 per Frontend.md.
 * In production defaults to the current browser origin.
 */
export function getApiOrigin(): string {
  if (rawBaseUrl) {
    return rawBaseUrl.replace(/\/+$/, '').replace(/\/api\/v1$/, '')
  }
  if (typeof window !== 'undefined') {
    const { hostname, port, origin } = window.location
    if ((hostname === '127.0.0.1' || hostname === 'localhost') && port === '5173') {
      return `http://${hostname}:8000`
    }
    return origin
  }
  return 'http://127.0.0.1:8000'
}

export function buildApiUrl(path: string): string {
  const normalized = path.startsWith('/') ? path : `/${path}`
  const apiPath = normalized.startsWith('/api/v1') ? normalized : `/api/v1${normalized}`
  return `${getApiOrigin()}${apiPath}`
}

let unauthorizedHandler: (() => void) | null = null

export function setUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler
}

interface RequestOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE'
  body?: unknown
  signal?: AbortSignal
  suppressUnauthorized?: boolean
  headers?: Record<string, string>
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, signal, suppressUnauthorized = false, headers = {} } = options

  const reqHeaders: Record<string, string> = {
    Accept: 'application/json',
    ...headers,
  }

  let serializedBody: string | undefined
  if (body !== undefined) {
    // Only send Content-Type when actually sending JSON body per backend security rules.
    reqHeaders['Content-Type'] = 'application/json'
    serializedBody = JSON.stringify(body)
  }

  const response = await fetch(buildApiUrl(path), {
    method,
    credentials: 'include',
    headers: reqHeaders,
    body: serializedBody,
    signal,
  })

  if (response.status === 204) {
    return undefined as T
  }

  if (!response.ok) {
    const retryAfterRaw = response.headers.get('Retry-After')
    const retryAfterSeconds =
      retryAfterRaw && /^\d+$/.test(retryAfterRaw.trim()) ? Number(retryAfterRaw.trim()) : null

    let code = 'HTTP_ERROR'
    let message = `Request failed (${response.status})`
    let details: ApiErrorEnvelope['error']['details'] = []
    let requestId = response.headers.get('X-Request-ID')

    try {
      const payload = (await response.json()) as Partial<ApiErrorEnvelope>
      if (payload?.error) {
        code = payload.error.code ?? code
        message = payload.error.message ?? message
        details = Array.isArray(payload.error.details) ? payload.error.details : []
        requestId = payload.error.request_id ?? requestId
      }
    } catch {
      // Keep default message if error response isn't JSON.
    }

    if (response.status === 401 && !suppressUnauthorized && unauthorizedHandler) {
      unauthorizedHandler()
    }

    throw new ApiError({
      status: response.status,
      code,
      message,
      details,
      requestId,
      retryAfterSeconds,
    })
  }

  const contentType = response.headers.get('content-type') ?? ''
  if (!contentType.includes('application/json')) {
    return undefined as T
  }

  return (await response.json()) as T
}
