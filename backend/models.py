from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field

from backend.config import (
    DEFAULT_FETCH_ENGINE,
    DEFAULT_MODEL,
    DEFAULT_REASONING_EFFORT,
    DEFAULT_SEARCH_ENGINE,
)

VerdictType = Literal["Pursue", "Ask more", "Decline"]
StatusType = Literal["New", "Replied", "Interviewing", "Archived"]
WorkModeType = Literal[
    "remote_only",
    "hybrid_or_remote",
    "avoid_onsite_only",
    "flexible",
]
SearchEngineType = Literal["native", "auto", "exa", "perplexity", "parallel", "firecrawl"]
FetchEngineType = Literal["auto", "native", "exa", "openrouter", "firecrawl", "parallel"]
ReasoningEffortType = Literal["low", "medium", "high", "xhigh"]


class PreferencesConfig(BaseModel):
    currency: str = "GBP (£)"
    current_salary: str = "£90,000"
    target_salary_min: str = ""
    target_salary_ideal: str = ""
    salary_notes: str = (
        "Think I am undervalued for market conditions, so looking for a big bump from current salary."
    )
    work_mode: WorkModeType = "avoid_onsite_only"
    max_office_days: int | None = 2
    preferred_locations: str = "London, UK"
    commute_notes: str = ""
    dealbreakers: list[str] = Field(default_factory=lambda: ["On-site only (5 days/week in office)"])
    nice_to_haves: list[str] = Field(default_factory=list)
    extra_notes: str = ""


class ModelConfig(BaseModel):
    default_model: str = DEFAULT_MODEL
    enable_web_search: bool = True
    enable_web_fetch: bool = True
    search_engine: SearchEngineType = DEFAULT_SEARCH_ENGINE
    fetch_engine: FetchEngineType = DEFAULT_FETCH_ENGINE
    reasoning_effort: ReasoningEffortType = DEFAULT_REASONING_EFFORT
    max_output_tokens: int = Field(default=16384, ge=512, le=65536)
    max_tool_calls: int = Field(default=12, ge=1, le=30)
    user_location_city: str = "London"
    user_location_country: str = "GB"


DEFAULT_DISCOVERY_QUERIES = [
    '"Forward Deployed Engineer" London',
    '"Applied AI Engineer" London',
    '"AI Solutions Engineer" London',
]

DiscoveredJobStatus = Literal["new", "saved", "triaged", "dismissed"]
AtsProviderType = Literal["ashby", "greenhouse", "lever", "web"]


class DiscoveryConfig(BaseModel):
    enabled_on_startup: bool = True
    scan_interval_hours: int = Field(default=24, ge=1, le=168)
    queries: list[str] = Field(default_factory=lambda: list(DEFAULT_DISCOVERY_QUERIES))
    include_broad_web: bool = True
    location_keywords: list[str] = Field(
        default_factory=lambda: ["london", "uk", "united kingdom", "remote", "emea", "europe"]
    )
    exclude_title_keywords: list[str] = Field(
        default_factory=lambda: [
            "intern",
            "internship",
            "graduate",
            "junior",
            "entry level",
            "account executive",
            "sales",
        ]
    )
    screening_model: str = "~google/gemini-flash-latest"
    max_results_per_query: int = Field(default=10, ge=3, le=25)
    min_badge_score: float = Field(default=7.0, ge=1.0, le=10.0)


class AppSettings(BaseModel):
    base_instructions: str = ""
    cv_markdown: str = ""
    preferences: PreferencesConfig = Field(default_factory=PreferencesConfig)
    model_config_settings: ModelConfig = Field(default_factory=ModelConfig)
    discovery: DiscoveryConfig = Field(default_factory=DiscoveryConfig)


