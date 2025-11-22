#!/usr/bin/env python3
"""データベースマイグレーションスクリプト

新しいカラム (attachments, generated_files, token_usage) を追加する。
"""
import sys
import os
import sqlite3

# プロジェクトルートをパスに追加
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

DB_PATH = os.path.join(os.path.dirname(__file__), '../data/app.db')

def migrate():
    """データベースにカラムを追加する"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    try:
        # messages テーブルに attachments カラムを追加
        print("Adding 'attachments' column to 'messages' table...")
        cursor.execute("""
            ALTER TABLE messages ADD COLUMN attachments TEXT
        """)
        print("✅ 'attachments' column added successfully")
    except sqlite3.OperationalError as e:
        if "duplicate column name" in str(e).lower():
            print("⚠️  'attachments' column already exists")
        else:
            raise
    
    try:
        # messages テーブルに token_usage カラムを追加
        print("Adding 'token_usage' column to 'messages' table...")
        cursor.execute("""
            ALTER TABLE messages ADD COLUMN token_usage TEXT
        """)
        print("✅ 'token_usage' column added successfully")
    except sqlite3.OperationalError as e:
        if "duplicate column name" in str(e).lower():
            print("⚠️  'token_usage' column already exists")
        else:
            raise
    
    try:
        # agent_tasks テーブルに generated_files カラムを追加
        print("Adding 'generated_files' column to 'agent_tasks' table...")
        cursor.execute("""
            ALTER TABLE agent_tasks ADD COLUMN generated_files TEXT
        """)
        print("✅ 'generated_files' column added successfully")
    except sqlite3.OperationalError as e:
        if "duplicate column name" in str(e).lower():
            print("⚠️  'generated_files' column already exists")
        else:
            raise
    
    conn.commit()
    conn.close()
    print("\n✅ Migration completed successfully!")

if __name__ == '__main__':
    if not os.path.exists(DB_PATH):
        print(f"❌ Database file not found: {DB_PATH}")
        print("Please run the application first to create the database.")
        sys.exit(1)
    
    migrate()
