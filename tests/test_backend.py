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
    settings["discovery"]["include_google_careers"] = False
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

    cambridge_ma = HydratedJob(
        dedupe_key="gh:alnylam:4",
        source_type="greenhouse",
        board_slug="alnylam",
        external_id="4",
        company="Alnylam",
        title="Director, Product Development",
        location="Cambridge, MA",
        remote_policy="",
        salary="",
        url="https://job-boards.greenhouse.io/alnylam/jobs/4",
        description="Cambridge MA role.",
    )
    assert passes_local_filter(cambridge_ma, cfg) is False

    cambridge_uk = HydratedJob(
        dedupe_key="gh:cam:5",
        source_type="greenhouse",
        board_slug="cam",
        external_id="5",
        company="UK Biotech",
        title="Formulation Scientist",
        location="Cambridge, UK",
        remote_policy="Hybrid",
        salary="",
        url="https://job-boards.greenhouse.io/cam/jobs/5",
        description="Cambridge UK role.",
    )
    assert passes_local_filter(cambridge_uk, cfg) is True


def test_embedded_ats_and_known_board_resolution() -> None:
    from backend.ats_clients import (
        extract_embedded_ats_urls,
        infer_known_ats_from_url,
        is_excluded_web_url,
        parse_ats_url,
    )

    known = infer_known_ats_from_url("https://openai.com/careers/forward-deployed-engineer-london/")
    assert known is not None
    parsed_ats, company = known
    assert parsed_ats.ats_type == "ashby"
    assert parsed_ats.board_slug == "openai"
    assert company == "OpenAI"

    dm_known = infer_known_ats_from_url("https://deepmind.google/careers/")
    assert dm_known is not None
    dm_ats, dm_company = dm_known
    assert dm_ats.ats_type == "google"
    assert dm_ats.board_slug == "deepmind"
    assert dm_company == "Google DeepMind"

    g_parsed = parse_ats_url(
        "https://www.google.com/about/careers/applications/jobs/results/87659706503307974-forward-deployed-engineer-gen-ai"
    )
    assert g_parsed is not None
    assert g_parsed.ats_type == "google"
    assert g_parsed.board_slug == "google"
    assert g_parsed.job_id == "87659706503307974"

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
    assert is_excluded_web_url("https://jobs.chemistryworld.com/employer/123/renovos") is True
    assert is_excluded_web_url("https://jobs.chemistryworld.com/jobs/chemistry/europe") is True
    assert is_excluded_web_url("https://jobs.chemistryworld.com/job/41307/formulation-chemist") is False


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
    settings["discovery"]["include_google_careers"] = False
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


