<p align="center">
  <a href="README.md">English</a> · <a href="README.zh-CN.md">简体中文</a> · <a href="README.zh-TW.md"><b>繁體中文</b></a> · <a href="README.ja.md">日本語</a>
</p>

<p align="center">
  <img src="icons/apiapia-logo.svg" alt="Apiapia AI Logo" width="620">
</p>

<p align="center">
  <strong>一隻有長期記憶的智能貓咪助理 · Personal AI Assistant with Long-Term Memory</strong>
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

## 🐱 關於 Apiapia

<p align="center">
  <img src="icons/apiapia-real.jpg" alt="真實貓咪 Apiapia" width="200" style="border-radius: 24px; margin: 0 8px;" />
  <img src="icons/apiapia-app-icon.jpg" alt="Apiapia App 圖示" width="200" style="border-radius: 24px; margin: 0 8px;" />
  <img src="icons/apiapia-avatar-circle.png" alt="Apiapia 品牌頭像" width="200" style="border-radius: 50%; margin: 0 8px;" />
</p>

**Apiapia** 的原型是一隻擁有碧綠雙眸的真實虎斑貓，將日常陪伴與長期向量記憶（Mem0 OSS + pgvector）及多模型推理結合，讓你無需在每次新對話中重複自我介紹。

---

## ✨ 核心特性

- 🧠 **長期向量記憶**：基於 Mem0 OSS 2.2.1 + pgvector 自動提取並召回事實，支援語意搜尋、行內編輯與 JSON 匯出。
- 🌐 **自主聯網搜尋**：智能判斷時效性需求，支援 Tavily AI（及 DuckDuckGo 免 Key 降級）、多詞並發檢索與行內引用。
- 🤖 **多廠商模型路由**：統一適配 OpenAI、Anthropic Claude（支援 Extended Thinking）、Google Gemini、OpenRouter 與本地 Ollama。
- 🎙️ **語音與語言教學**：Whisper 語音轉寫（STT）、多音色朗讀（TTS），以及帶日語假名標註與動詞變形拆解的智能翻譯。
- 🌍 **四語國際化 (i18n)**：涵蓋前端 UI、後端報錯、提示詞骨架與記憶抽取（繁體中文 / 简体中文 / English / 日本語）。
- 📱 **iOS PWA 與響應式版面**：支援 Safari「加入主畫面」沉浸執行，適配安全區域與行動端 5 大標籤頁。
- 🔒 **安全與隱私隔離**：JWT 使用者隔離、bcrypt 密碼雜湊與 `<untrusted_document>` 防提示詞注入。

---

## 🚀 快速開始與部署

### 1. 配置環境變數

```bash
cp .env.example .env
```

`POSTGRES_PASSWORD` 為唯一必填項（正式環境請替換 `SECRET_KEY`；`OPENROUTER_API_KEY` 與 `TAVILY_API_KEY` 可選；`CLOUDFLARE_TUNNEL_TOKEN` 僅 `bash deploy.sh prod` 模式必填）。未列出的變數使用 `backend/app/core/config.py` 與 `docker-compose.yml` 中的預設值。

### 2. 啟動服務

```bash
# 本機 / 測試啟動（postgres + backend + frontend）
docker compose up --build -d postgres backend frontend

# 正式發佈部署：
# 1) Windows 下執行 build_release.bat 產生 release/apiapia.zip + release/deploy.sh
# 2) 上傳到伺服器後執行：bash deploy.sh prod
```

### 3. 存取入口

- **Web 介面**：`http://localhost:3000`
- **Swagger API 文件**：`http://localhost:8000/docs`
- **健康檢查**：`http://localhost:8000/api/health`

---

## 🛠️ 本地開發

```bash
# 前端（http://localhost:3000）
cd frontend && npm install && npm run dev

# 後端（http://localhost:8000；需先啟動帶 pgvector 的 PostgreSQL：docker compose up postgres -d）
cd backend && python -m venv venv && source venv/bin/activate
pip install -r requirements.txt && uvicorn app.main:app --reload --port 8000
```

---

## 🏗️ 架構

`Next.js 14 (React + TS)` → `FastAPI (Python 3.12)` → `LLM Providers` / `Mem0 (pgvector)` / `PostgreSQL 17`

---

## 📱 頁面路由

| 頁面路由 | 功能說明 |
| :--- | :--- |
| `/login` | JWT 登入與註冊，支援未登入狀態語言切換。 |
| `/chat` | 核心對話工作區，支援置頂、聯網檢索、多模態附件與關聯記憶面板。 |
| `/memory` | 向量語意搜尋、精確到秒的時間戳、行內編輯與 JSON 一鍵匯出。 |
| `/settings` | 四語切換、人設風格、創意度滑塊、主題切換與預設模型配置。 |
| `/usage` | Token 用量與成本明細看板，管理員支援多使用者會話審計。 |

---

## 💾 資料持久化與備份

主機掛載目錄位於 `../data/`：
- `../data/postgres`：PostgreSQL 資料表與 Mem0 `pgvector` 向量庫。
- `../data/mem0`：Mem0 本地歷史索引與記憶整理快照。
- `../data/media`：上傳附件與產生的媒體檔案。

```bash
# 備份
docker exec -t apiapia_postgres pg_dump -U postgres apiapia > backup_$(date +%Y%m%d).sql

# 還原
cat backup_xxx.sql | docker exec -i apiapia_postgres psql -U postgres -d apiapia
```

---

## 📄 開源協議

- **程式碼協議**：[MIT License](LICENSE)。
- **品牌與吉祥物**：「Apiapia」名稱、Logo 及 `icons/`、`frontend/public/` 中的美術資產保留所有權利，不在 MIT 授權範圍內。
- **免責聲明**：僅供學習研究與個人助理使用，使用第三方 API 須遵守對應服務條款；開發者不對 API 資費或資料損失承擔責任。
