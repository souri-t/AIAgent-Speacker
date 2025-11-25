"""APIゲートウェイサービスのFlaskアプリケーション。

このモジュールは以下の機能を提供する:

- ブラウザ用のチャットUI (`/`)
- 対話モードのチャットAPI (`/api/chat`)
- エージェントタスクの作成・一覧・詳細・イベントストリームAPI
- 音声入力(STT)・音声合成(TTS)のゲートウェイAPI

各サービス(agent_service, audio_service)へのルーティングを一元的に担う。
"""

from flask import Flask, request, jsonify, render_template, stream_with_context, Response, session, send_file
from shared.db import SessionLocal, engine
from shared.models import Base, Message, AgentTask, AgentTaskEvent
import os
import requests
import redis
from rq import Queue
import time
import logging
import shutil
import json
import zipfile
from io import BytesIO
from werkzeug.utils import secure_filename

# ロギング設定
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = Flask(__name__, static_folder='static', template_folder='templates')

# セッション用の秘密鍵を設定
app.secret_key = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')

# アプリ起動時にDBのテーブルを作成する
Base.metadata.create_all(bind=engine)

redis_url = os.environ.get('REDIS_URL', 'redis://localhost:6379/0')
redis_conn = redis.Redis.from_url(redis_url)
queue = Queue('default', connection=redis_conn)

AUDIO_SERVICE_URL = os.environ.get('AUDIO_SERVICE_URL', 'http://audio_service:5003')

# ファイルアップロード設定
UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../data/uploads')
AGENT_WORK_DIR = os.environ.get('AGENT_WORK_DIR', '/data/agent_workspace')
ALLOWED_EXTENSIONS = {'pdf', 'docx', 'xlsx', 'pptx', 'txt', 'csv', 'json', 'png', 'jpg', 'jpeg', 'gif'}
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB

# アップロードフォルダを作成
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(AGENT_WORK_DIR, exist_ok=True)

# OpenAI互換APIの設定（環境変数から取得）
LLM_API_KEY = os.environ.get('LLM_API_KEY') or os.environ.get('OPENROUTER_API_KEY')
LLM_API_URL_BASE = os.environ.get('LLM_API_URL', 'https://api.openrouter.ai/v1')
# /chat/completionsエンドポイントを追加（ベースURLに含まれていない場合）
if not LLM_API_URL_BASE.endswith('/chat/completions'):
    LLM_API_URL = f"{LLM_API_URL_BASE}/chat/completions"
else:
    LLM_API_URL = LLM_API_URL_BASE
LLM_MODEL = os.environ.get('LLM_MODEL', 'gpt-4o-mini')

# リトライ設定
MAX_RETRIES = 3
RETRY_DELAY = 1  # 初期遅延（秒）

# 会話履歴設定
MAX_HISTORY_COUNT = int(os.environ.get('MAX_HISTORY_COUNT', '20'))  # 履歴取得件数


