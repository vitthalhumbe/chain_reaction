import type { ID } from '@/types/business'
import type {
  ApplyStrategyInput,
  Candidate,
  Comparison,
  Run,
  RunMode,
  SimulationResult,
  SimulationResultsPair,
} from '@/types/recovery'
import type { Simulation } from '@/types/simulation'
import { apiRequest } from './api-client'
import { isV1MockEnabled, v1MockAdapter } from '@/mocks/mock-adapter'

export const recoveryService = {
  // === Existing Backend Endpoints ===

  startRun(simulationId: ID, mode: RunMode = 'live'): Promise<Run> {
    const query = mode === 'check' ? '?mode=check' : ''
    return apiRequest<Run>(`/simulations/${simulationId}/recovery-runs${query}`, {
      method: 'POST',
    })
  },

  getRun(runId: ID, signal?: AbortSignal): Promise<Run> {
    return apiRequest<Run>(`/recovery-runs/${runId}`, { signal })
  },

  cancelRun(runId: ID): Promise<Run> {
    return apiRequest<Run>(`/recovery-runs/${runId}/cancel`, {
      method: 'POST',
    })
  },

  // === V1 Target Endpoints (Explicit Mock Mode until backend lands) ===

  runBaseline(simulationId: ID): Promise<SimulationResult> {
    if (isV1MockEnabled()) {
      return v1MockAdapter.runBaseline(simulationId)
    }
    return apiRequest<SimulationResult>(`/simulations/${simulationId}/baseline`, {
      method: 'POST',
    })
  },

  runDisruption(simulationId: ID): Promise<SimulationResult> {
    if (isV1MockEnabled()) {
      return v1MockAdapter.runDisruption(simulationId)
    }
    return apiRequest<SimulationResult>(`/simulations/${simulationId}/disruption`, {
      method: 'POST',
    })
  },

  getSimulationResults(simulationId: ID, signal?: AbortSignal): Promise<SimulationResultsPair> {
    if (isV1MockEnabled()) {
      return v1MockAdapter.getSimulationResults(simulationId)
    }
    return apiRequest<SimulationResultsPair>(`/simulations/${simulationId}/results`, { signal })
  },

  getRunStrategies(runId: ID, signal?: AbortSignal): Promise<Candidate[]> {
    if (isV1MockEnabled()) {
      return v1MockAdapter.getRunStrategies(runId)
    }
    return apiRequest<Candidate[]>(`/recovery-runs/${runId}/strategies`, { signal })
  },

  getStrategy(strategyId: ID, signal?: AbortSignal): Promise<Candidate> {
    if (isV1MockEnabled()) {
      return v1MockAdapter.getStrategy(strategyId)
    }
    return apiRequest<Candidate>(`/strategies/${strategyId}`, { signal })
  },

  getComparison(simulationId: ID, runId?: ID | null, signal?: AbortSignal): Promise<Comparison> {
    if (isV1MockEnabled()) {
      return v1MockAdapter.getComparison(simulationId, runId ?? undefined)
    }
    const query = runId ? `?run_id=${encodeURIComponent(runId)}` : ''
    return apiRequest<Comparison>(`/simulations/${simulationId}/comparison${query}`, { signal })
  },

  applyStrategy(simulationId: ID, input: ApplyStrategyInput): Promise<Simulation> {
    if (isV1MockEnabled()) {
      return v1MockAdapter.applyStrategy(simulationId, input)
    }
    return apiRequest<Simulation>(`/simulations/${simulationId}/apply-strategy`, {
      method: 'POST',
      body: input,
    })
  },
}