class ContextDocBase(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: str = ""
    content: str = ""
    enabled_by_default: bool = True
    source_path: str | None = None


class ContextDocCreate(ContextDocBase):
    pass


class ContextDocUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    content: str | None = None
    enabled_by_default: bool | None = None


class ContextDoc(ContextDocBase):
    id: str
    created_at: str
    updated_at: str


class Citation(BaseModel):
    title: str = ""
    url: str


class MessageRecord(BaseModel):
    id: str
    session_id: str
    role: Literal["user", "assistant"]
    content: str
    citations: list[Citation] = Field(default_factory=list)
    model: str | None = None
    usage: dict[str, Any] | None = None
    created_at: str


class SessionSummary(BaseModel):
    id: str
    title: str
    company: str | None = None
    role_title: str | None = None
    verdict: VerdictType | None = None
    fit_score: float | None = None
    status: StatusType = "New"
    model: str = DEFAULT_MODEL
    enable_web_search: bool = True
    enable_web_fetch: bool = True
    active_doc_ids: list[str] = Field(default_factory=list)
    message_count: int = 0
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_reasoning_tokens: int = 0
    total_cost: float = 0.0
    created_at: str
    updated_at: str


class SessionDetail(SessionSummary):
    messages: list[MessageRecord] = Field(default_factory=list)


class SessionCreate(BaseModel):
    title: str | None = None
    model: str | None = None
    enable_web_search: bool | None = None
    enable_web_fetch: bool | None = None
    active_doc_ids: list[str] | None = None


class SessionUpdate(BaseModel):
    title: str | None = None
    company: str | None = None
    role_title: str | None = None
    verdict: VerdictType | None = None
    fit_score: float | None = None
    status: StatusType | None = None
    model: str | None = None
    enable_web_search: bool | None = None
    enable_web_fetch: bool | None = None
    active_doc_ids: list[str] | None = None


class SendMessageRequest(BaseModel):
    content: str = Field(..., min_length=1)
    model: str | None = None
    enable_web_search: bool | None = None
    enable_web_fetch: bool | None = None
    reasoning_effort: ReasoningEffortType | None = None
    active_doc_ids: list[str] | None = None


class StartTriageRequest(BaseModel):
    recruiter_message: str = ""
    job_description: str = ""
    urls: list[str] = Field(default_factory=list)
    extra_note: str = ""
    model: str | None = None
    enable_web_search: bool | None = None
    enable_web_fetch: bool | None = None
    reasoning_effort: ReasoningEffortType | None = None
    active_doc_ids: list[str] | None = None


class DiscoveredJob(BaseModel):
    id: str
    dedupe_key: str
    source_type: AtsProviderType = "web"
    board_slug: str | None = None
    external_id: str | None = None
    company: str
    title: str
    location: str = ""
    remote_policy: str = ""
    salary: str = ""
    url: str
    description: str = ""
    quick_score: float | None = None
    one_line_summary: str = ""
    flags: list[str] = Field(default_factory=list)
    matched_query: str = ""
    status: DiscoveredJobStatus = "new"
    triage_session_id: str | None = None
    screening_cost: float = 0.0
    screening_tokens: int = 0
    first_seen_at: str
    last_seen_at: str


class DiscoveredJobUpdate(BaseModel):
    status: DiscoveredJobStatus | None = None
    triage_session_id: str | None = None


class DiscoveryRun(BaseModel):
    id: str
    trigger: Literal["manual", "startup"] = "manual"
    status: Literal["running", "completed", "failed"] = "running"
    queries_run: int = 0
    candidates_found: int = 0
    new_jobs_added: int = 0
    jobs_screened: int = 0
    total_cost: float = 0.0
    total_tokens: int = 0
    error_message: str | None = None
    started_at: str
    finished_at: str | None = None


class WatchlistCompany(BaseModel):
    id: str
    name: str
    ats_type: Literal["ashby", "greenhouse", "lever"]
    board_slug: str
    careers_url: str
    enabled: bool = True
    created_at: str


class WatchlistCompanyCreate(BaseModel):
    url: str = Field(..., min_length=4)
    name: str | None = None
