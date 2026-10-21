<template>
  <div class="knowledge-bases-view">
    <div class="page-header">
      <h1>知识库管理</h1>
      <el-button type="primary" @click="openCreateDialog">
        <el-icon><Plus /></el-icon>
        创建知识库
      </el-button>
    </div>

    <!-- Mobile cards -->
    <div class="kb-cards mobile-only">
      <el-card v-for="kb in store.knowledgeBases" :key="kb.id" class="kb-card" @click="goToDocuments(kb)">
        <div class="kb-card-header">
          <span class="kb-name">{{ kb.name }}</span>
          <el-tag size="small">{{ kb.document_count }} 篇</el-tag>
        </div>
        <p class="kb-desc">{{ kb.description || '无描述' }}</p>
        <div class="kb-card-actions">
          <el-button size="small" @click.stop="openEditDialog(kb)">编辑</el-button>
          <el-button size="small" type="danger" @click.stop="deleteKnowledgeBase(kb.id)">删除</el-button>
        </div>
      </el-card>
    </div>

    <!-- Desktop table -->
    <el-card class="desktop-only">
      <el-table :data="store.knowledgeBases" border style="width: 100%" v-loading="store.loading">
        <el-table-column prop="name" label="名称" min-width="200" />
        <el-table-column prop="description" label="描述" min-width="200" show-overflow-tooltip />
        <el-table-column prop="document_count" label="文档数" width="100" />
        <el-table-column prop="created_at" label="创建时间" width="180">
          <template #default="scope">
            {{ formatTime(scope.row.created_at) }}
          </template>
        </el-table-column>
        <el-table-column label="操作" width="280" fixed="right">
          <template #default="scope">
            <el-button size="small" @click="goToDocuments(scope.row)">管理文档</el-button>
            <el-button size="small" type="primary" plain @click="openEditDialog(scope.row)">编辑</el-button>
            <el-button size="small" type="danger" @click="deleteKnowledgeBase(scope.row.id)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-pagination
        v-model:current-page="page"
        v-model:page-size="pageSize"
        :total="total"
        @current-change="fetchKnowledgeBases"
        layout="total, sizes, prev, pager, next"
        :page-sizes="[10, 20, 50]"
      />
    </el-card>

    <!-- Create/Edit Dialog -->
    <el-dialog v-model="dialogVisible" :title="isEdit ? '编辑知识库' : '创建知识库'" width="500">
      <el-form :model="dialogForm" label-width="80px">
        <el-form-item label="名称">
          <el-input v-model="dialogForm.name" placeholder="请输入知识库名称" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="dialogForm.description" type="textarea" :rows="3" placeholder="请输入描述" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" @click="saveKnowledgeBase" :loading="saving">确定</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus } from '@element-plus/icons-vue'
import { useAppStore } from '@/stores/app'
import api from '@/api/index'

const store = useAppStore()
const router = useRouter()

const page = ref(1)
const pageSize = ref(20)
const total = ref(0)

const dialogVisible = ref(false)
const isEdit = ref(false)
const saving = ref(false)
const editingId = ref<number | null>(null)
const dialogForm = ref({ name: '', description: '' })

function formatTime(time: string) {
  return time ? new Date(time).toLocaleString('zh-CN') : ''
}

function openCreateDialog() {
  isEdit.value = false
  editingId.value = null
  dialogForm.value = { name: '', description: '' }
  dialogVisible.value = true
}

function openEditDialog(kb: { id: number; name: string; description: string }) {
  isEdit.value = true
  editingId.value = kb.id
  dialogForm.value = { name: kb.name, description: kb.description || '' }
  dialogVisible.value = true
}

async function saveKnowledgeBase() {
  if (!dialogForm.value.name.trim()) {
    ElMessage.warning('请输入知识库名称')
    return
  }
  saving.value = true
  try {
    if (isEdit.value && editingId.value) {
      await api.put(`/knowledge-bases/${editingId.value}`, dialogForm.value)
      ElMessage.success('编辑成功')
    } else {
      await store.createKnowledgeBase(dialogForm.value)
      ElMessage.success('创建成功')
    }
    dialogVisible.value = false
    fetchKnowledgeBases()
  } catch (e: any) {
    ElMessage.error(e.message || '操作失败')
  } finally {
    saving.value = false
  }
}

const fetchKnowledgeBases = async () => {
  try {
    await store.fetchKnowledgeBases()
    total.value = store.knowledgeBases.length
  } catch (e) {
    ElMessage.error('获取知识库列表失败')
  }
}

const deleteKnowledgeBase = async (id: number) => {
  try {
    await ElMessageBox.confirm('确定要删除该知识库吗？删除后不可恢复。', '提示', { type: 'warning' })
    await store.deleteKnowledgeBase(id)
    ElMessage.success('删除成功')
    fetchKnowledgeBases()
  } catch {
    // 用户取消或删除失败
  }
}

const goToDocuments = (kb: { id: number }) => {
  router.push({ name: 'Documents', params: { id: kb.id } })
}

onMounted(() => {
  fetchKnowledgeBases()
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

.mobile-only { display: none; }
.desktop-only { display: block; }

.kb-cards {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.kb-card {
  cursor: pointer;
}

.kb-card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.kb-name {
  font-weight: 600;
  font-size: 16px;
}

.kb-desc {
  color: #909399;
  font-size: 13px;
  margin: 8px 0;
}

.kb-card-actions {
  display: flex;
  gap: 8px;
}

@media (max-width: 768px) {
  .mobile-only { display: flex; flex-direction: column; }
  .desktop-only { display: none; }
}
</style>
