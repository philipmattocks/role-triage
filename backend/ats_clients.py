from __future__ import annotations

import asyncio
import html
import json
import re
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx

ATS_DOMAINS = [
    "jobs.ashbyhq.com",
    "boards.greenhouse.io",
    "job-boards.greenhouse.io",
    "job-boards.eu.greenhouse.io",
    "jobs.lever.co",
    "jobs.smartrecruiters.com",
]

WORKDAY_SEARCH_DOMAINS = [
    "myworkdayjobs.com",
]

SCIENCE_BOARD_DOMAINS = [
    "jobs.chemistryworld.com",
    "jobs.thechemicalengineer.com",
    "jobs.newscientist.com",
    "biospace.com",
    "srgtalent.com",
    "ckgroup.co.uk",
    "cypartners.co.uk",
    "hyperec.com",
]

EXCLUDED_WEB_DOMAINS = [
    "linkedin.com",
    "indeed.com",
    "glassdoor.com",
    "glassdoor.co.uk",
    "ziprecruiter.com",
    "simplyhired.com",
    "jooble.org",
    "adzuna.co.uk",
    "reed.co.uk",
    "totaljobs.com",
    "monster.co.uk",
]

# Well-known company career domains that mask an official public ATS board
KNOWN_CUSTOM_CAREER_BOARDS: dict[str, tuple[str, str, str]] = {
    "openai.com": ("ashby", "openai", "OpenAI"),
    "anthropic.com": ("greenhouse", "anthropic", "Anthropic"),
    "mistral.ai": ("ashby", "mistral", "Mistral AI"),
    "cohere.com": ("ashby", "cohere", "Cohere"),
    "perplexity.ai": ("ashby", "perplexity", "Perplexity"),
    "modal.com": ("ashby", "modal", "Modal"),
    "lovable.dev": ("ashby", "lovable", "Lovable"),
    "synthesia.io": ("lever", "synthesia", "Synthesia"),
    "elevenlabs.io": ("ashby", "elevenlabs", "ElevenLabs"),
    "wayve.ai": ("greenhouse", "wayve", "Wayve"),
}

_EMBEDDED_ATS_RE = re.compile(
    r"https?://(?:jobs\.ashbyhq\.com|boards\.greenhouse\.io|job-boards\.greenhouse\.io|"
    r"boards\.eu\.greenhouse\.io|job-boards\.eu\.greenhouse\.io|jobs\.lever\.co|jobs\.eu\.lever\.co|"
    r"jobs\.smartrecruiters\.com|"
    r"[a-z0-9-]+\.wd\d+\.myworkdayjobs\.com)/[^\s\"'<>)\]]+",
    re.IGNORECASE,
)

_WORKDAY_HOST_RE = re.compile(r"^([a-z0-9-]+)\.(wd\d+)\.myworkdayjobs\.com$", re.IGNORECASE)
_WORKDAY_LOCALE_RE = re.compile(r"^[a-z]{2}(?:-[A-Z]{2})?$")


def is_excluded_web_url(url: str) -> bool:
    parsed = urlparse(url.strip())
    host = parsed.netloc.lower().removeprefix("www.")
    if not host:
        return True
    if any(host == dom or host.endswith(f".{dom}") for dom in EXCLUDED_WEB_DOMAINS):
        return True
    path = parsed.path.lower().rstrip("/")
    # Skip employer profile/directory pages & category search pages on science boards/recruiters
    if "/employer/" in path or "/expertise/" in path or "/clients/our-candidates/" in path:
        return True
    if host == "jobs.chemistryworld.com" and path.startswith("/jobs/"):
        return True
    if host == "jobs.thechemicalengineer.com" and (path == "/jobs" or path.startswith("/jobs/")):
        return True
    if host == "biospace.com" and "/job/" not in path:
        return True
    return False


def extract_embedded_ats_urls(raw_html: str) -> list[ParsedAtsUrl]:
    """Find Ashby, Greenhouse, or Lever job/board URLs embedded in a career or aggregator page."""
    found: list[ParsedAtsUrl] = []
    seen: set[tuple[str, str, str | None]] = set()
    for match in _EMBEDDED_ATS_RE.findall(raw_html or ""):
        cleaned = html.unescape(match).rstrip(".,;:/\"'")
        parsed = parse_ats_url(cleaned)
        if parsed:
            key = (parsed.ats_type, parsed.board_slug.lower(), parsed.job_id)
            if key not in seen:
                seen.add(key)
                found.append(parsed)
    # Sort specific job links before board-only links
    found.sort(key=lambda p: (0 if p.job_id else 1))
    return found


