from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from backend.config import (
    DEFAULT_MODEL,
    PROJECT_ROOT,
    get_active_profile_name,
    get_db_path,
    get_instructions_path,
    get_profile_config_path,
    get_profile_context_docs_dir,
)
from backend.models import (
    AppSettings,
    Citation,
    ContextDoc,
    ContextDocCreate,
    ContextDocUpdate,
    DiscoveredJob,
    DiscoveredJobUpdate,
    DiscoveryRun,
    InterviewStage,
    InterviewStageCreate,
    InterviewStageUpdate,
    MessageRecord,
    ModelConfig,
    PreferencesConfig,
    PursuitCreate,
    PursuitDetail,
    PursuitMessage,
    PursuitReference,
    PursuitReferenceCreate,
    PursuitReferenceUpdate,
    PursuitStudyTopic,
    PursuitStudyTopicCreate,
    PursuitStudyTopicUpdate,
    PursuitSummary,
    PursuitUpdate,
    SessionDetail,
    SessionSummary,
    SessionUpdate,
    WatchlistCompany,
)
from backend.prompt_builder import parse_instructions_file


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _extract_usage_cost(usage: dict[str, Any]) -> float:
    raw = usage.get("cost")
    if isinstance(raw, (int, float)):
        return float(raw)
    details = usage.get("cost_details")
    if isinstance(details, dict):
        upstream = details.get("upstream_inference_cost")
        if isinstance(upstream, (int, float)):
            tool_cost = details.get("server_tool_cost")
            return float(upstream) + (float(tool_cost) if isinstance(tool_cost, (int, float)) else 0.0)
        in_c = details.get("upstream_inference_input_cost")
        out_c = details.get("upstream_inference_output_cost")
        tool_c = details.get("server_tool_cost")
        total = 0.0
        if isinstance(in_c, (int, float)):
            total += float(in_c)
        if isinstance(out_c, (int, float)):
            total += float(out_c)
        if isinstance(tool_c, (int, float)):
            total += float(tool_c)
        return total
    return 0.0


