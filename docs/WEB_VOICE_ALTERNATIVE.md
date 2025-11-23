# Web環境での音声アシスタント実装案

## 現在の問題

常駐モードは`audio_service`コンテナがRaspberry Piのマイクに直接アクセスする設計のため、Web環境（ブラウザのみ）では動作しません。

## 代替案

### オプション1: ブラウザベースのウェイクワード検知（推奨）

#### 技術スタック
- **Web Speech API**: ブラウザ標準の音声認識
- **Porcupine Web SDK**: ブラウザで動作するウェイクワード検知
- **MediaRecorder API**: 音声録音

#### 実装概要

```javascript
// 1. Porcupine Web SDKを使用
import { PorcupineWorker } from '@picovoice/porcupine-web';

// 2. ウェイクワード検知
const porcupine = await PorcupineWorker.create(
  accessKey,
  ['jarvis'], // ウェイクワード
  (detection) => {
    if (detection !== null) {
      startRecording(); // 録音開始
    }
  }
);

// 3. 音声録音 → サーバー送信
async function startRecording() {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const mediaRecorder = new MediaRecorder(stream);
  
  // 録音データを収集
  const chunks = [];
  mediaRecorder.ondataavailable = (e) => chunks.push(e.data);
  
  // 停止時にサーバー送信
  mediaRecorder.onstop = async () => {
    const blob = new Blob(chunks, { type: 'audio/webm' });
    const formData = new FormData();
    formData.append('file', blob);
    
    // audio_serviceにSTTリクエスト
    const res = await fetch('/api/audio/input', {
      method: 'POST',
      body: formData
    });
    
    const data = await res.json();
    handleResponse(data.text_response);
  };
  
  mediaRecorder.start();
  
  // 一定時間後に自動停止
  setTimeout(() => mediaRecorder.stop(), 5000);
}

// 4. TTS音声を再生
function handleResponse(text) {
  fetch('/api/audio/tts', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text })
  })
  .then(res => res.json())
  .then(data => {
    const audio = new Audio(data.audio_url);
    audio.play();
  });
}
```

#### メリット
- ✅ Webブラウザだけで完全動作
- ✅ Raspberry Pi不要
- ✅ クライアントのマイクを使用
- ✅ Porcupineの高精度ウェイクワード検知

#### デメリット
- ⚠️ Porcupine Web SDKのアクセスキー必要
- ⚠️ ブラウザの互換性に依存
- ⚠️ 初回ロード時のSDKダウンロードが必要

---

### オプション2: ボタンクリック式（現在実装済み）

**手動音声トリガー**機能は既に実装済みです。

#### 使い方
1. サイドバーの「手動入力」ボタンをクリック
2. テキストを入力
3. LLMが応答
4. 音声が再生される

#### 特徴
- ✅ 現在の実装で動作
- ✅ ウェイクワード不要
- ✅ シンプルで確実

---

### オプション3: ブラウザのWeb Speech API

ブラウザ標準のWeb Speech APIを使う方法。

```javascript
// SpeechRecognition API
const recognition = new (window.SpeechRecognition || window.webkitSpeechRecognition)();
recognition.lang = 'ja-JP';
recognition.continuous = true; // 継続的に認識

recognition.onresult = (event) => {
  const transcript = event.results[event.results.length - 1][0].transcript;
  
  // ウェイクワードチェック
  if (transcript.toLowerCase().includes('ジャービス')) {
    recognition.stop(); // 認識を一時停止
    
    // 録音開始して音声をサーバーに送信
    handleVoiceCommand();
  }
};

recognition.start();
```

#### メリット
- ✅ 追加ライブラリ不要
- ✅ ブラウザ標準API
- ✅ 簡単に実装可能

#### デメリット
- ⚠️ ウェイクワード検知精度が低い
- ⚠️ オンライン必須（Googleサーバー使用）
- ⚠️ ブラウザによって動作が異なる

---

## 推奨実装: ハイブリッドアプローチ

### Phase 3.5として実装

1. **Raspberry Pi環境**: 現在の常駐モード（サーバー側処理）
2. **Web環境**: Porcupine Web SDK版（ブラウザ側処理）

環境を自動検知して適切な方式を選択：

```javascript
async function initVoiceAssistant() {
  const isRaspberryPi = await checkIfRaspberryPi();
  
  if (isRaspberryPi) {
    // サーバー側常駐モード（現在の実装）
    await fetch('/api/wake-word/start', { method: 'POST' });
  } else {
    // ブラウザ側ウェイクワード検知（新実装）
    await initPorcupineWeb();
  }
}
```

---

## 実装優先度

### 今すぐ使える
- ✅ 手動音声トリガー（実装済み）
- ✅ 音声合成（TTS）再生（実装済み）

### 短期実装（Phase 3.5）
- 🔧 Porcupine Web SDK統合
- 🔧 ブラウザ音声録音 → サーバー送信

### 長期実装（Phase 4+）
- 📅 完全オフライン対応
- 📅 カスタムウェイクワード
- 📅 音声波形表示

---

## 結論

**現在の常駐モードはRaspberry Pi専用**ですが、以下の方法でWeb環境でも音声アシスタントを利用できます：

1. **今すぐ**: 「手動入力」ボタンを使う
2. **Phase 3.5**: Porcupine Web SDKを統合してブラウザでウェイクワード検知
3. **Phase 4**: 環境に応じて自動切り替え

Webブラウザのみで完全な音声アシスタントを実現するには、**Phase 3.5の実装が必要**です。
