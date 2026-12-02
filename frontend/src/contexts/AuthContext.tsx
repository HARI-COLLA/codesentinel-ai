import React, { createContext, useCallback, useEffect, useState } from 'react'
import { tokenStorage } from '@/services/api'
import { authService } from '@/services/auth'
import type { User } from '@/types'

interface AuthContextValue {
  user: User | null
  isAuthenticated: boolean
  isLoading: boolean
  login: (email: string, password: string) => Promise<void>
  register: (email: string, name: string, password: string) => Promise<void>
  logout: () => void
}

export const AuthContext = createContext<AuthContextValue>({
  user: null,
  isAuthenticated: false,
  isLoading: true,
  login: async () => {},
  register: async () => {},
  logout: () => {},
})

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [isLoading, setIsLoading] = useState(true)

  // Restore session on first render
  useEffect(() => {
    const restoreSession = async () => {
      const token = tokenStorage.getAccessToken()
      if (!token) {
        setIsLoading(false)
        return
      }
      try {
        const me = await authService.me()
        setUser(me)
      } catch {
        tokenStorage.clear()
      } finally {
        setIsLoading(false)
      }
    }
    restoreSession()
  }, [])

  const login = useCallback(async (email: string, password: string) => {
    const response = await authService.login(email, password)
    tokenStorage.setTokens(response.tokens.access_token, response.tokens.refresh_token)
    setUser(response.user)
  }, [])

  const register = useCallback(
    async (email: string, name: string, password: string) => {
      await authService.register(email, name, password)
      await login(email, password)
    },
    [login],
  )

  const logout = useCallback(() => {
    authService.logout()
    tokenStorage.clear()
    setUser(null)
  }, [])

  return (
    <AuthContext.Provider
      value={{
        user,
        isAuthenticated: !!user,
        isLoading,
        login,
        register,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}
