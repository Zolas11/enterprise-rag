<template>
  <div class="documents-view">
    <div class="page-header">
      <h1>文档管理</h1>
      <el-button type="primary" @click="showUploadDialog = true" :disabled="!activeKbId">
        <el-icon><Upload /></el-icon>
        上传文档
      </el-button>
    </div>

    <el-alert v-if="!activeKbId" title="请先在知识库管理中创建或选择知识库" type="warning" />

    <el-card v-else>
      <el-table :data="documents" border style="width: 100%" v-loading="loading">
        <el-table-column prop="file_name" label="文件名" width="250" />
        <el-table-column prop="file_type" label="类型" width="100" />
        <el-table-column prop="file_size" label="大小" width="120">
          <template #default="scope">
            {{ formatFileSize(scope.row.file_size) }}
          </template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="120">
          <template #default="scope">
            <el-tag :type="getStatusType(scope.row.status)" effect="dark">
              {{ getStatusText(scope.row.status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="chunk_count" label="分块数" width="100" />
        <el-table-column prop="error_message" label="错误信息" />
        <el-table-column prop="created_at" label="上传时间" width="180" />
        <el-table-column label="操作" width="220" fixed="right">
          <template #default="scope">
            <el-button
              size="small"
              @click="reindexDocument(scope.row.id)"
              :disabled="scope.row.status === 'processing'"
            >
              重新入库
            </el-button>
            <el-button size="small" type="danger" @click="deleteDocument(scope.row.id)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-pagination
        v-model:current-page="page"
        v-model:page-size="pageSize"
        :total="total"
        @current-change="fetchDocuments"
        layout="total, sizes, prev, pager, next"
        :page-sizes="[10, 20, 50]"
      />
    </el-card>

    <el-dialog v-model="showUploadDialog" title="上传文档" width="500" :before-close="handleUploadClose">
      <el-form :model="uploadForm" label-width="80px" ref="uploadFormRef">
        <el-form-item label="文件" label-width="60px">
          <el-upload
            ref="uploadRef"
            class="upload-demo"
            drag
            :action="uploadUrl"
            :headers="uploadHeaders"
            :on-success="handleUploadSuccess"
            :on-error="handleUploadError"
            :before-upload="beforeUpload"
            :auto-upload="true"
            :limit="1"
            :on-exceed="handleExceed"
            accept=".pdf,.docx,.txt,.md,.xlsx,.pptx,.html"
            :show-file-list="false"
            :http-request="customUpload"
          >
            <el-icon><UploadFilled /></el-icon>
            <div class="el-upload__text">将文件拖到此处，或<em>点击上传</em></div>
            <template #tip>
              <div class="el-upload__tip">支持 PDF、DOCX、TXT、MD、XLSX、PPTX、HTML 格式，单文件不超过 50MB</div>
            </template>
          </el-upload>
        </el-form-item>
        <el-form-item v-if="uploadProgress > 0 && uploadProgress < 100" label="进度">
          <el-progress :percentage="uploadProgress" :stroke-width="20" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showUploadDialog = false" :disabled="uploading">取消</el-button>
        <el-button type="primary" @click="submitUpload" :disabled="uploading || !selectedFile" :loading="uploading">
          {{ uploading ? '上传中...' : '确定上传' }}
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, watch, nextTick, computed } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Upload, UploadFilled } from '@element-plus/icons-vue'
import { documentApi } from '@/api/document'
import { useAppStore } from '@/stores/app'

// 路由 props:true 传入知识库 id
const props = defineProps<{ id?: string | number }>()
const route = useRoute()

// 优先使用路由中的 id，回退到 store.currentKbId
const activeKbId = computed(() => {
  const raw = props.id ?? route.params.id
  const n = Number(raw)
  return Number.isFinite(n) && n > 0 ? n : store.currentKbId
})

interface Document {
  id: number
  file_name: string
  file_type: string
  file_size: number
  status: string
  chunk_count: number
  error_message: string | null
  created_at: string
}

const store = useAppStore()

const loading = ref(false)
const documents = ref<Document[]>([])
const page = ref(1)
const pageSize = ref(20)
const total = ref(0)

const showUploadDialog = ref(false)
const uploading = ref(false)
const uploadProgress = ref(0)
const selectedFile = ref<File | null>(null)
const uploadUrl = ref('')
const uploadHeaders = ref<Record<string, string>>({})
const uploadForm = ref({ file: null as File | null })
const uploadFormRef = ref<any>(null)

const fetchDocuments = async () => {
  const kbId = activeKbId.value
  if (!kbId) return
  // 同步回 store，让上传等其它依赖 store.currentKbId 的逻辑保持一致
  store.currentKbId = kbId
  loading.value = true
  try {
    const res = await documentApi.list(kbId, { page: page.value, page_size: pageSize.value })
    documents.value = res.data.items
    total.value = res.data.total
  } catch (e) {
    ElMessage.error('获取文档列表失败')
  } finally {
    loading.value = false
  }
}

const formatFileSize = (bytes: number) => {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

const getStatusType = (status: string) => {
  switch (status) {
    case 'completed': return 'success'
    case 'processing': return 'warning'
    case 'failed': return 'danger'
    default: return 'info'
  }
}

const getStatusText = (status: string) => {
  switch (status) {
    case 'pending': return '待处理'
    case 'processing': return '处理中'
    case 'completed': return '已完成'
    case 'failed': return '失败'
    default: return status
  }
}

const reindexDocument = async (id: number) => {
  const kbId = activeKbId.value
  if (!kbId) return
  try {
    await documentApi.reindex(kbId, id)
    ElMessage.success('重新入库任务已提交')
    fetchDocuments()
  } catch {
    ElMessage.error('重新入库失败')
  }
}

const deleteDocument = async (id: number) => {
  const kbId = activeKbId.value
  if (!kbId) return
  try {
    await ElMessageBox.confirm('确定要删除该文档吗？', '提示', { type: 'warning' })
    await documentApi.remove(kbId, id)
    ElMessage.success('删除成功')
    fetchDocuments()
  } catch {
    // 用户取消或删除失败
  }
}

const beforeUpload = (file: File) => {
  const allowedExtensions = ['.pdf', '.docx', '.txt', '.md', '.xlsx', '.pptx', '.html']
  const ext = file.name.slice(file.name.lastIndexOf('.')).toLowerCase()
  if (!allowedExtensions.includes(ext)) {
    ElMessage.error('仅支持 PDF、DOCX、TXT、MD、XLSX、PPTX、HTML 格式')
    return false
  }
  if (file.size > 50 * 1024 * 1024) {
    ElMessage.error('文件大小不能超过 50MB')
    return false
  }
  return true
}

const handleExceed = () => {
  ElMessage.warning('一次只能上传一个文件')
}

const customUpload = (options: any) => {
  const file = options.file
  if (!file) return

  uploading.value = true
  uploadProgress.value = 0

  const formData = new FormData()
  formData.append('file', file)

  const xhr = new XMLHttpRequest()
  xhr.open('POST', uploadUrl.value)
  Object.entries(uploadHeaders.value).forEach(([key, value]) => {
    xhr.setRequestHeader(key, value)
  })

  xhr.upload.onprogress = (e) => {
    if (e.lengthComputable) {
      uploadProgress.value = Math.round((e.loaded * 100) / e.total)
    }
  }

  xhr.onload = () => {
    if (xhr.status >= 200 && xhr.status < 300) {
      try {
        const response = JSON.parse(xhr.responseText)
        handleUploadSuccess(response)
      } catch {
        ElMessage.error('上传响应解析失败')
      }
    } else {
      ElMessage.error('上传失败')
    }
    uploading.value = false
    uploadProgress.value = 100
    setTimeout(() => { uploadProgress.value = 0 }, 1000)
  }

  xhr.onerror = () => {
    ElMessage.error('上传失败')
    uploading.value = false
    uploadProgress.value = 0
  }

  xhr.send(formData)
}

const handleUploadSuccess = (_response: any) => {
  ElMessage.success('上传成功')
  showUploadDialog.value = false
  uploadProgress.value = 0
  fetchDocuments()
}

const handleUploadError = () => {
  ElMessage.error('上传失败')
  uploading.value = false
  uploadProgress.value = 0
}

const submitUpload = async () => {
  await nextTick()
  if (uploadFormRef.value) {
    uploadFormRef.value.resetFields()
  }
}

const handleUploadClose = (done: () => void) => {
  uploading.value = false
  uploadProgress.value = 0
  done()
}

watch(() => activeKbId.value, () => {
  page.value = 1
  fetchDocuments()
})

watch(() => activeKbId.value, () => {
  const baseUrl = import.meta.env.VITE_API_BASE_URL || '/api'
  const kbId = activeKbId.value
  uploadUrl.value = kbId ? `${baseUrl}/knowledge-bases/${kbId}/documents` : ''
})

onMounted(async () => {
  const baseUrl = import.meta.env.VITE_API_BASE_URL || '/api'
  const kbId = activeKbId.value
  uploadUrl.value = kbId ? `${baseUrl}/knowledge-bases/${kbId}/documents` : ''
  const token = localStorage.getItem('token')
  if (token) uploadHeaders.value = { Authorization: `Bearer ${token}` }
  fetchDocuments()
})
</script>

<style scoped>
.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}
.page-header h1 {
  margin: 0;
  font-size: 20px;
  font-weight: 600;
}
</style>