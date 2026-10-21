<template>
  <div class="settings-view">
    <div class="page-header">
      <div>
        <h1>设置</h1>
        <p class="subtitle">配置你自己的模型服务 API Key，用于问答生成</p>
      </div>
      <el-tag v-if="sourceTag" :type="sourceTag.type" effect="light">{{ sourceTag.text }}</el-tag>
    </div>

    <el-card class="section" v-loading="loading">
      <template #header>
        <div class="card-header">
          <span>模型服务</span>
          <span class="hint">由服务端统一配置，只读</span>
        </div>
      </template>
      <el-descriptions :column="1" border>
        <el-descriptions-item label="服务类型">
          {{ model.service_type === 'ollama' ? 'Ollama（本地部署）' : 'OpenAI 兼容 API' }}
        </el-descriptions-item>
        <el-descriptions-item label="接口地址">{{ model.base_url }}</el-descriptions-item>
        <el-descriptions-item label="生成模型">{{ model.model }}</el-descriptions-item>
      </el-descriptions>
    </el-card>

    <el-card class="section">
      <template #header>
        <div class="card-header">
          <span>API Key</span>
          <span class="hint">仅影响你自己的问答请求</span>
        </div>
      </template>

      <el-form label-position="top" @submit.prevent>
        <el-form-item label="你的 API Key">
          <el-input
            v-model="form.apiKey"
            type="password"
            show-password
            clearable
            autocomplete="off"
            placeholder="粘贴你的 API Key（留空则保持当前配置）"
            @keyup.enter="save"
          />
          <div class="field-hint">{{ currentHint }}</div>
        </el-form-item>
      </el-form>

      <div class="actions">
        <el-button type="primary" :loading="saving" :disabled="!canSave" @click="save">保存</el-button>
        <el-button :loading="verifying" @click="verify">测试连接</el-button>
        <el-button type="danger" plain :disabled="model.source !== 'user'" @click="clear">
          清除我的 Key
        </el-button>
      </div>

      <el-alert
        v-if="verifyResult"
        :type="verifyResult.ok ? 'success' : 'error'"
        :closable="true"
        show-icon
        class="verify-alert"
        @close="verifyResult = null"
      >
        {{ verifyResult.message }}
        <span v-if="verifyResult.latency_ms">（{{ Math.round(verifyResult.latency_ms) }}ms）</span>
      </el-alert>

      <el-alert type="info" :closable="false" class="notice">
        <p>Key 加密保存在本系统数据库，页面上只显示脱敏值，任何用户（包括管理员）都无法查看明文。</p>
        <p>输入框留空表示保持当前配置；填写并保存后立即生效，只影响你自己的问答。</p>
        <p>建议使用单独申请、设置额度上限的 Key，避免与他人共用。</p>
      </el-alert>
    </el-card>

    <el-card class="section">
      <template #header>
        <div class="card-header">
          <span>修改密码</span>
          <span class="hint">修改后下次登录请使用新密码</span>
        </div>
      </template>

      <el-form label-position="top" @submit.prevent>
        <el-form-item label="当前密码">
          <el-input
            v-model="pwdForm.current"
            type="password"
            show-password
            autocomplete="current-password"
            placeholder="请输入当前登录密码"
          />
        </el-form-item>
        <el-form-item label="新密码">
          <el-input
            v-model="pwdForm.next"
            type="password"
            show-password
            autocomplete="new-password"
            placeholder="至少 8 位，需同时包含字母和数字"
          />
        </el-form-item>
        <el-form-item label="确认新密码">
          <el-input
            v-model="pwdForm.confirm"
            type="password"
            show-password
            autocomplete="new-password"
            placeholder="再次输入新密码"
            @keyup.enter="submitPassword"
          />
        </el-form-item>
      </el-form>

      <div class="actions">
        <el-button type="primary" :loading="changingPwd" :disabled="!canChangePwd" @click="submitPassword">
          更新密码
        </el-button>
      </div>

      <el-alert type="warning" :closable="false" class="notice">
        <p>修改密码不会使当前登录状态失效，已签发的 Token 在过期前仍然可用。</p>
        <p>如果这是首次部署，请立即把默认密码改掉。</p>
      </el-alert>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { settingsApi, type ModelSettings, type VerifyResult } from '@/api/settings'
import { authApi } from '@/api/auth'

const loading = ref(true)
const saving = ref(false)
const verifying = ref(false)
const verifyResult = ref<VerifyResult | null>(null)

const model = ref<ModelSettings>({
  service_type: '',
  base_url: '',
  model: '',
  source: 'none',
  masked_key: '',
  server_key_available: false,
  is_admin: false,
})

const form = reactive({ apiKey: '' })

const pwdForm = reactive({ current: '', next: '', confirm: '' })
const changingPwd = ref(false)

