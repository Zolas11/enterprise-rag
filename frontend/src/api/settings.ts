import api, { type ApiResponse } from './index'

export interface ModelSettings {
  service_type: string
  base_url: string
  model: string
  /** 当前 Key 来源：user=本人填写 / server=服务端默认 / none=未配置 */
  source: 'user' | 'server' | 'none'
  /** 脱敏值，如 sk-abcd****wxyz；后端不会下发明文 Key */
  masked_key: string
  server_key_available: boolean
  is_admin: boolean
}

export interface VerifyResult {
  ok: boolean
  message: string
  latency_ms: number
}

export const settingsApi = {
  getModel() {
    return api.get<ApiResponse<ModelSettings>>('/settings/model')
  },

  saveApiKey(apiKey: string) {
    return api.put<ApiResponse<ModelSettings>>('/settings/api-key', { api_key: apiKey })
  },

  clearApiKey() {
    return api.delete<ApiResponse<ModelSettings>>('/settings/api-key')
  },

  verifyApiKey(apiKey?: string) {
    return api.post<ApiResponse<VerifyResult>>(
      '/settings/api-key/verify',
      apiKey ? { api_key: apiKey } : {}
    )
  },
}
