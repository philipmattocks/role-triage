from __future__ import annotations

import html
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
    "jobs.lever.co",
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
    "deepmind.google": ("greenhouse", "deepmind", "Google DeepMind"),
    "synthesia.io": ("lever", "synthesia", "Synthesia"),
    "elevenlabs.io": ("ashby", "elevenlabs", "ElevenLabs"),
    "wayve.ai": ("greenhouse", "wayve", "Wayve"),
}

_EMBEDDED_ATS_RE = re.compile(
    r"https?://(?:jobs\.ashbyhq\.com|boards\.greenhouse\.io|job-boards\.greenhouse\.io|"
    r"boards\.eu\.greenhouse\.io|jobs\.lever\.co|jobs\.eu\.lever\.co)/[^\s\"'<>)\]]+",
    re.IGNORECASE,
)


def is_excluded_web_url(url: str) -> bool:
    host = urlparse(url.strip()).netloc.lower().removeprefix("www.")
    if not host:
        return True
    return any(host == dom or host.endswith(f".{dom}") for dom in EXCLUDED_WEB_DOMAINS)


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
    for domain, (ats_type, slug, company) in KNOWN_CUSTOM_CAREER_BOARDS.items():
        if host == domain or host.endswith(f".{domain}"):
            return ParsedAtsUrl(ats_type=ats_type, board_slug=slug, job_id=None), company
    return None


@dataclass
class ParsedAtsUrl:
    ats_type: str  # "ashby" | "greenhouse" | "lever"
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

    if host in ("boards.greenhouse.io", "job-boards.greenhouse.io", "boards.eu.greenhouse.io"):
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

    return None


def _pretty_company_from_slug(slug: str) -> str:
    words = re.split(r"[-_]+", slug.strip())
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


async def fetch_ats_board(
    client: httpx.AsyncClient,
    ats_type: str,
    board_slug: str,
    company_name: str | None = None,
) -> list[HydratedJob]:
    if ats_type == "ashby":
        return await fetch_ashby_board(client, board_slug, company_name)
    if ats_type == "greenhouse":
        return await fetch_greenhouse_board(client, board_slug, company_name)
    if ats_type == "lever":
        return await fetch_lever_board(client, board_slug, company_name)
    return []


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

