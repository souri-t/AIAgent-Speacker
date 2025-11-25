# AI Assistant (マイクロサービス構成)

Raspberry Pi上で動作するAIアシスタントのマイクロサービス実装です。対話モードとエージェントモードを切り替え可能で、Flask + LangChain + OpenRouterで構築されています。

## 🚀 機能

### 実装済み（Phase 1 + Phase 2 + Phase 3 完了）
- ✅ **対話モード**: LLM APIを使った自然な会話（会話履歴対応）
- ✅ **エージェントモード**: LangChain AgentExecutorによる自律タスク実行
  - Web検索（DuckDuckGo）
  - ファイル読み書き
  - **サンドボックス化されたPython実行（Docker分離）**
- ✅ **会話管理**: 会話履歴の復元、会話一覧、新規作成
- ✅ **タスク管理**: タスク一覧・詳細・停止・再開機能
- ✅ **リアルタイム更新**: SSEによる進捗表示
- ✅ **Markdown表示**: コードブロック、シンタックスハイライト対応
- ✅ **チャットUI**: ChatGPT風の吹き出しデザイン
- ✅ **管理画面UI**: Flowbite統一デザイン
- ✅ **LLM設定管理**: Temperature、Max Tokens等のカスタマイズ
- ✅ **エラーハンドリング**: 指数バックオフリトライ、構造化ログ
- ✅ **OpenAI互換API対応**: 環境変数で柔軟に設定可能
- ✅ **音声アシスタント（Phase 3完了）**:
  - ✅ STT（音声認識）: Vosk実装
  - ✅ TTS（音声合成）: gTTS実装
  - ✅ ウェイクワード検知: Porcupine実装（サーバーモード）
  - ✅ 常駐モード: Alexa風の音声アシスタント
  - ✅ 状態管理: IDLE→WAKE_DETECTED→LISTENING→PROCESSING→SPEAKING
  - ✅ 音声UI: サイドバーパネル、リアルタイム状態表示
- ✅ **ブラウザベースの音声アシスタント（Phase 3.5完了）**:
  - ✅ プッシュトーク録音機能: ブラウザでマイクボタンをクリックして録音
  - ✅ ハイブリッドモード: サーバー/ブラウザを自動選択
  - ✅ MediaRecorder統合: ブラウザで音声録音
  - ✅ モード表示: サーバーモード/ブラウザモードの自動検出
  - ✅ PC・スマートフォン対応: どこからでも常駐モードが利用可能
- ✅ **セキュアなサンドボックス実行環境（Phase 2拡張完了）**:
  - ✅ Dockerコンテナ分離: ホストシステムを保護
  - ✅ ネットワーク隔離: 外部アクセス不可
  - ✅ リソース制限: メモリ256MB、CPU50%、タイムアウト30秒

## 📦 サービス構成

| サービス | ポート | 説明 |
|---------|-------|------|
| **api-gateway** | 5080 | Web UI + REST API + LLM呼び出し + SSEストリーム |
| **agent_service** | - | LangChainエージェントタスク実行（RQ Worker） |
| **audio_service** | 5003 | 音声入出力（Phase 3で実装予定） |
| **redis** | 6379 | キュー・キャッシュ |

> **Note**: Phase 2完了時にアーキテクチャを簡素化し、webuiサービスをapi-gatewayに統合しました。

## 🏃 起動方法

### 1. 環境変数設定

`.env`ファイルを作成（または`.env.example`をコピー）:

```bash
# LLM API設定（OpenAI互換）
LLM_API_KEY=your-api-key-here
LLM_API_URL=https://api.openrouter.ai/v1
LLM_MODEL=x-ai/grok-4.1-fast:free

# OpenRouter API Key（LLM_API_KEYと同じ値でOK）
OPENROUTER_API_KEY=your-api-key-here

# 会話履歴設定
MAX_HISTORY_COUNT=20

# データベース
DATABASE_URL=sqlite:////data/app.db

# Redis
REDIS_URL=redis://redis:6379/0

# エージェント作業ディレクトリ
AGENT_WORK_DIR=/data/agent_workspace
```

### 2. コンテナ起動

```bash
docker compose up -d
```

### 3. アクセス

- **チャット画面**: http://localhost:5080
- **会話一覧**: http://localhost:5080/sessions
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
- `GET /api/history/sessions`: 会話一覧取得
- `GET /api/history/session/{session_id}`: 会話履歴取得

### エージェントモード
- `POST /api/agent/task`: タスク作成
- `GET /api/agent/tasks`: タスク一覧
- `GET /api/agent/task/{id}`: タスク詳細
- `POST /api/agent/task/{id}/cancel`: タスク停止
- `POST /api/agent/task/{id}/retry`: タスク再開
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
docker compose logs -f api-gateway
docker compose logs -f agent_service
```

### コンテナ再起動

```bash
# 全サービス
docker compose restart

