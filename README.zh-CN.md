<p align="center">
  <a href="README.md">English</a> · <a href="README.zh-CN.md"><b>简体中文</b></a> · <a href="README.zh-TW.md">繁體中文</a> · <a href="README.ja.md">日本語</a>
</p>

<p align="center">
  <img src="icons/apiapia-logo.svg" alt="Apiapia AI Logo" width="620">
</p>

<p align="center">
  <strong>一只有长期记忆的智能猫咪助理 · Personal AI Assistant with Long-Term Memory</strong>
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue?style=flat-square" alt="License"></a>
  <img src="https://img.shields.io/badge/Next.js-14%20(React%2018)-black?style=flat-square&logo=next.js" alt="Next.js">
  <img src="https://img.shields.io/badge/FastAPI-Python%203.12-009688?style=flat-square&logo=fastapi" alt="FastAPI">
  <img src="https://img.shields.io/badge/Mem0%20OSS-2.2.1-orange?style=flat-square" alt="Mem0">
  <img src="https://img.shields.io/badge/PostgreSQL-17%20(pgvector)-336791?style=flat-square&logo=postgresql" alt="PostgreSQL">
  <img src="https://img.shields.io/badge/Docker-Compose-2496ED?style=flat-square&logo=docker" alt="Docker">
</p>

---

## 🐱 关于 Apiapia

<p align="center">
  <img src="icons/apiapia-real.jpg" alt="真实猫咪 Apiapia" width="200" style="border-radius: 24px; margin: 0 8px;" />
  <img src="icons/apiapia-app-icon.jpg" alt="Apiapia App 图标" width="200" style="border-radius: 24px; margin: 0 8px;" />
  <img src="icons/apiapia-avatar-circle.png" alt="Apiapia 品牌头像" width="200" style="border-radius: 50%; margin: 0 8px;" />
</p>

**Apiapia** 的原型是一只拥有碧绿双眸的真实虎斑猫，将日常陪伴与长期向量记忆（Mem0 OSS + pgvector）及多模型推理结合，让你无需在每次新对话中重复自我介绍。

---

## ✨ 核心特性

- 🧠 **长期向量记忆**：基于 Mem0 OSS 2.2.1 + pgvector 自动提取并召回事实，支持语义搜索、行内编辑与 JSON 导出。
- 🌐 **自主联网搜索**：智能判断时效性需求，支持 Tavily AI（及 DuckDuckGo 免 Key 降级）、多词并发检索与行内引用。
- 🤖 **多厂商模型路由**：统一适配 OpenAI、Anthropic Claude（支持 Extended Thinking）、Google Gemini、OpenRouter 与本地 Ollama。
- 🎙️ **语音与语言教学**：Whisper 语音转写（STT）、多音色朗读（TTS），以及带日语振假名与动词变形拆解的智能翻译。
- 🌍 **四语国际化 (i18n)**：覆盖前端 UI、后端报错、提示词骨架与记忆抽取（简体中文 / 繁體中文 / English / 日本語）。
- 📱 **iOS PWA 与响应式布局**：支持 Safari「添加到主屏幕」沉浸运行，适配安全区与移动端 5 大页签。
- 🔒 **安全与隐私隔离**：JWT 用户隔离、bcrypt 密码哈希与 `<untrusted_document>` 防提示词注入。

---

## 🚀 快速开始与部署

### 1. 配置环境变量

```bash
cp .env.example .env
```

`POSTGRES_PASSWORD` 为唯一必填项（生产环境请替换 `SECRET_KEY`；`OPENROUTER_API_KEY` 与 `TAVILY_API_KEY` 可选；`CLOUDFLARE_TUNNEL_TOKEN` 仅 `bash deploy.sh prod` 模式必填）。未列出的变量使用 `backend/app/core/config.py` 与 `docker-compose.yml` 中的默认值。

### 2. 启动服务

```bash
# 本地 / 测试启动（postgres + backend + frontend）
docker compose up --build -d postgres backend frontend

# 正式发布部署：
# 1) Windows 下运行 build_release.bat 生成 release/apiapia.zip + release/deploy.sh
# 2) 上传到服务器后执行：bash deploy.sh prod
```

### 3. 访问入口

- **Web 界面**：`http://localhost:3000`
- **Swagger API 文档**：`http://localhost:8000/docs`
- **健康检查**：`http://localhost:8000/api/health`

---

## 🛠️ 本地开发

```bash
# 前端（http://localhost:3000）
cd frontend && npm install && npm run dev

# 后端（http://localhost:8000；需先启动带 pgvector 的 PostgreSQL：docker compose up postgres -d）
cd backend && python -m venv venv && source venv/bin/activate
pip install -r requirements.txt && uvicorn app.main:app --reload --port 8000
```

---

## 🏗️ 架构

`Next.js 14 (React + TS)` → `FastAPI (Python 3.12)` → `LLM Providers` / `Mem0 (pgvector)` / `PostgreSQL 17`

---

## 📱 页面路由

| 页面路由 | 功能说明 |
| :--- | :--- |
| `/login` | JWT 登录与注册，支持未登录状态语言切换。 |
| `/chat` | 核心对话工作区，支持置顶、联网检索、多模态附件与关联记忆面板。 |
| `/memory` | 向量语义搜索、精确到秒的时间戳、行内编辑与 JSON 一键导出。 |
| `/settings` | 四语切换、人设风格、创意度滑块、主题切换与默认模型配置。 |
| `/usage` | Token 用量与成本明细看板，管理员支持多用户会话审计。 |

---

## 💾 数据持久化与备份

宿主机挂载目录位于 `../data/`：
- `../data/postgres`：PostgreSQL 数据表与 Mem0 `pgvector` 向量库。
- `../data/mem0`：Mem0 本地历史索引与记忆整理快照。
- `../data/media`：上传附件与生成的媒体文件。

```bash
# 备份
docker exec -t apiapia_postgres pg_dump -U postgres apiapia > backup_$(date +%Y%m%d).sql

# 还原
cat backup_xxx.sql | docker exec -i apiapia_postgres psql -U postgres -d apiapia
```

---

## 📄 开源协议

- **代码协议**：[MIT License](LICENSE)。
- **品牌与吉祥物**：「Apiapia」名称、Logo 及 `icons/`、`frontend/public/` 中的美术资产保留所有权利，不在 MIT 授权范围内。
- **免责声明**：仅供学习研究与个人助理使用，使用第三方 API 须遵守对应服务条款；开发者不对 API 资费或数据损失承担责任。