def infer_known_ats_from_url(url: str) -> tuple[ParsedAtsUrl, str] | None:
    """Resolve known masked career pages (e.g. openai.com/careers/...) to their real ATS board."""
    parsed = urlparse(url.strip())
    host = parsed.netloc.lower().removeprefix("www.")
    if host == "deepmind.google" or host.endswith(".deepmind.google"):
        return ParsedAtsUrl(ats_type="google", board_slug="deepmind", job_id=None), "Google DeepMind"
    for domain, (ats_type, slug, company) in KNOWN_CUSTOM_CAREER_BOARDS.items():
        if host == domain or host.endswith(f".{domain}"):
            return ParsedAtsUrl(ats_type=ats_type, board_slug=slug, job_id=None), company
    return None


@dataclass
class ParsedAtsUrl:
    ats_type: str  # "ashby" | "greenhouse" | "lever" | "google"
    board_slug: str
    job_id: str | None = None


@dataclass
class HydratedJob:
    dedupe_key: str
    source_type: str
    board_slug: str | None
    external_id: str | None
    company: str
    title: str
    location: str
    remote_policy: str
    salary: str
    url: str
    description: str


class _HtmlTextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._parts: list[str] = []
        self._in_title = False
        self.page_title = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in ("script", "style", "noscript", "svg"):
            self._skip_depth += 1
        elif t == "title":
            self._in_title = True
        elif t in ("p", "div", "br", "li", "h1", "h2", "h3", "h4", "section", "tr"):
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("script", "style", "noscript", "svg") and self._skip_depth > 0:
            self._skip_depth -= 1
        elif t == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        if self._in_title:
            self.page_title += data
        else:
            self._parts.append(data)

    def get_text(self) -> str:
        raw = html.unescape("".join(self._parts))
        lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in raw.splitlines()]
        cleaned = "\n".join(ln for ln in lines if ln)
        return re.sub(r"\n{3,}", "\n\n", cleaned).strip()


def html_to_text(raw_html: str) -> tuple[str, str]:
    parser = _HtmlTextExtractor()
    parser.feed(raw_html or "")
    return parser.page_title.strip(), parser.get_text()


def canonicalize_url(url: str) -> str:
    parsed = urlparse(url.strip())
    scheme = parsed.scheme or "https"
    netloc = parsed.netloc.lower()
    path = parsed.path.rstrip("/")
    # Keep gh_jid for Greenhouse embedded links
    qs = parse_qs(parsed.query)
    if "gh_jid" in qs and qs["gh_jid"]:
        return f"{scheme}://{netloc}{path}?gh_jid={qs['gh_jid'][0]}"
    return f"{scheme}://{netloc}{path}"


def parse_ats_url(url: str) -> ParsedAtsUrl | None:
    parsed = urlparse(url.strip())
    host = parsed.netloc.lower()
    parts = [p for p in parsed.path.split("/") if p]
    qs = parse_qs(parsed.query)

    if host == "jobs.ashbyhq.com" and len(parts) >= 1:
        slug = parts[0]
        job_id = parts[1] if len(parts) >= 2 and parts[1] != "application" else None
        return ParsedAtsUrl(ats_type="ashby", board_slug=slug, job_id=job_id)

    if host in (
        "boards.greenhouse.io",
        "job-boards.greenhouse.io",
        "boards.eu.greenhouse.io",
        "job-boards.eu.greenhouse.io",
    ):
        if len(parts) >= 1:
            slug = parts[0]
            job_id: str | None = None
            if len(parts) >= 3 and parts[1] == "jobs":
                job_id = parts[2]
            elif "gh_jid" in qs and qs["gh_jid"]:
                job_id = qs["gh_jid"][0]
            return ParsedAtsUrl(ats_type="greenhouse", board_slug=slug, job_id=job_id)

    if host in ("jobs.lever.co", "jobs.eu.lever.co") and len(parts) >= 1:
        slug = parts[0]
        job_id = parts[1] if len(parts) >= 2 and parts[1] != "apply" else None
        return ParsedAtsUrl(ats_type="lever", board_slug=slug, job_id=job_id)

    if host == "jobs.smartrecruiters.com" and len(parts) >= 1:
        slug = parts[0]
        job_id = None
        if len(parts) >= 2:
            m = re.match(r"^(\d+)", parts[1])
            job_id = m.group(1) if m else parts[1]
        return ParsedAtsUrl(ats_type="smartrecruiters", board_slug=slug, job_id=job_id)

    wd_match = _WORKDAY_HOST_RE.match(host)
    if wd_match and len(parts) >= 1:
        tenant, wd_num = wd_match.group(1).lower(), wd_match.group(2).lower()
        idx = 1 if len(parts) >= 2 and _WORKDAY_LOCALE_RE.match(parts[0]) else 0
        if idx < len(parts):
            site = parts[idx]
            board_slug = f"{tenant}.{wd_num}/{site}"
            job_id = None
            if "job" in parts[idx + 1 :]:
                j_pos = parts.index("job", idx + 1)
                if j_pos + 1 < len(parts):
                    job_id = "/".join(parts[j_pos + 1 :])
            return ParsedAtsUrl(ats_type="workday", board_slug=board_slug, job_id=job_id)

    clean_host = host.removeprefix("www.")
    if clean_host == "careers.google.com" or (
        clean_host == "google.com" and parsed.path.startswith("/about/careers")
    ):
        job_id: str | None = None
        if "results" in parts:
            idx = parts.index("results")
            if idx + 1 < len(parts):
                m = re.match(r"^(\d+)", parts[idx + 1])
                if m:
                    job_id = m.group(1)
        return ParsedAtsUrl(ats_type="google", board_slug="google", job_id=job_id)

    return None


