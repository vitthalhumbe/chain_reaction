import { ALL_EVENT_TYPES, TERMINAL_EVENT_TYPES, type ExecutionEvent } from '@/types/events'
import type { Run } from '@/types/recovery'
import { getApiOrigin } from './api-client'

export interface EventSubscriptionHandlers {
  onEvent: (event: ExecutionEvent) => void
  onOpen?: () => void
  onError?: (err: Event) => void
  onComplete?: () => void
}

const TERMINAL_SET = new Set<string>(TERMINAL_EVENT_TYPES)

/**
 * Opens an authenticated SSE stream for a recovery run.
 * - Uses named addEventListener handlers (never relies only on onmessage).
 * - Deduplicates by run_id and strictly increasing sequence_number.
 * - Closes automatically on terminal events or returned cleanup function.
 */
export function subscribeToRunEvents(
  run: Pick<Run, 'run_id' | 'events_url'>,
  afterSequence: number,
  handlers: EventSubscriptionHandlers,
): () => void {
  let cursor = afterSequence
  let closed = false

  const base = getApiOrigin()
  const url = new URL(run.events_url, base)
  if (cursor > 0) {
    url.searchParams.set('after', String(cursor))
  }

  const source = new EventSource(url.toString(), { withCredentials: true })

  const close = () => {
    if (!closed) {
      closed = true
      source.close()
    }
  }

  source.onopen = () => {
    if (!closed) handlers.onOpen?.()
  }

  source.onerror = (err) => {
    if (!closed) handlers.onError?.(err)
  }

  for (const eventType of ALL_EVENT_TYPES) {
    source.addEventListener(eventType, (raw) => {
      if (closed) return
      let parsed: ExecutionEvent
      try {
        parsed = JSON.parse((raw as MessageEvent<string>).data) as ExecutionEvent
      } catch {
        return
      }
      if (parsed.run_id !== run.run_id || parsed.sequence_number <= cursor) {
        return
      }
      cursor = parsed.sequence_number
      handlers.onEvent(parsed)
      if (TERMINAL_SET.has(eventType)) {
        close()
        handlers.onComplete?.()
      }
    })
  }

  return close
}
