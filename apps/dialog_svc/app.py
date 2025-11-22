"""対話生成サービス(dialog_svc)のFlaskアプリケーション。

OpenAI互換APIに対応し、APIキー・エンドポイントURL・モデル名を環境変数で指定可能。
未設定の場合はシンプルなエコーモックを返す。
"""

from flask import Flask, request, jsonify
import os
import requests
import sys
import time
import logging

# ロギング設定
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# shared モジュールのインポート
sys.path.insert(0, '/app')
from shared.db import SessionLocal
from shared.models import Message

app = Flask(__name__)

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

@app.route('/generate', methods=['POST'])
def generate():
    """LLMによる応答生成エンドポイント。

    - `LLM_API_KEY` が設定されている場合: 指定されたOpenAI互換APIに問い合わせ（リトライあり）
    - 未設定の場合: `Echo: ...` 形式のモックレスポンスを返す
    
    セッションIDに基づいて過去の会話履歴を取得し、LLMに送信します。
    エラー時は指数バックオフでリトライを行います。
    
    環境変数:
        - LLM_API_KEY: APIキー（または OPENROUTER_API_KEY）
        - LLM_API_URL: エンドポイントURL（デフォルト: OpenRouter）
        - LLM_MODEL: モデル名（デフォルト: gpt-4o-mini）
    """
    payload = request.json or {}
    prompt = payload.get('prompt')
    session_id = payload.get('session_id', 'default')
    
    if not prompt:
        logger.warning("プロンプトが指定されていません")
        return jsonify({'error':'no prompt'}), 400
    
    logger.info(f"応答生成開始 [session_id={session_id}, prompt_length={len(prompt)}]")
    
    # APIキーが設定されている場合はOpenAI互換APIを呼び出し
    if LLM_API_KEY:
        # DBから過去の会話履歴を取得（環境変数で設定可能）
        db = SessionLocal()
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
            for msg in history:
                messages.append({
                    'role': msg.role,
                    'content': msg.text
                })
            
            # 現在のプロンプトを追加（すでにapi_gatewayでDBに保存済みだが、まだcommitされていない可能性があるため）
            messages.append({
                'role': 'user',
                'content': prompt
            })
        finally:
            db.close()
        
        # リトライロジックでLLM呼び出し
        success, result = call_llm_with_retry(messages)
        
        if success:
            logger.info(f"応答生成成功 [response_length={len(result)}]")
            return jsonify({'text': result})
        else:
            logger.error(f"応答生成失敗: {result}")
            # エラーの場合は200で返すが、エラーフラグとメッセージを含める
            return jsonify({'text': result, 'error': True})
    else:
        # APIキー未設定時はエコーモック
        logger.info("エコーモードで応答")
        return jsonify({'text': f"Echo: {prompt}"})