def call_llm_with_retry(messages, max_retries=MAX_RETRIES, temperature=None, max_tokens=None, top_p=None):
    """LLM APIを指数バックオフでリトライ呼び出し。
    
    Args:
        messages: OpenAI形式のメッセージ配列
        max_retries: 最大リトライ回数
        temperature: 温度パラメータ（Noneの場合は0.7）
        max_tokens: 最大トークン数（Noneの場合は指定なし）
        top_p: Top Pパラメータ（Noneの場合は指定なし）
        
    Returns:
        tuple: (success: bool, result: str or error_message: str, token_info: dict or None)
    """
    headers = {
        'Authorization': f'Bearer {LLM_API_KEY}',
        'Content-Type': 'application/json'
    }
    body = {
        'model': LLM_MODEL,
        'messages': messages,
        'temperature': temperature if temperature is not None else 0.7
    }
    
    # オプションパラメータを追加
    if max_tokens is not None:
        body['max_tokens'] = max_tokens
    if top_p is not None:
        body['top_p'] = top_p
    
    for attempt in range(max_retries):
        try:
            logger.info(f"LLM API呼び出し試行 {attempt + 1}/{max_retries}")
            start_time = time.time()
            
            r = requests.post(LLM_API_URL, json=body, headers=headers, timeout=20)
            
            elapsed = time.time() - start_time
            logger.info(f"LLM API応答時間: {elapsed:.2f}秒")
            
            r.raise_for_status()
            
            # レスポンスのデバッグ
            logger.info(f"レスポンスステータス: {r.status_code}")
            logger.info(f"レスポンスヘッダー Content-Type: {r.headers.get('Content-Type')}")
            logger.info(f"レスポンス本文の最初の200文字: {r.text[:200]}")
            
            json_response = r.json()
            text = json_response.get('choices', [{}])[0].get('message', {}).get('content', '')
            
            # トークン使用量の取得
            usage = json_response.get('usage', {})
            token_info = {
                'prompt_tokens': usage.get('prompt_tokens', 0),
                'completion_tokens': usage.get('completion_tokens', 0),
                'total_tokens': usage.get('total_tokens', 0)
            } if usage else None
            
            if not text:
                logger.warning("LLM APIからの応答が空です")
                return False, "応答が空でした。もう一度お試しください。", None
            
            return True, text, token_info
            
        except requests.exceptions.Timeout as e:
            logger.error(f"タイムアウト (試行 {attempt + 1}): {str(e)}")
            if attempt < max_retries - 1:
                delay = RETRY_DELAY * (2 ** attempt)  # 指数バックオフ: 1, 2, 4秒
                logger.info(f"{delay}秒後にリトライします...")
                time.sleep(delay)
            else:
                return False, "応答がタイムアウトしました。しばらく待ってから再度お試しください。", None
                
        except requests.exceptions.ConnectionError as e:
            logger.error(f"接続エラー (試行 {attempt + 1}): {str(e)}")
            if attempt < max_retries - 1:
                delay = RETRY_DELAY * (2 ** attempt)
                logger.info(f"{delay}秒後にリトライします...")
                time.sleep(delay)
            else:
                return False, "サーバーに接続できませんでした。ネットワーク接続を確認してください。", None
                
        except requests.exceptions.HTTPError as e:
            status_code = e.response.status_code if e.response else None
            logger.error(f"HTTPエラー {status_code} (試行 {attempt + 1}): {str(e)}")
            
            # 4xx系エラーはリトライしない
            if status_code and 400 <= status_code < 500:
                if status_code == 401:
                    return False, "APIキーが無効です。設定を確認してください。", None
                elif status_code == 429:
                    return False, "APIの利用制限に達しました。しばらく待ってから再度お試しください。", None
                else:
                    return False, f"リクエストエラー（{status_code}）が発生しました。", None
            
            # 5xx系エラーはリトライ
            if attempt < max_retries - 1:
                delay = RETRY_DELAY * (2 ** attempt)
                logger.info(f"{delay}秒後にリトライします...")
                time.sleep(delay)
            else:
                return False, "サーバーエラーが発生しました。しばらく待ってから再度お試しください。", None
        
        except requests.exceptions.JSONDecodeError as e:
            logger.error(f"JSONデコードエラー (試行 {attempt + 1}): {str(e)}")
            logger.error(f"レスポンステキスト: {r.text[:500] if 'r' in locals() else 'N/A'}")
            if attempt < max_retries - 1:
                delay = RETRY_DELAY * (2 ** attempt)
                logger.info(f"{delay}秒後にリトライします...")
                time.sleep(delay)
            else:
                return False, f"APIレスポンスの形式が不正です: {r.text[:200] if 'r' in locals() else str(e)}", None
                
        except Exception as e:
            logger.error(f"予期しないエラー (試行 {attempt + 1}): {str(e)}")
            logger.error(f"エラータイプ: {type(e).__name__}")
            if 'r' in locals():
                logger.error(f"レスポンステキスト: {r.text[:500]}")
            if attempt < max_retries - 1:
                delay = RETRY_DELAY * (2 ** attempt)
                logger.info(f"{delay}秒後にリトライします...")
                time.sleep(delay)
            else:
                return False, f"エラーが発生しました: {str(e)}", None
    
    return False, "最大リトライ回数に達しました。", None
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
    db = SessionLocal()
    try:
        task = db.query(AgentTask).get(task_id)
        if not task:
            db.close()
            return "Task not found", 404
        
        # 生成ファイル情報を解析
        generated_files_list = None
        if task.generated_files:
            try:
                generated_files_list = json.loads(task.generated_files)
            except:
                pass
        
        # タスクデータを辞書に変換
        task_dict = {
            'id': task.id,
            'status': task.status,
            'prompt': task.prompt,
            'result': task.result,
            'created_at': task.created_at.isoformat() if task.created_at else None,
            'session_id': task.session_id,
            'generated_files': task.generated_files
        }
        
        db.close()
        return render_template('task_detail.html', task=task_dict, generated_files=generated_files_list)
    except Exception as e:
        db.close()
        logger.error(f"Error loading task {task_id}: {e}")
        return f"Error loading task: {e}", 500

