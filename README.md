<p align="center">
  <a href="README.md"><b>English</b></a> · <a href="README.zh-CN.md">简体中文</a> · <a href="README.zh-TW.md">繁體中文</a> · <a href="README.ja.md">日本語</a>
</p>

<p align="center">
  <img src="icons/apiapia-logo.svg" alt="Apiapia AI Logo" width="620">
</p>

<p align="center">
  <strong>A smart cat assistant with long-term memory · Personal AI Assistant with Long-Term Memory</strong>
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

## 🐱 About Apiapia (Brand Story & Inspiration)

> "She has clear emerald eyes and used to lie quietly beside the keyboard through days and nights; now she has become the ever-remembering assistant in your digital world."

<p align="center">
  <img src="icons/apiapia-real.jpg" alt="The real cat Apiapia" width="220" style="border-radius: 24px; box-shadow: 0 8px 24px rgba(0,0,0,0.12); margin: 0 10px;" />
  <img src="icons/apiapia-app-icon.jpg" alt="Apiapia App icon" width="220" style="border-radius: 24px; box-shadow: 0 8px 24px rgba(0,0,0,0.12); margin: 0 10px;" />
  <img src="icons/apiapia-avatar-circle.png" alt="Apiapia brand avatar" width="220" style="border-radius: 50%; box-shadow: 0 8px 24px rgba(0,0,0,0.12); margin: 0 10px;" />
</p>

<p align="center">
  <em>Left: real-life photo of the original cat · Center: iOS-native Web App icon · Right: circular brand avatar</em>
</p>

**Apiapia** is inspired by a real house cat with lovely tabby markings and emerald eyes. In daily life, cats offer comfort through intuitive empathy and silent companionship. In the **Apiapia Assistant System**, that companionship is paired with cutting-edge long-term vector memory and multi-model reasoning:

- **Warmth that Never Fades**: Unlike conventional LLMs that forget everything on every new session, Apiapia uses its own vector memory engine (Mem0 OSS + pgvector) to treasure your preferences, habits, and factual fragments.
- **Understands You More Over Time**: Cross-device and cross-session automatic recall of relevant facts eliminates repetitive introductions.
- **Polished Across All Form Factors**: Custom-crafted mascot visual system, designed for responsive desktop workflows and iOS/Android mobile screens.

---

## ✨ Key Features

- 🧠 **Vector Long-Term Memory (Mem0 OSS 2.2.1 + pgvector)**: Automated fact extraction and retrieval with second-accurate timestamps, semantic vector search, inline editing, and one-click JSON export.
- 🌐 **Autonomous Real-Time Web Search**: Intelligently decides when to search, supports Tavily AI native search + DuckDuckGo zero-key fallback, multi-query expansion, and inline citation links.
- 🤖 **Universal Multi-Model Routing**: Native adapters for OpenAI, Anthropic Claude (with Extended Thinking), Google Gemini, OpenRouter, and local Ollama — switch models anytime without losing memory.
- 🎙️ **Full-Stack Speech & Language Teaching**: Whisper speech-to-text (STT) recording, multi-voice text-to-speech (TTS), and smart translation with Japanese furigana readings and verb inflection breakdown.
- 🌍 **Zero-Dependency Four-Language i18n**: Lightweight self-developed framework covering UI, backend errors, prompt scaffolding, and memory extraction across English, 简体中文, 繁體中文, and 日本語.
- 📱 **Native-Grade iOS PWA & Mobile UX**: One-tap "Add to Home Screen" standalone immersion, full safe-area compensation, and 5 independent mobile tabs.
- 🔒 **Enterprise-Grade Privacy & Security**: Strict JWT identity isolation, secure password hashing, and `<untrusted_document>` prompt injection defense.

---

## 🚀 Quick Start & One-Click Deployment

The project is fully containerized. Docker Compose starts the stack on a server or local machine:

### 1. Configure Environment Variables

Copy the environment template:

```bash
cp .env.example .env
```

Edit `.env`. **`POSTGRES_PASSWORD` is the only required key** (any omitted variable falls back to the defaults in `backend/app/core/config.py` and `docker-compose.yml`):

