"""Role-specific placement readiness, out of 100.

The same student can be 78 for Software Developer and 52 for Data Analyst, so
readiness is always computed *for a role*. Seven components, weighted:

    technical/domain skills 25   aptitude & reasoning 15   communication 15
    resume & portfolio      10   projects & internships 15 interview 15
    professional behaviour   5

Like the matcher, this is deterministic arithmetic over recorded evidence, and
every component reports what it was computed from. Two rules keep it honest:

* **No evidence, no number.** Aptitude, communication, interview performance and
  professional behaviour can only be scored from something the student has
  actually done - a mock exam, an evaluated mock-interview answer, a real round,
  training attendance. Without it the component is ``None`` ("not assessed
  yet"), never a guessed mid-point. The headline score is taken over the
  components that *are* assessed, and ``coverage`` says how much of the picture
  that is, so a 70 from two components is never mistaken for a 70 from seven.
* **Verified beats claimed.** A skill backed by completed training counts in
  full; one an officer recorded slightly less; one the student only declared
  less again - the same trust ordering ``student_skills`` already keeps.

This is separate from ``Student.readiness_score``, the college's rule-based
profile score that feeds risk banding and reports. That one is not role-aware
and is not changed here.
"""

import re
from dataclasses import dataclass, field
from typing import Iterable, Optional

from sqlalchemy.orm import Session

from app.models.coach import EXAM, GD, INTERVIEW, PracticeAttempt
from app.models.company import Company, CompanyRole
from app.models.drive import DriveParticipant, DriveRoundResult
from app.models.student import Student
from app.models.student_skill import OFFICER, STUDENT, TRAINING
from app.models.training import StudentTraining, TrainingModule
from app.services.achievements import TEXT_TRUST
from app.services.achievements import counts as achievement_counts
from app.services.achievements import rows_for_many as achievements_for_many
from app.services.achievements import split_items
from app.services.skills import grouped_many, normalise

WEIGHTS = {
    "technical": 25,
    "aptitude": 15,
    "communication": 15,
    "resume": 10,
    "projects": 15,
    "interview": 15,
    "professional": 5,
}

LABELS = {
    "technical": "Technical / domain skills",
    "aptitude": "Aptitude & reasoning",
    "communication": "Communication",
    "resume": "Resume & portfolio",
    "projects": "Projects & internships",
    "interview": "Interview performance",
    "professional": "Professional behaviour",
}

#: How much a skill counts toward a role, by the strongest source behind it.
SKILL_TRUST = {TRAINING: 1.0, OFFICER: 0.85, STUDENT: 0.7}

# ---------------------------------------------------------------------------
# Role catalogue
#
# What a fresher is expected to bring to the common campus roles. Each entry is
# a skill *area* with the spellings that satisfy it, because "Java" and "C++"
# both answer "a programming language". Deliberately short: a list of twenty
# would make every student look unready.
# ---------------------------------------------------------------------------

_PROG = ["python", "java", "c++", "c#", "javascript", "go", "c", "kotlin"]
_SQL = ["sql", "mysql", "postgresql", "dbms", "oracle", "mongodb", "database"]

