# AI Assistant Requirements (Raspberry Pi + Web Chat)

## 1. 概要
Alexa類似の会話体験と Web ブラウザからのチャットを統合した AI アシスタントを Raspberry Pi 上で稼働させる。短い応答向け「対話モード」と、自走的にタスクを遂行する「エージェントモード」を切り替え可能。基盤: Flask (Web/API) + LangChain (LLM/Agent orchestration)。LLM は OpenRouter 経由。docker-compose により容易に構築/起動。

## 2. 目的
- 音声 + テキストによる自然な対話体験
- エージェントによる調査・コード生成などタスク自動化
- Web UI からの利用と履歴閲覧
- 低コストな Raspberry Pi 実行

## 3. ユースケース例
| # | ユースケース | モード | 説明 |
|---|--------------|-------|------|
| 1 | 音声で天気を尋ねる | 対話 | マイク入力→LLM→音声合成で返答 |
| 2 | WebブラウザでFAQを質問 | 対話 | 短文チャット履歴保持 |
| 3 | 「PythonでCSVを解析するスクリプトを作って」 | エージェント | LangChainツールを用いコード生成 |
| 4 | 「ニュース要約を毎朝通知」 | エージェント | 定期ジョブ + 外部API取得 + 要約 |

## 4. 機能要求 (Functional Requirements)
### 4.1 共通
- LLM API: OpenRouter (APIキーは環境変数)。
- 会話履歴管理: セッションID単位で最近 N 件保持 (SQLite 永続)。
- モード切替: API または Web UI トグルで `dialogue` / `agent`。
- 設定管理: `.env` or `docker-compose.yml` にて注入。

### 4.2 対話モード (Dialogue Mode)
- テキストチャット API (`POST /api/chat`): 短文応答。
- 音声入力: Pi マイク録音→STT (Vosk)。
- 音声出力: 応答テキスト→TTS (初期 gTTS / Piper 等)→再生。
- 応答制御: max tokens / 人格プロンプト。
- エラー再試行: API失敗時指数バックオフ。

### 4.3 エージェントモード (Agent Mode)
- LangChain Agent: Tool (Webリクエスト, ファイルI/O, コード実行サンドボックス)。
- 進捗ストリーム: SSE / WebSocket でステップイベント配信。
- 非同期長時間タスク: キュー (Celery or RQ) で Worker が処理。
- コード生成 & 実行: 安全サンドボックス (Firejail / Ephemeral コンテナ等)。
- スケジュール: ニュース要約など定期実行 (celery beat)。

### 4.4 Web UI
- 軽量ページまたは簡易SPA: チャット画面 / モード切替 / タスク進捗。
- ストリーミング表示: SSE/WebSocket によるトークン流し。
- タスク一覧: pending / running / done / failed。
- ログ表示: 過去会話検索 (単純全文検索)。

#### 4.4.1 画面構成
- チャット画面:
    - テキスト入力, 送信ボタン, ストリーミング表示
    - 現在モード表示（対話 / エージェント）
    - 新しい会話（セッション）を作成するボタン
- タスク画面:
    - タスク一覧 (status でフィルタ可)
    - タスク詳細で進捗ログ (SSE で更新)
- 音声パネル:
    - 録音開始/終了ボタン
    - 録音した音声のアップロード→STT→LLM へのフロー
    - TTS 再生ボタン
- 履歴画面:
    - セッション一覧 / メッセージ閲覧 / 検索

#### 4.4.2 API ⇆ UI のやり取り（主要エンドポイント）
- `/api/chat` (POST): テキスト入力 → 対話応答 (webui)
- `/api/chat/stream` (SSE / WS): トークンストリーム表示
- `/api/agent/task` (POST): エージェントタスク登録
- `/api/agent/tasks` (GET): タスク一覧取得
- `/api/agent/task/{task_id}/stream` (SSE): タスク進捗ストリーム
- `/api/audio/input` (POST): 録音ファイルアップロード → STT → LLM 応答
- `/api/audio/tts` (POST): テキスト → TTS（音声URL返却）

