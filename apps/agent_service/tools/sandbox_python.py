"""サンドボックス化されたPython実行ツール。

Dockerコンテナ内でPythonコードを安全に実行する。
"""

from langchain.tools import Tool
from .sandbox_executor import get_sandbox_executor
import logging

logger = logging.getLogger(__name__)


def create_sandbox_python_tool() -> Tool:
    """サンドボックス化されたPython実行ツールを作成する。
    
    Dockerコンテナ内でPythonコードを実行し、ホストシステムを保護する。
    以下の制限が適用される:
    - ネットワークアクセス無効
    - メモリ制限: 256MB
    - CPU制限: 50%
    - タイムアウト: 30秒
    
    Returns:
        Tool: LangChain Toolオブジェクト
    """
    executor = get_sandbox_executor()
    
    def run_python(code: str) -> str:
        """Pythonコードをサンドボックス内で実行する。
        
        Args:
            code: 実行するPythonコード
            
        Returns:
            実行結果の文字列
        """
        logger.info(f"Executing Python code in sandbox:\n{code[:200]}...")
        
        result = executor.execute_python(code)
        
        if result["success"]:
            output = result["output"].strip()
            logger.info(f"Sandbox execution successful. Output length: {len(output)}")
            return output if output else "実行完了（出力なし）"
        else:
            error = result["error"].strip()
            logger.error(f"Sandbox execution failed: {error[:200]}")
            return f"エラーが発生しました:\n{error}"
    
    tool = Tool(
        name="sandbox_python",
        description=(
            "安全なサンドボックス環境でPythonコードを実行するツール。"
            "計算、データ処理、簡単なスクリプト実行が可能。"
            "ネットワークアクセスは無効で、リソース制限あり。"
            "入力はPythonコードの文字列。"
            "例: print(sum(range(1, 101)))"
        ),
        func=run_python,
    )
    
    return tool