ROLE_CATALOGUE: dict[str, list[tuple[str, list[str], float]]] = {
    "Software Developer": [
        ("A programming language", _PROG, 1.0),
        ("Data structures & algorithms", ["dsa", "data structures", "algorithms"], 1.0),
        ("Object-oriented programming", ["oop", "oops", "object oriented"], 0.6),
        ("SQL / databases", _SQL, 0.8),
        ("Git", ["git", "github"], 0.4),
        ("A web or app framework", ["react", "node", "django", "spring", "flask", "angular", "android", "express"], 0.5),
    ],
    "Full Stack Developer": [
        ("HTML & CSS", ["html", "css", "tailwind"], 0.8),
        ("JavaScript / TypeScript", ["javascript", "typescript", "js"], 1.0),
        ("A frontend framework", ["react", "angular", "vue", "next.js"], 0.8),
        ("A backend framework", ["node", "express", "django", "flask", "spring", "fastapi"], 0.8),
        ("Databases", _SQL, 0.6),
        ("Git", ["git", "github"], 0.4),
    ],
    "Data Analyst": [
        ("SQL", ["sql", "mysql", "postgresql"], 1.0),
        ("Excel", ["excel", "spreadsheets", "google sheets"], 0.8),
        ("Python or R for analysis", ["python", "pandas", "r", "numpy"], 0.8),
        ("Statistics", ["statistics", "probability"], 0.7),
        ("Data visualisation", ["power bi", "tableau", "matplotlib", "data visualization", "data visualisation", "looker"], 0.8),
    ],
    "Data Scientist": [
        ("Python", ["python", "pandas", "numpy"], 1.0),
        ("Machine learning", ["machine learning", "ml", "scikit-learn", "sklearn"], 1.0),
        ("Statistics", ["statistics", "probability"], 0.8),
        ("Deep learning", ["deep learning", "tensorflow", "pytorch", "keras", "nlp", "computer vision"], 0.6),
        ("SQL", ["sql", "mysql", "postgresql"], 0.6),
    ],
    "QA / Test Engineer": [
        ("Software testing", ["testing", "manual testing", "software testing", "test cases"], 1.0),
        ("Test automation", ["selenium", "cypress", "playwright", "automation testing", "appium"], 0.8),
        ("A programming language", _PROG, 0.6),
        ("SQL", ["sql", "mysql"], 0.5),
    ],
    "DevOps / Cloud Engineer": [
        ("Linux", ["linux", "unix"], 0.9),
        ("A cloud platform", ["aws", "azure", "gcp", "google cloud", "cloud computing"], 1.0),
        ("Containers", ["docker", "kubernetes"], 0.8),
        ("CI/CD", ["jenkins", "ci/cd", "github actions", "gitlab ci"], 0.6),
        ("Scripting", ["python", "bash", "shell scripting", "shell"], 0.6),
    ],
    "Business Analyst": [
        ("Excel", ["excel", "spreadsheets"], 0.8),
        ("SQL", ["sql", "mysql"], 0.7),
        ("Requirements & process analysis", ["business analysis", "requirements gathering", "jira", "agile", "uml"], 0.6),
        ("Dashboards", ["power bi", "tableau"], 0.6),
    ],
    "Embedded Systems Engineer": [
        ("C / C++", ["c", "c++", "embedded c"], 1.0),
        ("Microcontrollers", ["embedded", "arduino", "microcontroller", "8051", "arm", "stm32", "raspberry pi"], 1.0),
        ("Digital electronics", ["digital electronics", "circuits", "vlsi", "verilog"], 0.7),
        ("RTOS / embedded Linux", ["rtos", "freertos", "linux"], 0.4),
    ],
    "Mechanical Design Engineer": [
        ("CAD", ["autocad", "solidworks", "catia", "creo", "fusion 360", "cad"], 1.0),
        ("Simulation & analysis", ["ansys", "fea", "cfd"], 0.7),
        ("Manufacturing", ["manufacturing", "gd&t", "cnc"], 0.6),
    ],
    "Electrical Engineer": [
        ("Power systems", ["power systems", "electrical machines", "power electronics"], 1.0),
        ("MATLAB / Simulink", ["matlab", "simulink"], 0.7),
        ("PLC / SCADA", ["plc", "scada"], 0.7),
    ],
}

# Title keywords -> catalogue entry. Checked in order; first hit wins, so the
# more specific titles come first.
_TITLE_RULES: list[tuple[tuple[str, ...], str]] = [
    (("full stack", "fullstack", "mern", "web developer", "frontend", "front end", "backend", "back end"), "Full Stack Developer"),
    (("data scien", "machine learning", "ml engineer", "ai engineer"), "Data Scientist"),
    (("data analy", "analytics", "power bi", "bi developer"), "Data Analyst"),
    (("business analy",), "Business Analyst"),
    (("qa", "test", "quality assurance"), "QA / Test Engineer"),
    (("devops", "cloud", "sre", "site reliability"), "DevOps / Cloud Engineer"),
    (("embedded", "firmware", "vlsi"), "Embedded Systems Engineer"),
    (("mechanical", "design engineer", "cad"), "Mechanical Design Engineer"),
    (("electrical", "power systems"), "Electrical Engineer"),
    (("software", "developer", "sde", "programmer", "engineer trainee", "graduate engineer", "java", "python"), "Software Developer"),
]


