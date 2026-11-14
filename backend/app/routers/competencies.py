"""The college's competency framework, for staff.

Every member of staff can read it - an officer explaining a readiness score to a
student needs to see what the role asks for. Leadership and department
coordinators edit it: they own the programmes, and a change here moves every
readiness score computed for the role.
"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_staff
from app.core.roles import LEADERSHIP_ROLES
from app.models.competency import CompetencyRole
from app.models.student import Student
from app.models.user import User, UserRole
from app.services import competencies
from app.services.skills import normalise

router = APIRouter(prefix="/competencies", tags=["competencies"],
                   dependencies=[Depends(get_current_staff)])

EDITOR_ROLES = LEADERSHIP_ROLES + (UserRole.DEPARTMENT_COORDINATOR,)


def _editor(user: User = Depends(get_current_staff)) -> User:
    if user.role not in EDITOR_ROLES:
        raise HTTPException(status_code=403, detail="Only leadership and department coordinators can change the framework.")
    if user.college_id is None:
        raise HTTPException(status_code=400, detail="Open the framework from a college's own site.")
    return user


def _out(r: dict) -> dict:
    def reqs(items):
        return None if items is None else [{"label": l, "aliases": a, "weight": w} for l, a, w in items]

    return {**r, "requirements": reqs(r["requirements"]),
            "standard_requirements": reqs(r["standard_requirements"])}


@router.get("")
def get_framework(db: Session = Depends(get_db), user: User = Depends(get_current_staff)):
    programmes = sorted({p for (p,) in db.query(Student.programme).filter(
        Student.college_id == user.college_id, Student.programme.isnot(None)).distinct() if p})
    return {
        "roles": [_out(r) for r in competencies.framework(db, user.college_id)],
        "programmes": programmes,
        "can_edit": user.role in EDITOR_ROLES and user.college_id is not None,
    }


class Requirement(BaseModel):
    label: str = Field(max_length=120)
    aliases: list[str] = Field(max_length=20)
    weight: float = 1.0


class RoleIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    programmes: list[str] = Field(default_factory=list, max_length=20)
    title_keywords: list[str] = Field(default_factory=list, max_length=20)
    requirements: list[Requirement] = Field(default_factory=list, max_length=15)
    active: bool = True


def _clean_list(items: list[str], limit: int) -> list[str]:
    out: list[str] = []
    for x in items:
        x = " ".join(x.split())[:limit]
        if x and x.lower() not in {o.lower() for o in out}:
            out.append(x)
    return out


def _apply(row: CompetencyRole, payload: RoleIn, user: User) -> None:
    try:
        reqs = competencies.clean_requirements([r.model_dump() for r in payload.requirements])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    if payload.active and not reqs:
        raise HTTPException(status_code=422, detail="Add at least one competency, or hide the role instead.")
    row.programmes = _clean_list(payload.programmes, 80)
    row.title_keywords = [normalise(k) for k in _clean_list(payload.title_keywords, 60)]
    row.requirements = reqs
    row.active = payload.active
    row.updated_by_id = user.id


def _view(db: Session, college_id: int, name: str) -> dict:
    found = next(r for r in competencies.framework(db, college_id) if normalise(r["name"]) == normalise(name))
    return _out(found)


@router.post("", status_code=201)
def create_role(payload: RoleIn, db: Session = Depends(get_db), user: User = Depends(_editor)):
    """Add a role, or customise (or hide) a standard one by using its name."""
    name = " ".join(payload.name.split())
    clash = (db.query(CompetencyRole)
             .filter(CompetencyRole.college_id == user.college_id).all())
    if any(normalise(r.name) == normalise(name) for r in clash):
        raise HTTPException(status_code=409, detail=f"“{name}” is already in your framework. Edit it instead.")
    # Customising a standard role keeps its canonical spelling, so it still
    # lines up with the catalogue and the title rules.
    from app.services.readiness import ROLE_CATALOGUE
    standard = next((n for n in ROLE_CATALOGUE if normalise(n) == normalise(name)), None)
    row = CompetencyRole(college_id=user.college_id, name=standard or name)
    _apply(row, payload, user)
    db.add(row)
    db.commit()
    return _view(db, user.college_id, row.name)


def _own(db: Session, user: User, role_id: int) -> CompetencyRole:
    row = db.get(CompetencyRole, role_id)
    if not row or row.college_id != user.college_id:
        raise HTTPException(status_code=404, detail="Not found")
    return row


@router.put("/{role_id}")
def update_role(role_id: int, payload: RoleIn, db: Session = Depends(get_db), user: User = Depends(_editor)):
    row = _own(db, user, role_id)
    from app.services.readiness import ROLE_CATALOGUE
    is_standard = any(normalise(n) == normalise(row.name) for n in ROLE_CATALOGUE)
    new_name = " ".join(payload.name.split())
    if not is_standard and normalise(new_name) != normalise(row.name):
        taken = any(normalise(r.name) == normalise(new_name) for r in
                    db.query(CompetencyRole).filter(CompetencyRole.college_id == user.college_id,
                                                    CompetencyRole.id != row.id))
        if taken or any(normalise(n) == normalise(new_name) for n in ROLE_CATALOGUE):
            raise HTTPException(status_code=409, detail=f"“{new_name}” is already in your framework.")
        row.name = new_name
    _apply(row, payload, user)
    db.commit()
    return _view(db, user.college_id, row.name)


@router.delete("/{role_id}", status_code=204)
def delete_role(role_id: int, db: Session = Depends(get_db), user: User = Depends(_editor)):
    """Remove a college role - or, for a customised standard role, go back to
    the standard version."""
    db.delete(_own(db, user, role_id))
    db.commit()
