import { api } from './api'
import type { LoginResponse, TokenResponse, User } from '@/types'

export const authService = {
  async register(email: string, name: string, password: string): Promise<User> {
    const { data } = await api.post<User>('/register', { email, name, password })
    return data
  },

  async login(email: string, password: string): Promise<LoginResponse> {
    const { data } = await api.post<LoginResponse>('/login', { email, password })
    return data
  },

  async refresh(refreshToken: string): Promise<TokenResponse> {
    const { data } = await api.post<TokenResponse>('/refresh', {
      refresh_token: refreshToken,
    })
    return data
  },

  async me(): Promise<User> {
    const { data } = await api.get<User>('/me')
    return data
  },

  logout() {
    // Server-side is stateless; just clear local state
    api.post('/logout').catch(() => undefined)
  },
}
