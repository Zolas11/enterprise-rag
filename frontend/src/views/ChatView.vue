<template>
  <div class="chat-view">
    <el-row :gutter="20" class="chat-layout">
      <el-col :xs="24" :lg="8">
        <el-card class="sidebar">
          <div class="sidebar-section">
            <h3>知识库选择</h3>
            <el-select v-model="store.currentKbId" placeholder="请选择知识库" style="width: 100%" clearable @change="onKbChange">
              <el-option v-for="kb in store.knowledgeBases" :key="kb.id" :label="kb.name" :value="kb.id" />
            </el-select>
          </div>
          
          <div class="sidebar-section">
            <h3>历史会话</h3>
            <el-scrollbar height="300px">
              <el-menu
                :default-active="store.currentSessionId"
                @select="handleSessionSelect"
                class="session-menu"
              >
                <el-menu-item v-for="session in store.sessions" :key="session.id" :index="session.id">
                  {{ session.title || '新会话' }}
                </el-menu-item>
              </el-menu>
            </el-scrollbar>
            <el-button link @click="createNewSession">+ 新建会话</el-button>
          </div>
        </el-card>
      </el-col>
      
      <el-col :xs="24" :lg="16">
        <el-card class="chat-area">
          <el-alert v-if="!store.currentKbId" title="请先在左侧选择知识库" type="info" />
          
          <div v-else class="chat-content">
            <el-scrollbar class="messages_container" ref="messagesScroll">
              <div class="messages">
                <div v-if="store.messages.length > renderLimit" class="load-more">
                  <el-button link @click="loadMoreMessages">加载更早的消息</el-button>
                </div>
                <div v-for="msg in visibleMessages" :key="msg.id" :class="['message', msg.role]">
                  <div class="message-content">
                    <div v-if="msg.role === 'assistant'" class="message-header">
                      <span class="role-label">助手</span>
                    </div>
                    <div class="message-body" v-html="formatMessage(msg.content)" />
                    <div v-if="msg.citations && msg.citations.length" class="citations">
                      <el-collapse>
                        <el-collapse-item name="citations" :title="`引用来源 (${msg.citations.length})`">
                          <div v-for="cite in msg.citations" :key="cite.chunk_id" class="citation-item">
                            <div class="citation-header">
                              <span class="citation-doc">{{ cite.file_name }}</span>
                              <span v-if="cite.page" class="citation-page">第 {{ cite.page }} 页</span>
                            </div>
                            <div class="citation-content">{{ cite.content }}</div>
                          </div>
                        </el-collapse-item>
                      </el-collapse>
                    </div>
                  </div>
                </div>
                
                <div v-if="streaming" class="message assistant streaming">
                  <div class="message-content">
                    <div class="message-header"><span class="role-label">助手</span></div>
                    <div class="message-body">{{ streamContent }}</div>
                  </div>
                </div>
              </div>
            </el-scrollbar>
            
            <div class="input-area">
              <el-input
                v-model="inputText"
                type="textarea"
                :rows="2"
                placeholder="请输入您的问题..."
                @keydown.enter.exact="sendMessage"
                @keydown.enter="onEnter"
                :disabled="sending || streaming"
              />
              <div class="input-actions">
                <el-button
                  v-if="!streaming"
                  :loading="sending"
                  type="primary"
                  @click="sendMessage"
                  :disabled="!inputText.trim() || !store.currentKbId || sending"
                >
                  发送
                </el-button>
                <el-button v-else type="danger" @click="stopGeneration">
                  停止
                </el-button>
                <el-button
                  v-if="lastQuestion && !streaming && !sending"
                  @click="retrySendMessage"
                  :disabled="!store.currentKbId"
                >
                  重试
                </el-button>
                <el-button
                  v-if="store.messages.length > 0"
                  @click="exportConversation"
                  :disabled="streaming || sending"
                >
                  导出对话
                </el-button>
              </div>
            </div>
          </div>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, nextTick, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { chatApi } from '@/api/chat'
import { renderMarkdown } from '@/utils/markdown'
import { useAppStore } from '@/stores/app'

interface Citation {
  chunk_id: string
  document_id: number
  file_name: string
  page?: number
  content: string
}

interface Message {
  id: string
  session_id: string
  role: 'user' | 'assistant'
  content: string
  citations?: Citation[]
  latency?: number
  created_at: string
}

const store = useAppStore()
const route = useRoute()
const router = useRouter()

const messagesScroll = ref<any>(null)

const inputText = ref('')
const sending = ref(false)
const streaming = ref(false)
const streamContent = ref('')
const abortController = ref<AbortController | null>(null)
const lastQuestion = ref('')

