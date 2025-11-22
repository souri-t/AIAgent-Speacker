"""APIゲートウェイサービスのFlaskアプリケーション。

このモジュールは以下の機能を提供する:

- ブラウザ用のチャットUI (`/`)
- 対話モードのチャットAPI (`/api/chat`)
- エージェントタスクの作成・一覧・詳細・イベントストリームAPI
- 音声入力(STT)・音声合成(TTS)のゲートウェイAPI

各サービス(agent_service, audio_service)へのルーティングを一元的に担う。
"""

from flask import Flask, request, jsonify, render_template, stream_with_context, Response
from shared.db import SessionLocal, engine
from shared.models import Base, Message, AgentTask, AgentTaskEvent
import os
import requests
import redis
from rq import Queue
import time
import logging

# ロギング設定
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = Flask(__name__, static_folder='static', template_folder='templates')

# アプリ起動時にDBのテーブルを作成する
Base.metadata.create_all(bind=engine)

redis_url = os.environ.get('REDIS_URL', 'redis://localhost:6379/0')
redis_conn = redis.Redis.from_url(redis_url)
queue = Queue('default', connection=redis_conn)

AUDIO_SERVICE_URL = os.environ.get('AUDIO_SERVICE_URL', 'http://audio_service:5003')

# OpenAI互換APIの設定（環境変数から取得）
LLM_API_KEY = os.environ.get('LLM_API_KEY') or os.environ.get('OPENROUTER_API_KEY')
LLM_API_URL = os.environ.get('LLM_API_URL', 'https://api.openrouter.ai/v1/chat/completions')
LLM_MODEL = os.environ.get('LLM_MODEL', 'gpt-4o-mini')

# リトライ設定
MAX_RETRIES = 3
RETRY_DELAY = 1  # 初期遅延（秒）

# 会話履歴設定
MAX_HISTORY_COUNT = int(os.environ.get('MAX_HISTORY_COUNT', '20'))  # 履歴取得件数


def call_llm_with_retry(messages, max_retries=MAX_RETRIES):
    """LLM APIを指数バックオフでリトライ呼び出し。
    
    Args:
        messages: OpenAI形式のメッセージ配列
        max_retries: 最大リトライ回数
        
    Returns:
        tuple: (success: bool, result: str or error_message: str)
    """
    headers = {
        'Authorization': f'Bearer {LLM_API_KEY}',
        'Content-Type': 'application/json'
    }
    body = {
        'model': LLM_MODEL,
        'messages': messages,
        'temperature': 0.7
    }
    
    for attempt in range(max_retries):
        try:
            logger.info(f"LLM API呼び出し試行 {attempt + 1}/{max_retries}")
            start_time = time.time()
            
            r = requests.post(LLM_API_URL, json=body, headers=headers, timeout=20)
            
            elapsed = time.time() - start_time
            logger.info(f"LLM API応答時間: {elapsed:.2f}秒")
            
            r.raise_for_status()
            json_response = r.json()
            text = json_response.get('choices', [{}])[0].get('message', {}).get('content', '')
            
            if not text:
                logger.warning("LLM APIからの応答が空です")
                return False, "応答が空でした。もう一度お試しください。"
            
            return True, text
            
        except requests.exceptions.Timeout as e:
            logger.error(f"タイムアウト (試行 {attempt + 1}): {str(e)}")
            if attempt < max_retries - 1:
                delay = RETRY_DELAY * (2 ** attempt)  # 指数バックオフ: 1, 2, 4秒
                logger.info(f"{delay}秒後にリトライします...")
                time.sleep(delay)
            else:
                return False, "応答がタイムアウトしました。しばらく待ってから再度お試しください。"
                
        except requests.exceptions.ConnectionError as e:
            logger.error(f"接続エラー (試行 {attempt + 1}): {str(e)}")
            if attempt < max_retries - 1:
                delay = RETRY_DELAY * (2 ** attempt)
                logger.info(f"{delay}秒後にリトライします...")
                time.sleep(delay)
            else:
                return False, "サーバーに接続できませんでした。ネットワーク接続を確認してください。"
                
        except requests.exceptions.HTTPError as e:
            status_code = e.response.status_code if e.response else None
            logger.error(f"HTTPエラー {status_code} (試行 {attempt + 1}): {str(e)}")
            
            # 4xx系エラーはリトライしない
            if status_code and 400 <= status_code < 500:
                if status_code == 401:
                    return False, "APIキーが無効です。設定を確認してください。"
                elif status_code == 429:
                    return False, "APIの利用制限に達しました。しばらく待ってから再度お試しください。"
                else:
                    return False, f"リクエストエラー（{status_code}）が発生しました。"
            
            # 5xx系エラーはリトライ
            if attempt < max_retries - 1:
                delay = RETRY_DELAY * (2 ** attempt)
                logger.info(f"{delay}秒後にリトライします...")
                time.sleep(delay)
            else:
                return False, "サーバーエラーが発生しました。しばらく待ってから再度お試しください。"
                
        except Exception as e:
            logger.error(f"予期しないエラー (試行 {attempt + 1}): {str(e)}")
            if attempt < max_retries - 1:
                delay = RETRY_DELAY * (2 ** attempt)
                logger.info(f"{delay}秒後にリトライします...")
                time.sleep(delay)
            else:
                return False, f"エラーが発生しました: {str(e)}"
    
    return False, "最大リトライ回数に達しました。"


