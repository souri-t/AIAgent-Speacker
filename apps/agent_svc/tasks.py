"""agent_svcで実行されるエージェントタスク関連の処理を定義するモジュール。"""

import time
from shared.db import SessionLocal
from shared.models import AgentTask, AgentTaskEvent


def execute_agent_task(task_id: int) -> None:
    """エージェントタスクを疑似的に実行するワーカー関数。

    現状はフェーズ1用のシンプルな実装であり、以下のような挙動を行う:

    1. 対象タスクのステータスを`running`に更新
    2. 3ステップの擬似処理を行い、各ステップごとにAgentTaskEventを記録
    3. 正常終了時は`done`とし、結果文字列を保存
    4. 例外発生時は`failed`とし、エラー内容をイベントとして保存
    """

    db = SessionLocal()
    t = db.query(AgentTask).get(task_id)
    if not t:
        db.close()
        return
    try:
        t.status = 'running'
        db.commit()
        # simple simulated steps
        for i in range(1, 4):
            e = AgentTaskEvent(task_id=task_id, event_type='step', detail=f'Step {i} running...')
            db.add(e)
            db.commit()
            time.sleep(1)
        # complete
        t.status = 'done'
        t.result = 'Simulated result for: ' + (t.prompt or '')
        db.add(AgentTaskEvent(task_id=task_id, event_type='done', detail=t.result))
        db.commit()
    except Exception as e:
        t.status = 'failed'
        db.add(AgentTaskEvent(task_id=task_id, event_type='error', detail=str(e)))
        db.commit()
    finally:
        db.close()