// 消息窗口化：默认只渲染最近 RENDER_BATCH 条，超出时显示"加载更早"按钮
const RENDER_BATCH = 50
const renderLimit = ref(RENDER_BATCH)
const visibleMessages = computed(() => store.messages.slice(-renderLimit.value))
const loadMoreMessages = () => {
  renderLimit.value += RENDER_BATCH
}

const formatMessage = (content: string) => renderMarkdown(content)

const scrollToBottom = async () => {
  await nextTick()
  const wrap = messagesScroll.value?.wrapRef as HTMLElement | undefined
  if (wrap) {
    wrap.scrollTop = wrap.scrollHeight
  }
}

const onKbChange = async (id: number | null) => {
  if (id) {
    store.setCurrentSession('')
    store.clearMessages()
    await store.fetchSessions()
  }
}

const createNewSession = async () => {
  try {
    const session = await store.createSession('新会话')
    store.clearMessages()
    router.push({ path: '/chat', query: { session: session.id } })
  } catch {
    ElMessage.error('创建会话失败')
  }
}

const handleSessionSelect = (key: string) => {
  store.setCurrentSession(key)
  renderLimit.value = RENDER_BATCH
  store.loadSessionMessages(key)
}

const sendMessage = async () => {
  const text = inputText.value.trim()
  if (!text || !store.currentKbId || sending.value || streaming.value) return

  const userMessage: Message = {
    id: Date.now().toString(),
    session_id: store.currentSessionId || '',
    role: 'user',
    content: text,
    created_at: new Date().toISOString(),
  }
  store.addMessage(userMessage)
  inputText.value = ''
  sending.value = true
  streaming.value = true
  streamContent.value = ''
  lastQuestion.value = text
  abortController.value = new AbortController()

  await scrollToBottom()

  let pendingCitations: any[] = []
  try {
    await chatApi.chatStream(
      {
        question: text,
        knowledge_base_id: store.currentKbId!,
        session_id: store.currentSessionId || undefined,
      },
      (chunk: any) => {
        // 后端帧顺序：citations -> content(多帧) -> done
        if (chunk.citations) {
          pendingCitations = chunk.citations
        }
        if (chunk.content) {
          streamContent.value += chunk.content
        }
        if (chunk.done) {
          if (streamContent.value) {
            store.addMessage({
              id: (Date.now() + 1).toString(),
              session_id: store.currentSessionId || '',
              role: 'assistant',
              content: streamContent.value,
              citations: pendingCitations.length ? pendingCitations : undefined,
              created_at: new Date().toISOString(),
            })
          }
          streamContent.value = ''
          streaming.value = false
          sending.value = false
          abortController.value = null
          scrollToBottom()
          // 刷新会话列表：后端可能已创建新会话或更新会话标题
          store.fetchSessions()
        }
      },
      abortController.value.signal
    )
  } catch (e: any) {
    const aborted = e?.name === 'AbortError'
    if (!aborted) {
      ElMessage.error('发送失败')
    } else if (streamContent.value) {
      // 用户主动停止，保留已生成的部分内容
      store.addMessage({
        id: (Date.now() + 1).toString(),
        session_id: store.currentSessionId || '',
        role: 'assistant',
        content: streamContent.value,
        citations: pendingCitations.length ? pendingCitations : undefined,
        created_at: new Date().toISOString(),
      })
    }
    sending.value = false
    streaming.value = false
    streamContent.value = ''
    abortController.value = null
    scrollToBottom()
  }
}

const stopGeneration = () => {
  if (abortController.value) {
    abortController.value.abort()
  }
}

const retrySendMessage = async () => {
  if (!lastQuestion.value || !store.currentKbId || sending.value || streaming.value) return
  inputText.value = lastQuestion.value
  await sendMessage()
}

