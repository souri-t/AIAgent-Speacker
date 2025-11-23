"""音声入出力サービス(audio_service)のFlaskアプリケーション。

以下のエンドポイントを提供する:

- `/internal/stt`: 音声ファイルをテキストに変換（Vosk）
- `/internal/tts`: テキストを音声ファイルに変換（gTTS）
- `/api/audio/devices`: 利用可能なオーディオデバイス一覧
"""

from flask import Flask, request, jsonify, send_file
import os
import logging
import tempfile
import json

from .stt import get_stt_engine
from .tts import TTSEngine
from .state_machine import get_voice_assistant_state

# ロギング設定
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# アプリケーション設定
app = Flask(__name__)

# Config file path
CONFIG_FILE = '/data/audio_config.json'

# Global TTS engine instance
_tts_engine = None


def load_audio_config():
    """Load saved audio config from JSON file."""
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Error loading audio config: {e}")
    return {}


def save_audio_config(config):
    """Save audio config to JSON file."""
    try:
        os.makedirs(os.path.dirname(CONFIG_FILE), exist_ok=True)
        with open(CONFIG_FILE, 'w') as f:
            json.dump(config, f, indent=2)
        return True
    except Exception as e:
        logger.error(f"Error saving audio config: {e}")
        return False


def get_tts_engine_with_config():
    """Get TTS engine instance using saved configuration."""
    global _tts_engine
    
    if _tts_engine is None:
        # Load saved config
        saved_config = load_audio_config()
        tts_language = saved_config.get('tts_language', os.getenv('TTS_LANGUAGE', 'ja'))
        
        # Initialize TTS engine with saved language
        from .config import TTS_SLOW, TTS_OUTPUT_DIR
        _tts_engine = TTSEngine(
            language=tts_language,
            slow=TTS_SLOW,
            output_dir=TTS_OUTPUT_DIR
        )
        logger.info(f"TTS engine initialized with language: {tts_language}")
    
    return _tts_engine

def load_audio_config():
    """音声設定をファイルから読み込む。"""
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Failed to load config: {e}")
    return {}

def save_audio_config(config):
    """音声設定をファイルに保存する。"""
    try:
        os.makedirs(os.path.dirname(CONFIG_FILE), exist_ok=True)
        with open(CONFIG_FILE, 'w') as f:
            json.dump(config, f, indent=2)
        return True
    except Exception as e:
        logger.error(f"Failed to save config: {e}")
        return False


