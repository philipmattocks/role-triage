from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.models import Citation, ModelConfig
from backend.openrouter_client import build_responses_payload
from backend.prompt_builder import extract_triage_metadata


def test_seeding_from_workspace_files(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "test.db")
    client = TestClient(app)

    settings = client.get("/api/settings").json()
    assert "job-search analyst" in settings["base_instructions"]
    assert "Philip Mattocks" in settings["cv_markdown"]
    assert settings["model_config_settings"]["default_model"] == "~google/gemini-neon-latest"
    assert settings["model_config_settings"]["search_engine"] == "native"
    assert settings["preferences"]["current_salary"] == "£90,000"
    assert settings["preferences"]["work_mode"] == "avoid_onsite_only"

    docs = client.get("/api/context-docs").json()
    assert len(docs) == 1
    assert "Allianz" in docs[0]["title"]
    assert "ELEVATE" in docs[0]["content"]


def test_preferences_update_and_prompt_compilation(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "test.db")
    client = TestClient(app)

    settings = client.get("/api/settings").json()
    settings["preferences"]["target_salary_min"] = "£120,000"
    settings["preferences"]["target_salary_ideal"] = "£140,000"
    settings["preferences"]["work_mode"] = "hybrid_or_remote"
    settings["preferences"]["max_office_days"] = 2

    assert client.put("/api/settings", json=settings).status_code == 200

    preview = client.post("/api/settings/preview-prompt").json()
    compiled = preview["compiled_prompt"]
    assert "£120,000 - £140,000" in compiled
    assert "max 2 days/week" in compiled
    assert "Allianz Claims Automation Project" in compiled
    assert "Philip Mattocks" in compiled


def test_context_docs_crud(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "test.db")
    client = TestClient(app)

    created = client.post(
        "/api/context-docs",
        json={
            "title": "Syndicated Loans POC",
            "description": "Complex document parsing for syndicated loans",
            "content": "Reduced processing from 2 hours to minutes.",
            "enabled_by_default": False,
        },
    )
    assert created.status_code == 201
    doc_id = created.json()["id"]

    updated = client.put(
        f"/api/context-docs/{doc_id}",
        json={"enabled_by_default": True, "title": "Syndicated Loans Case Study"},
    )
    assert updated.status_code == 200
    assert updated.json()["title"] == "Syndicated Loans Case Study"
    assert updated.json()["enabled_by_default"] is True
    assert client.delete(f"/api/context-docs/{doc_id}").status_code == 200


def test_extract_triage_metadata() -> None:
    sample = """
## 1. ROLE SUMMARY
- **Title**: Staff Forward Deployed AI Engineer
- **Company**: Acme AI Labs
- **Location**: London (Hybrid 2 days)

## 5. CV MATCH
- **Fit score**: 8.5/10 — Strong match on agentic document workflows.

## 6. VERDICT & NEXT STEP
**Verdict: Pursue**
"""
    meta = extract_triage_metadata(sample)
    assert meta["role_title"] == "Staff Forward Deployed AI Engineer"
    assert meta["company"] == "Acme AI Labs"
    assert meta["fit_score"] == 8.5
    assert meta["verdict"] == "Pursue"


def test_openrouter_payload_builder() -> None:
    cfg = ModelConfig()
    payload = build_responses_payload(
        model="~google/gemini-neon-latest",
        instructions="system prompt",
        messages=[{"role": "user", "content": "hello"}],
        model_cfg=cfg,
        enable_web_search=True,
        enable_web_fetch=True,
    )
    assert payload["model"] == "~google/gemini-neon-latest"
    assert payload["stream"] is True
    assert payload["reasoning"] == {"effort": "medium"}
    tool_types = [t["type"] for t in payload["tools"]]
    assert "openrouter:web_search" in tool_types
    assert "openrouter:web_fetch" in tool_types
    ws_tool = next(t for t in payload["tools"] if t["type"] == "openrouter:web_search")
    assert ws_tool["parameters"]["engine"] == "native"
    assert ws_tool["parameters"]["user_location"]["city"] == "London"