def catalogue_role(title: Optional[str]) -> Optional[str]:
    """The catalogue entry a free-text job title most plausibly means."""
    t = normalise(title or "")
    if not t:
        return None
    for name in ROLE_CATALOGUE:
        if normalise(name) == t:
            return name
    for keywords, name in _TITLE_RULES:
        if any(re.search(r"\b" + re.escape(k), t) for k in keywords):
            return name
    return None


@dataclass
class Requirement:
    label: str
    aliases: list[str]
    weight: float = 1.0


def _skill_matches(alias: str, skill: str) -> bool:
    """``alias`` satisfied by a student's (normalised) ``skill``.

    Whole-word so "r" does not match "react", but containment so "data
    structures and algorithms" satisfies "data structures".
    """
    if alias == skill:
        return True
    return re.search(r"(?<![\w+#])" + re.escape(alias) + r"(?![\w+#])", skill) is not None


def requirements_for(
    db: Optional[Session],
    *,
    role: str,
    college_id: Optional[int] = None,
    explicit_skills: Iterable[str] = (),
    job_description: Optional[str] = None,
) -> tuple[list[Requirement], str]:
    """What a role asks for, and where that list came from.

    Precedence: skills the student (or the recommender) attached to the target
    -> a role the college has on file with recorded skills -> the college's
    competency framework (services.competencies), which is the standard
    catalogue unless the college has changed it. A job description, when there
    is one, adds any framework skill it names.
    """
    from app.services import competencies

    explicit = [normalise(s) for s in explicit_skills if normalise(s)]
    if explicit:
        reqs, source = [Requirement(s, [s]) for s in dict.fromkeys(explicit)], "your target role"
    else:
        reqs, source = [], ""
        if db is not None and college_id is not None:
            row = (
                db.query(CompanyRole)
                .join(Company, CompanyRole.company_id == Company.id)
                .filter(
                    Company.college_id == college_id,
                    CompanyRole.title.ilike(role.strip()),
                    CompanyRole.skills.isnot(None),
                )
                .first()
            )
            if row and row.skills:
                skills = [normalise(s) for s in row.skills.split(",") if normalise(s)]
                reqs = [Requirement(s, [s]) for s in dict.fromkeys(skills)]
                source = "the role your college has on file"
        if not reqs:
            found = competencies.resolve(db, college_id, role)
            if found:
                reqs = [Requirement(label, list(aliases), w) for label, aliases, w in found["requirements"]]
                source = (f"the standard {found['name']} profile" if found["source"] == competencies.STANDARD
                          else f"your college's {found['name']} profile")

    if job_description:
        jd = normalise(job_description)
        have = {a for r in reqs for a in r.aliases}
        for entries in [r["requirements"] for r in competencies.effective(db, college_id)]:
            for _label, aliases, _w in entries:
                # len > 2 keeps "c", "go", "r", "ml" from matching stray prose.
                for hit in aliases:
                    if len(hit) > 2 and hit not in have and _skill_matches(hit, jd):
                        reqs.append(Requirement(hit, [hit], 0.6))
                        have.add(hit)
        if reqs and not source:
            source = "the job description"
    return reqs, source


# ---------------------------------------------------------------------------
# Evidence
# ---------------------------------------------------------------------------


