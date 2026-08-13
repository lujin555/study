# ChatBot

基于 DeepSeek 大模型的 AI 聊天应用，FastAPI 后端 + 原生前端，支持多轮对话、流式输出、会话管理。

## 功能特性

- **流式对话**：SSE 实时推送，打字光标动画，可随时中止生成
- **多会话管理**：新建/切换/删除会话，JSON 文件持久化，重启不丢失
- **智能标题**：新会话首次对话后自动调用大模型生成 ≤10 字中文标题
- **消息编辑**：点击用户消息旁的编辑按钮，回填输入框，删除该消息及后续内容后重新发送
- **重新生成**：点击 AI 回复旁的按钮，用相同上下文重新生成回答
- **AI 人设**：顶部齿轮按钮可自定义系统提示词，让 AI 扮演任意角色（毒舌审查员、温柔老师等）
- **Markdown 渲染**：标题、列表、代码块（highlight.js 高亮）、表格、引用
- **深色/浅色主题**：一键切换，自动跟随系统偏好
- **响应式布局**：移动端折叠侧边栏，适配手机和桌面

## 项目结构

```
chatbot/
├── main.py              # FastAPI 后端（API 路由、SSE 流式、会话管理）
├── config.py            # 配置（从 .env 加载 API Key / Base URL / Model）
├── requirements.txt     # Python 依赖
├── .env                 # 环境变量（不提交到 Git）
├── .gitignore
├── sessions.json        # 会话数据持久化（运行时生成）
└── static/
    ├── index.html       # 前端页面
    ├── js/
    │   └── app.js       # 前端逻辑（会话管理、流式读取、Markdown）
    └── css/
        └── style.css    # 样式（主题变量、聊天气泡、响应式）
```

## 快速开始

### 1. 安装依赖

```
pip install -r requirements.txt
```

### 2. 配置环境变量

在项目根目录创建 `.env` 文件：

```
LLM_API_KEY=你的DeepSeek_API_Key
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_MODEL=deepseek-chat
```

> 兼容 OpenAI 协议，换成其他模型的 API Key 和 Base URL 也能用。

### 3. 启动

```
python main.py
```

浏览器打开 `http://localhost:8082` 即可使用。

## API 接口

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/chat` | 流式对话（SSE），支持多轮上下文 |
| GET | `/api/sessions` | 获取会话列表 |
| POST | `/api/sessions` | 创建新会话 |
| DELETE | `/api/sessions/{id}` | 删除会话 |
| GET | `/api/sessions/{id}/messages` | 获取会话历史消息 |
| DELETE | `/api/sessions/{id}/messages?from_index=N` | 截断消息（编辑/重生成用） |
| PUT | `/api/sessions/{id}/system_prompt` | 设置 AI 人设 |
| GET | `/api/sessions/{id}/system_prompt` | 读取 AI 人设 |

## 技术栈

| 层 | 技术 |
|------|------|
| 后端框架 | FastAPI + Uvicorn |
| AI 接口 | OpenAI 兼容协议（DeepSeek） |
| 前端 | 原生 HTML / CSS / JavaScript |
| Markdown | marked.js |
| 代码高亮 | highlight.js |
| 数据持久化 | JSON 文件 |

## License

MIT
