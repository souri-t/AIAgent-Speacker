"""音声アシスタントの状態管理モジュール。

状態遷移とイベント処理を管理する。
"""

import logging
import threading
import time
import os
import tempfile
import requests
from typing import Optional, Dict, Any
from enum import Enum

from .config import (
    STATE_IDLE,
    STATE_WAKE_DETECTED,
    STATE_LISTENING,
    STATE_PROCESSING,
    STATE_SPEAKING,
    STATE_ERROR,
    API_GATEWAY_URL
)
from .wake_word import get_wake_word_detector
from .audio_manager import get_audio_manager
from .stt import get_stt_engine
from .tts import get_tts_engine

logger = logging.getLogger(__name__)


class VoiceAssistantState:
    """音声アシスタントの状態を管理するクラス。"""
    
    def __init__(self):
        """状態マネージャーを初期化する。"""
        self.current_state = STATE_IDLE
        self.is_running = False
        self.thread = None
        self.lock = threading.Lock()
        
        # コンポーネント取得
        self.wake_word_detector = get_wake_word_detector()
        self.audio_manager = get_audio_manager()
        self.stt_engine = get_stt_engine()
        self.tts_engine = get_tts_engine()
        
        logger.info("VoiceAssistantState initialized")
    
    def get_state(self) -> str:
        """現在の状態を取得する。"""
        with self.lock:
            return self.current_state
    
    def set_state(self, new_state: str):
        """状態を変更する。"""
        with self.lock:
            old_state = self.current_state
            self.current_state = new_state
            logger.info(f"State changed: {old_state} -> {new_state}")
    
    def start(self) -> bool:
        """音声アシスタントを開始する（常駐モード）。
        
        Returns:
            成功した場合True
        """
        if self.is_running:
            logger.warning("Voice assistant is already running")
            return False
        
        logger.info("Starting voice assistant...")
        self.is_running = True
        self.thread = threading.Thread(target=self._main_loop, daemon=True)
        self.thread.start()
        
        return True
    
    def stop(self):
        """音声アシスタントを停止する。"""
        logger.info("Stopping voice assistant...")
        self.is_running = False
        
        if self.thread is not None:
            self.thread.join(timeout=5.0)
            self.thread = None
        
        self.set_state(STATE_IDLE)
        logger.info("Voice assistant stopped")
    
    def _main_loop(self):
        """メインループ（ウェイクワード監視）。"""
        logger.info("Main loop started")
        
        try:
            # 録音開始
            if not self.audio_manager.start_recording():
                logger.error("Failed to start recording. Using mock mode.")
                # モックモード: 手動トリガー待ち
                while self.is_running:
                    time.sleep(0.1)
                return
            
            frame_length = self.wake_word_detector.get_frame_length()
            frame_size = frame_length * 2  # 16-bit = 2 bytes per sample
            
            while self.is_running:
                # 音声フレームを読み込み
                audio_frame = self.audio_manager.read_frame()
                
                if audio_frame is None or len(audio_frame) < frame_size:
                    time.sleep(0.01)
                    continue
                
                # ウェイクワード検知
                if self.wake_word_detector.process_frame(audio_frame[:frame_size]):
                    self._on_wake_word_detected()
        
        except Exception as e:
            logger.error(f"Error in main loop: {e}", exc_info=True)
            self.set_state(STATE_ERROR)
        
        finally:
            self.audio_manager.stop_recording()
            logger.info("Main loop ended")
    
    def _on_wake_word_detected(self):
        """ウェイクワード検知時の処理。"""
        logger.info("Wake word detected!")
        self.set_state(STATE_WAKE_DETECTED)
        
        # ビープ音を再生
        self.audio_manager.play_beep()
        
        # 音声入力を受け付ける
        self._listen_and_process()
    
    def _listen_and_process(self):
        """音声を聞いて処理する。"""
        self.set_state(STATE_LISTENING)
        logger.info("Listening for user input...")
        
        # 一時ファイルに録音
        with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as tmp_file:
            tmp_path = tmp_file.name
        
        try:
            # 無音まで録音
            if not self.audio_manager.record_until_silence(tmp_path):
                logger.warning("Failed to record audio")
                self.set_state(STATE_IDLE)
                return
            
            # 音声認識
            self.set_state(STATE_PROCESSING)
            logger.info("Processing speech...")
            
            transcript = self.stt_engine.transcribe_file(tmp_path)
            
            if not transcript:
                logger.warning("No speech detected or transcription failed")
                self.set_state(STATE_IDLE)
                return
            
            logger.info(f"Transcribed: {transcript}")
            
            # LLMで応答生成（api-gateway経由）
            response_text = self._get_llm_response(transcript)
            
            if not response_text:
                logger.warning("Failed to get LLM response")
                self.set_state(STATE_IDLE)
                return
            
            # 音声合成
            self.set_state(STATE_SPEAKING)
            logger.info("Generating speech...")
            
            audio_path = self.tts_engine.synthesize(response_text)
            
            if audio_path:
                # 音声再生
                self.audio_manager.play_audio(audio_path)
            else:
                logger.warning("Failed to synthesize speech")
        
        except Exception as e:
            logger.error(f"Error during listen and process: {e}", exc_info=True)
        
        finally:
            # 一時ファイル削除
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            
            # IDLE状態に戻る
            self.set_state(STATE_IDLE)
            logger.info("Ready for next wake word")
    
    def _get_llm_response(self, user_input: str) -> Optional[str]:
        """LLMから応答を取得する（api-gateway経由）。
        
        Args:
            user_input: ユーザーの入力テキスト
        
        Returns:
            LLMの応答テキスト。失敗した場合はNone。
        """
        try:
            url = f"{API_GATEWAY_URL}/api/chat"
            
            payload = {
                'text': user_input,
                'session_id': 'voice'  # 音声専用のセッション
            }
            
            logger.info(f"Sending request to {url} with payload: {payload}")
            response = requests.post(url, json=payload, timeout=30)
            logger.info(f"Response status code: {response.status_code}")
            response.raise_for_status()
            
            data = response.json()
            logger.info(f"Response data: {data}")
            return data.get('text', '')  # 'response'ではなく'text'キーを使用
        
        except Exception as e:
            logger.error(f"Error getting LLM response: {e}", exc_info=True)
            return None
    
    def manual_trigger(self, user_input: str) -> Dict[str, Any]:
        """手動トリガー（音声入力なし、テキスト直接入力）。
        
        Args:
            user_input: ユーザーの入力テキスト
        
        Returns:
            応答データ
        """
        logger.info(f"Manual trigger with input: {user_input}")
        
        try:
            self.set_state(STATE_PROCESSING)
            
            # LLM応答取得
            response_text = self._get_llm_response(user_input)
            
            if not response_text:
                return {
                    'success': False,
                    'error': 'Failed to get LLM response'
                }
            
            # 音声合成
            self.set_state(STATE_SPEAKING)
            audio_path = self.tts_engine.synthesize(response_text)
            
            if audio_path:
                audio_filename = os.path.basename(audio_path)
                audio_url = f"/audio/{audio_filename}"
            else:
                audio_url = None
            
            return {
                'success': True,
                'transcript': user_input,
                'response': response_text,
                'audio_url': audio_url
            }
        
        except Exception as e:
            logger.error(f"Error in manual trigger: {e}")
            return {
                'success': False,
                'error': str(e)
            }
        
        finally:
            if not self.is_running:
                self.set_state(STATE_IDLE)


# グローバルインスタンス
_voice_assistant_state = None


def get_voice_assistant_state() -> VoiceAssistantState:
    """音声アシスタント状態のシングルトンインスタンスを取得する。"""
    global _voice_assistant_state
    if _voice_assistant_state is None:
        _voice_assistant_state = VoiceAssistantState()
    return _voice_assistant_state
