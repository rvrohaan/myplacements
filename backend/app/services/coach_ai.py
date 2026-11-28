"""The AI half of the student placement coach.

Five calls, each narrow and each returning plain JSON the portal renders:

* ``recommend_careers``   - five roles that suit this student, with gaps and a
                            30/60/90-day outline.
* ``build_prep_plan``     - a day-by-day plan (30-day roadmap, or a 7-day
                            recovery plan after a rejection).
* ``build_prep_kit``      - the shared, company-specific part of a drive's
                            preparation kit.
* ``evaluate_answer``     - marks one mock-interview answer on six dimensions.
* ``diagnose_rejection``  - the probable reasons behind a rejection, for the
                            recovery plan.

The model never computes a readiness score or decides eligibility - those are
the deterministic code in services/readiness.py and the drive rules. It writes
plans, kits and feedback, and is handed the scores so its advice targets the
weak components rather than re-guessing them.

Every function here is a plain blocking ``def``: the routers that call them are
plain ``def`` too, so FastAPI runs them in its threadpool and a slow generation
never stalls the event loop for other students.
"""

from typing import Optional

import anthropic

from app.core.config import settings
from app.services import ai_usage
from app.services.ai_service import _extract_json, _get_client, _text_blocks

COACH_MODEL = "claude-opus-5-5"
# Route a safety-classifier decline to the API's default fallback model rather
# than failing the student's request outright.
_FALLBACK_BETA = "server-side-fallback-2026-07-01"


class CoachUnavailable(RuntimeError):
    """The coach could not answer: no key configured, the API failed, or the
    reply could not be read. The message is safe to show a student."""


def _ask(prompt: str, *, feature: str, max_tokens: int = 16000, effort: str = "medium"):
    if not settings.ANTHROPIC_API_KEY.strip():
        raise CoachUnavailable("The AI coach is not configured for your college yet.")
    try:
        # Streamed even though nothing reads the stream: a 30-day plan is a long
        # answer, and the SDK refuses non-streaming calls with a max_tokens big
        # enough to hold it plus the model's thinking.
        with _get_client().beta.messages.stream(
            model=COACH_MODEL,
            max_tokens=max_tokens,
            betas=[_FALLBACK_BETA],
            fallbacks="default",
            output_config={"effort": effort},
            messages=[{"role": "user", "content": prompt}],
        ) as stream:
            message = stream.get_final_message()
        # The model that answered may be a fallback model; record() prices
        # whatever message.model says.
        ai_usage.record(message, feature)
    except anthropic.RateLimitError as exc:
        raise CoachUnavailable("The AI coach is busy right now. Try again in a minute.") from exc
    except (anthropic.APIStatusError, anthropic.APIConnectionError) as exc:
        raise CoachUnavailable("The AI coach could not be reached. Please try again.") from exc

    if message.stop_reason == "refusal":
        raise CoachUnavailable("The AI coach could not answer that request.")
    if message.stop_reason == "max_tokens":
        raise CoachUnavailable("The AI coach's answer was cut short. Please try again.")
    text = "\n".join(_text_blocks(message.content))
    try:
        return _extract_json(text)
    except ValueError as exc:
        raise CoachUnavailable("The AI coach's answer could not be read. Please try again.") from exc


def _profile(student) -> str:
    return f"""- Programme / branch: {student.branch}, batch {student.batch_year}
- CGPA: {student.cgpa if student.cgpa is not None else 'not recorded'}; active backlogs: {student.backlogs or 0}
- Skills: {student.skills or 'none listed'}
- Projects: {(student.projects or 'none listed')[:800]}
- Internships: {(student.internships or 'none listed')[:500]}
- Certifications: {(student.certifications or 'none listed')[:400]}
- Interests: {student.interests or 'not stated'}
- Career goal in their words: {student.career_goal or 'not stated'}
- Preferred location: {student.location_preference or 'any'}
- Expected salary: {f'{student.expected_ctc} LPA' if student.expected_ctc else 'not stated'}
- Considering higher studies: {'yes' if student.higher_studies_plan else 'no'}"""