@app.route('/internal/stt', methods=['POST'])
def stt():
    """音声ファイルからテキストへの変換(STT)を行うエンドポイント。
    
    音声ファイル（WAV形式推奨）をアップロードすると、
    Voskで音声認識を行い、テキストを返す。
    """
    logger.info("Received STT request")
    
    # ファイルの確認
    if 'file' not in request.files:
        logger.warning("No file in request")
        return jsonify({'error': 'no file'}), 400
    
    audio_file = request.files['file']
    
    if audio_file.filename == '':
        logger.warning("Empty filename")
        return jsonify({'error': 'empty filename'}), 400
    
    try:
        # 一時ファイルに保存
        with tempfile.NamedTemporaryFile(delete=False, suffix='.wav') as tmp_file:
            audio_file.save(tmp_file.name)
            tmp_path = tmp_file.name
        
        logger.info(f"Audio file saved to {tmp_path}")
        
        # STT実行
        stt_engine = get_stt_engine()
        transcript = stt_engine.transcribe_file(tmp_path)
        
        # 一時ファイル削除
        os.remove(tmp_path)
        
        if transcript:
            logger.info(f"Transcription successful: {transcript[:100]}...")
            return jsonify({'transcript': transcript})
        else:
            logger.warning("Transcription failed or no speech detected")
            return jsonify({'error': 'no speech detected'}), 400
    
    except Exception as e:
        logger.error(f"Error during STT: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500


@app.route('/internal/tts', methods=['POST'])
def tts():
    """テキストから音声データ(TTS)を生成するエンドポイント。
    
    JSONで{'text': '読み上げるテキスト'}を送信すると、
    gTTSで音声ファイルを生成し、そのパスを返す。
    """
    logger.info("Received TTS request")
    
    data = request.json or {}
    text = data.get('text', '')
    
    if not text:
        logger.warning("No text in request")
        return jsonify({'error': 'no text'}), 400
    
    try:
        # TTS実行
        tts_engine = get_tts_engine_with_config()
        audio_path = tts_engine.synthesize(text)
        
        if audio_path:
            logger.info(f"TTS successful: {audio_path}")
            # ファイル名を返す（フルパスではなく）
            filename = os.path.basename(audio_path)
            return jsonify({'audio_url': f'/audio/{filename}'})
        else:
            logger.warning("TTS failed")
            return jsonify({'error': 'TTS generation failed'}), 500
    
    except Exception as e:
        logger.error(f"Error during TTS: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500


@app.route('/audio/<filename>')
def serve_audio(filename):
    """生成された音声ファイルを配信する。"""
    from .config import TTS_OUTPUT_DIR
    
    file_path = os.path.join(TTS_OUTPUT_DIR, filename)
    
    if not os.path.exists(file_path):
        logger.warning(f"Audio file not found: {file_path}")
        return jsonify({'error': 'file not found'}), 404
    
    return send_file(file_path, mimetype='audio/mpeg')


@app.route('/api/audio/devices', methods=['GET'])
def audio_devices():
    """利用可能なオーディオデバイス一覧を返す。
    
    PyAudioが利用可能な場合、実際のデバイスリストを返す。
    利用できない場合はモックデータを返す。
    """
    try:
        import pyaudio
        
        p = pyaudio.PyAudio()
        devices = []
        
        for i in range(p.get_device_count()):
            device_info = p.get_device_info_by_index(i)
            devices.append({
                'index': i,
                'name': device_info['name'],
                'max_input_channels': device_info['maxInputChannels'],
                'max_output_channels': device_info['maxOutputChannels'],
                'default_sample_rate': device_info['defaultSampleRate']
            })
        
        p.terminate()
        
        return jsonify({'devices': devices})
    
    except ImportError:
        logger.warning("PyAudio not available. Returning mock devices.")
        return jsonify({
            'devices': [
                {'index': 0, 'name': 'Default Input', 'max_input_channels': 2, 'max_output_channels': 0, 'default_sample_rate': 16000},
                {'index': 1, 'name': 'Default Output', 'max_input_channels': 0, 'max_output_channels': 2, 'default_sample_rate': 44100}
            ]
        })
    
    except Exception as e:
        logger.error(f"Error getting audio devices: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/health', methods=['GET'])
def health():
    """ヘルスチェックエンドポイント。"""
    return jsonify({'status': 'healthy', 'service': 'audio_service'})


# ==========================================
# ウェイクワード・常駐モード関連エンドポイント
# ==========================================

@app.route('/api/wake-word/start', methods=['POST'])
def start_wake_word():
    """ウェイクワード検知を開始する（常駐モード開始）。"""
    logger.info("Received request to start wake word detection")
    
    try:
        assistant = get_voice_assistant_state()
        
        if assistant.is_running:
            return jsonify({
                'success': False,
                'message': 'Wake word detection is already running'
            }), 400
        
        success = assistant.start()
        
        if success:
            return jsonify({
                'success': True,
                'message': 'Wake word detection started',
                'state': assistant.get_state()
            })
        else:
            return jsonify({
                'success': False,
                'message': 'Failed to start wake word detection'
            }), 500
    
    except Exception as e:
        logger.error(f"Error starting wake word detection: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500


@app.route('/api/wake-word/stop', methods=['POST'])
def stop_wake_word():
    """ウェイクワード検知を停止する（常駐モード停止）。"""
    logger.info("Received request to stop wake word detection")
    
    try:
        assistant = get_voice_assistant_state()
        assistant.stop()
        
        return jsonify({
            'success': True,
            'message': 'Wake word detection stopped',
            'state': assistant.get_state()
        })
    
    except Exception as e:
        logger.error(f"Error stopping wake word detection: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500


@app.route('/api/wake-word/status', methods=['GET'])
def wake_word_status():
    """ウェイクワード検知の状態を取得する。"""
    try:
        assistant = get_voice_assistant_state()
        
        return jsonify({
            'is_running': assistant.is_running,
            'current_state': assistant.get_state()
        })
    
    except Exception as e:
        logger.error(f"Error getting wake word status: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/wake-word/config', methods=['GET', 'POST'])
def wake_word_config():
    """ウェイクワード設定を取得・更新する。"""
    from .config import PORCUPINE_KEYWORD, PORCUPINE_SENSITIVITY
    
    if request.method == 'GET':
        # 保存された設定を読み込む
        saved_config = load_audio_config()
        
        # 現在の設定を返す（保存された設定を優先）
        return jsonify({
            'keyword': saved_config.get('keyword', PORCUPINE_KEYWORD),
            'sensitivity': saved_config.get('sensitivity', PORCUPINE_SENSITIVITY),
            'tts_language': saved_config.get('tts_language', 'ja')
        })
    
    elif request.method == 'POST':
        # 設定を更新
        data = request.json or {}
        
        # 現在の設定を読み込む
        config = load_audio_config()
        
        # 新しい設定をマージ
        if 'keyword' in data:
            config['keyword'] = data['keyword']
        if 'sensitivity' in data:
            config['sensitivity'] = float(data['sensitivity'])
        if 'tts_language' in data:
            config['tts_language'] = data['tts_language']
        
        # 設定を保存
        if save_audio_config(config):
            logger.info(f"Audio config saved: {config}")
            
            # Reset wake word detector and TTS engine to use new settings
            try:
                from .wake_word import reset_wake_word_detector
                reset_wake_word_detector()
                logger.info("Wake word detector reset")
            except Exception as e:
                logger.warning(f"Failed to reset wake word detector: {e}")
            
            # Reset TTS engine by clearing global instance
            global _tts_engine
            _tts_engine = None
            logger.info("TTS engine reset")
            
            return jsonify({
                'success': True,
                'message': 'Configuration saved and applied',
                'config': config
            })
        else:
            return jsonify({
                'success': False,
                'message': 'Failed to save configuration'
            }), 500


@app.route('/api/voice/manual', methods=['POST'])
def manual_voice_trigger():
    """手動音声トリガー（テキスト入力から音声応答）。
    
    ウェイクワードなしで直接テキストを送信し、音声応答を生成する。
    """
    logger.info("Received manual voice trigger request")
    
    data = request.json or {}
    user_input = data.get('text', '')
    
    if not user_input:
        return jsonify({'error': 'no text provided'}), 400
    
    try:
        assistant = get_voice_assistant_state()
        result = assistant.manual_trigger(user_input)
        
        if result.get('success'):
            return jsonify(result)
        else:
            return jsonify(result), 500
    except Exception as e:
        logger.error(f"Error in manual voice trigger: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500


@app.route('/api/audio/input', methods=['POST'])
def audio_input():
    """ブラウザから録音した音声を受け取り、STT→LLM→TTSの処理を行う。
    
    ブラウザベースのウェイクワード検出で使用される。
    """
    logger.info("Received audio input from browser")
    
    if 'audio' not in request.files:
        return jsonify({'error': 'no audio file provided'}), 400
    
    audio_file = request.files['audio']
    
    if audio_file.filename == '':
        return jsonify({'error': 'empty filename'}), 400
    
    try:
        # 一時ファイルに保存
        import tempfile
        import os
        
        with tempfile.NamedTemporaryFile(delete=False, suffix='.webm') as tmp:
            audio_file.save(tmp.name)
            tmp_path = tmp.name
        
        try:
            # WebMをWAVに変換（ffmpegを使用）
            wav_path = tmp_path.replace('.webm', '.wav')
            
            import subprocess
            result = subprocess.run(
                ['ffmpeg', '-y', '-i', tmp_path, '-ar', '16000', '-ac', '1', wav_path],
                capture_output=True,
                text=True
            )
            
            if result.returncode != 0:
                logger.error(f"FFmpeg error: {result.stderr}")
                return jsonify({'error': 'audio conversion failed'}), 500
            
            # 音声認識
            stt_engine = get_stt_engine()
            transcribed_text = stt_engine.transcribe_file(wav_path)
            
            logger.info(f"Transcribed from browser: {transcribed_text}")
            
            if not transcribed_text or transcribed_text.strip() == '':
                return jsonify({
                    'success': False,
                    'error': 'no speech detected'
                })
            
            # LLM処理（api-gatewayの/api/chatを呼び出し）
            api_gateway_url = 'http://api-gateway:5000/api/chat'
            
            import requests
            try:
                logger.info(f"Calling api-gateway with message: {transcribed_text}")
                llm_response = requests.post(
                    api_gateway_url,
                    json={
                        'text': transcribed_text,
                        'session_id': 'voice_session'
                    },
                    timeout=30
                )
                
                logger.info(f"api-gateway response status: {llm_response.status_code}")
                
                if llm_response.status_code == 200:
                    response_data = llm_response.json()
                    logger.info(f"api-gateway response data: {response_data}")
                    response_text = response_data.get('text', 'エラーが発生しました。')
                else:
                    logger.error(f"api-gateway error response: {llm_response.text}")
                    response_text = 'エラーが発生しました。'
            except requests.RequestException as e:
                logger.error(f"Error calling api-gateway: {e}")
                response_text = 'エラーが発生しました。'
            
            # TTS生成
            tts_engine = get_tts_engine_with_config()
            audio_url = tts_engine.synthesize(response_text)
            
            return jsonify({
                'success': True,
                'text': transcribed_text,
                'response': response_text,
                'audio_url': audio_url
            })
            
        finally:
            # 一時ファイルを削除
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            if os.path.exists(wav_path):
                os.remove(wav_path)
    
    except Exception as e:
        logger.error(f"Error in manual voice trigger: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500


if __name__ == '__main__':
    logger.info("Starting audio service...")
    app.run(host='0.0.0.0', port=5003)
