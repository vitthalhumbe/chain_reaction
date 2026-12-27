import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import type { Account, CredentialsInput } from '@/types/auth'
import { authService } from '@/services/auth.service'
import { setUnauthorizedHandler } from '@/services/api-client'
import { ApiError } from '@/utils/errors'

interface AuthContextValue {
  account: Account | null
  isLoading: boolean
  sessionExpired: boolean
  refreshSession: () => Promise<Account | null>
  login: (creds: CredentialsInput) => Promise<Account>
  register: (creds: CredentialsInput) => Promise<Account>
  logout: () => Promise<void>
  logoutAll: () => Promise<void>
  clearSessionExpired: () => void
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [account, setAccount] = useState<Account | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [sessionExpired, setSessionExpired] = useState(false)
  const queryClient = useQueryClient()

  const refreshSession = useCallback(async (): Promise<Account | null> => {
    try {
      const me = await authService.me()
      setAccount(me)
      setSessionExpired(false)
      return me
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setAccount(null)
        return null
      }
      setAccount(null)
      return null
    } finally {
      setIsLoading(false)
    }
  }, [])

  useEffect(() => {
    void refreshSession()
  }, [refreshSession])

  useEffect(() => {
    setUnauthorizedHandler(() => {
      setAccount(null)
      setSessionExpired(true)
      queryClient.clear()
    })
    return () => setUnauthorizedHandler(null)
  }, [queryClient])

  const login = useCallback(
    async (creds: CredentialsInput): Promise<Account> => {
      const me = await authService.login(creds)
      queryClient.clear()
      setAccount(me)
      setSessionExpired(false)
      return me
    },
    [queryClient],
  )

  const register = useCallback(
    async (creds: CredentialsInput): Promise<Account> => {
      const me = await authService.register(creds)
      queryClient.clear()
      setAccount(me)
      setSessionExpired(false)
      return me
    },
    [queryClient],
  )

  const logout = useCallback(async () => {
    try {
      await authService.logout()
    } finally {
      setAccount(null)
      setSessionExpired(false)
      queryClient.clear()
    }
  }, [queryClient])

  const logoutAll = useCallback(async () => {
    try {
      await authService.logoutAll()
    } finally {
      setAccount(null)
      setSessionExpired(false)
      queryClient.clear()
    }
  }, [queryClient])

  const clearSessionExpired = useCallback(() => setSessionExpired(false), [])

  return (
    <AuthContext.Provider
      value={{
        account,
        isLoading,
        sessionExpired,
        refreshSession,
        login,
        register,
        logout,
        logoutAll,
        clearSessionExpired,
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}
