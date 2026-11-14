"""Reverse placement engineering: start from the employer, work back to today.

A student picks a company - and one of its roles, if the college has any on
file - and gets: what that role asks for, which of it they can already show
(and how well backed each is), the gaps, whether they clear the published
eligibility bar, how they did on that company's mock paper, the company's
upcoming drives, and the next steps in order.

Everything here is deterministic and read from the record; nothing calls the
AI. The plan built from it (``context_for_plan``) is the one place the AI is
asked to turn the gaps into days.
"""

from types import SimpleNamespace
from typing import Optional

from sqlalchemy.orm import Session

from app.models.coach import EXAM, PracticeAttempt
from app.models.company import Company, CompanyRole
from app.models.drive import Drive, DriveStatus
from app.models.progress import OPEN, Reassessment
from app.models.student import Student
from app.services import readiness
from app.services.question_bank import SERVER_MARKED, paper_key

#: Roles a student can target - an employer's closed or filled roles are history.
#: On hold still counts: it is paused, not gone, and worth preparing for.
LIVE_ROLE_STATUSES = ("open", "on_hold")

_TRUST_LABEL = {"training": "verified in training", "officer": "on your college record",
                "student": "your own word"}


def _skills(text: Optional[str]) -> list[str]:
    return [s.strip() for s in (text or "").split(",") if s.strip()]


def _visible(q):
    """Companies a student may see as employers: not an officer lead still
    waiting for the head's review, and not one the head declined."""
    return q.filter(Company.review_status.is_(None) | (Company.review_status == "approved"))


def own_company(db: Session, student: Student, company_id: int) -> Optional[Company]:
    return (_visible(db.query(Company))
            .filter(Company.id == company_id, Company.college_id == student.college_id)
            .first())


def options(db: Session, student: Student) -> list[dict]:
    """The employers on the college's books, each with its live roles."""
    companies = (_visible(db.query(Company))
                 .filter(Company.college_id == student.college_id)
                 .order_by(Company.name).all())
    roles: dict[int, list[CompanyRole]] = {}
    for r in (db.query(CompanyRole)
              .filter(CompanyRole.company_id.in_([c.id for c in companies] or [-1]))
              .order_by(CompanyRole.title)):
        if (r.status or "open") in LIVE_ROLE_STATUSES:
            roles.setdefault(r.company_id, []).append(r)
    return [{
        "id": c.id, "name": c.name, "sector": c.sector, "location": c.location,
        "roles": [{"id": r.id, "title": r.title, "role_type": r.role_type,
                   "ctc_min": r.ctc_min, "ctc_max": r.ctc_max, "skills": _skills(r.skills)}
                  for r in roles.get(c.id, [])],
    } for c in companies]


def _eligibility(student: Student, company: Company, role: Optional[CompanyRole]) -> list[dict]:
    """The published bar, one line per criterion: the role's own if it has one,
    the company's general one otherwise."""
    out = []
    min_cgpa = (role.min_cgpa if role and role.min_cgpa is not None else company.min_cgpa)
    if min_cgpa is not None:
        out.append({"label": f"CGPA {min_cgpa}+", "ok": (student.cgpa or 0) >= min_cgpa,
                    "detail": f"Yours: {student.cgpa if student.cgpa is not None else 'not recorded'}"})
    if role and role.max_backlogs is not None:
        out.append({"label": f"At most {role.max_backlogs} active backlog(s)",
                    "ok": (student.backlogs or 0) <= role.max_backlogs,
                    "detail": f"Yours: {student.backlogs or 0}"})
    branches = _skills((role.eligible_branches if role and role.eligible_branches else None)
                       or company.preferred_branches)
    if branches:
        out.append({"label": "Branch: " + ", ".join(branches),
                    "ok": (student.branch or "").lower() in {b.lower() for b in branches},
                    "detail": f"Yours: {student.branch}"})
    return out


def _papers(db: Session, student: Student, company: Company, role_title: str) -> dict:
    """The student's marked mock papers for this employer: the role's paper and
    the company's general screening test."""
    keys = {paper_key(company.name, role_title): "role", paper_key(company.name, None): "general"}
    out: dict = {"role": None, "general": None}
    # A typed-in employer has no company row, so its papers carry no company id.
    same_company = (PracticeAttempt.company_id == company.id if company.id is not None
                    else PracticeAttempt.company_id.is_(None))
    for a in (db.query(PracticeAttempt)
              .filter(PracticeAttempt.student_id == student.id, PracticeAttempt.kind == EXAM, same_company)
              .order_by(PracticeAttempt.created_at.desc()).limit(60)):
        d = a.detail or {}
        if d.get("marked") != SERVER_MARKED:
            continue
        which = keys.get(d.get("paper_key") or paper_key(company.name, a.job_role))
        if which and out[which] is None:
            out[which] = {"score": a.score, "at": a.created_at.isoformat()}
    return out


