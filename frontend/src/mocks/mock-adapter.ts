import type { ID } from '@/types/business'
import type {
  ApplyStrategyInput,
  Candidate,
  Comparison,
  SimulationResult,
  SimulationResultsPair,
} from '@/types/recovery'
import type { Simulation } from '@/types/simulation'
import { ApiError } from '@/utils/errors'
import {
  FURNITURE_IDS,
  makeSyntheticRecoveryResult,
  SYNTHETIC_BASELINE_RESULT,
  SYNTHETIC_CANDIDATES,
  SYNTHETIC_DISRUPTED_RESULT,
  SYNTHETIC_FURNITURE_SIMULATION,
} from './fixtures/furniture'

const STORAGE_KEY = 'chainreaction_v1_mock_mode'

const envDefault = String(import.meta.env.VITE_ENABLE_V1_MOCK ?? '').toLowerCase() === 'true'

/**
 * Explicit opt-in flag for V1-target simulation/comparison/strategy routes
 * that are not yet implemented in the backend. Never triggers silently on error.
 */
export function isV1MockEnabled(): boolean {
  if (typeof window === 'undefined') return envDefault
  const stored = window.sessionStorage.getItem(STORAGE_KEY)
  if (stored === 'true') return true
  if (stored === 'false') return false
  return envDefault
}

export function setV1MockEnabled(enabled: boolean): void {
  if (typeof window !== 'undefined') {
    window.sessionStorage.setItem(STORAGE_KEY, enabled ? 'true' : 'false')
  }
}

// Preview actions reference the fixture IDs, even when opened from a saved scenario.
export function strategySnapshot(mock: boolean, simulation?: Simulation) {
  return (mock ? SYNTHETIC_FURNITURE_SIMULATION : simulation)?.business_snapshot
}

interface MockScenarioState {
  baseline: SimulationResult | null
  disrupted: SimulationResult | null
  selectedStrategyId: ID | null
}

const scenarioStore = new Map<ID, MockScenarioState>()

function getState(simulationId: ID): MockScenarioState {
  let state = scenarioStore.get(simulationId)
  if (!state) {
    state = { baseline: null, disrupted: null, selectedStrategyId: null }
    scenarioStore.set(simulationId, state)
  }
  return state
}

const delay = (ms = 350) => new Promise((resolve) => setTimeout(resolve, ms))

export const v1MockAdapter = {
  async runBaseline(simulationId: ID): Promise<SimulationResult> {
    await delay(400)
    const state = getState(simulationId)
    state.baseline = SYNTHETIC_BASELINE_RESULT
    return state.baseline
  },

  async runDisruption(simulationId: ID): Promise<SimulationResult> {
    await delay(400)
    const state = getState(simulationId)
    if (!state.baseline) {
      throw new ApiError({
        status: 409,
        code: 'CONFLICT',
        message: 'Run the baseline simulation before running the disrupted scenario.',
      })
    }
    state.disrupted = SYNTHETIC_DISRUPTED_RESULT
    return state.disrupted
  },

  async getSimulationResults(simulationId: ID): Promise<SimulationResultsPair> {
    await delay(150)
    const state = getState(simulationId)
    return {
      baseline: state.baseline,
      disrupted: state.disrupted,
    }
  },

  async getRunStrategies(_runId: ID): Promise<Candidate[]> {
    await delay(200)
    return SYNTHETIC_CANDIDATES
  },

  async getStrategy(strategyId: ID): Promise<Candidate> {
    await delay(150)
    const found = SYNTHETIC_CANDIDATES.find((c) => c.strategy.id === strategyId)
    if (!found) {
      throw new ApiError({ status: 404, code: 'NOT_FOUND', message: 'Strategy not found.' })
    }
    return found
  },

  async getComparison(simulationId: ID, runId?: ID): Promise<Comparison> {
    await delay(200)
    const state = getState(simulationId)
    return {
      simulation_id: simulationId,
      business_version: 1,
      baseline: state.baseline ?? SYNTHETIC_BASELINE_RESULT,
      disrupted: state.disrupted ?? SYNTHETIC_DISRUPTED_RESULT,
      recovery: makeSyntheticRecoveryResult(simulationId, runId ?? FURNITURE_IDS.run),
      selected_strategy_id: state.selectedStrategyId,
    }
  },

  async applyStrategy(simulationId: ID, input: ApplyStrategyInput): Promise<Simulation> {
    await delay(300)
    if (!input.confirmed) {
      throw new ApiError({
        status: 422,
        code: 'VALIDATION_ERROR',
        message: 'Explicit human confirmation is required.',
      })
    }
    const found = SYNTHETIC_CANDIDATES.find((c) => c.strategy.id === input.strategy_id)
    if (!found || !found.result.is_feasible || found.rank === null) {
      throw new ApiError({
        status: 422,
        code: 'VALIDATION_ERROR',
        message: 'Only a feasible ranked strategy may be approved.',
      })
    }
    const state = getState(simulationId)
    state.selectedStrategyId = input.strategy_id
    return {
      ...SYNTHETIC_FURNITURE_SIMULATION,
      id: simulationId,
      selected_strategy_id: input.strategy_id,
      status: 'completed',
      updated_at: new Date().toISOString(),
    }
  },
}