def test_google_careers_parsing_and_discovery_scan(tmp_path: Path, monkeypatch) -> None:
    import json
    import httpx
    from backend.ats_clients import fetch_google_careers_jobs

    sample_jobs = [
        [
            "87659706503307974",
            "Forward Deployed Engineer, Gen AI, Google Cloud",
            "https://www.google.com/about/careers/applications/signin?jobId=abc",
            [None, "<ul><li>Ship production agentic workflows.</li></ul>"],
            [None, "<h3>Minimum qualifications:</h3><ul><li>5 years Python experience.</li></ul>"],
            "projects/gweb-careers-proto/tenants/1/companies/1",
            None,
            "Google",
            "en-US",
            [["London, UK", ["123 Buckingham Palace Rd"], "London", "SW1W 9SH", "England", "GB"]],
            [None, "<p>Build bespoke agentic solutions with enterprise customers.</p>"],
        ],
        [
            "77383491246793414",
            "Manager, Applied AI Engineering, DeepMind",
            "https://www.google.com/about/careers/applications/signin?jobId=def",
            [None, "<ul><li>Lead applied AI engineering team.</li></ul>"],
            [None, "<ul><li>Experience leading AI engineering teams.</li></ul>"],
            "projects/gweb-careers-proto/tenants/1/companies/2",
            None,
            "DeepMind",
            "en-US",
            [["London, UK", ["London"], "London", "", "England", "GB"]],
            [None, "<p>Applied AI team at DeepMind.</p>"],
        ],
        [
            "99999999999999999",
            "Account Executive, Google Cloud",
            "https://www.google.com/about/careers/applications/signin?jobId=ghi",
            [None, "<ul><li>Quota carrying sales.</li></ul>"],
            [None, "<ul><li>Sales experience.</li></ul>"],
            "projects/gweb-careers-proto/tenants/1/companies/1",
            None,
            "Google",
            "en-US",
            [["London, UK", ["London"], "London", "", "England", "GB"]],
            [None, "<p>Enterprise sales.</p>"],
        ],
    ]
    fake_html = (
        "<html><script>AF_initDataCallback({key: 'ds:1', hash: '1', "
        f"data:{json.dumps([sample_jobs, None, 3, 20])}, sideChannel: {{}}}});</script></html>"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=fake_html, request=request)

    async def fake_search(*args, **kwargs):
        return ([], 0.0, 0)

    async def fake_google_fetch(client, *, query="", location="", max_pages=2):
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as mock_client:
            return await fetch_google_careers_jobs(
                mock_client, query=query, location=location, max_pages=max_pages
            )

    async def fake_screen(client, *, job, **kwargs):
        return (
            {
                "quick_score": 8.8,
                "one_line_summary": "Strong London FDE match at Google.",
                "flags": ["Strong FDE+LLM fit"],
                "company": job.company,
                "title": job.title,
                "location": job.location,
            },
            0.001,
            400,
        )

    monkeypatch.setattr("backend.discovery.get_openrouter_api_key", lambda: "sk-or-test")
    monkeypatch.setattr("backend.discovery.search_job_candidates", fake_search)
    monkeypatch.setattr("backend.discovery.fetch_google_careers_jobs", fake_google_fetch)
    monkeypatch.setattr("backend.discovery.screen_job_with_llm", fake_screen)

    app = create_app(db_path=tmp_path / "test.db", enable_startup_scan=False)
    client = TestClient(app)

    settings = client.get("/api/settings").json()
    settings["discovery"]["queries"] = ['"Forward Deployed Engineer" London']
    settings["discovery"]["include_broad_web"] = False
    settings["discovery"]["include_google_careers"] = True
    assert client.put("/api/settings", json=settings).status_code == 200

    scan = client.post("/api/discover/scan/stream")
    assert scan.status_code == 200
    assert "event: run_completed" in scan.text

    jobs = client.get("/api/discover/jobs").json()
    assert len(jobs) == 1
    assert jobs[0]["source_type"] == "google"
    assert jobs[0]["company"] == "Google"
    assert jobs[0]["title"] == "Forward Deployed Engineer, Gen AI, Google Cloud"
    assert "Responsibilities" in jobs[0]["description"]
    assert "Qualifications" in jobs[0]["description"]
    assert jobs[0]["url"] == "https://www.google.com/about/careers/applications/jobs/results/87659706503307974"