def _readiness_lines(readiness: Optional[dict]) -> str:
    if not readiness:
        return "No readiness assessment available."
    lines = [f"Overall readiness for {readiness['role']}: "
             f"{readiness['score'] if readiness['score'] is not None else 'not assessed'}/100"]
    for c in readiness["components"]:
        lines.append(f"- {c['label']} (weight {c['weight']}%): "
                     f"{c['score'] if c['score'] is not None else 'not assessed yet'} - {c['evidence']}")
    if readiness.get("missing_skills"):
        lines.append("Missing skill areas: " + ", ".join(readiness["missing_skills"]))
    return "\n".join(lines)


def _str(v, limit: int = 600) -> str:
    return str(v or "").strip()[:limit]


def _strs(v, limit: int = 12, each: int = 300) -> list[str]:
    return [_str(x, each) for x in (v if isinstance(v, list) else []) if _str(x)][:limit]


# ---------------------------------------------------------------------------


def recommend_careers(student) -> list[dict]:
    prompt = f"""You are a placement coach at an Indian college. Recommend the five
entry-level career roles that best suit this student, most suitable first.

Student:
{_profile(student)}

For each role give:
- role: a standard campus job title (e.g. "Software Developer", "Data Analyst")
- fit: one sentence on why it suits this particular student
- description: two sentences on what the job involves
- required_skills: 4-7 short skill names a fresher is expected to have
- skill_gaps: which of those this student does not show yet
- salary_range_lpa: typical Indian fresher CTC as [min, max] in lakhs per annum
- employers: 4-6 kinds or examples of employers that hire freshers for it in India
- plan: {{"d30": str, "d60": str, "d90": str}} - one sentence each, what to achieve by day 30, 60 and 90

Be realistic about the student's branch and record. Do not invent facts about the student.

Return ONLY a JSON array of five objects with exactly those keys."""
    data = _ask(prompt, feature="coach.careers", effort="medium")
    out = []
    for item in data if isinstance(data, list) else []:
        if not isinstance(item, dict) or not _str(item.get("role")):
            continue
        rng = item.get("salary_range_lpa")
        try:
            salary = [float(rng[0]), float(rng[1])] if isinstance(rng, list) and len(rng) == 2 else None
        except (TypeError, ValueError):
            salary = None
        plan = item.get("plan") if isinstance(item.get("plan"), dict) else {}
        out.append({
            "role": _str(item["role"], 80),
            "fit": _str(item.get("fit")),
            "description": _str(item.get("description")),
            "required_skills": _strs(item.get("required_skills"), 8, 60),
            "skill_gaps": _strs(item.get("skill_gaps"), 8, 60),
            "salary_range_lpa": salary,
            "employers": _strs(item.get("employers"), 6, 80),
            "plan": {k: _str(plan.get(k), 300) for k in ("d30", "d60", "d90")},
        })
    if not out:
        raise CoachUnavailable("The AI coach did not return any recommendations. Please try again.")
    return out[:5]


_AREAS = ("aptitude", "coding", "technical", "communication", "interview", "resume", "project", "company")


def _clean_days(data, n_days: int, minutes: int) -> list[dict]:
    days = []
    raw_days = data.get("days") if isinstance(data, dict) else data
    for d_index, d in enumerate(raw_days if isinstance(raw_days, list) else []):
        if not isinstance(d, dict):
            continue
        day_no = d_index + 1
        tasks = []
        for t_index, t in enumerate(d.get("tasks") if isinstance(d.get("tasks"), list) else []):
            if not isinstance(t, dict) or not _str(t.get("title")):
                continue
            area = _str(t.get("area"), 30).lower()
            try:
                mins = max(5, min(int(t.get("minutes") or 10), 120))
            except (TypeError, ValueError):
                mins = 10
            tasks.append({
                "id": f"d{day_no}t{t_index + 1}",
                "area": area if area in _AREAS else "technical",
                "title": _str(t.get("title"), 160),
                "detail": _str(t.get("detail"), 500),
                "minutes": mins,
            })
        if tasks:
            days.append({"day": day_no, "focus": _str(d.get("focus"), 120), "tasks": tasks[:6]})
        if len(days) >= n_days:
            break
    return days