def _pretty_company_from_slug(slug: str) -> str:
    base = slug.split("/", 1)[0].split(".", 1)[0]
    words = re.split(r"[-_]+", base.strip())
    return " ".join(w.capitalize() if w.islower() else w for w in words if w) or slug



async def fetch_ashby_board(
    client: httpx.AsyncClient,
    board_slug: str,
    company_name: str | None = None,
) -> list[HydratedJob]:
    url = f"https://api.ashbyhq.com/posting-api/job-board/{board_slug}?includeCompensation=true"
    resp = await client.get(url)
    if resp.status_code != 200:
        return []
    data = resp.json()
    jobs_raw = data.get("jobs") or []
    comp_name = company_name or _pretty_company_from_slug(board_slug)
    results: list[HydratedJob] = []
    for j in jobs_raw:
        if j.get("isListed") is False:
            continue
        jid = str(j.get("id") or "")
        title = (j.get("title") or "").strip()
        if not title or not jid:
            continue
        location = (j.get("location") or "").strip()
        secondary = j.get("secondaryLocations") or []
        if secondary and isinstance(secondary, list):
            extra_locs = [
                s.get("location", "") if isinstance(s, dict) else str(s) for s in secondary
            ]
            extra_locs = [x for x in extra_locs if x and x != location]
            if extra_locs:
                location = ", ".join([location, *extra_locs]) if location else ", ".join(extra_locs)
        workplace = (j.get("workplaceType") or "").strip()
        if not workplace and j.get("isRemote"):
            workplace = "Remote"
        comp = j.get("compensation") or {}
        salary = ""
        if isinstance(comp, dict):
            salary = (
                comp.get("compensationTierSummary")
                or comp.get("scrapeableCompensationSalarySummary")
                or ""
            )
        desc = (j.get("descriptionPlain") or "").strip()
        if not desc and j.get("descriptionHtml"):
            _, desc = html_to_text(j["descriptionHtml"])
        job_url = j.get("jobUrl") or f"https://jobs.ashbyhq.com/{board_slug}/{jid}"
        results.append(
            HydratedJob(
                dedupe_key=f"ashby:{board_slug}:{jid}",
                source_type="ashby",
                board_slug=board_slug,
                external_id=jid,
                company=comp_name,
                title=title,
                location=location,
                remote_policy=workplace,
                salary=str(salary).strip(),
                url=canonicalize_url(job_url),
                description=desc[:20000],
            )
        )
    return results


async def fetch_greenhouse_board(
    client: httpx.AsyncClient,
    board_slug: str,
    company_name: str | None = None,
) -> list[HydratedJob]:
    url = f"https://boards-api.greenhouse.io/v1/boards/{board_slug}/jobs?content=true"
    resp = await client.get(url)
    if resp.status_code != 200:
        return []
    data = resp.json()
    jobs_raw = data.get("jobs") or []
    comp_name = company_name or _pretty_company_from_slug(board_slug)
    results: list[HydratedJob] = []
    for j in jobs_raw:
        jid = str(j.get("id") or "")
        title = (j.get("title") or "").strip()
        if not title or not jid:
            continue
        loc_obj = j.get("location") or {}
        location = (loc_obj.get("name") or "").strip() if isinstance(loc_obj, dict) else ""
        raw_html = j.get("content") or ""
        _, desc = html_to_text(html.unescape(raw_html))
        job_url = j.get("absolute_url") or f"https://boards.greenhouse.io/{board_slug}/jobs/{jid}"
        results.append(
            HydratedJob(
                dedupe_key=f"greenhouse:{board_slug}:{jid}",
                source_type="greenhouse",
                board_slug=board_slug,
                external_id=jid,
                company=comp_name,
                title=title,
                location=location,
                remote_policy="",
                salary="",
                url=canonicalize_url(job_url),
                description=desc[:20000],
            )
        )
    return results


