from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator

import httpx
from fastapi import Body, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from backend.ats_clients import (
    _pretty_company_from_slug,
    canonicalize_url,
    fetch_ats_board,
    html_to_text,
    infer_known_ats_from_url,
    parse_ats_url,
)
from backend.config import get_frontend_dist_dir, get_openrouter_api_key
from backend.db import Database
from backend.discovery import run_discovery_scan, should_run_startup_scan
from backend.models import (
    AppSettings,
    ContextDoc,
    ContextDocCreate,
    ContextDocUpdate,
    DiscoveredJob,
    DiscoveredJobUpdate,
    DiscoveryRun,
    InterviewStage,
    InterviewStageCreate,
    InterviewStageUpdate,
    PursuitChatRequest,
    PursuitCreate,
    PursuitDetail,
    PursuitGenerateRequest,
    PursuitReference,
    PursuitReferenceCreate,
    PursuitReferenceUpdate,
    PursuitStudyTopic,
    PursuitStudyTopicCreate,
    PursuitStudyTopicUpdate,
    PursuitSummary,
    PursuitUpdate,
    SendMessageRequest,
    SessionCreate,
    SessionDetail,
    SessionSummary,
    SessionUpdate,
    StartTriageRequest,
    WatchlistCompany,
    WatchlistCompanyCreate,
)
from backend.openrouter_client import fetch_available_models, stream_openrouter_response
from backend.prompt_builder import (
    build_cover_letter_task_prompt,
    build_cv_review_task_prompt,
    build_positioning_task_prompt,
    build_stage_prep_task_prompt,
    build_study_guide_task_prompt,
    build_study_topic_suggest_prompt,
    build_tailored_cv_task_prompt,
    compile_pursuit_coach_prompt,
    compile_system_prompt,
    compose_initial_triage_message,
    extract_triage_metadata,
    suggest_session_title,
)


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def create_app(
    db_path: Path | None = None,
    enable_startup_scan: bool = True,
    profile_name: str | None = None,
) -> FastAPI:
    db = Database(db_path=db_path, profile_name=profile_name)
    scan_lock = asyncio.Lock()
    startup_task: asyncio.Task[None] | None = None

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        nonlocal startup_task

        async def _background_startup_scan() -> None:
            await asyncio.sleep(2.0)
            if not should_run_startup_scan(db) or scan_lock.locked():
                return
            async with scan_lock:
                try:
                    async for _ in run_discovery_scan(db, trigger="startup"):
                        pass
                except Exception:
                    pass

        if enable_startup_scan:
            startup_task = asyncio.create_task(_background_startup_scan())
        yield
        if startup_task and not startup_task.done():
            startup_task.cancel()

    app = FastAPI(title="Role Triage", version="0.1.0", lifespan=lifespan)
    app.state.db = db
    app.state.scan_lock = scan_lock

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:8000",
            "http://127.0.0.1:8000",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        return {
            "ok": True,
            "api_key_configured": get_openrouter_api_key() is not None,
        }

    @app.get("/api/models")
    async def list_models() -> dict[str, Any]:
        models = await fetch_available_models()
        return {"models": models}

    # ---------- Settings ----------

    @app.get("/api/settings", response_model=AppSettings)
    async def get_settings() -> AppSettings:
        return db.get_settings()

    @app.put("/api/settings", response_model=AppSettings)
    async def update_settings(payload: AppSettings) -> AppSettings:
        return db.save_settings(payload)

    @app.post("/api/settings/reset-instructions", response_model=AppSettings)
    async def reset_instructions() -> AppSettings:
        return db.reset_prompt_from_instructions()

    @app.post("/api/settings/preview-prompt")
    async def preview_prompt(
        payload: dict[str, Any] | None = Body(default=None),
    ) -> dict[str, Any]:
        settings = db.get_settings()
        doc_ids = payload.get("doc_ids") if isinstance(payload, dict) else None
        if doc_ids is None:
            docs = [d for d in db.list_context_docs() if d.enabled_by_default]
        else:
            docs = db.get_context_docs_by_ids(doc_ids)
        compiled = compile_system_prompt(settings, docs)
        return {
            "compiled_prompt": compiled,
            "char_count": len(compiled),
            "approx_tokens": max(1, len(compiled) // 4),
            "included_docs": [{"id": d.id, "title": d.title} for d in docs],
        }

    # ---------- Context Docs ----------

    @app.get("/api/context-docs", response_model=list[ContextDoc])
    async def list_context_docs() -> list[ContextDoc]:
        return db.list_context_docs()

    @app.post("/api/context-docs", response_model=ContextDoc, status_code=201)
    async def create_context_doc(payload: ContextDocCreate) -> ContextDoc:
        return db.create_context_doc(payload)

    @app.put("/api/context-docs/{doc_id}", response_model=ContextDoc)
    async def update_context_doc(doc_id: str, payload: ContextDocUpdate) -> ContextDoc:
        updated = db.update_context_doc(doc_id, payload)
        if updated is None:
            raise HTTPException(status_code=404, detail="Context document not found")
        return updated

    @app.delete("/api/context-docs/{doc_id}")
    async def delete_context_doc(doc_id: str) -> dict[str, bool]:
        ok = db.delete_context_doc(doc_id)
        if not ok:
            raise HTTPException(status_code=404, detail="Context document not found")
        return {"deleted": True}

    # ---------- Sessions ----------

    @app.get("/api/sessions", response_model=list[SessionSummary])
    async def list_sessions(
        q: str | None = Query(default=None),
        verdict: str | None = Query(default=None),
        status: str | None = Query(default=None),
    ) -> list[SessionSummary]:
        return db.list_sessions(query=q, verdict=verdict, status=status)

    @app.post("/api/sessions", response_model=SessionDetail, status_code=201)
    async def create_session(payload: SessionCreate) -> SessionDetail:
        return db.create_session(
            title=payload.title or "New Triage",
            model=payload.model,
            enable_web_search=payload.enable_web_search,
            enable_web_fetch=payload.enable_web_fetch,
            active_doc_ids=payload.active_doc_ids,
        )

    @app.get("/api/sessions/{session_id}", response_model=SessionDetail)
    async def get_session(session_id: str) -> SessionDetail:
        session = db.get_session(session_id)
        if session is None:
            raise HTTPException(status_code=404, detail="Session not found")
        return session

    @app.patch("/api/sessions/{session_id}", response_model=SessionSummary)
    async def update_session(session_id: str, payload: SessionUpdate) -> SessionSummary:
        updated = db.update_session(session_id, payload)
        if updated is None:
            raise HTTPException(status_code=404, detail="Session not found")
        return updated

    @app.delete("/api/sessions/{session_id}")
    async def delete_session(session_id: str) -> dict[str, bool]:
        ok = db.delete_session(session_id)
        if not ok:
            raise HTTPException(status_code=404, detail="Session not found")
        return {"deleted": True}

    async def _run_turn_stream(
        *,
        session_id: str,
        user_content: str,
        model_override: str | None = None,
        enable_web_search: bool | None = None,
        enable_web_fetch: bool | None = None,
        reasoning_effort: str | None = None,
        active_doc_ids: list[str] | None = None,
        is_first_turn: bool = False,
    ) -> AsyncIterator[str]:
        session = db.get_session(session_id)
        if session is None:
            yield _sse("error", {"message": "Session not found"})
            return

        effective_model = model_override or session.model
        effective_ws = session.enable_web_search if enable_web_search is None else enable_web_search
        effective_wf = session.enable_web_fetch if enable_web_fetch is None else enable_web_fetch
        effective_doc_ids = session.active_doc_ids if active_doc_ids is None else active_doc_ids

        if (
            effective_model != session.model
            or effective_ws != session.enable_web_search
            or effective_wf != session.enable_web_fetch
            or effective_doc_ids != session.active_doc_ids
        ):
            db.update_session(
                session_id,
                SessionUpdate(
                    model=effective_model,
                    enable_web_search=effective_ws,
                    enable_web_fetch=effective_wf,
                    active_doc_ids=effective_doc_ids,
                ),
            )

        user_msg = db.add_message(session_id=session_id, role="user", content=user_content)
        yield _sse("user_message", user_msg.model_dump())

        updated_session = db.get_session(session_id)
        assert updated_session is not None
        settings = db.get_settings()
        active_docs = db.get_context_docs_by_ids(effective_doc_ids)
        system_prompt = compile_system_prompt(settings, active_docs)

        history = [{"role": m.role, "content": m.content} for m in updated_session.messages]

        try:
            final_content = ""
            final_citations = []
            final_usage = None
            final_model = effective_model

            async for ev in stream_openrouter_response(
                model=effective_model,
                instructions=system_prompt,
                messages=history,
                model_cfg=settings.model_config_settings,
                enable_web_search=effective_ws,
                enable_web_fetch=effective_wf,
                reasoning_effort=reasoning_effort,
            ):
                if ev["type"] == "delta":
                    yield _sse("delta", {"delta": ev["delta"]})
                elif ev["type"] == "status":
                    yield _sse("status", {"status": ev["status"]})
                elif ev["type"] == "final":
                    final_content = ev["content"]
                    final_citations = ev["citations"]
                    final_usage = ev["usage"]
                    final_model = ev["model"]

            assistant_msg = db.add_message(
                session_id=session_id,
                role="assistant",
                content=final_content,
                citations=final_citations,
                model=final_model,
                usage=final_usage,
            )

            if is_first_turn or (
                updated_session.verdict is None and updated_session.fit_score is None
            ):
                meta = extract_triage_metadata(final_content)
                new_company = meta.get("company") or updated_session.company
                new_role = meta.get("role_title") or updated_session.role_title
                patch_data: dict[str, Any] = {}
                if meta.get("company") and not updated_session.company:
                    patch_data["company"] = meta["company"]
                if meta.get("role_title") and not updated_session.role_title:
                    patch_data["role_title"] = meta["role_title"]
                if meta.get("verdict") and not updated_session.verdict:
                    patch_data["verdict"] = meta["verdict"]
                if meta.get("fit_score") is not None and updated_session.fit_score is None:
                    patch_data["fit_score"] = meta["fit_score"]
                if updated_session.title in ("New Triage", "") or is_first_turn:
                    patch_data["title"] = suggest_session_title(
                        str(new_company) if new_company else None,
                        str(new_role) if new_role else None,
                        user_content,
                    )
                if patch_data:
                    db.update_session(session_id, SessionUpdate(**patch_data))

            refreshed = db.get_session(session_id)
            yield _sse(
                "done",
                {
                    "message": assistant_msg.model_dump(),
                    "session": refreshed.model_dump() if refreshed else None,
                },
            )
        except Exception as exc:
            yield _sse("error", {"message": str(exc)})

    @app.post("/api/triage/stream")
    async def start_triage_stream(payload: StartTriageRequest) -> StreamingResponse:
        composed = compose_initial_triage_message(
            recruiter_message=payload.recruiter_message,
            job_description=payload.job_description,
            urls=payload.urls,
            extra_note=payload.extra_note,
        )
        if not composed.strip():
            raise HTTPException(
                status_code=400,
                detail="Please paste a recruiter message, job description, or URL.",
            )

        initial_title = suggest_session_title(None, None, composed)
        session = db.create_session(
            title=initial_title,
            model=payload.model,
            enable_web_search=payload.enable_web_search,
            enable_web_fetch=payload.enable_web_fetch,
            active_doc_ids=payload.active_doc_ids,
        )

        async def gen() -> AsyncIterator[str]:
            yield _sse("session", session.model_dump())
            async for chunk in _run_turn_stream(
                session_id=session.id,
                user_content=composed,
                model_override=payload.model,
                enable_web_search=payload.enable_web_search,
                enable_web_fetch=payload.enable_web_fetch,
                reasoning_effort=payload.reasoning_effort,
                active_doc_ids=payload.active_doc_ids,
                is_first_turn=True,
            ):
                yield chunk

        return StreamingResponse(
            gen(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.post("/api/sessions/{session_id}/messages/stream")
    async def send_message_stream(
        session_id: str,
        payload: SendMessageRequest,
    ) -> StreamingResponse:
        session = db.get_session(session_id)
        if session is None:
            raise HTTPException(status_code=404, detail="Session not found")

        is_first = len(session.messages) == 0

        return StreamingResponse(
            _run_turn_stream(
                session_id=session_id,
                user_content=payload.content,
                model_override=payload.model,
                enable_web_search=payload.enable_web_search,
                enable_web_fetch=payload.enable_web_fetch,
                reasoning_effort=payload.reasoning_effort,
                active_doc_ids=payload.active_doc_ids,
                is_first_turn=is_first,
            ),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    # ---------- Discovery ----------

    @app.get("/api/discover/jobs", response_model=list[DiscoveredJob])
    async def list_discovered_jobs(
        status: str | None = Query(default=None),
        min_score: float | None = Query(default=None),
        q: str | None = Query(default=None),
        title: str | None = Query(default=None),
    ) -> list[DiscoveredJob]:
        return db.list_discovered_jobs(status=status, min_score=min_score, query=q, title=title)

    @app.get("/api/discover/summary")
    async def discover_summary() -> dict[str, Any]:
        settings = db.get_settings()
        min_score = settings.discovery.min_badge_score
        runs = db.list_discovery_runs(limit=5)
        return {
            "new_high_fit_count": db.count_new_discovered_jobs(min_score=min_score),
            "new_total_count": db.count_new_discovered_jobs(min_score=0.0),
            "scanning": scan_lock.locked(),
            "last_run": runs[0].model_dump() if runs else None,
            "recent_runs": [r.model_dump() for r in runs],
        }

    @app.patch("/api/discover/jobs/{job_id}", response_model=DiscoveredJob)
    async def update_discovered_job(
        job_id: str,
        payload: DiscoveredJobUpdate,
    ) -> DiscoveredJob:
        updated = db.update_discovered_job(job_id, payload)
        if updated is None:
            raise HTTPException(status_code=404, detail="Discovered job not found")
        return updated

    @app.post("/api/discover/scan/stream")
    async def scan_discover_stream() -> StreamingResponse:
        if scan_lock.locked():
            raise HTTPException(status_code=409, detail="A discovery scan is already running.")

        async def gen() -> AsyncIterator[str]:
            async with scan_lock:
                try:
                    async for ev in run_discovery_scan(db, trigger="manual"):
                        yield _sse(ev["type"], ev)
                except Exception as exc:
                    yield _sse("run_failed", {"message": str(exc)})

        return StreamingResponse(
            gen(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.post("/api/discover/jobs/{job_id}/triage/stream")
    async def deep_triage_discovered_job(job_id: str) -> StreamingResponse:
        job = db.get_discovered_job(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Discovered job not found")

        meta_lines = [f"Company: {job.company}", f"Role: {job.title}"]
        if job.location:
            meta_lines.append(f"Location: {job.location}")
        if job.remote_policy:
            meta_lines.append(f"Workplace: {job.remote_policy}")
        if job.salary:
            meta_lines.append(f"Salary: {job.salary}")

        composed = compose_initial_triage_message(
            job_description="\n".join(meta_lines) + "\n\n" + (job.description or ""),
            urls=[job.url],
        )
        session = db.create_session(
            title=suggest_session_title(job.company, job.title, composed),
        )
        db.update_session(
            session.id,
            SessionUpdate(company=job.company, role_title=job.title),
        )
        db.update_discovered_job(
            job_id,
            DiscoveredJobUpdate(status="triaged", triage_session_id=session.id),
        )
        refreshed_session = db.get_session(session.id)
        assert refreshed_session is not None

        async def gen() -> AsyncIterator[str]:
            yield _sse("session", refreshed_session.model_dump())
            async for chunk in _run_turn_stream(
                session_id=session.id,
                user_content=composed,
                is_first_turn=True,
            ):
                yield chunk

        return StreamingResponse(
            gen(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.get("/api/discover/watchlist", response_model=list[WatchlistCompany])
    async def list_watchlist() -> list[WatchlistCompany]:
        return db.list_watchlist_companies()

    @app.post("/api/discover/watchlist", response_model=WatchlistCompany, status_code=201)
    async def add_watchlist_company(payload: WatchlistCompanyCreate) -> WatchlistCompany:
        parsed = parse_ats_url(payload.url)
        known_company: str | None = None
        if parsed is None:
            known = infer_known_ats_from_url(payload.url)
            if known is not None:
                parsed, known_company = known
        if parsed is None:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Paste an Ashby, Greenhouse, Lever, Workday (*.myworkdayjobs.com), "
                    "SmartRecruiters, or Google/DeepMind Careers URL."
                ),
            )
        name = (
            (payload.name or "").strip()
            or known_company
            or _pretty_company_from_slug(parsed.board_slug)
        )
        return db.upsert_watchlist_company(
            name=name,
            ats_type=parsed.ats_type,
            board_slug=parsed.board_slug,
            careers_url=canonicalize_url(payload.url),
        )

    @app.delete("/api/discover/watchlist/{company_id}")
    async def delete_watchlist_company(company_id: str) -> dict[str, bool]:
        ok = db.delete_watchlist_company(company_id)
        if not ok:
            raise HTTPException(status_code=404, detail="Watchlist company not found")
        return {"deleted": True}

    # ---------- Active Pursuits ----------

    def _extract_session_jd_and_summary(session: SessionDetail) -> tuple[str, str]:
        jd_parts: list[str] = []
        for m in session.messages:
            if m.role == "user":
                jd_parts.append(m.content)
                break
        assistants = [m.content for m in session.messages if m.role == "assistant"]
        summary_text = assistants[0] if assistants else ""
        return ("\n\n".join(jd_parts), summary_text)

    @app.get("/api/pursuits", response_model=list[PursuitSummary])
    async def list_pursuits(
        stage: str | None = Query(default=None),
        q: str | None = Query(default=None),
    ) -> list[PursuitSummary]:
        return db.list_pursuits(stage=stage, query=q)

    @app.get("/api/pursuits/summary")
    async def pursuits_summary() -> dict[str, int]:
        return {"active_count": db.count_active_pursuits()}

    @app.post("/api/pursuits", response_model=PursuitDetail, status_code=201)
    async def create_pursuit(payload: PursuitCreate) -> PursuitDetail:
        return db.create_pursuit(payload)

    @app.get("/api/pursuits/{pursuit_id}", response_model=PursuitDetail)
    async def get_pursuit(pursuit_id: str) -> PursuitDetail:
        pursuit = db.get_pursuit(pursuit_id)
        if pursuit is None:
            raise HTTPException(status_code=404, detail="Pursuit not found")
        return pursuit

    @app.patch("/api/pursuits/{pursuit_id}", response_model=PursuitDetail)
    async def update_pursuit(pursuit_id: str, payload: PursuitUpdate) -> PursuitDetail:
        updated = db.update_pursuit(pursuit_id, payload)
        if updated is None:
            raise HTTPException(status_code=404, detail="Pursuit not found")
        return updated

    @app.delete("/api/pursuits/{pursuit_id}")
    async def delete_pursuit(pursuit_id: str) -> dict[str, bool]:
        ok = db.delete_pursuit(pursuit_id)
        if not ok:
            raise HTTPException(status_code=404, detail="Pursuit not found")
        return {"deleted": True}

    @app.post("/api/sessions/{session_id}/promote-pursuit", response_model=PursuitDetail)
    async def promote_session_to_pursuit(session_id: str) -> PursuitDetail:
        existing = db.get_pursuit_by_session(session_id)
        if existing is not None:
            return existing
        session = db.get_session(session_id)
        if session is None:
            raise HTTPException(status_code=404, detail="Session not found")
        jd_text, triage_summary = _extract_session_jd_and_summary(session)
        url_match = None
        for line in jd_text.splitlines():
            stripped = line.strip().lstrip("- ").strip()
            if stripped.startswith("http://") or stripped.startswith("https://"):
                url_match = stripped
                break
        pursuit = db.create_pursuit(
            PursuitCreate(
                company=session.company or "Unnamed Company",
                role_title=session.role_title or session.title,
                job_url=url_match or "",
                fit_score=session.fit_score,
                job_description=jd_text,
                triage_summary=triage_summary,
                triage_session_id=session.id,
                model=session.model,
                enable_web_search=session.enable_web_search,
                enable_web_fetch=session.enable_web_fetch,
                active_doc_ids=session.active_doc_ids,
            )
        )
        return pursuit

    @app.post("/api/discover/jobs/{job_id}/promote-pursuit", response_model=PursuitDetail)
    async def promote_discovered_job_to_pursuit(job_id: str) -> PursuitDetail:
        existing = db.get_pursuit_by_discovered_job(job_id)
        if existing is not None:
            return existing
        job = db.get_discovered_job(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Discovered job not found")
        if job.triage_session_id:
            existing_by_sess = db.get_pursuit_by_session(job.triage_session_id)
            if existing_by_sess is not None:
                return existing_by_sess
        triage_summary = job.one_line_summary or ""
        if job.triage_session_id:
            sess = db.get_session(job.triage_session_id)
            if sess:
                _, sess_summary = _extract_session_jd_and_summary(sess)
                if sess_summary:
                    triage_summary = sess_summary
        pursuit = db.create_pursuit(
            PursuitCreate(
                company=job.company,
                role_title=job.title,
                job_url=job.url,
                location=job.location,
                fit_score=job.quick_score,
                compensation_notes=job.salary,
                job_description=job.description,
                triage_summary=triage_summary,
                triage_session_id=job.triage_session_id,
                discovered_job_id=job.id,
            )
        )
        return pursuit
    def _resolve_pursuit_run_opts(
        pursuit: PursuitDetail,
        req: PursuitGenerateRequest | PursuitChatRequest,
    ) -> tuple[str, bool, bool, list[str], str | None]:
        effective_model = req.model or pursuit.model
        effective_ws = pursuit.enable_web_search if req.enable_web_search is None else req.enable_web_search
        effective_wf = pursuit.enable_web_fetch if req.enable_web_fetch is None else req.enable_web_fetch
        effective_docs = pursuit.active_doc_ids if req.active_doc_ids is None else req.active_doc_ids
        if (
            effective_model != pursuit.model
            or effective_ws != pursuit.enable_web_search
            or effective_wf != pursuit.enable_web_fetch
            or effective_docs != pursuit.active_doc_ids
        ):
            db.update_pursuit(
                pursuit.id,
                PursuitUpdate(
                    model=effective_model,
                    enable_web_search=effective_ws,
                    enable_web_fetch=effective_wf,
                    active_doc_ids=effective_docs,
                ),
            )
        return (effective_model, effective_ws, effective_wf, effective_docs, req.reasoning_effort)

    async def _stream_pursuit_artifact(
        *,
        pursuit_id: str,
        system_prompt: str,
        user_prompt: str,
        model: str,
        enable_web_search: bool,
        enable_web_fetch: bool,
        reasoning_effort: str | None,
        on_complete: Any,
    ) -> AsyncIterator[str]:
        settings = db.get_settings()
        try:
            final_content = ""
            final_usage = None
            async for ev in stream_openrouter_response(
                model=model,
                instructions=system_prompt,
                messages=[{"role": "user", "content": user_prompt}],
                model_cfg=settings.model_config_settings,
                enable_web_search=enable_web_search,
                enable_web_fetch=enable_web_fetch,
                reasoning_effort=reasoning_effort,
            ):
                if ev["type"] == "delta":
                    yield _sse("delta", {"delta": ev["delta"]})
                elif ev["type"] == "status":
                    yield _sse("status", {"status": ev["status"]})
                elif ev["type"] == "final":
                    final_content = ev["content"]
                    final_usage = ev["usage"]

            on_complete(final_content)
            if final_usage:
                db.record_pursuit_usage(pursuit_id, final_usage)
            refreshed = db.get_pursuit(pursuit_id)
            yield _sse("done", {"content": final_content, "pursuit": refreshed.model_dump() if refreshed else None})
        except Exception as exc:
            yield _sse("error", {"message": str(exc)})

    @app.post("/api/pursuits/{pursuit_id}/generate/{artifact}/stream")
    async def generate_pursuit_artifact(
        pursuit_id: str,
        artifact: str,
        payload: PursuitGenerateRequest = Body(default_factory=PursuitGenerateRequest),
    ) -> StreamingResponse:
        if artifact not in ("positioning", "cv-review", "tailored-cv", "cover-letter"):
            raise HTTPException(status_code=400, detail="Unsupported artifact type")
        pursuit = db.get_pursuit(pursuit_id)
        if pursuit is None:
            raise HTTPException(status_code=404, detail="Pursuit not found")

        model, ws, wf, doc_ids, effort = _resolve_pursuit_run_opts(pursuit, payload)
        settings = db.get_settings()
        docs = db.get_context_docs_by_ids(doc_ids)

        if artifact == "positioning":
            sys_p, usr_p = build_positioning_task_prompt(settings, pursuit, docs, payload.extra_instruction)
            save_fn = lambda txt: db.update_pursuit(pursuit_id, PursuitUpdate(positioning_md=txt))
        elif artifact == "cv-review":
            sys_p, usr_p = build_cv_review_task_prompt(settings, pursuit, docs, payload.extra_instruction)
            save_fn = lambda txt: db.update_pursuit(pursuit_id, PursuitUpdate(cv_review_md=txt))
        elif artifact == "cover-letter":
            sys_p, usr_p = build_cover_letter_task_prompt(settings, pursuit, docs, payload.extra_instruction)
            save_fn = lambda txt: db.update_pursuit(pursuit_id, PursuitUpdate(cover_letter_md=txt))
        else:
            sys_p, usr_p = build_tailored_cv_task_prompt(settings, pursuit, docs, payload.extra_instruction)
            save_fn = lambda txt: db.update_pursuit(pursuit_id, PursuitUpdate(tailored_cv_md=txt))

        return StreamingResponse(
            _stream_pursuit_artifact(
                pursuit_id=pursuit_id,
                system_prompt=sys_p,
                user_prompt=usr_p,
                model=model,
                enable_web_search=ws,
                enable_web_fetch=wf,
                reasoning_effort=effort,
                on_complete=save_fn,
            ),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    # ---------- Pursuit Interview Stages ----------

    @app.post("/api/pursuits/{pursuit_id}/stages", response_model=InterviewStage, status_code=201)
    async def create_pursuit_stage(pursuit_id: str, payload: InterviewStageCreate) -> InterviewStage:
        created = db.create_interview_stage(pursuit_id, payload)
        if created is None:
            raise HTTPException(status_code=404, detail="Pursuit not found")
        return created

    @app.patch("/api/pursuits/{pursuit_id}/stages/{stage_id}", response_model=InterviewStage)
    async def update_pursuit_stage(
        pursuit_id: str,
        stage_id: str,
        payload: InterviewStageUpdate,
    ) -> InterviewStage:
        updated = db.update_interview_stage(pursuit_id, stage_id, payload)
        if updated is None:
            raise HTTPException(status_code=404, detail="Interview stage not found")
        return updated

    @app.delete("/api/pursuits/{pursuit_id}/stages/{stage_id}")
    async def delete_pursuit_stage(pursuit_id: str, stage_id: str) -> dict[str, bool]:
        ok = db.delete_interview_stage(pursuit_id, stage_id)
        if not ok:
            raise HTTPException(status_code=404, detail="Interview stage not found")
        return {"deleted": True}

    @app.post("/api/pursuits/{pursuit_id}/stages/{stage_id}/prep/stream")
    async def generate_stage_prep(
        pursuit_id: str,
        stage_id: str,
        payload: PursuitGenerateRequest = Body(default_factory=PursuitGenerateRequest),
    ) -> StreamingResponse:
        pursuit = db.get_pursuit(pursuit_id)
        if pursuit is None:
            raise HTTPException(status_code=404, detail="Pursuit not found")
        stage = db.get_interview_stage(pursuit_id, stage_id)
        if stage is None:
            raise HTTPException(status_code=404, detail="Interview stage not found")

        model, ws, wf, doc_ids, effort = _resolve_pursuit_run_opts(pursuit, payload)
        settings = db.get_settings()
        docs = db.get_context_docs_by_ids(doc_ids)
        sys_p, usr_p = build_stage_prep_task_prompt(
            settings, pursuit, stage, docs, payload.extra_instruction
        )

        return StreamingResponse(
            _stream_pursuit_artifact(
                pursuit_id=pursuit_id,
                system_prompt=sys_p,
                user_prompt=usr_p,
                model=model,
                enable_web_search=ws,
                enable_web_fetch=wf,
                reasoning_effort=effort,
                on_complete=lambda txt: db.update_interview_stage(
                    pursuit_id, stage_id, InterviewStageUpdate(prep_notes_md=txt)
                ),
            ),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    # ---------- Pursuit Reference Materials ----------

    async def _fetch_reference_url_content(url: str) -> tuple[str, str]:
        """Fetch URL text (with smart GitHub repo README resolution)."""
        clean_url = url.strip()
        if not clean_url:
            return ("", "")

        async with httpx.AsyncClient(follow_redirects=True, timeout=20.0) as client:
            gh_match = None
            import re as _re
            from urllib.parse import urlparse as _urlparse

            parsed = _urlparse(clean_url)
            if parsed.netloc.lower() in ("github.com", "www.github.com"):
                parts = [seg for seg in parsed.path.split("/") if seg]
                if len(parts) == 2:
                    owner, repo = parts[0], parts[1].removesuffix(".git")
                    for branch in ("main", "master"):
                        raw_url = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/README.md"
                        r = await client.get(raw_url)
                        if r.status_code == 200 and r.text.strip():
                            return (f"{owner}/{repo} — README", r.text.strip())
                elif len(parts) >= 5 and parts[2] == "blob":
                    owner, repo, branch = parts[0], parts[1], parts[3]
                    file_path = "/".join(parts[4:])
                    raw_url = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{file_path}"
                    r = await client.get(raw_url)
                    if r.status_code == 200 and r.text.strip():
                        return (parts[-1], r.text.strip())
                gh_match = True

            resp = await client.get(
                clean_url,
                headers={"User-Agent": "RoleTriage/1.0 (+local)"},
            )
            resp.raise_for_status()
            ctype = resp.headers.get("content-type", "").lower()
            if "text/plain" in ctype or "text/markdown" in ctype:
                return (clean_url.rsplit("/", 1)[-1] or clean_url, resp.text.strip())
            title, text = html_to_text(resp.text)
            if gh_match and not title:
                title = clean_url
            return (title, text)

    @app.post(
        "/api/pursuits/{pursuit_id}/references",
        response_model=PursuitReference,
        status_code=201,
    )
    async def create_pursuit_reference(
        pursuit_id: str,
        payload: PursuitReferenceCreate,
    ) -> PursuitReference:
        if db.get_pursuit(pursuit_id) is None:
            raise HTTPException(status_code=404, detail="Pursuit not found")

        title = payload.title.strip()
        content = payload.content
        if payload.fetch_from_url and payload.url.strip() and not content.strip():
            try:
                fetched_title, fetched_text = await _fetch_reference_url_content(payload.url)
                if not title and fetched_title:
                    title = fetched_title
                content = fetched_text
            except Exception as exc:
                raise HTTPException(
                    status_code=502,
                    detail=f"Failed to fetch URL content: {exc}",
                ) from exc

        if not title and not payload.url.strip() and not content.strip():
            raise HTTPException(
                status_code=400,
                detail="Provide a title, URL, or reference content.",
            )

        created = db.create_pursuit_reference(
            pursuit_id,
            PursuitReferenceCreate(
                title=title or payload.url.strip() or "Reference Note",
                url=payload.url.strip(),
                content=content,
            ),
        )
        assert created is not None
        return created

    @app.patch(
        "/api/pursuits/{pursuit_id}/references/{ref_id}",
        response_model=PursuitReference,
    )
    async def update_pursuit_reference(
        pursuit_id: str,
        ref_id: str,
        payload: PursuitReferenceUpdate,
    ) -> PursuitReference:
        updated = db.update_pursuit_reference(pursuit_id, ref_id, payload)
        if updated is None:
            raise HTTPException(status_code=404, detail="Reference not found")
        return updated

    @app.delete("/api/pursuits/{pursuit_id}/references/{ref_id}")
    async def delete_pursuit_reference(pursuit_id: str, ref_id: str) -> dict[str, bool]:
        ok = db.delete_pursuit_reference(pursuit_id, ref_id)
        if not ok:
            raise HTTPException(status_code=404, detail="Reference not found")
        return {"deleted": True}

    # ---------- Pursuit Study Topics ----------

    @app.post(
        "/api/pursuits/{pursuit_id}/study-topics",
        response_model=PursuitStudyTopic,
        status_code=201,
    )
    async def create_study_topic(
        pursuit_id: str,
        payload: PursuitStudyTopicCreate,
    ) -> PursuitStudyTopic:
        created = db.create_study_topic(pursuit_id, payload)
        if created is None:
            raise HTTPException(status_code=404, detail="Pursuit not found")
        return created

    @app.patch(
        "/api/pursuits/{pursuit_id}/study-topics/{topic_id}",
        response_model=PursuitStudyTopic,
    )
    async def update_study_topic(
        pursuit_id: str,
        topic_id: str,
        payload: PursuitStudyTopicUpdate,
    ) -> PursuitStudyTopic:
        updated = db.update_study_topic(pursuit_id, topic_id, payload)
        if updated is None:
            raise HTTPException(status_code=404, detail="Study topic not found")
        return updated

    @app.delete("/api/pursuits/{pursuit_id}/study-topics/{topic_id}")
    async def delete_study_topic(pursuit_id: str, topic_id: str) -> dict[str, bool]:
        ok = db.delete_study_topic(pursuit_id, topic_id)
        if not ok:
            raise HTTPException(status_code=404, detail="Study topic not found")
        return {"deleted": True}

    @app.post("/api/pursuits/{pursuit_id}/study-topics/suggest", response_model=list[PursuitStudyTopic])
    async def suggest_study_topics(
        pursuit_id: str,
        payload: PursuitGenerateRequest = Body(default_factory=PursuitGenerateRequest),
    ) -> list[PursuitStudyTopic]:
        pursuit = db.get_pursuit(pursuit_id)
        if pursuit is None:
            raise HTTPException(status_code=404, detail="Pursuit not found")
        model, _, _, doc_ids, effort = _resolve_pursuit_run_opts(pursuit, payload)
        settings = db.get_settings()
        docs = db.get_context_docs_by_ids(doc_ids)
        sys_p, usr_p = build_study_topic_suggest_prompt(settings, pursuit, docs)

        final_content = ""
        final_usage = None
        async for ev in stream_openrouter_response(
            model=model,
            instructions=sys_p,
            messages=[{"role": "user", "content": usr_p}],
            model_cfg=settings.model_config_settings,
            enable_web_search=False,
            enable_web_fetch=False,
            reasoning_effort=effort or "low",
        ):
            if ev["type"] == "final":
                final_content = ev["content"]
                final_usage = ev["usage"]

        if final_usage:
            db.record_pursuit_usage(pursuit_id, final_usage)

        raw = final_content.strip()
        if raw.startswith("```"):
            lines = [ln for ln in raw.splitlines() if not ln.strip().startswith("```")]
            raw = "\n".join(lines).strip()
        start_idx = raw.find("[")
        end_idx = raw.rfind("]")
        if start_idx == -1 or end_idx == -1:
            raise HTTPException(status_code=502, detail="Model did not return valid topic JSON")
        try:
            items = json.loads(raw[start_idx : end_idx + 1])
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=502, detail=f"Invalid topic JSON: {exc}") from exc

        existing_lower = {t.title.strip().lower() for t in pursuit.study_topics}
        created_topics: list[PursuitStudyTopic] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title") or "").strip()
            if not title or title.lower() in existing_lower:
                continue
            existing_lower.add(title.lower())
            prio = str(item.get("priority") or "medium").lower()
            if prio not in ("high", "medium", "low"):
                prio = "medium"
            topic = db.create_study_topic(
                pursuit_id,
                PursuitStudyTopicCreate(
                    title=title[:180],
                    category=str(item.get("category") or "Technical")[:60],
                    priority=prio,  # type: ignore[arg-type]
                    why_it_matters=str(item.get("why_it_matters") or ""),
                ),
            )
            if topic:
                created_topics.append(topic)
        return created_topics

    @app.post("/api/pursuits/{pursuit_id}/study-topics/{topic_id}/generate/stream")
    async def generate_study_guide(
        pursuit_id: str,
        topic_id: str,
        payload: PursuitGenerateRequest = Body(default_factory=PursuitGenerateRequest),
    ) -> StreamingResponse:
        pursuit = db.get_pursuit(pursuit_id)
        if pursuit is None:
            raise HTTPException(status_code=404, detail="Pursuit not found")
        topic = db.get_study_topic(pursuit_id, topic_id)
        if topic is None:
            raise HTTPException(status_code=404, detail="Study topic not found")

        model, ws, wf, doc_ids, effort = _resolve_pursuit_run_opts(pursuit, payload)
        settings = db.get_settings()
        docs = db.get_context_docs_by_ids(doc_ids)
        sys_p, usr_p = build_study_guide_task_prompt(
            settings, pursuit, topic, docs, payload.extra_instruction
        )

        return StreamingResponse(
            _stream_pursuit_artifact(
                pursuit_id=pursuit_id,
                system_prompt=sys_p,
                user_prompt=usr_p,
                model=model,
                enable_web_search=ws,
                enable_web_fetch=wf,
                reasoning_effort=effort,
                on_complete=lambda txt: db.update_study_topic(
                    pursuit_id, topic_id, PursuitStudyTopicUpdate(guide_md=txt)
                ),
            ),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    # ---------- Pursuit Coach Chat ----------

    @app.post("/api/pursuits/{pursuit_id}/chat/stream")
    async def pursuit_chat_stream(
        pursuit_id: str,
        payload: PursuitChatRequest,
    ) -> StreamingResponse:
        pursuit = db.get_pursuit(pursuit_id)
        if pursuit is None:
            raise HTTPException(status_code=404, detail="Pursuit not found")

        model, ws, wf, doc_ids, effort = _resolve_pursuit_run_opts(pursuit, payload)

        async def gen() -> AsyncIterator[str]:
            user_msg = db.add_pursuit_message(pursuit_id=pursuit_id, role="user", content=payload.content)
            yield _sse("user_message", user_msg.model_dump())

            refreshed_pursuit = db.get_pursuit(pursuit_id)
            assert refreshed_pursuit is not None
            settings = db.get_settings()
            docs = db.get_context_docs_by_ids(doc_ids)
            sys_prompt = compile_pursuit_coach_prompt(settings, refreshed_pursuit, docs)
            history = [{"role": m.role, "content": m.content} for m in refreshed_pursuit.messages]

            try:
                final_content = ""
                final_citations = []
                final_usage = None
                final_model = model
                async for ev in stream_openrouter_response(
                    model=model,
                    instructions=sys_prompt,
                    messages=history,
                    model_cfg=settings.model_config_settings,
                    enable_web_search=ws,
                    enable_web_fetch=wf,
                    reasoning_effort=effort,
                ):
                    if ev["type"] == "delta":
                        yield _sse("delta", {"delta": ev["delta"]})
                    elif ev["type"] == "status":
                        yield _sse("status", {"status": ev["status"]})
                    elif ev["type"] == "final":
                        final_content = ev["content"]
                        final_citations = ev["citations"]
                        final_usage = ev["usage"]
                        final_model = ev["model"]

                assistant_msg = db.add_pursuit_message(
                    pursuit_id=pursuit_id,
                    role="assistant",
                    content=final_content,
                    citations=final_citations,
                    model=final_model,
                    usage=final_usage,
                )
                updated = db.get_pursuit(pursuit_id)
                yield _sse(
                    "done",
                    {
                        "message": assistant_msg.model_dump(),
                        "pursuit": updated.model_dump() if updated else None,
                    },
                )
            except Exception as exc:
                yield _sse("error", {"message": str(exc)})

        return StreamingResponse(
            gen(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )


    dist_dir = get_frontend_dist_dir()
    if dist_dir.exists() and (dist_dir / "index.html").exists():
        assets_dir = dist_dir / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

        @app.get("/{full_path:path}")
        async def serve_spa(full_path: str) -> FileResponse:
            if full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="Not found")
            candidate = dist_dir / full_path
            if full_path and candidate.exists() and candidate.is_file():
                return FileResponse(candidate)
            return FileResponse(dist_dir / "index.html")

    return app


app = create_app()