def test_pursuits_promote_stages_study_and_streaming(tmp_path: Path, monkeypatch) -> None:
    from backend.models import Citation

    captured_instructions: list[str] = []

    async def fake_stream(**kwargs):
        captured_instructions.append(kwargs.get("instructions", ""))
        prompt_text = kwargs["messages"][-1]["content"]
        if "Study & Brush-Up Topics" in prompt_text:
            content = (
                '[{"title": "Production RAG & Hybrid Search", "category": "AI / LLM", '
                '"priority": "high", "why_it_matters": "Role requires RAG systems over enterprise docs."}]'
            )
        elif "Positioning & Presentation Brief" in prompt_text:
            content = "## 1. Pitch\nLead with Allianz Claims & IDOL search."
        elif "CV Gap Analysis" in prompt_text:
            content = "## Gaps\nHighlight enterprise search alongside LLM pipelines."
        elif "complete tailored CV" in prompt_text:
            content = "# Philip Mattocks, PhD\nTailored for RAG AI Engineer."
        elif "cover letter" in prompt_text:
            content = "Dear Hiring Team,\n\nI built production LLM pipelines for VectorFlow-style RAG workflows."
        elif "Stage Prep Pack" in prompt_text:
            content = "## Stage Prep\nExpect deep dive on RAG latency & evals."
        elif "Study & Concept Guide" in prompt_text:
            content = "## Core Mental Model\nRAG combines retrieval with grounded generation."
        else:
            content = "Great question — focus on retrieval recall and faithfulness metrics."

        yield {"type": "delta", "delta": content}
        yield {
            "type": "final",
            "content": content,
            "citations": [Citation(title="Example Doc", url="https://example.com/rag")],
            "usage": {"input_tokens": 300, "output_tokens": 120, "cost": 0.0025},
            "model": "google/gemini-4-neon",
        }

    monkeypatch.setattr("backend.app.stream_openrouter_response", fake_stream)

    app = create_app(db_path=tmp_path / "test.db", enable_startup_scan=False)
    client = TestClient(app)

    # 1. Create a triage session and promote it to a pursuit
    triage = client.post(
        "/api/triage/stream",
        json={
            "recruiter_message": "Role at VectorFlow: Applied AI Engineer (RAG & Agents)\nhttps://vectorflow.ai/jobs/1",
            "job_description": "Build production RAG pipelines and agentic workflows.",
            "urls": [],
            "extra_note": "",
        },
    )
    assert triage.status_code == 200
    sessions = client.get("/api/sessions").json()
    sess_id = sessions[0]["id"]
    client.patch(
        f"/api/sessions/{sess_id}",
        json={"company": "VectorFlow", "role_title": "Applied AI Engineer", "fit_score": 8.5},
    )

    promoted = client.post(f"/api/sessions/{sess_id}/promote-pursuit")
    assert promoted.status_code == 200
    pursuit = promoted.json()
    pid = pursuit["id"]
    assert pursuit["company"] == "VectorFlow"
    assert pursuit["role_title"] == "Applied AI Engineer"
    assert "Philip Mattocks" in pursuit["tailored_cv_md"]

    # Promoting the same session again returns the existing pursuit
    promoted_again = client.post(f"/api/sessions/{sess_id}/promote-pursuit")
    assert promoted_again.json()["id"] == pid

    # Summary reflects 1 active pursuit
    assert client.get("/api/pursuits/summary").json()["active_count"] == 1

    # 2. Generate positioning, CV review, and tailored CV
    pos_resp = client.post(f"/api/pursuits/{pid}/generate/positioning/stream", json={})
    assert pos_resp.status_code == 200
    assert "event: done" in pos_resp.text

    rev_resp = client.post(f"/api/pursuits/{pid}/generate/cv-review/stream", json={})
    assert rev_resp.status_code == 200

    cv_resp = client.post(f"/api/pursuits/{pid}/generate/tailored-cv/stream", json={})
    assert cv_resp.status_code == 200

    cl_resp = client.post(
        f"/api/pursuits/{pid}/generate/cover-letter/stream",
        json={"extra_instruction": "Keep it under 300 words"},
    )
    assert cl_resp.status_code == 200
    assert "event: done" in cl_resp.text

    # 3. Interview stages + debrief carryover into next stage prep
    st1 = client.post(
        f"/api/pursuits/{pid}/stages",
        json={"name": "Recruiter Screen", "stage_type": "recruiter"},
    ).json()
    client.patch(
        f"/api/pursuits/{pid}/stages/{st1['id']}",
        json={
            "status": "completed",
            "debrief_notes_md": "Recruiter said HM will grill on RAG chunking and evals.",
        },
    )
    st2 = client.post(
        f"/api/pursuits/{pid}/stages",
        json={"name": "Hiring Manager", "stage_type": "hiring_manager"},
    ).json()

    prep_resp = client.post(f"/api/pursuits/{pid}/stages/{st2['id']}/prep/stream", json={})
    assert prep_resp.status_code == 200
    assert "event: done" in prep_resp.text

    # 4. Suggest study topics & generate a study guide
    suggested = client.post(f"/api/pursuits/{pid}/study-topics/suggest", json={})
    assert suggested.status_code == 200
    topics = suggested.json()
    assert len(topics) == 1
    assert topics[0]["title"] == "Production RAG & Hybrid Search"

    guide_resp = client.post(
        f"/api/pursuits/{pid}/study-topics/{topics[0]['id']}/generate/stream",
        json={},
    )
    assert guide_resp.status_code == 200

    # 5. Coach chat
    chat_resp = client.post(
        f"/api/pursuits/{pid}/chat/stream",
        json={"content": "Quiz me on RAG reranking."},
    )
    assert chat_resp.status_code == 200
    assert "event: done" in chat_resp.text

    # 6. Reference materials (e.g. hiring manager FDE roadmap)
    ref_created = client.post(
        f"/api/pursuits/{pid}/references",
        json={
            "title": "Awesome FDE Roadmap",
            "url": "https://github.com/pierpaolo28/Awesome-FDE-Roadmap",
            "content": "FDEs own end-to-end customer delivery, prototyping, and rapid iteration.",
        },
    )
    assert ref_created.status_code == 201
    ref_id = ref_created.json()["id"]

    # Verify enabled reference is injected into Coach system prompt
    captured_instructions.clear()
    client.post(
        f"/api/pursuits/{pid}/chat/stream",
        json={"content": "How does my background align with the FDE roadmap?"},
    )
    assert any("Awesome FDE Roadmap" in instr for instr in captured_instructions)
    assert any("end-to-end customer delivery" in instr for instr in captured_instructions)

    # Disabling the reference excludes it from prompts
    client.patch(
        f"/api/pursuits/{pid}/references/{ref_id}",
        json={"enabled": False},
    )
    captured_instructions.clear()
    client.post(
        f"/api/pursuits/{pid}/chat/stream",
        json={"content": "Follow up without reference."},
    )
    assert not any("Awesome FDE Roadmap" in instr for instr in captured_instructions)

    detail = client.get(f"/api/pursuits/{pid}").json()
    assert "Allianz Claims" in detail["positioning_md"]
    assert "enterprise search" in detail["cv_review_md"]
    assert "Tailored for RAG AI Engineer" in detail["tailored_cv_md"]
    assert "production LLM pipelines" in detail["cover_letter_md"]
    assert "RAG latency" in detail["stages"][1]["prep_notes_md"]
    assert "Core Mental Model" in detail["study_topics"][0]["guide_md"]
    assert len(detail["references"]) == 1
    assert len(detail["messages"]) == 6
    assert detail["total_cost"] > 0
    assert any("RAG chunking and evals" in instr for instr in captured_instructions)




