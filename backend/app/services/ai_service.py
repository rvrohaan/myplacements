import json
import re
from datetime import date, datetime
from typing import Optional

import anthropic

from app.core.config import settings
from app.services import ai_usage


def _get_client() -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)


async def generate_company_profile(company) -> str:
    client = _get_client()
    prompt = f"""Generate a comprehensive placement cell profile for the following company. Include hiring history insights, likely job roles, typical eligibility criteria, interview process, and student preparation tips.

Company Details:
- Name: {company.name}
- Sector: {company.sector or 'N/A'}
- Domain: {company.domain or 'N/A'}
- Location: {company.location or 'N/A'}
- Size: {company.size or 'N/A'}
- Products/Services: {company.products_services or 'N/A'}
- Salary Range: {company.salary_min or 'N/A'} - {company.salary_max or 'N/A'} LPA
- Preferred Branches: {company.preferred_branches or 'All'}
- Min CGPA: {company.min_cgpa or 'N/A'}

Provide a structured profile with sections: Company Overview, Hiring Pattern, Typical Roles, Eligibility Criteria, Interview Process, Preparation Tips."""

    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1024,
        messages=[{"role": "user", "content": prompt}],
    )
    ai_usage.record(message, "company.profile")
    return _response_text(message)


async def generate_student_gap_report(student, company_id: Optional[int], db) -> str:
    client = _get_client()

    company_context = ""
    if company_id:
        from app.models.company import Company
        company = db.query(Company).filter(Company.id == company_id).first()
        if company:
            company_context = f"""
Target Company:
- Name: {company.name}
- Domain: {company.domain or 'N/A'}
- Min CGPA: {company.min_cgpa or 'N/A'}
- Preferred Branches: {company.preferred_branches or 'All'}
- Salary: {company.salary_min or 'N/A'} - {company.salary_max or 'N/A'} LPA"""

    prompt = f"""Analyze this student's profile and generate a skill gap report with actionable improvement suggestions.

Student Profile:
- Branch: {student.branch}
- CGPA: {student.cgpa or 'N/A'}
- Backlogs: {student.backlogs}
- Skills: {student.skills or 'Not listed'}
- Certifications: {student.certifications or 'None'}
- Internships: {student.internships or 'None'}
- Projects: {student.projects or 'None'}
- Placement Status: {student.placement_status.value}
{company_context}

Provide: 1) Skill gaps identified, 2) Priority improvements, 3) Recommended certifications, 4) Interview preparation focus areas, 5) Resume improvement tips."""

    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1024,
        messages=[{"role": "user", "content": prompt}],
    )
    ai_usage.record(message, "student.gap_report")
    return _response_text(message)


async def draft_hr_email(company_name: str, hr_name: str, purpose: str, officer_name: str) -> str:
    client = _get_client()
    prompt = f"""Draft a professional placement outreach email.

Context:
- Company: {company_name}
- HR Contact: {hr_name}
- Purpose: {purpose}
- Placement Officer: {officer_name}

Write a concise, professional email suitable for a college placement cell to reach out to this HR contact."""

    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=512,
        messages=[{"role": "user", "content": prompt}],
    )
    ai_usage.record(message, "hr.email_draft")
    return _response_text(message)


async def generate_interview_questions(job_role: str, company_name: str, domain: str) -> list[str]:
    client = _get_client()
    prompt = f"""Generate 15 likely interview questions for:
- Job Role: {job_role}
- Company: {company_name}
- Domain: {domain}

Include technical, behavioural, and HR questions. Return as a numbered list."""

    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1024,
        messages=[{"role": "user", "content": prompt}],
    )
    ai_usage.record(message, "company.interview_questions")
    text = _response_text(message)
    lines = [l.strip() for l in text.split("\n") if l.strip() and l.strip()[0].isdigit()]
    return lines


def _extract_json(text: str):
    """Pull the first JSON array/object out of a model response, tolerating
    markdown code fences or surrounding prose."""
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    candidate = fenced.group(1) if fenced else text
    match = re.search(r"(\[.*\]|\{.*\})", candidate, re.DOTALL)
    if not match:
        raise ValueError("No JSON found in model response")
    return json.loads(match.group(1))


async def generate_interview_prep(job_role: str, company_name: str, domain: str) -> list[dict]:
    """Mock-interview questions paired with answer guidance, for the student
    practice view. Returns a list of {question, answer} dicts."""
    client = _get_client()
    prompt = f"""Generate 12 likely interview questions WITH model answer guidance for a student preparing for:
- Job Role: {job_role}
- Company: {company_name}
- Domain: {domain}

Mix technical, behavioural, and HR questions. For each, give concise answer guidance
(key points the student should cover, ~2-4 sentences; for behavioural questions suggest a STAR-style structure).

Return ONLY a JSON array, no prose, in this exact shape:
[{{"question": "...", "answer": "..."}}, ...]"""

    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=2048,
        messages=[{"role": "user", "content": prompt}],
    )
    ai_usage.record(message, "interview.prep")
    data = _extract_json(_response_text(message))
    # Keep only well-formed pairs.
    return [
        {"question": str(item["question"]), "answer": str(item["answer"])}
        for item in data
        if isinstance(item, dict) and item.get("question") and item.get("answer")
    ]


async def generate_exam_questions(job_role: Optional[str], company_name: str, domain: str) -> list[dict]:
    """Mock screening-exam MCQs for the written/online test rounds held before
    interviews. With no job_role, produces the company's GENERAL screening paper
    (e.g. TCS NQT / Infosys aptitude style). Returns {category, question,
    options, correct_index, explanation} dicts."""
    client = _get_client()
    if job_role:
        target = f"""Generate 15 multiple-choice questions for a mock placement screening examination
(the online/written aptitude test round held BEFORE the interviews) for:
- Job Role: {job_role}
- Company: {company_name}
- Domain: {domain}

Mix categories the way campus screening tests do:
- Quantitative Aptitude (~4)
- Logical Reasoning (~4)
- Verbal Ability (~3)
- Technical fundamentals for the role/domain (~4)"""
    else:
        target = f"""Generate 15 multiple-choice questions for a mock GENERAL placement screening examination
(the standardized online aptitude test the company gives ALL applicants before any role-specific rounds) for:
- Company: {company_name}
- Domain: {domain}

If this company runs a well-known standardized campus test (e.g. TCS NQT, Infosys aptitude test,
Wipro NLTH, Accenture cognitive assessment), model the sections, question style and difficulty on
that pattern and name the categories after its sections. Otherwise use the typical campus screening mix:
- Quantitative Aptitude (~5)
- Logical Reasoning (~5)
- Verbal Ability (~4)
- Basic computer/programming fundamentals (~1), only if this company screens for them"""

    prompt = f"""{target}

Each question must have exactly 4 options, exactly one correct answer, and a 1-2 sentence
explanation of why that answer is correct.

Return ONLY a JSON array, no prose, in this exact shape:
[{{"category": "Quantitative Aptitude", "question": "...", "options": ["...", "...", "...", "..."], "correct_index": 0, "explanation": "..."}}, ...]"""

    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=4096,
        messages=[{"role": "user", "content": prompt}],
    )
    ai_usage.record(message, "exam.paper")
    data = _extract_json(_response_text(message))
    out: list[dict] = []
    for item in data:
        if not isinstance(item, dict) or not item.get("question"):
            continue
        options = item.get("options")
        if not isinstance(options, list) or len(options) < 2:
            continue
        options = [str(o) for o in options]
        try:
            correct = int(item["correct_index"])
        except (KeyError, TypeError, ValueError):
            continue
        if not 0 <= correct < len(options):
            continue
        out.append(
            {
                "category": str(item.get("category") or "General"),
                "question": str(item["question"]),
                "options": options,
                "correct_index": correct,
                "explanation": str(item.get("explanation") or "").strip(),
            }
        )
    return out


