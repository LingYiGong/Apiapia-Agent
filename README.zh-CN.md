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
  <img src="https://img.shields.io/badge/iOS%20PWA-Ready-007AFF?style=flat-square&logo=apple" alt="iOS PWA">
  <img src="https://img.shields.io/badge/Docker-Compose-2496ED?style=flat-square&logo=docker" alt="Docker">
  <img src="https://img.shields.io/badge/i18n-4%20languages-006466?style=flat-square" alt="i18n">
  <img src="https://img.shields.io/badge/PRs-welcome-brightgreen?style=flat-square" alt="PRs Welcome">
</p>

---

## 🐱 关于 Apiapia（品牌故事与设计灵感）

> “她有一双清澈如绿宝石般的眼睛，安静地趴在键盘旁陪伴着日夜；而现在，她化身为你数字世界里永不忘事的智慧助理。”

<p align="center">
  <img src="icons/apiapia-real.jpg" alt="真实猫咪 Apiapia" width="220" style="border-radius: 24px; box-shadow: 0 8px 24px rgba(0,0,0,0.12); margin: 0 10px;" />
  <img src="icons/apiapia-app-icon.jpg" alt="Apiapia App 图标" width="220" style="border-radius: 24px; box-shadow: 0 8px 24px rgba(0,0,0,0.12); margin: 0 10px;" />
  <img src="icons/apiapia-avatar-circle.png" alt="Apiapia 品牌头像" width="220" style="border-radius: 50%; box-shadow: 0 8px 24px rgba(0,0,0,0.12); margin: 0 10px;" />
</p>

<p align="center">
  <em>图左：原型小猫真实生活照 · 图中：iOS 原生质感 Web App 图标 · 图右：站内品牌圆形头像</em>
</p>

**Apiapia** 的原型是一只真实存在、有着可爱虎斑花纹与碧绿双眸的家养猫咪。在日常生活中，猫咪用敏锐的直觉和长久的陪伴给予家人温暖与安心；在 **Apiapia 助理系统** 中，这份陪伴被赋予了前沿 AI 的长期记忆与逻辑推理能力：

- **永不遗忘的温度**：不同于常规大模型每次开启新对话就“失忆”的局限，Apiapia 借助自主向量记忆引擎（Mem0 OSS + pgvector），将你的工作偏好、生活习惯与事实碎片默默珍藏。
- **越聊越懂你**：跨设备、跨时间段自动召回关联事实，无需反复自报家门，交流如同与相识已久的老友交谈般默契顺畅。
- **全端优雅呈现**：精心手绘猫咪品牌标识，针对移动端与桌面端进行全套视觉适配，兼具科技质感与亲和力。

---

## ✨ 核心特性

- 🧠 **长期记忆系统（Mem0 OSS 2.2.1 + pgvector）**：全自动提取并召回事实记忆，具备倒序精准时间戳、语义检索、行内编辑与一键 JSON 导出功能。
- 🌐 **全模型智能全自动联网检索（Web Search）**：自主研判时效性需求，支持 Tavily AI 原生检索与 DuckDuckGo 零配置免 Key 降级，提供多词并发与行内来源实时引用。
- 🤖 **多厂商大模型无缝路由**：统一适配 OpenAI、Anthropic Claude（支持 Extended Thinking）、Google Gemini、OpenRouter、本地 Ollama，统一切换且不丢记忆。
- 🎙️ **全栈语音与智能翻译教学**：基于 OpenRouter 提供麦克风 Whisper 实时转写（STT）与多音色朗读（TTS）；支持带日语振假名注音和动词变形拆解的智能互译。
- 🌍 **零第三方依赖的四语国际化 (i18n)**：全自研轻量框架，前端 UI、后端错误、AI 提示词骨架、记忆抽取四层同源适配简体中文 / 繁體中文 / English / 日本語。
- 📱 **原生级 iOS PWA 与全端响应式**：支持 Safari 一键「添加到主屏幕」全屏沉浸运行，内置全套 Retina/Maskable 图标体系与移动端 5 大独立页签。
- 🔒 **企业级安全与隐私隔离**：服务端强校验 JWT `user_id`、安全密码哈希，记忆与外链上下文采用 `<untrusted_document>` 防提示词注入。

---

## 🚀 快速开始与一键部署

项目已实现全面容器化。使用 Docker Compose 即可在云服务器或本地机器上启动：

### 1. 配置环境变量

从模板复制环境变量文件：

```bash
cp .env.example .env
```

打开 `.env` 文件，**唯一必填项为 `POSTGRES_PASSWORD`**（未列出的变量会自动使用 `backend/app/core/config.py` 与 `docker-compose.yml` 中的默认值）：

```env
POSTGRES_PASSWORD=your_secure_password_here
SECRET_KEY=replace-with-a-random-secret-key
# 可选：OpenRouter 统一凭证（对话、记忆、生图、视频、语音）与 Tavily 搜索
OPENROUTER_API_KEY=
TAVILY_API_KEY=
# 仅 `bash deploy.sh prod` 模式必填
CLOUDFLARE_TUNNEL_TOKEN=
```

### 2. 启动 Docker 服务与发布部署

