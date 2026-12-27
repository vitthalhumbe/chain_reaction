import type { ID } from '@/types/business'
import type {
  Simulation,
  SimulationCreateInput,
  SimulationPatchInput,
  SimulationSummary,
} from '@/types/simulation'
import { apiRequest } from './api-client'

export const simulationService = {
  list(businessId: ID, signal?: AbortSignal): Promise<SimulationSummary[]> {
    return apiRequest<SimulationSummary[]>(`/businesses/${businessId}/simulations`, { signal })
  },

  get(simulationId: ID, signal?: AbortSignal): Promise<Simulation> {
    return apiRequest<Simulation>(`/simulations/${simulationId}`, { signal })
  },

  create(businessId: ID, input: SimulationCreateInput): Promise<Simulation> {
    return apiRequest<Simulation>(`/businesses/${businessId}/simulations`, {
      method: 'POST',
      body: input,
    })
  },

  update(simulationId: ID, input: SimulationPatchInput): Promise<Simulation> {
    return apiRequest<Simulation>(`/simulations/${simulationId}`, {
      method: 'PATCH',
      body: input,
    })
  },

  remove(simulationId: ID): Promise<void> {
    return apiRequest<void>(`/simulations/${simulationId}`, {
      method: 'DELETE',
    })
  },
}
