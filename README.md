# AI Assistant (マイクロサービス構成)

Raspberry Pi上で動作するAIアシスタントのマイクロサービス実装です。対話モードとエージェントモードを切り替え可能で、Flask + LangChain + OpenRouterで構築されています。

## 🚀 機能

### 実装済み（Phase 1完了）
- ✅ **対話モード**: LLM APIを使った自然な会話（会話履歴対応）
- ✅ **エージェントモード**: 長時間タスクの非同期実行（RQ Worker）
- ✅ **チャットUI**: ChatGPT風の吹き出しデザイン
- ✅ **タスク管理**: タスク一覧・詳細・リアルタイム進捗表示（SSE）
- ✅ **エラーハンドリング**: 指数バックオフリトライ、構造化ログ
- ✅ **OpenAI互換API対応**: 環境変数で柔軟に設定可能

## 📦 サービス構成

| サービス | ポート | 説明 |
|---------|-------|------|
| **api-gateway** | 5080 | Web UI + REST API + SSEストリーム |
| **dialog-svc** | 5001 | LLM呼び出し（会話履歴管理） |
| **agent-svc** | - | RQ Workerでエージェントタスク実行 |
| **audio-svc** | 5003 | 音声入出力（Phase 3で実装予定） |
| **redis** | 6379 | キュー・キャッシュ |

## 🏃 起動方法

### 1. 環境変数設定

`.env`ファイルを作成（または`.env.example`をコピー）:

```bash
# LLM API設定（OpenAI互換）
LLM_API_KEY=your-api-key-here
LLM_API_URL=https://api.openrouter.ai/v1/chat/completions
LLM_MODEL=gpt-4o-mini

# データベース
DATABASE_URL=sqlite:////data/app.db

# Redis
REDIS_URL=redis://redis:6379/0
```

### 2. コンテナ起動

```bash
docker compose up -d
```

### 3. アクセス

- **チャット画面**: http://localhost:5080
- **タスク一覧**: http://localhost:5080/tasks
- **API**: http://localhost:5080/api/*

## 🧪 テスト実行

```bash
# 依存関係インストール
python3 -m pip install -r tests/requirements.txt

# テスト実行
python3 -m pytest
```

## 📚 API エンドポイント

### 対話モード
- `POST /api/chat`: テキスト入力 → LLM応答
- `GET /api/history/session/{session_id}`: セッション履歴取得

### エージェントモード
- `POST /api/agent/task`: タスク作成
- `GET /api/agent/tasks`: タスク一覧
- `GET /api/agent/task/{id}`: タスク詳細
- `GET /api/agent/task/{id}/stream`: 進捗SSEストリーム（リアルタイム）

### 音声（準備済み）
- `POST /api/audio/input`: 音声→テキスト→LLM
- `POST /api/audio/tts`: テキスト→音声合成

## 🛠️ 開発

### ローカル開発（ホットリロード）

コンテナ起動時に`./apps:/app`をマウントしているため、ソースコード変更が即座に反映されます。

### ログ確認

```bash
# 全サービスのログ
docker compose logs -f

# 特定サービスのログ
docker compose logs -f dialog-svc
```

### コンテナ再起動

```bash
# 全サービス
docker compose restart

# 特定サービス
docker compose restart api-gateway
```

## 📖 ドキュメント

- [requirement.md](requirement.md): 要件定義・アーキテクチャ
- [docs/LLM_API_CONFIG.md](docs/LLM_API_CONFIG.md): LLM API設定ガイド
- [docs/TROUBLESHOOTING_DNS.md](docs/TROUBLESHOOTING_DNS.md): DNS問題のトラブルシューティング

## 🗺️ ロードマップ

- ✅ **Phase 1**: コア対話API + エージェント基盤
- 🚧 **Phase 2**: LangChain AgentExecutor実装
- 📅 **Phase 3**: 音声I/O（Vosk STT + Piper TTS）
- 📅 **Phase 4**: Raspberry Pi最適化

## 📝 注意事項

- LLM API未設定時は`Echo: ...`形式のモック応答を返します
- SQLiteデータベースは`./data/app.db`に永続化されます
- テスト環境では`tests/.pytest_cache`にキャッシュが作成されます

## 🤝 コントリビューション

詳細は[requirement.md](requirement.md)の「Phase 1 - 残タスク」セクションを参照してください。

## 📄 ライセンス

MIT License

