"""Curriculum gaps: what the college's employers ask for that its students lack.

**Demand** is read from the college's own books: every live role on a company
(``CompanyRole``, open or on hold, on a company the head has not declined) and
every drive from the past year or still to come. Each is turned into a skill
list by ``readiness.requirements_for`` - the same resolution the student coach
uses, so a role with no recorded skills falls back to the competency
framework. A skill's demand is how many **distinct companies** ask for it: one
company with five similar roles is one voice, not five.

**Supply** is the cohort chosen (a batch, a department, a degree) and, for
each skill in demand, how each student stands on it: backed by completed
training or a verified achievement, on the college's record, only the
student's own word, or missing. The split matters to a curriculum - "nobody
has it" and "everyone says they have it but nobody checked" call for
different fixes.

**The ranking** is demand times shortfall, where a self-declared skill counts
as a third short (the trust ladder elsewhere puts it at 0.7). Nothing here
calls an AI model; it is arithmetic on data already held.
"""

from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models.achievement import Achievement
from app.models.company import Company, CompanyRole
from app.models.drive import Drive
from app.models.student import Student
from app.models.student_skill import OFFICER, STUDENT, TRAINING
from app.services import readiness, skills as skills_svc

LIVE_ROLE_STATUSES = ("open", "on_hold")
DRIVE_LOOKBACK = timedelta(days=365)
VERIFIED, COLLEGE, SELF, MISSING = "verified", "college", "self", "missing"
_LEVEL = {TRAINING: VERIFIED, OFFICER: COLLEGE, STUDENT: SELF}
_RANK = {VERIFIED: 0, COLLEGE: 1, SELF: 2}
#: How short of "has it" each standing is, for the ranking.
SHORTFALL = {VERIFIED: 0.0, COLLEGE: 0.0, SELF: 0.3, MISSING: 1.0}
MAX_SKILLS = 40


def _visible_companies(db: Session, college_id: int):
    return (db.query(Company)
            .filter(Company.college_id == college_id,
                    Company.review_status.is_(None) | (Company.review_status == "approved")))


_ACRONYMS = {"dsa", "sql", "cad", "cam", "vlsi", "dbms", "oops", "oop", "aws", "gcp", "api", "apis", "html", "css",
             "ml", "ai", "nlp", "os", "cnc", "plc", "erp", "sap", "ui", "ux", "qa", "sdlc", "iot", "gd", "hr",
             "fea", "cfd", "gst", "mis", "seo", "crm", "etl", "bi", "rtos", "cn", "dl"}


def _pretty(label: str) -> str:
    """Framework skills are stored lower case ("dsa", "system design"); show
    them as a person would write them. A label typed with capitals is kept."""
    if label != label.lower():
        return label
    words = [w.upper() if w in _ACRONYMS or len(w) == 1 else w for w in label.split()]
    out = " ".join(words)
    return out[0].upper() + out[1:]


def demand(db: Session, college_id: int, now: Optional[datetime] = None) -> dict[str, dict]:
    """skill key -> {"label", "aliases", "companies": {id: name}, "roles": int}."""
    now = now or datetime.utcnow()
    companies = {c.id: c.name for c in _visible_companies(db, college_id)}
    out: dict[str, dict] = {}

    def add(company_id: int, reqs):
        for r in reqs:
            key = skills_svc.normalise(r.label)
            entry = out.setdefault(key, {"label": _pretty(r.label), "aliases": set(), "companies": {}, "roles": 0})
            entry["aliases"].update(r.aliases)
            entry["companies"][company_id] = companies[company_id]
            entry["roles"] += 1

    for role in (db.query(CompanyRole)
                 .filter(CompanyRole.company_id.in_(list(companies) or [-1]),
                         CompanyRole.status.in_(LIVE_ROLE_STATUSES))):
        reqs, _ = readiness.requirements_for(
            db, role=role.title, college_id=college_id,
            explicit_skills=[x.strip() for x in (role.skills or "").split(",") if x.strip()],
            job_description=role.job_description)
        add(role.company_id, reqs)
    for drive in (db.query(Drive)
                  .filter(Drive.college_id == college_id, Drive.company_id.in_(list(companies) or [-1]),
                          or_(Drive.drive_date.is_(None), Drive.drive_date >= now - DRIVE_LOOKBACK))):
        reqs, _ = readiness.requirements_for(
            db, role=drive.job_role, college_id=college_id, job_description=drive.job_description)
        add(drive.company_id, reqs)
    return out


