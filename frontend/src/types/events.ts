import type { ID } from './business'

export const TERMINAL_EVENT_TYPES = [
  'run_completed',
  'run_failed',
  'run_cancelled',
] as const

export const ALL_EVENT_TYPES = [
  'run_queued',
  'run_started',
  'snapshot_checked',
  'iteration_started',
  'iteration_completed',
  'agent_started',
  'agent_completed',
  'tool_started',
  'tool_completed',
  'strategy_proposed',
  'validation_failed',
  'simulation_completed',
  'strategy_ranked',
  ...TERMINAL_EVENT_TYPES,
] as const

export type EventType = (typeof ALL_EVENT_TYPES)[number]
export type TerminalEventType = (typeof TERMINAL_EVENT_TYPES)[number]

export interface ExecutionEvent {
  run_id: ID
  sequence_number: number
  timestamp: string
  agent_name: string | null
  event_type: string
  message: string
  payload: Record<string, unknown>
}
