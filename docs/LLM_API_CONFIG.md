# OpenAI互換API設定ガイド

このプロジェクトでは、OpenAI互換のAPIエンドポイントを柔軟に設定できます。

## 環境変数

以下の環境変数で設定を変更できます:

### `LLM_API_KEY`
APIキー（必須）。未設定の場合はエコーモックモードで動作します。

### `LLM_API_URL`
APIエンドポイントのURL。

**デフォルト**: `https://api.openrouter.ai/v1/chat/completions`

**例**:
- OpenAI: `https://api.openai.com/v1/chat/completions`
- Azure OpenAI: `https://your-resource.openai.azure.com/openai/deployments/your-deployment/chat/completions?api-version=2023-05-15`
- ローカル（Ollama等）: `http://localhost:11434/v1/chat/completions`

### `LLM_MODEL`
使用するモデル名。

**デフォルト**: `gpt-4o-mini`

**例**:
- OpenAI: `gpt-4`, `gpt-3.5-turbo`
- OpenRouter: `anthropic/claude-3-opus`, `google/gemini-pro`
- Ollama: `llama2`, `mistral`

## 設定例

### .env ファイル

```bash
# OpenRouter を使用する場合
LLM_API_KEY=sk-or-v1-xxxxx
LLM_API_URL=https://api.openrouter.ai/v1/chat/completions
LLM_MODEL=anthropic/claude-3-sonnet

# OpenAI を使用する場合
LLM_API_KEY=sk-xxxxx
LLM_API_URL=https://api.openai.com/v1/chat/completions
LLM_MODEL=gpt-4

# ローカルのOllamaを使用する場合
LLM_API_KEY=dummy
LLM_API_URL=http://host.docker.internal:11434/v1/chat/completions
LLM_MODEL=llama2
```

### 後方互換性

既存の `OPENROUTER_API_KEY` 環境変数も引き続きサポートされますが、`LLM_API_KEY` が優先されます。

## 起動方法

```bash
# .env ファイルを編集後
docker compose up -d --build

# または環境変数を直接指定
LLM_API_KEY=your-key docker compose up -d
```
