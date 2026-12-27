import type { ID, Money, Units } from './business'

export type Agent = 'orchestrator' | 'procurement' | 'production' | 'finance' | 'logistics'

export type RunMode = 'check' | 'live'
export type RunStatus = 'queued' | 'running' | 'completed' | 'failed' | 'cancelled'

export interface Run {
  run_id: ID
  simulation_id: ID
  execution_mode: RunMode
  status: RunStatus
  iteration_count: number
  started_at: string | null
  completed_at: string | null
  error_code: string | null
  error_message: string | null
  last_sequence: number
  events_url: string
}

export type Action =
  | {
      type: 'purchase_material'
      supplier_id: ID
      material_id: ID
      quantity_per_day: number
      start_day: number
      end_day: number
    }
  | {
      type: 'set_production_cap'
      factory_id: ID
      daily_cap: number
      start_day: number
      end_day: number
    }
  | {
      type: 'allocate_inventory'
      order_id: ID
      priority: number
      start_day: number
      end_day: number
    }

export interface Strategy {
  id: ID
  name: string
  actions: Action[]
  rationale: string
  source_agents: Agent[]
}

export interface Issue {
  code: string
  field: string
  message: string
  day: number | null
  action_index: number | null
}

export interface Metrics {
  total_demand: number
  total_fulfilled: number
  fulfillment_percentage: number
  final_backlog: number
  gross_revenue_minor: Money
  normal_procurement_cost_minor: Money
  emergency_procurement_cost_minor: Money
  operating_cost_minor: Money
  total_cost_minor: Money
  remaining_budget_minor: Money
}

export interface DailyResult {
  day: number
  arrivals: Units
  raw_inventory: Units
  finished_inventory: Units
  production: Units
  demand: Units
  fulfillment: Units
  backlog: Units
  gross_revenue_minor: Money
  normal_procurement_cost_minor: Money
  emergency_procurement_cost_minor: Money
  operating_cost_minor: Money
  emergency_committed_minor: Money
}

export interface SimulationResult {
  is_feasible: boolean
  metrics: Metrics | null
  daily_results: DailyResult[]
  validation_errors: Issue[]
  assumptions: string[]
}

export interface SimulationResultsPair {
  baseline: SimulationResult | null
  disrupted: SimulationResult | null
}

export interface Candidate {
  strategy: Strategy
  result: SimulationResult
  rank: number | null
}

export type RecoveryOutcome = 'improved' | 'no_improvement' | 'infeasible'

export interface RecoveryResult {
  run_id: ID
  simulation_id: ID
  iteration_count: number
  outcome: RecoveryOutcome
  best_strategy_id: ID | null
  candidates: Candidate[]
  unmet_objectives: string[]
}

export interface Comparison {
  simulation_id: ID
  business_version: number
  baseline: SimulationResult | null
  disrupted: SimulationResult | null
  recovery: RecoveryResult | null
  selected_strategy_id: ID | null
}

export interface ApplyStrategyInput {
  strategy_id: ID
  confirmed: true
}