def test_workday_smartrecruiters_and_jsonld_parsing() -> None:
    import asyncio
    import httpx
    from backend.ats_clients import (
        extract_embedded_ats_urls,
        extract_job_posting_jsonld,
        fetch_smartrecruiters_board,
        fetch_workday_board,
        hydrate_web_job_url,
        parse_ats_url,
    )

    wd_board = parse_ats_url("https://gsk.wd5.myworkdayjobs.com/en-US/GSKCareers")
    assert wd_board is not None and wd_board.ats_type == "workday"
    assert wd_board.board_slug == "gsk.wd5/GSKCareers" and wd_board.job_id is None

    wd_job = parse_ats_url(
        "https://astrazeneca.wd3.myworkdayjobs.com/en-US/Careers/job/Cambridge-UK/Senior-Formulation-Scientist_R-123456"
    )
    assert wd_job is not None and wd_job.board_slug == "astrazeneca.wd3/Careers"
    assert wd_job.job_id == "Cambridge-UK/Senior-Formulation-Scientist_R-123456"

    sr = parse_ats_url("https://jobs.smartrecruiters.com/Croda/743999012345-formulation-chemist")
    assert sr is not None and sr.ats_type == "smartrecruiters" and sr.job_id == "743999012345"

    embedded = extract_embedded_ats_urls(
        '<a href="https://gsk.wd5.myworkdayjobs.com/GSKCareers/job/Ware/Formulation_123">Apply</a>'
    )
    assert len(embedded) == 1 and embedded[0].ats_type == "workday"

    jsonld_html = (
        '<html><head><script type="application/ld+json">'
        '{"@type":"JobPosting","title":"Senior Formulation Scientist - Biopolymers",'
        '"description":"<p>Lead R&amp;D formulation of sustainable bio-based materials and coatings from bench to pilot scale in Hertfordshire, including rheology and scale-up.</p>",'
        '"hiringOrganization":{"@type":"Organization","name":"BioMat Labs"},'
        '"jobLocation":{"@type":"Place","address":{"addressLocality":"Harlow","addressRegion":"Essex","addressCountry":"UK"}},'
        '"baseSalary":{"currency":"GBP","value":{"minValue":55000,"maxValue":68000}}}'
        "</script></head><body><div id='root'></div></body></html>"
    )
    parsed_ld = extract_job_posting_jsonld(jsonld_html)
    assert parsed_ld is not None and parsed_ld["company"] == "BioMat Labs"
    assert parsed_ld["salary"] == "GBP 55000-68000"

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/wday/cxs/gsk/GSKCareers/jobs"):
            return httpx.Response(
                200,
                json={"jobPostings": [{"title": "Senior Formulation Scientist", "externalPath": "/job/Ware-UK/Senior-Formulation_R-999", "locationsText": "Ware, UK", "bulletFields": ["R-999"]}]},
                request=request,
            )
        if "/wday/cxs/gsk/GSKCareers/job/" in url:
            return httpx.Response(
                200,
                json={
                    "hiringOrganization": {"name": "GSK"},
                    "jobPostingInfo": {
                        "jobReqId": "R-999",
                        "title": "Senior Formulation Scientist",
                        "location": "Ware, Hertfordshire, UK",
                        "remoteType": "Hybrid",
                        "jobDescription": "<p>Develop oral solid dose pharmaceutical formulations.</p>",
                        "externalUrl": "https://gsk.wd5.myworkdayjobs.com/GSKCareers/job/Ware-UK/Senior-Formulation_R-999",
                    },
                },
                request=request,
            )
        if "api.smartrecruiters.com/v1/companies/Croda/postings" in url:
            if "743999012345" not in url:
                return httpx.Response(
                    200,
                    json={"content": [{"id": "743999012345", "name": "Formulation Chemist", "location": {"city": "London", "country": "gb", "hybrid": True}}]},
                    request=request,
                )
            return httpx.Response(
                200,
                json={"jobAd": {"sections": {"jobDescription": {"title": "Role", "text": "<p>Formulate bio-based polymers and adhesives.</p>"}}}},
                request=request,
            )
        if "biomat.example/jobs/1" in url:
            return httpx.Response(200, text=jsonld_html, headers={"content-type": "text/html"}, request=request)
        return httpx.Response(404, request=request)

    async def _run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            wd_jobs = await fetch_workday_board(client, "gsk.wd5/GSKCareers", "GSK", search_text="Formulation")
            assert len(wd_jobs) == 1 and wd_jobs[0].source_type == "workday"
            assert "oral solid dose" in wd_jobs[0].description.lower()

            sr_jobs = await fetch_smartrecruiters_board(client, "Croda", "Croda", query="Formulation")
            assert len(sr_jobs) == 1 and sr_jobs[0].remote_policy == "Hybrid"

            web_res = await hydrate_web_job_url(client, "https://biomat.example/jobs/1")
            assert web_res.job is not None and web_res.job.company == "BioMat Labs"

    asyncio.run(_run())


