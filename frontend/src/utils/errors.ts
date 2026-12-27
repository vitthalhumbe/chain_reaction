import type { ApiErrorDetail } from '@/types/auth'

export class ApiError extends Error {
  status: number
  code: string
  details: ApiErrorDetail[]
  requestId: string | null
  retryAfterSeconds: number | null

  constructor(params: {
    status: number
    code: string
    message: string
    details?: ApiErrorDetail[]
    requestId?: string | null
    retryAfterSeconds?: number | null
  }) {
    super(params.message)
    this.name = 'ApiError'
    this.status = params.status
    this.code = params.code
    this.details = params.details ?? []
    this.requestId = params.requestId ?? null
    this.retryAfterSeconds = params.retryAfterSeconds ?? null
  }
}

export function getErrorMessage(error: unknown, fallback = 'Something went wrong.'): string {
  if (error instanceof ApiError) {
    if (error.status === 429 && error.retryAfterSeconds) {
      return `${error.message} Please retry in ${error.retryAfterSeconds}s.`
    }
    if (error.status === 503) {
      return error.message || 'Service is temporarily unavailable.'
    }
    return error.message || fallback
  }
  if (error instanceof Error) {
    return error.message || fallback
  }
  return fallback
}

export function extractFieldErrors(error: unknown): Record<string, string> {
  if (!(error instanceof ApiError)) return {}
  const map: Record<string, string> = {}
  for (const detail of error.details) {
    const cleanedField = detail.field.replace(/^body\./, '')
    map[cleanedField] = humanizeReason(detail.reason)
  }
  return map
}

function humanizeReason(reason: string): string {
  const known: Record<string, string> = {
    missing: 'This field is required.',
    string_too_short: 'Value is too short.',
    string_too_long: 'Value is too long.',
    greater_than: 'Value must be greater than the minimum.',
    greater_than_equal: 'Value is below the allowed minimum.',
    less_than_equal: 'Value exceeds the allowed maximum.',
    int_parsing: 'Enter a whole number.',
    int_type: 'Enter a whole number.',
    float_parsing: 'Enter a valid number.',
    value_error: 'Invalid value.',
    extra_forbidden: 'Unsupported field provided.',
    uuid_parsing: 'Invalid entity reference.',
  }
  return known[reason] ?? reason.replaceAll('_', ' ')
}

export const ISSUE_CODE_LABELS: Record<string, string> = {
  BUDGET_EXCEEDED: 'Budget Exceeded',
  CAPACITY_EXCEEDED: 'Capacity Exceeded',
  UNAVAILABLE_SUPPLIER: 'Unavailable Supplier',
  STORAGE_EXCEEDED: 'Warehouse Storage Exceeded',
  INSUFFICIENT_STOCK: 'Insufficient Stock',
  CONFLICTING_ACTIONS: 'Conflicting Actions',
  INVALID_ID: 'Invalid Entity Reference',
  INVALID_ACTION: 'Invalid Action',
  INVALID_WINDOW: 'Invalid Time Window',
  UNSUPPORTED_CONFIGURATION: 'Unsupported Configuration',
}

export function getIssueCodeLabel(code: string): string {
  return ISSUE_CODE_LABELS[code] ?? code.replaceAll('_', ' ')
}
