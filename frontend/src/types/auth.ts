export type ID = string

export interface Account {
  user_id: ID
  email: string
  workspace_id: ID
  email_verified: boolean
}

export interface CredentialsInput {
  email: string
  password: string
}

export interface ApiErrorDetail {
  field: string
  reason: string
}

export interface ApiErrorEnvelope {
  error: {
    code: string
    message: string
    details: ApiErrorDetail[]
    request_id: string
  }
}