@dataclass
class Evidence:
    """Everything the score reads, gathered once. Plain data, so the scoring
    itself can be unit-tested without a database."""

    skills: list[dict] = field(default_factory=list)  # services.skills.grouped()
    has_resume: bool = False
    linkedin: bool = False
    github: bool = False
    certifications: Optional[str] = None
    projects: Optional[str] = None
    internships: Optional[str] = None
    #: services.achievements.counts() once the student has achievement rows;
    #: None means only the free text above exists, and is counted instead.
    achievements: Optional[dict] = None
    #: [{"score": 0-100, "detail": {...}}], newest first
    exams: list[dict] = field(default_factory=list)
    interviews: list[dict] = field(default_factory=list)
    gds: list[dict] = field(default_factory=list)
    #: Real interview rounds decided: (passed: bool) per round result
    round_outcomes: list[bool] = field(default_factory=list)
    attendance: list[float] = field(default_factory=list)
    aptitude_training_scores: list[float] = field(default_factory=list)


def gather(db: Session, student: Student) -> Evidence:
    return gather_many(db, [student])[student.id]


#: How many recent practice attempts per student the score reads. Older ones
#: are history; readiness is about now.
_RECENT_ATTEMPTS = 60


def gather_many(db: Session, students: list[Student]) -> dict[int, Evidence]:
    """Evidence for a cohort in a fixed number of queries, not five per student -
    the staff readiness view scores a whole batch at once."""
    ids = [s.id for s in students]
    attempts: dict[int, list[PracticeAttempt]] = {i: [] for i in ids}
    rounds: dict[int, list[bool]] = {i: [] for i in ids}
    training: dict[int, list] = {i: [] for i in ids}
    if ids:
        for a in (
            db.query(PracticeAttempt)
            .filter(PracticeAttempt.student_id.in_(ids))
            .order_by(PracticeAttempt.created_at.desc(), PracticeAttempt.id.desc())
        ):
            if len(attempts[a.student_id]) < _RECENT_ATTEMPTS:
                attempts[a.student_id].append(a)
        for sid, passed in (
            db.query(DriveParticipant.student_id, DriveRoundResult.passed)
            .join(DriveRoundResult, DriveRoundResult.participant_id == DriveParticipant.id)
            .filter(DriveParticipant.student_id.in_(ids), DriveRoundResult.passed.isnot(None))
        ):
            rounds[sid].append(bool(passed))
        for t in (
            db.query(StudentTraining.student_id, StudentTraining.attendance_percent,
                     StudentTraining.mock_test_score, TrainingModule.category)
            .join(TrainingModule, StudentTraining.module_id == TrainingModule.id)
            .filter(StudentTraining.student_id.in_(ids))
        ):
            training[t.student_id].append(t)
    skills_by = grouped_many(db, ids)
    achievements_by = achievements_for_many(db, ids)

    out = {}
    for s in students:
        mine = attempts[s.id]
        out[s.id] = Evidence(
            skills=skills_by[s.id],
            has_resume=bool(s.resume_url),
            linkedin=bool(s.linkedin_url),
            github=bool(s.github_url),
            certifications=s.certifications,
            projects=s.projects,
            internships=s.internships,
            achievements=achievement_counts(achievements_by[s.id]) if achievements_by[s.id] else None,
            exams=[{"score": a.score, "detail": a.detail or {}} for a in mine if a.kind == EXAM],
            interviews=[{"score": a.score, "detail": a.detail or {}} for a in mine if a.kind == INTERVIEW],
            gds=[{"score": a.score, "detail": a.detail or {}} for a in mine if a.kind == GD],
            round_outcomes=rounds[s.id],
            attendance=[t.attendance_percent for t in training[s.id] if t.attendance_percent is not None],
            aptitude_training_scores=[
                t.mock_test_score for t in training[s.id]
                if t.mock_test_score is not None and "aptitude" in (t.category or "").lower()
            ],
        )
    return out


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------


def _count_items(text: Optional[str], *, commas: bool = True) -> int:
    """Projects and internships held only as free text - see
    services.achievements.split_items for how a line is read (internships are
    never split on commas)."""
    return len(split_items(text, commas=commas))


def _mean(xs: list[float]) -> Optional[float]:
    return sum(xs) / len(xs) if xs else None


_APTITUDE_WORDS = ("quant", "logical", "reason", "verbal", "aptitude", "numerical", "cognitive")