def analyse(db: Session, student: Student, company: Company, *,
            role: Optional[CompanyRole] = None, job_role: Optional[str] = None) -> dict:
    title = (role.title if role else (job_role or "").strip())[:80]
    if not title:
        raise ValueError("Pick one of the company's roles, or type the role you want there.")

    skills = _skills(role.skills) if role else []
    score = readiness.for_role(db, student, title, explicit_skills=skills,
                               job_description=role.job_description if role else None)
    if skills:
        source = f"{company.name}'s posting for this role"
    else:
        source = score.get("requirements_source") or "no published list"

    have = [{"requirement": m["requirement"], "skill": m["skill"],
             "backing": _TRUST_LABEL.get(m["source"], "on your profile"), "verified": m["source"] == "training"}
            for m in score.get("matched_skills") or []]
    gaps = list(score.get("missing_skills") or [])
    on_record = company.id is not None
    # A typed-in employer has no published bar and no drives on anyone's books.
    eligibility = _eligibility(student, company, role) if on_record else []
    papers = _papers(db, student, company, title)
    retake_scope = (Reassessment.company_id == company.id if on_record
                    else Reassessment.paper_key.in_([paper_key(company.name, title), paper_key(company.name, None)]))
    retakes = [{"id": r.id, "topic": r.topic, "due_on": r.due_on.isoformat(), "baseline": r.baseline}
               for r in db.query(Reassessment).filter(
                   Reassessment.student_id == student.id, Reassessment.status == OPEN, retake_scope)]
    drives = [{"id": d.id, "job_role": d.job_role,
               "drive_date": d.drive_date.isoformat() if d.drive_date else None}
              for d in (db.query(Drive)
                        .filter(Drive.company_id == company.id, Drive.status == DriveStatus.UPCOMING)
                        .order_by(Drive.drive_date).limit(3))] if on_record else []

    steps = _next_steps(company, title, gaps, eligibility, papers, retakes, drives, have,
                        has_posting=bool(skills), can_verify=student.college_id is not None)
    return {
        "company": {"id": company.id, "name": company.name, "sector": company.sector,
                    "hiring_pattern": company.hiring_pattern, "location": company.location},
        "role": {"id": role.id if role else None, "title": title,
                 "ctc_min": role.ctc_min if role else None, "ctc_max": role.ctc_max if role else None,
                 "posting_url": role.posting_url if role else None},
        "requirements_source": source,
        "readiness": {"score": score["score"], "band": score["band"], "coverage": score["coverage"],
                      "components": score["components"]},
        "have": have,
        "gaps": gaps,
        "eligibility": eligibility,
        "papers": papers,
        "retakes": retakes,
        "drives": drives,
        "next_steps": steps,
    }


def _next_steps(company, title, gaps, eligibility, papers, retakes, drives, have, *,
                has_posting: bool = True, can_verify: bool = True) -> list[dict]:
    """In the order they matter: a bar the student cannot clear by studying comes
    first, because it changes whether this employer is worth the effort; then the
    gaps; then measuring against the company's own paper; then the drive."""
    steps: list[dict] = []
    for e in eligibility:
        if not e["ok"]:
            steps.append({"kind": "eligibility", "title": f"You don't meet “{e['label']}” yet",
                          "detail": f"{e['detail']}. Check with your placement office before investing heavily here."})
    for g in gaps[:3]:
        why = (f"{company.name} lists it for {title}." if has_posting
               else f"The {title} profile asks for it.")
        steps.append({"kind": "learn", "title": f"Learn {g}",
                      "detail": f"{why} Add it to your skills once you can show it."})
    if gaps:
        steps.append({"kind": "project", "title": f"Build one project that uses {gaps[0]}",
                      "detail": ("Put it on GitHub and send it for verification on the Achievements page."
                                 if can_verify else "Put it on GitHub and add it on the Achievements page.")})
    unverified = [h for h in have if not h["verified"]]
    if unverified:
        steps.append({"kind": "verify", "title": f"Back up {unverified[0]['skill']} with evidence",
                      "detail": "It is only on your profile today. A verified project or completed training counts for more."})
    if retakes:
        steps.append({"kind": "retake", "title": f"Retake the {company.name} paper ({retakes[0]['topic']})",
                      "detail": f"Due {retakes[0]['due_on']}."})
    elif papers["role"] is None and papers["general"] is None:
        steps.append({"kind": "paper", "title": f"Sit the {company.name} mock screening paper",
                      "detail": "It is marked by MyPlacements and sets your baseline for this employer."})
    if drives:
        steps.append({"kind": "drive", "title": f"Prepare for the {company.name} drive",
                      "detail": "Open its prep kit from Jobs & Drives.", "drive_id": drives[0]["id"]})
    return steps


def typed_in(db: Session, student: Student, company_name: str, job_role: str) -> dict:
    """The same analysis for an employer typed by name - the only kind a student
    with no college has. Requirements come from the competency framework; there
    is no published bar, no drive and no posting to read."""
    name = " ".join((company_name or "").split())[:120]
    if len(name) < 2:
        raise ValueError("Type the company's name.")
    company = SimpleNamespace(id=None, name=name, sector=None, hiring_pattern=None, location=None,
                              min_cgpa=None, preferred_branches=None)
    return analyse(db, student, company, job_role=job_role)


def context_for_plan(analysis: dict) -> str:
    """What the plan builder is told, so a 30-day plan aims at this employer."""
    c, r = analysis["company"], analysis["role"]
    lines = [f"\nThe student is targeting {c['name']} for the role of {r['title']}."]
    if c.get("hiring_pattern"):
        lines.append(f"- {c['name']}'s hiring pattern: {c['hiring_pattern']}")
    if analysis["gaps"]:
        lines.append("- Skills the role needs that the student cannot show yet: " + ", ".join(analysis["gaps"]))
    weak = [e["label"] for e in analysis["eligibility"] if not e["ok"]]
    if weak:
        lines.append("- Eligibility criteria not met (do not plan around these, mention them once): " + ", ".join(weak))
    lines.append(f"- End each week with the {c['name']} mock screening paper in Mock Practice "
                 "(select the company there).")
    return "\n".join(lines)