def build_prep_plan(
    student,
    *,
    role: str,
    readiness: Optional[dict],
    days: int = 30,
    minutes_per_day: int = 45,
    context: str = "",
) -> dict:
    """``{"title", "summary", "days": [...]}`` - ``days`` sanitised and id'd."""
    prompt = f"""You are a placement coach at an Indian college writing a {days}-day
preparation plan for a student targeting the role of {role}.

Student:
{_profile(student)}

Readiness assessment (deterministic, from their recorded evidence):
{_readiness_lines(readiness)}
{context}

Rules:
- Exactly {days} days. Each day totals about {minutes_per_day} minutes, split into 3-4 short tasks.
- Weight the plan toward the weakest and not-yet-assessed components above, and toward missing skills.
- Mix areas through the week: aptitude, coding/technical, communication, interview practice.
  Use these area names only: {", ".join(_AREAS)}.
- Each task is concrete and finishable in its time: name the topic, the exercise and the output
  (e.g. "Solve 3 array two-pointer problems on LeetCode", not "Practise coding").
- Keep each task's "detail" to one sentence.
- Build up week by week; the last days are mock tests and revision.
- Recommend free resources only (NPTEL, freeCodeCamp, LeetCode, IndiaBIX, YouTube channels by name).
- Include one "interview" task every 2-3 days that says to use the portal's Mock Practice.

Return ONLY a JSON object:
{{"title": "short plan title", "summary": "two sentences on the plan's strategy",
  "days": [{{"day": 1, "focus": "theme of the day", "tasks": [
    {{"area": "aptitude", "title": "...", "detail": "one or two sentences", "minutes": 10}}]}}]}}"""
    data = _ask(prompt, feature="coach.plan", max_tokens=48000, effort="medium")
    cleaned = _clean_days(data, days, minutes_per_day)
    if len(cleaned) < max(3, days // 2):
        raise CoachUnavailable("The AI coach returned an incomplete plan. Please try again.")
    return {
        "title": _str(data.get("title"), 120) if isinstance(data, dict) else f"{days}-day plan: {role}",
        "summary": _str(data.get("summary")) if isinstance(data, dict) else "",
        "days": cleaned,
    }


def build_prep_kit(*, company, drive, rounds: list[str]) -> dict:
    """The shared, AI-written part of a drive's prep kit. Nothing personal goes
    in here - it is cached per drive and shown to every applicant."""
    prompt = f"""You are a placement coach at an Indian college preparing students for
a campus recruitment drive. Write the company-specific preparation kit.

Drive:
- Company: {company.name}
- Sector / domain: {company.sector or 'not recorded'} / {company.domain or 'not recorded'}
- What they do: {_str(company.products_services, 400) or 'not recorded'}
- Role: {drive.job_role}
- CTC offered: {f'{drive.ctc_offered} LPA' if drive.ctc_offered else 'not stated'}
- Mode: {drive.mode.value if drive.mode else 'not stated'}
- Rounds on file: {", ".join(rounds) if rounds else 'not recorded'}
- Job description: {_str(drive.job_description, 1500) or 'not provided'}

Where you know this company's typical campus process (for example a standard online test like
TCS NQT or Infosys InfyTQ), use it. Where you do not, say "typical for this kind of company"
rather than presenting a guess as fact.

Return ONLY a JSON object with these keys:
- company_profile: 2-3 sentences
- role_profile: 2-3 sentences on what the role does day to day
- stages: [{{"name": "Online assessment", "what_to_expect": "one or two sentences"}}] in order
- interview_patterns: 3-6 short points on how this company tends to interview
- technical_topics: 6-10 topics to revise, most important first
- aptitude_areas: 3-6 aptitude/reasoning areas the test usually covers
- hr_questions: 6-8 likely HR questions, specific to this company where possible
- final_three_days: [{{"day": 1, "tasks": ["...", "..."]}}, {{"day": 2, ...}}, {{"day": 3, ...}}] - day 3 is the day before the drive"""
    data = _ask(prompt, feature="coach.prep_kit", effort="medium")
    if not isinstance(data, dict):
        raise CoachUnavailable("The AI coach's kit could not be read. Please try again.")
    stages = []
    for s in data.get("stages") if isinstance(data.get("stages"), list) else []:
        if isinstance(s, dict) and _str(s.get("name")):
            stages.append({"name": _str(s["name"], 80), "what_to_expect": _str(s.get("what_to_expect"), 400)})
    final = []
    for i, d in enumerate(data.get("final_three_days") if isinstance(data.get("final_three_days"), list) else []):
        if isinstance(d, dict):
            final.append({"day": i + 1, "tasks": _strs(d.get("tasks"), 6, 200)})
    return {
        "company_profile": _str(data.get("company_profile"), 800),
        "role_profile": _str(data.get("role_profile"), 800),
        "stages": stages[:8],
        "interview_patterns": _strs(data.get("interview_patterns"), 6),
        "technical_topics": _strs(data.get("technical_topics"), 10, 120),
        "aptitude_areas": _strs(data.get("aptitude_areas"), 6, 120),
        "hr_questions": _strs(data.get("hr_questions"), 8),
        "final_three_days": final[:3],
    }


SCORE_KEYS = ("content", "clarity", "confidence", "examples", "technical")

INTERVIEW_TYPES = {
    "mixed": "a realistic mix of HR, behavioural and technical questions",
    "hr": "HR questions: motivation, fit, strengths and weaknesses, career goals, relocation, salary expectations",
    "technical": "technical questions on the fundamentals and tools this role uses, from basic to moderately hard",
    "behavioural": "behavioural questions that need a specific past example (teamwork, conflict, failure, initiative, deadlines)",
    "resume": "questions drilling into THIS student's own projects, internships, skills and certifications, the way an interviewer reads a resume",
    "case": "short case or guesstimate questions suited to the role (structured problem-solving out loud)",
}


def interview_questions(student, *, job_role: str, company_name: str, domain: str, interview_type: str) -> list[dict]:
    """Mock-interview questions with answer guidance, for one interview type."""
    kind = INTERVIEW_TYPES.get(interview_type, INTERVIEW_TYPES["mixed"])
    profile = (
        f"\nThe student's profile (use it for resume-based questions):\n{_profile(student)}\n"
        if interview_type == "resume" else ""
    )
    prompt = f"""You are preparing a final-year Indian college student for a campus interview.
Role: {job_role}. Company: {company_name} (domain: {domain}).
{profile}
Write 10 interview questions: {kind}.
For each, give concise answer guidance: the key points to cover in 2-4 sentences
(suggest STAR structure for behavioural questions, a framework for case questions).

Return ONLY a JSON array: [{{"question": "...", "answer": "...", "type": "hr|technical|behavioural|resume|case"}}]"""
    data = _ask(prompt, feature="coach.interview_questions", effort="low")
    out = []
    for item in data if isinstance(data, list) else []:
        if isinstance(item, dict) and _str(item.get("question")) and _str(item.get("answer")):
            out.append({"question": _str(item["question"], 600), "answer": _str(item["answer"], 1500),
                        "type": _str(item.get("type"), 20) or interview_type})
    if not out:
        raise CoachUnavailable("The AI coach did not return any questions. Please try again.")
    return out[:12]


def evaluate_answer(
    *, question: str, answer: str, job_role: str, company_name: str, delivery: Optional[dict] = None,
) -> dict:
    """Marks out of 10 per dimension, an overall out of 100, and feedback."""
    if delivery:
        how = (
            "Student's answer, SPOKEN aloud and transcribed by the browser's speech recognition. "
            "Ignore missing punctuation and obvious mis-transcriptions. Judge \"confidence\" from how "
            "direct and assertive the wording is. Delivery was measured separately: "
            f"{delivery['wpm']} words per minute over {delivery['duration_seconds']} seconds, "
            f"{delivery['filler_count']} filler words. Mention delivery in your improvements only if it "
            "clearly hurt the answer"
        )
    else:
        how = "Student's answer (typed, so judge \"confidence\" from how assertive and direct the wording is)"
    prompt = f"""You are an interviewer at {company_name} evaluating a final-year Indian
college student's answer in a mock interview for the role of {job_role}.

Question: {_str(question, 1000)}

{how}:
\"\"\"{_str(answer, 4000)}\"\"\"

Mark each dimension out of 10:
- content: does it actually answer the question, with the right substance
- clarity: structure and ease of following
- confidence: direct, owns their work, no excessive hedging
- examples: concrete, specific examples or evidence (STAR for behavioural questions)
- technical: technical correctness (for a non-technical question, mark how sound the reasoning is)

Be a fair but demanding interviewer: a vague two-line answer should not score above 4 anywhere.

Return ONLY a JSON object:
{{"scores": {{"content": 0, "clarity": 0, "confidence": 0, "examples": 0, "technical": 0}},
  "overall": 0-100,
  "strengths": ["..."], "improvements": ["specific, actionable"],
  "better_answer": "a model answer in the student's voice, 80-150 words"}}"""
    data = _ask(prompt, feature="coach.evaluate_answer", max_tokens=8000, effort="low")
    if not isinstance(data, dict):
        raise CoachUnavailable("The evaluation could not be read. Please try again.")
    raw = data.get("scores") if isinstance(data.get("scores"), dict) else {}
    scores = {}
    for k in SCORE_KEYS:
        try:
            scores[k] = max(0.0, min(float(raw.get(k, 0)), 10.0))
        except (TypeError, ValueError):
            scores[k] = 0.0
    try:
        overall = max(0.0, min(float(data.get("overall")), 100.0))
    except (TypeError, ValueError):
        overall = sum(scores.values()) / len(scores) * 10
    return {
        "scores": scores,
        "overall": round(overall),
        "strengths": _strs(data.get("strengths"), 4),
        "improvements": _strs(data.get("improvements"), 5),
        "better_answer": _str(data.get("better_answer"), 1500),
    }


def diagnose_rejection(
    student,
    *,
    company_name: str,
    job_role: str,
    stage_reached: str,
    rejection_reason: Optional[str],
    readiness: Optional[dict],
) -> dict:
    prompt = f"""A student was not selected in a campus recruitment drive. Diagnose why,
honestly but kindly, so they can recover.

Drive: {company_name}, role {job_role}
Stage they were dropped at: {stage_reached}
Reason recorded by the placement cell: {rejection_reason or 'none recorded'}

Student:
{_profile(student)}

Readiness assessment for this role:
{_readiness_lines(readiness)}

Only claim what the evidence supports; when a reason is a probability, say "likely".

Keep each reason to one or two sentences and each competency to a short phrase.

Return ONLY a JSON object:
{{"probable_reasons": ["2-4 likely reasons"],
  "competencies": ["2-4 competencies to improve, most important first"],
  "resources": [{{"title": "free resource name", "why": "what it fixes"}}]}}"""
    data = _ask(prompt, feature="coach.diagnose_rejection", effort="medium")
    if not isinstance(data, dict):
        raise CoachUnavailable("The diagnosis could not be read. Please try again.")
    resources = []
    for r in data.get("resources") if isinstance(data.get("resources"), list) else []:
        if isinstance(r, dict) and _str(r.get("title")):
            resources.append({"title": _str(r["title"], 160), "why": _str(r.get("why"), 300)})
    return {
        "probable_reasons": _strs(data.get("probable_reasons"), 4),
        "competencies": _strs(data.get("competencies"), 4, 300),
        "resources": resources[:5],
    }



# ---------------------------------------------------------------------------
# Group discussion practice
# ---------------------------------------------------------------------------

#: The three simulated peers. Fixed, distinct temperaments, so a discussion has
#: someone to agree with, someone to push back on, and someone who keeps it moving.
GD_PEERS = [
    {"name": "Aditi", "style": "data-driven and supportive of the motion; cites figures and examples"},
    {"name": "Rahul", "style": "contrarian; challenges assumptions, sometimes interrupts, argues the other side"},
    {"name": "Sneha", "style": "balanced; summarises, brings in quieter voices, steers towards a conclusion"},
]

GD_SCORE_KEYS = ("initiation", "content", "building_on_others", "clarity", "confidence", "leadership")


def _transcript_text(transcript: list[dict], student_name: str) -> str:
    lines = []
    for t in transcript[-30:]:
        who = student_name if t.get("speaker") == "you" else t.get("speaker", "?")
        lines.append(f"{who}: {_str(t.get('text'), 1200)}")
    return "\n".join(lines) or "(nobody has spoken yet)"


def gd_turn(*, topic: str, transcript: list[dict], student_name: str) -> list[dict]:
    """The next one or two remarks from the simulated peers."""
    peers = "\n".join(f"- {p['name']}: {p['style']}" for p in GD_PEERS)
    prompt = f"""You are simulating three final-year college students in a campus placement
group discussion (GD). The fourth participant, {student_name}, is a real student practising.

Topic: {_str(topic, 300)}
Simulated participants:
{peers}

Discussion so far:
{_transcript_text(transcript, student_name)}

Write the next 1 or 2 remarks from the simulated participants (not {student_name}).
Rules:
- Each remark is 1-3 sentences, spoken style, the way Indian engineering students talk in a GD.
- React to what was just said. If {student_name} spoke last, at least one remark must respond
  to their point directly (agree and extend, or challenge it).
- Stay in character. Rahul may interrupt or disagree. Do not all agree with each other.
- Leave room for {student_name} to come back in; never conclude the discussion yourselves.

Return ONLY a JSON array: [{{"speaker": "Aditi|Rahul|Sneha", "text": "..."}}]"""
    data = _ask(prompt, feature="coach.gd_turn", max_tokens=4000, effort="low")
    names = {p["name"] for p in GD_PEERS}
    out = [
        {"speaker": d["speaker"], "text": _str(d.get("text"), 600)}
        for d in (data if isinstance(data, list) else [])
        if isinstance(d, dict) and d.get("speaker") in names and _str(d.get("text"))
    ]
    if not out:
        raise CoachUnavailable("The discussion stalled. Please try again.")
    return out[:2]


def gd_evaluate(*, topic: str, transcript: list[dict], student_name: str) -> dict:
    prompt = f"""You are a placement-cell GD evaluator. Assess ONLY {student_name}'s contribution
to this practice group discussion. The other three participants were simulated.

Topic: {_str(topic, 300)}

Transcript:
{_transcript_text(transcript, student_name)}

Mark {student_name} out of 10 on each:
- initiation: did they open or redirect the discussion usefully
- content: substance, facts, examples, relevance to the topic
- building_on_others: did they listen and respond to others' points, not just make their own
- clarity: structured, easy-to-follow points
- confidence: assertive without being aggressive; held their ground when challenged
- leadership: summarising, moving the group forward, including others

Be fair but demanding: someone who spoke once or twice cannot score above 5 on most of these.

Return ONLY a JSON object:
{{"scores": {{"initiation": 0, "content": 0, "building_on_others": 0, "clarity": 0, "confidence": 0, "leadership": 0}},
  "overall": 0-100, "summary": "two sentences",
  "strengths": ["..."], "improvements": ["specific, actionable"],
  "better_line": "one sentence {student_name} could have said at a key moment, and when"}}"""
    data = _ask(prompt, feature="coach.gd_evaluate", max_tokens=6000, effort="medium")
    if not isinstance(data, dict):
        raise CoachUnavailable("The evaluation could not be read. Please try again.")
    raw = data.get("scores") if isinstance(data.get("scores"), dict) else {}
    scores = {}
    for k in GD_SCORE_KEYS:
        try:
            scores[k] = max(0.0, min(float(raw.get(k, 0)), 10.0))
        except (TypeError, ValueError):
            scores[k] = 0.0
    try:
        overall = max(0.0, min(float(data.get("overall")), 100.0))
    except (TypeError, ValueError):
        overall = sum(scores.values()) / len(scores) * 10
    return {
        "scores": scores,
        "overall": round(overall),
        "summary": _str(data.get("summary"), 600),
        "strengths": _strs(data.get("strengths"), 4),
        "improvements": _strs(data.get("improvements"), 5),
        "better_line": _str(data.get("better_line"), 400),
    }


# ---------------------------------------------------------------------------
# Role-specific resume (Premium)
# ---------------------------------------------------------------------------


def tailor_resume(*, base: dict, achievements: list[dict], role: str, company: Optional[str],
                  job_description: Optional[str], requirements: list[str]) -> dict:
    """A tailored version of the student's resume for one role.

    Works only from what the student has: it may choose, order and re-word,
    never add. The caller (services.role_resume) enforces that - unknown
    achievement ids and skills the student has not shown are dropped there,
    whatever the model returns."""
    import json as _json

    items = "\n".join(_json.dumps(a, ensure_ascii=False) for a in achievements) or "(none)"
    target = role + (f" at {company}" if company else "")
    jd = (job_description or "").strip()
    prompt = f"""You are tailoring a student's resume for one target: {target}. The student is a college
student in India applying for a graduate or internship role.

The student's current resume text:
- Headline: {base.get("headline") or "(none)"}
- Summary: {base.get("summary") or "(none)"}
- Skill groups: {_json.dumps(base.get("skills") or [], ensure_ascii=False)}
- Education: {_json.dumps(base.get("education") or [], ensure_ascii=False)}

The student's projects, internships, competitions, certifications and publications (one JSON per line;
"id" identifies each):
{items}

What this role usually asks for: {", ".join(requirements) or "(no list on file)"}
{("The job description the student pasted:" + chr(10) + jd[:4000]) if jd else ""}

Write the tailored version. Strict rules - a resume must be true:
- Use ONLY facts present above. Never invent a project, employer, metric, date, grade, tool or skill.
- You may choose which achievements to include, order them by relevance to the role, and re-word each
  description to lead with what matters for this role - but every claim must already be in its title,
  description or skills.
- Skills: only skills that already appear in the skill groups or an achievement's skills. You may
  regroup and reorder them so the role's skills come first.
- Skills the role asks for that the student has NOT shown go in "gaps", never on the resume.
- Headline under 110 characters; summary two or three sentences, under 600 characters.

Return one JSON object and nothing else:
{{
  "headline": "...",
  "summary": "...",
  "skills": [{{"group": "Languages", "items": ["..."]}}],
  "include": [ids of achievements to keep, most relevant first],
  "descriptions": {{"<id>": "re-worded description, under 500 characters"}},
  "section_order": ["summary", "skills", "project", "internship", "education", "competition",
                    "certification", "publication", "extra"],
  "changes": ["three to six short notes on what you changed and why"],
  "gaps": ["skills or experience the role asks for that the student has not shown"]
}}"""
    data = _ask(prompt, feature="resume.tailor", max_tokens=12000, effort="medium")
    if not isinstance(data, dict):
        raise CoachUnavailable("The AI coach's answer could not be read. Please try again.")
    return data


def suggest_projects(*, kind: str, profile: dict, focus: Optional[str], avoid: list[str]) -> list[dict]:
    """Three project ideas for one student: ``kind`` "industry" or "research".

    ``profile`` is what we know about the student (programme, skills, target
    roles, the skills those roles still need, what their target employers have
    published). The caller (services.project_ideas) cleans whatever comes back."""
    import json as _json

    if kind == "research":
        brief = """Suggest three RESEARCH or deep-tech project ideas: an open question the student could
investigate over a semester or two, the kind that leads to a final-year project, a paper, a patent
search or a postgraduate application. Each must be doable by an undergraduate with college resources and
free tools, and honest about what is unknown.

For each idea give "research_question" (one sentence), "approach" (how they would investigate it),
"tools" (free tools, public datasets or kits that suit it, named only if they genuinely exist and are
well known), "search_terms" (four to six phrases to search for in Google Scholar or IEEE Xplore to find
the existing literature) and "outcome" (what a good result looks like: a report, a prototype, a dataset).

Do NOT cite papers, authors, journals, URLs or statistics. You cannot check them, and a student would
rely on them. The search terms are how they find the real literature."""
        extra = '"research_question": "...", "approach": "...", "tools": ["..."], "search_terms": ["..."], "outcome": "..."'
    else:
        brief = """Suggest three INDUSTRY project ideas: a project that a recruiter for the student's target
roles would recognise as real work, that uses skills the student has and builds the ones their roles still
need. Where the student's target employers have published what they are building (listed below), ground
at least one idea in that, and say which item it relates to. Never claim anything about a company that is
not in that list.

For each idea give "problem" (the real-world problem, one or two sentences), "why_it_matters" (why an
employer in this field would value it), "steps" (four to seven concrete build steps), "deliverables"
(what they put on GitHub and in their resume) and "related_to" (the employer item it builds on, or "")."""
        extra = ('"problem": "...", "why_it_matters": "...", "steps": ["..."], "deliverables": "...", '
                 '"related_to": "..."')

    prompt = f"""You are a placement mentor at an Indian college, suggesting projects to one student.

{brief}

About the student (JSON):
{_json.dumps(profile, ensure_ascii=False)}

{("The student asked to focus on: " + focus) if focus else "The student did not name a focus."}
Do not repeat or closely resemble these projects they already have or were already given: {_json.dumps(avoid, ensure_ascii=False)}

Pitch the difficulty at their semester and skills: stretching, but finishable. Plain, specific language,
no buzzwords. Titles under 80 characters, summaries under 300.

Return one JSON object and nothing else:
{{"ideas": [{{"title": "...", "summary": "...", "difficulty": "beginner|intermediate|advanced",
"weeks": number of weeks part-time, "skills_used": ["skills they already have"],
"skills_new": ["skills it will teach them"], {extra}}}]}}"""
    data = _ask(prompt, feature=f"projects.{kind}", max_tokens=12000, effort="medium")
    ideas = data.get("ideas") if isinstance(data, dict) else None
    if not isinstance(ideas, list) or not ideas:
        raise CoachUnavailable("The AI coach's answer could not be read. Please try again.")
    return [i for i in ideas if isinstance(i, dict)]
