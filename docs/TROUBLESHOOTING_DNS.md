# DNS解決問題のトラブルシューティング

## 発生した問題

`api.openrouter.ai` のDNS解決ができない。

## 診断結果

- ✅ `google.com` は解決できる
- ❌ `api.openrouter.ai` は解決できない（ホスト・コンテナ両方）

## 考えられる原因

1. OpenRouterのDNS一時的な障害
2. ネットワーク環境による制限
3. ISPレベルでのブロック

## 回避策

### 1. エコーモードで動作確認

`.env` ファイルで `LLM_API_KEY` をコメントアウト:

```bash
# LLM_API_KEY=sk-or-v1-...
```

これでエコーモードで動作し、システム全体の動作確認ができます。

### 2. 別のLLM APIを使用

OpenAI APIを試す場合:

```bash
LLM_API_KEY=sk-...  # OpenAIのAPIキー
LLM_API_URL=https://api.openai.com/v1/chat/completions
LLM_MODEL=gpt-3.5-turbo
```

### 3. ネットワーク確認

```bash
# ホスト側での確認
nslookup api.openrouter.ai
dig api.openrouter.ai

# 別のDNSサーバーを試す
nslookup api.openrouter.ai 1.1.1.1
```

### 4. Docker Desktop再起動

```bash
# Docker Desktopを完全再起動
docker compose down
# Docker Desktop GUIから「Restart」
docker compose up -d
```

## 現在の対応

エラーハンドリングを改善し、API呼び出しエラーの場合でも500ではなく200でエラーメッセージを返すようにしました。
