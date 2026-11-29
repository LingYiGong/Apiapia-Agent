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
  <img src="https://img.shields.io/badge/iOS%20PWA-Ready-007AFF?style=flat-square&logo=apple" alt="iOS PWA">
  <img src="https://img.shields.io/badge/Docker-Compose-2496ED?style=flat-square&logo=docker" alt="Docker">
  <img src="https://img.shields.io/badge/i18n-4%20languages-006466?style=flat-square" alt="i18n">
  <img src="https://img.shields.io/badge/PRs-welcome-brightgreen?style=flat-square" alt="PRs Welcome">
</p>

---

## 🐱 Apiapia について（ブランドストーリーと着想）

> 「エメラルドのように透き通った瞳で、夜昼問わずキーボードの傍らに静かに寄り添っていた猫。いま、あなたのデジタル世界で決して物事を忘れない賢いアシスタントへと生まれ変わりました。」

<p align="center">
  <img src="icons/apiapia-real.jpg" alt="実在の猫 Apiapia" width="220" style="border-radius: 24px; box-shadow: 0 8px 24px rgba(0,0,0,0.12); margin: 0 10px;" />
  <img src="icons/apiapia-app-icon.jpg" alt="Apiapia App アイコン" width="220" style="border-radius: 24px; box-shadow: 0 8px 24px rgba(0,0,0,0.12); margin: 0 10px;" />
  <img src="icons/apiapia-avatar-circle.png" alt="Apiapia ブランドアバター" width="220" style="border-radius: 50%; box-shadow: 0 8px 24px rgba(0,0,0,0.12); margin: 0 10px;" />
</p>

<p align="center">
  <em>左：モデルとなった愛猫の実写 · 中央：iOS ネイティブ質感 Web App アイコン · 右：ブランド円形アイコン</em>
</p>

**Apiapia** のモデルは、愛らしいトラ柄とエメラルドグリーンの瞳をもつ実在の飼い猫です。日々の暮らしで鋭い直感と静かな温もりを届けてくれる存在を、最先端 AI の長期ベクトル記憶とマルチモデル推論によってデジタルアシスタントとして具現化しました。

- **薄れることのない温もり**：新しい会話のたびに「記憶喪失」になる一般的な LLM とは異なり、独自のベクトル記憶エンジン（Mem0 OSS + pgvector）が仕事の好みや生活習慣、事実の断片を大切に蓄積します。
- **話すほどに深まる理解**：端末や時間をまたいで関連事実を自動で想起。会話のたびに自己紹介を繰り返す必要はありません。
- **全デバイスでの洗練された体験**：手描きのブランドシンボルに加え、モバイルとデスクトップの双方で使いやすさと親しみやすさを両立しました。

---

## ✨ 主な機能

- 🧠 **長期ベクトル記憶システム（Mem0 OSS 2.2.1 + pgvector）**：事実の自動抽出と想起、秒単位タイムスタンプ、ベクトル意味検索、インライン編集、JSON ワンクリック書き出し。
- 🌐 **全モデル対応の自律型ウェブ検索（Web Search）**：時事的なニーズを自律判定。Tavily AI ネイティブ検索と DuckDuckGo キー不要フォールバック、行内リアルタイム引用リンクをサポート。
- 🤖 **マルチベンダー LLM のシームレスルーティング**：OpenAI、Anthropic Claude（Extended Thinking 対応）、Google Gemini、OpenRouter、ローカル Ollama を統一サポート。
- 🎙️ **音声対話とスマート言語学習**：Whisper 音声認識（STT）、多言語音声合成（TTS）、日本語の振仮名（ルビ）表示や動詞活用分解を伴うスマート翻訳。
- 🌍 **第三者ライブラリ依存ゼロの 4 言語国際化 (i18n)**：UI、エラー応答、プロンプト枠組み、記憶抽出の 4 層すべてで 日本語 / 简体中文 / 繁體中文 / English に対応。
- 📱 **iOS PWA とレスポンシブ UI**：Safari から「ホーム画面に追加」するだけでスタンドアロン没入起動。ノッチ安全領域対応と 5 つの独立タブ。
- 🔒 **企業レベルのセキュリティと隔離**：JWT `user_id` による厳格な本人確認、安全なパスワードハッシュ、`<untrusted_document>` によるプロンプトインジェクション防御。

---

## 🚀 クイックスタートと導入手順

本プロジェクトは完全にコンテナ化されています。Docker Compose を使えばサーバーでもローカルでもコマンド一発で起動できます。

### 1. 環境変数の設定

テンプレートから設定ファイルをコピーします：

```bash
cp .env.example .env
```

`.env` を開き、**必須項目である `POSTGRES_PASSWORD`** を設定します（未記載の変数は `backend/app/core/config.py` と `docker-compose.yml` の既定値が使われます）：

```env
POSTGRES_PASSWORD=your_secure_password_here
SECRET_KEY=replace-with-a-random-secret-key
# 任意：OpenRouter 統合キー（対話・記憶・画像・動画・音声）および Tavily 検索
OPENROUTER_API_KEY=
TAVILY_API_KEY=
# `bash deploy.sh prod` モードでのみ必須
CLOUDFLARE_TUNNEL_TOKEN=
```