#### 4.4.3 UI-API 連携の設計考慮
- API の起点は常に `api-gateway` へ集約。`api-gateway` は認証/設定のバリデーション、ルーティングを行う。
- SSE/WS は `api-gateway` でアクセスポイントを提供し、内部的に DB/Redis を使ってイベントを取得。
- 簡易SPA 実装 (Vanilla JS or lightweight framework) を推奨。初動は Vanilla JS + Fetch / EventSource で十分。


### 4.5 データ管理
- 会話ログ: 単一ファイル SQLite 永続 (例: `data/app.db`)。
- キャッシュ/キュー: Redis。
- サンドボックス: 一時コンテナ上のファイル隔離。

## 5. システム構成 (アーキテクチャ: マイクロサービス)
```
+--------------------+           +------------------+
|  Web Browser / Pi  |  <----->  |  api-gateway     |
| (Chat UI / Audio)  |   HTTP    |  (Flask REST/WS) |
+----------+---------+           +---------+--------+
           |                               |
           |                               v
           |                       +---------------+
           |                       | auth/ session |
           |                       |   (in api)   |
           |                               |
           |         +---------------------+----------------------+
           |         v                     v                      v
           |   +-----------+         +-----------+          +-----------+
           |   | webui|  RPC    | agent_service |   RPC    | audio_service |
           |   | (LLM chat)| <-----> | (LangChain| <------> | (STT/TTS) |
           |   +-----------+         |  agent)   |          +-----------+
           |         |               +-----------+                |
           |         |                       |                    v
           |         |                       v              +-----------+
           |         |               +------------+         |  Vosk     |
           |         |               | sandbox-svc|         |  models   |
           |         |               +------------+         +-----------+
           |         v                       |
           |   +-----------+                 v
           |   |  SQLite   |          +------------+
           |   |  (volume) |          |  Redis     |
           |   +-----------+          |  (queue)   |
           |                           +------------+
           |                                   |
           |                                   v
           |                             +------------+
           |                             | OpenRouter |
           |                             +------------+
```

## 7. コンテナ / docker-compose (マイクロサービス構成案)
| サービス名        | 役割                             | 備考 |
|-------------------|----------------------------------|------|
| api-gateway       | Flask API / WebSocket / SSE / LLM統合 | モード切替・認証・ルーティング・対話処理 |
| agent_service     | LangChain Agent 実行            | Redis キュー経由で非同期処理 |
| audio_service     | STT(Vosk) + TTS(gTTS/Piper)     | オーディオI/Oとモデルを専用管理 |
| sandbox-svc       | コード実行サンドボックス        | 制限付き Python 実行環境 |
| redis             | キャッシュ & キュー             | 永続化任意 |
| sqlite (volume)   | SQLite DB ボリューム            | `api-gateway` などから参照 |

**Phase 2完了時の変更点**:
- webuiサービスをapi-gatewayに統合（アーキテクチャ簡素化）
- 現在の実装では `api-gateway`, `agent_service`, `audio_service`, `redis` の 4 サービス
- `audio_service` と `sandbox-svc` は Phase 3以降で実装予定

## 8. LangChain設計要素
| 項目 | 対話モード | エージェントモード |
|------|------------|--------------------|
| Chain Type | LLMChain + メモリ | AgentExecutor (Tools + Memory) |
| Memory | ConversationBufferWindow | 同左 + Taskスコープ履歴 |
| Tools | 最小 (なし) | Webリクエスト / File I/O / Code Exec |
| Callback | Token streaming | ステップ進捗イベント |

## 9. 音声処理パイプライン
1. マイク録音 (16kHz PCM)
2. ノイズ抑制/正規化
3. STT (Vosk)
4. LLM 応答生成
5. TTS 合成 (gTTS/Piper)
6. 再生 (aplay/mpg123)

