"""音声サービスの設定管理。

環境変数から設定を読み込み、デフォルト値を提供する。
"""

import os

# Voskモデル設定
VOSK_MODEL_PATH = os.getenv('VOSK_MODEL_PATH', '/models/vosk-model-ja-0.22')
VOSK_SAMPLE_RATE = int(os.getenv('VOSK_SAMPLE_RATE', '16000'))

# Porcupineウェイクワード設定
PORCUPINE_ACCESS_KEY = os.getenv('PORCUPINE_ACCESS_KEY', '')
PORCUPINE_KEYWORD = os.getenv('PORCUPINE_KEYWORD', 'jarvis')  # alexa, computer, jarvis等
PORCUPINE_SENSITIVITY = float(os.getenv('PORCUPINE_SENSITIVITY', '0.5'))

# オーディオ設定
AUDIO_SAMPLE_RATE = int(os.getenv('AUDIO_SAMPLE_RATE', '16000'))
AUDIO_CHUNK_SIZE = int(os.getenv('AUDIO_CHUNK_SIZE', '1024'))
AUDIO_CHANNELS = int(os.getenv('AUDIO_CHANNELS', '1'))

# 録音設定
RECORDING_TIMEOUT = int(os.getenv('RECORDING_TIMEOUT', '10'))  # 最大録音時間（秒）
SILENCE_THRESHOLD = int(os.getenv('SILENCE_THRESHOLD', '500'))  # 無音判定閾値
SILENCE_DURATION = float(os.getenv('SILENCE_DURATION', '1.5'))  # 無音継続時間（秒）

# TTS設定
TTS_LANGUAGE = os.getenv('TTS_LANGUAGE', 'ja')
TTS_SLOW = os.getenv('TTS_SLOW', 'false').lower() == 'true'
TTS_OUTPUT_DIR = os.getenv('TTS_OUTPUT_DIR', '/data/audio_output')

# API設定
API_GATEWAY_URL = os.getenv('API_GATEWAY_URL', 'http://api-gateway:5080')

# 状態管理
STATE_IDLE = 'idle'
STATE_WAKE_DETECTED = 'wake_detected'
STATE_LISTENING = 'listening'
STATE_PROCESSING = 'processing'
STATE_SPEAKING = 'speaking'
STATE_ERROR = 'error'
