# 企业本地 RAG 智能问答助手

把公司制度、手册、产品文档放进知识库，用自然语言提问，答案附带原文出处。支持完全本地部署（Ollama），也可接任意 OpenAI 兼容 API。

## 功能特性

- **用户认证** — JWT 登录/注册/改密，除认证与健康检查外所有接口需鉴权
- **知识库与文档** — 多知识库向量隔离；支持 PDF / DOCX / XLSX / PPTX / MD / TXT / HTML，异步解析入库并跟踪状态
- **智能问答** — 检索 → 重排 → 生成，SSE 流式输出
- **可靠拒答** — 双信号门控（向量分 + 词面覆盖率）加答案级兜底，知识库没有依据时明确拒答，而不是编造
- **引用溯源** — 答案附带文档名、页码与原文片段
- **API Key 自助配置** — 用户在「设置」页填自己的模型 Key，加密存储；未填写时使用服务端默认 Key
- **量化评测** — 内置 30 题评测集，输出 Hit@5 / MRR / 拒答准确率 / 延迟分位
- **Docker 一键启动** — 后端 + 前端 + Ollama

## 技术栈

| 层 | 选型 |
|---|---|
| 后端 | Python 3.9+ / FastAPI / SQLAlchemy 2.0（异步）/ Pydantic v2 |
| 向量库 | ChromaDB，每个知识库一个 collection |
| RAG | 解析 → 分块（LangChain splitter）→ Embedding → 检索 → 重排 → 门控 → 生成 |
| 模型 | Ollama 本地模型，或 OpenAI 兼容 API（DeepSeek 等）；Embedding / Reranker / LLM 均支持 mock 降级 |
| 前端 | Vue 3 / Vite / TypeScript / Element Plus / Pinia |
| 存储 | SQLite（默认，可替换为 PostgreSQL） |

## 快速开始

### 前置要求

- Docker & Docker Compose（或用本地 Python / Node 直接跑）
- 模型服务：Ollama 本地模型，或任意 OpenAI 兼容 API
- 建议 16GB 内存（跑 7B 模型）

### 1. 准备模型（以 Ollama 为例）

```bash
ollama serve
# 新终端
ollama pull qwen2.5:7b
ollama pull bge-m3
```

只想验证功能、没有 GPU 时，可在 `backend/.env` 中设 `EMBEDDING_MOCK=true`、`RERANKER_MOCK=true`，
用 n-gram 向量跑通全链路（仅供功能验证，不代表真实检索质量）。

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

```bash
# 后端
cd backend
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env              # 按需修改模型服务与阈值
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

```bash
# 前端（另开终端）
cd frontend
pnpm install
pnpm dev
```

### 管理员账号

首次启动会自动创建管理员（见 `backend/.env` 的 `ADMIN_USERNAME` / `ADMIN_PASSWORD`）。
`.env.example` 中的密码是占位符 `CHANGE_ME_before_first_start`，**首次启动前必须改成自己的强密码**；
账号只在数据库没有管理员时创建，之后修改 `.env` 不会重置已有账号的密码。登录后可在「设置」页改密。

## 项目结构

```
enterprise-rag/
├── backend/
│   ├── app/
│   │   ├── api/           # 路由：auth / settings / knowledge_base / document / chat / health
│   │   ├── core/          # 配置、安全、加密、异常、日志
│   │   ├── db/            # 数据库会话与初始化迁移
│   │   ├── models/        # SQLAlchemy 模型
│   │   ├── schemas/       # Pydantic Schema
│   │   ├── services/      # 业务编排
│   │   ├── rag/           # 解析/分块/嵌入/索引/检索/重排/门控/生成/Prompt
│   │   └── main.py
│   ├── eval/              # 评测：dataset.json / evaluate.py / diagnose_gate.py
│   ├── requirements.txt
│   ├── Dockerfile
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── views/         # Login / KnowledgeBases / Documents / Chat / Settings
│   │   ├── api/           # axios 封装 + SSE 流式
│   │   ├── stores/        # Pinia
│   │   ├── router/
│   │   └── utils/
│   ├── package.json
│   └── Dockerfile
├── test_docs/             # 演示用制度文档（HR/IT/财务/行政/产品手册）
├── docker-compose.yml
├── README.md
└── TECHNICAL_GUIDE.md     # 架构与实现细节
```

## 配置

主要配置项（`backend/.env`）：

```env
# 模型服务
MODEL_SERVICE_TYPE=ollama          # ollama / openai
MODEL_BASE_URL=http://localhost:11434
MODEL_API_KEY=                     # 服务端默认 Key，用户可在页面覆盖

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