const exportConversation = () => {
  if (!store.messages.length) return
  const session = store.sessions.find(s => s.id === store.currentSessionId)
  const title = session?.title || '对话导出'
  let content = `# ${title}\n\n`
  for (const msg of store.messages) {
    const role = msg.role === 'user' ? '用户' : '助手'
    content += `## ${role}\n${msg.content}\n\n`
  }
  const blob = new Blob([content], { type: 'text/markdown;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `${title}.md`
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
  ElMessage.success('对话已导出')
}

const onEnter = (e: KeyboardEvent) => {
  if (!e.shiftKey) {
    e.preventDefault()
  }
}

watch(() => route.query.session, (sessionId) => {
  const id = Array.isArray(sessionId) ? sessionId[0] : sessionId
  if (id && id !== store.currentSessionId) {
    store.setCurrentSession(id)
    renderLimit.value = RENDER_BATCH
    store.loadSessionMessages(id)
  }
}, { immediate: true })

onMounted(() => {
  store.fetchKnowledgeBases()
  store.fetchSessions()
})

watch(() => store.messages, scrollToBottom, { deep: true })
</script>

<style scoped>
.chat-layout {
  height: calc(100vh - 80px);
}
.sidebar {
  height: 100%;
  display: flex;
  flex-direction: column;
}
.sidebar-section {
  margin-bottom: 24px;
}
.sidebar-section h3 {
  font-size: 14px;
  font-weight: 600;
  margin: 0 0 12px;
  color: var(--el-text-color-regular);
}
.session-menu {
  border-right: none;
}
.chat-content {
  height: 100%;
  display: flex;
  flex-direction: column;
}
.chat-area {
  height: 100%;
  display: flex;
  flex-direction: column;
}
.messages-container {
  flex: 1;
  overflow-y: auto;
}
.messages {
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.load-more {
  align-self: center;
  text-align: center;
}
.message {
  max-width: 85%;
}
.message.user {
  align-self: flex-end;
}
.message.assistant {
  align-self: flex-start;
}
.message-content {
  padding: 12px 16px;
  border-radius: 12px;
  background: var(--el-fill-color-light);
}
.message.user .message-content {
  background: var(--el-color-primary);
  color: white;
}
.message-header {
  margin-bottom: 8px;
}
.role-label {
  font-size: 12px;
  color: var(--el-text-color-placeholder);
}
.message-body {
  line-height: 1.6;
  white-space: pre-wrap;
}
.citations {
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px solid var(--el-border-color);
}
.citation-item {
  padding: 8px 0;
  border-bottom: 1px solid var(--el-border-color-light);
}
.citation-item:last-child {
  border-bottom: none;
}
.citation-header {
  display: flex;
  gap: 12px;
  font-size: 12px;
  color: var(--el-text-color-regular);
  margin-bottom: 4px
}
.citation-doc {
  font-weight: 500;
}
.citation-page {
  color: var(--el-text-color-placeholder);
}
.citation-content {
  font-size: 13px;
  color: var(--el-text-color-secondary);
  background: var(--el-fill-color-light);
  padding: 8px;
  border-radius: 4px;
}
.input-area {
  padding: 16px;
  border-top: 1px solid var(--el-border-color);
}
.input-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 8px;
}
.streaming .message-body::after {
  content: '|';
  animation: blink 1s infinite;
}
@keyframes blink {
  0%, 100% { opacity: 1; }
  50% { opacity: 0; }
}

/* Markdown 渲染样式（v-html 内容需使用 :deep() 穿透 scoped 限制） */
.message-body :deep(.md-heading) {
  font-weight: 600;
  margin: 16px 0 8px;
  line-height: 1.3;
}
.message-body :deep(.md-h1) { font-size: 1.8em; }
.message-body :deep(.md-h2) { font-size: 1.5em; }
.message-body :deep(.md-h3) { font-size: 1.3em; }
.message-body :deep(.md-h4) { font-size: 1.15em; }
.message-body :deep(.md-h5) { font-size: 1em; }
.message-body :deep(.md-h6) {
  font-size: 0.9em;
  color: var(--el-text-color-secondary);
}
.message-body :deep(.md-code-block) {
  background: #1e1e1e;
  color: #e6e6e6;
  border-radius: 6px;
  padding: 12px 16px;
  overflow-x: auto;
  margin: 8px 0;
  font-family: 'Courier New', Consolas, monospace;
  font-size: 13px;
  line-height: 1.5;
}
.message-body :deep(.md-code-block code) {
  background: transparent;
  padding: 0;
  color: inherit;
  font-size: inherit;
}
.message-body :deep(.md-inline-code) {
  background: var(--el-fill-color-dark);
  color: var(--el-color-danger);
  padding: 2px 6px;
  border-radius: 4px;
  font-family: 'Courier New', Consolas, monospace;
  font-size: 0.9em;
}
.message-body :deep(.md-table) {
  border-collapse: collapse;
  width: 100%;
  margin: 12px 0;
  font-size: 14px;
}
.message-body :deep(.md-table th),
.message-body :deep(.md-table td) {
  border: 1px solid var(--el-border-color);
  padding: 8px 12px;
  text-align: left;
}
.message-body :deep(.md-table th) {
  background: var(--el-fill-color-light);
  font-weight: 600;
}
.message-body :deep(.md-list) {
  margin: 8px 0;
  padding-left: 24px;
}
.message-body :deep(.md-list li) {
  margin: 4px 0;
}
.message-body :deep(.md-quote) {
  border-left: 4px solid var(--el-color-primary);
  padding: 8px 16px;
  margin: 8px 0;
  background: var(--el-fill-color-light);
  color: var(--el-text-color-secondary);
}
.message-body :deep(.md-hr) {
  border: none;
  border-top: 1px solid var(--el-border-color);
  margin: 16px 0;
}
.message-body :deep(.md-paragraph) {
  margin: 8px 0;
}
</style>