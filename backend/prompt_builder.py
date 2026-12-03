from __future__ import annotations

import re
from pathlib import Path
from backend.models import AppSettings, ContextDoc, PreferencesConfig, VerdictType

CV_MARKER = "--- MY CV ---"
PREFS_MARKER = "--- MY PREFERENCES ---"

WORK_MODE_LABELS = {
    "remote_only": "Remote only",
    "hybrid_or_remote": "Hybrid or remote",
    "avoid_onsite_only": "Avoid on-site only (open to remote or hybrid)",
    "flexible": "Flexible (remote, hybrid, or on-site)",
}


def parse_instructions_file(path: Path) -> tuple[str, str, str]:
    """Split INSTRUCTIONS.md into (base_instructions, cv_markdown, raw_preferences)."""
    if not path.exists():
        return ("", "", "")
    text = path.read_text(encoding="utf-8")

    base_instructions = text
    cv_markdown = ""
    raw_prefs = ""

    if CV_MARKER in text:
        before_cv, after_cv = text.split(CV_MARKER, 1)
        base_instructions = before_cv.strip()
        if PREFS_MARKER in after_cv:
            cv_part, prefs_part = after_cv.split(PREFS_MARKER, 1)
            cv_markdown = cv_part.strip()
            raw_prefs = prefs_part.strip()
        else:
            cv_markdown = after_cv.strip()
    elif PREFS_MARKER in text:
        before_prefs, prefs_part = text.split(PREFS_MARKER, 1)
        base_instructions = before_prefs.strip()
        raw_prefs = prefs_part.strip()

    return (base_instructions, cv_markdown, raw_prefs)


def build_preferences_block(prefs: PreferencesConfig) -> str:
    lines: list[str] = []

    work_label = WORK_MODE_LABELS.get(prefs.work_mode, prefs.work_mode)
    if prefs.work_mode in ("hybrid_or_remote", "avoid_onsite_only") and prefs.max_office_days is not None:
        lines.append(f"- Work arrangement: {work_label} (prefer max {prefs.max_office_days} days/week in office)")
    else:
        lines.append(f"- Work arrangement: {work_label}")

    if prefs.preferred_locations.strip():
        lines.append(f"- Preferred location(s): {prefs.preferred_locations.strip()}")
    if prefs.commute_notes.strip():
        lines.append(f"- Commute notes: {prefs.commute_notes.strip()}")

    salary_bits: list[str] = []
    if prefs.current_salary.strip():
        salary_bits.append(f"current {prefs.current_salary.strip()}")
    if prefs.target_salary_min.strip() and prefs.target_salary_ideal.strip():
        salary_bits.append(
            f"target range {prefs.target_salary_min.strip()} - {prefs.target_salary_ideal.strip()}"
        )
    elif prefs.target_salary_min.strip():
        salary_bits.append(f"minimum target {prefs.target_salary_min.strip()}")
    elif prefs.target_salary_ideal.strip():
        salary_bits.append(f"ideal target {prefs.target_salary_ideal.strip()}")

    if salary_bits:
        lines.append(f"- Compensation ({prefs.currency}): " + "; ".join(salary_bits))
    if prefs.salary_notes.strip():
        lines.append(f"- Compensation context: {prefs.salary_notes.strip()}")

    dealbreakers = [d.strip() for d in prefs.dealbreakers if d.strip()]
    if dealbreakers:
        lines.append("- Dealbreakers: " + "; ".join(dealbreakers))

    nice_to_haves = [n.strip() for n in prefs.nice_to_haves if n.strip()]
    if nice_to_haves:
        lines.append("- Strong positives / nice-to-haves: " + "; ".join(nice_to_haves))

    if prefs.extra_notes.strip():
        lines.append(f"- Additional notes: {prefs.extra_notes.strip()}")

    return "\n".join(lines)


def compile_system_prompt(settings: AppSettings, active_docs: list[ContextDoc] | None = None) -> str:
    sections: list[str] = []

    if settings.base_instructions.strip():
        sections.append(settings.base_instructions.strip())

    if settings.cv_markdown.strip():
        sections.append(f"--- MY CV ---\n{settings.cv_markdown.strip()}")

    docs = [d for d in (active_docs or []) if d.content.strip()]
    if docs:
        doc_blocks: list[str] = [
            "--- ADDITIONAL PROJECT & EXPERIENCE CONTEXT ---",
            (
                "Use these detailed project notes as supplemental evidence beyond the CV "
                "when evaluating CV match, identifying strong examples to highlight, or "
                "helping with interview/follow-up preparation."
            ),
        ]
        for doc in docs:
            header = f"### {doc.title.strip()}"
            if doc.description.strip():
                header += f"\n*{doc.description.strip()}*"
            doc_blocks.append(f"{header}\n\n{doc.content.strip()}")
        sections.append("\n\n".join(doc_blocks))

    prefs_text = build_preferences_block(settings.preferences)
    if prefs_text.strip():
        sections.append(f"--- MY PREFERENCES ---\n{prefs_text}")

    return "\n\n".join(sections)


