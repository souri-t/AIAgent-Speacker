# アーキテクチャドキュメント

## システム概要

AI Assistantは、マイクロサービスアーキテクチャに基づいた会話型AIシステムです。対話モードとエージェントモードを切り替えることで、簡単な質問応答から複雑なタスク実行まで対応します。

## 現在のアーキテクチャ（Phase 2完了時点）

```
┌─────────────────────────────────────────────────────────────┐
│                      Web Browser                            │
│                  (http://localhost:5080)                    │
└────────────────────┬────────────────────────────────────────┘
                     │ HTTP/SSE
                     ▼
┌─────────────────────────────────────────────────────────────┐
│                    api-gateway (Port 5080)                  │
│  ┌───────────────────────────────────────────────────────┐  │
│  │ Web UI                                                │  │
│  │  - チャット画面 (/)                                   │  │
│  │  - 会話一覧 (/sessions)                              │  │
│  │  - タスク一覧 (/tasks)                               │  │
│  │  - タスク詳細 (/task/:id)                            │  │
│  └───────────────────────────────────────────────────────┘  │
│  ┌───────────────────────────────────────────────────────┐  │
│  │ REST API                                              │  │
│  │  - /api/chat (対話モード)                            │  │
│  │  - /api/agent/* (エージェントモード)                 │  │
│  │  - /api/history/* (会話履歴)                         │  │
│  │  - /api/audio/* (音声処理)                           │  │
│  └───────────────────────────────────────────────────────┘  │
│  ┌───────────────────────────────────────────────────────┐  │
│  │ LLM Integration                                       │  │
│  │  - OpenAI互換API呼び出し                             │  │
│  │  - 会話履歴管理                                       │  │
│  │  - エラーハンドリング・リトライ                       │  │
│  └───────────────────────────────────────────────────────┘  │
└────┬──────────────────────┬─────────────────────────────┬───┘
     │                      │                             │
     │ RQ Enqueue          │ SQLite                      │ HTTP
     ▼                      ▼                             ▼
┌─────────────────┐   ┌──────────────┐   ┌──────────────────────┐
│ Redis (6379)    │   │ SQLite DB    │   │ audio_service (5003) │
│                 │   │              │   │                      │
│ - Task Queue    │   │ - Messages   │   │ (Phase 3で実装)      │
│ - Cache         │   │ - AgentTask  │   │ - STT (Vosk)         │
└────┬────────────┘   │ - Events     │   │ - TTS (Piper/gTTS)   │
     │                └──────────────┘   └──────────────────────┘
     │ RQ Dequeue
     ▼
┌─────────────────────────────────────────────┐
│      agent_service (RQ Worker)              │
│  ┌───────────────────────────────────────┐  │
│  │ LangChain AgentExecutor               │  │
│  │  - OpenAI Functions Agent             │  │
│  │  - ステップバイステップ実行            │  │
│  │  - イベント記録                        │  │
│  └───────────────────────────────────────┘  │
│  ┌───────────────────────────────────────┐  │
│  │ Tools                                 │  │
│  │  - Web検索 (DuckDuckGo)               │  │
│  │  - ファイルI/O (/data/agent_workspace)│  │
│  │  - Python REPL                        │  │
│  └───────────────────────────────────────┘  │
└────────────────┬────────────────────────────┘
                 │ HTTPS
                 ▼
        ┌─────────────────┐
        │  OpenRouter API │
        │  (LLM Provider) │
        └─────────────────┘
```

## サービス詳細

### api-gateway
**役割**: フロントエンド配信、API統合、LLM呼び出し

**主な機能**:
- Web UI（HTML/CSS/JavaScript）の配信
- REST API エンドポイント提供
- LLM API呼び出しとエラーハンドリング
- 会話履歴管理（SQLite）
- SSEによるリアルタイム更新
- タスクキューへの投入（Redis/RQ）

**技術スタック**:
- Flask（Webフレームワーク）
- SQLAlchemy（ORM）
- Redis（RQクライアント）
- requests（HTTP通信）

**環境変数**:
```
LLM_API_KEY, LLM_API_URL, LLM_MODEL
DATABASE_URL, REDIS_URL
MAX_HISTORY_COUNT
```

### agent_service
**役割**: 非同期タスク実行、エージェントロジック

**主な機能**:
- RQ Workerとしてバックグラウンド動作
- LangChainエージェントの実行
- ツール（Web検索、ファイルI/O、Python REPL）の提供
- タスクステータス管理（pending → running → done/failed）
- ステップイベントの記録（AgentTaskEvent）
- タスク停止・キャンセル対応

**技術スタック**:
- RQ（Redis Queue）
- LangChain（AgentExecutor）
- langchain-openai（ChatOpenAI）
- duckduckgo-search（Web検索）

**環境変数**:
```
LLM_API_KEY, LLM_API_URL, LLM_MODEL
DATABASE_URL, REDIS_URL
AGENT_WORK_DIR
```

### redis
**役割**: タスクキュー、キャッシュ

**使用用途**:
- RQタスクキュー（agent_service ⇄ api-gateway）
- 将来的なキャッシュ用途

