import api, { ApiResponse, PaginatedResponse } from './index'

export interface KnowledgeBase {
  id: number
  name: string
  description: string
  document_count: number
  created_at: string
  updated_at: string
}

export interface CreateKnowledgeBaseDto {
  name: string
  description?: string
}

export const knowledgeBaseApi = {
  list(params?: { page?: number; page_size?: number }) {
    return api.get<ApiResponse<PaginatedResponse<KnowledgeBase>>>('/knowledge-bases', { params })
  },

  get(id: number) {
    return api.get<ApiResponse<KnowledgeBase>>(`/knowledge-bases/${id}`)
  },

  create(data: CreateKnowledgeBaseDto) {
    return api.post<ApiResponse<KnowledgeBase>>('/knowledge-bases', data)
  },

  update(id: number, data: Partial<CreateKnowledgeBaseDto>) {
    return api.put<ApiResponse<KnowledgeBase>>(`/knowledge-bases/${id}`, data)
  },

  remove(id: number) {
    return api.delete<ApiResponse<null>>(`/knowledge-bases/${id}`)
  },
}