def compose_initial_triage_message(
    recruiter_message: str = "",
    job_description: str = "",
    urls: list[str] | None = None,
    extra_note: str = "",
) -> str:
    parts: list[str] = []
    if recruiter_message.strip():
        parts.append(f"### Recruiter Message\n{recruiter_message.strip()}")
    if job_description.strip():
        parts.append(f"### Job Description\n{job_description.strip()}")
    clean_urls = [u.strip() for u in (urls or []) if u.strip()]
    if clean_urls:
        parts.append("### Reference URLs\n" + "\n".join(f"- {u}" for u in clean_urls))
    if extra_note.strip():
        parts.append(f"### Additional Context\n{extra_note.strip()}")

    if (
        len(parts) == 1
        and recruiter_message.strip()
        and not job_description.strip()
        and not clean_urls
        and not extra_note.strip()
    ):
        return recruiter_message.strip()

    return "\n\n".join(parts)


def extract_triage_metadata(markdown: str) -> dict[str, object]:
    """Best-effort extraction of verdict, fit score, role title, and company from a triage report."""
    result: dict[str, object] = {}

    score_patterns = [
        r"(?:fit\s*score|match\s*score|score)[^\n]{0,40}?(\d+(?:\.\d+)?)\s*/\s*10",
        r"\*\*(\d+(?:\.\d+)?)\s*/\s*10\*\*",
        r"\b(\d+(?:\.\d+)?)\s*/\s*10\b",
    ]
    for pattern in score_patterns:
        match = re.search(pattern, markdown, re.IGNORECASE)
        if match:
            try:
                val = float(match.group(1))
                if 0 <= val <= 10:
                    result["fit_score"] = val
                    break
            except ValueError:
                pass

    verdict_section = markdown
    v_idx = re.search(r"verdict", markdown, re.IGNORECASE)
    if v_idx:
        verdict_section = markdown[v_idx.start() : v_idx.start() + 600]

    verdict: VerdictType | None = None
    verdict_match = re.search(
        r"\b(Pursue|Ask\s+more|Decline)\b",
        verdict_section,
        re.IGNORECASE,
    )
    if verdict_match:
        raw_v = re.sub(r"\s+", " ", verdict_match.group(1)).strip().lower()
        if raw_v == "pursue":
            verdict = "Pursue"
        elif raw_v == "ask more":
            verdict = "Ask more"
        elif raw_v == "decline":
            verdict = "Decline"
    if verdict:
        result["verdict"] = verdict

    role_match = re.search(
        r"(?:^|\n)\s*[-*•]?\s*\*{0,2}(?:Role\s+)?Title\*{0,2}\s*:\s*\*{0,2}\s*([^\n]+)",
        markdown,
        re.IGNORECASE,
    )
    if role_match:
        raw_role = re.split(r"\s*[—–]\s+|\s*\(", role_match.group(1), maxsplit=1)[0]
        role_title = _clean_field(raw_role)
        if role_title and len(role_title) <= 100:
            result["role_title"] = role_title

    company_patterns = [
        r"(?:^|\n)\s*[-*•]?\s*\*{0,2}Company(?:\s+Name)?\*{0,2}\s*:\s*\*{0,2}\s*([^\n]+)",
        r"(?:Top\s+Candidate|Most\s+Likely|Best\s+Match)[^:\n]*:\s*\*{0,2}\s*([^\n]+)",
        r"COMPANY\s+IDENTIFICATION[\s\S]{0,400}?(?:^|\n)\s*(?:1\.|[-*•])\s*\*\*([^*\n]+?)\*\*",
    ]
    for pattern in company_patterns:
        c_match = re.search(pattern, markdown, re.IGNORECASE)
        if c_match:
            raw_company = c_match.group(1).strip()
            # If the company value starts with bold text like "**Zenithon** (legal entity: ...)", take that first bold span
            bold_lead = re.match(r"^\*\*([^*\n]+?)\*\*", raw_company)
            if bold_lead:
                raw_company = bold_lead.group(1)
            else:
                raw_company = re.split(r"\s*[—–(]|\s+-\s+", raw_company, maxsplit=1)[0]
            candidate = _clean_field(raw_company)
            if (
                candidate
                and len(candidate) <= 80
                and not re.search(
                    r"\b(not\s+named|unnamed|unknown|confidential|n/a|not\s+stated)\b",
                    candidate,
                    re.IGNORECASE,
                )
            ):
                result["company"] = candidate
                break

    return result


def _clean_field(value: str) -> str:
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", value)
    cleaned = cleaned.replace("`", "").replace("**", "").strip(" -–—:•*")
    return cleaned.strip()


def suggest_session_title(
    company: str | None,
    role_title: str | None,
    fallback_text: str,
) -> str:
    if company and role_title:
        return f"{company} — {role_title}"[:110]
    if role_title:
        return role_title[:110]
    if company:
        return company[:110]
    first_line = next((line.strip() for line in fallback_text.splitlines() if line.strip()), "New Triage")
    first_line = re.sub(r"^#+\s*", "", first_line)
    return (first_line[:70] + "…") if len(first_line) > 70 else first_line
