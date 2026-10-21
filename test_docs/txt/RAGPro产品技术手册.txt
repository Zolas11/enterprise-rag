# 智联科技 RAGPro 智能问答系统 产品技术手册

## 一、产品概述

RAGPro 是智联科技自主研发的企业级检索增强生成（RAG）智能问答系统。系统将企业知识库与大语言模型结合，提供基于企业文档的精准问答服务，支持多格式文档接入、多轮对话、引用溯源。

### 1.1 核心功能
- 多格式文档解析：支持 PDF、Word、Excel、PPT、TXT、Markdown
- 自动分块与向量化：使用 BGE-M3 嵌入模型，支持中英文混合检索
- 语义检索 + 关键词检索：混合检索策略，检索准确率达92%以上
- 多轮对话：支持上下文理解，最多保留10轮历史对话
- 引用溯源：每个回答附带原文出处（文件名、页码、内容片段）
- 多知识库管理：支持创建多个独立知识库，按部门或业务线隔离

### 1.2 系统架构
系统采用前后端分离架构：
- 前端：Vue 3 + Element Plus + Vite
- 后端：FastAPI + SQLAlchemy + ChromaDB
- 嵌入模型：BGE-M3（本地部署，1024维向量）
- 大语言模型：支持接入 OpenAI GPT-4、通义千问、本地部署的 ChatGLM3
- 任务队列：Celery + Redis（文档处理异步任务）
- 数据库：SQLite（开发环境）/ PostgreSQL（生产环境）

## 二、部署要求

### 2.1 硬件要求
| 配置级别 | CPU | 内存 | 磁盘 | 适用场景 |
|---------|-----|------|------|---------|
| 最低配置 | 4核 | 8GB | 50GB SSD | 测试/小规模使用（<100文档） |
| 推荐配置 | 8核 | 16GB | 200GB SSD | 中型企业（<5000文档） |
| 高级配置 | 16核 | 32GB | 500GB SSD+GPU | 大型企业（>5000文档） |

### 2.2 软件环境
- 操作系统：Windows 10/11、Ubuntu 20.04+、CentOS 8+
- Python：3.9+（推荐3.10或3.11）
- Node.js：18+（仅前端构建需要）
- Redis：6.0+（Celery任务队列）
- SQLite 3.35+ 或 PostgreSQL 14+

### 2.3 模型部署
- BGE-M3 嵌入模型大小约2.3GB，首次启动自动下载
- 如使用本地大模型，建议显存≥12GB（如 RTX 3080/4070）
- 嵌入模型部署端口默认为 8100
- 大语言模型部署端口默认为 8001

## 三、配置参数说明

### 3.1 核心配置项（.env文件）
```
# 应用配置
APP_NAME=RAGPro
APP_ENV=development|production
SECRET_KEY=<随机生成的64位密钥>

# 数据库
DATABASE_URL=sqlite:///./ragpro.db

# 向量数据库
CHROMA_PERSIST_PATH=./data/chroma
COLLECTION_PREFIX=ragpro_

# 嵌入模型
EMBEDDING_MODEL=BGE-M3
EMBEDDING_DIMENSION=1024
EMBEDDING_SERVER_URL=http://localhost:8100

# 大语言模型
LLM_PROVIDER=openai|qwen|local
LLM_MODEL=gpt-4|qwen-max|chatglm3-6b
LLM_API_KEY=<API密钥>
LLM_BASE_URL=http://localhost:8001

# 检索参数
TOP_K=5
RETRIEVAL_SCORE_THRESHOLD=0.5
CHUNK_SIZE=512
CHUNK_OVERLAP=64

# Celery
CELERY_BROKER_URL=redis://localhost:6379/0
CELERY_RESULT_BACKEND=redis://localhost:6379/1
```

### 3.2 检索参数详解
- TOP_K：每次检索返回的文档块数量，默认5。值越大召回越多但可能引入噪音。
- RETRIEVAL_SCORE_THRESHOLD：相似度阈值，低于此值的块会被过滤。默认0.5，范围0-1。
- CHUNK_SIZE：文档分块大小（字符数），默认512。中文文档建议256-512。
- CHUNK_OVERLAP：相邻块重叠量，默认64。重叠可避免语句被截断。

## 四、API接口说明

### 4.1 知识库管理
- POST /api/knowledge-bases — 创建知识库
  - 请求体：{ "name": "知识库名称", "description": "描述" }
  - 返回：{ "id": "uuid", "name": "...", "description": "...", "created_at": "..." }
- GET /api/knowledge-bases — 获取知识库列表
- DELETE /api/knowledge-bases/{kb_id} — 删除知识库

### 4.2 文档管理
- POST /api/knowledge-bases/{kb_id}/documents — 上传文档
- GET /api/knowledge-bases/{kb_id}/documents — 获取文档列表
- DELETE /api/knowledge-bases/{kb_id}/documents/{doc_id} — 删除文档
- POST /api/knowledge-bases/{kb_id}/documents/{doc_id}/reindex — 重新索引

### 4.3 智能问答
- POST /api/chat/stream — 流式问答
  - 请求体：{ "question": "问题", "knowledge_base_id": 1, "session_id": "可选" }
  - 返回：SSE流，包含 citations、content、done 字段
- POST /api/chat — 非流式问答
- GET /api/chat/sessions — 获取会话列表
- POST /api/chat/sessions — 创建会话

## 五、常见问题排查

### 5.1 问答返回"未找到相关依据"
原因与排查：
1. 知识库中未上传相关文档 → 上传对应文档
2. 检索阈值过高 → 降低 RETRIEVAL_SCORE_THRESHOLD 至 0.3
3. 文档索引未完成 → 检查文档状态是否为"completed"
4. 分块大小不匹配 → 尝试调整 CHUNK_SIZE

### 5.2 响应速度慢
1. 大模型推理慢 → 检查 GPU 利用率，或切换更快的模型
2. 检索慢 → 检查 ChromaDB 数据量，超过10万块时考虑迁移到 Milvus
3. 网络延迟 → 确保后端与模型服务在同一局域网

### 5.3 文档索引失败
1. 文件格式不支持 → 确认文件为 PDF/Word/Excel/PPT/TXT/MD
2. 文件过大 → 单文件建议不超过 50MB
3. PDF 为扫描件 → 需先进行 OCR 处理再上传
