import api, { ApiResponse, PaginatedResponse } from './index'

export interface Document {
  id: number
  knowledge_base_id: number
  file_name: string
  file_path: string
  file_type: string
  file_size: number
  status: 'pending' | 'processing' | 'completed' | 'failed'
  chunk_count: number
  error_message: string | null
  created_at: string
  updated_at: string
}

export const documentApi = {
  list(kbId: string | number, params?: { page?: number; page_size?: number }) {
    return api.get<ApiResponse<PaginatedResponse<Document>>>(`/knowledge-bases/${kbId}/documents`, { params })
  },

  get(kbId: string | number, id: number) {
    return api.get<ApiResponse<Document>>(`/knowledge-bases/${kbId}/documents/${id}`)
  },

  upload(kbId: string | number, file: File, onProgress?: (progress: number) => void) {
    const formData = new FormData()
    formData.append('file', file)
    return api.post<ApiResponse<Document>>(`/knowledge-bases/${kbId}/documents`, formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      onUploadProgress: (e) => onProgress?.(Math.round((e.loaded * 100) / (e.total || 1))),
    })
  },

  reindex(kbId: string | number, id: number) {
    return api.post<ApiResponse<null>>(`/knowledge-bases/${kbId}/documents/${id}/reindex`)
  },

  remove(kbId: string | number, id: number) {
    return api.delete<ApiResponse<null>>(`/knowledge-bases/${kbId}/documents/${id}`)
  },
}