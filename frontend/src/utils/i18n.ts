import { ref, computed } from 'vue'

export type Locale = 'zh' | 'en'

const locale = ref<Locale>((localStorage.getItem('locale') as Locale) || 'zh')

const messages: Record<Locale, Record<string, string>> = {
  zh: {
    'app.title': '企业本地 RAG 智能问答助手',
    'nav.knowledgeBases': '知识库管理',
    'nav.documents': '文档管理',
    'nav.chat': '智能问答',
    'nav.logout': '退出登录',
    'login.welcome': '欢迎回来',
    'login.register': '创建账户',
    'login.username': '用户名',
    'login.email': '邮箱',
    'login.password': '密码',
    'login.submit': '登录',
    'login.registerSubmit': '注册',
    'login.noAccount': '没有账户？',
    'login.hasAccount': '已有账户？',
    'login.toRegister': '去注册',
    'login.toLogin': '去登录',
    'kb.create': '新建知识库',
    'kb.edit': '编辑',
    'kb.delete': '删除',
    'kb.manage': '管理文档',
    'kb.name': '知识库名称',
    'kb.description': '描述',
    'doc.upload': '上传文档',
    'doc.reindex': '重新入库',
    'doc.delete': '删除',
    'doc.empty': '暂无文档',
    'chat.newSession': '新建会话',
    'chat.send': '发送',
    'chat.stop': '停止',
    'chat.retry': '重试',
    'chat.export': '导出对话',
    'chat.inputPlaceholder': '输入您的问题...',
    'chat.empty': '请选择知识库并开始提问',
    'chat.history': '历史会话',
  },
  en: {
    'app.title': 'Enterprise RAG QA Assistant',
    'nav.knowledgeBases': 'Knowledge Bases',
    'nav.documents': 'Documents',
    'nav.chat': 'Chat',
    'nav.logout': 'Logout',
    'login.welcome': 'Welcome back',
    'login.register': 'Create account',
    'login.username': 'Username',
    'login.email': 'Email',
    'login.password': 'Password',
    'login.submit': 'Login',
    'login.registerSubmit': 'Register',
    'login.noAccount': 'No account?',
    'login.hasAccount': 'Already have an account?',
    'login.toRegister': 'Register',
    'login.toLogin': 'Login',
    'kb.create': 'New Knowledge Base',
    'kb.edit': 'Edit',
    'kb.delete': 'Delete',
    'kb.manage': 'Manage',
    'kb.name': 'Name',
    'kb.description': 'Description',
    'doc.upload': 'Upload',
    'doc.reindex': 'Reindex',
    'doc.delete': 'Delete',
    'doc.empty': 'No documents',
    'chat.newSession': 'New Session',
    'chat.send': 'Send',
    'chat.stop': 'Stop',
    'chat.retry': 'Retry',
    'chat.export': 'Export',
    'chat.inputPlaceholder': 'Type your question...',
    'chat.empty': 'Select a knowledge base to start',
    'chat.history': 'History',
  },
}

export function t(key: string): string {
  return messages[locale.value]?.[key] ?? key
}

export function setLocale(l: Locale) {
  locale.value = l
  localStorage.setItem('locale', l)
}

export function getLocale(): Locale {
  return locale.value
}

export function useI18n() {
  return {
    t,
    locale: computed(() => locale.value),
    setLocale,
  }
}