# 特定サービス
docker compose restart api-gateway
```

### コンテナ再ビルド

```bash
# 全サービスを再ビルド
docker compose up -d --build

# 特定サービスのみ再ビルド
docker compose up -d --build api-gateway
```

## 📖 ドキュメント

- [requirement.md](requirement.md): 要件定義・アーキテクチャ・開発ロードマップ
- [docs/LLM_API_CONFIG.md](docs/LLM_API_CONFIG.md): LLM API設定ガイド
- [docs/TROUBLESHOOTING_DNS.md](docs/TROUBLESHOOTING_DNS.md): DNS問題のトラブルシューティング

## 🗺️ ロードマップ

- ✅ **Phase 1**: コア対話API（完了）
  - 基本的なマイクロサービス構成
  - 対話モード・エージェントモード実装
  - 会話履歴管理
  - タスク管理UI
  
- ✅ **Phase 2**: LangChainエージェント基盤（完了）
  - Web検索、ファイルI/O、Python REPLツール実装
  - リアルタイムステップイベント記録
  - タスク停止・再開機能
  - アーキテクチャ簡素化（webui統合）
  
- ✅ **Phase 3**: 音声I/O（完了）
  - ✅ Vosk STT（音声認識）実装
  - ✅ gTTS TTS（音声合成）実装
  - ✅ Porcupineウェイクワード検知実装
  - ✅ 常駐モード（Alexa風）実装
  - ✅ 音声UI実装（サイドバーパネル、設定画面）
  
- 📅 **Phase 4**: Raspberry Pi最適化・本番化

## 🎯 エージェント機能の使い方

### 利用可能なツール
1. **Web検索**: DuckDuckGoで最新情報を検索
   - リアルタイムの天気、ニュース、技術情報など
   
2. **ファイル操作**: テキストファイルの読み書き
   - `/data/agent_workspace`内で安全に実行
   - メモ保存、データ管理に活用
   
3. **サンドボックスPython実行**: 分離されたDockerコンテナでコード実行
   - 数値計算、データ処理、アルゴリズム実装
   - ネットワーク隔離、リソース制限で安全に実行
   - メモリ256MB、CPU50%、タイムアウト30秒の制限

### 使用例
```
エージェントモードで入力:

「今日の東京の天気を教えて」
→ Web検索ツールで最新情報を取得し回答

「sample.txtにHello Worldと書き込んで」
→ ファイル書き込みツールでファイル作成

「Pythonで1から100までの合計を計算して」
→ サンドボックスPython実行で安全に計算
```

### タスク管理機能
- **停止**: 実行中・待機中のタスクを停止可能
- **再開**: 失敗・停止したタスクを再実行可能
- **リアルタイム進捗**: SSEで各ステップの実行状況を確認

## 📚 詳細ドキュメント

詳しい情報は以下のドキュメントを参照してください：

- **[ARCHITECTURE.md](docs/ARCHITECTURE.md)**: システムアーキテクチャ、データフロー、設計思想
- **[requirement.md](requirement.md)**: 要件定義、機能仕様、開発ロードマップ
- **[LLM_API_CONFIG.md](docs/LLM_API_CONFIG.md)**: LLM API設定ガイド、プロバイダ別設定例
- **[TROUBLESHOOTING_DNS.md](docs/TROUBLESHOOTING_DNS.md)**: DNS解決エラーのトラブルシューティング
- **[BROWSER_WAKE_WORD.md](docs/BROWSER_WAKE_WORD.md)**: ブラウザベースのウェイクワード検出（Phase 3.5）
- **[WEB_VOICE_ALTERNATIVE.md](docs/WEB_VOICE_ALTERNATIVE.md)**: Web環境での音声機能の実装オプション
- **[SANDBOX.md](docs/SANDBOX.md)**: サンドボックス実行環境の仕様とセキュリティ

## �📝 注意事項

- LLM API未設定時は擬似実行モード（シミュレーション）で動作します
- エージェントモードではツール実行のため、LLM APIキーが必要です
- SQLiteデータベースは`./data/app.db`に永続化されます
- エージェントのファイル操作は`/data/agent_workspace`に制限されています
- テスト環境では`tests/.pytest_cache`にキャッシュが作成されます

## 🤝 コントリビューション

詳細は[requirement.md](requirement.md)の「Phase 1-2 - 残タスク」セクションを参照してください。

バグ報告や機能リクエストはIssueでお願いします。

## 📄 ライセンス

MIT License
