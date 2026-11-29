<p align="center">
  <a href="README.md">English</a> · <a href="README.zh-CN.md">简体中文</a> · <a href="README.zh-TW.md">繁體中文</a> · <a href="README.ja.md"><b>日本語</b></a>
</p>

<p align="center">
  <img src="icons/apiapia-logo.svg" alt="Apiapia AI Logo" width="620">
</p>

<p align="center">
  <strong>長期記憶をもつ賢い猫のアシスタント · Personal AI Assistant with Long-Term Memory</strong>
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

## 🐱 Apiapia について

<p align="center">
  <img src="icons/apiapia-real.jpg" alt="実在の猫 Apiapia" width="200" style="border-radius: 24px; margin: 0 8px;" />
  <img src="icons/apiapia-app-icon.jpg" alt="Apiapia App アイコン" width="200" style="border-radius: 24px; margin: 0 8px;" />
  <img src="icons/apiapia-avatar-circle.png" alt="Apiapia ブランドアバター" width="200" style="border-radius: 50%; margin: 0 8px;" />
</p>

**Apiapia** はエメラルドの瞳をもつ実在のトラ猫をモデルに、日々の寄り添いと長期ベクトル記憶（Mem0 OSS + pgvector）およびマルチモデル推論を組み合わせたパーソナル AI アシスタントです。

---

## ✨ 主な機能

- 🧠 **長期ベクトル記憶**：Mem0 OSS 2.2.1 + pgvector による自動抽出・想起、意味検索、インライン編集、JSON 書き出し。
- 🌐 **自律型ウェブ検索**：時事性を自律判定し、Tavily AI（および DuckDuckGo キー不要フォールバック）と行内引用に対応。
- 🤖 **マルチモデルルーティング**：OpenAI、Anthropic Claude（Extended Thinking 対応）、Google Gemini、OpenRouter、ローカル Ollama を統一利用。
- 🎙️ **音声対話と語学学習**：Whisper 音声認識（STT）、多音声 TTS、日本語の振仮名・動詞活用解説つきスマート翻訳。
- 🌍 **4 言語 i18n**：UI、エラー応答、プロンプト骨格、記憶抽出のすべてで 日本語 / 简体中文 / 繁體中文 / English に対応。
- 📱 **iOS PWA とレスポンシブ UI**：Safari の「ホーム画面に追加」による没入表示、セーフエリア対応、5 つのモバイルタブ。
- 🔒 **セキュリティと隔離**：JWT ユーザー隔離、bcrypt パスワードハッシュ、`<untrusted_document>` によるプロンプトインジェクション対策。

---

## 🚀 クイックスタートとデプロイ

### 1. 環境変数の設定

```bash
cp .env.example .env
```

必須項目は `POSTGRES_PASSWORD` のみです（本番では `SECRET_KEY` を変更してください。`OPENROUTER_API_KEY` と `TAVILY_API_KEY` は任意、`CLOUDFLARE_TUNNEL_TOKEN` は `bash deploy.sh prod` 時のみ必須）。未記載の変数は `backend/app/core/config.py` と `docker-compose.yml` の既定値を使用します。

### 2. サービス起動

```bash
# ローカル / テスト起動（postgres + backend + frontend）
docker compose up --build -d postgres backend frontend

# 本番リリースデプロイ：
# 1) Windows で build_release.bat を実行し release/apiapia.zip + release/deploy.sh を生成
# 2) サーバーへアップロード後、bash deploy.sh prod を実行
```

### 3. アクセス

- **Web UI**: `http://localhost:3000`
- **Swagger API ドキュメント**: `http://localhost:8000/docs`
- **ヘルスチェック**: `http://localhost:8000/api/health`

---

## 🛠️ ローカル開発

```bash
# フロントエンド（http://localhost:3000）
cd frontend && npm install && npm run dev

# バックエンド（http://localhost:8000。事前に pgvector 付き PostgreSQL を起動：docker compose up postgres -d）
cd backend && python -m venv venv && source venv/bin/activate
pip install -r requirements.txt && uvicorn app.main:app --reload --port 8000
```

---

## 🏗️ アーキテクチャ

`Next.js 14 (React + TS)` → `FastAPI (Python 3.12)` → `LLM Providers` / `Mem0 (pgvector)` / `PostgreSQL 17`

---

## 📱 画面ルーティング

| ルート | 説明 |
| :--- | :--- |
| `/login` | JWT ログイン・登録（ログイン前の言語切替対応）。 |
| `/chat` | ピン留め、リアルタイム検索、添付ファイル、記憶パネルを備えた対話画面。 |
| `/memory` | ベクトル意味検索、秒単位タイムスタンプ、インライン編集、JSON 書き出し。 |
| `/settings` | 4 言語切替、ペルソナ、創造性スライダー、テーマ、既定モデル設定。 |
| `/usage` | トークン消費とコストの内訳、管理者向けのセッション監査。 |

---

## 💾 データの永続化とバックアップ

ホスト側のバインドマウント先（`../data/`）：
- `../data/postgres`：PostgreSQL テーブルと Mem0 `pgvector` コレクション。
- `../data/mem0`：Mem0 ローカル履歴インデックスと整理スナップショット。
- `../data/media`：アップロードされた添付ファイルと生成メディア。

```bash
# バックアップ
docker exec -t apiapia_postgres pg_dump -U postgres apiapia > backup_$(date +%Y%m%d).sql

# リストア
cat backup_xxx.sql | docker exec -i apiapia_postgres psql -U postgres -d apiapia
```

---

## 📄 ライセンス

- **コード**：[MIT License](LICENSE)。
- **ブランドとマスコット**：「Apiapia」の名称、ロゴ、`icons/` および `frontend/public/` 内のアートワークは MIT ライセンスの対象外です。
- **免責事項**：個人利用および研究目的で提供されており、サードパーティ API の利用規約は利用者の責任で遵守してください。API 費用やデータ損失について作者は責任を負いません。
