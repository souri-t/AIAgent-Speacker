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
    
    try:
        # llm_settings テーブルを作成
        print("Creating 'llm_settings' table...")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS llm_settings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                temperature REAL DEFAULT 1.3,
                max_tokens INTEGER DEFAULT 1000,
                top_p REAL DEFAULT 1.0,
                max_history INTEGER DEFAULT 25,
                system_prompt TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        print("✅ 'llm_settings' table created successfully")
    except sqlite3.Error as e:
        print(f"⚠️  Error creating 'llm_settings' table: {e}")
    
    conn.commit()
    conn.close()
    print("\n✅ Migration completed successfully!")

if __name__ == '__main__':
    if not os.path.exists(DB_PATH):
        print(f"❌ Database file not found: {DB_PATH}")
        print("Please run the application first to create the database.")
        sys.exit(1)
    
    migrate()
