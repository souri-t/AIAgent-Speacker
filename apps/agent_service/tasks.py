"""agent_serviceで実行されるエージェントタスク関連の処理を定義するモジュール。

LangChain AgentExecutorを使用して、実際のツール実行を伴うエージェント処理を行う。
"""

import os
import time
from typing import Any, Dict, List
from shared.db import SessionLocal
from shared.models import AgentTask, AgentTaskEvent

from langchain.agents import AgentExecutor, initialize_agent, AgentType
from langchain_openai import ChatOpenAI
from langchain.callbacks.base import BaseCallbackHandler
from langchain.schema import AgentAction, AgentFinish

# ツールのインポート
try:
    from tools.web_search import create_web_search_tool
    from tools.python_repl import create_python_repl_tool
    from tools.file_tools import create_file_tools
    from tools.document_reader import create_document_reader_tool
except ImportError:
    # モジュール名調整が必要な場合
    from agent_service.tools.web_search import create_web_search_tool
    from agent_service.tools.python_repl import create_python_repl_tool
    from agent_service.tools.file_tools import create_file_tools
    from agent_service.tools.document_reader import create_document_reader_tool


class AgentEventCallback(BaseCallbackHandler):
    """エージェントの実行過程をAgentTaskEventに記録するコールバックハンドラー。
    
    LangChainのAgentExecutorの各ステップをキャプチャし、
    データベースに保存することで、UIでリアルタイム表示できるようにする。
    """
    
    def __init__(self, task_id: int):
        """初期化。
        
        Args:
            task_id: 対象のAgentTaskのID
        """
        self.task_id = task_id
        self.db = SessionLocal()
    
    def on_agent_action(self, action: AgentAction, **kwargs: Any) -> None:
        """エージェントがツールを実行する際に呼ばれる。
        
        Args:
            action: 実行するアクション情報
        """
        detail = f"Tool: {action.tool} | Input: {action.tool_input}"
        event = AgentTaskEvent(
            task_id=self.task_id,
            event_type='step',
            detail=detail
        )
        self.db.add(event)
        self.db.commit()
    
    def on_tool_end(self, output: str, **kwargs: Any) -> None:
        """ツール実行完了時に呼ばれる。
        
        Args:
            output: ツールの実行結果
        """
        # 長すぎる出力は切り詰める
        truncated_output = output[:500] + "..." if len(output) > 500 else output
        event = AgentTaskEvent(
            task_id=self.task_id,
            event_type='step',
            detail=f"Tool Result: {truncated_output}"
        )
        self.db.add(event)
        self.db.commit()
    
    def on_agent_finish(self, finish: AgentFinish, **kwargs: Any) -> None:
        """エージェント完了時に呼ばれる。
        
        Args:
            finish: 完了情報
        """
        event = AgentTaskEvent(
            task_id=self.task_id,
            event_type='step',
            detail=f"Agent Finished: {finish.return_values.get('output', '')[:200]}"
        )
        self.db.add(event)
        self.db.commit()
    
    def close(self):
        """DBセッションをクローズ。"""
        self.db.close()


def execute_agent_task(task_id: int) -> None:
    """LangChain AgentExecutorを使用してエージェントタスクを実行する。
    
    処理フロー:
    1. タスクのステータスを'running'に更新
    2. LangChainツール（Web検索、Python実行、ファイルI/O）を準備
    3. OpenAI互換APIを使用するLLMを初期化
    4. AgentExecutorでタスクを実行（コールバックでステップを記録）
    5. 結果をDBに保存し、ステータスを'done'に更新
    6. エラー時は'failed'に更新
    
    Args:
        task_id: 実行するAgentTaskのID
    """
    db = SessionLocal()
    task = db.query(AgentTask).get(task_id)
    
    if not task:
        db.close()
        return
    
    # タスクが既に停止されている場合は実行しない
    if task.status == 'cancelled':
        db.close()
        return
    
    # LLM API設定の取得
    llm_api_key = os.environ.get('LLM_API_KEY') or os.environ.get('OPENROUTER_API_KEY')
    llm_api_url = os.environ.get('LLM_API_URL', 'https://api.openrouter.ai/v1')
    llm_model = os.environ.get('LLM_MODEL', 'gpt-4o-mini')
    
    callback = AgentEventCallback(task_id)
    
    try:
        # ステータス更新
        task.status = 'running'
        db.commit()
        
        # LLM APIキーが未設定の場合は擬似実行
        if not llm_api_key:
            event = AgentTaskEvent(
                task_id=task_id,
                event_type='step',
                detail='Warning: LLM APIキーが未設定のため、擬似実行モードで動作します'
            )
            db.add(event)
            db.commit()
            
            # 簡易シミュレーション
            for i in range(1, 4):
                event = AgentTaskEvent(
                    task_id=task_id,
                    event_type='step',
                    detail=f'Step {i}: タスク "{task.prompt}" を処理中...'
                )
                db.add(event)
                db.commit()
                time.sleep(1)
            
            task.status = 'done'
            task.result = f'Simulated result for: {task.prompt}'
            db.add(AgentTaskEvent(
                task_id=task_id,
                event_type='done',
                detail=task.result
            ))
            db.commit()
            return
        
        # ツールの準備
        tools = []
        tools.append(create_web_search_tool())
        tools.extend(create_file_tools())
        tools.append(create_document_reader_tool())
        # Python REPLは安全性の観点から、必要に応じて有効化
        # tools.append(create_python_repl_tool())
        
        event = AgentTaskEvent(
            task_id=task_id,
            event_type='step',
            detail=f'Initializing agent with {len(tools)} tools: {", ".join([t.name for t in tools])}'
        )
        db.add(event)
        db.commit()
        
        # LLMの初期化
        llm = ChatOpenAI(
            model=llm_model,
            openai_api_key=llm_api_key,
            openai_api_base=llm_api_url,
            temperature=0.7,
        )
        
        # エージェントの作成（initialize_agentを使用）
        # OPENAI_FUNCTIONSタイプはシンプルで、システムメッセージは直接LLMに渡される
        agent_executor = initialize_agent(
            tools=tools,
            llm=llm,
            agent=AgentType.OPENAI_FUNCTIONS,
            verbose=True,
            max_iterations=10,
            callbacks=[callback]
        )
        
        # タスクの実行
        result = agent_executor.invoke({"input": task.prompt})
        
        # 実行後に再度キャンセルチェック
        db.refresh(task)
        if task.status == 'cancelled':
            db.close()
            callback.close()
            return
        
        # 結果の保存
        task.status = 'done'
        task.result = result.get('output', 'No output')
        db.add(AgentTaskEvent(
            task_id=task_id,
            event_type='done',
            detail=task.result
        ))
        db.commit()
        
    except Exception as e:
        # エラー処理
        # キャンセルされた場合はエラーとして扱わない
        db.refresh(task)
        if task.status == 'cancelled':
            db.close()
            callback.close()
            return
            
        task.status = 'failed'
        error_msg = f"Error: {type(e).__name__}: {str(e)}"
        task.result = error_msg
        db.add(AgentTaskEvent(
            task_id=task_id,
            event_type='error',
            detail=error_msg
        ))
        db.commit()
    
    finally:
        callback.close()
        db.close()
