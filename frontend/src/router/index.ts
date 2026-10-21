import { createRouter, createWebHistory, RouteRecordRaw } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const routes: RouteRecordRaw[] = [
  {
    path: '/login',
    name: 'Login',
    component: () => import('@/views/LoginView.vue'),
    meta: { title: '登录', public: true },
  },
  {
    path: '/',
    redirect: '/knowledge-bases',
  },
  {
    path: '/knowledge-bases',
    name: 'KnowledgeBases',
    component: () => import('@/views/KnowledgeBasesView.vue'),
    meta: { title: '知识库管理' },
  },
  {
    path: '/knowledge-bases/:id/documents',
    name: 'Documents',
    component: () => import('@/views/DocumentsView.vue'),
    meta: { title: '文档管理' },
    props: true,
  },
  {
    path: '/chat',
    name: 'Chat',
    component: () => import('@/views/ChatView.vue'),
    meta: { title: '智能问答' },
  },
  {
    path: '/settings',
    name: 'Settings',
    component: () => import('@/views/SettingsView.vue'),
    meta: { title: '设置' },
  },
]

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes,
})

router.beforeEach((to, _from, next) => {
  document.title = `${to.meta.title || '企业 RAG 助手'} - 企业本地 RAG 智能问答助手`

  const authStore = useAuthStore()
  authStore.restoreUser()

  // 公开页面（登录页）不需要认证
  if (to.meta.public) {
    // 已登录用户访问登录页则跳转
    if (authStore.isAuthenticated && to.name === 'Login') {
      next({ path: '/knowledge-bases' })
      return
    }
    next()
    return
  }

  // 其他页面需要认证
  if (!authStore.isAuthenticated) {
    next({ path: '/login', query: { redirect: to.fullPath } })
    return
  }

  next()
})

export default router
