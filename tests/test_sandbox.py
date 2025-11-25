#!/usr/bin/env python3
"""サンドボックス機能のテストスクリプト。

エージェントモードでPythonコードを実行し、
サンドボックス環境が正しく動作することを確認する。
"""

import requests
import json
import time
import sys

API_BASE = "http://localhost:5080"

def create_agent_task(prompt: str) -> int:
    """エージェントタスクを作成する。
    
    Args:
        prompt: タスクのプロンプト
        
    Returns:
        作成されたタスクのID
    """
    response = requests.post(
        f"{API_BASE}/api/agent/task",
        json={
            "prompt": prompt,
            "session_id": "sandbox_test"
        }
    )
    response.raise_for_status()
    data = response.json()
    return data["task_id"]


def wait_for_task(task_id: int, timeout: int = 60) -> dict:
    """タスクの完了を待つ。
    
    Args:
        task_id: タスクID
        timeout: タイムアウト秒数
        
    Returns:
        タスクの詳細情報
    """
    start_time = time.time()
    
    while time.time() - start_time < timeout:
        response = requests.get(f"{API_BASE}/api/agent/task/{task_id}")
        response.raise_for_status()
        task = response.json()
        
        status = task.get("status")
        if status in ["done", "failed", "cancelled"]:
            return task
        
        time.sleep(2)
    
    raise TimeoutError(f"Task {task_id} did not complete within {timeout} seconds")


def print_task_events(task: dict):
    """タスクのイベントを表示する。
    
    Args:
        task: タスクの詳細情報
    """
    print("\n=== Task Events ===")
    for event in task.get("events", []):
        print(f"[{event['event_type']}] {event['detail']}")


def test_sandbox():
    """サンドボックス機能をテストする。"""
    
    print("🧪 サンドボックス機能のテスト開始\n")
    
    # テストケース1: 簡単な計算
    print("📝 Test 1: 簡単な数値計算")
    prompt1 = "Pythonで1から100までの合計を計算して結果を表示してください"
    task_id1 = create_agent_task(prompt1)
    print(f"Task ID: {task_id1}")
    
    task1 = wait_for_task(task_id1)
    print(f"Status: {task1['status']}")
    print(f"Result: {task1.get('result', 'No result')[:200]}")
    print_task_events(task1)
    
    # テストケース2: フィボナッチ数列
    print("\n📝 Test 2: フィボナッチ数列")
    prompt2 = "Pythonでフィボナッチ数列の最初の10項を計算して表示してください"
    task_id2 = create_agent_task(prompt2)
    print(f"Task ID: {task_id2}")
    
    task2 = wait_for_task(task_id2)
    print(f"Status: {task2['status']}")
    print(f"Result: {task2.get('result', 'No result')[:200]}")
    print_task_events(task2)
    
    # テストケース3: 素数判定
    print("\n📝 Test 3: 素数判定")
    prompt3 = "Pythonで1から20までの素数をリストアップしてください"
    task_id3 = create_agent_task(prompt3)
    print(f"Task ID: {task_id3}")
    
    task3 = wait_for_task(task_id3)
    print(f"Status: {task3['status']}")
    print(f"Result: {task3.get('result', 'No result')[:200]}")
    print_task_events(task3)
    
    # 結果サマリー
    print("\n" + "="*50)
    print("テスト結果サマリー:")
    print(f"Test 1 (合計計算): {task1['status']}")
    print(f"Test 2 (フィボナッチ): {task2['status']}")
    print(f"Test 3 (素数判定): {task3['status']}")
    
    success_count = sum(1 for t in [task1, task2, task3] if t['status'] == 'done')
    print(f"\n✅ 成功: {success_count}/3")
    
    if success_count == 3:
        print("\n🎉 全てのテストが成功しました！")
        return 0
    else:
        print("\n⚠️ 一部のテストが失敗しました")
        return 1


if __name__ == "__main__":
    try:
        sys.exit(test_sandbox())
    except Exception as e:
        print(f"\n❌ エラーが発生しました: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
