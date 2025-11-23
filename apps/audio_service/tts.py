"""音声合成（TTS: Text-to-Speech）モジュール。

gTTSを使用してテキストから音声を生成する。
"""

import logging
import os
import hashlib
from typing import Optional

try:
    from gtts import gTTS
    GTTS_AVAILABLE = True
except ImportError:
    GTTS_AVAILABLE = False
    logging.warning("gTTS not available. TTS will use mock mode.")

from .config import TTS_LANGUAGE, TTS_SLOW, TTS_OUTPUT_DIR

logger = logging.getLogger(__name__)


class TTSEngine:
    """音声合成エンジンのクラス。"""
    
    def __init__(self, language: str = TTS_LANGUAGE, slow: bool = TTS_SLOW, output_dir: str = TTS_OUTPUT_DIR):
        """音声合成エンジンを初期化する。
        
        Args:
            language: 言語コード（'ja', 'en'等）
            slow: 遅い速度で読み上げるか
            output_dir: 音声ファイルの出力ディレクトリ
        """
        self.language = language
        self.slow = slow
        self.output_dir = output_dir
        
        # 出力ディレクトリを作成
        os.makedirs(self.output_dir, exist_ok=True)
        
        if not GTTS_AVAILABLE:
            logger.warning("gTTS not available. TTS will use mock mode.")
    
    def synthesize(self, text: str, output_filename: Optional[str] = None) -> Optional[str]:
        """テキストを音声に変換してファイルに保存する。
        
        Args:
            text: 読み上げるテキスト
            output_filename: 出力ファイル名（省略時は自動生成）
        
        Returns:
            生成された音声ファイルのパス。失敗した場合はNone。
        """
        if not text or not text.strip():
            logger.warning("Empty text provided for TTS")
            return None
        
        # ファイル名を生成（テキストのハッシュ値を使用してキャッシュ可能に）
        if output_filename is None:
            text_hash = hashlib.md5(text.encode('utf-8')).hexdigest()
            output_filename = f"tts_{text_hash}.mp3"
        
        output_path = os.path.join(self.output_dir, output_filename)
        
        # 既存ファイルがあればそれを返す（キャッシュ）
        if os.path.exists(output_path):
            logger.info(f"Using cached TTS file: {output_path}")
            return output_path
        
        if not GTTS_AVAILABLE:
            logger.warning("gTTS not available. Creating mock audio file.")
            # モックファイルを作成
            with open(output_path, 'wb') as f:
                f.write(b'MOCK_AUDIO_DATA')
            return output_path
        
        try:
            logger.info(f"Generating speech for text: {text[:100]}...")
            
            # gTTSで音声生成
            tts = gTTS(text=text, lang=self.language, slow=self.slow)
            tts.save(output_path)
            
            logger.info(f"Speech generated successfully: {output_path}")
            return output_path
        
        except Exception as e:
            logger.error(f"Error during speech synthesis: {e}")
            return None
    
    def synthesize_to_bytes(self, text: str) -> Optional[bytes]:
        """テキストを音声に変換してバイト列として返す。
        
        Args:
            text: 読み上げるテキスト
        
        Returns:
            音声データ（MP3形式）のバイト列。失敗した場合はNone。
        """
        output_path = self.synthesize(text)
        
        if output_path and os.path.exists(output_path):
            try:
                with open(output_path, 'rb') as f:
                    return f.read()
            except Exception as e:
                logger.error(f"Error reading audio file: {e}")
                return None
        
        return None
    
    def clear_cache(self):
        """キャッシュされた音声ファイルを削除する。"""
        try:
            for filename in os.listdir(self.output_dir):
                if filename.startswith('tts_') and filename.endswith('.mp3'):
                    file_path = os.path.join(self.output_dir, filename)
                    os.remove(file_path)
                    logger.info(f"Removed cached file: {file_path}")
        except Exception as e:
            logger.error(f"Error clearing cache: {e}")


# グローバルインスタンス
_tts_engine = None


def get_tts_engine() -> TTSEngine:
    """TTSエンジンのシングルトンインスタンスを取得する。"""
    global _tts_engine
    if _tts_engine is None:
        _tts_engine = TTSEngine()
    return _tts_engine
