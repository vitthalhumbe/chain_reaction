import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest'
import { apiRequest, buildApiUrl } from '@/services/api-client'
import { subscribeToRunEvents } from '@/services/events.service'
import type { ExecutionEvent } from '@/types/events'

describe('api-client contracts', () => {
  const originalFetch = globalThis.fetch

  beforeEach(() => {
    vi.restoreAllMocks()
  })

  afterEach(() => {
    globalThis.fetch = originalFetch
  })

  it('prefixes /api/v1 exactly once', () => {
    expect(buildApiUrl('/businesses')).toMatch(/\/api\/v1\/businesses$/)
    expect(buildApiUrl('/api/v1/health')).toMatch(/\/api\/v1\/health$/)
    expect(buildApiUrl('/api/v1/businesses')).not.toContain('/api/v1/api/v1')
  })

  it('omits Content-Type when sending no JSON body and handles 204 cleanly', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
    globalThis.fetch = fetchMock as unknown as typeof fetch

    const res = await apiRequest<void>('/auth/logout', { method: 'POST' })
    expect(res).toBeUndefined()

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(init.credentials).toBe('include')
    const headers = init.headers as Record<string, string>
    expect(headers['Content-Type']).toBeUndefined()
  })

  it('sets Content-Type application/json when body is present', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ status: 'ok' }), {
        status: 200,
        headers: { 'content-type': 'application/json' },
      }),
    )
    globalThis.fetch = fetchMock as unknown as typeof fetch

    await apiRequest('/businesses', { method: 'POST', body: { name: 'Demo' } })
    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    const headers = init.headers as Record<string, string>
    expect(headers['Content-Type']).toBe('application/json')
  })
})

describe('SSE event subscription (dedupe + terminal close)', () => {
  it('uses named listeners, deduplicates sequence numbers, and closes on terminal event', () => {
    const listeners = new Map<string, (e: MessageEvent<string>) => void>()
    let closed = false

    class MockEventSource {
      url: string
      onopen: (() => void) | null = null
      onerror: ((e: Event) => void) | null = null
      constructor(url: string) {
        this.url = url
      }
      addEventListener(type: string, cb: (e: MessageEvent<string>) => void) {
        listeners.set(type, cb)
      }
      close() {
        closed = true
      }
    }

    vi.stubGlobal('EventSource', MockEventSource)

    const received: ExecutionEvent[] = []
    subscribeToRunEvents(
      { run_id: 'run-1', events_url: '/api/v1/recovery-runs/run-1/events' },
      0,
      { onEvent: (e) => received.push(e) },
    )

    const emit = (type: string, seq: number, runId = 'run-1') => {
      const evt: ExecutionEvent = {
        run_id: runId,
        sequence_number: seq,
        timestamp: '2026-01-01T00:00:00Z',
        agent_name: 'procurement',
        event_type: type,
        message: `Event ${seq}`,
        payload: {},
      }
      listeners.get(type)?.({ data: JSON.stringify(evt) } as MessageEvent<string>)
    }

    emit('agent_started', 1)
    emit('agent_started', 1) // duplicate
    emit('agent_completed', 2, 'other-run') // wrong run
    emit('run_completed', 3)
    emit('agent_completed', 4) // after terminal close

    expect(received.map((e) => e.sequence_number)).toEqual([1, 3])
    expect(closed).toBe(true)

    vi.unstubAllGlobals()
  })
})
