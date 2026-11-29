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
  <img src="https://img.shields.io/badge/iOS%20PWA-Ready-007AFF?style=flat-square&logo=apple" alt="iOS PWA">
  <img src="https://img.shields.io/badge/Docker-Compose-2496ED?style=flat-square&logo=docker" alt="Docker">
  <img src="https://img.shields.io/badge/i18n-4%20languages-006466?style=flat-square" alt="i18n">
  <img src="https://img.shields.io/badge/PRs-welcome-brightgreen?style=flat-square" alt="PRs Welcome">
</p>

---

## 🐱 關於 Apiapia（品牌故事與設計靈感）

> 「她有一雙清澈如綠寶石般的眼睛，安靜地趴在鍵盤旁陪伴著日夜；而現在，她化身為你數位世界裡永不忘事的智慧助理。」

<p align="center">
  <img src="icons/apiapia-real.jpg" alt="真實貓咪 Apiapia" width="220" style="border-radius: 24px; box-shadow: 0 8px 24px rgba(0,0,0,0.12); margin: 0 10px;" />
  <img src="icons/apiapia-app-icon.jpg" alt="Apiapia App 圖示" width="220" style="border-radius: 24px; box-shadow: 0 8px 24px rgba(0,0,0,0.12); margin: 0 10px;" />
  <img src="icons/apiapia-avatar-circle.png" alt="Apiapia 品牌頭像" width="220" style="border-radius: 50%; box-shadow: 0 8px 24px rgba(0,0,0,0.12); margin: 0 10px;" />
</p>

<p align="center">
  <em>圖左：原型小貓真實生活照 · 圖中：iOS 原生質感 Web App 圖示 · 圖右：站內品牌圓形頭像</em>
</p>

**Apiapia** 的原型是一隻真實存在、有著可愛虎斑花紋與碧綠雙眸的家養貓咪。在日常生活中，貓咪用敏銳的直覺和長久的陪伴給予家人溫暖與安心；在 **Apiapia 助理系統** 中，這份陪伴被賦予了前沿 AI 的長期記憶與邏輯推理能力：

- **永不遺忘的溫度**：不同於常規大模型每次開啟新對話就「失憶」的局限，Apiapia 借助自主向量記憶引擎（Mem0 OSS + pgvector），將你的工作偏好、生活習慣與事實碎片默默珍藏。
- **越聊越懂你**：跨裝置、跨時間段自動召回關聯事實，無需反覆自報家門，交流如同與相識已久的老友交談般默契順暢。
- **全端優雅呈現**：精心手繪貓咪品牌標識，針對行動端與桌面端進行全套視覺適配，兼具科技質感與親和力。

---

## ✨ 核心特性

- 🧠 **長期記憶系統（Mem0 OSS 2.2.1 + pgvector）**：全自動提取並召回事實記憶，具備倒序精準時間戳、語意檢索、行內編輯與一鍵 JSON 匯出功能。
- 🌐 **全模型智能全自動聯網檢索（Web Search）**：自主研判時效性需求，支援 Tavily AI 原生檢索與 DuckDuckGo 零配置免 Key 降級，提供多詞並發與行內來源即時引用。
- 🤖 **多廠商大模型無縫路由**：統一適配 OpenAI、Anthropic Claude（支援 Extended Thinking）、Google Gemini、OpenRouter、本地 Ollama，統一切換且不丟記憶。
- 🎙️ **全端語音與智慧翻譯教學**：基於 OpenRouter 提供麥克風 Whisper 即時轉寫（STT）與多音色朗讀（TTS）；支援帶日語假名標註和動詞變形拆解的智能互譯。
- 🌍 **零第三方依賴的四語國際化 (i18n)**：全自研輕量框架，前端 UI、後端錯誤、AI 提示詞骨幹、記憶抽取四層同源適配簡體中文 / 繁體中文 / English / 日本語。
- 📱 **原生級 iOS PWA 與全端響應式**：支援 Safari 一鍵「加入主畫面」全螢幕沉浸執行，內建全套 Retina/Maskable 圖示體系與行動端 5 大獨立標籤頁。
- 🔒 **企業級安全與隱私隔離**：伺服器端強校驗 JWT `user_id`、安全密碼雜湊，記憶與外鏈上下文採用 `<untrusted_document>` 防提示詞注入。

---

## 🚀 快速開始與一鍵部署

專案已實現全面容器化。使用 Docker Compose 即可在雲端伺服器或本地機器上啟動：

### 1. 配置環境變數

從範本複製環境變數檔案：

```bash
cp .env.example .env
```

打開 `.env` 檔案，**唯一必填項為 `POSTGRES_PASSWORD`**（未列出的變數會自動使用 `backend/app/core/config.py` 與 `docker-compose.yml` 中的預設值）：

