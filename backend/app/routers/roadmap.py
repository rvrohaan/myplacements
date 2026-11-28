"""The semester-wise roadmap (``services.roadmap``).

* Students read theirs at ``/portal/me/roadmap``. Free; no AI.
* Staff keep the college's curriculum at ``/curriculum-courses``: everyone on
  the staff can read it; leadership and department coordinators edit it, as
  with the competency framework.
"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_staff, get_current_student
from app.core.roles import LEADERSHIP_ROLES
from app.models.curriculum import AREAS, CurriculumCourse, StudentCourse
from app.models.student import Student
from app.models.user import User, UserRole
from app.services import roadmap

portal_router = APIRouter(prefix="/portal/me/roadmap", tags=["roadmap"])
router = APIRouter(prefix="/curriculum-courses", tags=["roadmap"])

EDITOR_ROLES = LEADERSHIP_ROLES + (UserRole.DEPARTMENT_COORDINATOR,)


@portal_router.get("")
def my_roadmap(student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    return roadmap.build(db, student)


class OwnCoursesIn(BaseModel):
    semester: int = Field(ge=1, le=12)
    names: list[str] = Field(min_length=1, max_length=30)


class OwnCourseIn(BaseModel):
    semester: Optional[int] = Field(default=None, ge=1, le=12)
    name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    code: Optional[str] = Field(default=None, max_length=30)
    credits: Optional[float] = Field(default=None, ge=0, le=40)
    areas: Optional[list[str]] = Field(default=None, min_length=1, max_length=6)

    @field_validator("areas")
    @classmethod
    def _areas(cls, v):
        if v is None:
            return v
        bad = [a for a in v if a not in AREAS]
        if bad:
            raise ValueError(f"unknown area {bad[0]!r}")
        return [a for a in AREAS if a in v]


@portal_router.post("/courses", status_code=201)
def add_own(payload: OwnCoursesIn, student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    """Add courses to the student's own list - their curriculum when the
    college has none, or electives on top of the college's."""
    names = [n.strip()[:200] for n in payload.names if len(n.strip()) >= 2]
    if not names:
        raise HTTPException(status_code=422, detail="Type at least one course name.")
    have = db.query(StudentCourse).filter(StudentCourse.student_id == student.id).count()
    if have + len(names) > roadmap.MAX_OWN_COURSES:
        raise HTTPException(status_code=409, detail=f"You can list up to {roadmap.MAX_OWN_COURSES} courses.")
    for name in names:
        db.add(StudentCourse(student_id=student.id, semester=payload.semester, name=name, areas=roadmap.classify(name)))
    db.commit()
    return roadmap.build(db, student)


def _own_course(db: Session, student: Student, course_id: int) -> StudentCourse:
    row = db.get(StudentCourse, course_id)
    if row is None or row.student_id != student.id:
        raise HTTPException(status_code=404, detail="Not found")
    return row


@portal_router.put("/courses/{course_id}")
def edit_own(course_id: int, payload: OwnCourseIn, student: Student = Depends(get_current_student),
             db: Session = Depends(get_db)):
    row = _own_course(db, student, course_id)
    data = payload.model_dump(exclude_unset=True)
    if data.get("semester") is not None:
        row.semester = data["semester"]
    if data.get("name"):
        row.name = data["name"].strip()
    if data.get("areas"):
        row.areas = data["areas"]
    if "code" in data:
        row.code = (data["code"] or "").strip() or None
    if "credits" in data:
        row.credits = data["credits"]
    db.commit()
    return roadmap.build(db, student)


