# 企业本地 RAG 智能问答助手 MVP

企业内部文档智能问答系统，支持本地部署、完全离线运行（模型服务也可接 OpenAI 兼容 API）。

## 功能特性

- 🔐 **用户认证** - JWT 登录/注册，除健康检查与登录注册外所有接口均需鉴权
- 🔑 **API Key 自助配置** - 用户可在「设置」页填写自己的模型服务 Key，加密存储；未填写时自动使用服务端默认 Key
- 📚 **知识库管理** - 创建、查看、编辑、删除知识库，多知识库向量隔离
- 📄 **文档管理** - 支持 PDF/DOCX/TXT/MD/XLSX/PPTX/HTML 上传、解析、分块、向量化入库，异步索引 + 状态机
- 💬 **智能问答** - 检索 → 重排序 → LLM 生成，SSE 流式输出
- 🚫 **可靠拒答** - 双信号门控（向量分 + 词面覆盖率）+ 答案级兜底，知识库没有依据时明确拒答而非编造
- 🔍 **引用溯源** - 答案附带文档来源、页码、原文片段；另提供 `sources` 字段用于检索层观测
- 📊 **量化评测** - 内置 30 题评测集与脚本，输出 Hit@5 / MRR / 拒答准确率 / 延迟分位数
- 🐳 **Docker 部署** - 一键启动全栈服务

## 技术栈

### 后端
- Python 3.9+、FastAPI、SQLAlchemy 2.0（异步）、Pydantic v2
- ChromaDB（向量数据库，每知识库一个 collection）
- LangChain text-splitters（分块）
- Ollama / OpenAI 兼容 API（如 DeepSeek）；Embedding、Reranker、LLM 均支持 mock 降级

### 前端
- Vue 3、Vite、TypeScript
- Element Plus、Pinia、Vue Router

## 快速开始

### 前置要求
- Docker & Docker Compose（或用本地 Python / Node 直接跑）
- 模型服务：Ollama 本地模型，或任意 OpenAI 兼容 API
- 至少 8GB 内存，建议 16GB+

### 1. 准备模型（以 Ollama 为例）

```bash
ollama serve
# 新终端
ollama pull qwen2.5:7b
ollama pull bge-m3
```

没有 GPU / 只想验证功能时，可在 `backend/.env` 中设 `EMBEDDING_MOCK=true`、`RERANKER_MOCK=true`，
用 n-gram 向量跑通全链路（效果仅供功能验证，不代表真实检索质量）。

### 2. 准备配置并启动

```bash
cp backend/.env.example backend/.env
# 编辑 backend/.env：ADMIN_PASSWORD 必须改成你自己的强密码
docker compose up -d
```

> 无 NVIDIA 显卡的机器请保持 `docker-compose.yml` 中 GPU 段落为注释状态，否则会启动失败。

服务地址：
- 后端 API：http://localhost:8000
- API 文档：http://localhost:8000/docs
- 前端界面：http://localhost:3000

### 3. 本地开发模式

#### 后端
```bash
cd backend
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env              # 按需修改模型服务与阈值
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

#### 前端
```bash
cd frontend
pnpm install
pnpm dev
```

首次启动会自动创建管理员账号（见 `backend/.env` 的 `ADMIN_USERNAME` / `ADMIN_PASSWORD`）。
`.env.example` 中的密码是占位符 `CHANGE_ME_before_first_start`，**首次启动前必须改成你自己的强密码**；
不要把文档或示例里出现过的字符串直接当密码用。账号只在数据库没有管理员时创建，
之后修改 `.env` 不会重置已有账号的密码。

## 项目结构

```
enterprise-rag/
├── backend/
│   ├── app/
│   │   ├── api/           # 路由（v1: auth/chat/document/knowledge_base/health）
│   │   ├── core/          # 配置、安全、异常、日志、sqlite 补丁
│   │   ├── db/            # 数据库会话与初始化
│   │   ├── models/        # SQLAlchemy 模型
│   │   ├── schemas/       # Pydantic Schema
│   │   ├── services/      # 业务编排
│   │   ├── rag/           # 解析/分块/嵌入/索引/检索/重排/门控/生成/Prompt
│   │   └── main.py        # 入口
│   ├── eval/              # 量化评测：dataset.json / evaluate.py / diagnose_gate.py
│   ├── requirements.txt
│   ├── Dockerfile
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── views/         # Login / KnowledgeBases / Documents / Chat / Settings
│   │   ├── api/           # axios 封装 + SSE 流式 + 设置接口
│   │   ├── stores/        # Pinia
│   │   ├── router/
│   │   └── utils/         # markdown 渲染、i18n
│   ├── package.json
│   └── Dockerfile
├── test_docs/             # 演示用制度文档（HR/IT/财务/行政/产品手册）
├── docker-compose.yml
├── README.md
└── TECHNICAL_GUIDE.md     # 详细的架构与实现说明
```

## 环境变量配置

主要配置项（`backend/.env`）：

```env
# 模型服务
MODEL_SERVICE_TYPE=ollama          # ollama / openai
MODEL_BASE_URL=http://localhost:11434
MODEL_API_KEY=                     # 服务端默认 Key（用户可在页面「设置」中覆盖）