### SQLite (data/app.db)
**役割**: データ永続化

**テーブル構成**:
```sql
-- 会話メッセージ
Message
  - id (PK)
  - session_id (会話識別子)
  - role (user/assistant)
  - text (メッセージ内容)
  - created_at

-- エージェントタスク
AgentTask
  - id (PK)
  - session_id
  - prompt (タスク指示)
  - status (pending/running/done/failed/cancelled)
  - result (実行結果)
  - created_at, updated_at

-- タスク実行イベント
AgentTaskEvent
  - id (PK)
  - task_id (FK)
  - type (step/done/error/cancelled/retry)
  - detail (イベント詳細)
  - created_at
```

## データフロー

### 対話モード
```
1. ユーザー入力 → POST /api/chat
2. api-gateway:
   - Messageテーブルにユーザー入力を保存
   - 会話履歴を取得（最新MAX_HISTORY_COUNT件）
   - LLM APIにリクエスト（リトライあり）
   - 応答をMessageテーブルに保存
3. レスポンス → UIに表示
```

### エージェントモード
```
1. ユーザー入力 → POST /api/agent/task
2. api-gateway:
   - AgentTaskテーブルにタスク作成（status=pending）
   - Redisキューに投入
3. agent_service (RQ Worker):
   - キューからタスクをdequeue
   - AgentExecutor実行開始（status=running）
   - 各ステップでAgentTaskEventを記録
   - 完了時にAgentTask更新（status=done/failed）
4. UI:
   - SSE (/api/agent/task/:id/stream) で進捗受信
   - リアルタイム表示
```

### タスク停止フロー
```
1. ユーザーが停止ボタンクリック → POST /api/agent/task/:id/cancel
2. api-gateway:
   - AgentTask.status = 'cancelled' に更新
3. agent_service:
   - 実行前チェックでキャンセル検出 → 終了
   - 実行中は定期チェックでキャンセル検出 → 終了
```

### タスク再開フロー
```
1. ユーザーが再開ボタンクリック → POST /api/agent/task/:id/retry
2. api-gateway:
   - status が failed/cancelled のタスクのみ許可
   - status = 'pending', result = NULL に更新
   - 再度Redisキューに投入
   - AgentTaskEvent に retry イベント記録
3. agent_service:
   - 新しいタスクとして再実行
```

## 設計の特徴

### ✅ 完了している特徴
1. **マイクロサービス分離**: UI/API、エージェント、音声が独立
2. **非同期処理**: 長時間タスクをブロックせず実行
3. **リアルタイム更新**: SSEによる進捗表示
4. **エラー耐性**: 指数バックオフリトライ、構造化ログ
5. **拡張性**: ツールの追加が容易
6. **統合アーキテクチャ**: webui削除によるシンプル化

### 🔧 今後の改善点
1. 認証・認可機能の追加
2. メトリクス収集（Prometheus）
3. ログ集約（ELK/Loki）
4. コンテナオーケストレーション（Kubernetes対応）
5. サンドボックスの厳密化

## Phase 3での拡張予定

### audio_service 追加
```
api-gateway → audio_service
             ├─ POST /internal/stt (音声 → テキスト)
             └─ POST /internal/tts (テキスト → 音声)
```

**新機能**:
- マイク録音（ブラウザ/Pi）
- 音声認識（Vosk）
- 音声合成（Piper/gTTS）
- 音声再生

## トラブルシューティング

### よくある問題
- DNS解決エラー → `docs/TROUBLESHOOTING_DNS.md` 参照
- LLM API接続エラー → `docs/LLM_API_CONFIG.md` 参照
- タスクが実行されない → `docker compose logs agent_service` でログ確認

### デバッグコマンド
```bash
# コンテナ状態確認
docker compose ps

# ログ確認
docker compose logs -f api-gateway
docker compose logs -f agent_service

# Redisキュー確認
docker compose exec redis redis-cli
> KEYS *
> LLEN rq:queue:default

# SQLiteデータベース確認
sqlite3 data/app.db
> SELECT * FROM agent_task ORDER BY id DESC LIMIT 5;
```

## セキュリティ考慮事項

### 現在の対策
- ファイルI/Oの作業ディレクトリ制限（`AGENT_WORK_DIR`）
- LLM APIキーの環境変数管理
- SQLインジェクション対策（SQLAlchemy ORM使用）

### 今後の対策
- 認証機能（JWT/OAuth）
- レート制限
- 入力検証の強化
- サンドボックス環境の厳密化（Firejail/SELinux）
- HTTPS対応

## パフォーマンス

### 現在の性能
- 対話モード応答時間: 2-5秒（LLM依存）
- エージェントタスク: 10-60秒（ツール使用状況による）
- 会話履歴読み込み: <100ms

### 最適化の余地
- Redis キャッシュの活用
- 会話履歴の圧縮
- 非同期LLM呼び出しの最適化
- コネクションプール

## 参考情報

- [LangChain Documentation](https://python.langchain.com/)
- [Flask Documentation](https://flask.palletsprojects.com/)
- [RQ Documentation](https://python-rq.org/)
- [OpenRouter API](https://openrouter.ai/docs)