def _technical(ev: Evidence, reqs: list[Requirement]) -> dict:
    if not reqs:
        return {"score": None, "evidence": "No skill list for this role yet.",
                "action": "Add the key skills this role needs on the Career page.",
                "matched": [], "missing": []}
    owned = {e["skill"]: e["sources"][0]["source"] for e in ev.skills}
    matched, missing, got, total = [], [], 0.0, 0.0
    for r in reqs:
        total += r.weight
        best = None
        for skill, source in owned.items():
            if any(_skill_matches(a, skill) for a in r.aliases):
                trust = SKILL_TRUST.get(source, 0.7)
                if best is None or trust > best[1]:
                    best = (skill, trust, source)
        if best:
            got += r.weight * best[1]
            matched.append({"requirement": r.label, "skill": best[0], "source": best[2]})
        else:
            missing.append(r.label)
    score = round(got / total * 100) if total else None
    unverified = sum(1 for m in matched if m["source"] == STUDENT)
    evidence = f"{len(matched)} of {len(reqs)} required skill areas on your profile"
    if unverified:
        evidence += f" ({unverified} self-declared only)"
    if missing:
        # "Learn a programming language", not "Learn A programming language".
        def as_object(label: str) -> str:
            return "a" + label[1:] if label.startswith("A ") else label

        action = f"Learn {as_object(missing[0])}" + (f" and {as_object(missing[1])}" if len(missing) > 1 else "") + "."
    elif unverified:
        action = "Get your self-declared skills verified through a training module."
    else:
        action = "Keep these skills sharp with weekly practice problems."
    return {"score": score, "evidence": evidence, "action": action, "matched": matched, "missing": missing}


def _aptitude(ev: Evidence) -> dict:
    pcts: list[float] = []
    for e in ev.exams[:5]:
        cats = (e["detail"] or {}).get("by_category") or {}
        right = total = 0
        for name, pair in cats.items():
            if any(w in name.lower() for w in _APTITUDE_WORDS) and isinstance(pair, (list, tuple)) and len(pair) == 2:
                right += pair[0]
                total += pair[1]
        if total:
            pcts.append(right / total * 100)
        elif not cats:
            pcts.append(e["score"])
    pcts += ev.aptitude_training_scores
    score = _mean(pcts)
    if score is None:
        return {"score": None, "evidence": "No mock aptitude test taken yet.",
                "action": "Take a mock exam in Practice to get assessed."}
    return {"score": round(score), "evidence": f"Average of your last {len(pcts)} aptitude result(s)",
            "action": "Take a timed mock exam twice a week; review every wrong answer."}


def _clarity_confidence(detail: dict) -> Optional[float]:
    s = (detail or {}).get("scores") or {}
    vals = [s[k] for k in ("clarity", "confidence") if isinstance(s.get(k), (int, float))]
    return sum(vals) / len(vals) * 10 if vals else None


def _communication(ev: Evidence) -> dict:
    """Clarity and confidence from evaluated answers and GDs. A spoken answer
    also carries its measured delivery (pace, fillers), weighted in at 30%,
    because how something is said is half of communication and only a spoken
    answer can show it."""
    marks: list[float] = []
    spoken = 0
    for e in ev.interviews[:8]:
        m = _clarity_confidence(e["detail"])
        if m is None:
            continue
        delivery = (e["detail"] or {}).get("delivery")
        if isinstance(delivery, dict) and isinstance(delivery.get("score"), (int, float)):
            m = 0.7 * m + 0.3 * delivery["score"]
            spoken += 1
        marks.append(m)
    gd_marks = [m for m in (_clarity_confidence(e["detail"]) for e in ev.gds[:4]) if m is not None]
    marks += gd_marks
    if not marks:
        return {"score": None, "evidence": "No mock-interview answers or GDs evaluated yet.",
                "action": "Answer mock interview questions in Practice to get feedback."}
    parts = [f"{len(marks) - len(gd_marks)} evaluated answer(s)"]
    if spoken:
        parts.append(f"{spoken} spoken")
    if gd_marks:
        parts.append(f"{len(gd_marks)} group discussion(s)")
    action = (
        "Answer out loud in Practice: spoken answers also measure your pace and filler words."
        if not spoken else
        "Practise a group discussion to show you can hold your own with others." if not gd_marks else
        "Record a 60-second self-introduction daily and tighten it."
    )
    return {"score": round(_mean(marks)), "evidence": "Clarity and confidence across " + ", ".join(parts), "action": action}


