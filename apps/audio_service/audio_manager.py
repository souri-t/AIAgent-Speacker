"""音声デバイス管理モジュール。

PyAudioを使用して音声の録音・再生を管理する。
"""

import logging
import wave
import os
from typing import Optional, Callable
import threading
import time

try:
    import pyaudio
    import numpy as np
    PYAUDIO_AVAILABLE = True
except ImportError:
    PYAUDIO_AVAILABLE = False
    logging.warning("PyAudio not available. Audio I/O will use mock mode.")

from .config import (
    AUDIO_SAMPLE_RATE,
    AUDIO_CHUNK_SIZE,
    AUDIO_CHANNELS,
    RECORDING_TIMEOUT,
    SILENCE_THRESHOLD,
    SILENCE_DURATION
)

logger = logging.getLogger(__name__)


class AudioManager:
    """音声デバイス管理クラス。"""
    
    def __init__(
        self,
        sample_rate: int = AUDIO_SAMPLE_RATE,
        chunk_size: int = AUDIO_CHUNK_SIZE,
        channels: int = AUDIO_CHANNELS
    ):
        """音声マネージャーを初期化する。
        
        Args:
            sample_rate: サンプリングレート（Hz）
            chunk_size: チャンクサイズ（サンプル数）
            channels: チャンネル数（1=モノラル、2=ステレオ）
        """
        self.sample_rate = sample_rate
        self.chunk_size = chunk_size
        self.channels = channels
        self.audio = None
        self.stream = None
        
        if PYAUDIO_AVAILABLE:
            self._initialize_pyaudio()
        else:
            logger.warning("PyAudio not available. Audio I/O will use mock mode.")
    
    def _initialize_pyaudio(self):
        """PyAudioを初期化する。"""
        try:
            self.audio = pyaudio.PyAudio()
            logger.info("PyAudio initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize PyAudio: {e}")
            self.audio = None
    
    def start_recording(self) -> bool:
        """録音を開始する。
        
        Returns:
            成功した場合True
        """
        if not PYAUDIO_AVAILABLE or self.audio is None:
            logger.warning("PyAudio not available. Cannot start recording.")
            return False
        
        try:
            self.stream = self.audio.open(
                format=pyaudio.paInt16,
                channels=self.channels,
                rate=self.sample_rate,
                input=True,
                frames_per_buffer=self.chunk_size
            )
            logger.info("Recording started")
            return True
        
        except Exception as e:
            logger.error(f"Failed to start recording: {e}")
            return False
    
    def stop_recording(self):
        """録音を停止する。"""
        if self.stream is not None:
            try:
                self.stream.stop_stream()
                self.stream.close()
                self.stream = None
                logger.info("Recording stopped")
            except Exception as e:
                logger.error(f"Error stopping recording: {e}")
    
    def read_frame(self) -> Optional[bytes]:
        """1フレームの音声データを読み込む。
        
        Returns:
            音声データ（バイト列）。失敗した場合はNone。
        """
        if self.stream is None:
            return None
        
        try:
            data = self.stream.read(self.chunk_size, exception_on_overflow=False)
            return data
        except Exception as e:
            logger.error(f"Error reading audio frame: {e}")
            return None
    
    def record_until_silence(
        self,
        output_path: str,
        timeout: int = RECORDING_TIMEOUT,
        silence_threshold: int = SILENCE_THRESHOLD,
        silence_duration: float = SILENCE_DURATION
    ) -> bool:
        """無音が検知されるまで録音する。
        
        Args:
            output_path: 出力WAVファイルのパス
            timeout: 最大録音時間（秒）
            silence_threshold: 無音判定閾値（音量）
            silence_duration: 無音継続時間（秒）
        
        Returns:
            成功した場合True
        """
        if not self.start_recording():
            return False
        
        frames = []
        silent_frames = 0
        frames_per_second = self.sample_rate / self.chunk_size
        max_silent_frames = int(silence_duration * frames_per_second)
        max_frames = int(timeout * frames_per_second)
        
        logger.info(f"Recording until silence (timeout: {timeout}s)...")
        
        try:
            for i in range(max_frames):
                data = self.read_frame()
                if data is None:
                    break
                
                frames.append(data)
                
                # 音量を計算（無音検知）
                if PYAUDIO_AVAILABLE:
                    audio_data = np.frombuffer(data, dtype=np.int16)
                    volume = np.abs(audio_data).mean()
                    
                    if volume < silence_threshold:
                        silent_frames += 1
                        if silent_frames >= max_silent_frames:
                            logger.info("Silence detected. Stopping recording.")
                            break
                    else:
                        silent_frames = 0
            
            self.stop_recording()
            
            # WAVファイルに保存
            if frames:
                self._save_wav(output_path, frames)
                logger.info(f"Recording saved to {output_path}")
                return True
            else:
                logger.warning("No audio data recorded")
                return False
        
        except Exception as e:
            logger.error(f"Error during recording: {e}")
            self.stop_recording()
            return False
    
    def _save_wav(self, output_path: str, frames: list):
        """音声データをWAVファイルに保存する。"""
        try:
            with wave.open(output_path, 'wb') as wf:
                wf.setnchannels(self.channels)
                wf.setsampwidth(self.audio.get_sample_size(pyaudio.paInt16))
                wf.setframerate(self.sample_rate)
                wf.writeframes(b''.join(frames))
        except Exception as e:
            logger.error(f"Error saving WAV file: {e}")
            raise
    
    def play_audio(self, audio_path: str) -> bool:
        """音声ファイルを再生する。
        
        Args:
            audio_path: 音声ファイルのパス
        
        Returns:
            成功した場合True
        """
        if not PYAUDIO_AVAILABLE or self.audio is None:
            logger.warning("PyAudio not available. Cannot play audio.")
            return False
        
        if not os.path.exists(audio_path):
            logger.error(f"Audio file not found: {audio_path}")
            return False
        
        try:
            # MP3の場合はpydubで変換が必要（将来の実装）
            # 現時点ではWAVファイルのみ対応
            with wave.open(audio_path, 'rb') as wf:
                stream = self.audio.open(
                    format=self.audio.get_format_from_width(wf.getsampwidth()),
                    channels=wf.getnchannels(),
                    rate=wf.getframerate(),
                    output=True
                )
                
                data = wf.readframes(self.chunk_size)
                while data:
                    stream.write(data)
                    data = wf.readframes(self.chunk_size)
                
                stream.stop_stream()
                stream.close()
            
            logger.info(f"Audio played successfully: {audio_path}")
            return True
        
        except Exception as e:
            logger.error(f"Error playing audio: {e}")
            return False
    
    def play_beep(self, frequency: int = 440, duration: float = 0.2):
        """ビープ音を再生する（ウェイクワード検知時等）。
        
        Args:
            frequency: 周波数（Hz）
            duration: 持続時間（秒）
        """
        if not PYAUDIO_AVAILABLE or self.audio is None:
            logger.warning("PyAudio not available. Cannot play beep.")
            return
        
        try:
            # ビープ音を生成
            samples = int(self.sample_rate * duration)
            t = np.linspace(0, duration, samples, False)
            wave_data = np.sin(frequency * 2 * np.pi * t)
            wave_data = (wave_data * 32767).astype(np.int16)
            
            # 再生
            stream = self.audio.open(
                format=pyaudio.paInt16,
                channels=1,
                rate=self.sample_rate,
                output=True
            )
            stream.write(wave_data.tobytes())
            stream.stop_stream()
            stream.close()
            
            logger.info("Beep played")
        
        except Exception as e:
            logger.error(f"Error playing beep: {e}")
    
    def close(self):
        """リソースを解放する。"""
        self.stop_recording()
        
        if self.audio is not None:
            try:
                self.audio.terminate()
                logger.info("PyAudio terminated")
            except Exception as e:
                logger.error(f"Error terminating PyAudio: {e}")
            finally:
                self.audio = None
    
    def __del__(self):
        """デストラクタでリソースを解放する。"""
        self.close()


# グローバルインスタンス
_audio_manager = None


def get_audio_manager() -> AudioManager:
    """音声マネージャーのシングルトンインスタンスを取得する。"""
    global _audio_manager
    if _audio_manager is None:
        _audio_manager = AudioManager()
    return _audio_manager
