"""ドキュメント読み取りツールの実装。

Markitdownを使用してPDF、Word、Excel、PowerPoint、画像などを
Markdownテキストに変換して読み取る。
"""

import os
from typing import Optional
from langchain.tools import Tool
from markitdown import MarkItDown


def read_document(file_path: str) -> str:
    """ドキュメントファイルを読み取り、Markdownテキストに変換する。
    
    Args:
        file_path: 読み取るファイルのパス
        
    Returns:
        str: Markdownに変換されたテキスト、またはエラーメッセージ
    """
    # セキュリティ: AGENT_WORK_DIR内のファイルのみ許可
    agent_work_dir = os.environ.get('AGENT_WORK_DIR', '/tmp/agent_work')
    abs_path = os.path.abspath(file_path)
    abs_work_dir = os.path.abspath(agent_work_dir)
    
    if not abs_path.startswith(abs_work_dir):
        return f"エラー: ファイルは作業ディレクトリ内に配置してください: {agent_work_dir}"
    
    if not os.path.exists(abs_path):
        return f"エラー: ファイルが見つかりません: {file_path}"
    
    try:
        # Markitdownでファイルを変換
        md = MarkItDown()
        result = md.convert(abs_path)
        
        # 変換結果を取得
        if hasattr(result, 'text_content'):
            content = result.text_content
        else:
            content = str(result)
        
        if not content or content.strip() == "":
            return f"警告: ファイルからテキストを抽出できませんでした: {file_path}"
        
        # ファイル情報を含めて返す
        file_size = os.path.getsize(abs_path)
        file_name = os.path.basename(abs_path)
        
        return f"""# ファイル: {file_name}
サイズ: {file_size:,} バイト

---

{content}
"""
    
    except Exception as e:
        return f"エラー: ファイルの読み取りに失敗しました: {str(e)}"


def create_document_reader_tool() -> Tool:
    """ドキュメント読み取りツールを作成する。
    
    PDF、Word、Excel、PowerPoint、画像などのファイルを
    Markdownテキストに変換して内容を読み取る。
    
    Returns:
        Tool: LangChain Toolオブジェクト
    """
    tool = Tool(
        name="read_document",
        description="""PDF、Word（.docx）、Excel（.xlsx）、PowerPoint（.pptx）、画像（.jpg, .png等）などのファイルを読み取り、テキストに変換する。
ファイルパスを指定すると、ファイルの内容をMarkdown形式で返す。
作業ディレクトリ内のファイルのみ読み取り可能。
例: read_document('document.pdf')""",
        func=read_document,
    )
    
    return tool