def test_triage_stream_and_followup_persistence(tmp_path: Path, monkeypatch) -> None:
    sample_report = """
## 1. ROLE SUMMARY
- **Title**: Lead Applied AI Engineer
- **Company**: Northstar InsurTech

## 5. CV MATCH
- **Fit score**: 9/10

## 6. VERDICT & NEXT STEP
**Verdict**: Pursue
"""

    async def fake_stream(**kwargs):
        yield {"type": "status", "status": "Searching the web..."}
        yield {"type": "delta", "delta": sample_report[:40]}
        yield {"type": "delta", "delta": sample_report[40:]}
        yield {
            "type": "final",
            "content": sample_report,
            "citations": [Citation(title="Northstar Careers", url="https://northstar.example/jobs")],
            "usage": {"input_tokens": 500, "output_tokens": 200, "cost": 0.0042},
            "model": "google/gemini-4-neon",
        }

    monkeypatch.setattr("backend.app.stream_openrouter_response", fake_stream)

    app = create_app(db_path=tmp_path / "test.db")
    client = TestClient(app)

    resp = client.post(
        "/api/triage/stream",
        json={
            "recruiter_message": "Hi Philip, we have a Lead Applied AI Engineer role in London...",
            "job_description": "",
            "urls": [],
            "extra_note": "",
        },
    )
    assert resp.status_code == 200
    assert "event: session" in resp.text
    assert "event: done" in resp.text

    sessions = client.get("/api/sessions").json()
    assert len(sessions) == 1
    sess = sessions[0]
    assert sess["company"] == "Northstar InsurTech"
    assert sess["role_title"] == "Lead Applied AI Engineer"
    assert sess["verdict"] == "Pursue"
    assert sess["fit_score"] == 9.0
    assert sess["title"] == "Northstar InsurTech — Lead Applied AI Engineer"

    followup = client.post(
        f"/api/sessions/{sess['id']}/messages/stream",
        json={"content": "They replied offering £135k. Should I take the call?"},
    )
    assert followup.status_code == 200

    detail = client.get(f"/api/sessions/{sess['id']}").json()
    assert len(detail["messages"]) == 4
    assert detail["messages"][1]["citations"][0]["url"] == "https://northstar.example/jobs"
    assert detail["messages"][2]["role"] == "user"
    assert detail["messages"][3]["role"] == "assistant"
    assert detail["total_input_tokens"] == 1000
    assert detail["total_output_tokens"] == 400
    assert abs(detail["total_cost"] - 0.0084) < 1e-6

    refreshed_list = client.get("/api/sessions").json()
    assert refreshed_list[0]["total_input_tokens"] == 1000
    assert refreshed_list[0]["total_output_tokens"] == 400
    assert abs(refreshed_list[0]["total_cost"] - 0.0084) < 1e-6


def test_serves_built_spa_index(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "test.db")
    client = TestClient(app)

    root = client.get("/")
    assert root.status_code == 200
    assert "<title>Role Triage</title>" in root.text
    assert "/favicon.ico" in root.text

    favicon = client.get("/favicon.ico")
    assert favicon.status_code == 200
    assert len(favicon.content) > 0

    health = client.get("/api/health").json()
    assert health["ok"] is True


def test_extract_company_with_colon_inside_bold() -> None:
    sample = """
## 1. ROLE SUMMARY
* **Title:** Forward-Deployed Engineer
* **Seniority:** Unspecified

## 2. COMPANY IDENTIFICATION
* **Company:** **Zenithon** (legal entity: **Zenithon AI, Inc.**) — explicitly named in the posting.

## 5. CV MATCH
* **Fit score:** 7/10

## 6. VERDICT & NEXT STEP
* **Verdict:** **Pursue**
"""
    meta = extract_triage_metadata(sample)
    assert meta["role_title"] == "Forward-Deployed Engineer"
    assert meta["company"] == "Zenithon"
    assert meta["fit_score"] == 7.0
    assert meta["verdict"] == "Pursue"



def test_ats_url_parsing() -> None:
    from backend.ats_clients import parse_ats_url

    ashby = parse_ats_url("https://jobs.ashbyhq.com/zenithon/abc-123-def")
    assert ashby is not None
    assert ashby.ats_type == "ashby"
    assert ashby.board_slug == "zenithon"
    assert ashby.job_id == "abc-123-def"

    gh = parse_ats_url("https://boards.greenhouse.io/wayve/jobs/4421900")
    assert gh is not None
    assert gh.ats_type == "greenhouse"
    assert gh.board_slug == "wayve"
    assert gh.job_id == "4421900"

    lever = parse_ats_url("https://jobs.lever.co/synthesia/99a-bbb")
    assert lever is not None
    assert lever.ats_type == "lever"
    assert lever.board_slug == "synthesia"
    assert lever.job_id == "99a-bbb"

    assert parse_ats_url("https://example.com/careers/fde") is None