## 10. エージェントタスクライフサイクル
1. `POST /api/agent/task` 登録
2. キュー投入 (Redis)
3. Worker が AgentExecutor 実行
4. ステップイベントを SSE/WebSocket 送出
5. 完了結果保存 (DB)
6. UI 表示

## 11. 開発ステップ (ロードマップ: Mac開発 → Raspberry Pi 運用)

### Phase 0: 開発環境準備 (Mac / Apple Silicon)
- Homebrew で依存導入: python@3.11, portaudio/ffmpeg (音声) ※ sqlite3 は標準搭載。
- Python 仮想環境 (venv) 作成 & 基本ライブラリ (Flask, requests, langchain) 仮インストール。
- Docker Desktop は既に導入済み前提。multi-arch buildx の有効化/利用確認のみ実施。
- リポジトリ初期構成 (`web/`, `worker/`, `docker/`, `data/`).
- ベースイメージ選定: multi-arch対応 (例: `python:3.11-slim`).

### Phase 1: コア対話 API (Macローカル)
- Flask `/api/chat` 実装 (同期版)。
- OpenRouter ラッパ: APIキー, タイムアウト, 再試行ロジック。
- セッションメモリ + SQLite `messages` テーブル自動マイグレーション。
- Dockerfile(web) 最小化 (multi-stage: builder → slim)。
- docker-compose で `api-gateway`, `webui`, `agent_service`, `redis` 起動 (Apple Silicon 上)。
- 単体テスト: LLMモックでAPI応答確認。

#### Phase 1 - 実装完了の内容 ✅
- **インフラ・コンテナ構成**:
    - `api-gateway`, `webui`, `agent_service`, `redis` の基本コンテナを docker-compose で起動可能
    - マイクロサービス間の通信（HTTP REST）が動作
    - ボリュームマウント（./apps:/app, ./data:/data）でホットリロード対応
- **api-gateway**:
    - ✅ `POST /api/chat`: 対話モード実装（会話履歴対応、session_id管理）
    - ✅ `POST /api/agent/task`: エージェントタスク登録（RQキュー投入）
    - ✅ `GET /api/agent/tasks`: タスク一覧取得
    - ✅ `GET /api/agent/task/<id>`: タスク詳細取得
    - ✅ `GET /api/agent/task/<id>/stream`: タスク進捗SSEストリーム
    - ✅ `GET /api/history/session/<session_id>`: セッション履歴取得
    - ✅ `POST /api/audio/input`, `POST /api/audio/tts`: 音声API（プロキシ準備済み）
- **webui**:
    - ✅ OpenAI互換API対応（LLM_API_KEY, LLM_API_URL, LLM_MODEL環境変数）
    - ✅ 会話履歴取得・LLM送信機能（session_id単位で最新20件）
    - ✅ エラーハンドリング（タイムアウト20秒、DNS設定）
    - ✅ エコーモック（APIキー未設定時のフォールバック）
- **agent_service**:
    - ✅ RQ Worker実装（Redis経由で非同期タスク処理）
    - ✅ タスクステータス管理（pending→running→done/failed）
    - ✅ 擬似ステップ実行（3ステップのシミュレーション）
    - ✅ AgentTaskEvent記録（DB永続化）
- **shared**:
    - ✅ SQLAlchemy Models（Message, AgentTask, AgentTaskEvent）
    - ✅ DB Session管理（SessionLocal）
    - ✅ 自動テーブル作成
- **Frontend**:
    - ✅ ChatGPT風チャットUI（吹き出し、アバター、タイピングインジケーター）
    - ✅ 対話/エージェントモード切替
    - ✅ 日本語ローカライズ
    - ✅ Markdown表示（コードブロック、シンタックスハイライト）
    - ✅ 会話一覧画面の実装
    - ✅ タスク一覧・詳細画面の実装
- **開発環境**:
    - ✅ pytest環境整備（tests/requirements.txt）
    - ✅ 日本語docstring全ファイル追加
    - ✅ .gitignore, .env.example整備