async def fetch_lever_board(
    client: httpx.AsyncClient,
    board_slug: str,
    company_name: str | None = None,
) -> list[HydratedJob]:
    url = f"https://api.lever.co/v0/postings/{board_slug}?mode=json"
    resp = await client.get(url)
    if resp.status_code != 200:
        return []
    jobs_raw = resp.json()
    if not isinstance(jobs_raw, list):
        return []
    comp_name = company_name or _pretty_company_from_slug(board_slug)
    results: list[HydratedJob] = []
    for j in jobs_raw:
        jid = str(j.get("id") or "")
        title = (j.get("text") or "").strip()
        if not title or not jid:
            continue
        cats = j.get("categories") or {}
        location = (cats.get("location") or "").strip() if isinstance(cats, dict) else ""
        workplace = (j.get("workplaceType") or "").strip()
        salary = ""
        sal_range = j.get("salaryRange") or {}
        if isinstance(sal_range, dict) and (sal_range.get("min") or sal_range.get("max")):
            cur = sal_range.get("currency") or ""
            lo = sal_range.get("min") or ""
            hi = sal_range.get("max") or ""
            salary = f"{cur} {lo}-{hi}".strip()
        desc_parts = [j.get("descriptionPlain") or ""]
        for lst in j.get("lists") or []:
            if isinstance(lst, dict):
                heading = lst.get("text") or ""
                _, body = html_to_text(lst.get("content") or "")
                if heading or body:
                    desc_parts.append(f"{heading}\n{body}".strip())
        if j.get("additionalPlain"):
            desc_parts.append(j["additionalPlain"])
        desc = "\n\n".join(p.strip() for p in desc_parts if p and p.strip())
        job_url = j.get("hostedUrl") or f"https://jobs.lever.co/{board_slug}/{jid}"
        results.append(
            HydratedJob(
                dedupe_key=f"lever:{board_slug}:{jid}",
                source_type="lever",
                board_slug=board_slug,
                external_id=jid,
                company=comp_name,
                title=title,
                location=location,
                remote_policy=workplace,
                salary=salary,
                url=canonicalize_url(job_url),
                description=desc[:20000],
            )
        )
    return results


_GOOGLE_CAREERS_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
    )
}


def _extract_google_af_data(raw_html: str, key: str) -> Any:
    """Extract JSON payload from Google's AF_initDataCallback({key: 'ds:...', ... data:[...]})."""
    pattern = re.compile(
        rf"AF_initDataCallback\(\{{\s*key:\s*'{re.escape(key)}'.*?data:",
        re.DOTALL,
    )
    m = pattern.search(raw_html or "")
    if not m:
        return None
    decoder = json.JSONDecoder()
    try:
        payload, _ = decoder.raw_decode(raw_html, m.end())
        return payload
    except json.JSONDecodeError:
        return None


def _parse_google_job_item(item: Any) -> HydratedJob | None:
    if not isinstance(item, list) or len(item) < 11:
        return None
    jid = str(item[0] or "").strip()
    title = str(item[1] or "").strip()
    if not jid or not title:
        return None

    raw_company = str(item[7] or "").strip() if len(item) > 7 and item[7] else "Google"
    company = "Google DeepMind" if raw_company.lower() == "deepmind" else raw_company

    locations: list[str] = []
    if len(item) > 9 and isinstance(item[9], list):
        for loc_entry in item[9]:
            if isinstance(loc_entry, list) and loc_entry and loc_entry[0]:
                loc_str = str(loc_entry[0]).strip()
                if loc_str and loc_str not in locations:
                    locations.append(loc_str)
    location = "; ".join(locations)

    def _html_field(idx: int) -> str:
        if len(item) <= idx or not isinstance(item[idx], list) or len(item[idx]) < 2:
            return ""
        raw_val = item[idx][1]
        if not raw_val:
            return ""
        _, txt = html_to_text(str(raw_val))
        return txt

    sections: list[str] = []
    about = _html_field(10)
    if about:
        sections.append(about)
    responsibilities = _html_field(3)
    if responsibilities:
        sections.append(f"Responsibilities\n{responsibilities}")
    qualifications = _html_field(4)
    if qualifications:
        sections.append(f"Qualifications\n{qualifications}")
    notes = _html_field(15)
    if notes:
        sections.append(notes)

    description = "\n\n".join(sections).strip()
    board_slug = "deepmind" if company == "Google DeepMind" else "google"
    job_url = f"https://www.google.com/about/careers/applications/jobs/results/{jid}"

    return HydratedJob(
        dedupe_key=f"google:{jid}",
        source_type="google",
        board_slug=board_slug,
        external_id=jid,
        company=company,
        title=title,
        location=location,
        remote_policy="",
        salary="",
        url=job_url,
        description=description[:20000],
    )