@app.route('/settings')
def settings_page():
    """設定画面を返すビュー関数。"""
    return render_template('settings.html')

@app.route('/api/settings', methods=['GET', 'POST'])
def settings_api():
    """設定の取得・保存APIエンドポイント。"""
    if request.method == 'GET':
        # 設定を取得（現在は環境変数のデフォルト値を返す）
        return jsonify({
            'temperature': float(os.getenv('LLM_TEMPERATURE', '0.7')),
            'max_tokens': int(os.getenv('LLM_MAX_TOKENS', '1000')),
            'top_p': float(os.getenv('LLM_TOP_P', '1.0')),
            'system_prompt': os.getenv('LLM_SYSTEM_PROMPT', '親切で知識豊富なAIアシスタントです。'),
            'max_history': int(os.getenv('MAX_HISTORY_COUNT', '20'))
        })
    else:
        # 設定を検証して保存（現在はセッションに保存）
        try:
            data = request.json
            
            # バリデーション
            temperature = float(data.get('temperature', 0.7))
            if not 0 <= temperature <= 2:
                return jsonify({'success': False, 'error': '温度は0〜2の範囲で指定してください'}), 400
            
            max_tokens = int(data.get('max_tokens', 1000))
            if not 100 <= max_tokens <= 4000:
                return jsonify({'success': False, 'error': '最大トークン数は100〜4000の範囲で指定してください'}), 400
            
            top_p = float(data.get('top_p', 1.0))
            if not 0 <= top_p <= 1:
                return jsonify({'success': False, 'error': 'Top Pは0〜1の範囲で指定してください'}), 400
            
            system_prompt = data.get('system_prompt', '')
            if len(system_prompt) > 2000:
                return jsonify({'success': False, 'error': 'システムプロンプトは2000文字以内で指定してください'}), 400
            
            max_history = int(data.get('max_history', 20))
            if not 5 <= max_history <= 100:
                return jsonify({'success': False, 'error': '会話履歴保持数は5〜100の範囲で指定してください'}), 400
            
            # セッションに保存
            session['llm_settings'] = {
                'temperature': temperature,
                'max_tokens': max_tokens,
                'top_p': top_p,
                'system_prompt': system_prompt,
                'max_history': max_history
            }
            
            return jsonify({'success': True, 'message': '設定を保存しました'})
            
        except (ValueError, TypeError) as e:
            return jsonify({'success': False, 'error': f'無効な設定値です: {str(e)}'}), 400

def allowed_file(filename):
    """ファイルの拡張子が許可されているかチェック"""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@app.route('/api/upload', methods=['POST'])