def _interview(ev: Evidence) -> dict:
    mock = _mean([e["score"] for e in ev.interviews[:8]])
    real = (sum(ev.round_outcomes) / len(ev.round_outcomes) * 100) if ev.round_outcomes else None
    if mock is None and real is None:
        return {"score": None, "evidence": "No mock or real interviews on record yet.",
                "action": "Practise and get scored on at least five interview answers."}
    parts = []
    if mock is not None:
        parts.append(f"mock answers average {round(mock)}")
    if real is not None:
        parts.append(f"{sum(ev.round_outcomes)} of {len(ev.round_outcomes)} real rounds cleared")
    score = mock if real is None else real if mock is None else (mock + real) / 2
    return {"score": round(score), "evidence": "; ".join(parts).capitalize(),
            "action": "Use STAR structure and a concrete example in every behavioural answer."}


def _certification_trust(ev: Evidence) -> float:
    """0 with none; otherwise how well the best one is backed (see
    services.achievements.trust_of) - a verified certificate earns the full 15."""
    if ev.achievements:
        return ev.achievements["certification_trust"]
    return TEXT_TRUST if ev.certifications and ev.certifications.strip() else 0.0


def _resume(ev: Evidence) -> dict:
    score, have, need = 0, [], []
    for ok, pts, label in (
        (ev.has_resume, 40, "resume uploaded"),
        (ev.linkedin, 15, "LinkedIn"),
        (ev.github, 15, "GitHub"),
        (_certification_trust(ev) > 0, round(15 * _certification_trust(ev)), "certifications"),
        (len(ev.skills) >= 5, 15, "5+ skills listed"),
    ):
        if ok:
            score += pts
            have.append(label)
        else:
            need.append(label)
    return {"score": score,
            "evidence": ("Has " + ", ".join(have)) if have else "Nothing on file yet",
            "action": f"Add {need[0]}." if need else "Tailor your resume to each role you apply for."}


def _projects(ev: Evidence) -> dict:
    """Each item weighted by what backs it (services.achievements.trust_of): a
    project staff verified counts in full, one the student only listed counts
    0.7. Three verified projects and two verified internships score 100; the
    same five unchecked score 70, and the action says how to close the gap."""
    c = ev.achievements
    if c:
        p, i = c["projects"], c["internships"]
        wp, wi = c["weighted_projects"], c["weighted_internships"]
        verified = c["verified_projects"] + c["verified_internships"]
    else:
        p, i = _count_items(ev.projects), _count_items(ev.internships, commas=False)
        wp, wi, verified = p * TEXT_TRUST, i * TEXT_TRUST, 0
    score = round(min(wp, 3) / 3 * 60 + min(wi, 2) / 2 * 40)
    action = (
        "Build one end-to-end project for your target role and put it on GitHub." if p < 2
        else "Apply for an internship, even a short virtual one." if i == 0
        else "Send your projects for verification on the Achievements page - a verified one counts in full."
        if verified < p + i
        else "Quantify the impact of each project on your resume."
    )
    evidence = f"{p} project(s), {i} internship(s) on your profile"
    evidence += f", {verified} verified by the college" if verified else ", none verified yet"
    return {"score": score, "evidence": evidence, "action": action}


def _professional(ev: Evidence) -> dict:
    att = _mean(ev.attendance)
    if att is None:
        return {"score": None, "evidence": "No placement-training attendance recorded yet.",
                "action": "Attend your college's placement training sessions."}
    return {"score": round(min(att, 100)), "evidence": f"Average training attendance {round(att)}%",
            "action": "Keep training attendance above 90%."}


def skill_fit(ev: Evidence, reqs: list[Requirement]) -> dict:
    """How a student's recorded skills cover a role's requirements - the
    technical component on its own, for a recruiter comparing candidates."""
    return _technical(ev, reqs)