async def fetch_google_careers_jobs(
    client: httpx.AsyncClient,
    *,
    query: str = "",
    location: str = "",
    max_pages: int = 2,
) -> list[HydratedJob]:
    """Fetch open roles directly from Google Careers (includes Google & Google DeepMind)."""
    results: list[HydratedJob] = []
    seen_ids: set[str] = set()
    base_url = "https://www.google.com/about/careers/applications/jobs/results/"

    for page in range(1, max(1, max_pages) + 1):
        params: dict[str, Any] = {}
        if query.strip():
            params["q"] = query.strip()
        if location.strip():
            params["location"] = location.strip()
        if page > 1:
            params["page"] = page

        resp = await client.get(
            base_url,
            params=params,
            follow_redirects=True,
            headers=_GOOGLE_CAREERS_HEADERS,
        )
        if resp.status_code != 200:
            break

        data = _extract_google_af_data(resp.text, "ds:1")
        if not isinstance(data, list) or not data or not isinstance(data[0], list):
            break

        jobs_raw = data[0]
        if not jobs_raw:
            break

        for item in jobs_raw:
            parsed = _parse_google_job_item(item)
            if parsed and parsed.external_id and parsed.external_id not in seen_ids:
                seen_ids.add(parsed.external_id)
                results.append(parsed)

        total_count = data[2] if len(data) > 2 and isinstance(data[2], int) else None
        page_size = data[3] if len(data) > 3 and isinstance(data[3], int) else 20
        if len(jobs_raw) < page_size or (total_count is not None and page * page_size >= total_count):
            break

    return results


async def fetch_google_careers_job(
    client: httpx.AsyncClient,
    job_id: str,
) -> HydratedJob | None:
    """Fetch a single Google/DeepMind role by numeric job ID."""
    url = f"https://www.google.com/about/careers/applications/jobs/results/{job_id}"
    resp = await client.get(url, follow_redirects=True, headers=_GOOGLE_CAREERS_HEADERS)
    if resp.status_code != 200:
        return None
    data = _extract_google_af_data(resp.text, "ds:0")
    if isinstance(data, list) and data:
        return _parse_google_job_item(data[0])
    return None


def _parse_workday_slug(board_slug: str) -> tuple[str, str, str] | None:
    """Split 'tenant.wd3/SiteName' into (tenant, wd_num, site)."""
    if "/" not in board_slug:
        return None
    host_part, site = board_slug.split("/", 1)
    if "." not in host_part or not site:
        return None
    tenant, wd_num = host_part.split(".", 1)
    if not tenant or not wd_num:
        return None
    return tenant, wd_num, site