def upload_file():
    """ファイルアップロードAPI。
    
    ファイルをアップロードし、セッションに保存する。
    エージェントモードやチャットでファイルを参照できるようにする。
    
    Returns:
        JSON: {"success": True, "file_id": string, "filename": string, "size": int}
    """
    if 'file' not in request.files:
        return jsonify({'success': False, 'error': 'ファイルが選択されていません'}), 400
    
    file = request.files['file']
    
    if file.filename == '':
        return jsonify({'success': False, 'error': 'ファイルが選択されていません'}), 400
    
    if not allowed_file(file.filename):
        return jsonify({
            'success': False, 
            'error': f'サポートされていないファイル形式です。許可されている拡張子: {", ".join(ALLOWED_EXTENSIONS)}'
        }), 400
    
    try:
        # ファイルサイズチェック
        file.seek(0, os.SEEK_END)
        file_size = file.tell()
        file.seek(0)
        
        if file_size > MAX_FILE_SIZE:
            return jsonify({
                'success': False, 
                'error': f'ファイルサイズが大きすぎます（最大{MAX_FILE_SIZE // 1024 // 1024}MB）'
            }), 400
        
        # 安全なファイル名を生成
        filename = secure_filename(file.filename)
        timestamp = int(time.time())
        unique_filename = f"{timestamp}_{filename}"
        
        # アップロードフォルダに保存
        upload_path = os.path.join(UPLOAD_FOLDER, unique_filename)
        file.save(upload_path)
        
        # セッションにファイル情報を保存
        if 'uploaded_files' not in session:
            session['uploaded_files'] = []
        
        file_info = {
            'file_id': unique_filename,
            'original_name': filename,
            'upload_path': upload_path,
            'size': file_size,
            'timestamp': timestamp
        }
        
        session['uploaded_files'].append(file_info)
        session.modified = True
        
        logger.info(f"ファイルアップロード成功: {filename} ({file_size:,} bytes)")
        
        return jsonify({
            'success': True,
            'file_id': unique_filename,
            'filename': filename,
            'size': file_size
        })
        
    except Exception as e:
        logger.error(f"ファイルアップロードエラー: {str(e)}")
        return jsonify({'success': False, 'error': f'アップロードに失敗しました: {str(e)}'}), 500

