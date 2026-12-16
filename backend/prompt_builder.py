from __future__ import annotations

import re
from pathlib import Path
from backend.models import (
    AppSettings,
    ContextDoc,
    InterviewStage,
    PreferencesConfig,
    PursuitDetail,
    PursuitStudyTopic,
    VerdictType,
)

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


# ---------- Active Pursuit Prompts ----------


def build_pursuit_context(
    settings: AppSettings,
    pursuit: PursuitDetail,
    active_docs: list[ContextDoc] | None = None,
    *,
    include_positioning: bool = True,
    include_stages: bool = True,
) -> str:
    """Compile candidate CV, project notes, preferences, and pursuit role context."""
    sections: list[str] = []

    if settings.cv_markdown.strip():
        sections.append(f"--- CANDIDATE MASTER CV ---\n{settings.cv_markdown.strip()}")

    if (
        pursuit.tailored_cv_md.strip()
        and pursuit.tailored_cv_md.strip() != settings.cv_markdown.strip()
    ):
        sections.append(
            f"--- ROLE-TAILORED CV DRAFT ---\n{pursuit.tailored_cv_md.strip()}"
        )

    docs = [d for d in (active_docs or []) if d.content.strip()]
    if docs:
        doc_blocks: list[str] = [
            "--- CANDIDATE PROJECT DEEP-DIVES & EVIDENCE ---",
            (
                "Treat these project notes as verified first-hand candidate experience "
                "for STAR stories, architecture examples, and CV bullet improvements."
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
        sections.append(f"--- CANDIDATE PREFERENCES ---\n{prefs_text}")

    role_meta = [
        f"Company: {pursuit.company}",
        f"Role: {pursuit.role_title}",
        f"Pipeline Stage: {pursuit.stage}",
    ]
    if pursuit.location:
        role_meta.append(f"Location: {pursuit.location}")
    if pursuit.job_url:
        role_meta.append(f"Posting URL: {pursuit.job_url}")
    if pursuit.fit_score is not None:
        role_meta.append(f"Triage Fit Score: {pursuit.fit_score}/10")
    if pursuit.compensation_notes.strip():
        role_meta.append(f"Compensation Notes: {pursuit.compensation_notes.strip()}")
    if pursuit.contacts_notes.strip():
        role_meta.append(f"Contacts: {pursuit.contacts_notes.strip()}")

    sections.append("--- TARGET ROLE ---\n" + "\n".join(role_meta))

    if pursuit.job_description.strip():
        sections.append(f"--- JOB DESCRIPTION ---\n{pursuit.job_description.strip()}")

    if pursuit.triage_summary.strip():
        sections.append(f"--- INITIAL TRIAGE NOTES ---\n{pursuit.triage_summary.strip()}")

    if include_positioning and pursuit.positioning_md.strip():
        sections.append(f"--- CURRENT POSITIONING BRIEF ---\n{pursuit.positioning_md.strip()}")

    enabled_refs = [r for r in pursuit.references if r.enabled and (r.content.strip() or r.url.strip())]
    if enabled_refs:
        ref_blocks: list[str] = [
            "--- ROLE REFERENCE MATERIALS (HIRING MANAGER GUIDES, DOCS, LINKS) ---",
            "Use these role-specific guides, links, and reference materials to calibrate framing, terminology, and interview expectations.",
        ]
        for ref in enabled_refs:
            header = f"### {ref.title.strip()}"
            if ref.url.strip():
                header += f"\nURL: {ref.url.strip()}"
            body = ref.content.strip()
            if len(body) > 20000:
                body = body[:20000] + "\n\n[Truncated]"
            ref_blocks.append(f"{header}\n\n{body}" if body else header)
        sections.append("\n\n".join(ref_blocks))

    if include_stages and pursuit.stages:
        stage_lines: list[str] = []
        for st in pursuit.stages:
            block = [f"### {st.position + 1}. {st.name} ({st.stage_type} · {st.status})"]
            if st.scheduled_at:
                block.append(f"Scheduled: {st.scheduled_at}")
            if st.interviewer_info.strip():
                block.append(f"Interviewer / Format: {st.interviewer_info.strip()}")
            if st.debrief_notes_md.strip():
                block.append(f"Post-Interview Debrief:\n{st.debrief_notes_md.strip()}")
            stage_lines.append("\n".join(block))
        sections.append("--- INTERVIEW PIPELINE & DEBRIEFS ---\n" + "\n\n".join(stage_lines))

    return "\n\n".join(sections)




def _domain_phrase(settings: AppSettings) -> str:
    dom = (settings.candidate_domain or "").strip()
    return dom if dom else "experienced technical and scientific specialist"


def compile_pursuit_coach_prompt(
    settings: AppSettings,
    pursuit: PursuitDetail,
    active_docs: list[ContextDoc] | None = None,
) -> str:
    context = build_pursuit_context(settings, pursuit, active_docs)
    study_summary = ""
    if pursuit.study_topics:
        lines = [
            f"- **{t.title}** ({t.category}, priority: {t.priority}, confidence: {t.confidence})"
            + (f" — {t.why_it_matters}" if t.why_it_matters else "")
            for t in pursuit.study_topics
        ]
        study_summary = "\n\n--- STUDY TOPICS FOR THIS ROLE ---\n" + "\n".join(lines)

    return (
        "You are an expert career, CV, and technical interview coach helping the candidate "
        f"win the **{pursuit.role_title}** role at **{pursuit.company}**.\n\n"
        "Guidelines:\n"
        "- Be concrete, candid, and tailored to this exact JD and the candidate's real background.\n"
        "- Never invent experience or metrics not present in the CV or project deep-dive notes.\n"
        "- When bridging gaps (e.g. unfamiliar tools, domain standards, regulations, or methods), "
        "connect directly to adjacent verified experience from the candidate's CV and project notes "
        "and teach the mental models and practical tradeoffs clearly.\n"
        "- If asked to run a mock interview or quiz, ask ONE question at a time, wait for the candidate's "
        "response, then give specific, actionable feedback before moving to the next question.\n"
        "- Use web search/fetch when helpful for up-to-date company, product, or interviewer context.\n\n"
        f"{context}{study_summary}"
    )


def build_positioning_task_prompt(
    settings: AppSettings,
    pursuit: PursuitDetail,
    active_docs: list[ContextDoc] | None = None,
    extra_instruction: str = "",
) -> tuple[str, str]:
    context = build_pursuit_context(
        settings, pursuit, active_docs, include_positioning=False
    )
    system = (
        "You are a senior executive interview coach and technical positioning strategist. "
        "Create a sharp, practical Positioning & Narrative Brief for this specific role based strictly "
        "on the candidate's CV, project deep-dives, and the target JD. Use web search if needed to check "
        "company context, products, or recent news so the pitch feels genuinely informed."
    )
    user = (
        f"Build a **Positioning & Presentation Brief** for **{pursuit.role_title}** at **{pursuit.company}**.\n\n"
        "Include these clear markdown sections:\n"
        "1. **How to Present Yourself (Core Narrative & 2-Minute Pitch)**: Authentic \"Tell me about yourself\" arc connecting the candidate's academic/early career roots -> core hands-on achievements from the CV -> why this specific company and role.\n"
        "2. **Requirement -> Evidence Matrix**: Map the top 6-8 requirements in the JD directly to the candidate's strongest real evidence.\n"
        "3. **Relevant Example Projects & Story Hooks**: For the 3-4 best projects from the CV & Project Notes, give: *When to deploy this story*, *Key technical/execution points*, *Quantified impact*, and *What to emphasise for this JD*.\n"
        "4. **Honest Gaps & Bridge Strategy**: Where the JD asks for things not deeply covered on the CV, how to acknowledge honestly while bridging from adjacent strengths.\n"
        "5. **Differentiation & Seniority Signals**: How to stand out from generic candidates.\n"
    )
    if extra_instruction.strip():
        user += f"\nAdditional focus from candidate:\n{extra_instruction.strip()}\n"
    user += f"\n---\n\n{context}"
    return (system, user)


def build_cv_review_task_prompt(
    settings: AppSettings,
    pursuit: PursuitDetail,
    active_docs: list[ContextDoc] | None = None,
    extra_instruction: str = "",
) -> tuple[str, str]:
    context = build_pursuit_context(settings, pursuit, active_docs)
    system = (
        "You are an expert technical recruiter and hiring manager reviewing a candidate's CV against a specific JD. "
        "Be surgical, honest, and specific. Never suggest fabricating experience—only surface real experience from "
        "the candidate's CV and Project Deep-Dive Notes, or flag genuine gaps to address in cover notes/prep."
    )
    user = (
        f"Perform a **CV Gap Analysis & Tailoring Review** for **{pursuit.role_title}** at **{pursuit.company}**.\n\n"
        "Structure your response as:\n"
        "1. **First-Impression Fit (10-second scan)**: What lands immediately vs. what looks missing or buried.\n"
        "2. **Profile Summary Rewrite**: A tightened 3-4 line summary tailored specifically to this role.\n"
        "3. **High-Impact Bullet Rewrites**: 5-8 specific *Before -> After* bullet suggestions (plus verified details worth promoting from Project Notes).\n"
        "4. **Keyword & Signal Gaps**: Important terms/concepts from the JD that are missing—split into *(a) Can truthfully add/clarify now* vs. *(b) Genuine gap — address via interview prep*.\n"
        "5. **What to Trim or De-emphasize**: Older or less relevant details to shorten.\n"
    )
    if extra_instruction.strip():
        user += f"\nAdditional instructions:\n{extra_instruction.strip()}\n"
    user += f"\n---\n\n{context}"
    return (system, user)


def build_tailored_cv_task_prompt(
    settings: AppSettings,
    pursuit: PursuitDetail,
    active_docs: list[ContextDoc] | None = None,
    extra_instruction: str = "",
) -> tuple[str, str]:
    context = build_pursuit_context(settings, pursuit, active_docs)
    cv_review_block = ""
    if pursuit.cv_review_md.strip():
        cv_review_block = f"\n\n--- PRIOR CV REVIEW NOTES ---\n{pursuit.cv_review_md.strip()}"
    system = (
        "You are an expert technical CV writer. Produce a clean, ready-to-submit tailored CV in Markdown. "
        "Every claim, role, date, and metric MUST remain 100% truthful to the candidate's Master CV and verified "
        "Project Deep-Dive Notes—only reorder, sharpen phrasing, surface relevant verified details, and align terminology."
    )
    user = (
        f"Output ONLY the complete tailored CV in clean Markdown (no preamble or commentary before/after) "
        f"for **{pursuit.role_title}** at **{pursuit.company}**.\n"
        "Keep contact details, dates, company names, and education intact. Tailor the Profile Summary, "
        "relevant bullet emphasis, and skills/methods/tools ordering for maximum relevance to the JD."
    )
    if extra_instruction.strip():
        user += f"\n\nSpecific tailoring requests:\n{extra_instruction.strip()}"
    user += f"\n\n---\n\n{context}{cv_review_block}"
    return (system, user)


def build_cover_letter_task_prompt(
    settings: AppSettings,
    pursuit: PursuitDetail,
    active_docs: list[ContextDoc] | None = None,
    extra_instruction: str = "",
) -> tuple[str, str]:
    context = build_pursuit_context(settings, pursuit, active_docs)
    cv_review_block = ""
    if pursuit.cv_review_md.strip():
        cv_review_block = f"\n\n--- PRIOR CV REVIEW NOTES ---\n{pursuit.cv_review_md.strip()}"
    domain = _domain_phrase(settings)
    system = (
        "You are an expert career strategist and technical writer drafting a sharp, authentic, human-sounding "
        "cover letter. Every claim, project, role, and metric MUST remain 100% truthful to the candidate's CV and "
        "verified Project Deep-Dive Notes. Avoid generic AI clichés ('I am thrilled to apply', 'tapestry', 'testament', "
        "overly stiff corporate filler). Lead with substance, concrete shipped/experimental impact, and genuine alignment with the "
        "company's products, science, or customers. Use web search if helpful to verify current company context."
    )
    user = (
        f"Output ONLY the cover letter in clean Markdown (no meta-commentary before/after) for **{pursuit.role_title}** "
        f"at **{pursuit.company}**.\n\n"
        "Guidelines:\n"
        "- Concise, high-signal structure (~280–400 words unless instructed otherwise): brief header/salutation, "
        "strong hook on why this company/role, 2 focused body paragraphs connecting 2–3 concrete verified achievements "
        "(with metrics where available) to the core problems in the JD, and a crisp closing.\n"
        f"- Match tone to a credible {domain}—direct, clear, grounded in real hands-on delivery.\n"
        "- If the JD asks for something not deeply covered in the CV, focus on strongest genuine strengths and transferable "
        "delivery experience without exaggerating."
    )
    if extra_instruction.strip():
        user += f"\n\nSpecific cover letter requests:\n{extra_instruction.strip()}"
    user += f"\n\n---\n\n{context}{cv_review_block}"
    return (system, user)


def build_stage_prep_task_prompt(
    settings: AppSettings,
    pursuit: PursuitDetail,
    stage: InterviewStage,
    active_docs: list[ContextDoc] | None = None,
    extra_instruction: str = "",
) -> tuple[str, str]:
    context = build_pursuit_context(settings, pursuit, active_docs)
    prior_debriefs = [
        f"- **{s.name}** ({s.status}):\n{s.debrief_notes_md.strip()}"
        for s in pursuit.stages
        if s.id != stage.id and s.debrief_notes_md.strip()
    ]
    prior_block = (
        "\n\n--- PRIOR INTERVIEW STAGE DEBRIEFS (IMPORTANT SIGNAL) ---\n"
        + "\n\n".join(prior_debriefs)
        if prior_debriefs
        else ""
    )

    system = (
        "You are an expert interview preparation strategist. Prepare the candidate for a specific upcoming "
        "interview round. Use web search if helpful to research the company's interview process or interviewer background."
    )
    user = (
        f"Create a **Stage Prep Pack** for:\n"
        f"- **Company / Role:** {pursuit.company} — {pursuit.role_title}\n"
        f"- **Stage:** {stage.name} (Type: {stage.stage_type})\n"
        + (f"- **Scheduled:** {stage.scheduled_at}\n" if stage.scheduled_at else "")
        + (f"- **Interviewer / Format Notes:** {stage.interviewer_info}\n" if stage.interviewer_info else "")
        + "\nInclude:\n"
        "1. **What They Are Evaluating in This Round** (and any signals carried forward from prior stage debriefs).\n"
        "2. **Tailored Intro & Framing** for this specific interviewer/round.\n"
        "3. **Likely Questions & Strong Answer Outlines** (8-10 high-probability questions with bulleted answer structures using the candidate's real projects).\n"
        "4. **Probing Follow-Ups & Gap Defenses** (where interviewers may test depth and how to answer crisply).\n"
        "5. **Smart Questions to Ask Them** (4-5 insightful questions showing ownership and commercial/technical depth).\n"
    )
    if extra_instruction.strip():
        user += f"\nAdditional notes from candidate:\n{extra_instruction.strip()}\n"
    user += f"\n---\n\n{context}{prior_block}"
    return (system, user)



def build_study_topic_suggest_prompt(
    settings: AppSettings,
    pursuit: PursuitDetail,
    active_docs: list[ContextDoc] | None = None,
) -> tuple[str, str]:
    context = build_pursuit_context(settings, pursuit, active_docs)
    existing_titles = [t.title for t in pursuit.study_topics]
    system = (
        "You analyze a job description against a candidate's CV and project notes to identify the highest-leverage "
        "technical concepts, methodologies, regulatory/quality standards, or domain topics the candidate should study "
        "or brush up on so they can speak with confidence in interviews. Return ONLY valid JSON."
    )
    user = (
        f"Identify 4 to 6 high-value **Study & Brush-Up Topics** for **{pursuit.role_title}** at **{pursuit.company}**.\n"
        "Focus on: (a) important concepts, tools, or standards in the JD where the candidate has limited direct hands-on depth, "
        "and (b) core domain, experimental, or systems topics likely to be probed in interviews.\n"
        + (
            f"Avoid duplicating these existing topics: {', '.join(existing_titles)}\n"
            if existing_titles
            else ""
        )
        + '\nReturn ONLY a JSON array of objects with keys: "title", "category" (short domain-appropriate category label), '
        '"priority" ("high" | "medium" | "low"), and "why_it_matters" (1-2 concise sentences).\n\n'
        f"---\n\n{context}"
    )
    return (system, user)


def build_study_guide_task_prompt(
    settings: AppSettings,
    pursuit: PursuitDetail,
    topic: PursuitStudyTopic,
    active_docs: list[ContextDoc] | None = None,
    extra_instruction: str = "",
) -> tuple[str, str]:
    context = build_pursuit_context(settings, pursuit, active_docs)
    domain = _domain_phrase(settings)
    system = (
        f"You are a senior principal specialist and technical mentor teaching a {domain} "
        "who wants deep conceptual clarity and interview-ready fluency on a topic—not surface buzzwords, "
        "and not an academic textbook. Connect new concepts directly to what the candidate already knows from their CV."
    )
    user = (
        f"Create a comprehensive, interview-ready **Study & Concept Guide** on:\n"
        f"- **Topic:** {topic.title}\n"
        f"- **Category:** {topic.category}\n"
        + (f"- **Why it matters for this role:** {topic.why_it_matters}\n" if topic.why_it_matters else "")
        + f"- **Target Role:** {pursuit.role_title} at {pursuit.company}\n\n"
        "Structure the guide clearly in Markdown:\n"
        "1. **Core Mental Model & End-to-End Framework**: Explain how all the moving pieces fit together clearly and crisply.\n"
        "2. **Bridge From What You Already Know**: Explicitly map these concepts to the candidate's real background "
        "from their Master CV and Project Deep-Dive Notes so they can reason from first principles.\n"
        "3. **Key Concepts, Terminology & Design Choices**: Break down the essential building blocks, methods, metrics, or standards that practitioners actually care about.\n"
        "4. **Real-World Tradeoffs & Failure Modes (What Sounds Senior)**: Common failure modes, practical constraints/tradeoffs, and how you would diagnose, validate, or scale them.\n"
        "5. **Interview Questions & Confident Answer Frameworks**: 5-6 likely interview questions on this topic, including how to be candid about hands-on experience level while demonstrating sharp technical judgment.\n"
        "6. **Quick Pre-Interview Cheat Sheet**: 8-10 bullet takeaways to scan 10 minutes before the call.\n"
    )
    if extra_instruction.strip():
        user += f"\nSpecific request from candidate:\n{extra_instruction.strip()}\n"
    user += f"\n---\n\n{context}"
    return (system, user)
