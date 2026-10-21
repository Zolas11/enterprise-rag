# 企业本地 RAG 智能问答助手 — 技术说明文档

> 本文档基于项目实际代码编写，所有描述均附文件引用，可点击跳转查看源码。

---

## 目录

1. [项目概述](#1-项目概述)
2. [技术栈](#2-技术栈)
3. [架构设计](#3-架构设计)
4. [数据库设计](#4-数据库设计)
5. [后端核心模块](#5-后端核心模块)
6. [前端核心模块](#6-前端核心模块)
7. [核心功能实现详解](#7-核心功能实现详解)
8. [API 接口清单](#8-api-接口清单)
9. [部署与配置](#9-部署与配置)
10. [已知限制与待改进](#10-已知限制与待改进)

---

## 1. 项目概述

**企业本地 RAG 智能问答助手**是一套面向企业内网的检索增强生成（RAG）问答系统，支持：

- 多知识库独立管理，每个知识库拥有独立的文档集合与向量索引
- 文档上传后异步解析、分块、向量化并入库到 ChromaDB
- 基于语义检索 + 重排序 + LLM 生成的问答链路，流式输出回答并附带引用来源
- 用户认证（JWT）、会话历史、对话导出、Markdown 渲染、移动端响应式等完整前端体验

项目采用前后端分离架构：后端 FastAPI（Python 3.9+），前端 Vue 3 + Vite + Element Plus。

---

## 2. 技术栈

### 2.1 后端

依赖声明见 [backend/requirements.txt](backend/requirements.txt)。

| 类别 | 库 | 版本 | 用途 |
|------|-----|------|------|
| Web 框架 | FastAPI | 0.115.0 | 异步 API、SSE 流式、依赖注入 |
| ASGI 服务器 | uvicorn[standard] | 0.32.0 | 运行 FastAPI |
| 校验 | pydantic / pydantic-settings | 2.9.2 / 2.4.0 | Schema 校验、配置加载 |
| 文件上传 | python-multipart | 0.0.9 | `UploadFile` |
| ORM | SQLAlchemy | 2.0.34 | 异步 ORM、关系映射 |
| 数据库驱动 | aiosqlite | 0.20.0 | SQLite 异步驱动 |
| 迁移 | alembic | 1.13.1 | 数据库迁移（已引入，未强制使用） |
| 向量库 | chromadb | 0.5.5 | 文档块向量存储与检索 |
| 分块 | langchain-text-splitters | 0.3.5 | `RecursiveCharacterTextSplitter` |
| PDF 解析 | PyMuPDF (pymupdf) | 1.24.10 | 文本抽取 + 页面渲染（OCR） |
| DOCX 解析 | python-docx | 1.1.2 | Word 文档 |
| 模型客户端 | ollama / openai | 0.4.2 / 1.54.0 | LLM 调用（实际代码用 httpx） |
| HTTP 客户端 | httpx | 0.27.2 | 异步调用 Ollama/OpenAI 兼容 API |
| 重试 | tenacity | 8.5.0 | 指数退避重试 |
| 其他 | python-dotenv / pyyaml | 1.0.1 / 6.0.1 | 环境变量 / YAML |

> **实际补充依赖**：以下库在代码中使用但未列入 requirements.txt，需手动安装：
> - `bcrypt==4.0.1`：密码哈希（见 [security.py](backend/app/core/security.py)）
> - `PyJWT`：JWT 签发/校验
> - `openpyxl` / `python-pptx`：XLSX / PPTX 解析（见 [loader.py](backend/app/rag/loader.py)）
> - `pytesseract` + `Pillow`：扫描件 PDF 的 OCR（可选，无则跳过）

### 2.2 前端

依赖声明见 [frontend/package.json](frontend/package.json)。

| 类别 | 库 | 版本 | 用途 |
|------|-----|------|------|
| 框架 | Vue | ^3.5.0 | `<script setup>` + Composition API |
| 构建 | Vite | ^5.4.0 | 开发服务器 + 生产打包 |
| 类型 | TypeScript / vue-tsc | ^5.5.0 / ^2.1.0 | 类型安全、构建前类型检查 |
| UI | Element Plus | ^2.8.0 | 组件库 |
| 图标 | @element-plus/icons-vue | ^2.3.0 | 图标 |
| 路由 | vue-router | ^4.4.0 | 路由 + 守卫 |
| 状态 | pinia | ^2.2.0 | setup store 模式 |
| HTTP | axios | ^1.7.0 | REST API，带拦截器 |
| 样式 | sass | ^1.78.0 | scoped scss |

### 2.3 部署

[docker-compose.yml](docker-compose.yml) 定义三个服务：
- `backend`：端口 8000，挂载代码与数据目录，依赖 `ollama`
- `frontend`：端口 3000，通过 `VITE_API_BASE_URL=http://localhost:8000/api` 与后端通信
- `ollama`：端口 11434，预留 NVIDIA GPU

---

## 3. 架构设计

### 3.1 后端分层

```
backend/app/
├── api/            → 路由层：HTTP 入口、参数校验、异常翻译
│   ├── v1/         （auth / chat / document / knowledge_base / health）
│   └── deps.py     （DB 会话、JWT 鉴权依赖）
├── services/       → 业务编排层：auth / chat / document / knowledge_base
├── rag/            → RAG 引擎层
│   ├── loader.py   文档解析
│   ├── splitter.py 文本分块
│   ├── embedder.py 嵌入
│   ├── indexer.py  索引流水线
│   ├── retriever.py 向量检索（ChromaDB）
│   ├── reranker.py 重排序
│   ├── gate.py     拒答门控（可达性判定）
│   ├── generator.py LLM 生成
│   └── prompt.py   Prompt 模板与引用格式化
├── models/         → SQLAlchemy ORM 模型（user / knowledge_base / document / chat）
├── db/             → 数据库会话与初始化（base.py / init_db.py）
├── core/           → 横切关注点（config / security / exceptions / logging / sqlite_patch）
└── schemas/        → Pydantic 入参/出参契约
```

### 3.2 前端分层

```
frontend/src/
├── views/          → 页面：Login / KnowledgeBases / Documents / Chat
├── stores/         → Pinia：auth（认证）/ app（知识库+会话+消息）
├── api/            → axios 封装：auth / knowledgeBase / document / chat / index
├── router/         → 路由表 + beforeEach 守卫
└── utils/          → markdown 渲染器 / i18n
```

### 3.3 RAG 数据流

```
文档上传 → 解析(loader) → 分块(splitter) → 嵌入(embedder) → 向量入库(retriever/ChromaDB)
                                                              ↓
用户提问 → 嵌入(query) → 向量检索 → 分数阈值过滤 → 重排序(reranker) → LLM 生成 → 流式返回 + 引用
```

---

## 4. 数据库设计

数据库文件默认 `./data/app.db`（SQLite，可通过 `DATABASE_URL` 切换 PostgreSQL）。表结构定义在 `backend/app/models/`。

### 4.1 表清单

#### user（用户）

| 字段 | 类型 | 说明 |
|------|------|------|
| id | Integer PK | 自增 |
| username | String(50) unique not null | 用户名 |
| email | String(255) unique not null | 邮箱 |
| hashed_password | String(255) not null | bcrypt 哈希 |
| api_key_enc | String(512) | 用户自己的模型服务 API Key（Fernet 加密）；为空则用服务端默认 |
| is_active | Boolean default true | 是否启用 |
| is_admin | Boolean default false | 是否管理员 |
| created_at / updated_at | datetime | 时间戳 |

定义见 [models/user.py](backend/app/models/user.py)。

#### knowledge_base（知识库）

| 字段 | 类型 | 说明 |
|------|------|------|
| id | Integer PK | 自增 |
| name | String(100) not null index | 名称（唯一约束由 service 层校验） |
| description | Text | 描述 |
| document_count | Integer default 0 | 文档数（list 时实时子查询覆盖，见 [knowledge_base.py:49-68](backend/app/services/knowledge_base.py#L49-L68)） |
| created_at / updated_at | datetime | 时间戳 |

定义见 [models/knowledge_base.py](backend/app/models/knowledge_base.py)。

#### document（文档）

| 字段 | 类型 | 说明 |
|------|------|------|
| id | Integer PK | 自增 |
| knowledge_base_id | Integer FK→knowledge_base(id) CASCADE | 所属知识库 |
| file_name | String(255) not null | 文件名 |
| file_path | String(500) not null | 磁盘路径 |
| file_type | String(50) not null | 扩展名 |
| file_size | Integer not null | 字节数 |
| status | Enum(pending/processing/completed/failed) | 状态机 |
| chunk_count | Integer default 0 | 分块数 |
| error_message | Text | 失败原因 |
| created_at / updated_at | datetime | 时间戳 |

索引：`(knowledge_base_id, status)`、`created_at`。定义见 [models/document.py](backend/app/models/document.py)。

#### document_chunk（文档块）

| 字段 | 类型 | 说明 |
|------|------|------|
| id | Integer PK | 自增 |
| document_id | Integer FK→document(id) CASCADE | 所属文档 |
| chunk_index | Integer not null | 块序号 |
| content | Text not null | 块文本 |
| page | Integer | 来源页码 |
| chroma_id | String(100) unique index | ChromaDB 中的 ID |
| created_at | datetime | 时间戳 |

唯一索引：`(document_id, chunk_index)`。定义见 [models/document.py:56-75](backend/app/models/document.py#L56-L75)。

#### chat_session（会话）

| 字段 | 类型 | 说明 |
|------|------|------|
| id | String(36) PK | UUID |
| title | String(200) | 会话标题（首条问题前 50 字符） |
| knowledge_base_id | Integer FK→knowledge_base(id) SET NULL | 关联知识库 |
| created_at / updated_at | datetime | 时间戳 |

定义见 [models/chat.py:9-32](backend/app/models/chat.py#L9-L32)。

#### chat_message（消息）

| 字段 | 类型 | 说明 |
|------|------|------|
| id | Integer PK | 自增 |
| session_id | String(36) FK→chat_session(id) CASCADE | 所属会话 |
| role | String(20) not null | user / assistant |
| content | Text not null | 消息内容 |
| citations | JSON | 引用来源数组 |
| latency | Float | 响应耗时（秒） |
| created_at | datetime | 时间戳 |

索引：`(session_id, created_at)`。定义见 [models/chat.py:35-54](backend/app/models/chat.py#L35-L54)。

### 4.2 关系

```
user          （独立表）
knowledge_base 1──N document 1──N document_chunk
knowledge_base 1──N chat_session 1──N chat_message
```

---

## 5. 后端核心模块

### 5.1 入口与中间件（main.py）

[main.py](backend/app/main.py)：
- `lifespan`：启动时 `initialize_database()`（建表 + 创建管理员），关闭时 `shutdown_database()`
- `CORSMiddleware`：开发环境 `["*"]`，生产限定 `localhost:3000`
- 速率限制中间件 [main.py:60-82](backend/app/main.py#L60-L82)：按 IP+分钟桶计数，超 120 次/分钟返回 429
- 请求日志中间件：记录 method/path/status_code/latency_ms
- 4 个异常 handler：`AppException` / `HTTPException` / `ValidationError` / `Exception`

### 5.2 配置（core/config.py）

[config.py](backend/app/core/config.py) 使用 `pydantic-settings` 从 `.env` 加载。关键配置：
- 模型服务类型 `model_service_type`（ollama / openai）
- Embedding / Reranker / LLM 模型名、URL、API Key、mock 开关
- 分块参数 `chunk_size=600`、`chunk_overlap=120`
- 检索 `retrieval_top_k=10`、`retrieval_score_threshold=0.5`
- 认证 `secret_key`、`token_expire_hours=24`
- 管理员 `admin_username/admin_email/admin_password`（首次启动自动创建）

### 5.3 安全（core/security.py）

[security.py](backend/app/core/security.py)：
- `hash_password`：直接调用 `bcrypt.hashpw + gensalt`（**不使用 passlib**，因 passlib 与 bcrypt≥4 不兼容）
- `verify_password`：`bcrypt.checkpw`，异常返回 False
- `create_access_token`：PyJWT HS256，payload `{sub, username, exp}`
- `decode_access_token`：捕获 `ExpiredSignatureError` / `InvalidTokenError` 返回 None

[crypto.py](backend/app/core/crypto.py)：
- `encrypt_secret` / `decrypt_secret`：Fernet 对称加密，密钥由 `SECRET_KEY` 经 SHA256 派生
- `mask_secret`：脱敏展示（`sk-abcd****wxyz`）
- `SECRET_KEY` 变更后旧密文解密失败，自动按"未配置"处理

### 5.4 异常体系（core/exceptions.py）

[exceptions.py](backend/app/core/exceptions.py)：
- `AppException` 基类（message/code/status_code/details）
- 子类：`NotFoundError`(404) / `ValidationError`(422) / `ConflictError`(409) / `ModelServiceError`(503)
- handler 返回统一格式 `{success:false, error:{code,message,details}}`
- 日志 extra 用 `error_message`（非 `message`，避免与 LogRecord 保留字冲突）

### 5.5 日志（core/logging.py）

[logging.py](backend/app/core/logging.py)：
- 支持 `json` / 文本两种格式
- 同时输出到 stdout 和 `app.log` 文件
- 抑制 `sqlalchemy.engine` / `chromadb` / `httpx` 至 WARNING

### 5.6 数据库（db/）

- [base.py](backend/app/db/base.py)：`create_async_engine` + `async_sessionmaker`，`Base.metadata.create_all` 建表
- [init_db.py](backend/app/db/init_db.py)：`initialize_database` 中建表后调用 `_ensure_admin_user` 幂等创建管理员

### 5.7 RAG 引擎（rag/）

#### loader.py — 文档解析
[loader.py](backend/app/rag/loader.py) 支持 `.pdf/.docx/.txt/.md/.xlsx/.pptx/.html`：
- PDF：PyMuPDF 抽取文本；无文本层时尝试 pytesseract OCR（300 DPI，chi_sim+eng）
- DOCX：按段落拼接
- XLSX：逐行单元格拼接
- PPTX：逐幻灯片文本
- HTML：正则去标签
- 输出 `[{page_number, content, metadata}]`

#### splitter.py — 文本分块
[splitter.py](backend/app/rag/splitter.py) 使用 `RecursiveCharacterTextSplitter`：
- `chunk_size=600`、`chunk_overlap=120`
- 分隔符优先级：`\n\n → \n → 。！？. ! ? → 空格 → ""`
- 保留页码、文档 ID、知识库 ID 等元数据

#### embedder.py — 嵌入
[embedder.py](backend/app/rag/embedder.py) 三级降级：
1. 远程 API（Ollama `/api/embeddings` 或 OpenAI 兼容）
2. 本地 `sentence-transformers`
3. **n-gram TF 向量 mock**：基于字符 n-gram + 哈希 + L2 归一化生成固定维度向量，让无模型环境也能有意义检索

#### indexer.py — 索引流水线
[indexer.py:27-110](backend/app/rag/indexer.py#L27-L110) `index_document` 流程：
1. 清理旧向量（ChromaDB）+ 旧 DocumentChunk
2. status → PROCESSING
3. 解析 → 分块 → Embedding
4. 写入 ChromaDB（每 KB 一个 collection，cosine 空间）
5. 保存 DocumentChunk（含 chroma_id）
6. status → COMPLETED，记录 chunk_count；异常则 FAILED

#### retriever.py — 向量检索
[retriever.py](backend/app/rag/retriever.py) `VectorStore`：
- `PersistentClient`，每知识库一个 collection（`kb_{id}`）
- `search`：cosine 距离 → `score = 1 - distance`
- `delete_document_chunks`：兼容整数/字符串 document_id 两种 metadata 存储

#### reranker.py — 重排序
[reranker.py](backend/app/rag/reranker.py) 三级降级：
1. 远程 API（Ollama/OpenAI 兼容 rerank）
2. 本地 `sentence-transformers.CrossEncoder`
3. **n-gram Jaccard 相似度 mock**：替代固定递减分数

#### gate.py — 拒答门控
[gate.py](backend/app/rag/gate.py) 判断"检索到的内容是否足以作答"：
- 信号一 `vector`：余弦相似度最高分，语义相关但绝对值强依赖 embedding 模型
- 信号二 `coverage`：最佳块对问题字符三元组的覆盖率，与模型无关
- **AND 拒答**：两者同时低于阈值才拒答（`RETRIEVAL_SCORE_THRESHOLD` / `REFUSAL_LEXICAL_THRESHOLD`），避免单信号失效造成误拒
- 返回 `GateDecision`，含 reason（`no_chunks` / `weak_retrieval` / `ok`）供日志排查

#### generator.py — LLM 生成
[generator.py](backend/app/rag/generator.py)：
- `model_service_type=ollama` → `POST /api/chat`
- `openai` → `POST /chat/completions`
- 支持流式（`stream=True`）与非流式
- tenacity 指数退避重试 3 次
- 失败自动降级 mock（模拟回答）

#### prompt.py — Prompt 工程
[prompt.py](backend/app/rag/prompt.py)：
- `SYSTEM_PROMPT`：强制"只能依据知识库，不得编造，无依据时明确说明"
- `USER_PROMPT_TEMPLATE`：拼接 `[来源N] 文件名 第X页\n内容`，要求引用来源
- `format_citations`：提取 chunk 元数据用于前端展示（content 截断 500 字符）

### 5.8 服务层（services/）

- [auth.py](backend/app/services/auth.py)：注册（用户名/邮箱唯一校验）、登录（密码校验 + 签发 token）、修改密码（校验原密码 + 新旧不得相同）
- [knowledge_base.py](backend/app/services/knowledge_base.py)：CRUD + `list` 实时子查询计算 document_count
- [document.py](backend/app/services/document.py)：上传校验/去重/异步索引、删除（含向量清理）、重新入库
- [chat.py](backend/app/services/chat.py)：检索→重排→生成 + 会话/消息持久化

---

## 6. 前端核心模块

### 6.1 入口与构建

- [main.ts](frontend/src/main.ts)：注册 Pinia、Router、Element Plus
- [vite.config.ts](frontend/vite.config.ts)：`/api` 代理到 `http://localhost:8000`，`@` 别名指向 `/src`
- [App.vue](frontend/src/App.vue)：布局容器

### 6.2 路由与守卫（router/index.ts）

[router/index.ts](frontend/src/router/index.ts)：
- 路由：`/login`（公开）、`/knowledge-bases`、`/knowledge-bases/:id/documents`（`props:true`）、`/chat`
- `beforeEach`：未登录跳 `/login?redirect=...`；已登录访问登录页跳知识库列表

### 6.3 状态管理（stores/）

- [auth.ts](frontend/src/stores/auth.ts)：token/user 存 localStorage，`isAuthenticated` computed，login/register/logout/restoreUser
- [app.ts](frontend/src/stores/app.ts)：knowledgeBases/currentKbId/sessions/currentSessionId/messages

### 6.4 HTTP 封装（api/index.ts）

[index.ts](frontend/src/api/index.ts)：
- axios 实例，baseURL 读 `VITE_API_BASE_URL` 或 `/api`
- 请求拦截器：自动加 `Authorization: Bearer {token}`
- 响应拦截器：解包 `res.data`；401 清 token 跳登录页；错误消息取 `error.message`

### 6.5 视图（views/）

- [LoginView.vue](frontend/src/views/LoginView.vue)：登录/注册切换表单
- [KnowledgeBasesView.vue](frontend/src/views/KnowledgeBasesView.vue)：知识库 CRUD，桌面表格/移动卡片响应式
- [DocumentsView.vue](frontend/src/views/DocumentsView.vue)：文档列表、上传（XMLHttpRequest 进度）、重新入库、删除；通过路由 `props.id` 确定 activeKbId
- [ChatView.vue](frontend/src/views/ChatView.vue)：知识库选择、会话列表、流式对话、Markdown 渲染、停止/重试/导出、消息窗口化

### 6.6 工具（utils/）

- [markdown.ts](frontend/src/utils/markdown.ts)：轻量 Markdown 渲染器（标题/粗体/斜体/代码块/行内代码/列表/表格/引用/链接/分隔线），无外部依赖
- [i18n.ts](frontend/src/utils/i18n.ts)：zh/en 双语，`t(key)` 取值，locale 存 localStorage

---

## 7. 核心功能实现详解

### 7.1 用户认证

**后端**：
- 注册 [auth.py](backend/app/services/auth.py#L19-L45)：校验用户名/邮箱唯一 → `hash_password` → 入库（`is_admin=False`）
- 登录 [auth.py:47-61](backend/app/services/auth.py#L47-L61)：查用户 → `verify_password` → `create_access_token`
- 管理员自动创建 [init_db.py:13-33](backend/app/db/init_db.py#L13-L33)：应用启动时幂等创建
- 鉴权依赖 [deps.py:38-79](backend/app/api/deps.py#L38-L79)：`get_current_user` 从 `Authorization` 头解析 JWT

**前端**：
- 登录后 token 存 localStorage，axios 拦截器自动携带
- 路由守卫拦截未登录请求

### 7.2 文档处理流水线

[document.py:45-87](backend/app/services/document.py#L45-L87) `upload`：
1. 校验知识库存在、文件类型/大小、同名去重
2. 保存文件到 `uploads/{kb_id}/{uuid}_{filename}`
3. 创建 `Document(status=PENDING)`
4. `asyncio.create_task(index_document(document_id))` 异步索引，立即返回 201

[indexer.py:27-110](backend/app/rag/indexer.py#L27-L110) 索引流程见 5.7。

状态机：`PENDING → PROCESSING → COMPLETED / FAILED`，前端轮询文档列表查看进度。

### 7.3 检索-重排序-生成

[chat.py:35-104](backend/app/services/chat.py#L35-L104) `chat`（非流式）与 [chat.py:106-181](backend/app/services/chat.py#L106-L181) `chat_stream`（流式）：

1. 获取/创建会话（UUID）
2. 保存用户消息
3. `embedder.embed_query(question)` → `vector_store.search(top_k=10)`
4. `gate.decide(...)` 判定可达性：向量分与词面覆盖率同时偏低 → 直接返回 `NO_ANSWER_RESPONSE`
5. `reranker.rerank(question, chunks)` 重排序
6. 有依据 → `build_user_prompt` → `generator.generate`；生成后若 `prompt.is_refusal(answer)` 为真，则按拒答处理并清空 citations（答案级兜底）
7. 保存助手消息（含 citations JSON、latency）；`sources` 单独返回检索命中的文档名
8. 新会话标题取问题前 50 字符

### 7.4 流式响应（SSE）

**后端** [chat.py:45-82](backend/app/api/v1/chat.py#L45-L82)：
- `StreamingResponse(media_type="text/event-stream")`，`X-Accel-Buffering: no`
- 帧顺序：`{citations}` → 多个 `{content}` → `{done:true}` → `[DONE]`

**前端** [chat.ts:64-116](frontend/src/api/chat.ts#L64-L116)：
- 原生 `fetch + getReader() + TextDecoder`
- **必须读到 `done:true` 完整排空响应体**，再 `reader.releaseLock()`（提前 return 会导致浏览器报 `net::ERR_ABORTED`）
- 走**同源 `/api` 代理**（Vite 转发）避免跨域流式问题
- 支持 `AbortSignal` 用于停止生成

### 7.5 知识库文档数实时计算

[knowledge_base.py:49-68](backend/app/services/knowledge_base.py#L49-L68)：
- `list` 查询用**标量子查询** `select(func.count(Document.id)).where(Document.knowledge_base_id == KnowledgeBase.id)`
- 实时覆盖 `kb.document_count`，不依赖缓存字段（解决缓存不一致、只统计 completed 状态等问题）

### 7.6 前端文档路由传参

[DocumentsView.vue:104-113](frontend/src/views/DocumentsView.vue#L104-L113)：
- 路由配置 `props:true`，`/knowledge-bases/:id/documents` 的 `:id` 作为 prop 传入
- `activeKbId` computed 优先用路由 id，回退到 `store.currentKbId`
- 所有文档操作（列表/上传/重入库/删除）用 `activeKbId`，解决"所有知识库显示同一文档列表"问题

### 7.7 聊天增强功能（ChatView.vue）

- **Markdown 渲染**：`formatMessage = renderMarkdown(content)`，CSS 用 `:deep()` 穿透 scoped
- **停止生成**：`AbortController`，catch 识别 `AbortError` 不报错，保留已生成内容
- **重试**：`lastQuestion` 记录最近问题，点击重发
- **对话导出**：`Blob + URL.createObjectURL` 触发 `.md` 下载
- **消息窗口化**：默认渲染最近 50 条，超出显示"加载更早"按钮

### 7.8 跨层支撑

- **速率限制**：[main.py:60-82](backend/app/main.py#L60-L82) 中间件
- **CORS**：[main.py:51-57](backend/app/main.py#L51-L57)
- **统一响应**：[schemas/response.py](backend/app/schemas/response.py) `ApiResponse<T>` 泛型
- **国际化**：[utils/i18n.ts](frontend/src/utils/i18n.ts) zh/en
- **响应式**：[KnowledgeBasesView.vue](frontend/src/views/KnowledgeBasesView.vue) `@media (max-width:768px)` 切换表格/卡片

---

## 8. API 接口清单

所有接口前缀 `/api`，统一响应格式 `{success, data, error, message}`。

### 8.1 认证

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/auth/register` | 注册 |
| POST | `/auth/login` | 登录，返回 access_token |
| POST | `/auth/password` | 修改自己的密码（需登录 + 原密码校验） |

### 8.2 知识库

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/knowledge-bases` | 创建 |
| GET | `/knowledge-bases?page&page_size` | 列表（document_count 实时计算） |
| GET | `/knowledge-bases/{kb_id}` | 详情 |
| PUT | `/knowledge-bases/{kb_id}` | 更新 |
| DELETE | `/knowledge-bases/{kb_id}` | 删除 |

### 8.3 文档

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/knowledge-bases/{kb_id}/documents` | 上传（multipart/form-data） |
| GET | `/knowledge-bases/{kb_id}/documents?page&page_size` | 列表 |
| DELETE | `/knowledge-bases/{kb_id}/documents/{doc_id}` | 删除 |
| POST | `/knowledge-bases/{kb_id}/documents/{doc_id}/reindex` | 重新入库 |

### 8.4 聊天

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/chat` | 非流式问答 |
| POST | `/chat/stream` | 流式问答（SSE） |
| GET | `/chat/sessions?page&page_size` | 会话列表 |
| POST | `/chat/sessions?title&knowledge_base_id` | 创建会话 |
| GET | `/chat/sessions/{session_id}` | 会话详情（含消息） |
| DELETE | `/chat/sessions/{session_id}` | 删除会话 |

### 8.5 健康检查

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/health/live` | 存活探针 |
| GET | `/health/ready` | 就绪探针 |

### 8.6 设置（需登录）

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/settings/model` | 当前模型配置 + Key 来源（user/server/none），Key 脱敏 |
| PUT | `/settings/api-key` | 保存本人 API Key（Fernet 加密写入 `user.api_key_enc`） |
| DELETE | `/settings/api-key` | 清除本人 Key，回退服务端默认 |
| POST | `/settings/api-key/verify` | 请求 `${MODEL_BASE_URL}/models` 验证 Key 可用性 |

Key 解析优先级见 [model_key.py](backend/app/services/model_key.py)：**用户自填 > `.env` 默认**。接口**任何情况下都不回传明文 Key**，只返回 `masked_key`（`sk-abcd****wxyz`），因此设置页输入框始终为空，管理员也无法查看他人或服务端默认 Key 的明文。

---

## 9. 部署与配置

### 9.1 环境变量

后端 `.env` 参考 [backend/.env.example](backend/.env.example)。关键项：

| 变量 | 默认值 | 说明 |
|------|--------|------|
| DATABASE_URL | `sqlite+aiosqlite:///./data/app.db` | 可切 PostgreSQL |
| CHROMA_PERSIST_DIR | `./data/chroma` | 向量库持久化目录 |
| MODEL_SERVICE_TYPE | `ollama` | ollama / openai |
| MODEL_BASE_URL | `http://localhost:11434` | LLM 服务地址 |
| LLM_MODEL | `qwen2.5:7b` | 生成模型 |
| EMBEDDING_MODEL | `bge-m3` | 嵌入模型 |
| EMBEDDING_MOCK | `false` | 设 true 用 n-gram mock |
| RERANKER_MOCK | `false` | 设 true 用 n-gram Jaccard mock |
| LLM_MOCK | `false` | 设 true 用模拟回答 |
| SECRET_KEY | `dev-secret-key-...` | JWT 密钥（生产务必修改） |
| ADMIN_USERNAME | `admin` | 首次启动创建的管理员 |
| ADMIN_PASSWORD | 无（示例为占位符） | 管理员密码，首次启动前必须改成强密码 |

### 9.2 本地启动

**后端**：
```bash
cd backend
pip install -r requirements.txt
pip install bcrypt==4.0.1 PyJWT openpyxl python-pptx  # 补充依赖
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

**前端**：
```bash
cd frontend
npm install
npm run dev    # http://localhost:3000
```

### 9.3 Docker 部署

```bash
docker-compose up -d
```

### 9.4 首次登录

应用启动时自动创建管理员：
- 用户名：`admin`
- 密码：取 `ADMIN_PASSWORD` 环境变量值；示例模板中是占位符，需改成自己的强密码

---

## 10. 已知限制与待改进

以下为基于当前代码的客观描述，非编造：

### 10.1 已实现但需完善

1. **接口鉴权已接入，但无权限分级**：`knowledge_base` / `document` / `chat` 三个 router 均通过路由级 `dependencies=[Depends(get_current_user)]` 统一鉴权（新增接口自动生效），SSE 接口由前端 fetch 手动携带 `Authorization`。`/api/auth/*` 与 `/api/health/*` 保持公开。剩余问题是只做了"是否登录"的校验，没有基于 `is_admin` 的角色权限。

2. **依赖声明已补齐**：`bcrypt`、`PyJWT`、`openpyxl`、`python-pptx` 已写入 [requirements.txt](backend/requirements.txt)；`pytesseract` / `Pillow`（扫描件 OCR）为可选依赖，保留注释形式。

3. **document_count 缓存字段冗余**：[models/knowledge_base.py:14](backend/app/models/knowledge_base.py#L14) 仍保留 `document_count` 列，list 时用子查询覆盖。字段本身不再被可靠维护，可考虑移除该列。

### 10.2 功能缺口

4. **无用户管理界面**：已有注册/登录/自助修改密码，但没有用户列表、禁用用户、重置他人密码等管理功能。

5. **无权限分级**：`is_admin` 字段已存在，但后端无任何基于角色的访问控制（RBAC）逻辑。

6. **无大文件分片上传**：单文件限制 50MB，超过直接拒绝，无断点续传。

7. **无文档版本管理**：同名文档上传会去重，不保留历史版本。

8. **无线上反馈闭环**：已有离线评测（[eval/](backend/eval)，输出 Hit@5 / MRR / 拒答准确率 / 延迟分位），但用户无法对回答点赞/点踩，缺少线上质量回流。

9. **无多租户/用户数据隔离**：所有用户共享知识库与文档，无 `user_id` 归属字段。

### 10.3 性能与工程

10. **同步 PDF 解析阻塞事件循环**：[loader.py](backend/app/rag/loader.py) 的 PyMuPDF 调用是同步的，在异步索引任务中会阻塞事件循环。**建议**：用 `asyncio.to_thread` 或 `run_in_executor` 包装。

11. **ChromaDB collection 无并发写入保护**：多文档同时索引同一知识库时可能冲突。

12. **前端无消息虚拟滚动**：当前是"加载更早"按钮的窗口化，非真正的虚拟滚动；长会话首次加载仍可能慢。

13. **无自动化测试覆盖**：requirements.txt 有 pytest 但未见测试用例。

14. **无 CI/CD 配置**：无 GitHub Actions 等流水线。

---

*文档生成时间：2026-09-14*