async def parse_roster_sheet(grid: list[list]) -> list[dict]:
    """Fallback parser for a round roster whose columns we couldn't identify
    deterministically. Hands the raw grid (first row = headers) to Claude and
    asks for a normalized list of {roll_number, name, status, ctc}."""
    client = _get_client()
    prompt = f"""You are parsing a spreadsheet of students for ONE interview round of a campus placement drive.
For each student row identify their roll/registration number, name, whether they PASSED this round, and any offered CTC/package (in LPA) if a column for it exists.

The sheet (the first row is the header row):
{json.dumps(grid, indent=2, default=str)}

Rules:
- roll_number: the student's roll / registration / enrolment number, as a string. Required — skip any row without one.
- name: full name if present, else null.
- status: "passed" if the row shows the student cleared/passed/was selected/qualified; "failed" if rejected/failed/not cleared; "absent" if the student did not turn up / was a no-show / withdrew; null if the sheet only lists who appeared with no outcome column.
- ctc: the package as a number in LPA if such a column exists for that row, else null.

Return ONLY a JSON array, no prose, in this exact shape:
[{{"roll_number": "...", "name": "...", "status": "passed", "ctc": 12.5}}, ...]"""

    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=4096,
        messages=[{"role": "user", "content": prompt}],
    )
    ai_usage.record(message, "training.roster_parse")
    data = _extract_json(_response_text(message))
    out: list[dict] = []
    for item in data:
        if not isinstance(item, dict) or not item.get("roll_number"):
            continue
        status = item.get("status")
        ctc = item.get("ctc")
        try:
            ctc = float(ctc) if ctc not in (None, "") else None
        except (TypeError, ValueError):
            ctc = None
        out.append(
            {
                "roll_number": str(item["roll_number"]).strip(),
                "name": str(item["name"]).strip() if item.get("name") else None,
                "status": str(status).strip().lower() if status else None,
                "ctc": ctc,
            }
        )
    return out


async def review_resume(student) -> str:
    """AI resume review from the student's structured profile (spec §5)."""
    client = _get_client()
    prompt = f"""You are a placement-cell career coach reviewing a student's resume content.
Base your review on the structured profile below (treat it as the resume's substance).

Student Profile:
- Branch: {student.branch}
- CGPA: {student.cgpa or 'N/A'}
- Backlogs: {student.backlogs}
- Skills: {student.skills or 'Not listed'}
- Certifications: {student.certifications or 'None'}
- Internships: {student.internships or 'None'}
- Projects: {student.projects or 'None'}
- Placement Preference: {student.placement_preference or 'N/A'}

Provide a structured review with sections:
1) Overall impression, 2) Strengths, 3) Gaps & red flags,
4) Section-by-section suggestions (skills, projects, internships, certifications),
5) Concrete rewrite examples (turn weak bullet points into strong, quantified ones),
6) Top 3 priorities before applying."""

    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1024,
        messages=[{"role": "user", "content": prompt}],
    )
    ai_usage.record(message, "resume.review")
    return _response_text(message)


async def draft_escalation_reply(
    escalation_note: str,
    highlights: Optional[str],
    blockers: Optional[str],
    officer_name: str,
    leader_name: str,
) -> str:
    """A first draft of leadership's answer to an escalation raised in a daily update.

    Deliberately short and decisive: this is a reply an officer reads on their
    phone, and it is a starting point the leader edits before sending, not a
    message that goes out on its own.
    """
    client = _get_client()
    prompt = f"""You are helping {leader_name}, who leads placements at an Indian
engineering college, reply to an escalation raised by {officer_name}, one of their
placement officers, in today's daily update.

The escalation:
{escalation_note}

What else the officer reported today:
- Highlights: {highlights or 'nothing recorded'}
- Blockers: {blockers or 'nothing recorded'}

Draft the reply. Requirements:
- One or two sentences, under 40 words.
- Give a clear direction or decision, and name the next action.
- Plain, direct, collegial - the way a senior colleague answers on a busy day.
- No greeting, no sign-off, no preamble. Return only the reply text itself.
- Do not invent facts, dates, names or numbers that are not in the escalation.
- If the escalation genuinely cannot be decided without more information, ask the
  one specific question that would unblock it."""

    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=200,
        messages=[{"role": "user", "content": prompt}],
    )
    ai_usage.record(message, "daily_update.escalation_reply")
    return _response_text(message).strip()


# ---------------------------------------------------------------------------
# Opportunity scan
#
# The one call in this file that reaches outside Anthropic: it hands Claude the
# server-side web_search / web_fetch tools and asks for job and internship
# postings from the last 24 hours. Everything runs on Anthropic's side, so the
# backend still has no scraper, no HTTP client for job boards, and nothing that
# breaks the day a job site changes its markup.
#
# Two things make this call shaped differently from the rest of the file:
#   * it is a plain `def`, not `async def`. The SDK calls here are blocking, and
#     a search turn can run a minute - long enough that awaiting it on the event
#     loop would stall every other request. Callers run it in a threadpool.
#   * a server-tool turn can stop with `stop_reason == "pause_turn"` partway
#     through, which has to be resumed or the answer is silently truncated.
# ---------------------------------------------------------------------------

# Student-company matching (Module 6). Sonnet is the right point on the curve
# here: the task is bounded — read a role and weight a short list of skills —
# and it runs on a button press a placement officer may hit repeatedly.
MATCH_MODEL = "claude-sonnet-5"