async def fetch_workday_job(
    client: httpx.AsyncClient,
    board_slug: str,
    external_path: str,
    company_name: str | None = None,
) -> HydratedJob | None:
    """Fetch a single Workday posting via the public CXS JSON endpoint."""
    parts = _parse_workday_slug(board_slug)
    if not parts:
        return None
    tenant, wd_num, site = parts
    clean_path = external_path.strip("/")
    if not clean_path.startswith("job/"):
        clean_path = f"job/{clean_path}"
    api_url = f"https://{tenant}.{wd_num}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/{clean_path}"
    resp = await client.get(
        api_url,
        headers={**_GOOGLE_CAREERS_HEADERS, "Accept": "application/json"},
    )
    if resp.status_code != 200:
        return None
    try:
        data = resp.json()
    except ValueError:
        return None
    info = data.get("jobPostingInfo")
    if not isinstance(info, dict):
        return None

    title = str(info.get("title") or "").strip()
    if not title:
        return None
    jid = str(info.get("jobReqId") or info.get("id") or clean_path).strip()
    location = str(info.get("location") or "").strip()
    extra_locs = info.get("additionalLocations") or []
    if isinstance(extra_locs, list):
        extras = [str(x).strip() for x in extra_locs if str(x).strip() and str(x).strip() != location]
        if extras:
            location = ", ".join([location, *extras[:4]]) if location else ", ".join(extras[:5])

    workplace = str(info.get("remoteType") or "").strip()
    raw_html = str(info.get("jobDescription") or "")
    _, desc = html_to_text(html.unescape(raw_html))
    job_url = str(info.get("externalUrl") or "").strip() or (
        f"https://{tenant}.{wd_num}.myworkdayjobs.com/{site}/{clean_path}"
    )
    comp_name = (
        company_name
        or str((data.get("hiringOrganization") or {}).get("name") or "").strip()
        or _pretty_company_from_slug(board_slug)
    )
    return HydratedJob(
        dedupe_key=f"workday:{board_slug.lower()}:{jid}",
        source_type="workday",
        board_slug=board_slug,
        external_id=jid,
        company=comp_name,
        title=title,
        location=location,
        remote_policy=workplace,
        salary="",
        url=canonicalize_url(job_url),
        description=desc[:20000],
    )


