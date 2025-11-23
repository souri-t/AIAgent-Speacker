"""ウェイクワード検知モジュール。

Picovoice Porcupineを使用してウェイクワードを検知する。
"""

import logging
import struct
import os
import json
from typing import Optional, Callable

# Porcupineの利用可能性をチェック（遅延インポート）
PORCUPINE_AVAILABLE = False
pvporcupine = None

def _try_import_porcupine():
    """Porcupineのインポートを試みる。"""
    global PORCUPINE_AVAILABLE, pvporcupine
    if pvporcupine is not None or PORCUPINE_AVAILABLE:
        return PORCUPINE_AVAILABLE
    
    try:
        import pvporcupine as pv
        pvporcupine = pv
        PORCUPINE_AVAILABLE = True
        logging.info("Porcupine successfully loaded")
        return True
    except (ImportError, NotImplementedError, Exception) as e:
        PORCUPINE_AVAILABLE = False
        logging.warning(f"Porcupine not available: {e}. Wake word detection will use mock mode.")
        return False

from .config import PORCUPINE_ACCESS_KEY, PORCUPINE_KEYWORD, PORCUPINE_SENSITIVITY

logger = logging.getLogger(__name__)


class WakeWordDetector:
    """ウェイクワード検知クラス。"""
    
    def __init__(
        self,
        access_key: str = PORCUPINE_ACCESS_KEY,
        keyword: str = PORCUPINE_KEYWORD,
        sensitivity: float = PORCUPINE_SENSITIVITY
    ):
        """ウェイクワード検知器を初期化する。
        
        Args:
            access_key: Picovoice APIアクセスキー
            keyword: 検知するキーワード（'alexa', 'computer', 'jarvis'等）
            sensitivity: 検知感度（0.0-1.0）
        """
        self.access_key = access_key
        self.keyword = keyword
        self.sensitivity = sensitivity
        self.porcupine = None
        self.sample_rate = 16000
        self.frame_length = 512
        
        # Porcupineのインポートを試みる
        if _try_import_porcupine() and self.access_key:
            self._initialize_porcupine()
        else:
            logger.warning(
                "Porcupine not available or no access key. "
                "Wake word detection will use mock mode."
            )
    
    def _initialize_porcupine(self):
        """Porcupineを初期化する。"""
        global pvporcupine
        
        if pvporcupine is None:
            logger.error("Porcupine module not loaded")
            return
        
        try:
            logger.info(f"Initializing Porcupine with keyword: {self.keyword}")
            
            # ビルトインキーワードを使用
            self.porcupine = pvporcupine.create(
                access_key=self.access_key,
                keywords=[self.keyword],
                sensitivities=[self.sensitivity]
            )
            
            self.sample_rate = self.porcupine.sample_rate
            self.frame_length = self.porcupine.frame_length
            
            logger.info(
                f"Porcupine initialized successfully. "
                f"Sample rate: {self.sample_rate}, Frame length: {self.frame_length}"
            )
        
        except Exception as e:
            logger.error(f"Failed to initialize Porcupine: {e}")
            self.porcupine = None
    
    def process_frame(self, audio_frame: bytes) -> bool:
        """音声フレームを処理してウェイクワードを検知する。
        
        Args:
            audio_frame: 音声データ（PCM 16-bit）
        
        Returns:
            ウェイクワードが検知された場合True
        """
        if not PORCUPINE_AVAILABLE or self.porcupine is None:
            # モックモード: 常にFalse（実際には外部トリガーで制御）
            return False
        
        try:
            # バイト列をint16配列に変換
            pcm = struct.unpack_from("h" * self.frame_length, audio_frame)
            
            # Porcupineで処理
            keyword_index = self.porcupine.process(pcm)
            
            if keyword_index >= 0:
                logger.info(f"Wake word detected! Keyword: {self.keyword}")
                return True
            
            return False
        
        except Exception as e:
            logger.error(f"Error processing audio frame: {e}")
            return False
    
    def get_frame_length(self) -> int:
        """1フレームのサンプル数を取得する。"""
        return self.frame_length
    
    def get_sample_rate(self) -> int:
        """サンプリングレートを取得する。"""
        return self.sample_rate
    
    def delete(self):
        """リソースを解放する。"""
        if self.porcupine is not None:
            try:
                self.porcupine.delete()
                logger.info("Porcupine resources released")
            except Exception as e:
                logger.error(f"Error releasing Porcupine resources: {e}")
            finally:
                self.porcupine = None
    
    def __del__(self):
        """デストラクタでリソースを解放する。"""
        self.delete()


# グローバルインスタンス
_wake_word_detector = None


def get_wake_word_detector() -> WakeWordDetector:
    """ウェイクワード検知器のシングルトンインスタンスを取得する。
    
    保存された設定があればそれを使用し、なければデフォルト設定を使用する。
    """
    global _wake_word_detector
    if _wake_word_detector is None:
        # Load saved config
        config = {}
        config_file = '/data/audio_config.json'
        if os.path.exists(config_file):
            try:
                import json
                with open(config_file, 'r') as f:
                    config = json.load(f)
            except Exception:
                pass
        
        # Use saved config or defaults
        keyword = config.get('keyword', PORCUPINE_KEYWORD)
        sensitivity = config.get('sensitivity', PORCUPINE_SENSITIVITY)
        
        _wake_word_detector = WakeWordDetector(
            keyword=keyword,
            sensitivity=sensitivity
        )
    return _wake_word_detector


def reset_wake_word_detector():
    """ウェイクワード検知器をリセットする（設定変更時等）。"""
    global _wake_word_detector
    if _wake_word_detector is not None:
        _wake_word_detector.delete()
        _wake_word_detector = None
