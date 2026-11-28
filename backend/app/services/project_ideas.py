"""AI project ideas (``models.project_idea``): Premium and Gold only.

``generate`` checks the month's allowance, asks the coach for three ideas
built from what we know about the student, cleans the answer (lengths, list
sizes, a difficulty from the known set) and stores them. A failed AI call
spends nothing.

Free students see what the feature is and an upgrade link; the allowance for
Free is 0, so ``entitlements.check`` says the feature isn't in their plan.
"""

from typing import Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.achievement import PROJECT, Achievement
from app.models.project_idea import INDUSTRY, RESEARCH, ProjectIdea
from app.models.student import Student
from app.services import coach_ai, entitlements, learning, readiness, tech_radar
from app.services import skills as skills_service

FEATURE = {INDUSTRY: "industry_projects", RESEARCH: "research_ideas"}
DIFFICULTIES = ("beginner", "intermediate", "advanced")
MAX_KEPT = 60


def _s(v, n: int) -> Optional[str]:
    return str(v).strip()[:n] or None if v is not None and str(v).strip() else None


def _list(v, n_items: int, n_chars: int) -> list[str]:
    if not isinstance(v, list):
        return []
    out = []
    for x in v:
        s = _s(x, n_chars)
        if s and s.lower() not in {o.lower() for o in out}:
            out.append(s)
    return out[:n_items]


def clean(kind: str, raw: dict) -> Optional[dict]:
    title = _s(raw.get("title"), 200)
    if not title:
        return None
    weeks = raw.get("weeks")
    try:
        weeks = max(1, min(52, int(weeks)))
    except (TypeError, ValueError):
        weeks = None
    diff = str(raw.get("difficulty") or "").lower()
    if kind == RESEARCH:
        details = {"research_question": _s(raw.get("research_question"), 500), "approach": _s(raw.get("approach"), 1500),
                   "tools": _list(raw.get("tools"), 8, 120), "search_terms": _list(raw.get("search_terms"), 8, 120),
                   "outcome": _s(raw.get("outcome"), 600)}
    else:
        details = {"problem": _s(raw.get("problem"), 600), "why_it_matters": _s(raw.get("why_it_matters"), 600),
                   "steps": _list(raw.get("steps"), 8, 300), "deliverables": _s(raw.get("deliverables"), 600),
                   "related_to": _s(raw.get("related_to"), 300)}
    return {"kind": kind, "title": title, "summary": _s(raw.get("summary"), 600), "details": details,
            "skills_used": _list(raw.get("skills_used"), 10, 60), "skills_new": _list(raw.get("skills_new"), 10, 60),
            "difficulty": diff if diff in DIFFICULTIES else None, "weeks": weeks}


def profile(db: Session, student: Student, kind: str) -> dict:
    have = [g["label"] for g in skills_service.grouped(db, student.id)] or skills_service.split_skills(student.skills)
    out = {
        "programme": student.programme, "branch": student.branch, "semester": student.semester,
        "skills": have[:30],
        "target_roles": [t["role"] + (f" at {t['company']}" if t.get("company") else "")
                         for t in readiness.targets_of(student)][:5],
        "skills_their_roles_still_need": [g["label"] for g in learning.missing_skills(db, student)][:10],
    }
    if kind == INDUSTRY:
        news = []
        for key, name in list(tech_radar.student_companies(db, student).items())[:5]:
            for d in tech_radar.for_company(db, name, limit=2):
                news.append({"company": d["company"], "title": d["title"], "skills": d["skills"][:5]})
        out["what_their_target_employers_published"] = news[:8]
    return out


def _avoid(db: Session, student: Student) -> list[str]:
    titles = [t for (t,) in db.query(Achievement.title)
              .filter(Achievement.student_id == student.id, Achievement.kind == PROJECT)]
    titles += [t for (t,) in db.query(ProjectIdea.title).filter(ProjectIdea.student_id == student.id)
               .order_by(ProjectIdea.created_at.desc()).limit(30)]
    return titles[:40]


def generate(db: Session, student: Student, kind: str, focus: Optional[str]) -> list[ProjectIdea]:
    """Raises ``entitlements.QuotaExceeded`` or ``coach_ai.CoachUnavailable``."""
    feature = FEATURE[kind]
    entitlements.check(db, student, feature)
    raw = coach_ai.suggest_projects(kind=kind, profile=profile(db, student, kind), focus=focus,
                                    avoid=_avoid(db, student))
    rows = [ProjectIdea(student_id=student.id, focus=focus, **c) for c in (clean(kind, r) for r in raw[:3]) if c]
    if not rows:
        raise coach_ai.CoachUnavailable("The AI coach's answer could not be read. Please try again.")
    db.add_all(rows)
    entitlements.count(db, student, feature)
    db.commit()
    _prune(db, student)
    return rows


def _prune(db: Session, student: Student) -> None:
    """Keep the newest ``MAX_KEPT`` ideas the student hasn't acted on."""
    old = (db.query(ProjectIdea).filter(ProjectIdea.student_id == student.id, ProjectIdea.status == "idea")
           .order_by(ProjectIdea.created_at.desc()).offset(MAX_KEPT).all())
    for r in old:
        db.delete(r)
    if old:
        db.commit()


def to_dict(r: ProjectIdea) -> dict:
    return {"id": r.id, "kind": r.kind, "title": r.title, "summary": r.summary, "details": r.details or {},
            "skills_used": r.skills_used or [], "skills_new": r.skills_new or [], "difficulty": r.difficulty,
            "weeks": r.weeks, "focus": r.focus, "status": r.status, "created_at": r.created_at.isoformat()}


def access(db: Session, student: Student) -> dict:
    plan = entitlements.plan_of(db, student)["plan"]
    out = {}
    for kind, feature in FEATURE.items():
        limit = entitlements.FEATURES[feature][1][plan]
        out[kind] = {"limit": limit, "used": entitlements.used_this_month(db, student, feature)}
    return {"plan": plan, **out}


def listing(db: Session, student: Student) -> dict:
    rows = (db.query(ProjectIdea).filter(ProjectIdea.student_id == student.id)
            .order_by(ProjectIdea.created_at.desc(), ProjectIdea.id).all())
    return {"ideas": [to_dict(r) for r in rows], "access": access(db, student),
            "ai_available": bool(settings.ANTHROPIC_API_KEY.strip()),
            "site_url": settings.PROJECTS_SITE_URL.strip() or None}
