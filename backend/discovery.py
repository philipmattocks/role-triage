from __future__ import annotations

import asyncio
import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any, AsyncIterator

import httpx

from backend.ats_clients import (
    ATS_DOMAINS,
    EXCLUDED_WEB_DOMAINS,
    SCIENCE_BOARD_DOMAINS,
    WORKDAY_SEARCH_DOMAINS,
    HydratedJob,
    ParsedAtsUrl,
    canonicalize_url,
    fetch_ats_board,
    fetch_google_careers_job,
    fetch_google_careers_jobs,
    fetch_workday_job,
    hydrate_web_job_url,
    infer_known_ats_from_url,
    is_excluded_web_url,
    parse_ats_url,
)
from backend.config import OPENROUTER_BASE_URL, get_openrouter_api_key
from backend.db import Database, _extract_usage_cost
from backend.models import AppSettings, DiscoveryConfig, ModelConfig
from backend.prompt_builder import build_preferences_block


def _extract_json_object(text: str) -> dict[str, Any] | None:
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, re.IGNORECASE)
    if fence:
        text = fence.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        obj = json.loads(text[start : end + 1])
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        return None


def _extract_response_text_and_urls(data: dict[str, Any]) -> tuple[str, list[dict[str, str]]]:
    texts: list[str] = []
    urls: list[dict[str, str]] = []
    seen_urls: set[str] = set()
    for item in data.get("output") or []:
        if not isinstance(item, dict):
            continue
        for part in item.get("content") or []:
            if not isinstance(part, dict):
                continue
            if part.get("type") == "output_text" and part.get("text"):
                texts.append(part["text"])
            for ann in part.get("annotations") or []:
                if not isinstance(ann, dict):
                    continue
                url = ann.get("url") or (ann.get("url_citation") or {}).get("url")
                title = ann.get("title") or (ann.get("url_citation") or {}).get("title") or ""
                if url and url not in seen_urls:
                    seen_urls.add(url)
                    urls.append({"url": url, "title": title})
    return "\n".join(texts), urls


def _extract_usage_tokens(usage: dict[str, Any] | None) -> int:
    if not isinstance(usage, dict):
        return 0
    in_t = usage.get("input_tokens") or usage.get("prompt_tokens") or 0
    out_t = usage.get("output_tokens") or usage.get("completion_tokens") or 0
    return int(in_t) + int(out_t)


async def _call_openrouter_once(
    client: httpx.AsyncClient,
    *,
    api_key: str,
    payload: dict[str, Any],
) -> tuple[dict[str, Any], float, int]:
    resp = await client.post(
        f"{OPENROUTER_BASE_URL}/responses",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "http://localhost:8000",
            "X-OpenRouter-Title": "Role Triage Discover",
        },
        json=payload,
    )
    if resp.status_code >= 400:
        raise RuntimeError(f"OpenRouter discovery error ({resp.status_code}): {resp.text[:300]}")
    data = resp.json()
    usage = data.get("usage") or {}
    return data, _extract_usage_cost(usage), _extract_usage_tokens(usage)