def test_discovery_scan_dedupe_and_promote_to_triage(tmp_path: Path, monkeypatch) -> None:
    from backend.ats_clients import HydratedJob

    monkeypatch.setattr("backend.discovery.get_openrouter_api_key", lambda: "sk-or-test")

    async def fake_search(client, *, query, allowed_domains=None, **kwargs):
        if allowed_domains:
            return (
                [
                    {
                        "url": "https://jobs.ashbyhq.com/acme-ai/job-1",
                        "company": "Acme AI",
                        "title": "Forward Deployed Engineer",
                        "location": "London",
                    },
                    {
                        "url": "https://jobs.ashbyhq.com/acme-ai/job-intern",
                        "company": "Acme AI",
                        "title": "Forward Deployed Intern",
                        "location": "London",
                    },
                ],
                0.007,
                250,
            )
        return ([], 0.007, 100)

    async def fake_fetch_board(client, ats_type, board_slug, company_name=None):
        return [
            HydratedJob(
                dedupe_key="ashby:acme-ai:job-1",
                source_type="ashby",
                board_slug="acme-ai",
                external_id="job-1",
                company="Acme AI",
                title="Forward Deployed Engineer",
                location="London, UK",
                remote_policy="Hybrid",
                salary="£125,000 - £145,000",
                url="https://jobs.ashbyhq.com/acme-ai/job-1",
                description="Build production LLM agents with enterprise customers in London.",
            ),
            HydratedJob(
                dedupe_key="ashby:acme-ai:job-intern",
                source_type="ashby",
                board_slug="acme-ai",
                external_id="job-intern",
                company="Acme AI",
                title="Forward Deployed Intern",
                location="London, UK",
                remote_policy="Hybrid",
                salary="",
                url="https://jobs.ashbyhq.com/acme-ai/job-intern",
                description="Summer internship in London.",
            ),
        ]

    async def fake_screen(client, *, job, **kwargs):
        return (
            {
                "quick_score": 8.5,
                "one_line_summary": "Strong London hybrid FDE role matching production LLM background.",
                "flags": ["Strong FDE+LLM fit", "Salary above target"],
                "salary": job.salary,
                "remote_policy": job.remote_policy,
                "company": job.company,
                "title": job.title,
                "location": job.location,
            },
            0.0006,
            600,
        )

    async def fake_triage_stream(**kwargs):
        report = "## 1. ROLE SUMMARY\n* **Company:** Acme AI\n* **Title:** Forward Deployed Engineer\n## 5. CV MATCH\n* **Fit score:** 8.5/10\n## 6. VERDICT\n**Verdict:** Pursue"
        yield {"type": "delta", "delta": report}
        yield {
            "type": "final",
            "content": report,
            "citations": [],
            "usage": {"input_tokens": 800, "output_tokens": 300, "cost": 0.006},
            "model": "google/gemini-4-neon",
        }

    monkeypatch.setattr("backend.discovery.search_job_candidates", fake_search)
    monkeypatch.setattr("backend.discovery.fetch_ats_board", fake_fetch_board)
    monkeypatch.setattr("backend.discovery.screen_job_with_llm", fake_screen)
    monkeypatch.setattr("backend.app.stream_openrouter_response", fake_triage_stream)

    app = create_app(db_path=tmp_path / "test.db", enable_startup_scan=False)
    client = TestClient(app)

    settings = client.get("/api/settings").json()
    settings["discovery"]["queries"] = ['"Forward Deployed Engineer" London']
    settings["discovery"]["include_broad_web"] = False
    assert client.put("/api/settings", json=settings).status_code == 200

    scan1 = client.post("/api/discover/scan/stream")
    assert scan1.status_code == 200
    assert "event: job_added" in scan1.text
    assert "event: run_completed" in scan1.text

    jobs = client.get("/api/discover/jobs").json()
    assert len(jobs) == 1
    job = jobs[0]
    assert job["company"] == "Acme AI"
    assert job["quick_score"] == 8.5
    assert job["status"] == "new"

    summary = client.get("/api/discover/summary").json()
    assert summary["new_high_fit_count"] == 1
    assert summary["last_run"]["new_jobs_added"] == 1
    assert summary["last_run"]["total_cost"] > 0

    scan2 = client.post("/api/discover/scan/stream")
    assert scan2.status_code == 200
    assert "event: job_added" not in scan2.text

    triage_resp = client.post(f"/api/discover/jobs/{job['id']}/triage/stream")
    assert triage_resp.status_code == 200
    assert "event: session" in triage_resp.text
    assert "event: done" in triage_resp.text

    triaged_jobs = client.get("/api/discover/jobs?status=triaged").json()
    assert len(triaged_jobs) == 1
    assert triaged_jobs[0]["triage_session_id"] is not None

    pin = client.post("/api/discover/watchlist", json={"url": "https://jobs.ashbyhq.com/acme-ai"})
    assert pin.status_code == 201
    assert pin.json()["board_slug"] == "acme-ai"
    assert client.delete(f"/api/discover/watchlist/{pin.json()['id']}").status_code == 200



