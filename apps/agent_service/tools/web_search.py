"""Web検索ツールの実装。

DuckDuckGo検索を使用してWebから情報を取得する。
"""

from langchain.tools import Tool
from langchain_community.utilities import DuckDuckGoSearchAPIWrapper


def create_web_search_tool() -> Tool:
    """Web検索ツールを作成する。
    
    DuckDuckGoの検索APIを使用して、Webから情報を取得する。
    APIキー不要で使用できる。
    
    Returns:
        Tool: LangChain Toolオブジェクト
    """
    search = DuckDuckGoSearchAPIWrapper()
    
    tool = Tool(
        name="web_search",
        description="Webを検索して最新の情報を取得する。質問や調査内容を入力すると、関連する情報を返す。",
        func=search.run,
    )
    
    return tool