```env
POSTGRES_PASSWORD=your_secure_password_here
SECRET_KEY=replace-with-a-random-secret-key
# Optional: OpenRouter unified key (chat, memory, image, video, speech) & Tavily search
OPENROUTER_API_KEY=
TAVILY_API_KEY=
# Required only for `bash deploy.sh prod`
CLOUDFLARE_TUNNEL_TOKEN=
```

### 2. Start Services via Docker Compose

```bash
# Local / test stack (starts postgres + backend + frontend)
docker compose up --build -d postgres backend frontend

# Production release deploy:
# 1) On Windows, run build_release.bat to generate release/apiapia.zip + release/deploy.sh
# 2) On the server, run: bash deploy.sh prod
```

`docker-compose.yml` defines four services:
- `postgres`: PostgreSQL 17 with the `pgvector` extension.
- `backend`: FastAPI Python backend with automatic migrations and Mem0 initialization.
- `frontend`: Next.js standalone container listening on port `3000` (started in local/test mode).
- `cloudflared`: Cloudflare Tunnel container (started in `bash deploy.sh prod` mode when frontend is hosted on Cloudflare).

### 3. Access the Application

- **Web UI**: `http://localhost:3000`
- **Swagger API Docs**: `http://localhost:8000/docs`
- **Health Check Probe**: `http://localhost:8000/api/health`

---

## 🛠️ Local Development Guide

For contributors and local developers:

### Frontend (Next.js)

```bash
cd frontend
npm install # or pnpm install
npm run dev
```
Runs at `http://localhost:3000`.

### Backend (FastAPI)

```bash
cd backend
python -m venv venv
source venv/bin/activate  # Windows: .\venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
> **Note**: Backend development requires a PostgreSQL instance with pgvector (start via `docker compose up postgres -d`).

---

## 🏗️ Architecture

```text
                          Browser / iOS Safari Web App
                                      │
                                      ▼
                          ┌─────────────────────┐
                          │       Next.js       │ (Port 3000)
                          │ React + TS Frontend │
                          └──────────┬──────────┘
                                      │ HTTP / SSE
                                      ▼
                          ┌─────────────────────┐
                          │       FastAPI       │ (Port 8000)
                          │   Python Backend    │
                          └──────────┬──────────┘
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

## 📱 Page Routes & Capabilities

| Route | Description |
| :--- | :--- |
| `/login` | Secure JWT authentication with pre-login language switching. |
| `/chat` | Conversational workspace with pinned threads, real-time web search, multimodal attachments, and memory inspection. |
| `/memory` | **Memory Dashboard**: vector semantic search, second-precision timestamps, inline edits, and one-click JSON export. |
| `/settings` | Four-language toggle, custom personas, creativity slider, theme switcher, and default chat/speech model preferences. |
| `/usage` | **Usage & Cost Auditing**: token consumption breakdowns and administrative conversation inspection. |

---

## 💾 Data Persistence & Backup

`docker-compose.yml` persists data via host bind mounts under `../data/`:
- `../data/postgres` (`/var/lib/postgresql/data`): user data, conversation history, and Mem0 `pgvector` collections.
- `../data/mem0` (`/app/data/mem0`): Mem0 local history index & consolidation snapshots.
- `../data/media` (`/app/data/media`): uploaded attachments and generated media.

Backup command:
```bash
docker exec -t apiapia_postgres pg_dump -U postgres apiapia > backup_$(date +%Y%m%d).sql
```

Restore command:
```bash
cat backup_xxx.sql | docker exec -i apiapia_postgres psql -U postgres -d apiapia
```

---

## 🤝 Contributing

Contributions are always welcome!
1. Fork the repository and create your feature branch (`git checkout -b feature/cool-feature`).
2. Commit your clean code changes.
3. Open a Pull Request with details about your updates.

---

## 📄 License & Trademark

- **Code License**: Licensed under the [MIT License](LICENSE).
- **Brand & Mascot Notice**: The name "Apiapia", project logos, mascot artwork, and graphical assets in `icons/` and `frontend/public/` are protected brand assets not covered by the MIT license.

---

## ⚠️ Disclaimer

1. This project is intended for personal assistant workflows, research, and technical exchange.
2. Users must comply with third-party providers' Terms of Service (OpenAI, Anthropic, OpenRouter, Tavily, etc.) and applicable local laws.
3. The authors assume no liability for API charges, data loss, or consequences arising from the use of this software.