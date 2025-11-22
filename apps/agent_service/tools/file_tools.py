"""ファイル操作ツールの実装。

テキストファイルの読み書きを行う。
"""

import os
from typing import Optional
from langchain.tools import Tool


def read_file(file_path: str) -> str:
    """ファイルを読み込む。
    
    Args:
        file_path: 読み込むファイルのパス
        
    Returns:
        str: ファイルの内容
    """
    try:
        # セキュリティ: 特定のディレクトリ内のみ許可（本番では要調整）
        safe_base_dir = os.environ.get('AGENT_WORK_DIR', '/data/agent_workspace')
        abs_path = os.path.abspath(os.path.join(safe_base_dir, file_path))
        
        if not abs_path.startswith(safe_base_dir):
            return f"Error: アクセスが許可されていないパスです: {file_path}"
        
        with open(abs_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        return f"ファイル '{file_path}' の内容:\n{content}"
    except FileNotFoundError:
        return f"Error: ファイルが見つかりません: {file_path}"
    except Exception as e:
        return f"Error: ファイル読み込みエラー: {str(e)}"


def write_file(input_str: str) -> str:
    """ファイルに書き込む。
    
    Args:
        input_str: "ファイルパス|||内容" の形式の文字列
        
    Returns:
        str: 書き込み結果のメッセージ
    """
    try:
        parts = input_str.split('|||', 1)
        if len(parts) != 2:
            return "Error: 入力形式が不正です。'ファイルパス|||内容' の形式で入力してください。"
        
        file_path, content = parts
        file_path = file_path.strip()
        
        # セキュリティ: 特定のディレクトリ内のみ許可
        safe_base_dir = os.environ.get('AGENT_WORK_DIR', '/data/agent_workspace')
        os.makedirs(safe_base_dir, exist_ok=True)
        abs_path = os.path.abspath(os.path.join(safe_base_dir, file_path))
        
        if not abs_path.startswith(safe_base_dir):
            return f"Error: アクセスが許可されていないパスです: {file_path}"
        
        # ディレクトリが存在しない場合は作成
        os.makedirs(os.path.dirname(abs_path), exist_ok=True)
        
        with open(abs_path, 'w', encoding='utf-8') as f:
            f.write(content)
        
        return f"Success: ファイル '{file_path}' に書き込みました（{len(content)}文字）"
    except Exception as e:
        return f"Error: ファイル書き込みエラー: {str(e)}"


def create_file_tools() -> list[Tool]:
    """ファイル操作ツールのリストを作成する。
    
    Returns:
        list[Tool]: ファイル読み込み・書き込みツールのリスト
    """
    read_tool = Tool(
        name="read_file",
        description=(
            "Use this tool to read the contents of a text file. "
            "Input should be the file path (e.g., 'data.txt' or 'subfolder/file.txt'). "
            "The tool will return the file contents as a string."
        ),
        func=read_file,
    )
    
    write_tool = Tool(
        name="write_file",
        description=(
            "Use this tool to write text content to a file. "
            "Input format: 'filepath|||content' (use three pipe characters as separator). "
            "Example: 'output.txt|||Hello, World!' will create a file named 'output.txt' with the content 'Hello, World!'. "
            "The tool will create directories if they don't exist."
        ),
        func=write_file,
    )
    
    return [read_tool, write_tool]
