"""音声認識（STT: Speech-to-Text）モジュール。

Voskを使用してオフライン音声認識を実行する。
"""

import json
import logging
import os
from typing import Optional
import wave

try:
    from vosk import Model, KaldiRecognizer
    VOSK_AVAILABLE = True
except ImportError:
    VOSK_AVAILABLE = False
    logging.warning("Vosk not available. STT will use mock mode.")

from .config import VOSK_MODEL_PATH, VOSK_SAMPLE_RATE

logger = logging.getLogger(__name__)


class STTEngine:
    """音声認識エンジンのクラス。"""
    
    def __init__(self, model_path: str = VOSK_MODEL_PATH, sample_rate: int = VOSK_SAMPLE_RATE):
        """音声認識エンジンを初期化する。
        
        Args:
            model_path: Voskモデルのパス
            sample_rate: サンプリングレート（Hz）
        """
        self.model_path = model_path
        self.sample_rate = sample_rate
        self.model = None
        self.recognizer = None
        
        if VOSK_AVAILABLE:
            self._load_model()
    
    def _load_model(self):
        """Voskモデルをロードする。"""
        try:
            if not os.path.exists(self.model_path):
                logger.warning(f"Vosk model not found at {self.model_path}. Using mock mode.")
                return
            
            logger.info(f"Loading Vosk model from {self.model_path}")
            self.model = Model(self.model_path)
            logger.info("Vosk model loaded successfully")
        except Exception as e:
            logger.error(f"Failed to load Vosk model: {e}")
            self.model = None
    
    def transcribe_file(self, audio_file_path: str) -> Optional[str]:
        """音声ファイルをテキストに変換する。
        
        Args:
            audio_file_path: 音声ファイルのパス（WAV形式）
        
        Returns:
            認識されたテキスト。失敗した場合はNone。
        """
        if not VOSK_AVAILABLE or self.model is None:
            logger.warning("Vosk not available. Returning mock transcription.")
            return "これはモック音声認識の結果です"
        
        try:
            # WAVファイルを開く
            with wave.open(audio_file_path, "rb") as wf:
                # サンプリングレートの確認
                if wf.getframerate() != self.sample_rate:
                    logger.warning(
                        f"Audio sample rate {wf.getframerate()} doesn't match "
                        f"expected {self.sample_rate}. Results may be inaccurate."
                    )
                
                # 認識器を作成
                rec = KaldiRecognizer(self.model, wf.getframerate())
                rec.SetWords(True)
                
                # 音声データを処理
                results = []
                while True:
                    data = wf.readframes(4000)
                    if len(data) == 0:
                        break
                    
                    if rec.AcceptWaveform(data):
                        result = json.loads(rec.Result())
                        if 'text' in result and result['text']:
                            results.append(result['text'])
                
                # 最終結果を取得
                final_result = json.loads(rec.FinalResult())
                if 'text' in final_result and final_result['text']:
                    results.append(final_result['text'])
                
                # 結果を結合
                full_text = ' '.join(results).strip()
                
                if full_text:
                    logger.info(f"Transcription successful: {full_text[:100]}...")
                    return full_text
                else:
                    logger.warning("No speech detected in audio file")
                    return None
        
        except Exception as e:
            logger.error(f"Error during transcription: {e}")
            return None
    
    def transcribe_bytes(self, audio_data: bytes, sample_rate: int = None) -> Optional[str]:
        """音声データ（バイト列）をテキストに変換する。
        
        Args:
            audio_data: 音声データ（RAW PCM）
            sample_rate: サンプリングレート（省略時はデフォルト値）
        
        Returns:
            認識されたテキスト。失敗した場合はNone。
        """
        if not VOSK_AVAILABLE or self.model is None:
            logger.warning("Vosk not available. Returning mock transcription.")
            return "これはモック音声認識の結果です"
        
        try:
            rate = sample_rate or self.sample_rate
            rec = KaldiRecognizer(self.model, rate)
            rec.SetWords(True)
            
            # データを処理
            if rec.AcceptWaveform(audio_data):
                result = json.loads(rec.Result())
            else:
                result = json.loads(rec.PartialResult())
            
            text = result.get('text', '').strip()
            
            if text:
                logger.info(f"Transcription successful: {text[:100]}...")
                return text
            else:
                logger.warning("No speech detected in audio data")
                return None
        
        except Exception as e:
            logger.error(f"Error during transcription: {e}")
            return None


# グローバルインスタンス
_stt_engine = None


def get_stt_engine() -> STTEngine:
    """STTエンジンのシングルトンインスタンスを取得する。"""
    global _stt_engine
    if _stt_engine is None:
        _stt_engine = STTEngine()
    return _stt_engine
