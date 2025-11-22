"""音声入出力サービス(audio_service)のFlaskアプリケーション。

現時点ではモック実装であり、以下のエンドポイントを提供する:

- `/internal/stt`: アップロードされた音声に対して固定の文字列transcriptを返す
- `/internal/tts`: テキストに対して固定の音声URLを返す
"""

from flask import Flask, request, jsonify
import os

app = Flask(__name__)


@app.route('/internal/stt', methods=['POST'])
def stt():
    """音声ファイルからテキストへの変換(STT)を行うエンドポイント(モック)。"""
    # Expect file upload; for now, return mocked transcription
    f = request.files.get('file')
    if not f:
        return jsonify({'error': 'no file'}), 400
    # 将来的にはVoskでの音声認識結果を返す
    return jsonify({'transcript': 'mock transcription from audio file'})


@app.route('/internal/tts', methods=['POST'])
def tts():
    """テキストから音声データ(TTS)を生成するエンドポイント(モック)。"""
    data = request.json or {}
    text = data.get('text', '')
    if not text:
        return jsonify({'error': 'no text'}), 400
    # 将来的には実際に合成した音声のURLを返す
    return jsonify({'audio_url': '/static/sample.mp3'})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5003)
