"""Role-specific resumes (Premium): the student's resume, tailored by the AI to
one role and perhaps one employer (``models.resume.RoleResume``).

The tailoring may choose, order and re-word what the student already has; it
may never add. ``apply`` holds that line whatever the model returns:

* only achievements the student actually has can be included;
* a re-worded description is kept only for an included achievement;
* only skills already on the student's record can be listed - any other skill
  the model names goes to ``gaps`` (what to work on), never onto the resume;
* the rest of the student's own text (contact, education, own sections) is
  carried over untouched.
"""

from typing import Optional

from sqlalchemy.orm import Session

from app.models.resume import RoleResume
from app.models.student import Student
from app.services import coach_ai, entitlements, readiness, resume_builder, skills

FEATURE = "role_resume"
MAX_VERSIONS = 10


def _norm(text: str) -> str:
    return " ".join(str(text).lower().split())


def known_skills(db: Session, student: Student, base: dict) -> dict[str, str]:
    """Every skill the student has shown anywhere: normalised -> label."""
    out: dict[str, str] = {}
    for g in base.get("skills") or []:
        for s in g.get("items") or []:
            out.setdefault(_norm(s), s)
    for g in skills.grouped(db, student.id):
        out.setdefault(_norm(g["label"]), g["label"])
    for r in resume_builder.achievement_rows(db, student):
        for s in r.skills or []:
            out.setdefault(_norm(s), str(s))
    return {k: v for k, v in out.items() if k}


def apply(base: dict, ai: dict, *, achievement_ids: list[int], known: dict[str, str]) -> tuple[dict, dict]:
    """The tailored content and its notes, from the base content and the
    model's answer. Pure, so the rules above are testable without a model."""
    content = {**base}
    content["headline"] = str(ai.get("headline") or base.get("headline") or "").strip()[:120]
    content["summary"] = str(ai.get("summary") or base.get("summary") or "").strip()[:1200]

    have = set(achievement_ids)
    include: list[int] = []
    for raw in ai.get("include") if isinstance(ai.get("include"), list) else []:
        try:
            aid = int(raw)
        except (TypeError, ValueError):
            continue
        if aid in have and aid not in include:
            include.append(aid)
    if not include:  # the model chose nothing: keep everything rather than an empty resume
        include = list(achievement_ids)
    content["hidden"] = [a for a in achievement_ids if a not in include]
    content["achievement_order"] = include

    descriptions = {}
    raw_desc = ai.get("descriptions") if isinstance(ai.get("descriptions"), dict) else {}
    for key, text in raw_desc.items():
        try:
            aid = int(key)
        except (TypeError, ValueError):
            continue
        text = str(text or "").strip()
        if aid in include and text:
            descriptions[str(aid)] = text[:600]
    content["descriptions"] = descriptions

    gaps = [str(g).strip()[:120] for g in (ai.get("gaps") or []) if str(g).strip()] if isinstance(ai.get("gaps"), list) else []
    groups, placed = [], set()
    for g in ai.get("skills") if isinstance(ai.get("skills"), list) else []:
        if not isinstance(g, dict):
            continue
        items = []
        for s in g.get("items") or []:
            key = _norm(s)
            if key in known and key not in placed:
                items.append(known[key])
                placed.add(key)
            elif key and key not in known and str(s).strip() not in gaps:
                gaps.append(str(s).strip()[:120])
        if items:
            groups.append({"group": str(g.get("group") or "Skills").strip()[:60], "items": items[:40]})
    content["skills"] = groups[:8] or base.get("skills") or []

    order = [s for s in ai.get("section_order") or [] if s in resume_builder.SECTIONS]
    content["section_order"] = list(dict.fromkeys(order + [s for s in resume_builder.SECTIONS if s not in order]))

    changes = [str(c).strip()[:200] for c in (ai.get("changes") or []) if str(c).strip()] \
        if isinstance(ai.get("changes"), list) else []
    return content, {"changes": changes[:8], "gaps": list(dict.fromkeys(gaps))[:12]}


def create(db: Session, student: Student, *, role: str, company: Optional[str] = None,
           job_description: Optional[str] = None) -> RoleResume:
    """Check the plan allows another, tailor, store, and spend one use. Raises
    ``entitlements.QuotaExceeded`` or ``coach_ai.CoachUnavailable``."""
    if db.query(RoleResume).filter(RoleResume.student_id == student.id).count() >= MAX_VERSIONS:
        raise ValueError(f"You can keep up to {MAX_VERSIONS} role versions. Delete one first.")
    entitlements.check(db, student, FEATURE)
    base = resume_builder.load(db, student)
    rows = resume_builder.achievement_rows(db, student)
    requirements, _ = readiness.requirements_for(db, role=role, college_id=student.college_id,
                                                 job_description=job_description)
    ai = coach_ai.tailor_resume(
        base=base,
        achievements=[{"id": r.id, "kind": r.kind, "title": r.title, "organisation": r.organisation,
                       "dates": resume_builder._dates(r), "description": r.description,
                       "skills": list(r.skills or [])} for r in rows],
        role=role, company=company, job_description=job_description,
        requirements=[r.label for r in requirements][:20],
    )
    content, notes = apply(base, ai, achievement_ids=[r.id for r in rows],
                           known=known_skills(db, student, base))
    row = RoleResume(student_id=student.id, role=role, company=company or None,
                     job_description=job_description or None, content=content, notes=notes)
    db.add(row)
    entitlements.count(db, student, FEATURE)
    db.commit()
    return row


def summary(r: RoleResume) -> dict:
    return {"id": r.id, "role": r.role, "company": r.company, "created_at": r.created_at.isoformat(),
            "updated_at": r.updated_at.isoformat() if r.updated_at else None}


def listing(db: Session, student: Student) -> list[dict]:
    rows = (db.query(RoleResume).filter(RoleResume.student_id == student.id)
            .order_by(RoleResume.created_at.desc(), RoleResume.id.desc()).all())
    return [summary(r) for r in rows]


def access(db: Session, student: Student) -> dict:
    plan = entitlements.plan_of(db, student)["plan"]
    return {"plan": plan, "used": entitlements.used_this_month(db, student, FEATURE),
            "limit": entitlements.FEATURES[FEATURE][1][plan]}


def role_options(student: Student) -> list[dict]:
    """The student's career targets, to pick from instead of typing."""
    return [{"role": t["role"], "company": t.get("company")} for t in readiness.targets_of(student)]