def _standing(skills: dict[str, str], aliases: set[str]) -> str:
    """The student's best backing for a requirement, given normalised skill ->
    level."""
    best = MISSING
    for skill, level in skills.items():
        if any(readiness._skill_matches(a, skill) for a in aliases) and (
                best == MISSING or _RANK[level] < _RANK[best]):
            best = level
    return best


def _cohort_skills(db: Session, students: list[Student]) -> dict[int, dict[str, str]]:
    ids = [s.id for s in students]
    out: dict[int, dict[str, str]] = {}
    grouped = skills_svc.grouped_many(db, ids)
    for s in students:
        mine = {e["skill"]: _LEVEL.get(e["sources"][0]["source"], SELF) for e in grouped.get(s.id, [])}
        if not mine:
            mine = {k: SELF for k in skills_svc.split_skills(s.skills)}
        out[s.id] = mine
    if ids:
        for a in (db.query(Achievement.student_id, Achievement.skills)
                  .filter(Achievement.student_id.in_(ids), Achievement.status == "verified")):
            for raw in a.skills or []:
                key = skills_svc.normalise(str(raw))
                if key:
                    out[a.student_id][key] = VERIFIED
    return out


def cohort(db: Session, college_id: int, *, batch_year: Optional[int] = None, branch: Optional[str] = None,
           programme: Optional[str] = None):
    q = db.query(Student).filter(Student.college_id == college_id)
    if batch_year:
        q = q.filter(Student.batch_year == batch_year)
    if branch:
        q = q.filter(func.lower(Student.branch) == branch.strip().lower())
    if programme:
        q = q.filter(func.lower(Student.programme) == programme.strip().lower())
    return q.all()


def report(db: Session, college_id: int, *, batch_year: Optional[int] = None, branch: Optional[str] = None,
           programme: Optional[str] = None) -> dict:
    wanted = demand(db, college_id)
    students = cohort(db, college_id, batch_year=batch_year, branch=branch, programme=programme)
    have = _cohort_skills(db, students)
    n = len(students)

    rows = []
    for key, d in wanted.items():
        counts = {VERIFIED: 0, COLLEGE: 0, SELF: 0, MISSING: 0}
        for s in students:
            counts[_standing(have[s.id], d["aliases"] | {key})] += 1
        shortfall = (sum(SHORTFALL[k] * v for k, v in counts.items()) / n) if n else 0.0
        names = sorted(d["companies"].values())
        rows.append({
            "skill": d["label"],
            "companies": len(names),
            "company_names": names[:8],
            "roles": d["roles"],
            "counts": counts,
            "pct": {k: round(100 * v / n) if n else 0 for k, v in counts.items()},
            "gap_score": round(len(names) * shortfall, 2),
        })
    rows.sort(key=lambda r: (-r["gap_score"], -r["companies"], r["skill"].lower()))

    # Per department, the share missing each of the top skills - so a dean can
    # see which department a gap belongs to. Only when not already filtered to one.
    by_branch = []
    if not branch and n:
        top = rows[:8]
        branches: dict[str, list[Student]] = {}
        for s in students:
            branches.setdefault(s.branch or "Unspecified", []).append(s)
        for name, group in sorted(branches.items(), key=lambda kv: (-len(kv[1]), kv[0])):
            cells = []
            for r in top:
                d = wanted[skills_svc.normalise(r["skill"])]
                missing = sum(1 for s in group if _standing(have[s.id], d["aliases"] | {skills_svc.normalise(r["skill"])}) == MISSING)
                cells.append(round(100 * missing / len(group)))
            by_branch.append({"branch": name, "students": len(group), "missing_pct": cells})

    return {
        "cohort": {"students": n, "batch_year": batch_year, "branch": branch, "programme": programme},
        "demand": {
            "companies": len({c for d in wanted.values() for c in d["companies"]}),
            "skills": len(wanted),
            "since": (datetime.utcnow() - DRIVE_LOOKBACK).date().isoformat(),
        },
        "skills": rows[:MAX_SKILLS],
        "by_branch": {"skills": [r["skill"] for r in rows[:8]], "rows": by_branch},
    }


def filters(db: Session, college_id: int) -> dict:
    """The choices the page offers: batches, departments and degrees on file."""
    base = db.query(Student).filter(Student.college_id == college_id)
    return {
        "batch_years": sorted({y for (y,) in base.with_entities(Student.batch_year).distinct() if y}, reverse=True),
        "branches": sorted({b for (b,) in base.with_entities(Student.branch).distinct() if b}),
        "programmes": sorted({p for (p,) in base.with_entities(Student.programme).distinct() if p}),
    }