> `RETRIEVAL_SCORE_THRESHOLD` 是绝对相似度阈值，强依赖 embedding 模型。
> 换模型后请用 `python -m eval.diagnose_gate --kb <id>` 重新标定。

### API Key 的来源与安全

优先级：**用户在页面填写的 Key > `backend/.env` 的 `MODEL_API_KEY`**。

- 顶栏「设置」→ 粘贴 Key →「测试连接」→「保存」，只影响该用户自己的问答
- 页面上只显示脱敏值（如 `sk-abcd****wxyz`），输入框始终为空；后端任何情况下都不下发明文 Key
- 用户 Key 以 Fernet 加密存于 `user.api_key_enc`，密钥由 `SECRET_KEY` 派生。改动 `SECRET_KEY` 会使已保存的 Key 无法解密，需重新填写
- Key 失效或额度不足时，问答会提示「调用模型服务失败：API Key 无效或无权限」，不会伪装成"知识库没内容"
- 不填任何 Key 也能运行：知识库管理、文档解析入库、检索与引用均正常，仅生成回答时提示需配置 Key

## API 概览

前缀 `/api`，统一响应 `{success, data, error, message}`。除 `/api/auth/*` 与 `/api/health/*` 外均需 `Authorization: Bearer <token>`。完整参数见 `/docs`。

| 分组 | 接口 |
|---|---|
| 认证 | `POST /auth/register`、`POST /auth/login`、`POST /auth/password` |
| 设置 | `GET /settings/model`、`PUT /settings/api-key`、`DELETE /settings/api-key`、`POST /settings/api-key/verify` |
| 知识库 | `GET/POST /knowledge-bases`、`GET/PUT/DELETE /knowledge-bases/{id}` |
| 文档 | `POST/GET /knowledge-bases/{id}/documents`、`DELETE .../{doc_id}`、`POST .../{doc_id}/reindex` |
| 问答 | `POST /chat`、`POST /chat/stream`、`GET/POST /chat/sessions`、`GET/DELETE /chat/sessions/{id}` |
| 健康检查 | `GET /health`、`GET /health/live`、`GET /health/ready` |

## 效果评测

30 题评测集（27 题可作答 + 3 题知识库无答案），覆盖 HR / IT / 财务 / 行政 / 产品手册五份文档。

```bash
cd backend
python -m eval.evaluate --kb <知识库ID> --output eval/result.json
python -m eval.evaluate --kb <id> --ids q01,q28      # 只跑指定题号
python -m eval.diagnose_gate --kb <id>               # 门控信号诊断与阈值标定
```

参考结果（mock embedding + DeepSeek 生成）：

| 指标 | 结果 |
|---|---|
| Hit@5（检索命中金标文档） | 96.3% (26/27) |
| MRR | 0.963 |
| 拒答准确率 | 100% (3/3) |
| 误答率 | 0% (0/3) |
| 误拒率 | 3.7% (1/27) |
| 端到端延迟 P50 / P95 | 1.30s / 2.65s |

> 这组数字来自 mock embedding，换真实 embedding 后需重新跑，不能直接横向比较。
> 剩余 1 条误拒是表格被切断导致上下文读不出对应行，属分块质量问题。

## 已知限制

1. **无用户/知识库归属**：所有登录用户共享同一批知识库与文档，没有 `user_id` 隔离。
2. **分块质量依赖文档结构**：Markdown 表格跨块会切断"键-值"对应关系，直接影响召回。
3. **mock 模式不代表真实效果**：`EMBEDDING_MOCK=true` 时向量来自字符 n-gram 哈希，仅保证链路跑通。
4. **PDF 解析为同步调用**：PyMuPDF 在异步索引任务中会短暂阻塞事件循环。
5. **单文件上限 50MB**，不支持断点续传与文档版本管理。
6. **无回答反馈机制**：不支持点赞/点踩，缺少线上质量回流。

## Roadmap

- [ ] 按 Markdown 标题/表格行切分，解决表格跨块
- [ ] 混合检索：叠加关键词/BM25 召回，补齐生僻词漏召
- [ ] 支持点赞/点踩，收集线上反馈
- [ ] `is_admin` 的 RBAC 权限分级
- [ ] 多租户隔离（知识库所属用户）
- [ ] 补 pytest 用例

## 许可证

MIT
