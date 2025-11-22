"""APIゲートウェイサービスのFlaskアプリケーション。

このモジュールは以下の機能を提供する:

- ブラウザ用のチャットUI (`/`)
- 対話モードのチャットAPI (`/api/chat`)
- エージェントタスクの作成・一覧・詳細・イベントストリームAPI
- 音声入力(STT)・音声合成(TTS)のゲートウェイAPI

各サービス(dialog_svc, agent_svc, audio_svc)へのルーティングを一元的に担う。
"""

from flask import Flask, request, jsonify, render_template, stream_with_context, Response
from shared.db import SessionLocal, engine
from shared.models import Base, Message, AgentTask, AgentTaskEvent
import os
import requests
import redis
from rq import Queue
import time

app = Flask(__name__, static_folder='static', template_folder='templates')

# アプリ起動時にDBのテーブルを作成する
Base.metadata.create_all(bind=engine)

redis_url = os.environ.get('REDIS_URL', 'redis://localhost:6379/0')
redis_conn = redis.Redis.from_url(redis_url)
queue = Queue('default', connection=redis_conn)

DIALOG_SVC_URL = os.environ.get('DIALOG_SVC_URL', 'http://dialog-svc:5001')
AUDIO_SVC_URL = os.environ.get('AUDIO_SVC_URL', 'http://audio-svc:5003')

@app.route('/')
def index():
    """チャット用のWeb UIを返すビュー関数。"""
    return render_template('index.html')

@app.route('/sessions')
def sessions_page():
    """セッション一覧画面を返すビュー関数。"""
    return render_template('sessions.html')

@app.route('/tasks')
def tasks_page():
    """タスク一覧画面を返すビュー関数。"""
    return render_template('tasks.html')

@app.route('/task/<int:task_id>')
def task_detail_page(task_id):
    """タスク詳細画面を返すビュー関数。"""
    return render_template('task_detail.html')

@app.route('/api/chat', methods=['POST'])
def chat():
    """対話モードのチャットAPI。

    クライアントからのテキスト入力を受け取り:
    - Messageテーブルにユーザー発話を保存
    - dialog_svcの`/generate`を呼び出して応答を生成
    - 生成された応答をMessageテーブルに保存

    戻り値:
        JSON: {"text": 生成された応答テキスト}
    """
    payload = request.json or {}
    session_id = payload.get('session_id', 'default')
    text = payload.get('text', '')
    if not text:
        return jsonify({'error': 'empty text'}), 400

    # ユーザー発話を永続化
    db = SessionLocal()
    msg = Message(session_id=session_id, role='user', text=text)
    db.add(msg)
    db.commit()

    # dialog-svc に対して応答生成をリクエスト
    try:
        res = requests.post(
            f"{DIALOG_SVC_URL}/generate",
            json={'session_id': session_id, 'prompt': text},
            timeout=30,  # LLM APIの応答待ちを考慮して30秒に延長
        )
        res.raise_for_status()
        data = res.json()
        resp_text = data.get('text', 'sorry')
    except requests.exceptions.Timeout:
        # タイムアウト時の明示的なメッセージ
        resp_text = "[error] 応答生成がタイムアウトしました。もう一度お試しください。"
    except Exception as e:
        # サービス障害時もAPIとしては200で返し、エラーメッセージを本文に埋め込む
        resp_text = f"[error] {e}"

    # アシスタント応答を永続化
    ans = Message(session_id=session_id, role='assistant', text=resp_text)
    db.add(ans)
    db.commit()
    db.close()
    return jsonify({'text': resp_text})

@app.route('/api/agent/task', methods=['POST'])
def create_agent_task():
    """エージェントタスクを作成し、RQキューに投入するエンドポイント。

    リクエストボディ:
        - session_id: セッション識別子（省略時は"default"）
        - prompt: エージェントに与える指示文（必須）

    戻り値:
        - 202 + {"task_id": int}: 生成されたタスクID
        - 400: promptが空の場合
    """
    payload = request.json or {}
    session_id = payload.get('session_id', 'default')
    prompt = payload.get('prompt')
    if not prompt:
        return jsonify({'error': 'empty prompt'}), 400

    db = SessionLocal()
    task = AgentTask(session_id=session_id, prompt=prompt, status='pending')
    db.add(task)
    db.commit()
    db.refresh(task)
    task_id = task.id
    # agent_svc.tasks からエージェント実行関数をインポートし、RQに投入
    try:
        from agent_svc.tasks import execute_agent_task

        queue.enqueue(execute_agent_task, task_id)
    except Exception:
        # agent_svc が利用不能な場合はステータスをfailedにしておく
        task.status = 'failed'
        db.commit()
    db.close()
    return jsonify({'task_id': task_id}), 202

