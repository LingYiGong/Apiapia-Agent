<p align="center">
  <a href="README.md"><b>English</b></a> · <a href="README.zh-CN.md">简体中文</a> · <a href="README.zh-TW.md">繁體中文</a> · <a href="README.ja.md">日本語</a>
</p>

<p align="center">
  <img src="icons/apiapia-logo.svg" alt="Apiapia AI Logo" width="620">
</p>

<p align="center">
  <strong>Personal AI Assistant with Long-Term Memory</strong>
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

## 🐱 About Apiapia

<p align="center">
  <img src="icons/apiapia-real.jpg" alt="The real cat Apiapia" width="200" style="border-radius: 24px; margin: 0 8px;" />
  <img src="icons/apiapia-app-icon.jpg" alt="Apiapia App icon" width="200" style="border-radius: 24px; margin: 0 8px;" />
  <img src="icons/apiapia-avatar-circle.png" alt="Apiapia brand avatar" width="200" style="border-radius: 50%; margin: 0 8px;" />
</p>

**Apiapia** is inspired by a real tabby cat with emerald eyes, pairing everyday companionship with long-term vector memory (Mem0 OSS + pgvector) and multi-model reasoning so you never have to re-introduce yourself across sessions or devices.

---

## ✨ Key Features

- 🧠 **Long-Term Vector Memory**: Automated fact extraction and recall via Mem0 OSS 2.2.1 + pgvector, with semantic search, inline edits, and JSON export.
- 🌐 **Autonomous Web Search**: Decides when to search in real time using Tavily AI (with DuckDuckGo zero-key fallback), multi-query expansion, and inline citations.
- 🤖 **Multi-Model Routing**: Unified adapters for OpenAI, Anthropic Claude (Extended Thinking), Google Gemini, OpenRouter, and local Ollama.
- 🎙️ **Speech & Language Learning**: Whisper STT recording, multi-voice TTS playback, and smart translation with Japanese furigana and verb inflection breakdown.
- 🌍 **4-Language i18n**: Covers UI, backend errors, prompt scaffolding, and memory extraction in English, 简体中文, 繁體中文, and 日本語.
- 📱 **iOS PWA & Responsive UX**: Add to Home Screen support with safe-area layout and 5 mobile tabs.
- 🔒 **Privacy & Security**: JWT user isolation, bcrypt password hashing, and `<untrusted_document>` prompt injection defense.

---

## 🚀 Quick Start & Deployment

### 1. Environment Variables

```bash
cp .env.example .env
```

`POSTGRES_PASSWORD` is the only required variable (`SECRET_KEY` should be replaced in production; `OPENROUTER_API_KEY` and `TAVILY_API_KEY` are optional; `CLOUDFLARE_TUNNEL_TOKEN` is required only for `bash deploy.sh prod`). Omitted variables use defaults in `backend/app/core/config.py` and `docker-compose.yml`.

### 2. Start Services

```bash
# Local / test (postgres + backend + frontend)
docker compose up --build -d postgres backend frontend

# Production release:
# 1) On Windows, run build_release.bat to generate release/apiapia.zip + release/deploy.sh
# 2) On the server, run: bash deploy.sh prod
```

### 3. Access

- **Web UI**: `http://localhost:3000`
- **Swagger API Docs**: `http://localhost:8000/docs`
- **Health Check**: `http://localhost:8000/api/health`

---

## 🛠️ Local Development

```bash
# Frontend (http://localhost:3000)
cd frontend && npm install && npm run dev

# Backend (http://localhost:8000; requires PostgreSQL with pgvector: docker compose up postgres -d)
cd backend && python -m venv venv && source venv/bin/activate
pip install -r requirements.txt && uvicorn app.main:app --reload --port 8000
```

---

## 🏗️ Architecture

`Next.js 14 (React + TS)` → `FastAPI (Python 3.12)` → `LLM Providers` / `Mem0 (pgvector)` / `PostgreSQL 17`

---

## 📱 Page Routes

| Route | Description |
| :--- | :--- |
| `/login` | JWT login & registration with pre-login language switching. |
| `/chat` | Chat workspace with pinned threads, web search, multimodal attachments, and memory sidebar. |
| `/memory` | Vector semantic search, second-precision timestamps, inline edits, and JSON export. |
| `/settings` | 4-language toggle, custom personas, creativity slider, theme switcher, and default models. |
| `/usage` | Token usage & cost breakdown, plus admin conversation auditing. |

---

## 💾 Data Persistence & Backup

Host bind mounts under `../data/`:
- `../data/postgres`: PostgreSQL tables and Mem0 `pgvector` collections.
- `../data/mem0`: Mem0 local history index and consolidation snapshots.
- `../data/media`: Uploaded attachments and generated media.

```bash
# Backup
docker exec -t apiapia_postgres pg_dump -U postgres apiapia > backup_$(date +%Y%m%d).sql

# Restore
cat backup_xxx.sql | docker exec -i apiapia_postgres psql -U postgres -d apiapia
```

---

## 📄 License

- **Code**: [MIT License](LICENSE).
- **Brand & Mascot**: The "Apiapia" name, logos, and artwork in `icons/` and `frontend/public/` are reserved brand assets not covered by MIT.
- **Disclaimer**: Provided for personal assistant and research use; users must comply with third-party API Terms of Service. Authors assume no liability for API charges or data loss.
