"""A college's effective role catalogue: the standard roles, as the college has
customised them, plus the roles it has added.

Everything that needs "the roles" for a college asks here - readiness (what a
role requires), the Career page (which roles to suggest a student), the staff
readiness view (which roles to pick from). ``readiness.ROLE_CATALOGUE`` stays
the platform default, and is what a college that has changed nothing sees.
"""

import re
from typing import Optional

from sqlalchemy.orm import Session

from app.models.competency import CompetencyRole
from app.services.skills import normalise

STANDARD = "standard"      # straight from the platform catalogue
CUSTOMISED = "customised"  # a standard role the college has edited
COLLEGE = "college"        # a role the college added


def _standard() -> dict:
    from app.services.readiness import ROLE_CATALOGUE

    return ROLE_CATALOGUE


def _row_reqs(row: CompetencyRole) -> list[tuple[str, list[str], float]]:
    out = []
    for r in row.requirements or []:
        label = (r.get("label") or "").strip()
        aliases = [normalise(a) for a in r.get("aliases") or [] if normalise(a)]
        if label and aliases:
            out.append((label, aliases, float(r.get("weight") or 1.0)))
    return out


def framework(db: Session, college_id: Optional[int]) -> list[dict]:
    """Every role the college could see, hidden ones included, for the editor.
    Standard roles first in catalogue order, then the college's own by name."""
    rows = {}
    if college_id is not None:
        rows = {normalise(r.name): r for r in
                db.query(CompetencyRole).filter(CompetencyRole.college_id == college_id)}
    out = []
    for name, reqs in _standard().items():
        row = rows.pop(normalise(name), None)
        out.append({
            "id": row.id if row else None,
            "name": name,
            "source": CUSTOMISED if row else STANDARD,
            "active": row.active if row else True,
            "programmes": (row.programmes or []) if row else [],
            "title_keywords": (row.title_keywords or []) if row else [],
            "requirements": _row_reqs(row) if row and row.active else list(reqs),
            "standard_requirements": list(reqs),
        })
    for row in sorted(rows.values(), key=lambda r: r.name.lower()):
        out.append({
            "id": row.id, "name": row.name, "source": COLLEGE, "active": row.active,
            "programmes": row.programmes or [], "title_keywords": row.title_keywords or [],
            "requirements": _row_reqs(row), "standard_requirements": None,
        })
    return out


def effective(db: Optional[Session], college_id: Optional[int]) -> list[dict]:
    """The roles in force for a college: hidden ones left out, and any role whose
    requirements were emptied left out too - a role asking for nothing would
    make every student look ready."""
    if db is None or college_id is None:
        return [{"name": n, "source": STANDARD, "programmes": [], "title_keywords": [],
                 "requirements": list(r)} for n, r in _standard().items()]
    return [r for r in framework(db, college_id) if r["active"] and r["requirements"]]


def for_programme(roles: list[dict], programme: Optional[str]) -> list[dict]:
    """Roles meant for a programme. A role with no programmes is for everyone,
    and so is every role when the student's programme is not recorded."""
    p = normalise(programme or "")
    if not p:
        return roles
    return [r for r in roles if not r["programmes"] or p in {normalise(x) for x in r["programmes"]}]


def resolve(db: Optional[Session], college_id: Optional[int], title: Optional[str]) -> Optional[dict]:
    """The role a free-text job title most plausibly means, for this college.

    An exact name wins; then the college's own title keywords (they know their
    roles' titles better than a generic rule does); then the standard title rules,
    which only count if that standard role is still in force here.
    """
    from app.services.readiness import catalogue_role

    t = normalise(title or "")
    if not t:
        return None
    roles = effective(db, college_id)
    by_name = {normalise(r["name"]): r for r in roles}
    if t in by_name:
        return by_name[t]
    for r in roles:
        if any(re.search(r"\b" + re.escape(normalise(k)), t) for k in r["title_keywords"] if normalise(k)):
            return r
    standard = catalogue_role(title)
    return by_name.get(normalise(standard)) if standard else None


def clean_requirements(items: list[dict]) -> list[dict]:
    """A requirement list as stored: labelled, with at least one spelling, a
    weight between 0.1 and 1, no duplicate labels. Raises ValueError otherwise."""
    out, seen = [], set()
    for r in items:
        label = " ".join((r.get("label") or "").split())[:120]
        aliases = list(dict.fromkeys(normalise(a)[:60] for a in r.get("aliases") or [] if normalise(a)))[:20]
        if not label:
            raise ValueError("Every competency needs a name.")
        if not aliases:
            raise ValueError(f"Add at least one skill that counts for “{label}”.")
        if label.lower() in seen:
            raise ValueError(f"“{label}” is listed twice.")
        seen.add(label.lower())
        try:
            weight = float(r.get("weight", 1.0))
        except (TypeError, ValueError):
            raise ValueError(f"The weight for “{label}” must be a number.")
        if not 0.1 <= weight <= 1.0:
            raise ValueError(f"The weight for “{label}” must be between 0.1 and 1.")
        out.append({"label": label, "aliases": aliases, "weight": round(weight, 2)})
    if len(out) > 15:
        raise ValueError("Keep a role to 15 competencies or fewer - a longer list makes every student look unready.")
    return out
