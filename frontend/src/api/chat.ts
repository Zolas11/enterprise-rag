import api, { ApiResponse, PaginatedResponse } from './index'

export interface Session {
  id: string
  title: string
  created_at: string
  updated_at: string
  messages?: Message[]
}

export interface Message {
  id: string
  session_id: string
  role: 'user' | 'assistant'
  content: string
  citations?: Citation[]
  latency?: number
  created_at: string
}

export interface Citation {
  chunk_id: string
  document_id: number
  file_name: string
  page?: number
  content: string
}

export interface ChatRequest {
  question: string
  knowledge_base_id: number
  session_id?: string
}

export interface ChatResponse {
  answer: string
  citations: Citation[]
  latency: number
  session_id: string
  hit: boolean
  refused?: boolean
  refusal_reason?: string
  sources?: string[]
}

export const chatApi = {
  listSessions(params?: { page?: number; page_size?: number }) {
    return api.get<ApiResponse<PaginatedResponse<Session>>>('/chat/sessions', { params })
  },

  getSession(id: string) {
    return api.get<ApiResponse<Session>>(`/chat/sessions/${id}`)
  },

  createSession(params: { title?: string; knowledge_base_id?: number }) {
    return api.post<ApiResponse<Session>>('/chat/sessions', null, { params })
  },

  deleteSession(id: string) {
    return api.delete<ApiResponse<null>>(`/chat/sessions/${id}`)
  },

  chat(data: ChatRequest) {
    return api.post<ApiResponse<ChatResponse>>('/chat', data)
  },

  async chatStream(data: ChatRequest, onMessage: (data: any) => void, signal?: AbortSignal) {
    // SSE 流式请求走同源路径（开发环境由 Vite 代理转发），
    // 避免跨域流式响应在连接拆除时触发 net::ERR_ABORTED
    const envBase = import.meta.env.VITE_API_BASE_URL || '/api'
    const baseURL = envBase.startsWith('http') ? '/api' : envBase
    // 原生 fetch 不经过 axios 拦截器，需手动携带 token（后端 /chat 已启用鉴权）
    const token = localStorage.getItem('token')
    const response = await fetch(`${baseURL}/chat/stream`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify(data),
      signal,
    })

    if (response.status === 401) {
      localStorage.removeItem('token')
      localStorage.removeItem('user')
      if (window.location.pathname !== '/login') window.location.href = '/login'
      throw new Error('登录已过期，请重新登录')
    }

    if (!response.ok || !response.body) {
      throw new Error(`流式请求失败: ${response.status}`)
    }

    const reader = response.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''

    const handleLine = (line: string) => {
      const trimmed = line.trim()
      if (!trimmed.startsWith('data:')) return
      const payload = trimmed.slice(5).trim()
      if (!payload || payload === '[DONE]') return
      try {
        onMessage(JSON.parse(payload))
      } catch {
        // 忽略心跳/非 JSON 帧
      }
    }

    try {
      // 必须持续读到 done（完整排空响应体），提前 return 会导致
      // 浏览器中止底层连接并报 net::ERR_ABORTED（即使数据已收到）
      while (true) {
        const { done, value } = await reader.read()
        if (done) {
          buffer += decoder.decode()
          if (buffer.trim()) handleLine(buffer)
          break
        }
        buffer += decoder.decode(value, { stream: true })
        const lines = buffer.split('\n')
        // 最后一段可能是跨 chunk 的不完整行，留到下次拼接
        buffer = lines.pop() || ''
        for (const line of lines) handleLine(line)
      }
    } finally {
      // 完整排空响应体后释放锁，避免浏览器中止底层连接（ERR_ABORTED）
      reader.releaseLock()
    }
  },
}