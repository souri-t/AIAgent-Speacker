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
        description=(
            "Use this tool to search the web for current information. "
            "Input should be a search query or question. "
            "The tool will return relevant search results from DuckDuckGo. "
            "Use this when you need to find recent information, facts, or answers that you don't already know."
        ),
        func=search.run,
    )
    
    return tool