def band(score: Optional[float]) -> str:
    if score is None:
        return "not_assessed"
    if score >= 75:
        return "ready"
    if score >= 55:
        return "almost"
    return "building"


def score_role(ev: Evidence, role: str, reqs: list[Requirement], source: str = "") -> dict:
    """The readiness breakdown for one role. Pure: no database."""
    parts = {
        "technical": _technical(ev, reqs),
        "aptitude": _aptitude(ev),
        "communication": _communication(ev),
        "resume": _resume(ev),
        "projects": _projects(ev),
        "interview": _interview(ev),
        "professional": _professional(ev),
    }
    assessed = {k: v for k, v in parts.items() if v["score"] is not None}
    weight_in = sum(WEIGHTS[k] for k in assessed)
    score = round(sum(WEIGHTS[k] * v["score"] for k, v in assessed.items()) / weight_in) if weight_in else None

    components = [
        {"key": k, "label": LABELS[k], "weight": WEIGHTS[k], "score": v["score"],
         "evidence": v["evidence"], "action": v["action"]}
        for k, v in parts.items()
    ]
    # Biggest lift first: an unassessed component is worth assessing (its weight
    # is currently invisible), an assessed one by how far it has to climb.
    def gain(c: dict) -> float:
        return c["weight"] * (60 if c["score"] is None else 100 - c["score"])

    next_actions = [
        {"key": c["key"], "label": c["label"], "action": c["action"]}
        for c in sorted(components, key=gain, reverse=True)[:3]
        if gain(c) > 0
    ]
    return {
        "role": role,
        "score": score,
        "band": band(score),
        "coverage": round(weight_in / sum(WEIGHTS.values()), 2),
        "requirements_source": source,
        "components": components,
        "matched_skills": parts["technical"].get("matched", []),
        "missing_skills": parts["technical"].get("missing", []),
        "next_actions": next_actions,
    }


def targets_of(student: Student) -> list[dict]:
    """The student's target roles as [{"role", "skills", ...}], tolerating junk.
    A target aimed at an employer also carries company_id, company, role_id."""
    out = []
    for t in student.career_targets or []:
        if isinstance(t, dict) and str(t.get("role") or "").strip():
            skills = t.get("skills") if isinstance(t.get("skills"), list) else []
            entry = {"role": str(t["role"]).strip(), "skills": [str(s) for s in skills if str(s).strip()]}
            # An employer's role, from "Target an employer": carried through so
            # the Career page and the plan can name the company.
            for k in ("company_id", "company", "role_id"):
                if t.get(k):
                    entry[k] = t[k]
            out.append(entry)
    return out


def for_role(
    db: Session,
    student: Student,
    role: str,
    *,
    explicit_skills: Iterable[str] = (),
    job_description: Optional[str] = None,
    evidence: Optional[Evidence] = None,
) -> dict:
    reqs, source = requirements_for(
        db, role=role, college_id=student.college_id,
        explicit_skills=explicit_skills, job_description=job_description,
    )
    return score_role(evidence or gather(db, student), role, reqs, source)


def for_targets(db: Session, student: Student) -> list[dict]:
    ev = gather(db, student)
    out = []
    for t in targets_of(student):
        r = for_role(db, student, t["role"], explicit_skills=t["skills"], evidence=ev)
        if t.get("company"):
            # The same role at two employers must stay two lines - in the
            # portal, and in the daily snapshots keyed by this name.
            r = {**r, "role": f"{t['role']} at {t['company']}", "company_id": t.get("company_id")}
            if t.get("role_id") and t["skills"]:
                r["requirements_source"] = f"{t['company']}'s posting for this role"
        out.append(r)
    return out


# ---------------------------------------------------------------------------
# Cohort view, for staff
# ---------------------------------------------------------------------------


