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

from stt import get_stt_engine
from tts import get_tts_engine

# ロギング設定
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = Flask(__name__)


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
        tts_engine = get_tts_engine()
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
    from config import TTS_OUTPUT_DIR
    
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


if __name__ == '__main__':
    logger.info("Starting audio service...")
    app.run(host='0.0.0.0', port=5003)
