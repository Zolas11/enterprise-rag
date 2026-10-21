import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { knowledgeBaseApi } from '@/api/knowledgeBase'
import { chatApi } from '@/api/chat'
import type { KnowledgeBase } from '@/api/knowledgeBase'
import type { Session, Message, Citation } from '@/api/chat'

export const useAppStore = defineStore('app', () => {
  // State
  const knowledgeBases = ref<KnowledgeBase[]>([])
  const currentKbId = ref<number | null>(null)
  const sessions = ref<Session[]>([])
  const currentSessionId = ref<string | null>(null)
  const messages = ref<Message[]>([])
  const loading = ref(false)

  // Getters
  const currentKnowledgeBase = computed(() => 
    knowledgeBases.value.find(kb => kb.id === currentKbId.value) || null
  )

  const currentSession = computed(() =>
    sessions.value.find(s => s.id === currentSessionId.value) || null
  )

  // Actions
  async function fetchKnowledgeBases() {
    loading.value = true
    try {
      const res = await knowledgeBaseApi.list({ page: 1, page_size: 100 })
      knowledgeBases.value = res.data.items
      if (knowledgeBases.value.length && !currentKbId.value) {
        currentKbId.value = knowledgeBases.value[0].id
      }
    } catch (e) {
      console.error('获取知识库列表失败:', e)
    } finally {
      loading.value = false
    }
  }

  async function createKnowledgeBase(data: { name: string; description?: string }) {
    const res = await knowledgeBaseApi.create(data)
    knowledgeBases.value.unshift(res.data)
    return res.data
  }

  async function deleteKnowledgeBase(id: number) {
    await knowledgeBaseApi.remove(id)
    knowledgeBases.value = knowledgeBases.value.filter(kb => kb.id !== id)
    if (currentKbId.value === id) {
      currentKbId.value = knowledgeBases.value[0]?.id || null
    }
  }

  async function fetchSessions() {
    try {
      const res = await chatApi.listSessions()
      sessions.value = res.data.items
      if (sessions.value.length && !currentSessionId.value) {
        currentSessionId.value = sessions.value[0].id
      }
    } catch (e) {
      console.error('获取会话列表失败:', e)
    }
  }

  async function createSession(title?: string) {
    const res = await chatApi.createSession({
      title: title || '新会话',
      knowledge_base_id: currentKbId.value ?? undefined,
    })
    sessions.value.unshift(res.data)
    currentSessionId.value = res.data.id
    return res.data
  }

  function setCurrentSession(sessionId: string) {
    currentSessionId.value = sessionId
  }

  function addMessage(message: Message) {
    messages.value.push(message)
  }

  function updateLastMessage(content: string, citations?: Citation[]) {
    const lastMsg = messages.value[messages.value.length - 1]
    if (lastMsg && lastMsg.role === 'assistant') {
      lastMsg.content = content
      if (citations) lastMsg.citations = citations
    } else {
      messages.value.push({
        id: Date.now().toString(),
        session_id: currentSessionId.value || '',
        role: 'assistant',
        content,
        citations,
        created_at: new Date().toISOString(),
      })
    }
  }

  function clearMessages() {
    messages.value = []
  }

  function setMessages(msgs: Message[]) {
    messages.value = msgs
  }

  async function loadSessionMessages(sessionId: string) {
    try {
      const res = await chatApi.getSession(sessionId)
      messages.value = res.data.messages || []
      currentSessionId.value = sessionId
    } catch (e) {
      console.error('加载会话消息失败:', e)
    }
  }

  async function deleteSession(sessionId: string) {
    await chatApi.deleteSession(sessionId)
    sessions.value = sessions.value.filter(s => s.id !== sessionId)
    if (currentSessionId.value === sessionId) {
      currentSessionId.value = sessions.value[0]?.id || null
      messages.value = []
    }
  }

  return {
    // State
    knowledgeBases,
    currentKbId,
    sessions,
    currentSessionId,
    messages,
    loading,
    // Getters
    currentKnowledgeBase,
    currentSession,
    // Actions
    fetchKnowledgeBases,
    createKnowledgeBase,
    deleteKnowledgeBase,
    fetchSessions,
    createSession,
    setCurrentSession,
    addMessage,
    updateLastMessage: updateLastMessage,
    clearMessages,
    setMessages,
    loadSessionMessages,
    deleteSession,
  }
})