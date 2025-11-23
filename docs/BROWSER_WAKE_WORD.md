# ブラウザベースのウェイクワード検出（Phase 3.5）

## 概要

Phase 3.5では、Webブラウザからもウェイクワード検出を利用できるように、**ハイブリッドモード**を実装しました。これにより、Raspberry Piのサーバーモードだけでなく、PC・スマートフォンのWebブラウザからも音声アシスタントの常駐モードが利用可能になります。

## アーキテクチャ

### 動作モード

システムは自動的に環境を検出し、以下の2つのモードから最適な方を選択します：

#### 1. サーバーモード（Raspberry Pi）

- **使用技術**: PyAudio + Porcupine (Python)
- **動作環境**: Raspberry Piなど、サーバー側に物理マイクがある環境
- **処理フロー**: 
  ```
  サーバーマイク → PyAudio → Porcupine → Vosk STT → LLM → gTTS → スピーカー
  ```
- **利点**:
  - サーバー側で全処理が完結
  - ブラウザへの負荷が少ない
  - 常時動作が可能

#### 2. ブラウザモード（Web）

- **使用技術**: Porcupine Web SDK + MediaRecorder API
- **動作環境**: Chrome、Safari、Firefoxなど、モダンWebブラウザ
- **処理フロー**:
  ```
  ブラウザマイク → Porcupine Web SDK → [検知] → MediaRecorder → 
  サーバー（WebM→WAV変換） → Vosk STT → LLM → gTTS → ブラウザ再生
  ```
- **利点**:
  - サーバーに物理マイク不要
  - PC・スマートフォンどちらでも利用可能
  - ユーザーのデバイスで直接ウェイクワードを検出

### 環境自動検出

システム起動時に以下のロジックで環境を検出します：

```javascript
async function detectEnvironment() {
  try {
    const res = await fetch('/api/wake-word/status');
    const data = await res.json();
    
    // サーバーが正常応答 → サーバーモード
    if (data.success !== false && data.server_available !== false) {
      isServerMode = true;
      return true;
    }
  } catch (error) {
    // サーバー利用不可 → ブラウザモード
  }
  
  isServerMode = false;
  return false;
}
```

## 実装内容

### 1. フロントエンド（index.html）

#### Porcupine Web SDK追加

```html
<!-- Porcupine Web SDK for browser-based wake word detection -->
<script src="https://unpkg.com/@picovoice/porcupine-web@3.0.1/dist/iife/index.js"></script>
<script src="https://unpkg.com/@picovoice/web-voice-processor@4.0.6/dist/iife/index.js"></script>
```

#### 主要機能

- **initBrowserWakeWord()**: Porcupine Web SDKの初期化
- **startBrowserWakeWord()**: ブラウザでウェイクワード検出を開始
- **stopBrowserWakeWord()**: ブラウザでウェイクワード検出を停止
- **onBrowserWakeWordDetected()**: ウェイクワード検出時のコールバック
- **startBrowserRecording()**: MediaRecorderで音声録音
- **processRecordedAudio()**: 録音した音声をサーバーに送信して処理
- **detectEnvironment()**: 環境検出
- **updateModeDisplay()**: モード表示の更新

#### UIの変更

- **モード表示**: サーバーモード/ブラウザモードの表示を追加
  - 🖥️ サーバーモード（Raspberry Pi）: 緑色
  - 🌐 ブラウザモード（Web）: 青色

### 2. バックエンド（audio_service/app.py）

#### 新規エンドポイント: `/api/audio/input`

ブラウザから録音した音声（WebM形式）を受け取り、以下の処理を実行：

1. **音声変換**: WebM → WAV（ffmpegを使用）
2. **音声認識**: Vosk STT
3. **LLM処理**: agent_serviceを呼び出し
4. **音声合成**: gTTS
5. **レスポンス**: テキスト・音声URLを返す

```python
@app.route('/api/audio/input', methods=['POST'])
def audio_input():
    # WebM音声を受信
    audio_file = request.files['audio']
    
    # WAVに変換
    subprocess.run(['ffmpeg', '-i', tmp_path, '-ar', '16000', '-ac', '1', wav_path])
    
    # STT → LLM → TTS
    text = stt_engine.transcribe_file(wav_path)
    response = requests.post('http://agent_service:8001/api/process', json={'query': text})
    audio_url = tts_engine.synthesize(response_text)
    
    return jsonify({'success': True, 'text': text, 'response': response_text, 'audio_url': audio_url})
```

### 3. API Gateway（api_gateway/app.py）

#### プロキシエンドポイント追加