# Embedding
EMBEDDING_MODEL=bge-m3
EMBEDDING_MOCK=false               # true 时用 n-gram 向量

# Reranker
RERANKER_MODEL=bge-reranker-v2-m3
RERANKER_MOCK=false

# LLM
LLM_MODEL=qwen2.5:7b

# 文档处理
CHUNK_SIZE=600
CHUNK_OVERLAP=120

# 检索与拒答
RETRIEVAL_TOP_K=10
RETRIEVAL_SCORE_THRESHOLD=0.5      # 真实 embedding 用 0.4~0.5；mock 模式用 0.18
REFUSAL_ENABLED=true
REFUSAL_LEXICAL_THRESHOLD=0.15
```

> `RETRIEVAL_SCORE_THRESHOLD` 是绝对相似度阈值，**强依赖 embedding 模型**。
> 切换模型后请用 `python -m eval.diagnose_gate --kb <id>` 重新标定。

### API Key 配置

模型服务 Key 有两个来源，优先级：**用户在页面填写的 Key > `backend/.env` 的 `MODEL_API_KEY`**。

- 顶部导航「设置」→ 粘贴 Key →「测试连接」→「保存」，保存后只影响该用户自己的问答请求
- **输入框默认空白，页面上只显示脱敏值**（如 `sk-abcd****wxyz`）。后端任何情况下都不下发明文 Key，管理员也不例外，避免把部署者的 Key 暴露给所有登录用户
- 用户填写的 Key 以 Fernet 对称加密存于 `user.api_key_enc`，密钥由 `SECRET_KEY` 派生
- ⚠️ 修改 `SECRET_KEY` 会导致已保存的 Key 无法解密（自动视为未配置），用户需重新填写
- Key 无效或额度不足时，问答会明确提示「调用模型服务失败：API Key 无效或无权限」，不会伪装成"知识库没内容"
- 想让别人用你自己的 Key，只能把 Key 配在服务端 `.env` 的 `MODEL_API_KEY`（此时所有未填 Key 的用户都消耗你的额度），或让每个人填自己的 Key

### 分发项目时的密钥安全

- 仓库根目录的 `.gitignore` 已忽略 `backend/.env`、`venv/`、`data/`（含数据库与向量库）、`node_modules/`、`dist/`、日志与评测结果
- 分发前确认 `backend/.env` 未被一起打包；对方只需 `cp backend/.env.example backend/.env`，再填自己的模型配置
- `backend/.env.example` 不含任何真实密钥，字段与 `app/core/config.py` 一一对应（41 项），可直接作为配置清单
- 若你的 Key 曾随项目外发（截屏、打包、截图、聊天记录），请到模型服务商后台重新生成并删除旧的
- 不填任何 Key 时系统仍可运行：知识库管理、文档上传解析、向量入库、检索与引用均正常，只有生成回答时会提示需配置 Key

## API 接口

所有接口前缀 `/api`，统一响应格式 `{success, data, error, message}`。
除 `/api/auth/*` 与 `/api/health/*` 外，全部要求 `Authorization: Bearer <token>`。

### 认证
- `POST /api/auth/register` - 注册
- `POST /api/auth/login` - 登录，返回 access_token
- `POST /api/auth/password` - 修改自己的密码（需提供原密码）

### 设置
- `GET /api/settings/model` - 当前模型配置与 Key 来源（Key 脱敏，仅回传调用者自己的凭据）
- `PUT /api/settings/api-key` - 保存自己的 API Key（加密落库）
- `DELETE /api/settings/api-key` - 清除自己的 Key，回退服务端默认
- `POST /api/settings/api-key/verify` - 测试 Key 是否可用

### 知识库
- `POST /api/knowledge-bases` - 创建
- `GET /api/knowledge-bases` - 列表（document_count 实时计算）
- `GET /api/knowledge-bases/{id}` - 详情
- `PUT /api/knowledge-bases/{id}` - 更新
- `DELETE /api/knowledge-bases/{id}` - 删除

### 文档
- `POST /api/knowledge-bases/{id}/documents` - 上传
- `GET /api/knowledge-bases/{id}/documents` - 列表
- `DELETE /api/knowledge-bases/{id}/documents/{doc_id}` - 删除
- `POST /api/knowledge-bases/{id}/documents/{doc_id}/reindex` - 重新入库

### 问答
- `POST /api/chat` - 问答（返回 `hit` / `refused` / `refusal_reason` / `sources`）
- `POST /api/chat/stream` - 流式问答（SSE）
- `GET /api/chat/sessions` - 会话列表
- `POST /api/chat/sessions` - 创建会话
- `GET /api/chat/sessions/{id}` - 会话详情（含消息）
- `DELETE /api/chat/sessions/{id}` - 删除会话

### 健康检查
- `GET /api/health` - 完整检查
- `GET /api/health/live` - 存活检查
- `GET /api/health/ready` - 就绪检查

## 效果评测

评测集为 30 题（27 题可作答 + 3 题知识库无答案），覆盖 HR / IT / 财务 / 行政 / 产品手册五份文档。

```bash
cd backend
python -m eval.evaluate --kb <知识库ID> --output eval/result.json
python -m eval.evaluate --kb <id> --ids q01,q28      # 只跑指定题号
python -m eval.diagnose_gate --kb <id>               # 门控信号诊断与阈值标定
```

当前实测（mock embedding + DeepSeek 生成，kb=15）：

| 指标 | 修复前 | 修复后 |
|------|--------|--------|
| Hit@5（检索命中金标文档） | 100% (27/27) | 96.3% (26/27) |
| MRR | 0.981 | 0.963 |
| **拒答准确率** | **0% (0/3)** | **100% (3/3)** |
| 误答率（无答案却作答） | 100% (3/3) | 0% (0/3) |
| 误拒率 | 0% | 3.7% (1/27) |
| 端到端延迟 P50 / P95 | 1.74s / 3.82s | 1.30s / 2.65s |

> 注：修复前 `hit` 的判定是"是否检索到内容"，而检索几乎总能返回 top_k 条，
> 因此从未拒答、无答案问题 100% 误答，Hit@5 的 100% 也偏虚（只看引用文件名是否含金标文档）。
> 现在 `hit` 表示"是否有依据作答"，`sources` 单独反映检索层命中。
>
> 剩余 1 条误拒为 q13（"哪些属于绝密级别数据"）：含该表格的文本块被切进了
> VPN 小节，上下文里读不出对应行，模型选择拒答。这是分块质量问题，
> 需要按标题/表格边界重新切分后重建索引才能解决。

## 开发进度

- [x] 第一步：项目初始化（目录、配置、数据库、FastAPI、/health）
- [x] 第二步：知识库和文档管理（CRUD、上传、异步索引状态机）
- [x] 第三步：RAG 入库（解析、分块、嵌入、ChromaDB 写入）
- [x] 第四步：RAG 问答（检索、重排、生成、SSE 流式、引用溯源）
- [x] 第五步：前端页面（登录、知识库、文档、对话，Markdown 渲染与导出）
- [x] 第六步：测试和部署（Docker Compose、量化评测脚本、拒答门控）
- [x] 第七步：接口鉴权（路由级 JWT 依赖，SSE 请求携带 token）
- [x] 第八步：API Key 页面自助配置（加密存储、来源优先级、连通性测试）

### 待办

- [ ] 改进分块：按 Markdown 标题/表格行切分，避免表格与无关章节混切
- [ ] 混合检索：叠加关键词/BM25 召回，补齐纯向量对生僻词的漏召
- [ ] 权限分级：`is_admin` 已有字段，尚无 RBAC 逻辑
- [ ] 多租户隔离：当前所有用户共享知识库
- [ ] 自动化测试：requirements 已含 pytest，但用例尚未编写

## 已知限制

1. **无用户/知识库归属**：所有登录用户共享同一批知识库与文档，无 `user_id` 归属字段。
2. **chunk 质量依赖文档结构**：Markdown 表格跨块会切断“键-值”对应关系，直接影响答案召回。
3. **mock 模式不代表真实效果**：`EMBEDDING_MOCK=true` 时向量来自字符 n-gram 哈希，仅保证功能可跑通。
4. **PDF 解析为同步调用**：PyMuPDF 在异步索引任务中会短暂阻塞事件循环。
5. **单文件上限 50MB**，不支持断点续传与文档版本管理。
6. **无回答反馈机制**：用户无法对答案点赞/点踩，缺少线上质量回流。

## 许可证

MIT
