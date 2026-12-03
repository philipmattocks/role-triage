from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

DEFAULT_MODEL = "~google/gemini-neon-latest"
DEFAULT_SEARCH_ENGINE = "native"
DEFAULT_FETCH_ENGINE = "auto"
DEFAULT_REASONING_EFFORT = "medium"

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"


def get_db_path() -> Path:
    raw = os.environ.get("ROLE_TRIAGE_DB_PATH")
    if raw:
        path = Path(raw)
        return path if path.is_absolute() else PROJECT_ROOT / path
    return PROJECT_ROOT / "data" / "triage.db"


def get_openrouter_api_key() -> str | None:
    load_dotenv(PROJECT_ROOT / ".env", override=True)
    key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not key or key == "sk-or-v1-your-key-here":
        return None
    return key


def get_frontend_dist_dir() -> Path:
    return PROJECT_ROOT / "frontend" / "dist"


def get_instructions_path() -> Path:
    return PROJECT_ROOT / "INSTRUCTIONS.md"
