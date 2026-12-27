import type { BusinessSnapshot, Edge, EdgeCreateInput, EdgePatchInput, ID } from '@/types/business'
import { businessService } from './business.service'

export const twinService = {
  getSnapshot(businessId: ID, signal?: AbortSignal): Promise<BusinessSnapshot> {
    return businessService.getTwin(businessId, signal)
  },

  createConnection(businessId: ID, input: EdgeCreateInput): Promise<Edge> {
    return businessService.createConnection(businessId, input)
  },

  updateConnection(businessId: ID, edgeId: ID, input: EdgePatchInput): Promise<Edge> {
    return businessService.updateConnection(businessId, edgeId, input)
  },

  deleteConnection(businessId: ID, edgeId: ID): Promise<void> {
    return businessService.deleteConnection(businessId, edgeId)
  },
}
