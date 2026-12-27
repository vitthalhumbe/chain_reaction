import type { BusinessSnapshot, ID } from './business'

export type DisruptionType = 'supplier_shutdown' | 'factory_breakdown' | 'demand_surge'

export interface Disruption {
  type: DisruptionType
  target_id: ID
  start_day: number
  duration_days: number
  severity: number | null
  multiplier: number | null
}

export type DisruptionWriteInput =
  | {
      type: 'supplier_shutdown' | 'factory_breakdown'
      target_id: ID
      start_day: number
      duration_days: number
      severity: number
    }
  | {
      type: 'demand_surge'
      target_id: ID
      start_day: number
      duration_days: number
      multiplier: number
    }

export interface SimulationSummary {
  id: ID
  business_id: ID
  name: string
  business_version: number
  disruption: Disruption | null
  status: string
  selected_strategy_id: ID | null
  created_at: string
  updated_at: string
}

export interface Simulation extends SimulationSummary {
  business_snapshot: BusinessSnapshot
}

export interface SimulationCreateInput {
  name: string
  disruption?: DisruptionWriteInput | null
}

export interface SimulationPatchInput {
  name?: string
  disruption?: DisruptionWriteInput | null
}
