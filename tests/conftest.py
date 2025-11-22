"""pytest設定ファイル: apps ディレクトリをPythonパスに追加"""
import sys
from pathlib import Path

# appsディレクトリをPythonパスに追加
apps_dir = Path(__file__).parent.parent / "apps"
sys.path.insert(0, str(apps_dir))
