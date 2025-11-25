# サンドボックス実行環境

## 概要

エージェントモードでのコード実行は、Dockerコンテナを使った安全なサンドボックス環境で行われます。これにより、ホストシステムを保護しながら、Pythonコードを実行できます。

## 実装内容

### 1. サンドボックス実行エンジン

**ファイル**: `apps/agent_service/tools/sandbox_executor.py`

Dockerコンテナ内でコードを分離実行するコアエンジン：

- **イメージ**: `python:3.11-slim`
- **ネットワーク**: 無効化（`network_mode='none'`）
- **リソース制限**:
  - メモリ: 256MB
  - CPU: 50%制限
  - タイムアウト: 30秒

### 2. サンドボックスPythonツール

**ファイル**: `apps/agent_service/tools/sandbox_python.py`

LangChainツールとして統合されたPython実行環境：

```python
from tools.sandbox_python import create_sandbox_python_tool

# ツールの作成
tool = create_sandbox_python_tool()

# コード実行
result = tool.run("print(sum(range(1, 101)))")
```

### 3. Docker Socket共有

**docker-compose.yml**:

```yaml
agent_service:
  volumes:
    - /var/run/docker.sock:/var/run/docker.sock  # Docker sockを共有
```

agent_serviceコンテナからホストのDocker daemonにアクセスし、サンドボックスコンテナを起動します。

## セキュリティ機能

### 実装されている保護機能

1. **ネットワーク隔離**
   - サンドボックスコンテナは外部ネットワークにアクセス不可
   - `network_mode='none'`で完全に隔離

2. **リソース制限**
   - メモリ使用量: 256MB上限
   - CPU使用率: 50%上限
   - 実行時間: 30秒でタイムアウト

3. **ファイルシステム隔離**
   - コードは読み取り専用でマウント（`'mode': 'ro'`）
   - ホストファイルシステムへのアクセス不可

4. **コンテナ自動削除**
   - 実行完了後、コンテナは自動的に削除される
   - リソースリークを防止

## 使用方法

### エージェントモードでの使用

1. Web UIでエージェントモードに切り替え
2. Python実行を含むタスクを入力:

```
「Pythonで1から100までの合計を計算して」
「Pythonでフィボナッチ数列の最初の10項を計算して」
「Pythonで素数判定関数を作って、1から20までの素数をリストアップして」
```

3. エージェントが自動的に`sandbox_python`ツールを使用
4. タスク詳細画面でサンドボックス実行のログを確認

### 実行例

```python
# エージェントへの入力
「Pythonで円周率を小数点以下10桁まで計算して」

# サンドボックスで実行されるコード
import math
pi = math.pi
print(f"円周率: {pi:.10f}")

# 出力
円周率: 3.1415926536
```

## 制限事項

### 利用できない機能

1. **ネットワークアクセス**
   - HTTP/HTTPSリクエスト不可
   - 外部APIへのアクセス不可
   - Web検索は別の`web_search`ツールを使用

2. **ファイルI/O**
   - ホストファイルシステムへのアクセス不可
   - ファイル操作は別の`file_read`/`file_write`ツールを使用

3. **長時間実行**
   - 30秒以上かかる処理は強制終了
   - 大量データ処理には不向き

### 推奨される用途

✅ **適している**:
- 数値計算
- データ処理（小規模）
- アルゴリズム実装
- 文字列操作
- 数学関数の評価

❌ **適していない**:
- Web スクレイピング → `web_search`ツールを使用
- ファイル読み書き → `file_read`/`file_write`ツールを使用
- 大量データ処理 → リソース制限により失敗
- 長時間実行 → タイムアウトで中断

## トラブルシューティング

### Docker接続エラー

**症状**: "Docker client is not available"

**原因**: Docker sockへのアクセス権限不足

**解決策**:
```bash
# docker-compose.ymlを確認
volumes:
  - /var/run/docker.sock:/var/run/docker.sock

# agent_serviceを再起動
docker compose restart agent_service
```

### タイムアウトエラー

**症状**: "Timeout waiting for container"

**原因**: 実行が30秒を超えた

**解決策**:
- コードを最適化して高速化
- 処理を分割して複数ステップで実行
- リソース制限の緩和（sandbox_executor.pyを編集）

### メモリ不足エラー

**症状**: コンテナがOOM Killedで終了

**原因**: 256MBのメモリ制限を超過

**解決策**:
- データサイズを削減
- メモリ効率の良いアルゴリズムを使用
- 必要に応じて制限を緩和（`mem_limit='512m'`など）

## 今後の拡張

### Phase 4で追加予定

1. **より多様な実行環境**
   - Node.js サンドボックス
   - Go サンドボックス
   - シェルコマンド実行環境

2. **動的リソース調整**
   - タスクの複雑さに応じて制限を自動調整
   - 優先度に基づくリソース割り当て

3. **永続化サポート**
   - サンドボックス間でのデータ共有
   - 中間結果の保存・再利用

4. **監視・ログ機能**
   - リソース使用状況のメトリクス収集
   - 実行履歴の詳細ログ
   - 異常検知とアラート

## 参考

- [Docker Python SDK](https://docker-py.readthedocs.io/)
- [Docker Security Best Practices](https://docs.docker.com/engine/security/)
- [Container Resource Constraints](https://docs.docker.com/config/containers/resource_constraints/)