def test_location_filter_ignores_boilerplate_and_us_remote() -> None:
    from backend.ats_clients import HydratedJob
    from backend.discovery import passes_local_filter
    from backend.models import DiscoveryConfig

    cfg = DiscoveryConfig()

    dubai_job = HydratedJob(
        dedupe_key="ashby:legora:1",
        source_type="ashby",
        board_slug="legora",
        external_id="1",
        company="Legora",
        title="Applied AI Engineer",
        location="Dubai",
        remote_policy="OnSite",
        salary="",
        url="https://jobs.ashbyhq.com/legora/1",
        description="We have offices in Stockholm, London, New York, and Dubai.",
    )
    assert passes_local_filter(dubai_job, cfg) is False

    us_remote = HydratedJob(
        dedupe_key="ashby:lc:2",
        source_type="ashby",
        board_slug="lc",
        external_id="2",
        company="LangChain",
        title="Forward Deployed Engineer",
        location="Remote - US",
        remote_policy="Remote",
        salary="",
        url="https://jobs.ashbyhq.com/lc/2",
        description="Remote US role.",
    )
    assert passes_local_filter(us_remote, cfg) is False

    london_job = HydratedJob(
        dedupe_key="ashby:modal:3",
        source_type="ashby",
        board_slug="modal",
        external_id="3",
        company="Modal",
        title="Forward Deployed Engineer - ML",
        location="New York, San Francisco, London",
        remote_policy="Hybrid",
        salary="",
        url="https://jobs.ashbyhq.com/modal/3",
        description="Build with customers.",
    )
    assert passes_local_filter(london_job, cfg) is True


def test_embedded_ats_and_known_board_resolution() -> None:
    from backend.ats_clients import (
        extract_embedded_ats_urls,
        infer_known_ats_from_url,
        is_excluded_web_url,
    )

    known = infer_known_ats_from_url("https://openai.com/careers/forward-deployed-engineer-london/")
    assert known is not None
    parsed_ats, company = known
    assert parsed_ats.ats_type == "ashby"
    assert parsed_ats.board_slug == "openai"
    assert company == "OpenAI"

    sample_html = """
    <html><body>
      <a href="https://jobs.ashbyhq.com/openai/cf83e70e-6949-480f-ad97-df0f22cd0283">Apply on Ashby</a>
      <a href="https://boards.greenhouse.io/anthropic/jobs/12345">Other</a>
    </body></html>
    """
    embedded = extract_embedded_ats_urls(sample_html)
    assert len(embedded) == 2
    assert embedded[0].ats_type == "ashby"
    assert embedded[0].board_slug == "openai"
    assert embedded[0].job_id == "cf83e70e-6949-480f-ad97-df0f22cd0283"

    assert is_excluded_web_url("https://www.linkedin.com/jobs/view/123") is True
    assert is_excluded_web_url("https://openai.com/careers/fde") is False


