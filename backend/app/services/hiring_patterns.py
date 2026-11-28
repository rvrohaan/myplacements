"""What an employer asks for and how it has hired at the student's own college.

Two halves:

* **Published eligibility**: the company's general bar and the bar of each
  role still open, as the placement office recorded them.
* **History**: the company's drives, grouped by placement year (June to May),
  with the roles, packages, cutoffs and branches each year, how many students
  applied and how many were selected.

Only the student's own college, and only counts: no other student is named.
A student with no college has no campus history, so this is for college
students only.
"""

from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session

from app.models.company import Company, CompanyRole
from app.models.drive import Drive, DriveParticipant, DriveStatus, ParticipantStatus
from app.models.student import Student

def placement_year(dt: datetime) -> str:
    """Placement seasons run June to May: a drive in March 2026 is 2025-26."""
    y = dt.year if dt.month >= 6 else dt.year - 1
    return f"{y}-{str(y + 1)[2:]}"


def _branches(text: Optional[str]) -> list[str]:
    return [b.strip() for b in (text or "").replace(";", ",").split(",") if b.strip()]


def _range(values: list[float]) -> Optional[dict]:
    values = [v for v in values if v is not None]
    return {"min": min(values), "max": max(values)} if values else None


def _check(student: Student, *, min_cgpa=None, max_backlogs=None, branches=None) -> list[dict]:
    out = []
    if min_cgpa is not None:
        out.append({"label": f"CGPA {min_cgpa:g}+", "ok": student.cgpa is not None and student.cgpa >= min_cgpa})
    if max_backlogs is not None:
        out.append({"label": f"At most {max_backlogs} backlog{'s' if max_backlogs != 1 else ''}",
                    "ok": (student.backlogs or 0) <= max_backlogs})
    if branches:
        mine = (student.branch or "").strip().lower()
        out.append({"label": "Branch: " + ", ".join(branches),
                    "ok": any(b.lower() in ("all", "any", "all branches") or b.lower() == mine for b in branches)})
    return out


def for_company(db: Session, student: Student, company: Company) -> dict:
    roles = (db.query(CompanyRole)
             .filter(CompanyRole.company_id == company.id, CompanyRole.status.in_(("open", "on_hold")))
             .order_by(CompanyRole.apply_deadline.asc().nullslast(), CompanyRole.id).all())
    published = {
        "company": _check(student, min_cgpa=company.min_cgpa, branches=_branches(company.preferred_branches)),
        "roles": [{
            "id": r.id, "title": r.title, "role_type": r.role_type, "status": r.status,
            "ctc_min": r.ctc_min, "ctc_max": r.ctc_max, "stipend": r.stipend, "location": r.location,
            "apply_deadline": r.apply_deadline.isoformat() if r.apply_deadline else None,
            "criteria": _check(student, min_cgpa=r.min_cgpa, max_backlogs=r.max_backlogs,
                               branches=_branches(r.eligible_branches)),
        } for r in roles],
    }

    drives = (db.query(Drive)
              .filter(Drive.company_id == company.id, Drive.college_id == student.college_id,
                      Drive.status != DriveStatus.CANCELLED, Drive.drive_date.isnot(None))
              .order_by(Drive.drive_date.desc()).all())
    counts: dict[int, dict] = {d.id: {"applied": 0, "selected": 0} for d in drives}
    if drives:
        for drive_id, status in (db.query(DriveParticipant.drive_id, DriveParticipant.status)
                                 .filter(DriveParticipant.drive_id.in_(list(counts)))):
            counts[drive_id]["applied"] += 1
            if status == ParticipantStatus.SELECTED:
                counts[drive_id]["selected"] += 1

    years: dict[str, dict] = {}
    for d in drives:
        y = years.setdefault(placement_year(d.drive_date), {
            "year": placement_year(d.drive_date), "drives": 0, "roles": [], "ctc": [], "cgpa": [],
            "branches": [], "max_backlogs": [], "applied": 0, "selected": 0, "upcoming": 0})
        y["drives"] += 1
        if d.job_role and d.job_role not in y["roles"]:
            y["roles"].append(d.job_role)
        y["ctc"].append(d.ctc_offered)
        y["cgpa"].append(d.min_cgpa)
        y["max_backlogs"].append(d.max_backlogs)
        for b in _branches(d.eligible_branches):
            if b.lower() not in {x.lower() for x in y["branches"]}:
                y["branches"].append(b)
        y["applied"] += counts[d.id]["applied"]
        y["selected"] += counts[d.id]["selected"]
        if d.drive_date >= datetime.utcnow():
            y["upcoming"] += 1
    history = [{
        **{k: v for k, v in y.items() if k not in ("ctc", "cgpa", "max_backlogs")},
        "ctc": _range(y["ctc"]), "cgpa_cutoff": _range(y["cgpa"]),
        "max_backlogs": max((b for b in y["max_backlogs"] if b is not None), default=None),
    } for y in years.values()]

    cutoffs = [d.min_cgpa for d in drives if d.min_cgpa is not None]
    you = None
    if cutoffs and student.cgpa is not None:
        you = {"cgpa": student.cgpa, "drives_with_cutoff": len(cutoffs),
               "cleared": sum(1 for c in cutoffs if student.cgpa >= c)}
    return {"company_id": company.id, "company": company.name, "published": published, "history": history,
            "you": you, "selected_total": sum(y["selected"] for y in history)}