### 2. Docker サービスの起動とデプロイ

```bash
# ローカル / テスト起動（postgres + backend + frontend を起動）
docker compose up --build -d postgres backend frontend

# 本番リリースデプロイ：
# 1) Windows で build_release.bat を実行し release/apiapia.zip + release/deploy.sh を生成
# 2) サーバーへアップロード後、bash deploy.sh prod を実行
```

`docker-compose.yml` では 4 つのサービスを定義しています：
- `postgres`: `pgvector` 拡張を組み込んだ PostgreSQL 17 コンテナ。
- `backend`: FastAPI Python バックエンド（DB スキーマ同期と Mem0 初期化を自動実行）。
- `frontend`: Next.js コンテナ（ポート `3000` で待受、ローカルおよび `test` モードで起動）。
- `cloudflared`: Cloudflare Tunnel コンテナ（`bash deploy.sh prod` モードで起動、フロントエンドは Cloudflare 上で配信）。

### 3. アプリケーションへのアクセス

- **Web UI**: `http://localhost:3000`
- **Swagger API ドキュメント**: `http://localhost:8000/docs`
- **ヘルスチェック**: `http://localhost:8000/api/health`

---

## 🛠️ ローカル開発ガイド

コントリビューターおよびローカル開発者向けの手順です：

### フロントエンド開発 (Next.js)

```bash
cd frontend
npm install # または pnpm install
npm run dev
```
`http://localhost:3000` で開発サーバーが起動します。

### バックエンド開発 (FastAPI)

```bash
cd backend
python -m venv venv
source venv/bin/activate  # Windows: .\venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
> **備考**: バックエンド開発には pgvector が有効な PostgreSQL が必要です（`docker compose up postgres -d` で起動可能）。

---

## 🏗️ アーキテクチャ

```text
                         Browser / iOS Safari Web App
                                     │
                                     ▼
                            ┌─────────────────┐
                            │     Next.js     │ (Port 3000)
                            │ React + TS フロント │
                            └────────┬────────┘
                                     │ HTTP / SSE
                                     ▼
                            ┌─────────────────┐
                            │     FastAPI     │ (Port 8000)
                            │ Python バックエンド │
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

## 📱 主な機能と画面ルーティング

| ルート | 説明 |
| :--- | :--- |
| `/login` | セキュアな JWT 認証。ログイン前にトップバーで言語を切り替え可能。 |
| `/chat` | メイン対話画面。ピン留めソート、リアルタイム検索、添付ファイル解析、SSE ストリーミング。 |
| `/memory` | **記憶ダッシュボード**。ベクトル意味検索、秒単位のタイムスタンプ、インライン編集、JSON 書き出し。 |
| `/settings` | 4 言語切替、ペルソナ調整、創造性スライダー、テーマ切替、既定の対話・音声モデル設定。 |
| `/usage` | **利用量とコスト分析**。モデル別・期間別のトークン消費分析、管理者向けのセッション監査。 |

---

## 💾 データの永続化とバックアップ

`docker-compose.yml` ではホストディレクトリへのバインドマウント（`../data/`）でデータを永続化しています：
- `../data/postgres`（`/var/lib/postgresql/data`）：PostgreSQL テーブルと Mem0 `pgvector` コレクション。
- `../data/mem0`（`/app/data/mem0`）：Mem0 ローカル履歴インデックスと整理スナップショット。
- `../data/media`（`/app/data/media`）：アップロードされた添付ファイルと生成メディア。

バックアップ例：
```bash
docker exec -t apiapia_postgres pg_dump -U postgres apiapia > backup_$(date +%Y%m%d).sql
```

リストア例：
```bash
cat backup_xxx.sql | docker exec -i apiapia_postgres psql -U postgres -d apiapia
```

---

## 🤝 コントリビューション

Issue および Pull Request を歓迎します！
1. 本リポジトリをフォークし、ブランチを作成（`feature/amazing-feature` など）。
2. コードスタイルを整えてコミット。
3. 変更内容を詳しく記述して Pull Request を作成してください。

---

## 📄 ライセンスと商標について

- **コードライセンス**: 本プロジェクトのソースコードは [MIT License](LICENSE) のもとで公開されています。
- **ブランドおよびマスコットの権利**: 「Apiapia」のブランド名、公式ロゴ、猫のマスコットイラストおよび `icons/`、`frontend/public/` 内のオリジナル意匠は著作権で保護されており、MIT ライセンスの対象外です。

---

## ⚠️ 免責事項

1. 本プロジェクトは個人の日常アシスタント業務、学習・研究および技術交流を目的としています。
2. サードパーティ API（OpenAI、Anthropic、OpenRouter、Tavily など）を利用する際は、各サービスの利用規約および法令を遵守してください。
3. 本ソフトウェアの利用により生じたいかなる損害・費用・データ損失についても、作者は責任を負いません。