const canChangePwd = computed(() => {
  const { current, next, confirm } = pwdForm
  return (
    current.length > 0 &&
    next.length >= 8 &&
    next.length <= 64 &&
    next === confirm &&
    /[A-Za-z]/.test(next) &&
    /\d/.test(next)
  )
})

async function submitPassword() {
  if (!canChangePwd.value) {
    ElMessage.warning('请检查：新密码至少 8 位、需同时包含字母和数字，且两次输入一致')
    return
  }
  changingPwd.value = true
  try {
    await authApi.changePassword({
      current_password: pwdForm.current,
      new_password: pwdForm.next,
    })
    pwdForm.current = ''
    pwdForm.next = ''
    pwdForm.confirm = ''
    ElMessage.success('密码已更新，下次登录请使用新密码')
  } catch (e: any) {
    ElMessage.error(e.message || '修改密码失败')
  } finally {
    changingPwd.value = false
  }
}

const canSave = computed(() => form.apiKey.trim().length >= 8)

const sourceTag = computed<{ text: string; type: 'success' | 'warning' | 'info' } | null>(() => {
  if (model.value.source === 'user') return { text: '使用我的 Key', type: 'success' }
  if (model.value.source === 'server') return { text: '使用服务端默认 Key', type: 'warning' }
  return { text: '未配置 Key', type: 'info' }
})

const currentHint = computed(() => {
  const masked = model.value.masked_key
  if (model.value.source === 'user') {
    return `当前生效：${masked}（你自己填写的 Key）。输入框留空表示不修改，填写新 Key 并保存即可替换。`
  }
  if (model.value.source === 'server') {
    return `当前生效：${masked}（服务端默认 Key）。如需使用你自己的 Key，请在下方输入并保存。`
  }
  return '当前没有可用的 Key，问答将无法正常生成回答'
})

async function load() {
  loading.value = true
  try {
    const res = await settingsApi.getModel()
    model.value = res.data
    // 输入框始终为空：后端不下发明文 Key，避免任何人打开设置页即可看到别人的 Key
    form.apiKey = ''
  } catch (e: any) {
    ElMessage.error(e.message || '加载设置失败')
  } finally {
    loading.value = false
  }
}

async function save() {
  const apiKey = form.apiKey.trim()
  if (apiKey.length < 8) {
    ElMessage.warning('请输入有效的 API Key')
    return
  }
  saving.value = true
  verifyResult.value = null
  try {
    const res = await settingsApi.saveApiKey(apiKey)
    model.value = res.data
    // 保存后清空输入框，只保留脱敏展示，避免明文长期停留在页面上
    form.apiKey = ''
    ElMessage.success('已保存，后续问答将使用你的 Key')
  } catch (e: any) {
    ElMessage.error(e.message || '保存失败')
  } finally {
    saving.value = false
  }
}

async function verify() {
  verifying.value = true
  verifyResult.value = null
  try {
    const res = await settingsApi.verifyApiKey(form.apiKey.trim() || undefined)
    verifyResult.value = res.data
    if (res.data.ok) ElMessage.success('连接正常')
  } catch (e: any) {
    verifyResult.value = { ok: false, message: e.message || '测试失败', latency_ms: 0 }
  } finally {
    verifying.value = false
  }
}

async function clear() {
  try {
    await ElMessageBox.confirm(
      '清除后将回退到服务端默认 Key，确定继续？',
      '清除我的 Key',
      { type: 'warning', confirmButtonText: '清除', cancelButtonText: '取消' }
    )
  } catch {
    return
  }
  try {
    const res = await settingsApi.clearApiKey()
    model.value = res.data
    form.apiKey = ''
    verifyResult.value = null
    ElMessage.success('已清除')
  } catch (e: any) {
    ElMessage.error(e.message || '清除失败')
  }
}

onMounted(load)
</script>

<style scoped>
.settings-view {
  max-width: 880px;
  margin: 0 auto;
}

.page-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
  margin-bottom: 20px;
}

.page-header h1 {
  font-size: 22px;
  font-weight: 600;
  margin: 0 0 6px;
  color: var(--el-text-color-primary);
}

.subtitle {
  margin: 0;
  font-size: 13px;
  color: var(--el-text-color-secondary);
}

.section {
  margin-bottom: 20px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 8px;
  font-weight: 500;
}

.hint {
  font-size: 12px;
  font-weight: 400;
  color: var(--el-text-color-secondary);
}

.field-hint {
  margin-top: 6px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
  line-height: 1.6;
}

.actions {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
  margin: 4px 0 16px;
}

.verify-alert {
  margin-bottom: 16px;
}

.notice {
  margin-top: 8px;
}

.notice p {
  margin: 0 0 4px;
  font-size: 12px;
  line-height: 1.7;
}

.notice p:last-child {
  margin-bottom: 0;
}

@media (max-width: 768px) {
  .page-header {
    flex-direction: column;
  }

  .actions {
    flex-direction: column;
  }

  .actions .el-button {
    width: 100%;
    margin-left: 0;
  }
}
</style>