def test_discovery_auto_expands_ats_boards_and_masked_urls(tmp_path: Path, monkeypatch) -> None:
    from backend.ats_clients import HydratedJob

    monkeypatch.setattr("backend.discovery.get_openrouter_api_key", lambda: "sk-or-test")

    async def fake_search(client, *, query, allowed_domains=None, engine="exa", **kwargs):
        if allowed_domains:
            return ([], 0.007, 100)
        # Broad Google search returns masked openai.com/careers link (not raw ashby)
        assert engine == "native"
        return (
            [
                {
                    "url": "https://openai.com/careers/applied-ai-engineer-startups/",
                    "company": "OpenAI",
                    "title": "Applied AI Engineer - Startups",
                    "location": "London",
                }
            ],
            0.014,
            150,
        )

    async def fake_fetch_board(client, ats_type, board_slug, company_name=None):
        assert ats_type == "ashby"
        assert board_slug == "openai"
        return [
            HydratedJob(
                dedupe_key="ashby:openai:job-fde",
                source_type="ashby",
                board_slug="openai",
                external_id="job-fde",
                company="OpenAI",
                title="Forward Deployed Engineer - London",
                location="London, UK",
                remote_policy="Hybrid",
                salary="",
                url="https://jobs.ashbyhq.com/openai/job-fde",
                description="Deploy frontier models with customers in London.",
            ),
            HydratedJob(
                dedupe_key="ashby:openai:job-sales",
                source_type="ashby",
                board_slug="openai",
                external_id="job-sales",
                company="OpenAI",
                title="Account Executive - London",
                location="London, UK",
                remote_policy="Hybrid",
                salary="",
                url="https://jobs.ashbyhq.com/openai/job-sales",
                description="Enterprise sales role.",
            ),
        ]

    async def fake_screen(client, *, job, **kwargs):
        return (
            {
                "quick_score": 9.0,
                "one_line_summary": "Direct London FDE match.",
                "flags": ["Strong FDE fit"],
                "company": job.company,
                "title": job.title,
                "location": job.location,
            },
            0.001,
            500,
        )

    monkeypatch.setattr("backend.discovery.search_job_candidates", fake_search)
    monkeypatch.setattr("backend.discovery.fetch_ats_board", fake_fetch_board)
    monkeypatch.setattr("backend.discovery.screen_job_with_llm", fake_screen)

    app = create_app(db_path=tmp_path / "test.db", enable_startup_scan=False)
    client = TestClient(app)

    settings = client.get("/api/settings").json()
    settings["discovery"]["queries"] = ['"Forward Deployed Engineer" London']
    settings["discovery"]["include_broad_web"] = True
    assert client.put("/api/settings", json=settings).status_code == 200

    scan = client.post("/api/discover/scan/stream")
    assert scan.status_code == 200
    assert "event: run_completed" in scan.text

    jobs = client.get("/api/discover/jobs").json()
    assert len(jobs) == 1
    assert jobs[0]["company"] == "OpenAI"
    assert jobs[0]["title"] == "Forward Deployed Engineer - London"
    assert jobs[0]["source_type"] == "ashby"
    assert jobs[0]["url"] == "https://jobs.ashbyhq.com/openai/job-fde"


def test_list_discovered_jobs_role_title_filter(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "test.db", enable_startup_scan=False)
    db = app.state.db

    db.insert_discovered_job(
        dedupe_key="ashby:acme:1",
        source_type="ashby",
        board_slug="acme",
        external_id="1",
        company="Acme AI",
        title="Forward Deployed Engineer",
        location="London, UK",
        remote_policy="Hybrid",
        salary="",
        url="https://jobs.ashbyhq.com/acme/1",
        description="Deploy LLM systems with customers.",
        quick_score=8.5,
        one_line_summary="Great FDE match.",
        flags=[],
        matched_query="fde",
        screening_cost=0.001,
        screening_tokens=100,
    )
    db.insert_discovered_job(
        dedupe_key="ashby:beta:2",
        source_type="ashby",
        board_slug="beta",
        external_id="2",
        company="Forward Deployed Labs",
        title="Applied AI Engineer",
        location="London, UK",
        remote_policy="Hybrid",
        salary="",
        url="https://jobs.ashbyhq.com/beta/2",
        description="Build applied AI features.",
        quick_score=7.5,
        one_line_summary="Would also work well for a Forward Deployed Engineer.",
        flags=[],
        matched_query="applied ai",
        screening_cost=0.001,
        screening_tokens=100,
    )

    client = TestClient(app)

    # General query matches both (company/summary in job 2 also contain the phrase)
    all_matching_q = client.get("/api/discover/jobs", params={"q": "Forward Deployed"}).json()
    assert len(all_matching_q) == 2

    # Role title filter matches only the job whose title contains the phrase
    title_only = client.get("/api/discover/jobs", params={"title": "Forward Deployed"}).json()
    assert len(title_only) == 1
    assert title_only[0]["title"] == "Forward Deployed Engineer"

    # Case-insensitive substring matching combined with min_score
    applied = client.get(
        "/api/discover/jobs",
        params={"title": "applied ai", "min_score": 7.0},
    ).json()
    assert len(applied) == 1
    assert applied[0]["company"] == "Forward Deployed Labs"