- **アーキテクチャ改善**:
    - ✅ webuiサービスをapi-gatewayに統合
    - ✅ 用語統一（セッション→会話）
    - ✅ ドキュメント整備（ARCHITECTURE.md追加）

#### Phase 1 - 残タスク（作り込み） 🔧
1. **エラーハンドリング強化**: ✅ 完了
   - ✅ LLM API呼び出しのリトライロジック（指数バックオフ）
   - ✅ 構造化ログ導入（logging module）
   - ✅ ユーザーフレンドリーなエラーメッセージ表示
   - [ ] タイムアウト後のグレースフルデグラデーション

2. **会話履歴最適化**: ✅ 基本機能完了
   - ✅ 履歴取得件数の環境変数化（MAX_HISTORY_COUNT、デフォルト20件）
   - ✅ 会話管理機能（会話作成・切替）
   - ✅ 会話履歴の復元機能（ページ再読み込み時）
   - ✅ 会話一覧画面（/sessions）
   - [ ] トークン数ベースでの履歴制限（max_tokens超過防止）
   - [ ] 古い履歴の自動アーカイブ/削除機能

3. **UIの機能拡充**: ✅ 主要機能完了
   - ✅ タスク一覧画面（status別フィルタ）
   - ✅ タスク詳細画面（SSEリアルタイム更新）
   - ✅ 会話一覧画面の実装
   - ✅ 新規会話作成ボタン
   - ✅ タスク停止機能
   - ✅ タスク再開機能
   - ✅ Markdown表示機能（コードブロック、シンタックスハイライト）
   - [ ] メッセージ検索機能
   - [ ] ダークモード対応
   - [ ] 会話エクスポート機能（JSON/Markdown）

4. **設定管理の改善**:
   - [ ] システムプロンプトのカスタマイズ機能
   - [ ] max_tokens, temperature等のパラメータ調整UI
   - [ ] 複数LLMプロバイダ対応（OpenRouter以外も選択可能に）

5. **パフォーマンス・ロギング**: ✅ 基本完了
   - ✅ 構造化ログ導入（JSON形式、ログレベル管理）
   - ✅ レスポンスタイム計測・記録
   - [ ] メトリクス収集（API呼び出し回数、エラー率）

6. **テストカバレッジ拡充**:
   - [ ] webuiの会話履歴統合テスト
   - [ ] agent_serviceのタスク実行フローテスト
   - [ ] E2Eテスト（UIからAPIまで）
   - [ ] エラーケーステスト

7. **ドキュメント整備**: ✅ 基本完了
   - ✅ README.md更新（起動方法、API一覧、ロードマップ）
   - ✅ requirement.md Phase 1完了・残タスク明記
   - ✅ ARCHITECTURE.md作成（アーキテクチャ図、データフロー）
   - [ ] API仕様書（OpenAPI/Swagger）
   - [ ] 環境変数一覧とデフォルト値ドキュメント
   - [ ] トラブルシューティングガイド拡充

#### Phase 1 - 実行確認手順 (dev)
1. `docker compose up --build` でコンテナ群を起動。
2. http://localhost:5080 にアクセスしてチャット画面から `/api/chat` と `/api/agent/task` を利用できます。
3. 開発環境でテストを実行する:
```bash
python3 -m pip install -r tests/requirements.txt
python3 -m pytest -q
```


### Phase 2: エージェント基盤 ✅ 実装完了

#### 実装内容
- ✅ **LangChain依存関係追加**:
  - langchain==0.0.350
  - langchain-openai==0.0.2
  - langchain-community==0.0.10
  - langchain-experimental==0.0.47
  - duckduckgo-search==4.1.1

- ✅ **LangChainツール実装**:
  - **Web検索ツール** (`tools/web_search.py`): DuckDuckGo検索で最新情報を取得
  - **ファイルI/Oツール** (`tools/file_tools.py`): テキストファイルの読み書き（セキュリティ制限付き）
  - **Python REPLツール** (`tools/python_repl.py`): Pythonコード実行（オプション）

