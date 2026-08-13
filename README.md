# ChatBot

基于 DeepSeek（OpenAI 兼容协议）的 AI 聊天应用：FastAPI 后端 + 原生前端，支持流式输出、多会话管理、本地知识库 RAG、消息编辑/重新生成、AI 人设。

## 功能特性

- **流式对话**：SSE 实时推送，打字光标动画，可随时停止生成（中断后已生成的部分内容会保存）
- **多会话管理**：新建/切换/删除会话，SQLite 持久化（自动从旧版 sessions.json 迁移）
- **智能标题**：新会话首轮对话后自动调用模型生成 ≤10 字中文标题
- **消息编辑与重新生成**：编辑用户消息后重新发送；每条 AI 回复可单独重新生成（按消息索引，不再错位）
- **AI 人设**：顶部齿轮按钮可自定义系统提示词，让 AI 扮演任意角色
- **本地知识库 RAG**：读取 `docs/` 下的 `.txt`/`.md`，BM25 + jieba 中文分词离线检索，提问时自动注入相关片段（不依赖外部向量库）
- **Markdown 渲染**：标题、列表、代码块（highlight.js 高亮）、表格、引用，经 DOMPurify 消毒防 XSS
- **深色/浅色主题**：一键切换，自动跟随系统偏好
- **响应式布局**：移动端折叠侧边栏

## 技术栈

| 层 | 技术 |
|------|------|
| 后端框架 | FastAPI + Uvicorn |
| AI 接口 | OpenAI 兼容协议（DeepSeek） |
| 持久化 | SQLite（WAL + 线程锁，替代 JSON 文件） |
| 检索 | BM25 + jieba（本地 RAG） |
| 前端 | 原生 HTML / CSS / JavaScript |
| Markdown | marked.js + DOMPurify |
| 代码高亮 | highlight.js |
| 测试 | pytest + FastAPI TestClient |

## 快速开始

### 1. 安装依赖

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. 配置环境变量

复制 `.env.example` 为 `.env` 并填写：

```
LLM_API_KEY=你的DeepSeek_API_Key
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_MODEL=deepseek-chat
```

兼容任何 OpenAI 协议服务。`.env` 已被 `.gitignore` 忽略，**不要提交到 git**。

### 3. 启动

```bash
python main.py
```

浏览器打开 `http://localhost:8082`。默认只监听 `127.0.0.1`；需要局域网访问时设置环境变量 `SERVER_HOST=0.0.0.0`（注意此时服务无鉴权，请自行评估风险）。

### 4. 运行测试

```bash
pip install -r requirements-dev.txt
pytest tests/
```

测试覆盖会话 CRUD、消息截断、流式聊天（mock LLM）、中断保存部分内容、RAG 检索与上下文注入。

### 5. Docker 运行

```bash
docker build -t chatbot .
docker run -p 8082:8082 chatbot
```

### 演示模式（无需 API Key）

设置 `CHATBOT_MOCK_LLM=1` 后启动，会返回模拟流式回复，方便调试前端或离线演示。

## 本地知识库（RAG）

1. 把 `.txt` 或 `.md` 文档放入 `docs/` 目录（启动时自动索引）。
2. 点击右上角齿轮 → 勾选"启用本地知识库" → 保存。
3. 提问时自动检索最相关的 3 个片段注入上下文，模型优先依据知识库回答。

也可以在 API 层调用 `POST /api/documents` 动态添加文档（写入 `docs/` 并重建索引）。

## API 接口

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/chat` | 流式对话（SSE）。请求体：`{session_id?, message, regenerate?, use_rag?}` |
| GET | `/api/sessions` | 获取会话列表 |
| POST | `/api/sessions` | 创建新会话 |
| DELETE | `/api/sessions/{id}` | 删除会话 |
| GET | `/api/sessions/{id}/messages` | 获取会话历史消息 |
| DELETE | `/api/sessions/{id}/messages?from_index=N` | 截断消息（编辑/重新生成用） |
| PUT | `/api/sessions/{id}/system_prompt` | 设置 AI 人设 |
| GET | `/api/sessions/{id}/system_prompt` | 读取 AI 人设 |
| GET | `/api/documents` | 列出知识库文档 |
| POST | `/api/documents` | 添加文档：`{filename, content}` |

## 项目结构

```
chatbot/
├── main.py              # FastAPI 后端：API 路由、SSE 流式、RAG 注入
├── storage.py           # SQLite 持久化（会话/消息，线程安全）
├── rag.py               # 本地知识库：分块、分词、BM25 检索
├── config.py            # 配置（.env 加载、默认绑定 127.0.0.1）
├── docs/                # 知识库文档目录（.txt / .md）
├── tests/               # pytest 测试
├── static/
│   ├── index.html
│   ├── js/app.js
│   └── css/style.css
├── Dockerfile
└── render.yaml          # Render 部署蓝图
```

## 部署到 Render（免费）

本仓库已包含 `render.yaml`。在 [Render Dashboard](https://dashboard.render.com/blueprints) 选择 Blueprint 并填入本仓库地址即可；首次部署时按提示设置 `LLM_API_KEY` 环境变量（不会写进仓库）。

## 安全说明

- API Key 只存在于 `.env` / 环境变量中；`.env`、`*.db`、`sessions.json` 均已 gitignore。
- 历史版本曾误提交过 `.env`，已通过重写历史清除；**请前往 DeepSeek 控制台轮换 API Key**，确保泄露的旧 Key 已失效。
- Markdown 渲染经 DOMPurify 消毒，降低 prompt 注入导致的 XSS 风险。

## License

MIT