@portal_router.delete("/courses/{course_id}")
def delete_own(course_id: int, student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    db.delete(_own_course(db, student, course_id))
    db.commit()
    return roadmap.build(db, student)


@portal_router.post("/courses/template", status_code=201)
def own_from_template(student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    """Copy the typical curriculum into the student's own list, to edit."""
    if roadmap.own_courses(db, student):
        raise HTTPException(status_code=409, detail="You already have courses. Remove them first to start from the typical list.")
    if not roadmap.copy_template(db, student):
        raise HTTPException(status_code=422, detail="There's no typical curriculum for your programme. Add your courses instead.")
    return roadmap.build(db, student)


# --- Staff --------------------------------------------------------------------------


def _college(user: User) -> int:
    if user.college_id is None:
        raise HTTPException(status_code=403, detail="Open this from a college's site.")
    return user.college_id


def _editor(user: User = Depends(get_current_staff)) -> User:
    if user.role not in EDITOR_ROLES:
        raise HTTPException(status_code=403, detail="Only leadership and department coordinators can change the curriculum.")
    _college(user)
    return user


def _out(c: CurriculumCourse) -> dict:
    return {"id": c.id, "programme": c.programme, "branch": c.branch, "semester": c.semester, "code": c.code,
            "name": c.name, "credits": c.credits, "areas": c.areas or []}


@router.get("")
def list_courses(
    programme: str = Query(min_length=1, max_length=80),
    branch: Optional[str] = Query(default=None, max_length=120),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_staff),
):
    college_id = _college(user)
    rows = roadmap.college_courses(db, college_id, programme, branch)
    key = roadmap.template_key(programme, branch)
    return {
        "courses": [_out(c) for c in sorted(rows, key=lambda c: (c.semester, c.code or "", c.name))],
        "semesters": roadmap.semesters_for(programme, {c.semester: [] for c in rows}) or 8,
        "template": {"key": key, "label": roadmap.TEMPLATES[key]["label"]} if key else None,
        "can_edit": user.role in EDITOR_ROLES,
        "areas": [{"key": a, "label": roadmap.AREA_LABEL[a]} for a in AREAS],
    }


@router.get("/programmes")
def programmes(db: Session = Depends(get_db), user: User = Depends(get_current_staff)):
    return {"programmes": roadmap.programmes_in(db, _college(user))}


class CourseIn(BaseModel):
    programme: str = Field(min_length=1, max_length=80)
    branch: str = Field(default="", max_length=120)
    semester: int = Field(ge=1, le=12)
    code: Optional[str] = Field(default=None, max_length=30)
    name: str = Field(min_length=2, max_length=200)
    credits: Optional[float] = Field(default=None, ge=0, le=40)
    areas: Optional[list[str]] = Field(default=None, max_length=6)

    @field_validator("areas")
    @classmethod
    def _areas(cls, v):
        if v is None:
            return v
        bad = [a for a in v if a not in AREAS]
        if bad:
            raise ValueError(f"unknown area {bad[0]!r}")
        return [a for a in AREAS if a in v]


def _apply(c: CurriculumCourse, data: CourseIn) -> None:
    c.programme, c.branch = data.programme.strip(), data.branch.strip()
    c.semester, c.code, c.name, c.credits = data.semester, (data.code or "").strip() or None, data.name.strip(), data.credits
    c.areas = data.areas if data.areas else roadmap.classify(c.name)


@router.post("", status_code=201)
def add(payload: CourseIn, db: Session = Depends(get_db), user: User = Depends(_editor)):
    c = CurriculumCourse(college_id=user.college_id)
    _apply(c, payload)
    db.add(c)
    db.commit()
    return _out(c)


def _own(db: Session, user: User, course_id: int) -> CurriculumCourse:
    c = db.get(CurriculumCourse, course_id)
    if c is None or c.college_id != user.college_id:
        raise HTTPException(status_code=404, detail="Not found")
    return c


@router.put("/{course_id}")
def update(course_id: int, payload: CourseIn, db: Session = Depends(get_db), user: User = Depends(_editor)):
    c = _own(db, user, course_id)
    _apply(c, payload)
    db.commit()
    return _out(c)


@router.delete("/{course_id}", status_code=204)
def delete(course_id: int, db: Session = Depends(get_db), user: User = Depends(_editor)):
    db.delete(_own(db, user, course_id))
    db.commit()


class TemplateIn(BaseModel):
    programme: str = Field(min_length=1, max_length=80)
    branch: str = Field(default="", max_length=120)
    template: str


@router.post("/template", status_code=201)
def from_template(payload: TemplateIn, db: Session = Depends(get_db), user: User = Depends(_editor)):
    """Start a programme's curriculum from the typical one, to edit. Only into
    an empty programme, so it never mixes with courses already entered."""
    t = roadmap.TEMPLATES.get(payload.template)
    if t is None:
        raise HTTPException(status_code=422, detail="Unknown template.")
    if roadmap.college_courses(db, user.college_id, payload.programme, payload.branch):
        raise HTTPException(status_code=409, detail="This programme already has courses. Remove them first to start from the template.")
    n = 0
    for sem, names in t["courses"].items():
        for name in names:
            db.add(CurriculumCourse(college_id=user.college_id, programme=payload.programme.strip(),
                                    branch=payload.branch.strip(), semester=sem, name=name,
                                    areas=roadmap.classify(name)))
            n += 1
    db.commit()
    return {"added": n}


class ClassifyIn(BaseModel):
    names: list[str] = Field(max_length=100)


@router.post("/classify")
def classify(payload: ClassifyIn, _: User = Depends(get_current_staff)):
    """Suggested areas for course names - for bulk entry, before saving."""
    return {"areas": {n: roadmap.classify(n) for n in payload.names if n.strip()}}