- ✅ **AgentExecutor実装** (`tasks.py`):
  - OpenAI互換APIを使用するChatOpenAI LLM
  - create_openai_functions_agentでツール利用可能なエージェント作成
  - AgentEventCallbackでステップイベントをリアルタイムDB記録
  - 最大10イテレーションの自律実行
  - エラーハンドリング・ステータス管理
  - APIキー未設定時は擬似実行モード

- ✅ **環境変数設定**:
  - agent_serviceにLLM_API_KEY, LLM_API_URL, LLM_MODEL追加
  - AGENT_WORK_DIR=/data/agent_workspace（ファイル操作の安全な領域）
  - DNS設定追加（8.8.8.8, 8.8.4.4）

#### 動作確認方法
1. エージェントモードでタスクを作成:
   ```
   http://localhost:5080 にアクセス
   モードを「エージェント」に切替
   「今日の東京の天気を教えて」と入力
   ```

2. タスク詳細でステップを確認:
   ```
   http://localhost:5080/tasks でタスク一覧
   タスクをクリックして詳細画面
   → Web検索ツールを使用してリアルタイムで情報取得
   → ステップごとのログが表示される
   ```

3. ファイル操作のテスト:
   ```
   「sample.txtというファイルにHello Worldと書き込んで」
   → /data/agent_workspace/sample.txt に保存される
   ```

#### Phase 2の特徴
- **実用的なツール**: Web検索でリアルタイム情報、ファイル操作で永続化
- **セキュリティ**: ファイルI/OはAGENT_WORK_DIR内に制限
- **可視性**: 各ステップがSSEでUIにストリーム表示
- **拡張性**: 新しいツールを簡単に追加可能
- **互換性**: OpenAI互換APIなので複数のLLMプロバイダに対応

#### Phase 2の残タスク
- [ ] より高度なツール追加（APIクライアント、データベース操作など）
- [ ] サンドボックス環境の厳密化（Firejail、コンテナ分離）
- [ ] エージェントメモリの永続化（タスク間で情報共有）
- [ ] 定期実行タスク（celery beatなど）
- [ ] より詳細なエラーハンドリングとリカバリー
- [ ] エージェント実行のトークン数制限
- [ ] 複数エージェントの並行実行

### Phase 2.5: アーキテクチャ改善 ✅ 完了

#### 実装内容
- ✅ **webuiサービスの統合**:
  - webuiの機能（LLM呼び出し、会話履歴管理）をapi-gatewayに統合
  - 不要なHTTPリクエスト削減（api-gateway → webui通信が不要に）
  - アーキテクチャのシンプル化（4サービス→3サービス+redis）
  - webuiディレクトリとコンテナを完全削除

- ✅ **用語統一**:
  - UIの「セッション」表記を「会話」に統一
  - より自然な日本語表現に改善

- ✅ **タスク管理機能強化**:
  - タスク停止機能（pending/running状態のタスクをキャンセル）
  - タスク再開機能（failed/cancelled状態のタスクを再実行）
  - 停止済みフィルタ追加

- ✅ **ドキュメント整備**:
  - ARCHITECTURE.md作成（システム図、データフロー、設計思想）
  - README.md更新（最新のサービス構成、API一覧）
  - requirement.md更新（Phase 2.5の記録）

#### 設計上の改善点
- **統合によるメリット**:
  - コード管理の一元化
  - レイテンシ削減
  - デプロイの簡素化
  - メンテナンス性向上

### Phase 3: 音声 I/O
- STT: Vosk モデル (軽量日本語モデル選定) をライブラリで実装。
- TTS: gTTS 先行 → Piper ローカル動作検証 (ARM用モデルサイズ確認)。
- 音声入出力を抽象化インターフェース `audio/` モジュールに分離。
- 代替: マイク未接続時はサンプル WAV を使うフォールバック。
- API `/api/audio/input` (ファイルアップロード) / `/api/audio/tts` 実装。
- Macでの性能測定: STT平均処理時間/音声合成時間ログ取得。