```env
POSTGRES_PASSWORD=your_secure_password_here
SECRET_KEY=replace-with-a-random-secret-key
# 可選：OpenRouter 統一憑證（對話、記憶、生圖、影片、語音）與 Tavily 搜尋
OPENROUTER_API_KEY=
TAVILY_API_KEY=
# 僅 `bash deploy.sh prod` 模式必填
CLOUDFLARE_TUNNEL_TOKEN=
```

### 2. 啟動 Docker 服務與發佈部署

```bash
# 本機 / 測試啟動（啟動 postgres + backend + frontend）
docker compose up --build -d postgres backend frontend

# 正式發佈部署：
# 1) Windows 下執行 build_release.bat 產生 release/apiapia.zip + release/deploy.sh
# 2) 上傳到伺服器後執行：bash deploy.sh prod
```

`docker-compose.yml` 中定義了四個服務：
- `postgres`: 帶有 `pgvector` 擴充套件的 PostgreSQL 17 容器。
- `backend`: FastAPI 後端服務（自動完成資料表結構同步與 Mem0 初始化）。
- `frontend`: Next.js 獨立執行容器（監聽 `3000` 連接埠，本機與 `test` 模式啟動）。
- `cloudflared`: Cloudflare Tunnel 隧道容器（`bash deploy.sh prod` 正式模式啟動，前端託管於 Cloudflare）。

### 3. 存取應用

- **Web 介面**：`http://localhost:3000`
- **後端 API 文件 (Swagger)**：`http://localhost:8000/docs`
- **健康檢查介面**：`http://localhost:8000/api/health`

---

## 🛠️ 本地開發指南

如果您希望在本地進行二次開發或除錯程式碼：

### 前端開發 (Next.js)

```bash
cd frontend
npm install # 或 pnpm install
npm run dev
```
前端開發伺服器將啟動在 `http://localhost:3000`。

### 後端開發 (FastAPI)

```bash
cd backend
python -m venv venv
source venv/bin/activate  # Windows: .\venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
> **提示**：本地單獨執行後端需確保已啟動帶 pgvector 的 PostgreSQL 實例（可透過單獨執行 `docker compose up postgres -d` 提供）。

---

## 🏗️ 架構設計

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
                            │   Python 後端   │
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

## 📱 核心功能與頁面路徑

| 頁面路由 | 功能說明 |
| :--- | :--- |
| `/login` | 現代化登入與註冊，基於安全雜湊與 JWT 權杖認證，頂欄支援未登入狀態語言切換。 |
| `/chat` | 核心對話介面。置頂排序、全網即時檢索、多模態附件上傳、SSE 串流打字機渲染及關聯記憶面板。 |
| `/memory` | **記憶庫管理**。單列自適應清單展示、時間精確到秒、語意向量搜尋、行內編輯與 **JSON 一鍵匯出**。 |
| `/settings` | 偏好設定。四語切換、人設風格、連續創意度滑塊、外觀主題切換及預設對話/語音模型配置。 |
| `/usage` | **用量與成本審計看板**。統計多模型呼叫明細、Token 消耗分布，管理員支援多使用者會話審計。 |

---

## 💾 資料持久化與備份

`docker-compose.yml` 透過主機目錄掛載（`../data/`）持久化執行資料：
- `../data/postgres`（`/var/lib/postgresql/data`）：PostgreSQL 核心資料表與 Mem0 `pgvector` 向量庫。
- `../data/mem0`（`/app/data/mem0`）：Mem0 本地歷史索引與記憶整理快照。
- `../data/media`（`/app/data/media`）：對話上傳附件與產生的媒體檔案。

資料備份範例命令：
```bash
docker exec -t apiapia_postgres pg_dump -U postgres apiapia > backup_$(date +%Y%m%d).sql
```

資料還原範例命令：
```bash
cat backup_xxx.sql | docker exec -i apiapia_postgres psql -U postgres -d apiapia
```

---

## 🤝 參與貢獻

歡迎提交 Issue 與 Pull Request！
1. Fork 本倉庫並新建分支（例如：`feature/amazing-feature`）。
2. 提交您的修改並確保程式碼風格整潔。
3. 發起 Pull Request，詳細描述修改的內容與驗證結果。

---

## 📄 開源許可證與商標聲明

- **程式碼開源協議**：本專案程式碼採用 [MIT License](LICENSE) 授權。
- **品牌與吉祥物版權聲明**：「Apiapia」品牌名稱、官方 Logo、小貓吉祥物形象及 `icons/` 與 `frontend/public/` 目錄下的所有原創美術設計資產保留所有權利，不屬於 MIT 授權範圍。未經原作者事先書面同意，不得將上述素材直接用於商業品牌宣傳或冒用官方名義。

---

## ⚠️ 免責聲明

1. 本專案僅供學習研究、技術交流與個人日常助理使用。
2. 使用者在配置並呼叫任何第三方模型服務（如 OpenAI、Anthropic、OpenRouter、Tavily 等）時，須自行確保遵守該服務商的使用條款（Terms of Service）與所在地相關法律法規。
3. 開發者不對因使用本系統產生的任何直接或間接法律責任、API 資費扣費或資料損失承擔責任。