async def search_job_candidates(
    client: httpx.AsyncClient,
    *,
    api_key: str,
    query: str,
    model: str,
    max_results: int,
    engine: str = "exa",
    allowed_domains: list[str] | None = None,
    excluded_domains: list[str] | None = None,
    user_location_city: str = "",
    user_location_country: str = "",
) -> tuple[list[dict[str, str]], float, int]:
    """Use OpenRouter web_search server tool (Exa for ATS domain filtering, Google native for broad careers)."""
    if engine == "native":
        ws_params: dict[str, Any] = {"engine": "native"}
        if user_location_city or user_location_country:
            loc: dict[str, str] = {"type": "approximate"}
            if user_location_city:
                loc["city"] = user_location_city
            if user_location_country:
                loc["country"] = user_location_country
            ws_params["user_location"] = loc
    else:
        ws_params = {
            "engine": engine,
            "max_results": max_results,
            "max_total_results": max_results * 2,
        }
        if allowed_domains:
            ws_params["allowed_domains"] = allowed_domains
        if excluded_domains:
            ws_params["excluded_domains"] = excluded_domains

    if allowed_domains:
        domains_str = ", ".join(allowed_domains[:6])
        if len(allowed_domains) > 6:
            domains_str += f" (and {len(allowed_domains) - 6} similar boards)"
        scope_note = f"on these job boards: {domains_str}"
    else:
        scope_note = (
            "directly on company careers pages or ATS boards like Workday, Greenhouse, Lever, "
            "Ashby, or SmartRecruiters (avoid LinkedIn, Indeed, Glassdoor, Reed, and generic aggregators)"
        )
    prompt = (
        f"Search for currently open job postings matching: {query}\n"
        f"Focus on individual job posting URLs {scope_note}.\n"
        'Return ONLY a JSON object: {"jobs": [{"url": "...", "company": "...", "title": "...", "location": "..."}]}\n'
        "Only include direct job posting URLs found in your search results. Do not invent URLs."
    )
    payload: dict[str, Any] = {
        "model": model,
        "input": prompt,
        "max_output_tokens": 3072,
        "max_tool_calls": 3,
        "reasoning": {"effort": "low"},
        "tools": [{"type": "openrouter:web_search", "parameters": ws_params}],
    }
    data, cost, tokens = await _call_openrouter_once(client, api_key=api_key, payload=payload)
    text, cited_urls = _extract_response_text_and_urls(data)

    candidates_by_url: dict[str, dict[str, str]] = {}
    parsed = _extract_json_object(text)
    if parsed and isinstance(parsed.get("jobs"), list):
        for item in parsed["jobs"]:
            if not isinstance(item, dict):
                continue
            url = str(item.get("url") or "").strip()
            if not url.startswith("http"):
                continue
            if is_excluded_web_url(url):
                continue
            canon = canonicalize_url(url)
            candidates_by_url[canon] = {
                "url": canon,
                "company": str(item.get("company") or "").strip(),
                "title": str(item.get("title") or "").strip(),
                "location": str(item.get("location") or "").strip(),
            }
    for cited in cited_urls:
        url = cited.get("url", "").strip()
        if not url.startswith("http"):
            continue
        if is_excluded_web_url(url):
            continue
        canon = canonicalize_url(url)
        if canon not in candidates_by_url:
            candidates_by_url[canon] = {
                "url": canon,
                "company": "",
                "title": cited.get("title", "").strip(),
                "location": "",
            }
    # Only include the broad-web Google native pass if enabled; fall back to Exa if a non-Google model rejects native
    return list(candidates_by_url.values()), cost, tokens


_US_LOC_RE = re.compile(
    r"(?:"
    r"\bremote\s*[-–—(]?\s*(?:us|usa|united states)\b"
    r"|,\s*(?:ma|ca|ny|nj|pa|tx|nc|wa|il|ga|ct|md|va|oh|mi|fl|co|az|or|mn|in|ut)\b"
    r"|\b(?:usa|united states|massachusetts|california|new york|new jersey|texas)\b"
    r")",
    re.IGNORECASE,
)
_UK_LOC_RE = re.compile(
    r"\b(?:london|uk|united kingdom|england|hertfordshire|essex|cambridgeshire|kent|surrey|berkshire|gb)\b",
    re.IGNORECASE,
)


def passes_local_filter(job: HydratedJob, cfg: DiscoveryConfig) -> bool:
    title_low = job.title.lower()
    for bad in cfg.exclude_title_keywords:
        b = bad.strip().lower()
        if b and b in title_low:
            return False

    loc_keywords = [k.strip().lower() for k in cfg.location_keywords if k.strip()]
    if loc_keywords:
        # Use structured location/workplace/title when available so company-wide office lists in JD text don't cause false positives.
        if job.location.strip():
            haystack = f"{job.location} {job.remote_policy} {job.title}".lower()
        else:
            haystack = f"{job.remote_policy} {job.title} {job.description[:600]}".lower()

        # Reject US-only roles (e.g. "Cambridge, MA" or "Remote - US") when candidate wants UK/EMEA
        wants_uk_or_eu = any(
            k in loc_keywords
            for k in ("london", "uk", "united kingdom", "emea", "europe", "hertfordshire", "essex")
        )
        if wants_uk_or_eu and _US_LOC_RE.search(job.location or haystack) and not _UK_LOC_RE.search(job.location):
            return False

        if not any(k in haystack for k in loc_keywords):
            return False
    return True