class Database:
    def __init__(self, db_path: Path | None = None, profile_name: str | None = None) -> None:
        self.profile_name = profile_name if profile_name is not None else get_active_profile_name()
        self.db_path = db_path or get_db_path(self.profile_name)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()
        self._seed_defaults()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS context_docs (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    content TEXT NOT NULL DEFAULT '',
                    enabled_by_default INTEGER NOT NULL DEFAULT 1,
                    source_path TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    company TEXT,
                    role_title TEXT,
                    verdict TEXT,
                    fit_score REAL,
                    status TEXT NOT NULL DEFAULT 'New',
                    model TEXT NOT NULL,
                    enable_web_search INTEGER NOT NULL DEFAULT 1,
                    enable_web_fetch INTEGER NOT NULL DEFAULT 1,
                    active_doc_ids TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    citations_json TEXT NOT NULL DEFAULT '[]',
                    model TEXT,
                    usage_json TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_messages_session_created
                    ON messages(session_id, created_at);
                CREATE INDEX IF NOT EXISTS idx_sessions_updated
                    ON sessions(updated_at DESC);

                CREATE TABLE IF NOT EXISTS discovered_jobs (
                    id TEXT PRIMARY KEY,
                    dedupe_key TEXT NOT NULL UNIQUE,
                    source_type TEXT NOT NULL DEFAULT 'web',
                    board_slug TEXT,
                    external_id TEXT,
                    company TEXT NOT NULL,
                    title TEXT NOT NULL,
                    location TEXT NOT NULL DEFAULT '',
                    remote_policy TEXT NOT NULL DEFAULT '',
                    salary TEXT NOT NULL DEFAULT '',
                    url TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    quick_score REAL,
                    one_line_summary TEXT NOT NULL DEFAULT '',
                    flags_json TEXT NOT NULL DEFAULT '[]',
                    matched_query TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'new',
                    triage_session_id TEXT,
                    screening_cost REAL NOT NULL DEFAULT 0.0,
                    screening_tokens INTEGER NOT NULL DEFAULT 0,
                    first_seen_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_discovered_jobs_status_score
                    ON discovered_jobs(status, quick_score DESC, first_seen_at DESC);

                CREATE TABLE IF NOT EXISTS discovery_runs (
                    id TEXT PRIMARY KEY,
                    trigger TEXT NOT NULL DEFAULT 'manual',
                    status TEXT NOT NULL DEFAULT 'running',
                    queries_run INTEGER NOT NULL DEFAULT 0,
                    candidates_found INTEGER NOT NULL DEFAULT 0,
                    new_jobs_added INTEGER NOT NULL DEFAULT 0,
                    jobs_screened INTEGER NOT NULL DEFAULT 0,
                    total_cost REAL NOT NULL DEFAULT 0.0,
                    total_tokens INTEGER NOT NULL DEFAULT 0,
                    error_message TEXT,
                    started_at TEXT NOT NULL,
                    finished_at TEXT
                );

                CREATE TABLE IF NOT EXISTS watchlist_companies (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    ats_type TEXT NOT NULL,
                    board_slug TEXT NOT NULL,
                    careers_url TEXT NOT NULL,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    UNIQUE(ats_type, board_slug)
                );

                CREATE TABLE IF NOT EXISTS pursuits (
                    id TEXT PRIMARY KEY,
                    company TEXT NOT NULL,
                    role_title TEXT NOT NULL,
                    job_url TEXT NOT NULL DEFAULT '',
                    location TEXT NOT NULL DEFAULT '',
                    stage TEXT NOT NULL DEFAULT 'Preparing',
                    fit_score REAL,
                    triage_session_id TEXT,
                    discovered_job_id TEXT,
                    compensation_notes TEXT NOT NULL DEFAULT '',
                    contacts_notes TEXT NOT NULL DEFAULT '',
                    job_description TEXT NOT NULL DEFAULT '',
                    triage_summary TEXT NOT NULL DEFAULT '',
                    positioning_md TEXT NOT NULL DEFAULT '',
                    cv_review_md TEXT NOT NULL DEFAULT '',
                    tailored_cv_md TEXT NOT NULL DEFAULT '',
                    cover_letter_md TEXT NOT NULL DEFAULT '',
                    model TEXT NOT NULL,
                    enable_web_search INTEGER NOT NULL DEFAULT 1,
                    enable_web_fetch INTEGER NOT NULL DEFAULT 1,
                    active_doc_ids TEXT NOT NULL DEFAULT '[]',
                    total_input_tokens INTEGER NOT NULL DEFAULT 0,
                    total_output_tokens INTEGER NOT NULL DEFAULT 0,
                    total_cost REAL NOT NULL DEFAULT 0.0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_pursuits_updated
                    ON pursuits(updated_at DESC);

                CREATE TABLE IF NOT EXISTS interview_stages (
                    id TEXT PRIMARY KEY,
                    pursuit_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    stage_type TEXT NOT NULL DEFAULT 'other',
                    position INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'upcoming',
                    scheduled_at TEXT NOT NULL DEFAULT '',
                    interviewer_info TEXT NOT NULL DEFAULT '',
                    prep_notes_md TEXT NOT NULL DEFAULT '',
                    debrief_notes_md TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (pursuit_id) REFERENCES pursuits(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_interview_stages_pursuit
                    ON interview_stages(pursuit_id, position ASC, created_at ASC);

                CREATE TABLE IF NOT EXISTS pursuit_study_topics (
                    id TEXT PRIMARY KEY,
                    pursuit_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'Technical',
                    priority TEXT NOT NULL DEFAULT 'medium',
                    confidence TEXT NOT NULL DEFAULT 'not_started',
                    why_it_matters TEXT NOT NULL DEFAULT '',
                    guide_md TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (pursuit_id) REFERENCES pursuits(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_study_topics_pursuit
                    ON pursuit_study_topics(pursuit_id, created_at ASC);

                CREATE TABLE IF NOT EXISTS pursuit_messages (
                    id TEXT PRIMARY KEY,
                    pursuit_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    citations_json TEXT NOT NULL DEFAULT '[]',
                    model TEXT,
                    usage_json TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (pursuit_id) REFERENCES pursuits(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_pursuit_messages_created
                    ON pursuit_messages(pursuit_id, created_at ASC);

                CREATE TABLE IF NOT EXISTS pursuit_references (
                    id TEXT PRIMARY KEY,
                    pursuit_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    url TEXT NOT NULL DEFAULT '',
                    content TEXT NOT NULL DEFAULT '',
                    enabled INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (pursuit_id) REFERENCES pursuits(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_pursuit_references_pursuit
                    ON pursuit_references(pursuit_id, created_at ASC);
                """
            )
            cols = {
                r["name"]
                for r in conn.execute("PRAGMA table_info(pursuits)").fetchall()
            }
            if "cover_letter_md" not in cols:
                conn.execute(
                    "ALTER TABLE pursuits ADD COLUMN cover_letter_md TEXT NOT NULL DEFAULT ''"
                )

    def _seed_defaults(self) -> None:
        with self.connect() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = 'app_settings'").fetchone()
            if row is None:
                settings = self.build_default_settings_from_files()
                now = utc_now()
                conn.execute(
                    "INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?)",
                    ("app_settings", settings.model_dump_json(), now),
                )

            doc_count = conn.execute("SELECT COUNT(*) FROM context_docs").fetchone()[0]
            if doc_count == 0:
                self._seed_workspace_docs(conn)

            watchlist_count = conn.execute("SELECT COUNT(*) FROM watchlist_companies").fetchone()[0]
            if watchlist_count == 0:
                self._seed_profile_watchlist(conn)

    def _load_profile_json(self) -> dict[str, Any]:
        cfg_path = get_profile_config_path(self.profile_name)
        if cfg_path is None or not cfg_path.exists():
            return {}
        try:
            raw = json.loads(cfg_path.read_text(encoding="utf-8"))
            return raw if isinstance(raw, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}

    def build_default_settings_from_files(self) -> AppSettings:
        instructions_path = get_instructions_path(self.profile_name)
        base_instructions, cv_markdown, raw_prefs = parse_instructions_file(instructions_path)
        profile_cfg = self._load_profile_json()

        if profile_cfg:
            from backend.models import DiscoveryConfig

            prefs_data = profile_cfg.get("preferences")
            prefs = (
                PreferencesConfig.model_validate(prefs_data)
                if isinstance(prefs_data, dict)
                else PreferencesConfig()
            )
            model_data = profile_cfg.get("model_config_settings")
            model_cfg = (
                ModelConfig.model_validate(model_data)
                if isinstance(model_data, dict)
                else ModelConfig(default_model=DEFAULT_MODEL)
            )
            discovery_data = profile_cfg.get("discovery")
            discovery_cfg = (
                DiscoveryConfig.model_validate(discovery_data)
                if isinstance(discovery_data, dict)
                else DiscoveryConfig()
            )
            return AppSettings(
                profile_label=str(profile_cfg.get("profile_label") or ""),
                candidate_domain=str(profile_cfg.get("candidate_domain") or ""),
                base_instructions=base_instructions,
                cv_markdown=cv_markdown,
                preferences=prefs,
                model_config_settings=model_cfg,
                discovery=discovery_cfg,
            )

        prefs = PreferencesConfig()
        if raw_prefs:
            prefs.salary_notes = (
                "Think I am undervalued for market conditions, so looking for a big bump from current salary."
            )
            if "90k" in raw_prefs.lower():
                prefs.current_salary = "£90,000"
            if "avoid on-site only" in raw_prefs.lower():
                prefs.work_mode = "avoid_onsite_only"
        return AppSettings(
            base_instructions=base_instructions,
            cv_markdown=cv_markdown,
            preferences=prefs,
            model_config_settings=ModelConfig(default_model=DEFAULT_MODEL),
        )

    def _seed_workspace_docs(self, conn: sqlite3.Connection) -> None:
        if self.profile_name:
            docs_dir = get_profile_context_docs_dir(self.profile_name)
            if docs_dir is None:
                return
            for md_path in sorted(docs_dir.glob("*.md")):
                content = md_path.read_text(encoding="utf-8").strip()
                if not content:
                    continue
                now = utc_now()
                title = md_path.stem.replace("_", " ").replace("-", " ").strip().title()
                first_line = content.splitlines()[0].strip()
                if first_line.startswith("#"):
                    title = first_line.lstrip("#").strip() or title
                conn.execute(
                    """
                    INSERT INTO context_docs (id, title, description, content, enabled_by_default, source_path, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        title[:200],
                        f"Seeded from {md_path.name}",
                        content,
                        1,
                        md_path.name,
                        now,
                        now,
                    ),
                )
            return

        allianz_path = PROJECT_ROOT / "ALLIANZ_CLAIMS_PROJECT.MD"
        if allianz_path.exists():
            now = utc_now()
            content = allianz_path.read_text(encoding="utf-8").strip()
            conn.execute(
                """
                INSERT INTO context_docs (id, title, description, content, enabled_by_default, source_path, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    "Allianz Claims Automation Project",
                    "Deep-dive project case study for Otera.ai / Allianz Partners travel claims automation.",
                    content,
                    1,
                    str(allianz_path.name),
                    now,
                    now,
                ),
            )

    def _seed_profile_watchlist(self, conn: sqlite3.Connection) -> None:
        profile_cfg = self._load_profile_json()
        raw_watchlist = profile_cfg.get("watchlist")
        if not isinstance(raw_watchlist, list):
            return
        from backend.ats_clients import canonicalize_url, infer_known_ats_from_url, parse_ats_url

        now = utc_now()
        for entry in raw_watchlist:
            if not isinstance(entry, dict):
                continue
            url = str(entry.get("url") or "").strip()
            if not url:
                continue
            parsed = parse_ats_url(url)
            known_company: str | None = None
            if parsed is None:
                known = infer_known_ats_from_url(url)
                if known is not None:
                    parsed, known_company = known
            if parsed is None:
                continue
            name = str(entry.get("name") or "").strip() or known_company or parsed.board_slug
            conn.execute(
                """
                INSERT OR IGNORE INTO watchlist_companies (id, name, ats_type, board_slug, careers_url, enabled, created_at)
                VALUES (?, ?, ?, ?, ?, 1, ?)
                """,
                (
                    str(uuid.uuid4()),
                    name,
                    parsed.ats_type,
                    parsed.board_slug,
                    canonicalize_url(url),
                    now,
                ),
            )

    # ---------- Settings ----------

    def get_settings(self) -> AppSettings:
        with self.connect() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = 'app_settings'").fetchone()
            if row is None:
                return self.build_default_settings_from_files()
            return AppSettings.model_validate_json(row["value"])

    def save_settings(self, settings: AppSettings) -> AppSettings:
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                ("app_settings", settings.model_dump_json(), now),
            )
        return settings

    def reset_prompt_from_instructions(self) -> AppSettings:
        current = self.get_settings()
        defaults = self.build_default_settings_from_files()
        current.base_instructions = defaults.base_instructions
        current.cv_markdown = defaults.cv_markdown
        return self.save_settings(current)

    # ---------- Context Docs ----------

    def list_context_docs(self) -> list[ContextDoc]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM context_docs ORDER BY created_at ASC").fetchall()
            return [self._row_to_context_doc(r) for r in rows]

    def get_context_docs_by_ids(self, doc_ids: list[str]) -> list[ContextDoc]:
        if not doc_ids:
            return []
        placeholders = ",".join("?" for _ in doc_ids)
        with self.connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM context_docs WHERE id IN ({placeholders}) ORDER BY created_at ASC",
                doc_ids,
            ).fetchall()
            return [self._row_to_context_doc(r) for r in rows]

    def create_context_doc(self, payload: ContextDocCreate) -> ContextDoc:
        now = utc_now()
        doc_id = str(uuid.uuid4())
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO context_docs (id, title, description, content, enabled_by_default, source_path, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc_id,
                    payload.title.strip(),
                    payload.description.strip(),
                    payload.content,
                    1 if payload.enabled_by_default else 0,
                    payload.source_path,
                    now,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM context_docs WHERE id = ?", (doc_id,)).fetchone()
            return self._row_to_context_doc(row)

    def update_context_doc(self, doc_id: str, payload: ContextDocUpdate) -> ContextDoc | None:
        with self.connect() as conn:
            existing = conn.execute("SELECT * FROM context_docs WHERE id = ?", (doc_id,)).fetchone()
            if existing is None:
                return None
            title = payload.title.strip() if payload.title is not None else existing["title"]
            description = (
                payload.description.strip()
                if payload.description is not None
                else existing["description"]
            )
            content = payload.content if payload.content is not None else existing["content"]
            enabled = (
                (1 if payload.enabled_by_default else 0)
                if payload.enabled_by_default is not None
                else existing["enabled_by_default"]
            )
            now = utc_now()
            conn.execute(
                """
                UPDATE context_docs
                SET title = ?, description = ?, content = ?, enabled_by_default = ?, updated_at = ?
                WHERE id = ?
                """,
                (title, description, content, enabled, now, doc_id),
            )
            row = conn.execute("SELECT * FROM context_docs WHERE id = ?", (doc_id,)).fetchone()
            return self._row_to_context_doc(row)

    def delete_context_doc(self, doc_id: str) -> bool:
        with self.connect() as conn:
            cur = conn.execute("DELETE FROM context_docs WHERE id = ?", (doc_id,))
            return cur.rowcount > 0

    def _row_to_context_doc(self, row: sqlite3.Row) -> ContextDoc:
        return ContextDoc(
            id=row["id"],
            title=row["title"],
            description=row["description"],
            content=row["content"],
            enabled_by_default=bool(row["enabled_by_default"]),
            source_path=row["source_path"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    # ---------- Sessions ----------

    def list_sessions(
        self,
        query: str | None = None,
        verdict: str | None = None,
        status: str | None = None,
    ) -> list[SessionSummary]:
        sql = """
            SELECT s.*, (SELECT COUNT(*) FROM messages m WHERE m.session_id = s.id) AS message_count
            FROM sessions s
            WHERE 1=1
        """
        params: list[Any] = []
        if verdict:
            sql += " AND s.verdict = ?"
            params.append(verdict)
        if status:
            sql += " AND s.status = ?"
            params.append(status)
        if query and query.strip():
            like = f"%{query.strip()}%"
            sql += """
                AND (
                    s.title LIKE ?
                    OR COALESCE(s.company, '') LIKE ?
                    OR COALESCE(s.role_title, '') LIKE ?
                    OR EXISTS (
                        SELECT 1 FROM messages m
                        WHERE m.session_id = s.id AND m.content LIKE ?
                    )
                )
            """
            params.extend([like, like, like, like])
        sql += " ORDER BY s.updated_at DESC"

        with self.connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            usage_map = self._load_session_usage_totals(conn, [r["id"] for r in rows])
            return [self._row_to_session_summary(r, usage_map.get(r["id"])) for r in rows]

    def create_session(
        self,
        title: str = "New Triage",
        model: str | None = None,
        enable_web_search: bool | None = None,
        enable_web_fetch: bool | None = None,
        active_doc_ids: list[str] | None = None,
    ) -> SessionDetail:
        settings = self.get_settings()
        m_cfg = settings.model_config_settings
        if active_doc_ids is None:
            active_doc_ids = [d.id for d in self.list_context_docs() if d.enabled_by_default]

        session_id = str(uuid.uuid4())
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO sessions (
                    id, title, status, model, enable_web_search, enable_web_fetch,
                    active_doc_ids, created_at, updated_at
                ) VALUES (?, ?, 'New', ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    title,
                    model or m_cfg.default_model,
                    1 if (m_cfg.enable_web_search if enable_web_search is None else enable_web_search) else 0,
                    1 if (m_cfg.enable_web_fetch if enable_web_fetch is None else enable_web_fetch) else 0,
                    json.dumps(active_doc_ids),
                    now,
                    now,
                ),
            )
        detail = self.get_session(session_id)
        assert detail is not None
        return detail

    def get_session(self, session_id: str) -> SessionDetail | None:
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT s.*, (SELECT COUNT(*) FROM messages m WHERE m.session_id = s.id) AS message_count
                FROM sessions s WHERE s.id = ?
                """,
                (session_id,),
            ).fetchone()
            if row is None:
                return None
            msg_rows = conn.execute(
                "SELECT * FROM messages WHERE session_id = ? ORDER BY created_at ASC, rowid ASC",
                (session_id,),
            ).fetchall()
            usage_map = self._load_session_usage_totals(conn, [session_id])
            summary = self._row_to_session_summary(row, usage_map.get(session_id))
            messages = [self._row_to_message(m) for m in msg_rows]
            return SessionDetail(**summary.model_dump(), messages=messages)



    def update_session(self, session_id: str, payload: SessionUpdate) -> SessionSummary | None:
        with self.connect() as conn:
            existing = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
            if existing is None:
                return None
            updates = payload.model_dump(exclude_unset=True)
            fields: list[str] = []
            params: list[Any] = []

            for col in ("title", "company", "role_title", "verdict", "fit_score", "status", "model"):
                if col in updates:
                    fields.append(f"{col} = ?")
                    params.append(updates[col])

            if "enable_web_search" in updates and updates["enable_web_search"] is not None:
                fields.append("enable_web_search = ?")
                params.append(1 if updates["enable_web_search"] else 0)
            if "enable_web_fetch" in updates and updates["enable_web_fetch"] is not None:
                fields.append("enable_web_fetch = ?")
                params.append(1 if updates["enable_web_fetch"] else 0)
            if "active_doc_ids" in updates and updates["active_doc_ids"] is not None:
                fields.append("active_doc_ids = ?")
                params.append(json.dumps(updates["active_doc_ids"]))

            fields.append("updated_at = ?")
            params.append(utc_now())
            params.append(session_id)

            conn.execute(f"UPDATE sessions SET {', '.join(fields)} WHERE id = ?", params)
            row = conn.execute(
                """
                SELECT s.*, (SELECT COUNT(*) FROM messages m WHERE m.session_id = s.id) AS message_count
                FROM sessions s WHERE s.id = ?
                """,
                (session_id,),
            ).fetchone()
            usage_map = self._load_session_usage_totals(conn, [session_id])
            return self._row_to_session_summary(row, usage_map.get(session_id))

    def delete_session(self, session_id: str) -> bool:
        with self.connect() as conn:
            cur = conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
            return cur.rowcount > 0

    def add_message(
        self,
        session_id: str,
        role: str,
        content: str,
        citations: list[Citation] | None = None,
        model: str | None = None,
        usage: dict[str, Any] | None = None,
    ) -> MessageRecord:
        msg_id = str(uuid.uuid4())
        now = utc_now()
        citations_json = json.dumps([c.model_dump() for c in (citations or [])])
        usage_json = json.dumps(usage) if usage is not None else None
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO messages (id, session_id, role, content, citations_json, model, usage_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (msg_id, session_id, role, content, citations_json, model, usage_json, now),
            )
            conn.execute(
                "UPDATE sessions SET updated_at = ? WHERE id = ?",
                (now, session_id),
            )
            row = conn.execute("SELECT * FROM messages WHERE id = ?", (msg_id,)).fetchone()
            return self._row_to_message(row)

    def _load_session_usage_totals(
        self,
        conn: sqlite3.Connection,
        session_ids: list[str],
    ) -> dict[str, dict[str, Any]]:
        if not session_ids:
            return {}
        placeholders = ",".join("?" for _ in session_ids)
        rows = conn.execute(
            f"SELECT session_id, usage_json FROM messages WHERE session_id IN ({placeholders}) AND usage_json IS NOT NULL",
            session_ids,
        ).fetchall()
        totals: dict[str, dict[str, Any]] = {}
        for row in rows:
            sid = row["session_id"]
            try:
                usage = json.loads(row["usage_json"])
            except json.JSONDecodeError:
                continue
            if not isinstance(usage, dict):
                continue
            acc = totals.setdefault(
                sid,
                {"input_tokens": 0, "output_tokens": 0, "reasoning_tokens": 0, "cost": 0.0},
            )
            in_tok = usage.get("input_tokens") or usage.get("prompt_tokens") or 0
            out_tok = usage.get("output_tokens") or usage.get("completion_tokens") or 0
            out_details = usage.get("output_tokens_details") or usage.get("completion_tokens_details") or {}
            reas_tok = out_details.get("reasoning_tokens") or 0 if isinstance(out_details, dict) else 0
            cost = _extract_usage_cost(usage)
            if isinstance(in_tok, (int, float)):
                acc["input_tokens"] += int(in_tok)
            if isinstance(out_tok, (int, float)):
                acc["output_tokens"] += int(out_tok)
            if isinstance(reas_tok, (int, float)):
                acc["reasoning_tokens"] += int(reas_tok)
            acc["cost"] += cost
        return totals

    def _row_to_session_summary(
        self,
        row: sqlite3.Row,
        usage_totals: dict[str, Any] | None = None,
    ) -> SessionSummary:
        try:
            doc_ids = json.loads(row["active_doc_ids"]) if row["active_doc_ids"] else []
        except json.JSONDecodeError:
            doc_ids = []
        totals = usage_totals or {}
        return SessionSummary(
            id=row["id"],
            title=row["title"],
            company=row["company"],
            role_title=row["role_title"],
            verdict=row["verdict"],
            fit_score=row["fit_score"],
            status=row["status"],
            model=row["model"],
            enable_web_search=bool(row["enable_web_search"]),
            enable_web_fetch=bool(row["enable_web_fetch"]),
            active_doc_ids=doc_ids,
            message_count=row["message_count"] if "message_count" in row.keys() else 0,
            total_input_tokens=int(totals.get("input_tokens", 0)),
            total_output_tokens=int(totals.get("output_tokens", 0)),
            total_reasoning_tokens=int(totals.get("reasoning_tokens", 0)),
            total_cost=round(float(totals.get("cost", 0.0)), 6),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def _row_to_message(self, row: sqlite3.Row) -> MessageRecord:
        citations_raw = json.loads(row["citations_json"]) if row["citations_json"] else []
        citations = [Citation.model_validate(c) for c in citations_raw]
        usage = json.loads(row["usage_json"]) if row["usage_json"] else None
        return MessageRecord(
            id=row["id"],
            session_id=row["session_id"],
            role=row["role"],
            content=row["content"],
            citations=citations,
            model=row["model"],
            usage=usage,
            created_at=row["created_at"],
        )

    # ---------- Discovered Jobs ----------

    def get_existing_dedupe_keys(self) -> set[str]:
        with self.connect() as conn:
            rows = conn.execute("SELECT dedupe_key, url FROM discovered_jobs").fetchall()
            keys: set[str] = set()
            for r in rows:
                keys.add(r["dedupe_key"])
                keys.add(r["url"])
            return keys

    def touch_discovered_job(self, dedupe_key: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE discovered_jobs SET last_seen_at = ? WHERE dedupe_key = ?",
                (utc_now(), dedupe_key),
            )

    def insert_discovered_job(
        self,
        *,
        dedupe_key: str,
        source_type: str,
        board_slug: str | None,
        external_id: str | None,
        company: str,
        title: str,
        location: str,
        remote_policy: str,
        salary: str,
        url: str,
        description: str,
        quick_score: float | None,
        one_line_summary: str,
        flags: list[str],
        matched_query: str,
        screening_cost: float,
        screening_tokens: int,
    ) -> DiscoveredJob:
        job_id = str(uuid.uuid4())
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO discovered_jobs (
                    id, dedupe_key, source_type, board_slug, external_id,
                    company, title, location, remote_policy, salary, url, description,
                    quick_score, one_line_summary, flags_json, matched_query, status,
                    screening_cost, screening_tokens, first_seen_at, last_seen_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'new', ?, ?, ?, ?)
                """,
                (
                    job_id,
                    dedupe_key,
                    source_type,
                    board_slug,
                    external_id,
                    company,
                    title,
                    location,
                    remote_policy,
                    salary,
                    url,
                    description,
                    quick_score,
                    one_line_summary,
                    json.dumps(flags),
                    matched_query,
                    round(float(screening_cost), 6),
                    int(screening_tokens),
                    now,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM discovered_jobs WHERE id = ?", (job_id,)).fetchone()
            return self._row_to_discovered_job(row)

    def list_discovered_jobs(
        self,
        status: str | None = None,
        min_score: float | None = None,
        query: str | None = None,
        title: str | None = None,
    ) -> list[DiscoveredJob]:
        sql = "SELECT * FROM discovered_jobs WHERE 1=1"
        params: list[Any] = []
        if status and status != "all":
            sql += " AND status = ?"
            params.append(status)
        elif not status:
            sql += " AND status != 'dismissed'"
        if min_score is not None:
            sql += " AND COALESCE(quick_score, 0) >= ?"
            params.append(min_score)
        if title and title.strip():
            sql += " AND title LIKE ?"
            params.append(f"%{title.strip()}%")
        if query and query.strip():
            like = f"%{query.strip()}%"
            sql += " AND (company LIKE ? OR title LIKE ? OR location LIKE ? OR one_line_summary LIKE ?)"
            params.extend([like, like, like, like])
        sql += " ORDER BY COALESCE(quick_score, -1) DESC, first_seen_at DESC"
        with self.connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [self._row_to_discovered_job(r) for r in rows]

    def get_discovered_job(self, job_id: str) -> DiscoveredJob | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM discovered_jobs WHERE id = ?", (job_id,)).fetchone()
            return self._row_to_discovered_job(row) if row else None

    def update_discovered_job(
        self,
        job_id: str,
        payload: DiscoveredJobUpdate,
    ) -> DiscoveredJob | None:
        with self.connect() as conn:
            existing = conn.execute("SELECT * FROM discovered_jobs WHERE id = ?", (job_id,)).fetchone()
            if existing is None:
                return None
            updates = payload.model_dump(exclude_unset=True)
            fields: list[str] = []
            params: list[Any] = []
            for col in ("status", "triage_session_id"):
                if col in updates:
                    fields.append(f"{col} = ?")
                    params.append(updates[col])
            if fields:
                params.append(job_id)
                conn.execute(f"UPDATE discovered_jobs SET {', '.join(fields)} WHERE id = ?", params)
            row = conn.execute("SELECT * FROM discovered_jobs WHERE id = ?", (job_id,)).fetchone()
            return self._row_to_discovered_job(row)

    def count_new_discovered_jobs(self, min_score: float = 0.0) -> int:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM discovered_jobs WHERE status = 'new' AND COALESCE(quick_score, 0) >= ?",
                (min_score,),
            ).fetchone()
            return int(row[0]) if row else 0



    def _row_to_discovered_job(self, row: sqlite3.Row) -> DiscoveredJob:
        try:
            flags = json.loads(row["flags_json"]) if row["flags_json"] else []
        except json.JSONDecodeError:
            flags = []
        return DiscoveredJob(
            id=row["id"],
            dedupe_key=row["dedupe_key"],
            source_type=row["source_type"],
            board_slug=row["board_slug"],
            external_id=row["external_id"],
            company=row["company"],
            title=row["title"],
            location=row["location"],
            remote_policy=row["remote_policy"],
            salary=row["salary"],
            url=row["url"],
            description=row["description"],
            quick_score=row["quick_score"],
            one_line_summary=row["one_line_summary"],
            flags=flags,
            matched_query=row["matched_query"],
            status=row["status"],
            triage_session_id=row["triage_session_id"],
            screening_cost=float(row["screening_cost"] or 0.0),
            screening_tokens=int(row["screening_tokens"] or 0),
            first_seen_at=row["first_seen_at"],
            last_seen_at=row["last_seen_at"],
        )

    # ---------- Discovery Runs ----------

    def create_discovery_run(self, trigger: str = "manual") -> DiscoveryRun:
        run_id = str(uuid.uuid4())
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO discovery_runs (id, trigger, status, started_at) VALUES (?, ?, 'running', ?)",
                (run_id, trigger, now),
            )
            row = conn.execute("SELECT * FROM discovery_runs WHERE id = ?", (run_id,)).fetchone()
            return self._row_to_discovery_run(row)

    def finish_discovery_run(
        self,
        run_id: str,
        *,
        status: str,
        queries_run: int,
        candidates_found: int,
        new_jobs_added: int,
        jobs_screened: int,
        total_cost: float,
        total_tokens: int,
        error_message: str | None = None,
    ) -> DiscoveryRun:
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE discovery_runs
                SET status = ?, queries_run = ?, candidates_found = ?, new_jobs_added = ?,
                    jobs_screened = ?, total_cost = ?, total_tokens = ?, error_message = ?,
                    finished_at = ?
                WHERE id = ?
                """,
                (
                    status,
                    queries_run,
                    candidates_found,
                    new_jobs_added,
                    jobs_screened,
                    round(float(total_cost), 6),
                    int(total_tokens),
                    error_message,
                    now,
                    run_id,
                ),
            )
            row = conn.execute("SELECT * FROM discovery_runs WHERE id = ?", (run_id,)).fetchone()
            return self._row_to_discovery_run(row)

    def list_discovery_runs(self, limit: int = 10) -> list[DiscoveryRun]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM discovery_runs ORDER BY started_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [self._row_to_discovery_run(r) for r in rows]

    def get_last_completed_run(self) -> DiscoveryRun | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM discovery_runs WHERE status = 'completed' ORDER BY finished_at DESC LIMIT 1"
            ).fetchone()
            return self._row_to_discovery_run(row) if row else None

    def _row_to_discovery_run(self, row: sqlite3.Row) -> DiscoveryRun:
        return DiscoveryRun(
            id=row["id"],
            trigger=row["trigger"],
            status=row["status"],
            queries_run=int(row["queries_run"]),
            candidates_found=int(row["candidates_found"]),
            new_jobs_added=int(row["new_jobs_added"]),
            jobs_screened=int(row["jobs_screened"]),
            total_cost=float(row["total_cost"] or 0.0),
            total_tokens=int(row["total_tokens"] or 0),
            error_message=row["error_message"],
            started_at=row["started_at"],
            finished_at=row["finished_at"],
        )


    # ---------- Optional Pinned Watchlist ----------

    def list_watchlist_companies(self) -> list[WatchlistCompany]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM watchlist_companies ORDER BY name ASC").fetchall()
            return [self._row_to_watchlist(r) for r in rows]

    def upsert_watchlist_company(
        self,
        *,
        name: str,
        ats_type: str,
        board_slug: str,
        careers_url: str,
    ) -> WatchlistCompany:
        now = utc_now()
        cid = str(uuid.uuid4())
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO watchlist_companies (id, name, ats_type, board_slug, careers_url, enabled, created_at)
                VALUES (?, ?, ?, ?, ?, 1, ?)
                ON CONFLICT(ats_type, board_slug) DO UPDATE SET name = excluded.name, careers_url = excluded.careers_url, enabled = 1
                """,
                (cid, name, ats_type, board_slug, careers_url, now),
            )
            row = conn.execute(
                "SELECT * FROM watchlist_companies WHERE ats_type = ? AND board_slug = ?",
                (ats_type, board_slug),
            ).fetchone()
            return self._row_to_watchlist(row)

    def delete_watchlist_company(self, company_id: str) -> bool:
        with self.connect() as conn:
            cur = conn.execute("DELETE FROM watchlist_companies WHERE id = ?", (company_id,))
            return cur.rowcount > 0

    def _row_to_watchlist(self, row: sqlite3.Row) -> WatchlistCompany:
        return WatchlistCompany(
            id=row["id"],
            name=row["name"],
            ats_type=row["ats_type"],
            board_slug=row["board_slug"],
            careers_url=row["careers_url"],
            enabled=bool(row["enabled"]),
            created_at=row["created_at"],
        )

    # ---------- Active Pursuits ----------

    def list_pursuits(
        self,
        stage: str | None = None,
        query: str | None = None,
    ) -> list[PursuitSummary]:
        sql = """
            SELECT p.*,
                (SELECT COUNT(*) FROM interview_stages s WHERE s.pursuit_id = p.id) AS stage_count,
                (SELECT COUNT(*) FROM pursuit_study_topics t WHERE t.pursuit_id = p.id) AS topic_count,
                (SELECT COUNT(*) FROM pursuit_messages m WHERE m.pursuit_id = p.id) AS message_count
            FROM pursuits p
            WHERE 1=1
        """
        params: list[Any] = []
        if stage and stage != "all":
            if stage == "active":
                sql += " AND p.stage != 'Closed'"
            else:
                sql += " AND p.stage = ?"
                params.append(stage)
        if query and query.strip():
            like = f"%{query.strip()}%"
            sql += " AND (p.company LIKE ? OR p.role_title LIKE ? OR p.location LIKE ?)"
            params.extend([like, like, like])
        sql += " ORDER BY p.updated_at DESC"
        with self.connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [self._row_to_pursuit_summary(r) for r in rows]

    def count_active_pursuits(self) -> int:
        with self.connect() as conn:
            row = conn.execute("SELECT COUNT(*) FROM pursuits WHERE stage != 'Closed'").fetchone()
            return int(row[0]) if row else 0

    def get_pursuit_by_session(self, session_id: str) -> PursuitDetail | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT id FROM pursuits WHERE triage_session_id = ? LIMIT 1",
                (session_id,),
            ).fetchone()
            if row is None:
                return None
            return self.get_pursuit(row["id"])

    def get_pursuit_by_discovered_job(self, job_id: str) -> PursuitDetail | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT id FROM pursuits WHERE discovered_job_id = ? LIMIT 1",
                (job_id,),
            ).fetchone()
            if row is None:
                return None
            return self.get_pursuit(row["id"])

    def create_pursuit(self, payload: PursuitCreate) -> PursuitDetail:
        settings = self.get_settings()
        m_cfg = settings.model_config_settings
        active_doc_ids = payload.active_doc_ids
        if active_doc_ids is None:
            active_doc_ids = [d.id for d in self.list_context_docs() if d.enabled_by_default]

        pursuit_id = str(uuid.uuid4())
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO pursuits (
                    id, company, role_title, job_url, location, stage, fit_score,
                    triage_session_id, discovered_job_id, compensation_notes, contacts_notes,
                    job_description, triage_summary, tailored_cv_md, model,
                    enable_web_search, enable_web_fetch, active_doc_ids, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pursuit_id,
                    payload.company.strip(),
                    payload.role_title.strip(),
                    payload.job_url.strip(),
                    payload.location.strip(),
                    payload.stage,
                    payload.fit_score,
                    payload.triage_session_id,
                    payload.discovered_job_id,
                    payload.compensation_notes,
                    payload.contacts_notes,
                    payload.job_description,
                    payload.triage_summary,
                    settings.cv_markdown,
                    payload.model or m_cfg.default_model,
                    1 if (m_cfg.enable_web_search if payload.enable_web_search is None else payload.enable_web_search) else 0,
                    1 if (m_cfg.enable_web_fetch if payload.enable_web_fetch is None else payload.enable_web_fetch) else 0,
                    json.dumps(active_doc_ids),
                    now,
                    now,
                ),
            )
        detail = self.get_pursuit(pursuit_id)
        assert detail is not None
        return detail

    def get_pursuit(self, pursuit_id: str) -> PursuitDetail | None:
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT p.*,
                    (SELECT COUNT(*) FROM interview_stages s WHERE s.pursuit_id = p.id) AS stage_count,
                    (SELECT COUNT(*) FROM pursuit_study_topics t WHERE t.pursuit_id = p.id) AS topic_count,
                    (SELECT COUNT(*) FROM pursuit_messages m WHERE m.pursuit_id = p.id) AS message_count
                FROM pursuits p WHERE p.id = ?
                """,
                (pursuit_id,),
            ).fetchone()
            if row is None:
                return None
            stage_rows = conn.execute(
                "SELECT * FROM interview_stages WHERE pursuit_id = ? ORDER BY position ASC, created_at ASC",
                (pursuit_id,),
            ).fetchall()
            topic_rows = conn.execute(
                "SELECT * FROM pursuit_study_topics WHERE pursuit_id = ? ORDER BY created_at ASC",
                (pursuit_id,),
            ).fetchall()
            ref_rows = conn.execute(
                "SELECT * FROM pursuit_references WHERE pursuit_id = ? ORDER BY created_at ASC",
                (pursuit_id,),
            ).fetchall()
            msg_rows = conn.execute(
                "SELECT * FROM pursuit_messages WHERE pursuit_id = ? ORDER BY created_at ASC, rowid ASC",
                (pursuit_id,),
            ).fetchall()
            summary = self._row_to_pursuit_summary(row)
            return PursuitDetail(
                **summary.model_dump(),
                compensation_notes=row["compensation_notes"],
                contacts_notes=row["contacts_notes"],
                job_description=row["job_description"],
                triage_summary=row["triage_summary"],
                positioning_md=row["positioning_md"],
                cv_review_md=row["cv_review_md"],
                tailored_cv_md=row["tailored_cv_md"],
                cover_letter_md=row["cover_letter_md"] if "cover_letter_md" in row.keys() else "",
                stages=[self._row_to_interview_stage(s) for s in stage_rows],
                study_topics=[self._row_to_study_topic(t) for t in topic_rows],
                references=[self._row_to_pursuit_reference(r) for r in ref_rows],
                messages=[self._row_to_pursuit_message(m) for m in msg_rows],
            )

    def update_pursuit(self, pursuit_id: str, payload: PursuitUpdate) -> PursuitDetail | None:
        with self.connect() as conn:
            existing = conn.execute("SELECT * FROM pursuits WHERE id = ?", (pursuit_id,)).fetchone()
            if existing is None:
                return None
            updates = payload.model_dump(exclude_unset=True)
            fields: list[str] = []
            params: list[Any] = []
            text_cols = (
                "company",
                "role_title",
                "job_url",
                "location",
                "stage",
                "fit_score",
                "compensation_notes",
                "contacts_notes",
                "job_description",
                "triage_summary",
                "positioning_md",
                "cv_review_md",
                "tailored_cv_md",
                "cover_letter_md",
                "model",
            )
            for col in text_cols:
                if col in updates:
                    fields.append(f"{col} = ?")
                    params.append(updates[col])
            if "enable_web_search" in updates and updates["enable_web_search"] is not None:
                fields.append("enable_web_search = ?")
                params.append(1 if updates["enable_web_search"] else 0)
            if "enable_web_fetch" in updates and updates["enable_web_fetch"] is not None:
                fields.append("enable_web_fetch = ?")
                params.append(1 if updates["enable_web_fetch"] else 0)
            if "active_doc_ids" in updates and updates["active_doc_ids"] is not None:
                fields.append("active_doc_ids = ?")
                params.append(json.dumps(updates["active_doc_ids"]))
            if fields:
                fields.append("updated_at = ?")
                params.append(utc_now())
                params.append(pursuit_id)
                conn.execute(f"UPDATE pursuits SET {', '.join(fields)} WHERE id = ?", params)
        return self.get_pursuit(pursuit_id)


    def record_pursuit_usage(self, pursuit_id: str, usage: dict[str, Any] | None) -> None:
        if not usage or not isinstance(usage, dict):
            return
        in_tok = usage.get("input_tokens") or usage.get("prompt_tokens") or 0
        out_tok = usage.get("output_tokens") or usage.get("completion_tokens") or 0
        cost = _extract_usage_cost(usage)
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE pursuits
                SET total_input_tokens = total_input_tokens + ?,
                    total_output_tokens = total_output_tokens + ?,
                    total_cost = ROUND(total_cost + ?, 6),
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    int(in_tok) if isinstance(in_tok, (int, float)) else 0,
                    int(out_tok) if isinstance(out_tok, (int, float)) else 0,
                    float(cost),
                    now,
                    pursuit_id,
                ),
            )

    def delete_pursuit(self, pursuit_id: str) -> bool:
        with self.connect() as conn:
            cur = conn.execute("DELETE FROM pursuits WHERE id = ?", (pursuit_id,))
            return cur.rowcount > 0

    def _row_to_pursuit_summary(self, row: sqlite3.Row) -> PursuitSummary:
        try:
            doc_ids = json.loads(row["active_doc_ids"]) if row["active_doc_ids"] else []
        except json.JSONDecodeError:
            doc_ids = []
        return PursuitSummary(
            id=row["id"],
            company=row["company"],
            role_title=row["role_title"],
            job_url=row["job_url"],
            location=row["location"],
            stage=row["stage"],
            fit_score=row["fit_score"],
            triage_session_id=row["triage_session_id"],
            discovered_job_id=row["discovered_job_id"],
            model=row["model"],
            enable_web_search=bool(row["enable_web_search"]),
            enable_web_fetch=bool(row["enable_web_fetch"]),
            active_doc_ids=doc_ids,
            stage_count=row["stage_count"] if "stage_count" in row.keys() else 0,
            topic_count=row["topic_count"] if "topic_count" in row.keys() else 0,
            message_count=row["message_count"] if "message_count" in row.keys() else 0,
            total_input_tokens=int(row["total_input_tokens"] or 0),
            total_output_tokens=int(row["total_output_tokens"] or 0),
            total_cost=round(float(row["total_cost"] or 0.0), 6),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    # ---------- Interview Stages ----------

    def create_interview_stage(
        self,
        pursuit_id: str,
        payload: InterviewStageCreate,
    ) -> InterviewStage | None:
        with self.connect() as conn:
            exists = conn.execute("SELECT id FROM pursuits WHERE id = ?", (pursuit_id,)).fetchone()
            if exists is None:
                return None
            pos = payload.position
            if pos is None:
                max_row = conn.execute(
                    "SELECT COALESCE(MAX(position), -1) FROM interview_stages WHERE pursuit_id = ?",
                    (pursuit_id,),
                ).fetchone()
                pos = int(max_row[0]) + 1
            stage_id = str(uuid.uuid4())
            now = utc_now()
            conn.execute(
                """
                INSERT INTO interview_stages (
                    id, pursuit_id, name, stage_type, position, status,
                    scheduled_at, interviewer_info, prep_notes_md, debrief_notes_md,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    stage_id,
                    pursuit_id,
                    payload.name.strip(),
                    payload.stage_type,
                    pos,
                    payload.status,
                    payload.scheduled_at,
                    payload.interviewer_info,
                    payload.prep_notes_md,
                    payload.debrief_notes_md,
                    now,
                    now,
                ),
            )
            conn.execute("UPDATE pursuits SET updated_at = ? WHERE id = ?", (now, pursuit_id))
            row = conn.execute("SELECT * FROM interview_stages WHERE id = ?", (stage_id,)).fetchone()
            return self._row_to_interview_stage(row)

    def get_interview_stage(self, pursuit_id: str, stage_id: str) -> InterviewStage | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM interview_stages WHERE id = ? AND pursuit_id = ?",
                (stage_id, pursuit_id),
            ).fetchone()
            return self._row_to_interview_stage(row) if row else None

    def update_interview_stage(
        self,
        pursuit_id: str,
        stage_id: str,
        payload: InterviewStageUpdate,
    ) -> InterviewStage | None:
        with self.connect() as conn:
            existing = conn.execute(
                "SELECT * FROM interview_stages WHERE id = ? AND pursuit_id = ?",
                (stage_id, pursuit_id),
            ).fetchone()
            if existing is None:
                return None
            updates = payload.model_dump(exclude_unset=True)
            fields: list[str] = []
            params: list[Any] = []
            for col in (
                "name",
                "stage_type",
                "position",
                "status",
                "scheduled_at",
                "interviewer_info",
                "prep_notes_md",
                "debrief_notes_md",
            ):
                if col in updates:
                    fields.append(f"{col} = ?")
                    params.append(updates[col])
            now = utc_now()
            if fields:
                fields.append("updated_at = ?")
                params.append(now)
                params.extend([stage_id, pursuit_id])
                conn.execute(
                    f"UPDATE interview_stages SET {', '.join(fields)} WHERE id = ? AND pursuit_id = ?",
                    params,
                )
                conn.execute("UPDATE pursuits SET updated_at = ? WHERE id = ?", (now, pursuit_id))
            row = conn.execute("SELECT * FROM interview_stages WHERE id = ?", (stage_id,)).fetchone()
            return self._row_to_interview_stage(row)

    def delete_interview_stage(self, pursuit_id: str, stage_id: str) -> bool:
        with self.connect() as conn:
            cur = conn.execute(
                "DELETE FROM interview_stages WHERE id = ? AND pursuit_id = ?",
                (stage_id, pursuit_id),
            )
            if cur.rowcount > 0:
                conn.execute("UPDATE pursuits SET updated_at = ? WHERE id = ?", (utc_now(), pursuit_id))
                return True
            return False

    def _row_to_interview_stage(self, row: sqlite3.Row) -> InterviewStage:
        return InterviewStage(
            id=row["id"],
            pursuit_id=row["pursuit_id"],
            name=row["name"],
            stage_type=row["stage_type"],
            position=int(row["position"]),
            status=row["status"],
            scheduled_at=row["scheduled_at"],
            interviewer_info=row["interviewer_info"],
            prep_notes_md=row["prep_notes_md"],
            debrief_notes_md=row["debrief_notes_md"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    # ---------- Pursuit Study Topics ----------

    def create_study_topic(
        self,
        pursuit_id: str,
        payload: PursuitStudyTopicCreate,
    ) -> PursuitStudyTopic | None:
        with self.connect() as conn:
            exists = conn.execute("SELECT id FROM pursuits WHERE id = ?", (pursuit_id,)).fetchone()
            if exists is None:
                return None
            topic_id = str(uuid.uuid4())
            now = utc_now()
            conn.execute(
                """
                INSERT INTO pursuit_study_topics (
                    id, pursuit_id, title, category, priority, confidence,
                    why_it_matters, guide_md, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    topic_id,
                    pursuit_id,
                    payload.title.strip(),
                    payload.category.strip() or "Technical",
                    payload.priority,
                    payload.confidence,
                    payload.why_it_matters,
                    payload.guide_md,
                    now,
                    now,
                ),
            )
            conn.execute("UPDATE pursuits SET updated_at = ? WHERE id = ?", (now, pursuit_id))
            row = conn.execute("SELECT * FROM pursuit_study_topics WHERE id = ?", (topic_id,)).fetchone()
            return self._row_to_study_topic(row)

    def get_study_topic(self, pursuit_id: str, topic_id: str) -> PursuitStudyTopic | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM pursuit_study_topics WHERE id = ? AND pursuit_id = ?",
                (topic_id, pursuit_id),
            ).fetchone()
            return self._row_to_study_topic(row) if row else None



    def update_study_topic(
        self,
        pursuit_id: str,
        topic_id: str,
        payload: PursuitStudyTopicUpdate,
    ) -> PursuitStudyTopic | None:
        with self.connect() as conn:
            existing = conn.execute(
                "SELECT * FROM pursuit_study_topics WHERE id = ? AND pursuit_id = ?",
                (topic_id, pursuit_id),
            ).fetchone()
            if existing is None:
                return None
            updates = payload.model_dump(exclude_unset=True)
            fields: list[str] = []
            params: list[Any] = []
            for col in ("title", "category", "priority", "confidence", "why_it_matters", "guide_md"):
                if col in updates:
                    fields.append(f"{col} = ?")
                    params.append(updates[col])
            now = utc_now()
            if fields:
                fields.append("updated_at = ?")
                params.append(now)
                params.extend([topic_id, pursuit_id])
                conn.execute(
                    f"UPDATE pursuit_study_topics SET {', '.join(fields)} WHERE id = ? AND pursuit_id = ?",
                    params,
                )
                conn.execute("UPDATE pursuits SET updated_at = ? WHERE id = ?", (now, pursuit_id))
            row = conn.execute("SELECT * FROM pursuit_study_topics WHERE id = ?", (topic_id,)).fetchone()
            return self._row_to_study_topic(row)

    def delete_study_topic(self, pursuit_id: str, topic_id: str) -> bool:
        with self.connect() as conn:
            cur = conn.execute(
                "DELETE FROM pursuit_study_topics WHERE id = ? AND pursuit_id = ?",
                (topic_id, pursuit_id),
            )
            if cur.rowcount > 0:
                conn.execute("UPDATE pursuits SET updated_at = ? WHERE id = ?", (utc_now(), pursuit_id))
                return True
            return False

    def _row_to_study_topic(self, row: sqlite3.Row) -> PursuitStudyTopic:
        return PursuitStudyTopic(
            id=row["id"],
            pursuit_id=row["pursuit_id"],
            title=row["title"],
            category=row["category"],
            priority=row["priority"],
            confidence=row["confidence"],
            why_it_matters=row["why_it_matters"],
            guide_md=row["guide_md"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    # ---------- Pursuit Coach Messages ----------

    def add_pursuit_message(
        self,
        pursuit_id: str,
        role: str,
        content: str,
        citations: list[Citation] | None = None,
        model: str | None = None,
        usage: dict[str, Any] | None = None,
    ) -> PursuitMessage:
        msg_id = str(uuid.uuid4())
        now = utc_now()
        citations_json = json.dumps([c.model_dump() for c in (citations or [])])
        usage_json = json.dumps(usage) if usage is not None else None
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO pursuit_messages (id, pursuit_id, role, content, citations_json, model, usage_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (msg_id, pursuit_id, role, content, citations_json, model, usage_json, now),
            )
            conn.execute("UPDATE pursuits SET updated_at = ? WHERE id = ?", (now, pursuit_id))
            row = conn.execute("SELECT * FROM pursuit_messages WHERE id = ?", (msg_id,)).fetchone()
            msg = self._row_to_pursuit_message(row)
        if usage:
            self.record_pursuit_usage(pursuit_id, usage)
        return msg

    def _row_to_pursuit_message(self, row: sqlite3.Row) -> PursuitMessage:
        citations_raw = json.loads(row["citations_json"]) if row["citations_json"] else []
        citations = [Citation.model_validate(c) for c in citations_raw]
        usage = json.loads(row["usage_json"]) if row["usage_json"] else None
        return PursuitMessage(
            id=row["id"],
            pursuit_id=row["pursuit_id"],
            role=row["role"],
            content=row["content"],
            citations=citations,
            model=row["model"],
            usage=usage,
            created_at=row["created_at"],
        )

    # ---------- Pursuit Reference Materials ----------

    def create_pursuit_reference(
        self,
        pursuit_id: str,
        payload: PursuitReferenceCreate,
    ) -> PursuitReference | None:
        with self.connect() as conn:
            exists = conn.execute("SELECT id FROM pursuits WHERE id = ?", (pursuit_id,)).fetchone()
            if exists is None:
                return None
            ref_id = str(uuid.uuid4())
            now = utc_now()
            title = payload.title.strip() or payload.url.strip() or "Reference Note"
            conn.execute(
                """
                INSERT INTO pursuit_references (
                    id, pursuit_id, title, url, content, enabled, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (ref_id, pursuit_id, title[:200], payload.url.strip(), payload.content, now, now),
            )
            conn.execute("UPDATE pursuits SET updated_at = ? WHERE id = ?", (now, pursuit_id))
            row = conn.execute("SELECT * FROM pursuit_references WHERE id = ?", (ref_id,)).fetchone()
            return self._row_to_pursuit_reference(row)

    def get_pursuit_reference(self, pursuit_id: str, ref_id: str) -> PursuitReference | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM pursuit_references WHERE id = ? AND pursuit_id = ?",
                (ref_id, pursuit_id),
            ).fetchone()
            return self._row_to_pursuit_reference(row) if row else None

    def update_pursuit_reference(
        self,
        pursuit_id: str,
        ref_id: str,
        payload: PursuitReferenceUpdate,
    ) -> PursuitReference | None:
        with self.connect() as conn:
            existing = conn.execute(
                "SELECT * FROM pursuit_references WHERE id = ? AND pursuit_id = ?",
                (ref_id, pursuit_id),
            ).fetchone()
            if existing is None:
                return None
            updates = payload.model_dump(exclude_unset=True)
            fields: list[str] = []
            params: list[Any] = []
            for col in ("title", "url", "content"):
                if col in updates and updates[col] is not None:
                    fields.append(f"{col} = ?")
                    params.append(updates[col])
            if "enabled" in updates and updates["enabled"] is not None:
                fields.append("enabled = ?")
                params.append(1 if updates["enabled"] else 0)
            now = utc_now()
            if fields:
                fields.append("updated_at = ?")
                params.append(now)
                params.extend([ref_id, pursuit_id])
                conn.execute(
                    f"UPDATE pursuit_references SET {', '.join(fields)} WHERE id = ? AND pursuit_id = ?",
                    params,
                )
                conn.execute("UPDATE pursuits SET updated_at = ? WHERE id = ?", (now, pursuit_id))
            row = conn.execute("SELECT * FROM pursuit_references WHERE id = ?", (ref_id,)).fetchone()
            return self._row_to_pursuit_reference(row)

    def delete_pursuit_reference(self, pursuit_id: str, ref_id: str) -> bool:
        with self.connect() as conn:
            cur = conn.execute(
                "DELETE FROM pursuit_references WHERE id = ? AND pursuit_id = ?",
                (ref_id, pursuit_id),
            )
            if cur.rowcount > 0:
                conn.execute("UPDATE pursuits SET updated_at = ? WHERE id = ?", (utc_now(), pursuit_id))
                return True
            return False

    def _row_to_pursuit_reference(self, row: sqlite3.Row) -> PursuitReference:
        return PursuitReference(
            id=row["id"],
            pursuit_id=row["pursuit_id"],
            title=row["title"],
            url=row["url"],
            content=row["content"],
            enabled=bool(row["enabled"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