```python
@app.route('/api/audio/input', methods=['POST'])
def audio_input():
    # ファイルアップロードをaudio_serviceに転送
    files = {'audio': (audio_file.filename, audio_file.stream, audio_file.content_type)}
    r = requests.post(f"{AUDIO_SERVICE_URL}/api/audio/input", files=files, timeout=30)
    return jsonify(r.json())
```

### 4. 設定ページ（settings.html）

ハイブリッドモードの説明を追加：

- サーバーモード vs ブラウザモードの違い
- 自動検出の仕組み
- Porcupineアクセスキーの取得方法

## セットアップ

### 1. サーバーモード（Raspberry Pi）

すでに実装済みのため、追加設定は不要です。

### 2. ブラウザモード（Web）

#### 必須: Porcupineアクセスキーの取得

1. [Picovoice Console](https://console.picovoice.ai/)にアクセス
2. アカウントを作成（無料）
3. アクセスキーを取得
4. `index.html`の以下の部分を編集：

```javascript
const accessKey = 'YOUR_ACCESS_KEY_HERE'; // ← ここにアクセスキーを入力
```

#### 動作確認

1. ブラウザでアプリケーションを開く
2. コンソールで環境検出結果を確認：
   - サーバーモード: `Environment: Server mode (Raspberry Pi)`
   - ブラウザモード: `Environment: Browser mode`
3. 「常駐モード開始」ボタンをクリック
4. ブラウザモードの場合、マイク権限を許可
5. ウェイクワード（例: "Jarvis"）を話す
6. 音声認識 → LLM応答 → 音声再生の流れを確認

## 対応ブラウザ

- ✅ Chrome 60+
- ✅ Edge 79+
- ✅ Safari 14.1+
- ✅ Firefox 55+
- ✅ モバイルブラウザ（iOS Safari, Android Chrome）

## 制限事項

### ブラウザモード

1. **アクセスキー必須**: Porcupineアクセスキーが必要（無料で取得可能）
2. **マイク権限**: ユーザーがマイクの使用を許可する必要がある
3. **HTTPSが推奨**: 本番環境ではHTTPSが必要（localhostは例外）
4. **バッテリー消費**: 常時マイク監視のため、モバイルでのバッテリー消費が増加

### サーバーモード

1. **物理マイク必須**: サーバー側に接続されたマイクが必要
2. **環境依存**: Raspberry Piなど、PyAudioが動作する環境が必要

## トラブルシューティング

### ブラウザモードが初期化できない

**症状**: `❌ ブラウザモードの初期化に失敗しました`

**原因と対処**:
1. **アクセスキー未設定**: `index.html`で`YOUR_ACCESS_KEY_HERE`を実際のキーに置き換える
2. **マイク権限がない**: ブラウザの設定でマイクアクセスを許可
3. **SDKロードエラー**: ネットワーク接続を確認（CDNからロード）

### 音声認識がうまくいかない

**症状**: ウェイクワードは検知されるが、その後の音声が認識されない

**原因と対処**:
1. **録音時間が短い**: 5秒間の録音タイムアウトを確認
2. **音声が小さい**: マイク音量を上げる
3. **ノイズが多い**: 静かな環境で試す

### サーバーモードとブラウザモードの切り替え

システムは自動検出のため、手動切り替えはできません。サーバーモードを強制的に使用したい場合は、以下のロジックを修正してください：

```javascript
// detectEnvironment()関数を変更
async function detectEnvironment() {
  // サーバーモード強制
  isServerMode = true;
  updateModeDisplay('server');
  return true;
}
```

## 今後の拡張予定

### Phase 3.6（予定）

- [ ] アクセスキーの設定UI（環境変数または設定ファイル）
- [ ] ブラウザモードでのカスタムウェイクワード対応
- [ ] 録音時間の自動調整（音声検出ベース）
- [ ] Web Speech APIとの統合オプション
- [ ] オフライン動作（Service Worker + WASM）

## 参考資料

- [Porcupine Web SDK Documentation](https://picovoice.ai/docs/porcupine/)
- [MediaRecorder API](https://developer.mozilla.org/en-US/docs/Web/API/MediaRecorder)
- [Web Audio API](https://developer.mozilla.org/en-US/docs/Web/API/Web_Audio_API)
- [getUserMedia API](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia)

## まとめ

Phase 3.5の実装により、以下が実現されました：

✅ **Webブラウザでの常駐モード**: PC・スマートフォンどちらでも利用可能  
✅ **ハイブリッド動作**: サーバー環境に応じて最適なモードを自動選択  
✅ **既存機能の維持**: Raspberry Piモードは従来通り動作  
✅ **柔軟な拡張性**: 今後のカスタマイズが容易な設計

これで、どこからでも音声アシスタントを利用できるようになりました！