async def screen_job_with_llm(
    client: httpx.AsyncClient,
    *,
    api_key: str,
    job: HydratedJob,
    settings: AppSettings,
) -> tuple[dict[str, Any], float, int]:
    prefs_block = build_preferences_block(settings.preferences)
    instructions = (
        "You are a fast, strict job-screening assistant. Score how well this job matches the candidate's CV and preferences.\n"
        "Respond with ONLY valid JSON matching this schema:\n"
        '{"quick_score": 7.5, "one_line_summary": "...", "flags": ["..."], "salary": "...", "remote_policy": "...", "company": "...", "title": "...", "location": "..."}\n'
        "Rules:\n"
        "- quick_score: float 1.0 to 10.0 (be realistic and honest; weigh candidate preferences, commute/hybrid expectations, seniority, and domain fit carefully).\n"
        "- one_line_summary: concise 1-sentence reason why it is or isn't a strong fit.\n"
        "- flags: 1 to 4 short tags relevant to this candidate and role (e.g. 'Strong domain fit', 'Commute / on-site risk', 'Salary not stated', 'Transferable materials/process skills').\n"
        "- salary / remote_policy / company / title / location: extract cleanly from the JD if present, else empty string.\n\n"
        f"--- CANDIDATE CV ---\n{settings.cv_markdown}\n\n"
        f"--- CANDIDATE PREFERENCES ---\n{prefs_block}"
    )

    user_text = (
        f"Company: {job.company}\n"
        f"Title: {job.title}\n"
        f"Location: {job.location}\n"
        f"Workplace: {job.remote_policy}\n"
        f"Salary: {job.salary}\n"
        f"URL: {job.url}\n\n"
        f"Job Description:\n{job.description[:12000]}"
    )

    payload: dict[str, Any] = {
        "model": settings.discovery.screening_model,
        "instructions": instructions,
        "input": user_text,
        "max_output_tokens": 1536,
        "reasoning": {"effort": "low"},
        "temperature": 0.1,
    }
    data, cost, tokens = await _call_openrouter_once(client, api_key=api_key, payload=payload)
    text, _ = _extract_response_text_and_urls(data)
    parsed = _extract_json_object(text) or {}
    return parsed, cost, tokens


def should_run_startup_scan(db: Database) -> bool:
    settings = db.get_settings()
    if not settings.discovery.enabled_on_startup:
        return False
    if not get_openrouter_api_key():
        return False
    if not settings.discovery.queries and not db.list_watchlist_companies():
        return False
    last_run = db.get_last_completed_run()
    if last_run is None or not last_run.finished_at:
        return True
    try:
        finished = datetime.fromisoformat(last_run.finished_at)
        if finished.tzinfo is None:
            finished = finished.replace(tzinfo=timezone.utc)
        cutoff = datetime.now(timezone.utc) - timedelta(hours=settings.discovery.scan_interval_hours)
        return finished < cutoff
    except ValueError:
        return True



