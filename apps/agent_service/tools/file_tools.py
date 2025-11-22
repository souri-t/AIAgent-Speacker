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
        safe_base_dir = os.environ.get('AGENT_WORK_DIR', '/tmp/agent_workspace')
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
        safe_base_dir = os.environ.get('AGENT_WORK_DIR', '/tmp/agent_workspace')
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
            "テキストファイルを読み込むツール。"
            "ファイルパスを入力すると、その内容を返す。"
            "例: data.txt"
        ),
        func=read_file,
    )
    
    write_tool = Tool(
        name="write_file",
        description=(
            "テキストファイルに書き込むツール。"
            "入力形式: 'ファイルパス|||内容'"
            "例: output.txt|||Hello, World!"
        ),
        func=write_file,
    )
    
    return [read_tool, write_tool]
