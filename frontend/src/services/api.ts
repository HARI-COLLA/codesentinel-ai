import axios, { AxiosError, InternalAxiosRequestConfig } from 'axios'

const TOKEN_KEY = 'codesentinel_access_token'
const REFRESH_KEY = 'codesentinel_refresh_token'

export const tokenStorage = {
  getAccessToken: () => localStorage.getItem(TOKEN_KEY),
  getRefreshToken: () => localStorage.getItem(REFRESH_KEY),
  setTokens: (access: string, refresh: string) => {
    localStorage.setItem(TOKEN_KEY, access)
    localStorage.setItem(REFRESH_KEY, refresh)
  },
  clear: () => {
    localStorage.removeItem(TOKEN_KEY)
    localStorage.removeItem(REFRESH_KEY)
  },
}

export const api = axios.create({
  baseURL: '/api/v1',
  headers: { 'Content-Type': 'application/json' },
})

// Attach the access token to every request
api.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const token = tokenStorage.getAccessToken()
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// Refresh the token once on 401, then retry the original request
let refreshPromise: Promise<string> | null = null

api.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const original = error.config as InternalAxiosRequestConfig & { _retried?: boolean }

    if (error.response?.status === 401 && !original._retried) {
      original._retried = true
      const refreshToken = tokenStorage.getRefreshToken()

      if (refreshToken) {
        try {
          refreshPromise =
            refreshPromise ||
            axios
              .post('/api/v1/refresh', { refresh_token: refreshToken })
              .then((res) => {
                const { access_token, refresh_token } = res.data
                tokenStorage.setTokens(access_token, refresh_token)
                return access_token as string
              })
              .finally(() => {
                refreshPromise = null
              })

          const newToken = await refreshPromise
          original.headers.Authorization = `Bearer ${newToken}`
          return api(original)
        } catch {
          tokenStorage.clear()
          window.location.href = '/login'
        }
      } else {
        window.location.href = '/login'
      }
    }

    return Promise.reject(error)
  },
)

// Extract a readable error message from an API error
export function getErrorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const data = error.response?.data as { detail?: string } | undefined
    if (data?.detail) return data.detail
    if (error.message) return error.message
  }
  return 'An unexpected error occurred'
}