def test_chem_profile_seeding_and_domain_neutral_prompts(tmp_path: Path) -> None:
    from backend.models import PursuitDetail, PursuitStudyTopic
    from backend.prompt_builder import (
        build_cover_letter_task_prompt,
        build_positioning_task_prompt,
        build_study_guide_task_prompt,
        compile_pursuit_coach_prompt,
    )

    app = create_app(
        db_path=tmp_path / "chem.db",
        enable_startup_scan=False,
        profile_name="chem",
    )
    client = TestClient(app)

    settings_json = client.get("/api/settings").json()
    assert settings_json["profile_label"] == "R&D, Polymers & Formulation"
    assert "Chemical Engineer" in settings_json["candidate_domain"]
    assert "Leytonstone" in settings_json["preferences"]["commute_notes"]
    assert settings_json["preferences"]["max_office_days"] == 4
    assert settings_json["discovery"]["include_workday"] is True
    assert settings_json["discovery"]["include_science_boards"] is True
    assert settings_json["discovery"]["include_google_careers"] is False

    docs = client.get("/api/context-docs").json()
    assert len(docs) == 1
    assert "Formulation" in docs[0]["title"]
    assert not any("Allianz" in d["title"] for d in docs)

    wl = client.get("/api/discover/watchlist").json()
    wl_names = {w["name"] for w in wl}
    assert "Unilever" in wl_names and "H.B. Fuller" in wl_names and "GSK" in wl_names
    assert all(w["ats_type"] == "workday" for w in wl)

    settings_obj = app.state.db.get_settings()
    fake_pursuit = PursuitDetail(
        id="p1",
        company="GSK",
        role_title="Senior Formulation Scientist",
        job_description="Develop novel pharmaceutical formulations.",
        created_at="2026-01-01T00:00:00Z",
        updated_at="2026-01-01T00:00:00Z",
    )
    fake_topic = PursuitStudyTopic(
        id="t1",
        pursuit_id="p1",
        title="ICH Q8 Quality by Design (QbD)",
        category="Pharma Regulatory",
        created_at="2026-01-01T00:00:00Z",
        updated_at="2026-01-01T00:00:00Z",
    )
    coach = compile_pursuit_coach_prompt(settings_obj, fake_pursuit)
    _, pos_usr = build_positioning_task_prompt(settings_obj, fake_pursuit)
    _, cl_usr = build_cover_letter_task_prompt(settings_obj, fake_pursuit)
    sg_sys, sg_usr = build_study_guide_task_prompt(settings_obj, fake_pursuit, fake_topic)

    combined = "\n".join([coach, pos_usr, cl_usr, sg_sys, sg_usr])
    for leaked in ("Otera", "Autonomy", "Napier", "Forward Deployed", "BM25", "chunking strategies"):
        assert leaked not in combined
    assert "R&D / NPD Manager, Chartered Chemist" in cl_usr
    assert "R&D / NPD Manager, Chartered Chemist" in sg_sys

