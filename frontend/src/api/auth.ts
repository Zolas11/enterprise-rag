import api, { type ApiResponse } from './index'

export interface User {
  id: number
  username: string
  email: string
  is_active: boolean
  is_admin: boolean
  created_at: string
}

export interface TokenResponse {
  access_token: string
  token_type: string
  expires_in: number
  user: User
}

export const authApi = {
  register(data: { username: string; email: string; password: string }) {
    return api.post<ApiResponse<TokenResponse>>('/auth/register', data)
  },

  login(data: { username: string; password: string }) {
    return api.post<ApiResponse<TokenResponse>>('/auth/login', data)
  },

  changePassword(data: { current_password: string; new_password: string }) {
    return api.post<ApiResponse<{ changed: boolean }>>('/auth/password', data)
  },
}