async def infer_role_skill_profile(
    *,
    company_name: str,
    sector: Optional[str],
    domain: Optional[str],
    role_title: Optional[str],
    stated_skills: list[str],
    past_hire_skills: list[str],
    notes: Optional[str] = None,
) -> dict:
    """Which skills matter for this role, and how much.

    This is the only part of matching that is not arithmetic, and it is
    deliberately narrow: it returns weights, which the deterministic scorer in
    services/matching.py then applies. It never sees the student list and never
    ranks anybody — so it cannot quietly become the thing that decides who is
    shortlisted, and the weights it produces are shown to the user first.

    Returns ``{"skills": [{"skill", "weight", "why"}], "summary": str}``.
    Weights are 0-1. Raises nothing the caller must handle beyond the usual API
    errors; a malformed reply yields an empty skill list, and the caller falls
    back to the stated skills weighted equally.
    """
    client = _get_client()
    stated = ", ".join(stated_skills) if stated_skills else "none recorded"
    past = ", ".join(past_hire_skills) if past_hire_skills else "no past hires on record"
    prompt = f"""A college placement cell is shortlisting students for a campus role.
Decide which skills actually matter for it, and how much each one counts.

Company: {company_name}
Sector: {sector or 'not recorded'}
Domain: {domain or 'not recorded'}
Role: {role_title or 'general hiring, role not specified'}
Skills the placement cell recorded for this role: {stated}
Skills commonly listed by students this company has hired before: {past}
Notes on file: {(notes or 'none')[:500]}

Rules:
- Include every skill the placement cell recorded, even if you would weight it low.
- You may add skills that are genuinely standard for this role and sector, but no more
  than four additions, and only ones a final-year Indian engineering student could
  plausibly list on a CV.
- Weight 1.0 means essential, 0.1 means marginal.
- Keep each "why" to one short clause.
- Do not invent skills to pad the list. Fewer, well-chosen skills is a better answer.

Return ONLY a JSON object, no prose:
{{"summary": "one sentence on what this company looks for",
  "skills": [{{"skill": "python", "weight": 0.9, "why": "core to the stack"}}]}}"""

    message = client.messages.create(
        model=MATCH_MODEL,
        max_tokens=1024,
        messages=[{"role": "user", "content": prompt}],
    )
    ai_usage.record(message, "matching.role_skills")
    # Not content[0]: this model returns a thinking block ahead of its answer, so
    # indexing the first block reads a ThinkingBlock and raises. Join the text
    # blocks instead — the same reason the job scan uses this helper.
    text = "\n".join(_text_blocks(message.content))
    if not text:
        return {"skills": [], "summary": ""}
    data = _extract_json(text)
    if not isinstance(data, dict):
        return {"skills": [], "summary": ""}

    skills = []
    for item in data.get("skills") or []:
        if not isinstance(item, dict) or not item.get("skill"):
            continue
        try:
            weight = float(item.get("weight", 0.5))
        except (TypeError, ValueError):
            weight = 0.5
        skills.append({
            "skill": str(item["skill"]).strip().lower(),
            # Clamp rather than trust: a weight of 40 would silently dominate
            # every other component of the score.
            "weight": max(0.05, min(weight, 1.0)),
            "why": str(item.get("why") or "").strip(),
        })
    return {"skills": skills, "summary": str(data.get("summary") or "").strip()}


JOB_SCAN_MODEL = "claude-opus-5"
# Hard ceilings on the billable part. Web search is charged per search on top of
# tokens, so the cost of one scan is bounded by these two numbers.
JOB_SCAN_MAX_SEARCHES = 12
JOB_SCAN_MAX_FETCHES = 5
# The server-side sampling loop pauses roughly every 10 iterations.
JOB_SCAN_MAX_CONTINUATIONS = 3
# A broad scan runs a dozen searches and routinely takes three to five
# minutes, so the SDK's ten-minute default is left roughly intact rather
# than cutting a search short that was about to return.
JOB_SCAN_TIMEOUT_SECONDS = 600.0

# Links printed by the search-filtering code the tools run for themselves.
_URL_RE = re.compile(r"https?://[^\s\"'<>\)\]]+")


class ScanUnavailable(RuntimeError):
    """The scan could not run - no key, or the search itself failed.

    Distinct from "the scan ran and found nothing", which is a normal result.
    """


def _response_text(message) -> str:
    """Every text block of a reply, joined.

    Never ``content[0].text``: a model with extended thinking puts a
    ThinkingBlock first, and indexing the first block then raises
    AttributeError — which is what broke student matching when it moved to
    Sonnet 5. For a reply that is a single text block this returns exactly the
    same string, so it is safe everywhere.
    """
    return "\n".join(_text_blocks(message.content))


def _text_blocks(content) -> list[str]:
    return [
        b.text for b in content
        if getattr(b, "type", None) == "text" and getattr(b, "text", "")
    ]


def _parse_lead_json(content) -> list:
    """Read the JSON array out of a tool-using response.

    The final answer is usually the last text block, but commentary between tool
    calls arrives as text too, so try the blocks newest-first and take the first
    one that parses. A greedy scan over the whole concatenation would happily
    swallow a stray bracket from that commentary.
    """
    for text in reversed(_text_blocks(content)):
        try:
            data = _extract_json(text)
        except (ValueError, json.JSONDecodeError):
            continue
        if isinstance(data, list):
            return data
        if isinstance(data, dict) and isinstance(data.get("leads"), list):
            return data["leads"]
    return []


def _result_urls(content) -> tuple[set, int]:
    """Every URL the model was actually shown, and how many searches it ran.

    Server-tool failures do not raise: a result block's ``content`` is a list on
    success and an error object on failure, so the shape has to be checked
    before it is walked.

    These tool versions filter results dynamically, which means some searches run
    inside the code-execution sandbox and come back as stdout rather than as a
    search-result block. Plain stdout is scraped for links too - without that,
    perfectly real postings would be flagged unverified purely because of how the
    model chose to fetch them. Encrypted results stay opaque, so the flag can
    still be a false alarm; it warns, it never drops a lead.
    """
    urls: set = set()
    searches = 0

    def collect(item):
        url = getattr(item, "url", None)
        if url is None and isinstance(item, dict):
            url = item.get("url")
        if url:
            urls.add(str(url))

    for block in content:
        kind = getattr(block, "type", None)
        if kind == "server_tool_use":
            if getattr(block, "name", None) in ("web_search", "web_fetch"):
                searches += 1
        elif kind == "web_search_tool_result":
            results = getattr(block, "content", None)
            if isinstance(results, list):
                for item in results:
                    collect(item)
        elif kind == "web_fetch_tool_result":
            result = getattr(block, "content", None)
            if result is not None and not isinstance(result, list):
                collect(result)
        elif kind == "code_execution_tool_result":
            result = getattr(block, "content", None)
            stdout = getattr(result, "stdout", None)
            if stdout:
                urls.update(_URL_RE.findall(stdout))
    return urls, searches


def _clean(value, limit: int) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.lower() in {"n/a", "na", "none", "unknown", "null"}:
        return None
    return text[:limit]