@app.route('/api/agent/tasks', methods=['GET'])
def list_tasks():
    """直近のエージェントタスク一覧を返すエンドポイント。"""
    db = SessionLocal()
    tasks = db.query(AgentTask).order_by(AgentTask.created_at.desc()).limit(50).all()
    out = []
    for t in tasks:
        out.append({'id': t.id, 'status': t.status, 'prompt': (t.prompt[:120] if t.prompt else '')})
    db.close()
    return jsonify(out)


def event_stream_for_task(task_id):
    """エージェントタスク用SSEイベントストリームジェネレータ。

    指定されたtask_idに対するAgentTaskEventをポーリングし、
    Server-Sent Events形式の文字列を逐次yieldする。
    """
    db = SessionLocal()
    last_id = 0
    try:
        while True:
            events = (
                db.query(AgentTaskEvent)
                .filter(AgentTaskEvent.task_id == task_id, AgentTaskEvent.id > last_id)
                .order_by(AgentTaskEvent.id)
                .all()
            )
            for e in events:
                last_id = e.id
                yield f"event: {e.event_type}\ndata: {e.detail}\n\n"
            time.sleep(0.5)
    finally:
        db.close()

@app.route('/api/agent/task/<int:task_id>/stream')
def stream_task(task_id):
    """エージェントタスクの進捗イベントをSSEで返すエンドポイント。"""
    return Response(stream_with_context(event_stream_for_task(task_id)), mimetype="text/event-stream")

@app.route('/api/agent/task/<int:task_id>', methods=['GET'])
def task_detail(task_id):
    """単一のエージェントタスク詳細とイベント一覧を返すエンドポイント。"""
    db = SessionLocal()
    t = db.query(AgentTask).get(task_id)
    if not t:
        return jsonify({'error': 'not found'}), 404
    events = (
        db.query(AgentTaskEvent)
        .filter(AgentTaskEvent.task_id == t.id)
        .order_by(AgentTaskEvent.id)
        .all()
    )
    out_events = [{'id': e.id, 'type': e.event_type, 'detail': e.detail} for e in events]
    db.close()
    return jsonify({'id': t.id, 'status': t.status, 'prompt': t.prompt, 'result': t.result, 'events': out_events})

@app.route('/api/history/sessions')
def sessions():
    """存在するセッションIDの一覧を返すエンドポイント。
    
    各セッションの最終メッセージ日時も含めて返す。
    """
    db = SessionLocal()
    # session_idごとにグループ化して最新のcreated_atを取得
    from sqlalchemy import func
    rows = db.query(
        Message.session_id,
        func.max(Message.created_at).label('last_message_at')
    ).group_by(Message.session_id).order_by(func.max(Message.created_at).desc()).all()
    
    result = [{'session_id': r.session_id, 'last_message_at': r.last_message_at.isoformat()} for r in rows]
    db.close()
    return jsonify(result)

@app.route('/api/history/session/<session_id>')
def session_messages(session_id):
    """指定セッションIDのメッセージ履歴を返すエンドポイント。"""
    db = SessionLocal()
    msgs = db.query(Message).filter(Message.session_id == session_id).order_by(Message.created_at).all()
    out = [{'role': m.role, 'text': m.text, 'created_at': m.created_at.isoformat()} for m in msgs]
    db.close()
    return jsonify(out)

@app.route('/api/audio/input', methods=['POST'])
def audio_input():
    """音声入力(STT)→対話応答までを一括処理するエンドポイント。

    - multipart/form-data でアップロードされた音声ファイルを audio_svc に転送
    - 取得したtranscriptをdialog_svcに渡してテキスト応答を生成
    """
    if 'file' not in request.files:
        return jsonify({'error': 'no file upload'}), 400
    f = request.files['file']
    files = {'file': (f.filename, f.stream, f.mimetype)}
    try:
        r = requests.post(f"{AUDIO_SVC_URL}/internal/stt", files=files, timeout=30)
        r.raise_for_status()
        res = r.json()
        transcript = res.get('transcript')
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    # 対話サービスへ転送し、テキスト応答を取得
    payload = {'session_id': request.form.get('session_id', 'web'), 'prompt': transcript}
    try:
        r2 = requests.post(f"{DIALOG_SVC_URL}/generate", json=payload, timeout=30)  # タイムアウトを30秒に延長
        r2.raise_for_status()
        text = r2.json().get('text')
    except Exception as e:
        text = f"[dialog error] {e}"
    return jsonify({'transcript': transcript, 'text_response': text})

@app.route('/api/audio/tts', methods=['POST'])
def audio_tts():
    """テキストから音声合成を行うTTSエンドポイント。

    audio_svc の `/internal/tts` を呼び出し、その戻りの `audio_url` をクライアントに返す。
    """
    data = request.json or {}
    text = data.get('text')
    if not text:
        return jsonify({'error': 'no text provided'}), 400
    try:
        r = requests.post(f"{AUDIO_SVC_URL}/internal/tts", json={'text': text}, timeout=30)
        r.raise_for_status()
        res = r.json()
        audio_url = res.get('audio_url')
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    return jsonify({'audio_url': audio_url})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