@app.route('/api/chat', methods=['POST'])
def chat():
    """対話モードのチャットAPI。

    クライアントからのテキスト入力を受け取り:
    - Messageテーブルにユーザー発話を保存
    - 添付ファイルがあれば処理
    - LLM APIを呼び出して応答を生成（リトライあり）
    - 生成された応答をMessageテーブルに保存

    戻り値:
        JSON: {"text": 生成された応答テキスト}
    """
    payload = request.json or {}
    session_id = payload.get('session_id', 'default')
    text = payload.get('text', '')
    file_ids = payload.get('file_ids', [])  # 添付ファイルのID配列
    
    if not text:
        return jsonify({'error': 'empty text'}), 400

    logger.info(f"チャット開始 [session_id={session_id}, text_length={len(text)}, files={len(file_ids)}]")

    # 添付ファイルの処理
    file_context = ""
    attachment_info = []  # 添付ファイル情報を保存するリスト
    
    if file_ids:
        uploaded_files = session.get('uploaded_files', [])
        for file_id in file_ids:
            # セッションからファイル情報を取得
            file_info = next((f for f in uploaded_files if f['file_id'] == file_id), None)
            if file_info:
                logger.info(f"添付ファイル検出: {file_info['original_name']}")
                
                # 添付ファイル情報をリストに追加（UI表示用）
                attachment_info.append({
                    'file_id': file_info['file_id'],
                    'name': file_info['original_name'],  # フロントエンドでは'name'を期待
                    'size': file_info.get('size', 0)
                })
                
                # ファイルの内容を読み取る（Markitdownを使用）
                try:
                    from markitdown import MarkItDown
                    md = MarkItDown()
                    result = md.convert(file_info['upload_path'])
                    
                    # 変換結果を取得
                    if hasattr(result, 'text_content'):
                        content = result.text_content
                    else:
                        content = str(result)
                    
                    if content and content.strip():
                        file_context += f"\n\n--- 添付ファイル: {file_info['original_name']} ---\n"
                        file_context += content
                        file_context += f"\n--- {file_info['original_name']} ここまで ---\n"
                        logger.info(f"ファイル読み取り成功: {file_info['original_name']} ({len(content)} 文字)")
                    else:
                        file_context += f"\n\n添付ファイル: {file_info['original_name']} (内容を読み取れませんでした)\n"
                        logger.warning(f"ファイル内容が空: {file_info['original_name']}")
                        
                except Exception as e:
                    logger.error(f"ファイル読み取りエラー: {file_info['original_name']}, {str(e)}")
                    file_context += f"\n\n添付ファイル: {file_info['original_name']} (読み取りエラー: {str(e)})\n"
    
    # セッションから設定を取得
    llm_settings = session.get('llm_settings', {})
    temperature = llm_settings.get('temperature', 0.7)
    max_tokens = llm_settings.get('max_tokens')
    top_p = llm_settings.get('top_p')
    system_prompt = llm_settings.get('system_prompt', '')
    max_history = llm_settings.get('max_history', MAX_HISTORY_COUNT)
    
    logger.info(f"LLM設定: temp={temperature}, max_tokens={max_tokens}, top_p={top_p}, max_history={max_history}")

    # ユーザー発話を永続化（元のテキストのみ、ファイル内容は含めない）
    db = SessionLocal()
    msg = Message(
        session_id=session_id, 
        role='user', 
        text=text,  # 元のユーザーテキストのみ
        attachments=json.dumps(attachment_info) if attachment_info else None  # 添付ファイル情報
    )
    db.add(msg)
    db.commit()

    # APIキーが設定されている場合はLLM APIを呼び出し
    if LLM_API_KEY:
        # DBから過去の会話履歴を取得
        try:
            history = db.query(Message)\
                .filter(Message.session_id == session_id)\
                .order_by(Message.id.desc())\
                .limit(max_history)\
                .all()
            
            # 時系列順に並び替え（descで取得したのでreverseする）
            history.reverse()
            
            logger.info(f"会話履歴取得: {len(history)}件 (最大{max_history}件)")
            
            # メッセージ履歴をOpenAI形式に変換
            messages = []
            
            # システムプロンプトが設定されていれば先頭に追加
            if system_prompt:
                messages.append({
                    'role': 'system',
                    'content': system_prompt
                })
            
            for i, h in enumerate(history):
                # 最後のユーザーメッセージ（現在のメッセージ）にファイルコンテキストを追加
                content = h.text
                if i == len(history) - 1 and h.role == 'user' and file_context:
                    content = f"{h.text}{file_context}"
                
                messages.append({
                    'role': h.role,
                    'content': content
                })
        except Exception as e:
            logger.error(f"履歴取得エラー: {str(e)}")
            # エラー時は現在のメッセージのみ（ファイルコンテキスト含む）
            current_content = f"{text}{file_context}" if file_context else text
            messages = [{'role': 'user', 'content': current_content}]
            if system_prompt:
                messages.insert(0, {'role': 'system', 'content': system_prompt})
        
        # リトライロジックでLLM呼び出し（設定パラメータを渡す）
        success, resp_text, token_info = call_llm_with_retry(
            messages, 
            temperature=temperature,
            max_tokens=max_tokens,
            top_p=top_p
        )
        
        if success:
            logger.info(f"応答生成成功 [response_length={len(resp_text)}]")
        else:
            logger.error(f"応答生成失敗: {resp_text}")
    else:
        # APIキー未設定時はエコーモック
        logger.info("エコーモードで応答")
        resp_text = f"Echo: {text}"
        token_info = None

    # アシスタント応答を永続化
    ans = Message(session_id=session_id, role='assistant', text=resp_text)
    
    # トークン使用量をJSON形式で保存
    if token_info:
        ans.token_usage = json.dumps(token_info)
    
    db.add(ans)
    db.commit()
    db.refresh(ans)
    
    response_data = {
        'text': resp_text,
        'message_id': ans.id
    }
    
    # トークン情報があれば追加
    if token_info:
        response_data['token_usage'] = token_info
    
    db.close()
    return jsonify(response_data)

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
    file_ids = payload.get('file_ids', [])  # 添付ファイルのID配列
    
    if not prompt:
        return jsonify({'error': 'empty prompt'}), 400

    # 添付ファイルをAGENT_WORK_DIRにコピー
    copied_files = []
    if file_ids:
        uploaded_files = session.get('uploaded_files', [])
        for file_id in file_ids:
            file_info = next((f for f in uploaded_files if f['file_id'] == file_id), None)
            if file_info:
                try:
                    # エージェント作業ディレクトリにコピー
                    dest_path = os.path.join(AGENT_WORK_DIR, file_info['original_name'])
                    shutil.copy2(file_info['upload_path'], dest_path)
                    copied_files.append(file_info['original_name'])
                    logger.info(f"ファイルをエージェント作業ディレクトリにコピー: {file_info['original_name']}")
                except Exception as e:
                    logger.error(f"ファイルコピーエラー: {str(e)}")
    
    # ファイルがある場合、プロンプトに追記
    if copied_files:
        file_list = "\n".join([f"- {f}" for f in copied_files])
        prompt = f"{prompt}\n\n添付ファイル:\n{file_list}\n\n※これらのファイルは作業ディレクトリに配置済みです。read_documentツールで内容を確認できます。"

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
    
    # 生成ファイル情報を取得
    generated_files = None
    if t.generated_files:
        try:
            generated_files = json.loads(t.generated_files)
        except:
            pass
    
    db.close()
    task_data = {
        'id': t.id,
        'status': t.status,
        'prompt': t.prompt,
        'result': t.result,
        'session_id': t.session_id,
        'generated_files': generated_files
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
    
    各会話の最終メッセージ日時と最初のメッセージも含めて返す。
    """
    db = SessionLocal()
    # session_idごとにグループ化して最新のcreated_atを取得
    from sqlalchemy import func
    rows = db.query(
        Message.session_id,
        func.max(Message.created_at).label('last_message_at')
    ).group_by(Message.session_id).order_by(func.max(Message.created_at).desc()).all()
    
    result = []
    for r in rows:
        # 各セッションの最初のメッセージを取得
        first_message = db.query(Message).filter(
            Message.session_id == r.session_id,
            Message.role == 'user'
        ).order_by(Message.created_at).first()
        
        result.append({
            'session_id': r.session_id,
            'last_message_at': r.last_message_at.isoformat(),
            'first_message': first_message.text if first_message else None
        })
    
    db.close()
    return jsonify(result)

@app.route('/api/history/session/<session_id>')
def session_messages(session_id):
    """指定会話IDのメッセージ履歴を返すエンドポイント。"""
    db = SessionLocal()
    msgs = db.query(Message).filter(Message.session_id == session_id).order_by(Message.created_at).all()
    
    out = []
    for m in msgs:
        msg_data = {
            'role': m.role, 
            'text': m.text, 
            'created_at': m.created_at.isoformat()
        }
        # トークン使用量があれば追加
        if m.token_usage:
            import json
            try:
                msg_data['token_usage'] = json.loads(m.token_usage)
            except:
                pass
        out.append(msg_data)
    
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


# ==========================================
# ウェイクワード・常駐モード関連エンドポイント
# ==========================================

@app.route('/api/wake-word/start', methods=['POST'])
def start_wake_word():
    """ウェイクワード検知を開始する（audio_serviceへのプロキシ）。"""
    try:
        r = requests.post(f"{AUDIO_SERVICE_URL}/api/wake-word/start", timeout=10)
        r.raise_for_status()
        return jsonify(r.json())
    except Exception as e:
        logger.error(f"Error starting wake word: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/wake-word/stop', methods=['POST'])
def stop_wake_word():
    """ウェイクワード検知を停止する（audio_serviceへのプロキシ）。"""
    try:
        r = requests.post(f"{AUDIO_SERVICE_URL}/api/wake-word/stop", timeout=10)
        r.raise_for_status()
        return jsonify(r.json())
    except Exception as e:
        logger.error(f"Error stopping wake word: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/wake-word/status', methods=['GET'])
def wake_word_status():
    """ウェイクワード検知の状態を取得する（audio_serviceへのプロキシ）。"""
    try:
        r = requests.get(f"{AUDIO_SERVICE_URL}/api/wake-word/status", timeout=10)
        r.raise_for_status()
        return jsonify(r.json())
    except Exception as e:
        logger.error(f"Error getting wake word status: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/wake-word/config', methods=['GET', 'POST'])
def wake_word_config():
    """ウェイクワード設定を取得・更新する（audio_serviceへのプロキシ）。"""
    try:
        if request.method == 'GET':
            r = requests.get(f"{AUDIO_SERVICE_URL}/api/wake-word/config", timeout=10)
        else:
            r = requests.post(
                f"{AUDIO_SERVICE_URL}/api/wake-word/config",
                json=request.json,
                timeout=10
            )
        r.raise_for_status()
        return jsonify(r.json())
    except Exception as e:
        logger.error(f"Error with wake word config: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/voice/manual', methods=['POST'])
def manual_voice_trigger():
    """手動音声トリガー（audio_serviceへのプロキシ）。"""
    try:
        r = requests.post(
            f"{AUDIO_SERVICE_URL}/api/voice/manual",
            json=request.json,
            timeout=30
        )
        r.raise_for_status()
        return jsonify(r.json())
    except Exception as e:
        logger.error(f"Error in manual voice trigger: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/audio/browser-input', methods=['POST'])
def browser_audio_input():
    """ブラウザから録音した音声を受け取る。
    
    audio_serviceが利用可能な場合はそちらで処理（STT + LLM + TTS）。
    利用できない場合は簡易処理（音声なしで応答のみ）。
    """
    try:
        # まずaudio_serviceへの転送を試みる
        files = {}
        if 'audio' in request.files:
            audio_file = request.files['audio']
            files['audio'] = (audio_file.filename, audio_file.stream, audio_file.content_type)
        
        try:
            r = requests.post(
                f"{AUDIO_SERVICE_URL}/api/audio/input",
                files=files,
                timeout=30
            )
            r.raise_for_status()
            return jsonify(r.json())
        except requests.RequestException as audio_service_error:
            logger.warning(f"audio_service not available: {audio_service_error}. Using fallback mode.")
            
            # フォールバック: 音声認識なしで簡易応答
            return jsonify({
                'success': False,
                'error': 'audio_service is not available',
                'text': '',
                'response': 'すみません、現在音声認識サービスが利用できません。テキスト入力をご利用ください。',
                'audio_url': None
            })
            
    except Exception as e:
        logger.error(f"Error in browser audio input: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/download/<message_id>', methods=['GET'])
def download_files(message_id):
    """メッセージに添付されたファイルをダウンロードする。
    
    複数ファイルの場合はZIPにまとめてダウンロード。
    """
    db = SessionLocal()
    try:
        # メッセージを取得
        message = db.query(Message).filter(Message.id == message_id).first()
        if not message:
            return jsonify({'error': 'メッセージが見つかりません'}), 404
        
        # 添付ファイル情報を取得
        if not message.attachments:
            return jsonify({'error': 'ファイルが添付されていません'}), 404
        
        files_info = json.loads(message.attachments)
        if not files_info or len(files_info) == 0:
            return jsonify({'error': 'ファイルが添付されていません'}), 404
        
        # 単一ファイルの場合
        if len(files_info) == 1:
            file_info = files_info[0]
            file_path = file_info.get('path')
            filename = file_info.get('name')
            
            if not file_path or not os.path.exists(file_path):
                return jsonify({'error': 'ファイルが見つかりません'}), 404
            
            return send_file(
                file_path,
                as_attachment=True,
                download_name=filename,
                mimetype='application/octet-stream'
            )
        
        # 複数ファイルの場合はZIPにまとめる
        memory_file = BytesIO()
        with zipfile.ZipFile(memory_file, 'w', zipfile.ZIP_DEFLATED) as zf:
            for file_info in files_info:
                file_path = file_info.get('path')
                filename = file_info.get('name')
                
                if file_path and os.path.exists(file_path):
                    zf.write(file_path, filename)
        
        memory_file.seek(0)
        
        return send_file(
            memory_file,
            as_attachment=True,
            download_name=f'files_{message_id}.zip',
            mimetype='application/zip'
        )
        
    except Exception as e:
        logger.error(f"ファイルダウンロード中にエラー: {str(e)}")
        return jsonify({'error': str(e)}), 500
    finally:
        db.close()


@app.route('/api/download/task/<int:task_id>', methods=['GET'])
def download_task_files(task_id):
    """タスクで生成されたファイルをダウンロードする。
    
    複数ファイルの場合はZIPにまとめてダウンロード。
    """
    db = SessionLocal()
    try:
        # タスクを取得
        task = db.query(AgentTask).filter(AgentTask.id == task_id).first()
        if not task:
            return jsonify({'error': 'タスクが見つかりません'}), 404
        
        # 生成ファイル情報を取得
        if not task.generated_files:
            return jsonify({'error': 'ファイルが生成されていません'}), 404
        
        files_info = json.loads(task.generated_files)
        if not files_info or len(files_info) == 0:
            return jsonify({'error': 'ファイルが生成されていません'}), 404
        
        # 単一ファイルの場合
        if len(files_info) == 1:
            file_info = files_info[0]
            file_path = file_info.get('path')
            filename = file_info.get('name')
            
            if not file_path or not os.path.exists(file_path):
                return jsonify({'error': 'ファイルが見つかりません'}), 404
            
            return send_file(
                file_path,
                as_attachment=True,
                download_name=filename,
                mimetype='application/octet-stream'
            )
        
        # 複数ファイルの場合はZIPにまとめる
        memory_file = BytesIO()
        with zipfile.ZipFile(memory_file, 'w', zipfile.ZIP_DEFLATED) as zf:
            for file_info in files_info:
                file_path = file_info.get('path')
                filename = file_info.get('name')
                
                if file_path and os.path.exists(file_path):
                    zf.write(file_path, filename)
        
        memory_file.seek(0)
        
        return send_file(
            memory_file,
            as_attachment=True,
            download_name=f'task_{task_id}_files.zip',
            mimetype='application/zip'
        )
        
    except Exception as e:
        logger.error(f"ファイルダウンロード中にエラー: {str(e)}")
        return jsonify({'error': str(e)}), 500
    finally:
        db.close()


@app.route('/api/llm/settings', methods=['GET', 'POST'])
def llm_settings():
    """LLM設定の取得・更新"""
    db = SessionLocal()
    try:
        if request.method == 'GET':
            # 設定を取得（なければデフォルト値を返す）
            from shared.models import LLMSettings
            settings = db.query(LLMSettings).first()
            
            if settings:
                return jsonify({
                    'temperature': settings.temperature,
                    'max_tokens': settings.max_tokens,
                    'top_p': settings.top_p,
                    'max_history': settings.max_history,
                    'system_prompt': settings.system_prompt or ''
                })
            else:
                # デフォルト値を返す
                return jsonify({
                    'temperature': 1.3,
                    'max_tokens': 1000,
                    'top_p': 1.0,
                    'max_history': 25,
                    'system_prompt': ''
                })
        
        elif request.method == 'POST':
            # 設定を更新
            from shared.models import LLMSettings
            data = request.json
            
            settings = db.query(LLMSettings).first()
            if settings:
                # 既存の設定を更新
                settings.temperature = data.get('temperature', 1.3)
                settings.max_tokens = data.get('max_tokens', 1000)
                settings.top_p = data.get('top_p', 1.0)
                settings.max_history = data.get('max_history', 25)
                settings.system_prompt = data.get('system_prompt', '')
            else:
                # 新規作成
                settings = LLMSettings(
                    temperature=data.get('temperature', 1.3),
                    max_tokens=data.get('max_tokens', 1000),
                    top_p=data.get('top_p', 1.0),
                    max_history=data.get('max_history', 25),
                    system_prompt=data.get('system_prompt', '')
                )
                db.add(settings)
            
            db.commit()
            return jsonify({'status': 'success'})
            
    except Exception as e:
        logger.error(f"LLM設定の処理中にエラー: {str(e)}")
        db.rollback()
        return jsonify({'error': str(e)}), 500
    finally:
        db.close()


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)