def _extract_board_search_text(query: str, cfg: DiscoveryConfig) -> str:
    """Turn a discovery query into a concise search term for Workday/SmartRecruiters APIs."""
    phrases = [p.strip() for p in re.findall(r'"([^"]+)"', query) if p.strip()]
    if phrases:
        return phrases[0]
    cleaned = re.sub(r'["()]', " ", query)
    loc_words = set(
        w.strip().lower()
        for w in [*cfg.location_keywords, "london", "uk", "united kingdom", "gb", "emea", "europe", "remote"]
        if w.strip()
    )
    for word in sorted(loc_words, key=len, reverse=True):
        cleaned = re.sub(rf"\b{re.escape(word)}\b", " ", cleaned, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", cleaned).strip()


def _query_terms_match_job(query: str, job: HydratedJob) -> bool:
    """When expanding a full ATS board, ensure the job title matches the query intent."""
    title_norm = re.sub(r"[-_/]+", " ", job.title.lower())
    phrases = [
        re.sub(r"[-_/]+", " ", p.strip().lower())
        for p in re.findall(r'"([^"]+)"', query)
        if p.strip()
    ]
    if phrases:
        for p in phrases:
            if p in title_norm:
                return True
            if "forward deployed" in p and (
                "forward deployed" in title_norm or re.search(r"\bfde\b", title_norm)
            ):
                return True
            if "applied ai" in p and "applied ai" in title_norm:
                return True
            # Formulation / R&D title variants (e.g. "Senior Formulation Scientist" vs "Formulation R&D Chemist")
            p_tokens = [t for t in p.split() if len(t) >= 3]
            if len(p_tokens) >= 2 and all(t in title_norm for t in p_tokens):
                return True
        return False

    cleaned = re.sub(r'["()\-_/]', " ", query).lower()
    stop = {
        "london", "uk", "united", "kingdom", "remote", "emea", "europe",
        "essex", "hertfordshire", "cambridge", "kent", "surrey", "berkshire", "oxford",
        "senior", "staff", "lead", "principal", "and", "or", "the", "for", "in",
    }
    tokens = [t for t in re.split(r"\s+", cleaned) if len(t) >= 2 and t not in stop]
    if not tokens:
        return True
    if "fde" in tokens and ("forward deployed" in title_norm or re.search(r"\bfde\b", title_norm)):
        return True
    return all(t in title_norm for t in tokens[:2])


def _build_google_careers_params(
    query: str,
    cfg: DiscoveryConfig,
    model_cfg: ModelConfig,
    preferred_locations: str = "",
) -> tuple[str, str]:
    """Strip quotes and location words from a discovery query and derive a Google Careers location filter."""
    cleaned = re.sub(r'"([^"]+)"', r"\1", query)
    loc_words = set(
        w.strip().lower()
        for w in [*cfg.location_keywords, "london", "uk", "united kingdom", "gb", "emea", "europe", "remote"]
        if w.strip()
    )
    for word in sorted(loc_words, key=len, reverse=True):
        cleaned = re.sub(rf"\b{re.escape(word)}\b", " ", cleaned, flags=re.IGNORECASE)
    cleaned_query = re.sub(r"\s+", " ", cleaned).strip()

    city = (model_cfg.user_location_city or "").strip()
    country = (model_cfg.user_location_country or "").strip()
    if city and country:
        location = f"{city}, {country}"
    elif city or country:
        location = city or country
    else:
        location = preferred_locations.strip()
    return cleaned_query, location


async def _load_and_expand_ats_board(
    client: httpx.AsyncClient,
    parsed_ats: ParsedAtsUrl,
    company_hint: str | None,
    matched_query: str,
    all_queries: list[str],
    board_cache: dict[tuple[str, str], list[HydratedJob]],
    hydrated_by_key: dict[str, tuple[HydratedJob, str]],
) -> None:
    bkey = (parsed_ats.ats_type, parsed_ats.board_slug.lower())
    if bkey not in board_cache:
        try:
            board_cache[bkey] = await fetch_ats_board(
                client,
                parsed_ats.ats_type,
                parsed_ats.board_slug,
                company_hint or None,
            )
        except Exception:
            board_cache[bkey] = []

    board_jobs = board_cache[bkey]
    effective_queries = all_queries or [matched_query]

    for job in board_jobs:
        if parsed_ats.job_id and job.external_id == parsed_ats.job_id:
            hydrated_by_key.setdefault(job.dedupe_key, (job, matched_query))
            continue
        for q in effective_queries:
            if _query_terms_match_job(q, job):
                hydrated_by_key.setdefault(job.dedupe_key, (job, q))
                break


async def _hydrate_candidates(
    client: httpx.AsyncClient,
    raw_candidates: list[tuple[dict[str, str], str]],
    existing_keys: set[str],
    board_cache: dict[tuple[str, str], list[HydratedJob]],
    all_queries: list[str] | None = None,
) -> dict[str, tuple[HydratedJob, str]]:
    hydrated_by_key: dict[str, tuple[HydratedJob, str]] = {}
    seen_urls: set[str] = set()
    queries = all_queries or []
    board_lock = asyncio.Lock()
    sem = asyncio.Semaphore(6)

    async def _process_one(cand: dict[str, str], matched_query: str) -> None:
        url = cand["url"]
        if is_excluded_web_url(url):
            return

        parsed_ats = parse_ats_url(url)
        if parsed_ats:
            if parsed_ats.ats_type == "google" and parsed_ats.job_id:
                async with sem:
                    try:
                        gjob = await fetch_google_careers_job(client, parsed_ats.job_id)
                    except Exception:
                        gjob = None
                if gjob:
                    hydrated_by_key.setdefault(gjob.dedupe_key, (gjob, matched_query))
                return
            if parsed_ats.ats_type == "workday" and parsed_ats.job_id:
                async with sem:
                    try:
                        wjob = await fetch_workday_job(
                            client,
                            parsed_ats.board_slug,
                            parsed_ats.job_id,
                            cand.get("company") or None,
                        )
                    except Exception:
                        wjob = None
                if wjob:
                    hydrated_by_key.setdefault(wjob.dedupe_key, (wjob, matched_query))
                return
            async with board_lock:
                await _load_and_expand_ats_board(
                    client,
                    parsed_ats,
                    cand.get("company") or None,
                    matched_query,
                    queries,
                    board_cache,
                    hydrated_by_key,
                )
            return

        known = infer_known_ats_from_url(url)
        if known:
            known_ats, known_company = known
            async with board_lock:
                await _load_and_expand_ats_board(
                    client,
                    known_ats,
                    known_company,
                    matched_query,
                    queries,
                    board_cache,
                    hydrated_by_key,
                )
            return

        if url in existing_keys:
            return

        async with sem:
            web_res = await hydrate_web_job_url(
                client,
                url,
                fallback_company=cand.get("company", ""),
                fallback_title=cand.get("title", ""),
                fallback_location=cand.get("location", ""),
            )
        if web_res.embedded_ats:
            async with board_lock:
                for emb in web_res.embedded_ats[:2]:
                    await _load_and_expand_ats_board(
                        client,
                        emb,
                        cand.get("company") or None,
                        matched_query,
                        queries,
                        board_cache,
                        hydrated_by_key,
                    )
        elif web_res.job:
            hydrated_by_key.setdefault(web_res.job.dedupe_key, (web_res.job, matched_query))

    unique_tasks: list[tuple[dict[str, str], str]] = []
    for cand, matched_query in raw_candidates:
        url = cand["url"]
        if url in seen_urls:
            continue
        seen_urls.add(url)
        unique_tasks.append((cand, matched_query))

    await asyncio.gather(*[_process_one(c, mq) for c, mq in unique_tasks])
    return hydrated_by_key



def _save_screened_job(
    db: Database,
    job: HydratedJob,
    matched_query: str,
    res: dict[str, Any],
    s_cost: float,
    s_tok: int,
):
    raw_score = res.get("quick_score")
    score = (
        round(float(raw_score), 1)
        if isinstance(raw_score, (int, float)) and 0 <= float(raw_score) <= 10
        else None
    )
    flags_raw = res.get("flags")
    flags = (
        [str(f).strip() for f in flags_raw if str(f).strip()][:5]
        if isinstance(flags_raw, list)
        else []
    )
    return db.insert_discovered_job(
        dedupe_key=job.dedupe_key,
        source_type=job.source_type,
        board_slug=job.board_slug,
        external_id=job.external_id,
        company=str(res.get("company") or "").strip() or job.company,
        title=str(res.get("title") or "").strip() or job.title,
        location=str(res.get("location") or "").strip() or job.location,
        remote_policy=job.remote_policy or str(res.get("remote_policy") or "").strip(),
        salary=job.salary or str(res.get("salary") or "").strip(),
        url=job.url,
        description=job.description,
        quick_score=score,
        one_line_summary=str(res.get("one_line_summary") or "").strip(),
        flags=flags,
        matched_query=matched_query,
        screening_cost=s_cost,
        screening_tokens=s_tok,
    )


async def run_discovery_scan(
    db: Database,
    *,
    trigger: str = "manual",
) -> AsyncIterator[dict[str, Any]]:
    api_key = get_openrouter_api_key()
    if not api_key:
        raise RuntimeError(
            "OPENROUTER_API_KEY is not configured. Add it to .env before running discovery."
        )

    settings = db.get_settings()
    cfg = settings.discovery
    queries = [q.strip() for q in cfg.queries if q.strip()]
    watchlist = [w for w in db.list_watchlist_companies() if w.enabled]
    if not queries and not watchlist:
        raise RuntimeError("Add at least one search query or pinned company before scanning.")

    run = db.create_discovery_run(trigger=trigger)
    yield {"type": "run_started", "run": run.model_dump()}

    stats = {
        "queries_run": 0,
        "candidates_found": 0,
        "new_jobs_added": 0,
        "jobs_screened": 0,
        "total_cost": 0.0,
        "total_tokens": 0,
    }
    existing_keys = db.get_existing_dedupe_keys()
    board_cache: dict[tuple[str, str], list[HydratedJob]] = {}
    timeout = httpx.Timeout(connect=15.0, read=90.0, write=15.0, pool=15.0)

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            raw_candidates: list[tuple[dict[str, str], str]] = []
            for q in queries:
                yield {"type": "status", "status": f"Searching ATS boards for {q}..."}
                cands, c_cost, c_tok = await search_job_candidates(
                    client,
                    api_key=api_key,
                    query=q,
                    model=cfg.screening_model,
                    max_results=cfg.max_results_per_query,
                    allowed_domains=ATS_DOMAINS,
                )
                stats["total_cost"] += c_cost
                stats["total_tokens"] += c_tok
                stats["queries_run"] += 1
                raw_candidates.extend((c, q) for c in cands)

                if cfg.include_workday:
                    yield {"type": "status", "status": f"Searching Workday boards for {q}..."}
                    wd_cands, wd_cost, wd_tok = await search_job_candidates(
                        client,
                        api_key=api_key,
                        query=q,
                        model=cfg.screening_model,
                        max_results=cfg.max_results_per_query,
                        allowed_domains=WORKDAY_SEARCH_DOMAINS,
                    )
                    stats["total_cost"] += wd_cost
                    stats["total_tokens"] += wd_tok
                    stats["queries_run"] += 1
                    raw_candidates.extend((c, q) for c in wd_cands)

                if cfg.include_science_boards:
                    yield {"type": "status", "status": f"Searching chemistry & science boards for {q}..."}
                    sci_cands, sci_cost, sci_tok = await search_job_candidates(
                        client,
                        api_key=api_key,
                        query=q,
                        model=cfg.screening_model,
                        max_results=cfg.max_results_per_query,
                        allowed_domains=SCIENCE_BOARD_DOMAINS,
                    )
                    stats["total_cost"] += sci_cost
                    stats["total_tokens"] += sci_tok
                    stats["queries_run"] += 1
                    raw_candidates.extend((c, q) for c in sci_cands)

                if cfg.include_broad_web:
                    yield {"type": "status", "status": f"Searching Google for career pages ({q})..."}
                    try:
                        broad, b_cost, b_tok = await search_job_candidates(
                            client,
                            api_key=api_key,
                            query=q,
                            model=cfg.screening_model,
                            max_results=max(5, cfg.max_results_per_query // 2),
                            engine="native",
                            user_location_city=settings.model_config_settings.user_location_city,
                            user_location_country=settings.model_config_settings.user_location_country,
                        )
                    except Exception:
                        broad, b_cost, b_tok = await search_job_candidates(
                            client,
                            api_key=api_key,
                            query=q,
                            model=cfg.screening_model,
                            max_results=max(5, cfg.max_results_per_query // 2),
                            engine="exa",
                            excluded_domains=EXCLUDED_WEB_DOMAINS,
                        )
                    stats["total_cost"] += b_cost
                    stats["total_tokens"] += b_tok
                    stats["queries_run"] += 1
                    raw_candidates.extend((c, q) for c in broad)

            stats["candidates_found"] = len(raw_candidates)
            yield {
                "type": "status",
                "status": f"Found {len(raw_candidates)} links. Verifying & expanding ATS boards...",
            }

            hydrated_by_key = await _hydrate_candidates(
                client,
                raw_candidates,
                existing_keys,
                board_cache,
                all_queries=queries,
            )

            if cfg.include_google_careers and queries:
                yield {"type": "status", "status": "Searching Google & DeepMind Careers..."}
                seen_google_queries: set[tuple[str, str]] = set()
                for q in queries:
                    gq, gloc = _build_google_careers_params(
                        q,
                        cfg,
                        settings.model_config_settings,
                        settings.preferences.preferred_locations,
                    )
                    if not gq or (gq, gloc) in seen_google_queries:
                        continue
                    seen_google_queries.add((gq, gloc))
                    try:
                        gjobs = await fetch_google_careers_jobs(
                            client,
                            query=gq,
                            location=gloc,
                            max_pages=2,
                        )
                    except Exception:
                        gjobs = []
                    stats["queries_run"] += 1
                    stats["candidates_found"] += len(gjobs)
                    for gjob in gjobs:
                        if any(_query_terms_match_job(qq, gjob) for qq in queries):
                            hydrated_by_key.setdefault(gjob.dedupe_key, (gjob, q))

            for comp in watchlist:
                yield {"type": "status", "status": f"Checking pinned board: {comp.name}..."}
                bkey = (comp.ats_type, comp.board_slug.lower())
                if comp.ats_type in ("workday", "smartrecruiters") and queries:
                    seen_terms: list[str] = []
                    for q in queries:
                        term = _extract_board_search_text(q, cfg)
                        if term and term.lower() not in [t.lower() for t in seen_terms]:
                            seen_terms.append(term)

                    async def _fetch_term(term: str) -> list[HydratedJob]:
                        try:
                            return await fetch_ats_board(
                                client,
                                comp.ats_type,
                                comp.board_slug,
                                comp.name,
                                search_text=term,
                            )
                        except Exception:
                            return []

                    batches = await asyncio.gather(*[_fetch_term(t) for t in seen_terms[:4]])
                    collected: list[HydratedJob] = []
                    seen_ids: set[str] = set()
                    for batch in batches:
                        for job in batch:
                            if job.dedupe_key not in seen_ids:
                                seen_ids.add(job.dedupe_key)
                                collected.append(job)
                    board_cache[bkey] = collected
                elif bkey not in board_cache:
                    try:
                        board_cache[bkey] = await fetch_ats_board(
                            client, comp.ats_type, comp.board_slug, comp.name
                        )
                    except Exception:
                        board_cache[bkey] = []
                for job in board_cache[bkey]:
                    if not queries or any(_query_terms_match_job(q, job) for q in queries):
                        hydrated_by_key.setdefault(job.dedupe_key, (job, f"Pinned: {comp.name}"))

            to_screen: list[tuple[HydratedJob, str]] = []
            for key, (job, mq) in hydrated_by_key.items():
                if key in existing_keys or job.url in existing_keys:
                    db.touch_discovered_job(key)
                    continue
                if not passes_local_filter(job, cfg):
                    continue
                to_screen.append((job, mq))

            yield {
                "type": "status",
                "status": f"Screening {len(to_screen)} new live roles against your CV...",
            }

            sem = asyncio.Semaphore(4)

            async def _screen_one(job: HydratedJob, mq: str):
                async with sem:
                    try:
                        res, cost, tok = await screen_job_with_llm(
                            client, api_key=api_key, job=job, settings=settings
                        )
                        return job, mq, res, cost, tok
                    except Exception:
                        return job, mq, {}, 0.0, 0

            for coro in asyncio.as_completed([_screen_one(j, mq) for j, mq in to_screen]):
                job, mq, res, s_cost, s_tok = await coro
                stats["total_cost"] += s_cost
                stats["total_tokens"] += s_tok
                stats["jobs_screened"] += 1
                saved_job = _save_screened_job(db, job, mq, res, s_cost, s_tok)
                stats["new_jobs_added"] += 1
                yield {"type": "job_added", "job": saved_job.model_dump()}

        finished = db.finish_discovery_run(run.id, status="completed", **stats)
        yield {"type": "run_completed", "run": finished.model_dump()}
    except Exception as exc:
        failed = db.finish_discovery_run(run.id, status="failed", error_message=str(exc), **stats)
        yield {"type": "run_failed", "run": failed.model_dump(), "message": str(exc)}
