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


def get_active_profile_name() -> str | None:
    raw = os.environ.get("ROLE_TRIAGE_PROFILE", "").strip()
    return raw or None


def get_profile_dir(profile_name: str | None = None) -> Path | None:
    name = profile_name if profile_name is not None else get_active_profile_name()
    if not name:
        return None
    direct = Path(name)
    if direct.is_absolute():
        return direct
    return PROJECT_ROOT / "profiles" / name


def get_db_path(profile_name: str | None = None) -> Path:
    raw = os.environ.get("ROLE_TRIAGE_DB_PATH")
    if raw and profile_name is None:
        path = Path(raw)
        return path if path.is_absolute() else PROJECT_ROOT / path
    active_name = profile_name if profile_name is not None else get_active_profile_name()
    if active_name:
        safe = Path(active_name).name
        return PROJECT_ROOT / "data" / safe / "triage.db"
    return PROJECT_ROOT / "data" / "triage.db"


def get_openrouter_api_key() -> str | None:
    load_dotenv(PROJECT_ROOT / ".env", override=True)
    key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not key or key == "sk-or-v1-your-key-here":
        return None
    return key


def get_frontend_dist_dir() -> Path:
    return PROJECT_ROOT / "frontend" / "dist"


def get_instructions_path(profile_name: str | None = None) -> Path:
    prof_dir = get_profile_dir(profile_name)
    if prof_dir is not None:
        candidate = prof_dir / "INSTRUCTIONS.md"
        if candidate.exists():
            return candidate
    return PROJECT_ROOT / "INSTRUCTIONS.md"


def get_profile_config_path(profile_name: str | None = None) -> Path | None:
    prof_dir = get_profile_dir(profile_name)
    if prof_dir is not None:
        candidate = prof_dir / "profile.json"
        if candidate.exists():
            return candidate
    return None


def get_profile_context_docs_dir(profile_name: str | None = None) -> Path | None:
    prof_dir = get_profile_dir(profile_name)
    if prof_dir is not None:
        candidate = prof_dir / "context_docs"
        if candidate.is_dir():
            return candidate
    return None
