<template>
  <el-config-provider :locale="zhCn">
    <el-container class="app-container">
      <el-header class="app-header">
        <div class="header-content">
          <div class="logo" @click="$router.push({ name: 'KnowledgeBases' })">
            <el-icon><Monitor /></el-icon>
            <span class="logo-text">企业 RAG 智能问答助手</span>
          </div>

          <!-- Desktop nav -->
          <div class="nav-links desktop-nav">
            <el-button :class="{ 'is-active': $route.name === 'KnowledgeBases' }" @click="$router.push({ name: 'KnowledgeBases' })">
              知识库管理
            </el-button>
            <el-button v-if="store.currentKbId" :class="{ 'is-active': $route.name === 'Documents' }" @click="$router.push({ name: 'Documents', params: { id: store.currentKbId } })">
              文档管理
            </el-button>
            <el-button :class="{ 'is-active': $route.name === 'Chat' }" @click="$router.push({ name: 'Chat' })">
              智能问答
            </el-button>
            <el-button :class="{ 'is-active': $route.name === 'Settings' }" @click="$router.push({ name: 'Settings' })">
              设置
            </el-button>
          </div>

          <!-- Mobile menu button -->
          <el-button class="mobile-menu-btn" :icon="Expand" @click="mobileMenuVisible = true" />

          <div class="header-right">
            <el-dropdown v-if="authStore.isAuthenticated" trigger="click" @command="handleCommand">
              <span class="user-info">
                <el-avatar :size="32" :icon="UserFilled" />
                <span class="username">{{ authStore.user?.username }}</span>
                <el-icon><ArrowDown /></el-icon>
              </span>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item command="settings" :icon="Setting">API Key 设置</el-dropdown-item>
                  <el-dropdown-item command="logout" :icon="SwitchButton" divided>退出登录</el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
          </div>
        </div>
      </el-header>

      <!-- Mobile drawer -->
      <el-drawer v-model="mobileMenuVisible" direction="rtl" size="70%" :show-close="true" title="导航">
        <div class="mobile-nav">
          <el-button class="mobile-nav-btn" @click="navigate('KnowledgeBases')">知识库管理</el-button>
          <el-button v-if="store.currentKbId" class="mobile-nav-btn" @click="navigate('Documents')">文档管理</el-button>
          <el-button class="mobile-nav-btn" @click="navigate('Chat')">智能问答</el-button>
          <el-button class="mobile-nav-btn" @click="navigate('Settings')">设置</el-button>
        </div>
      </el-drawer>

      <el-main class="app-main">
        <router-view v-slot="{ Component }">
          <transition name="fade" mode="out-in">
            <component :is="Component" />
          </transition>
        </router-view>
      </el-main>
    </el-container>
  </el-config-provider>
</template>

<script setup lang="ts">
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import { Monitor, UserFilled, ArrowDown, SwitchButton, Expand, Setting } from '@element-plus/icons-vue'
import { useAppStore } from '@/stores/app'
import { useAuthStore } from '@/stores/auth'
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

const store = useAppStore()
const authStore = useAuthStore()
const router = useRouter()
const mobileMenuVisible = ref(false)

authStore.restoreUser()

function handleCommand(command: string) {
  if (command === 'settings') {
    router.push({ name: 'Settings' })
    return
  }
  if (command === 'logout') {
    authStore.logout()
    ElMessage.success('已退出登录')
    router.push('/login')
  }
}

function navigate(name: string) {
  mobileMenuVisible.value = false
  router.push({ name })
}
</script>

<style>
.app-container {
  height: 100vh;
  display: flex;
  flex-direction: column;
}

.app-header {
  background: var(--el-bg-color);
  border-bottom: 1px solid var(--el-border-color);
  padding: 0 24px;
  height: 60px;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.05);
}

.header-content {
  height: 100%;
  display: flex;
  justify-content: space-between;
  align-items: center;
  max-width: 1400px;
  margin: 0 auto;
  gap: 12px;
}

.logo {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 18px;
  font-weight: 600;
  color: var(--el-text-color-primary);
  cursor: pointer;
  white-space: nowrap;
}

.logo .el-icon {
  font-size: 22px;
  color: var(--el-color-primary);
}

.nav-links {
  display: flex;
  gap: 8px;
}

.nav-links .el-button {
  padding: 8px 16px;
  font-size: 14px;
  border-radius: 6px;
}

.nav-links .el-button.is-active {
  background: var(--el-color-primary);
  border-color: var(--el-color-primary);
  color: white;
}

.nav-links .el-button:not(.is-active):hover {
  background: var(--el-fill-color-light);
}

.header-right {
  display: flex;
  align-items: center;
  gap: 12px;
}

.user-info {
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  padding: 4px 8px;
  border-radius: 6px;
  transition: background 0.2s;
}

.user-info:hover {
  background: var(--el-fill-color-light);
}

.username {
  font-size: 14px;
  color: var(--el-text-color-primary);
}

.mobile-menu-btn {
  display: none;
}

.mobile-nav {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.mobile-nav-btn {
  width: 100%;
  justify-content: flex-start;
  font-size: 16px;
  height: 48px;
}

.app-main {
  flex: 1;
  padding: 24px;
  background: var(--el-fill-color-light);
  overflow: auto;
}

.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.2s ease;
}
.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}

/* Responsive */
@media (max-width: 768px) {
  .app-header {
    padding: 0 12px;
  }

  .logo-text {
    display: none;
  }

  .desktop-nav {
    display: none;
  }

  .mobile-menu-btn {
    display: flex;
  }

  .app-main {
    padding: 12px;
  }

  .username {
    display: none;
  }
}
</style>