@app.route('/')
def index():
    """チャット用のWeb UIを返すビュー関数。"""
    return render_template('index.html')

@app.route('/sessions')
def sessions_page():
    """会話一覧画面を返すビュー関数。"""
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
    - LLM APIを呼び出して応答を生成（リトライあり）
    - 生成された応答をMessageテーブルに保存

    戻り値:
        JSON: {"text": 生成された応答テキスト}
    """
    payload = request.json or {}
    session_id = payload.get('session_id', 'default')
    text = payload.get('text', '')
    if not text:
        return jsonify({'error': 'empty text'}), 400

    logger.info(f"チャット開始 [session_id={session_id}, text_length={len(text)}]")

    # ユーザー発話を永続化
    db = SessionLocal()
    msg = Message(session_id=session_id, role='user', text=text)
    db.add(msg)
    db.commit()

    # APIキーが設定されている場合はLLM APIを呼び出し
    if LLM_API_KEY:
        # DBから過去の会話履歴を取得
        try:
            history = db.query(Message)\
                .filter(Message.session_id == session_id)\
                .order_by(Message.id.desc())\
                .limit(MAX_HISTORY_COUNT)\
                .all()
            
            # 時系列順に並び替え（descで取得したのでreverseする）
            history.reverse()
            
            logger.info(f"会話履歴取得: {len(history)}件 (最大{MAX_HISTORY_COUNT}件)")
            
            # メッセージ履歴をOpenAI形式に変換
            messages = []
            for h in history:
                messages.append({
                    'role': h.role,
                    'content': h.text
                })
        except Exception as e:
            logger.error(f"履歴取得エラー: {str(e)}")
            messages = [{'role': 'user', 'content': text}]
        
        # リトライロジックでLLM呼び出し
        success, resp_text = call_llm_with_retry(messages)
        
        if success:
            logger.info(f"応答生成成功 [response_length={len(resp_text)}]")
        else:
            logger.error(f"応答生成失敗: {resp_text}")
    else:
        # APIキー未設定時はエコーモック
        logger.info("エコーモードで応答")
        resp_text = f"Echo: {text}"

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
        - session_id: 会話識別子（省略時は"default"）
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
    # RQキューにタスクを投入（文字列指定で関数をインポート）
    try:
        queue.enqueue('agent_service.tasks.execute_agent_task', task_id)
    except Exception as e:
        # キュー投入が失敗した場合はステータスをfailedにしておく
        import logging
        logging.error(f"Failed to enqueue task: {e}")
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
    return jsonify({'tasks': out})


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
    task_data = {
        'id': t.id,
        'status': t.status,
        'prompt': t.prompt,
        'result': t.result,
        'session_id': t.session_id
    }
    return jsonify({'task': task_data, 'events': out_events})

@app.route('/api/agent/task/<int:task_id>/cancel', methods=['POST'])
def cancel_task(task_id):
    """エージェントタスクを停止するエンドポイント。"""
    db = SessionLocal()
    t = db.query(AgentTask).get(task_id)
    if not t:
        db.close()
        return jsonify({'error': 'not found'}), 404
    
    # pending または running のタスクのみ停止可能
    if t.status not in ['pending', 'running']:
        db.close()
        return jsonify({'error': 'cannot cancel task in status: ' + t.status}), 400
    
    t.status = 'cancelled'
    db.commit()
    
    # 停止イベントを記録
    event = AgentTaskEvent(
        task_id=task_id,
        event_type='cancelled',
        detail='タスクが手動で停止されました'
    )
    db.add(event)
    db.commit()
    db.close()
    
    return jsonify({'status': 'cancelled'})

@app.route('/api/agent/task/<int:task_id>/retry', methods=['POST'])
def retry_task(task_id):
    """失敗・停止したエージェントタスクを再開するエンドポイント。"""
    db = SessionLocal()
    t = db.query(AgentTask).get(task_id)
    if not t:
        db.close()
        return jsonify({'error': 'not found'}), 404
    
    # failed または cancelled のタスクのみ再開可能
    if t.status not in ['failed', 'cancelled']:
        db.close()
        return jsonify({'error': 'cannot retry task in status: ' + t.status}), 400
    
    # ステータスをpendingに戻す
    t.status = 'pending'
    t.result = None  # 前回の結果をクリア
    db.commit()
    
    # 再開イベントを記録
    event = AgentTaskEvent(
        task_id=task_id,
        event_type='retry',
        detail='タスクが再開されました'
    )
    db.add(event)
    db.commit()
    
    # RQキューに再追加
    try:
        job = queue.enqueue('agent_service.tasks.execute_agent_task', task_id)
        app.logger.info(f'Task {task_id} re-enqueued to RQ with job {job.id}')
    except Exception as e:
        app.logger.error(f'Failed to re-enqueue task {task_id}: {e}')
        t.status = 'failed'
        t.result = f'Failed to re-enqueue: {e}'
        db.commit()
        db.close()
        return jsonify({'error': 'failed to re-enqueue task'}), 500
    
    db.close()
    return jsonify({'status': 'pending', 'task_id': task_id})

@app.route('/api/history/sessions')
def sessions():
    """存在する会話IDの一覧を返すエンドポイント。
    
    各会話の最終メッセージ日時も含めて返す。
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
    """指定会話IDのメッセージ履歴を返すエンドポイント。"""
    db = SessionLocal()
    msgs = db.query(Message).filter(Message.session_id == session_id).order_by(Message.created_at).all()
    out = [{'role': m.role, 'text': m.text, 'created_at': m.created_at.isoformat()} for m in msgs]
    db.close()
    return jsonify(out)

