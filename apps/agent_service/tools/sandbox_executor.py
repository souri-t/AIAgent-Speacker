"""Dockerコンテナを使った安全なサンドボックス実行ツール。

エージェントが実行するコードを分離されたDockerコンテナ内で実行し、
ホストシステムを保護する。
"""

import os
import tempfile
import docker
from typing import Dict, Any
import logging

logger = logging.getLogger(__name__)


class SandboxExecutor:
    """Dockerコンテナを使ったサンドボックス実行。"""
    
    def __init__(self):
        """サンドボックス実行環境を初期化する。"""
        try:
            self.client = docker.from_env()
            self.image = "python:3.11-slim"
            self._ensure_image()
        except Exception as e:
            logger.error(f"Failed to initialize Docker client: {e}")
            self.client = None
    
    def _ensure_image(self):
        """実行用のDockerイメージが存在することを確認する。"""
        try:
            self.client.images.get(self.image)
            logger.info(f"Docker image {self.image} is available")
        except docker.errors.ImageNotFound:
            logger.info(f"Pulling Docker image {self.image}...")
            self.client.images.pull(self.image)
            logger.info(f"Successfully pulled {self.image}")
    
    def execute_python(self, code: str, timeout: int = 30) -> Dict[str, Any]:
        """Pythonコードをサンドボックス内で実行する。
        
        Args:
            code: 実行するPythonコード
            timeout: タイムアウト秒数（デフォルト30秒）
            
        Returns:
            実行結果の辞書:
                - success: 成功したかどうか
                - output: 標準出力
                - error: エラーメッセージ（ある場合）
                - exit_code: 終了コード
        """
        if not self.client:
            return {
                "success": False,
                "output": "",
                "error": "Docker client is not available",
                "exit_code": -1
            }
        
        try:
            # 一時ファイルにコードを書き込む
            with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
                # コードが直接実行可能な形式であることを確認
                # __name__ == "__main__"ブロックで囲まれていない場合は、そのまま実行
                f.write(code)
                temp_file = f.name
            
            try:
                # コンテナを作成して実行
                # -c オプションでコードを直接実行する方が安全
                container = self.client.containers.run(
                    self.image,
                    command=["python", "-c", code],
                    network_mode='none',  # ネットワークアクセスを無効化
                    mem_limit='256m',  # メモリ制限
                    cpu_period=100000,
                    cpu_quota=50000,  # CPU使用率を50%に制限
                    detach=True,
                    remove=False,  # デバッグのため一旦残す
                    stderr=True,
                    stdout=True
                )
                
                # 実行完了を待つ
                result = container.wait(timeout=timeout)
                exit_code = result['StatusCode']
                
                # 出力を取得
                logs = container.logs(stdout=True, stderr=True).decode('utf-8')
                
                # コンテナを削除
                container.remove()
                
                success = exit_code == 0
                
                return {
                    "success": success,
                    "output": logs,
                    "error": logs if not success else "",
                    "exit_code": exit_code
                }
                
            finally:
                # 一時ファイルを削除（-cオプション使用時は不要だが念のため）
                try:
                    if 'temp_file' in locals():
                        os.unlink(temp_file)
                except:
                    pass
                    
        except docker.errors.ContainerError as e:
            logger.error(f"Container execution error: {e}")
            return {
                "success": False,
                "output": "",
                "error": f"Container error: {str(e)}",
                "exit_code": e.exit_status
            }
        except docker.errors.APIError as e:
            logger.error(f"Docker API error: {e}")
            return {
                "success": False,
                "output": "",
                "error": f"Docker API error: {str(e)}",
                "exit_code": -1
            }
        except Exception as e:
            logger.error(f"Unexpected error in sandbox execution: {e}")
            return {
                "success": False,
                "output": "",
                "error": f"Execution error: {str(e)}",
                "exit_code": -1
            }
    
    def execute_shell(self, command: str, timeout: int = 30) -> Dict[str, Any]:
        """シェルコマンドをサンドボックス内で実行する。
        
        Args:
            command: 実行するシェルコマンド
            timeout: タイムアウト秒数（デフォルト30秒）
            
        Returns:
            実行結果の辞書
        """
        if not self.client:
            return {
                "success": False,
                "output": "",
                "error": "Docker client is not available",
                "exit_code": -1
            }
        
        try:
            container = self.client.containers.run(
                self.image,
                command=["/bin/sh", "-c", command],
                network_mode='none',
                mem_limit='256m',
                cpu_period=100000,
                cpu_quota=50000,
                detach=True,
                remove=False,
                stderr=True,
                stdout=True
            )
            
            result = container.wait(timeout=timeout)
            exit_code = result['StatusCode']
            logs = container.logs(stdout=True, stderr=True).decode('utf-8')
            container.remove()
            
            success = exit_code == 0
            
            return {
                "success": success,
                "output": logs,
                "error": logs if not success else "",
                "exit_code": exit_code
            }
            
        except Exception as e:
            logger.error(f"Shell execution error: {e}")
            return {
                "success": False,
                "output": "",
                "error": str(e),
                "exit_code": -1
            }


# グローバルインスタンス
_executor = None


def get_sandbox_executor() -> SandboxExecutor:
    """サンドボックス実行インスタンスを取得する（シングルトン）。"""
    global _executor
    if _executor is None:
        _executor = SandboxExecutor()
    return _executor
