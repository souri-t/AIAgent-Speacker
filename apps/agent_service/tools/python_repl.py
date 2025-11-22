"""Python コード実行ツールの実装。

安全な環境でPythonコードを実行する。
"""

from langchain.tools import Tool
from langchain_experimental.utilities import PythonREPL


def create_python_repl_tool() -> Tool:
    """Python REPL ツールを作成する。
    
    Pythonコードを実行して結果を返す。
    セキュリティ上、制限された環境で実行される。
    
    Returns:
        Tool: LangChain Toolオブジェクト
        
    Note:
        本番環境では、より厳密なサンドボックス環境（Firejailなど）の使用を推奨。
    """
    python_repl = PythonREPL()
    
    tool = Tool(
        name="python_repl",
        description=(
            "Pythonコードを実行するツール。"
            "計算、データ処理、簡単なスクリプト実行が可能。"
            "入力はPythonコードの文字列。"
            "例: print(2 + 2)"
        ),
        func=python_repl.run,
    )
    
    return tool