@app.route('/api/audio/input', methods=['POST'])
def audio_input():
    """音声入力(STT)→対話応答までを一括処理するエンドポイント。

    - multipart/form-data でアップロードされた音声ファイルを audio_service に転送
    - 取得したtranscriptをLLM APIに渡してテキスト応答を生成
    """
    if 'file' not in request.files:
        return jsonify({'error': 'no file upload'}), 400
    f = request.files['file']
    files = {'file': (f.filename, f.stream, f.mimetype)}
    try:
        r = requests.post(f"{AUDIO_SERVICE_URL}/internal/stt", files=files, timeout=30)
        r.raise_for_status()
        res = r.json()
        transcript = res.get('transcript')
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    
    # LLM APIで応答生成
    session_id = request.form.get('session_id', 'web')
    
    if LLM_API_KEY:
        db = SessionLocal()
        try:
            # 会話履歴を取得
            history = db.query(Message)\
                .filter(Message.session_id == session_id)\
                .order_by(Message.id.desc())\
                .limit(MAX_HISTORY_COUNT)\
                .all()
            history.reverse()
            
            messages = []
            for h in history:
                messages.append({'role': h.role, 'content': h.text})
            messages.append({'role': 'user', 'content': transcript})
            
            # LLM呼び出し
            success, text = call_llm_with_retry(messages)
            if not success:
                text = f"[error] {text}"
        finally:
            db.close()
    else:
        text = f"Echo: {transcript}"
    
    return jsonify({'transcript': transcript, 'text_response': text})

@app.route('/api/audio/tts', methods=['POST'])
def audio_tts():
    """テキストから音声合成を行うTTSエンドポイント。

    audio_service の `/internal/tts` を呼び出し、その戻りの `audio_url` をクライアントに返す。
    """
    data = request.json or {}
    text = data.get('text')
    if not text:
        return jsonify({'error': 'no text provided'}), 400
    try:
        r = requests.post(f"{AUDIO_SERVICE_URL}/internal/tts", json={'text': text}, timeout=30)
        r.raise_for_status()
        res = r.json()
        audio_url = res.get('audio_url')
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    return jsonify({'audio_url': audio_url})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