async def fetch_workday_board(
    client: httpx.AsyncClient,
    board_slug: str,
    company_name: str | None = None,
    *,
    search_text: str = "",
    limit: int = 20,
    max_hydrate: int = 12,
) -> list[HydratedJob]:
    """Search a Workday CXS job board and hydrate matching postings."""
    parts = _parse_workday_slug(board_slug)
    if not parts:
        return []
    tenant, wd_num, site = parts
    api_url = f"https://{tenant}.{wd_num}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs"
    payload = {
        "appliedFacets": {},
        "limit": min(max(1, limit), 20),
        "offset": 0,
        "searchText": search_text.strip(),
    }
    resp = await client.post(
        api_url,
        json=payload,
        headers={
            **_GOOGLE_CAREERS_HEADERS,
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
    )
    if resp.status_code != 200:
        return []
    try:
        data = resp.json()
    except ValueError:
        return []
    postings = data.get("jobPostings") or []
    if not isinstance(postings, list):
        return []

    comp_name = company_name or _pretty_company_from_slug(board_slug)
    sem = asyncio.Semaphore(6)

    async def _hydrate_posting(p: dict[str, Any]) -> HydratedJob | None:
        ext_path = str(p.get("externalPath") or "").strip()
        if not ext_path:
            return None
        async with sem:
            try:
                hydrated = await fetch_workday_job(client, board_slug, ext_path, comp_name)
                if hydrated:
                    return hydrated
            except Exception:
                pass
        title = str(p.get("title") or "").strip()
        if not title:
            return None
        loc = str(p.get("locationsText") or "").strip()
        bullets = p.get("bulletFields") or []
        req_id = str(bullets[0]).strip() if isinstance(bullets, list) and bullets else ext_path.strip("/")
        job_url = f"https://{tenant}.{wd_num}.myworkdayjobs.com/{site}/{ext_path.lstrip('/')}"
        return HydratedJob(
            dedupe_key=f"workday:{board_slug.lower()}:{req_id}",
            source_type="workday",
            board_slug=board_slug,
            external_id=req_id,
            company=comp_name,
            title=title,
            location=loc,
            remote_policy=str(p.get("remoteType") or "").strip(),
            salary="",
            url=canonicalize_url(job_url),
            description=f"{title}\n{loc}".strip(),
        )

    valid_postings = [p for p in postings[:max_hydrate] if isinstance(p, dict)]
    hydrated_items = await asyncio.gather(*[_hydrate_posting(p) for p in valid_postings])
    return [item for item in hydrated_items if item is not None]


async def fetch_smartrecruiters_board(
    client: httpx.AsyncClient,
    board_slug: str,
    company_name: str | None = None,
    *,
    query: str = "",
    limit: int = 25,
) -> list[HydratedJob]:
    """Fetch open roles from SmartRecruiters public Posting API."""
    base_url = f"https://api.smartrecruiters.com/v1/companies/{board_slug}/postings"
    params: dict[str, Any] = {"limit": min(max(1, limit), 100)}
    if query.strip():
        params["q"] = query.strip()
    resp = await client.get(base_url, params=params)
    if resp.status_code != 200:
        return []
    try:
        data = resp.json()
    except ValueError:
        return []
    items = data.get("content") or []
    if not isinstance(items, list):
        return []

    comp_name = company_name or _pretty_company_from_slug(board_slug)
    sem = asyncio.Semaphore(6)

    async def _hydrate_sr(item: dict[str, Any]) -> HydratedJob | None:
        jid = str(item.get("id") or "").strip()
        title = str(item.get("name") or "").strip()
        if not jid or not title:
            return None
        loc_obj = item.get("location") or {}
        loc_bits = [
            str(loc_obj.get(k) or "").strip()
            for k in ("city", "region", "country")
            if isinstance(loc_obj, dict) and loc_obj.get(k)
        ]
        location = ", ".join(loc_bits)
        workplace = "Remote" if isinstance(loc_obj, dict) and loc_obj.get("remote") else ""
        if isinstance(loc_obj, dict) and loc_obj.get("hybrid"):
            workplace = "Hybrid"

        desc = ""
        ref_url = str(item.get("ref") or f"{base_url}/{jid}")
        async with sem:
            try:
                d_resp = await client.get(ref_url)
                if d_resp.status_code == 200:
                    detail = d_resp.json()
                    sections = ((detail.get("jobAd") or {}).get("sections") or {})
                    parts_txt: list[str] = []
                    for sec_key in ("companyDescription", "jobDescription", "qualifications", "additionalInformation"):
                        sec = sections.get(sec_key)
                        if isinstance(sec, dict) and sec.get("text"):
                            _, txt = html_to_text(html.unescape(str(sec["text"])))
                            if txt:
                                heading = str(sec.get("title") or "").strip()
                                parts_txt.append(f"{heading}\n{txt}".strip() if heading else txt)
                    desc = "\n\n".join(parts_txt)
            except Exception:
                pass

        job_url = f"https://jobs.smartrecruiters.com/{board_slug}/{jid}"
        return HydratedJob(
            dedupe_key=f"smartrecruiters:{board_slug.lower()}:{jid}",
            source_type="smartrecruiters",
            board_slug=board_slug,
            external_id=jid,
            company=comp_name,
            title=title,
            location=location,
            remote_policy=workplace,
            salary="",
            url=canonicalize_url(job_url),
            description=desc[:20000],
        )

    valid_items = [item for item in items[:20] if isinstance(item, dict)]
    hydrated_sr = await asyncio.gather(*[_hydrate_sr(item) for item in valid_items])
    return [item for item in hydrated_sr if item is not None]


async def fetch_ats_board(
    client: httpx.AsyncClient,
    ats_type: str,
    board_slug: str,
    company_name: str | None = None,
    *,
    search_text: str = "",
) -> list[HydratedJob]:
    if ats_type == "ashby":
        return await fetch_ashby_board(client, board_slug, company_name)
    if ats_type == "greenhouse":
        return await fetch_greenhouse_board(client, board_slug, company_name)
    if ats_type == "lever":
        return await fetch_lever_board(client, board_slug, company_name)
    if ats_type == "workday":
        return await fetch_workday_board(client, board_slug, company_name, search_text=search_text)
    if ats_type == "smartrecruiters":
        return await fetch_smartrecruiters_board(client, board_slug, company_name, query=search_text)
    if ats_type == "google":
        query = "DeepMind" if board_slug.lower() == "deepmind" else search_text
        return await fetch_google_careers_jobs(client, query=query, max_pages=3)
    return []


_JSONLD_SCRIPT_RE = re.compile(
    r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>([\s\S]*?)</script>',
    re.IGNORECASE,
)


def extract_job_posting_jsonld(raw_html: str) -> dict[str, str] | None:
    """Extract schema.org JobPosting fields from <script type='application/ld+json'> blocks."""
    for block in _JSONLD_SCRIPT_RE.findall(raw_html or ""):
        cleaned = block.strip()
        if not cleaned:
            continue
        try:
            data = json.loads(cleaned)
        except json.JSONDecodeError:
            continue
        items: list[Any] = []
        if isinstance(data, list):
            items.extend(data)
        elif isinstance(data, dict):
            if isinstance(data.get("@graph"), list):
                items.extend(data["@graph"])
            items.append(data)

        for item in items:
            if not isinstance(item, dict):
                continue
            item_type = item.get("@type")
            types = item_type if isinstance(item_type, list) else [item_type]
            if not any(str(t).lower() == "jobposting" for t in types if t):
                continue

            title = str(item.get("title") or "").strip()
            raw_desc = str(item.get("description") or "").strip()
            _, desc = html_to_text(html.unescape(raw_desc))
            if not desc or len(desc) < 120:
                continue

            org = item.get("hiringOrganization")
            company = ""
            if isinstance(org, dict):
                company = str(org.get("name") or "").strip()
            elif isinstance(org, str):
                company = org.strip()

            locations: list[str] = []
            raw_locs = item.get("jobLocation")
            loc_list = raw_locs if isinstance(raw_locs, list) else ([raw_locs] if raw_locs else [])
            for loc in loc_list:
                if isinstance(loc, dict):
                    addr = loc.get("address")
                    if isinstance(addr, dict):
                        bits = [
                            str(addr.get(k) or "").strip()
                            for k in ("addressLocality", "addressRegion", "addressCountry")
                            if addr.get(k)
                        ]
                        loc_str = ", ".join(bits)
                        if loc_str and loc_str not in locations:
                            locations.append(loc_str)
                    elif isinstance(addr, str) and addr.strip():
                        locations.append(addr.strip())
            location = "; ".join(locations)

            remote_policy = ""
            if str(item.get("jobLocationType") or "").upper() == "TELECOMMUTE":
                remote_policy = "Remote"

            salary = ""
            sal = item.get("baseSalary")
            if isinstance(sal, dict):
                cur = str(sal.get("currency") or "").strip()
                val = sal.get("value")
                if isinstance(val, dict):
                    lo = val.get("minValue") or val.get("value") or ""
                    hi = val.get("maxValue") or ""
                    if lo and hi:
                        salary = f"{cur} {lo}-{hi}".strip()
                    elif lo:
                        salary = f"{cur} {lo}".strip()

            return {
                "company": company,
                "title": title,
                "location": location,
                "remote_policy": remote_policy,
                "salary": salary,
                "description": desc,
            }
    return None


@dataclass
class WebHydrationResult:
    job: HydratedJob | None = None
    embedded_ats: list[ParsedAtsUrl] | None = None


async def hydrate_web_job_url(
    client: httpx.AsyncClient,
    url: str,
    fallback_company: str = "",
    fallback_title: str = "",
    fallback_location: str = "",
) -> WebHydrationResult:
    """Fetch a non-ATS careers page, check for redirects/embedded ATS links, and extract JD text."""
    try:
        resp = await client.get(
            url,
            follow_redirects=True,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
                )
            },
        )
    except Exception:
        return WebHydrationResult()
    if resp.status_code >= 400:
        return WebHydrationResult()

    final_url = canonicalize_url(str(resp.url))
    redirected_ats = parse_ats_url(final_url)
    if redirected_ats:
        return WebHydrationResult(embedded_ats=[redirected_ats])

    content_type = resp.headers.get("content-type", "").lower()
    if "html" not in content_type and "text" not in content_type:
        return WebHydrationResult()

    embedded = extract_embedded_ats_urls(resp.text)
    if embedded:
        return WebHydrationResult(embedded_ats=embedded)

    host = urlparse(final_url).netloc.lower().removeprefix("www.")
    jsonld = extract_job_posting_jsonld(resp.text)
    if jsonld:
        company = (
            jsonld["company"]
            or fallback_company.strip()
            or _pretty_company_from_slug(host.split(".")[0])
        )
        title = jsonld["title"] or fallback_title.strip() or "Open Role"
        return WebHydrationResult(
            job=HydratedJob(
                dedupe_key=f"web:{final_url}",
                source_type="web",
                board_slug=None,
                external_id=None,
                company=company,
                title=title[:140],
                location=jsonld["location"] or fallback_location.strip(),
                remote_policy=jsonld["remote_policy"],
                salary=jsonld["salary"],
                url=final_url,
                description=jsonld["description"][:20000],
            )
        )

    page_title, text = html_to_text(resp.text)
    if len(text) < 250:
        return WebHydrationResult()

    closed_markers = (
        "this position has been filled",
        "job is no longer available",
        "this job has expired",
        "position is closed",
        "no longer accepting applications",
    )
    lower_head = text[:1500].lower()
    if any(m in lower_head for m in closed_markers):
        return WebHydrationResult()

    host = urlparse(final_url).netloc.lower().removeprefix("www.")
    company = fallback_company.strip() or _pretty_company_from_slug(host.split(".")[0])
    title = fallback_title.strip() or page_title or "Open Role"

    return WebHydrationResult(
        job=HydratedJob(
            dedupe_key=f"web:{final_url}",
            source_type="web",
            board_slug=None,
            external_id=None,
            company=company,
            title=title[:140],
            location=fallback_location.strip(),
            remote_policy="",
            salary="",
            url=final_url,
            description=text[:20000],
        )
    )