def cohort(db: Session, students: list[Student], role: Optional[str] = None, today=None) -> dict:
    """Readiness across a set of students, for the staff Readiness analytics.

    With ``role``, everyone is scored against that one role ("how ready is this
    batch for Data Analyst hiring?"). Without it, each student is scored against
    their own main target, and students who have not set one are counted rather
    than silently scored against a role they never chose.
    """
    from collections import Counter, defaultdict
    from datetime import date, datetime, timedelta

    from app.models.coach import PrepPlan

    today = today or date.today()
    evidence = gather_many(db, students)
    req_cache: dict[tuple, tuple[list[Requirement], str]] = {}

    scored, no_target = [], 0
    for s in students:
        if role:
            target, skills = role, []
        else:
            targets = targets_of(s)
            if not targets:
                no_target += 1
                continue
            target, skills = targets[0]["role"], targets[0]["skills"]
        key = (target.lower(), tuple(sorted(normalise(x) for x in skills)))
        if key not in req_cache:
            req_cache[key] = requirements_for(db, role=target, college_id=s.college_id, explicit_skills=skills)
        reqs, source = req_cache[key]
        scored.append((s, score_role(evidence[s.id], target, reqs, source)))

    values = [r["score"] for _, r in scored if r["score"] is not None]
    bands = Counter(r["band"] for _, r in scored)

    components = []
    for key in WEIGHTS:
        vals = [c["score"] for _, r in scored for c in r["components"] if c["key"] == key and c["score"] is not None]
        components.append({
            "key": key, "label": LABELS[key], "weight": WEIGHTS[key],
            "assessed_share": round(len(vals) / len(scored), 3) if scored else 0,
            "average": round(sum(vals) / len(vals)) if vals else None,
        })

    missing = Counter(m for _, r in scored for m in r["missing_skills"])
    by_branch: dict[str, list[int]] = defaultdict(list)
    for s, r in scored:
        if r["score"] is not None:
            by_branch[s.branch].append(r["score"])

    histogram = [{"bucket": f"{lo}-{lo + 9 if lo < 90 else 100}", "students": 0} for lo in range(0, 100, 10)]
    for v in values:
        histogram[min(int(v) // 10, 9)]["students"] += 1

    # Coach engagement: is the cohort actually using it?
    ids = [s.id for s in students]
    week_ago = today - timedelta(days=7)
    plans = db.query(PrepPlan).filter(PrepPlan.student_id.in_(ids), PrepPlan.is_active.is_(True)).all() if ids else []
    tasks_7d = sum(1 for p in plans for iso in (p.completed or {}).values() if iso >= week_ago.isoformat())
    practised = (
        {sid for (sid,) in db.query(PracticeAttempt.student_id).filter(
            PracticeAttempt.student_id.in_(ids),
            PracticeAttempt.created_at >= datetime.combine(week_ago, datetime.min.time()),
        )} if ids else set()
    )

    attention = sorted(
        ((s, r) for s, r in scored if r["score"] is not None),
        key=lambda sr: sr[1]["score"],
    )[:20]

    return {
        "role": role,
        "headline": {
            "students": len(students),
            "scored": len(scored),
            "no_target": no_target,
            "median": sorted(values)[len(values) // 2] if values else None,
            "ready": bands.get("ready", 0),
            "almost": bands.get("almost", 0),
            "building": bands.get("building", 0),
            "not_assessed": bands.get("not_assessed", 0),
        },
        "histogram": histogram,
        "components": components,
        "missing_skills": [
            {"skill": k, "students": v, "share": round(v / len(scored), 3)}
            for k, v in missing.most_common(10)
        ],
        "by_branch": sorted(
            ({"branch": b, "students": len(v), "average": round(sum(v) / len(v))} for b, v in by_branch.items()),
            key=lambda x: -x["students"],
        ),
        "engagement": {
            "with_target": sum(1 for s in students if targets_of(s)),
            "active_plans": len({p.student_id for p in plans}),
            "practised_7d": len(practised),
            "tasks_done_7d": tasks_7d,
        },
        "attention": [
            {"student_id": s.id, "name": s.full_name, "roll_number": s.roll_number, "branch": s.branch,
             "role": r["role"], "score": r["score"], "coverage": r["coverage"],
             "next_action": r["next_actions"][0]["action"] if r["next_actions"] else None}
            for s, r in attention
        ],
    }