```bash
# 本地 / 测试启动（启动 postgres + backend + frontend）
docker compose up --build -d postgres backend frontend

# 正式发布部署：
# 1) Windows 下运行 build_release.bat 生成 release/apiapia.zip + release/deploy.sh
# 2) 上传到服务器后执行：bash deploy.sh prod
```

`docker-compose.yml` 中定义了四个服务：
- `postgres`: 带有 `pgvector` 扩展的 PostgreSQL 17 容器。
- `backend`: FastAPI 后端服务（自动完成数据表结构同步与 Mem0 初始化）。
- `frontend`: Next.js 独立运行容器（监听 `3000` 端口，本地与 `test` 模式启动）。
- `cloudflared`: Cloudflare Tunnel 隧道容器（`bash deploy.sh prod` 正式模式启动，前端托管于 Cloudflare）。

### 3. 访问应用

- **Web 界面**：`http://localhost:3000`
- **后端 API 文档 (Swagger)**：`http://localhost:8000/docs`
- **健康检查接口**：`http://localhost:8000/api/health`

---

## 🛠️ 本地开发指南

如果您希望在本地进行二次开发或调试代码：

### 前端开发 (Next.js)

```bash
cd frontend
npm install # 或 pnpm install
npm run dev
```
前端开发服务器将启动在 `http://localhost:3000`。

### 后端开发 (FastAPI)

```bash
cd backend
python -m venv venv
source venv/bin/activate  # Windows: .\venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
> **提示**：本地单独运行后端需确保已启动带 pgvector 的 PostgreSQL 实例（可通过单独运行 `docker compose up postgres -d` 提供）。

---

## 🏗️ 架构设计

```text
                         Browser / iOS Safari Web App
                                     │
                                     ▼
                            ┌─────────────────┐
                            │     Next.js     │ (Port 3000)
                            │ React + TS 前端 │
                            └────────┬────────┘
                                     │ HTTP / SSE
                                     ▼
                            ┌─────────────────┐
                            │     FastAPI     │ (Port 8000)
                            │   Python 后端   │
                            └────────┬────────┘
                                     │
                   ┌─────────────────┼─────────────────┐
                   │                 │                 │
                   ▼                 ▼                 ▼
                LLM Layer         Mem0 Layer       PostgreSQL
                   │                 │                 │
            ┌──────┼──────┐          │           ┌─────┴─────┐
            ▼      ▼      ▼          ▼           ▼           ▼
           GPT   Claude  Gemini   pgvector    Chat Logs    Users
                                     │
                                     ▼
                              Long-term Memory
```

---

## 📱 核心功能与页面路径

| 页面路由 | 功能说明 |
| :--- | :--- |
| `/login` | 现代化登录与注册，基于安全哈希与 JWT 令牌认证，顶栏支持未登录状态语言切换。 |
| `/chat` | 核心对话界面。置顶排序、全网实时检索、多模态附件上传、SSE 流式打字机渲染及关联记忆面板。 |
| `/memory` | **记忆库管理**。单列自适应列表展示、时间精确到秒、语义向量搜索、行内编辑与 **JSON 一键导出**。 |
| `/settings` | 偏好设置。四语切换、人设风格、连续创意度滑块、外观主题切换及默认对话/语音模型配置。 |
| `/usage` | **用量与成本审计看板**。统计多模型调用明细、Token 消耗分布，管理员支持多用户会话审计。 |

---

## 💾 数据持久化与备份

`docker-compose.yml` 通过宿主机目录挂载（`../data/`）持久化运行数据：
- `../data/postgres`（`/var/lib/postgresql/data`）：PostgreSQL 核心数据表与 Mem0 `pgvector` 向量库。
- `../data/mem0`（`/app/data/mem0`）：Mem0 本地历史索引与记忆整理快照。
- `../data/media`（`/app/data/media`）：对话上传附件与生成的媒体文件。

数据备份示例命令：
```bash
docker exec -t apiapia_postgres pg_dump -U postgres apiapia > backup_$(date +%Y%m%d).sql
```

数据还原示例命令：
```bash
cat backup_xxx.sql | docker exec -i apiapia_postgres psql -U postgres -d apiapia
```

---

## 🤝 参与贡献

欢迎提交 Issue 与 Pull Request！
1. Fork 本仓库并新建分支（例如：`feature/amazing-feature`）。
2. 提交您的修改并确保代码风格整洁。
3. 发起 Pull Request，详细描述修改的内容与验证结果。

---

## 📄 开源许可证与商标声明

- **代码开源协议**：本项目代码采用 [MIT License](LICENSE) 授权。
- **品牌与吉祥物版权声明**：「Apiapia」品牌名称、官方 Logo、小猫吉祥物形象及 `icons/` 与 `frontend/public/` 目录下的所有原创美术设计资产保留所有权利，不属于 MIT 授权范围。未经原作者事先书面同意，不得将上述素材直接用于商业品牌宣传或冒用官方名义。

---

## ⚠️ 免责声明

1. 本项目仅供学习研究、技术交流与个人日常助理使用。
2. 用户在配置并调用任何第三方模型服务（如 OpenAI、Anthropic、OpenRouter、Tavily 等）时，须自行确保遵守该服务商的使用条款（Terms of Service）与所在地相关法律法规。
3. 开发者不对因使用本系统产生的任何直接或间接法律责任、API 资费扣费或数据损失承担责任。