def _parse_posted_date(value) -> Optional[date]:
    text = _clean(value, 32)
    if not text:
        return None
    try:
        return datetime.strptime(text[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _build_scan_prompt(
    *,
    branches: list,
    known_companies: list,
    limit: int,
    today: date,
) -> str:
    known = ", ".join(known_companies[:80]) or "nothing yet"
    disciplines = ", ".join(branches) or "the usual engineering branches"
    return f"""You are scouting fresher hiring for a group of Indian engineering colleges.
Today is {today.isoformat()}.

Search the web for job and internship openings **posted or refreshed in the last 24 hours**
that an engineering placement cell would want to know about.

What matters here:
- Fresher, entry-level and campus-hire roles, and internships open to current students.
- Openings anywhere in India, and remote ones. **Do not narrow by city.** Campus hiring is
  national: a TCS opening in Kolkata still recruits from a Bangalore campus, so where the
  job sits is information to report, never a reason to leave it out.
- Relevance to these disciplines: {disciplines}.
- Mass recruiters and off-campus drives matter as much as individual postings, because one
  drive can take students from every college on this list.

Spend your searches on breadth, not on proof. Run several distinct searches - large
employers' own career pages, off-campus and fresher hiring announcements, internship
listings, and the disciplines named above - and judge recency from the dates and snippets
the search results themselves carry. Do not open each posting to confirm a timestamp; that
buys little and costs the coverage this is for. Prefer the employer's own careers site over
an aggregator whenever both carry the same opening. Skip staffing-agency reposts, unpaid
"work for exposure" ads, and anything that asks candidates for a fee.

Openings already found in the last few days, at: {known}
A genuinely new posting at one of those employers is still worth reporting, but prioritise
openings that are not already on the list.

Return AT MOST {limit} openings, as a JSON array and nothing else. Each element:
{{
  "company_name": "employer's name",
  "role_title": "the role as posted",
  "lead_type": "job" or "internship",
  "location": "city, or Remote, or 'Multiple locations'",
  "work_mode": "onsite" | "hybrid" | "remote" | null,
  "eligibility": "degree/branch/CGPA/batch requirements as posted, or null",
  "compensation": "salary or stipend as posted, or null",
  "posted_at": "YYYY-MM-DD the posting went up, or null if not stated",
  "posted_label": "the source's own wording, e.g. '3 hours ago', or null",
  "source_name": "where you found it, e.g. 'Infosys careers'",
  "source_url": "the direct link to the posting",
  "summary": "one sentence, under 200 characters, on what this is and who it suits",
  "confidence": "high" | "medium" | "low"
}}

Rules:
- Every source_url must be a link you actually opened or saw in a search result.
  Never construct, guess or complete a URL. If you cannot produce the real link
  for an opening, leave that opening out entirely.
- The target window is the last 24 hours. Careers sites often show no date at
  all, so a listing that is clearly current but undated may be included with
  confidence "low" and posted_at null - put whatever the source did say in
  posted_label. Anything you can see is older than a few days is out.
- Set confidence "high" only when the source states a date inside the last 24 hours.
- Do not report the same opening twice.
- Aim for {limit} openings. A plausible recent opening marked "low" is more use
  here than an empty list: a person reviews every one of these before anything is
  acted on, and the cost of a weak lead is one dismissed card.
- If you genuinely found nothing recent, return [].
- Return only the JSON array - no preamble, and nothing after it."""


def discover_job_leads(
    *,
    branches: Optional[list] = None,
    known_companies: Optional[list] = None,
    limit: int = 15,
    today: Optional[date] = None,
) -> tuple[list, dict]:
    """Search the web for openings posted in the last 24 hours.

    Platform-wide, not per college: campus hiring is national, so the same answer
    serves every tenant and scanning once is the whole point.

    Returns ``(postings, meta)``. Each posting is a validated dict ready to become
    a ``JobPosting``; ``verified`` on it is False when the model produced a URL
    that never appeared in a search or fetch result - the one failure mode that
    could otherwise turn an invented opening into a company record.

    Raises ``ScanUnavailable`` when there is no API key or the call fails.
    """
    if not settings.ANTHROPIC_API_KEY.strip():
        raise ScanUnavailable("No Anthropic API key configured")

    prompt = _build_scan_prompt(
        branches=branches or [],
        known_companies=known_companies or [],
        limit=limit,
        today=today or date.today(),
    )

    client = _get_client().with_options(timeout=JOB_SCAN_TIMEOUT_SECONDS)
    tools = [
        {"type": "web_search_20260209", "name": "web_search", "max_uses": JOB_SCAN_MAX_SEARCHES},
        {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": JOB_SCAN_MAX_FETCHES},
    ]
    messages = [{"role": "user", "content": prompt}]

    seen_urls: set = set()
    searches = 0
    tool_errors: list = []
    try:
        for _ in range(JOB_SCAN_MAX_CONTINUATIONS + 1):
            response = client.messages.create(
                model=JOB_SCAN_MODEL,
                max_tokens=8000,
                tools=tools,
                messages=messages,
            )
            ai_usage.record(response, "radar.scan")
            urls, used = _result_urls(response.content)
            seen_urls |= urls
            searches += used
            tool_errors += _tool_error_codes(response.content)
            if response.stop_reason != "pause_turn":
                break
            # Resume the paused turn by replaying it. Appending a user message
            # like "continue" here would stop the server resuming on its own.
            messages = messages[:1] + [{"role": "assistant", "content": response.content}]
        else:
            raise ScanUnavailable("Search did not finish within the allowed continuations")
    except ScanUnavailable:
        raise
    except anthropic.APIError as exc:
        raise ScanUnavailable(f"Anthropic API error: {exc}") from exc
    except Exception as exc:  # noqa: BLE001 - reported to the caller as a failed scan
        raise ScanUnavailable(str(exc)) from exc

    leads = []
    for item in _parse_lead_json(response.content):
        if not isinstance(item, dict):
            continue
        name = _clean(item.get("company_name"), 200)
        if not name:
            continue
        url = _clean(item.get("source_url"), 500)
        if url and not url.lower().startswith(("http://", "https://")):
            url = None
        lead_type = str(item.get("lead_type") or "job").strip().lower()
        confidence = str(item.get("confidence") or "medium").strip().lower()
        leads.append(
            {
                "company_name": name,
                "role_title": _clean(item.get("role_title"), 200),
                "lead_type": lead_type if lead_type in ("job", "internship") else "job",
                "location": _clean(item.get("location"), 120),
                "work_mode": _clean(item.get("work_mode"), 40),
                "eligibility": _clean(item.get("eligibility"), 300),
                "compensation": _clean(item.get("compensation"), 120),
                "posted_at": _parse_posted_date(item.get("posted_at")),
                "posted_label": _clean(item.get("posted_label"), 60),
                "source_name": _clean(item.get("source_name"), 120),
                "source_url": url,
                "summary": _clean(item.get("summary"), 500),
                "confidence": confidence if confidence in ("high", "medium", "low") else "medium",
                # The hallucination guard: a link nobody ever showed the model.
                "verified": bool(url) and url in seen_urls,
            }
        )

    texts = _text_blocks(response.content)
    return leads[:limit], {
        "searches": searches,
        "sources": len(seen_urls),
        "model": JOB_SCAN_MODEL,
        # Why an empty scan was empty - see job_scan.empty_scan_reason.
        "tool_errors": tool_errors,
        "answer_parsed": _answer_parsed(response.content),
        "answer_tail": (texts[-1].strip()[-300:] if texts else ""),
    }


def _tool_error_codes(content) -> list:
    """Error codes from web search/fetch results. A failed server tool does not
    raise; its result block carries an error object instead of a list."""
    codes = []
    for block in content:
        if getattr(block, "type", None) not in ("web_search_tool_result", "web_fetch_tool_result"):
            continue
        result = getattr(block, "content", None)
        code = getattr(result, "error_code", None)
        if code is None and isinstance(result, dict):
            code = result.get("error_code")
        if code:
            codes.append(str(code))
    return codes


def _answer_parsed(content) -> bool:
    """True when some text block held a JSON list of leads - even an empty one.
    Tells "searched and found nothing" apart from "answered in prose"."""
    for text in _text_blocks(content):
        try:
            data = _extract_json(text)
        except (ValueError, json.JSONDecodeError):
            continue
        if isinstance(data, list) or (isinstance(data, dict) and isinstance(data.get("leads"), list)):
            return True
    return False


# --- TechRadar ----------------------------------------------------------------
# What one employer is building, from its own engineering blog and newsroom.
# Read weekly per company (services.tech_radar). Sonnet, not Opus: the job is
# to find a handful of official posts and summarise them, and it runs for a
# dozen companies a week.

TECH_RADAR_MODEL = "claude-sonnet-5-5"
TECH_RADAR_MAX_SEARCHES = 4
TECH_RADAR_MAX_FETCHES = 3
TECH_RADAR_MAX_CONTINUATIONS = 2
TECH_RADAR_TIMEOUT_SECONDS = 300.0
TECH_RADAR_ITEMS = 4
_SOURCE_TYPES = ("engineering_blog", "newsroom", "docs", "open_source", "careers")
_MATURITY = ("research", "pilot", "production", "announced")


def _build_tech_radar_prompt(*, company: str, blog_url: Optional[str], careers_url: Optional[str],
                             website: Optional[str], tech_stack: Optional[str], since: date, today: date,
                             known_urls: list) -> str:
    hints = "\n".join(f"- {label}: {value}" for label, value in (
        ("Engineering blog", blog_url), ("Careers site", careers_url), ("Website", website),
        ("Known for", tech_stack)) if value) or "- (none on file - find the official sources yourself)"
    known = "\n".join(f"- {u}" for u in known_urls[:30]) or "- nothing yet"
    return f"""You are researching what {company} is building with technology, for engineering and
management students in India who want to work there. Today is {today.isoformat()}.

What we already know about {company}'s official sources:
{hints}

Find up to {TECH_RADAR_ITEMS} things {company} has published about its own technology since {since.isoformat()}:
engineering blog posts, newsroom or press releases about a product or platform it built, official
documentation of a new capability, or a notable open-source release from its official GitHub organisation.

Use ONLY {company}'s own official sources - its own domains, its official engineering blog, its official
newsroom, its official GitHub organisation. Do not use news sites, aggregators, Medium posts by
individuals, LinkedIn, YouTube, Reddit, or anything about funding, earnings, layoffs, leadership changes or
hiring numbers. If you cannot find anything official in that window, return [].

Already recorded (do not repeat):
{known}

For each item, think about what it means for a student: the underlying concepts, the skills a student
could learn to talk about it in an interview, and one small project a student could build in two to four
weeks to show those skills.

Return a JSON array and nothing else. Each element:
{{
  "title": "the post or announcement's title",
  "source_url": "the direct link to it on the official source",
  "source_name": "e.g. 'Swiggy Bytes (engineering blog)'",
  "source_type": "engineering_blog" | "newsroom" | "docs" | "open_source" | "careers",
  "published_on": "YYYY-MM-DD, or null if not stated",
  "summary": "two sentences in your own words, under 300 characters - never copied text",
  "concepts": ["3 to 6 short technical concepts, e.g. 'vector search', 'event sourcing'"],
  "skills": ["3 to 6 skills a student can learn, as they'd appear on a resume, e.g. 'Kafka', 'SQL'"],
  "maturity": "research" | "pilot" | "production" | "announced",
  "suggested_project": "one sentence, under 300 characters: a project a student could build"
}}

Rules:
- Every source_url must be a link you actually opened or saw in a search result. Never construct,
  guess or complete a URL. If you cannot produce the real link, leave the item out.
- Summaries are paraphrases. Do not quote more than a few words from the source.
- Return only the JSON array - no preamble, and nothing after it."""


def discover_tech_developments(
    *,
    company: str,
    blog_url: Optional[str] = None,
    careers_url: Optional[str] = None,
    website: Optional[str] = None,
    tech_stack: Optional[str] = None,
    since: date,
    today: Optional[date] = None,
    known_urls: Optional[list] = None,
) -> tuple[list, dict]:
    """Official tech developments at one company since ``since``.

    Returns ``(items, meta)``. Only items whose link the model was actually
    shown are returned: an invented link would put a made-up announcement in
    front of students under a real company's name, so the hallucination guard
    drops rather than flags here.

    Raises ``ScanUnavailable`` when there is no API key or the call fails.
    """
    if not settings.ANTHROPIC_API_KEY.strip():
        raise ScanUnavailable("No Anthropic API key configured")

    prompt = _build_tech_radar_prompt(
        company=company, blog_url=blog_url, careers_url=careers_url, website=website,
        tech_stack=tech_stack, since=since, today=today or date.today(), known_urls=known_urls or [],
    )
    client = _get_client().with_options(timeout=TECH_RADAR_TIMEOUT_SECONDS)
    tools = [
        {"type": "web_search_20260209", "name": "web_search", "max_uses": TECH_RADAR_MAX_SEARCHES},
        {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": TECH_RADAR_MAX_FETCHES},
    ]
    messages = [{"role": "user", "content": prompt}]
    seen_urls: set = set()
    searches = 0
    try:
        for _ in range(TECH_RADAR_MAX_CONTINUATIONS + 1):
            response = client.messages.create(
                model=TECH_RADAR_MODEL, max_tokens=6000, tools=tools, messages=messages,
            )
            ai_usage.record(response, "techradar.scan")
            urls, used = _result_urls(response.content)
            seen_urls |= urls
            searches += used
            if response.stop_reason != "pause_turn":
                break
            # Resume the paused turn by replaying it (see discover_job_leads).
            messages = messages[:1] + [{"role": "assistant", "content": response.content}]
        else:
            raise ScanUnavailable("Search did not finish within the allowed continuations")
    except ScanUnavailable:
        raise
    except anthropic.APIError as exc:
        raise ScanUnavailable(f"Anthropic API error: {exc}") from exc
    except Exception as exc:  # noqa: BLE001 - reported to the caller as a failed scan
        raise ScanUnavailable(str(exc)) from exc

    def words(value, limit: int) -> list:
        if not isinstance(value, list):
            return []
        out = []
        for v in value:
            text = _clean(v, 60)
            if text and text.lower() not in {o.lower() for o in out}:
                out.append(text)
        return out[:limit]

    items, dropped = [], 0
    for item in _parse_lead_json(response.content):
        if not isinstance(item, dict):
            continue
        title = _clean(item.get("title"), 300)
        url = _clean(item.get("source_url"), 500)
        if not title or not url or not url.lower().startswith(("http://", "https://")):
            continue
        if url not in seen_urls:
            dropped += 1
            continue
        source_type = str(item.get("source_type") or "").strip().lower()
        maturity = str(item.get("maturity") or "").strip().lower()
        items.append({
            "title": title,
            "source_url": url,
            "source_name": _clean(item.get("source_name"), 160),
            "source_type": source_type if source_type in _SOURCE_TYPES else None,
            "published_on": _parse_posted_date(item.get("published_on")),
            "summary": _clean(item.get("summary"), 400),
            "concepts": words(item.get("concepts"), 6),
            "skills": words(item.get("skills"), 6),
            "maturity": maturity if maturity in _MATURITY else None,
            "suggested_project": _clean(item.get("suggested_project"), 400),
        })
    return items[:TECH_RADAR_ITEMS], {"searches": searches, "sources": len(seen_urls), "dropped": dropped,
                                      "model": TECH_RADAR_MODEL}


# --- company directory --------------------------------------------------------

DIRECTORY_MODEL = TECH_RADAR_MODEL
DIRECTORY_MAX_SEARCHES = 3
DIRECTORY_MAX_FETCHES = 3

_PROFILE_TEXT = {"sector": 120, "about": 600, "products_services": 600, "headquarters": 160,
                 "locations": 400, "size": 60, "tech_stack": 300}
_PROFILE_LINKS = ("website", "careers_url", "engineering_blog_url")


def _host(url: str) -> str:
    from urllib.parse import urlsplit

    host = (urlsplit(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def describe_company(*, company: str, website: Optional[str] = None) -> tuple[dict, dict]:
    """A draft public profile of one employer, from its own official pages.

    Returns ``(fields, meta)``; ``meta["sources"]`` lists the pages it was
    written from. The draft is for the platform owner to check before anything
    reaches a student, but the links are checked here: a link is kept only when
    the model was shown that page or another page on the same host, so an
    invented careers site never makes it into the form.

    Raises ``ScanUnavailable`` when there is no API key or the call fails.
    """
    if not settings.ANTHROPIC_API_KEY.strip():
        raise ScanUnavailable("No Anthropic API key configured")
    hint = f"Its website is probably {website}." if website else "Find its official website yourself."
    prompt = f"""You are writing a short, factual public profile of the employer "{company}" for a
directory that engineering and management students in India use to research companies. {hint}

Use the company's own official pages first (its website, careers site, about/investor pages). Do not
rely on job boards, aggregators, Glassdoor, LinkedIn or news gossip. Write in your own words.

Return one JSON object and nothing else:
{{
  "name": "the company's usual name, e.g. 'Infosys'",
  "sector": "one short sector label, e.g. 'IT Services', 'Automotive', 'Banking & Financial Services'",
  "about": "two or three plain sentences: what the company does and for whom (under 500 characters)",
  "products_services": "its main products, platforms or service lines, comma-separated",
  "headquarters": "city, country",
  "locations": "its main offices or hiring locations in India, comma-separated, or null",
  "size": "approximate employee count, e.g. '3,00,000+' or '500-1,000', or null",
  "tech_stack": "technologies it is publicly known to use or build, comma-separated, or null",
  "website": "the official website's URL",
  "careers_url": "the official careers / jobs page URL, or null",
  "engineering_blog_url": "the official engineering or technology blog URL, or null",
  "recruitment_channels": [
    {{"kind": "campus_programme" | "job_portal" | "internship" | "social" | "email" | "fraud_notice",
      "label": "its official name, e.g. 'TCS National Qualifier Test (NQT)', 'Wipro Elite NLTH'",
      "url": "the page's URL (not for kind email)",
      "email": "the address (kind email only)",
      "note": "one short line for a student: who it is for or how it works, or null"}}
  ]
}}

recruitment_channels lists the company's OWN official ways for graduates to apply, beyond the main
careers page: its campus or fresher hiring programme, its official application portal, its internship
programme, its official careers page on LinkedIn or similar, an official recruitment email address
published on its own website, and its own warning page about fake job offers if it has one. Up to 8.
Never a recruiter's or employee's personal contact, never a job board or consultancy, and never an email
address on gmail, yahoo or any domain other than the company's own. Use [] if you find none.

Rules:
- Every URL must be one you actually opened or saw in a search result. Never construct or guess a URL;
  use null instead.
- If you are not sure of a fact, use null rather than guessing.
- Return only the JSON object."""
    client = _get_client().with_options(timeout=TECH_RADAR_TIMEOUT_SECONDS)
    tools = [
        {"type": "web_search_20260209", "name": "web_search", "max_uses": DIRECTORY_MAX_SEARCHES},
        {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": DIRECTORY_MAX_FETCHES},
    ]
    messages = [{"role": "user", "content": prompt}]
    seen_urls: set = set()
    searches = 0
    try:
        for _ in range(TECH_RADAR_MAX_CONTINUATIONS + 1):
            response = client.messages.create(
                model=DIRECTORY_MODEL, max_tokens=3000, tools=tools, messages=messages,
            )
            ai_usage.record(response, "directory.describe")
            urls, used = _result_urls(response.content)
            seen_urls |= urls
            searches += used
            if response.stop_reason != "pause_turn":
                break
            messages = messages[:1] + [{"role": "assistant", "content": response.content}]
        else:
            raise ScanUnavailable("Search did not finish within the allowed continuations")
    except ScanUnavailable:
        raise
    except anthropic.APIError as exc:
        raise ScanUnavailable(f"Anthropic API error: {exc}") from exc
    except Exception as exc:  # noqa: BLE001 - reported to the caller
        raise ScanUnavailable(str(exc)) from exc

    data: dict = {}
    for text in reversed(_text_blocks(response.content)):
        try:
            parsed = _extract_json(text)
        except (ValueError, json.JSONDecodeError):
            continue
        if isinstance(parsed, dict):
            data = parsed
            break
    if not data:
        raise ScanUnavailable("The reply had no profile in it")

    fields: dict = {"name": _clean(data.get("name"), 200)}
    for key, limit in _PROFILE_TEXT.items():
        fields[key] = _clean(data.get(key), limit)
    seen_hosts = {_host(u) for u in seen_urls}
    dropped = []
    for key in _PROFILE_LINKS:
        url = _clean(data.get(key), 500)
        if url and not url.lower().startswith(("http://", "https://")):
            url = None
        if url and url not in seen_urls and _host(url) not in seen_hosts:
            dropped.append(url)
            url = None
        fields[key] = url
    channels = []
    for item in data.get("recruitment_channels") if isinstance(data.get("recruitment_channels"), list) else []:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("kind") or "").strip()
        entry = {"kind": kind, "label": _clean(item.get("label"), 80), "note": _clean(item.get("note"), 200)}
        if kind == "email":
            # An address cannot be checked against what was opened; the
            # caller checks it is on the company's own domain.
            entry["email"] = _clean(item.get("email"), 200)
        else:
            url = _clean(item.get("url"), 500)
            if not url or not url.lower().startswith(("http://", "https://")):
                continue
            if url not in seen_urls and _host(url) not in seen_hosts:
                dropped.append(url)
                continue
            entry["url"] = url
        channels.append(entry)
    fields["recruitment_channels"] = channels[:8]
    return fields, {"searches": searches, "sources": sorted(seen_urls)[:20], "dropped": dropped,
                    "model": DIRECTORY_MODEL}


# --- competition discovery -----------------------------------------------------

COMPETITION_MODEL = TECH_RADAR_MODEL
COMPETITION_MAX_SEARCHES = 6
COMPETITION_MAX_FETCHES = 4
COMPETITION_ITEMS = 20
_COMPETITION_KINDS = ("hackathon", "coding_contest", "case_competition", "ideathon", "quiz", "design", "olympiad",
                      "research", "other")
_COMPETITION_DISCIPLINES = ("any", "engineering", "computer_science", "management", "commerce", "science", "design",
                            "law", "medicine_pharmacy", "arts")


def discover_competitions(*, today: date, known: Optional[list] = None) -> tuple[list, dict]:
    """Competitions open to college students in India whose registration is
    still open, each with the link to register.

    Returns ``(items, meta)``. Only items whose registration link the model was
    actually shown are returned - a made-up link here sends a student to
    register somewhere that is not the contest - so the guard drops rather
    than flags. Raises ``ScanUnavailable`` when there is no key or the call fails.
    """
    if not settings.ANTHROPIC_API_KEY.strip():
        raise ScanUnavailable("No Anthropic API key configured")
    already = "\n".join(f"- {k}" for k in (known or [])[:60]) or "- nothing yet"
    prompt = f"""You are finding competitions that college students in India can enter now. Today is {today.isoformat()}.

Find up to {COMPETITION_ITEMS} competitions whose registration is OPEN today (the deadline is after today, or
registration is clearly still open): hackathons, coding contests, case-study and business competitions,
ideathons, quizzes, design challenges, olympiads, and student research or paper competitions. Cover a mix of
disciplines - engineering and computer science, but also management, commerce, design, science and law - and
both national (e.g. government or industry-run) and online contests.

Use the organiser's own page or the official registration platform the organiser uses (for example Unstop,
Devfolio, HackerEarth, Kaggle, Codeforces, MLH, or a government portal). Never a blog post, news article,
aggregator list or social media post as the registration link.

Already recorded (do not repeat):
{already}

Return a JSON array and nothing else. Each element:
{{
  "title": "the competition's name",
  "organiser": "who runs it",
  "kind": one of {list(_COMPETITION_KINDS)},
  "mode": "online" | "offline" | "hybrid",
  "location": "city, or null if online",
  "eligibility": "who may enter, in one sentence: year of study, degree, team size rules",
  "disciplines": a list from {list(_COMPETITION_DISCIPLINES)} ("any" if open to all),
  "skills": ["2 to 6 skills it rewards, as on a resume"],
  "summary": "one or two sentences in your own words, under 300 characters",
  "prizes": "prizes or perks in a few words, or null",
  "team_size": "e.g. '1-4', or null",
  "fee": "'Free' or the fee, or null if not stated",
  "registration_url": "the direct link to register or to the official page with the register button",
  "registration_deadline": "YYYY-MM-DD, or null if not stated",
  "starts_on": "YYYY-MM-DD, or null",
  "ends_on": "YYYY-MM-DD, or null"
}}

Rules:
- Every registration_url must be a link you actually opened or saw in a search result. Never construct,
  guess or complete a URL. If you cannot produce the real link, leave the competition out.
- Leave out anything whose registration has closed, anything that charges a large fee to apply for a job,
  and anything that is really a paid course.
- Summaries are paraphrases. Return only the JSON array."""
    client = _get_client().with_options(timeout=TECH_RADAR_TIMEOUT_SECONDS)
    tools = [
        {"type": "web_search_20260209", "name": "web_search", "max_uses": COMPETITION_MAX_SEARCHES},
        {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": COMPETITION_MAX_FETCHES},
    ]
    messages = [{"role": "user", "content": prompt}]
    seen_urls: set = set()
    searches = 0
    try:
        for _ in range(TECH_RADAR_MAX_CONTINUATIONS + 1):
            response = client.messages.create(
                model=COMPETITION_MODEL, max_tokens=8000, tools=tools, messages=messages,
            )
            ai_usage.record(response, "competitions.scan")
            urls, used = _result_urls(response.content)
            seen_urls |= urls
            searches += used
            if response.stop_reason != "pause_turn":
                break
            messages = messages[:1] + [{"role": "assistant", "content": response.content}]
        else:
            raise ScanUnavailable("Search did not finish within the allowed continuations")
    except ScanUnavailable:
        raise
    except anthropic.APIError as exc:
        raise ScanUnavailable(f"Anthropic API error: {exc}") from exc
    except Exception as exc:  # noqa: BLE001 - reported to the caller as a failed scan
        raise ScanUnavailable(str(exc)) from exc

    def words(value, limit: int, allowed=None) -> list:
        if not isinstance(value, list):
            return []
        out = []
        for v in value:
            text = _clean(v, 60)
            if not text:
                continue
            if allowed is not None:
                text = text.lower()
                if text not in allowed:
                    continue
            if text.lower() not in {o.lower() for o in out}:
                out.append(text)
        return out[:limit]

    items, dropped = [], 0
    for item in _parse_lead_json(response.content):
        if not isinstance(item, dict):
            continue
        title = _clean(item.get("title"), 200)
        url = _clean(item.get("registration_url"), 500)
        if not title or not url or not url.lower().startswith(("http://", "https://")):
            continue
        if url not in seen_urls:
            dropped += 1
            continue
        kind = str(item.get("kind") or "").strip().lower()
        mode = str(item.get("mode") or "").strip().lower()
        items.append({
            "title": title,
            "organiser": _clean(item.get("organiser"), 160),
            "kind": kind if kind in _COMPETITION_KINDS else "other",
            "mode": mode if mode in ("online", "offline", "hybrid") else None,
            "location": _clean(item.get("location"), 160),
            "eligibility": _clean(item.get("eligibility"), 400),
            "disciplines": words(item.get("disciplines"), 6, _COMPETITION_DISCIPLINES) or ["any"],
            "skills": words(item.get("skills"), 6),
            "summary": _clean(item.get("summary"), 400),
            "prizes": _clean(item.get("prizes"), 300),
            "team_size": _clean(item.get("team_size"), 60),
            "fee": _clean(item.get("fee"), 60),
            "registration_url": url,
            "registration_deadline": _parse_posted_date(item.get("registration_deadline")),
            "starts_on": _parse_posted_date(item.get("starts_on")),
            "ends_on": _parse_posted_date(item.get("ends_on")),
        })
    return items[:COMPETITION_ITEMS], {"searches": searches, "sources": len(seen_urls), "dropped": dropped,
                                       "model": COMPETITION_MODEL}


# --- exam pathways: current cycle ---------------------------------------------------

EXAM_CYCLE_MODEL = TECH_RADAR_MODEL


def check_exam_cycle(*, name: str, full_name: Optional[str], conducting_body: Optional[str],
                     official_url: Optional[str], today: date) -> tuple[dict, dict]:
    """This year's cycle of one exam, from the conducting body's own pages.

    Returns ``(fields, meta)`` with ``cycle_label``, ``cycle_dates``,
    ``cycle_registration``, ``cycle_url`` and ``official_url``. Links are kept
    only when the model was shown that page or another page on the same host;
    if the cycle's source page goes, the dates go with it - a date with no
    official page behind it is not shown to students. Raises
    ``ScanUnavailable`` when there is no key or the call fails.
    """
    if not settings.ANTHROPIC_API_KEY.strip():
        raise ScanUnavailable("No Anthropic API key configured")
    known = f"Its long-standing official site is {official_url}." if official_url else \
        "Find its official site; for some exams (like GATE) it changes every year."
    prompt = f"""Find the current or next cycle of the exam "{name}" ({full_name or name}), conducted by
{conducting_body or "its official body"}, for students in India. Today is {today.isoformat()}. {known}

Use ONLY the conducting body's official website and its official notification or information bulletin.
Never coaching sites, news sites or blogs.

Return one JSON object and nothing else:
{{
  "cycle_label": "e.g. 'GATE 2027'",
  "exam_dates": "the exam date(s) as officially announced, in a few words, or null if not announced yet",
  "registration": "the registration window as officially announced, in a few words, or null",
  "source_url": "the official page or bulletin you took these from",
  "official_url": "this cycle's official website"
}}

Rules:
- Every URL must be one you actually opened or saw in a search result. Never construct or guess a URL.
- If the dates for the next cycle are not officially announced yet, say null - do not estimate.
- Return only the JSON object."""
    client = _get_client().with_options(timeout=TECH_RADAR_TIMEOUT_SECONDS)
    tools = [
        {"type": "web_search_20260209", "name": "web_search", "max_uses": 3},
        {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": 3},
    ]
    messages = [{"role": "user", "content": prompt}]
    seen_urls: set = set()
    try:
        for _ in range(TECH_RADAR_MAX_CONTINUATIONS + 1):
            response = client.messages.create(model=EXAM_CYCLE_MODEL, max_tokens=3000, tools=tools, messages=messages)
            ai_usage.record(response, "exams.cycle")
            urls, _used = _result_urls(response.content)
            seen_urls |= urls
            if response.stop_reason != "pause_turn":
                break
            messages = messages[:1] + [{"role": "assistant", "content": response.content}]
        else:
            raise ScanUnavailable("Search did not finish within the allowed continuations")
    except ScanUnavailable:
        raise
    except anthropic.APIError as exc:
        raise ScanUnavailable(f"Anthropic API error: {exc}") from exc
    except Exception as exc:  # noqa: BLE001 - reported to the caller
        raise ScanUnavailable(str(exc)) from exc

    data: dict = {}
    for text in reversed(_text_blocks(response.content)):
        try:
            parsed = _extract_json(text)
        except (ValueError, json.JSONDecodeError):
            continue
        if isinstance(parsed, dict):
            data = parsed
            break
    if not data:
        raise ScanUnavailable("The reply had no cycle in it")

    seen_hosts = {_host(u) for u in seen_urls}
    dropped = []

    def link(value) -> Optional[str]:
        url = _clean(value, 500)
        if not url or not url.lower().startswith(("http://", "https://")):
            return None
        if url in seen_urls or _host(url) in seen_hosts:
            return url
        dropped.append(url)
        return None

    source = link(data.get("source_url"))
    fields = {
        "official_url": link(data.get("official_url")),
        "cycle_url": source,
        "cycle_label": _clean(data.get("cycle_label"), 80) if source else None,
        "cycle_dates": _clean(data.get("exam_dates"), 300) if source else None,
        "cycle_registration": _clean(data.get("registration"), 300) if source else None,
    }
    return fields, {"sources": sorted(seen_urls)[:20], "dropped": dropped, "model": EXAM_CYCLE_MODEL}


# --- dashboard narration ------------------------------------------------------

INSIGHT_MODEL = "claude-sonnet-5"


class NarrationUnavailable(RuntimeError):
    """The summary could not be narrated - no key, or the call failed.

    Distinct from "it was narrated badly": a reply that quotes a number nobody
    supplied is caught by services.insights.verify, not here.
    """


def narrate_dashboard(prompt: str) -> list[str]:
    """Turn a finished list of findings into two or three paragraphs.

    The prompt is built by services.insights, which also checks what comes back.
    This function deliberately knows nothing about placement: it is the thin
    edge that talks to the API, so the rules and the check stay testable without
    a key. Raises NarrationUnavailable rather than returning empty, so the caller
    can tell "could not run" from "ran and said nothing".
    """
    try:
        client = _get_client()
    except Exception as exc:  # no key configured, bad key, SDK failure
        raise NarrationUnavailable(str(exc)) from exc

    try:
        message = client.messages.create(
            model=INSIGHT_MODEL,
            max_tokens=900,
            messages=[{"role": "user", "content": prompt}],
        )
        ai_usage.record(message, "insights.narration")
    except Exception as exc:
        raise NarrationUnavailable(str(exc)) from exc

    text = _response_text(message)
    if not text:
        raise NarrationUnavailable("empty reply")
    data = _extract_json(text)
    if not isinstance(data, dict):
        raise NarrationUnavailable("reply was not the JSON object asked for")
    paragraphs = [
        str(p).strip() for p in (data.get("paragraphs") or []) if str(p).strip()
    ]
    if not paragraphs:
        raise NarrationUnavailable("reply carried no paragraphs")
    return paragraphs
