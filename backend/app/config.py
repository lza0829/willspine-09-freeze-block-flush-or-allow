from __future__ import annotations
import os
from pathlib import Path

PROJECT_NAME = "遗讯脊"
DB_PATH = Path(os.environ.get("WILLSPINE_DB", Path(__file__).resolve().parents[2] / "data" / "willspine.db"))
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
