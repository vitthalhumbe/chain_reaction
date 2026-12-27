import type { Account, CredentialsInput } from '@/types/auth'
import { apiRequest } from './api-client'

export const authService = {
  me(signal?: AbortSignal): Promise<Account> {
    return apiRequest<Account>('/auth/me', { signal, suppressUnauthorized: true })
  },

  register(credentials: CredentialsInput): Promise<Account> {
    return apiRequest<Account>('/auth/register', {
      method: 'POST',
      body: credentials,
      suppressUnauthorized: true,
    })
  },

  login(credentials: CredentialsInput): Promise<Account> {
    return apiRequest<Account>('/auth/login', {
      method: 'POST',
      body: credentials,
      suppressUnauthorized: true,
    })
  },

  verifyEmail(token: string): Promise<void> {
    return apiRequest<void>('/auth/verify-email', {
      method: 'POST',
      body: { token },
    })
  },

  resendVerification(): Promise<void> {
    return apiRequest<void>('/auth/resend-verification', {
      method: 'POST',
    })
  },

  forgotPassword(email: string): Promise<void> {
    return apiRequest<void>('/auth/forgot-password', {
      method: 'POST',
      body: { email },
      suppressUnauthorized: true,
    })
  },

  resetPassword(token: string, newPassword: string): Promise<void> {
    return apiRequest<void>('/auth/reset-password', {
      method: 'POST',
      body: { token, new_password: newPassword },
      suppressUnauthorized: true,
    })
  },

  changePassword(currentPassword: string, newPassword: string): Promise<void> {
    return apiRequest<void>('/auth/change-password', {
      method: 'POST',
      body: { current_password: currentPassword, new_password: newPassword },
    })
  },

  logout(): Promise<void> {
    return apiRequest<void>('/auth/logout', {
      method: 'POST',
      suppressUnauthorized: true,
    })
  },

  logoutAll(): Promise<void> {
    return apiRequest<void>('/auth/logout-all', {
      method: 'POST',
      suppressUnauthorized: true,
    })
  },

  health(): Promise<{ status: string }> {
    return apiRequest<{ status: string }>('/health', { suppressUnauthorized: true })
  },
}
