"""共有データモデル定義。

全サービス(api_gateway, webui, agent_service など)から参照される
SQLAlchemy ORMモデルを集約するモジュール。
"""

from sqlalchemy import Column, Integer, String, DateTime, Text, ForeignKey, Float
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.sql import func

Base = declarative_base()


class Message(Base):
    """ユーザーとアシスタントのメッセージを保持するモデル。"""

    __tablename__ = 'messages'
    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String, index=True)
    role = Column(String)  # user or assistant
    text = Column(Text)
    attachments = Column(Text, nullable=True)  # JSON形式でファイル情報を保存
    token_usage = Column(Text, nullable=True)  # JSON形式でトークン使用量を保存
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class AgentTask(Base):
    """エージェントタスクのメタ情報および最終結果を保持するモデル。"""

    __tablename__ = 'agent_tasks'
    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String, index=True)
    status = Column(String, default='pending')
    prompt = Column(Text)
    result = Column(Text, nullable=True)
    generated_files = Column(Text, nullable=True)  # JSON形式で生成ファイル情報を保存
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class AgentTaskEvent(Base):
    """エージェントタスクの進捗・ログイベントを保持するモデル。"""

    __tablename__ = 'agent_task_events'
    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(Integer, ForeignKey('agent_tasks.id'))
    event_type = Column(String)
    detail = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class LLMSettings(Base):
    """LLMの設定を保持するモデル。"""

    __tablename__ = 'llm_settings'
    id = Column(Integer, primary_key=True, index=True)
    temperature = Column(Float, default=1.3)
    max_tokens = Column(Integer, default=1000)
    top_p = Column(Float, default=1.0)
    max_history = Column(Integer, default=25)
    system_prompt = Column(Text, nullable=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
