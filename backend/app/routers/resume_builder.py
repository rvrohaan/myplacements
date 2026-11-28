"""The resume builder (``services.resume_builder``), for every student - with a
college or without. Free on every plan: it makes no AI call."""

import os
import re
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_student
from app.models.resume import ResumeSnapshot, RoleResume
from app.models.student import Student
from app.services import resume_builder as builder
from app.services import role_resume
from app.services.coach_ai import CoachUnavailable

router = APIRouter(prefix="/portal/me/resume-builder", tags=["resume-builder"])


class Contact(BaseModel):
    email: str = Field(default="", max_length=200)
    phone: str = Field(default="", max_length=30)
    location: str = Field(default="", max_length=120)
    linkedin: str = Field(default="", max_length=300)
    github: str = Field(default="", max_length=300)
    portfolio: str = Field(default="", max_length=300)


class Education(BaseModel):
    institution: str = Field(default="", max_length=200)
    degree: str = Field(default="", max_length=120)
    field: str = Field(default="", max_length=120)
    start: str = Field(default="", max_length=20)
    end: str = Field(default="", max_length=20)
    score: str = Field(default="", max_length=40)
    details: str = Field(default="", max_length=300)


class SkillGroup(BaseModel):
    group: str = Field(default="", max_length=60)
    items: list[str] = Field(default_factory=list, max_length=40)


class ExtraSection(BaseModel):
    title: str = Field(default="", max_length=60)
    items: list[str] = Field(default_factory=list, max_length=12)


class ResumeContent(BaseModel):
    headline: str = Field(default="", max_length=120)
    summary: str = Field(default="", max_length=1200)
    contact: Contact = Field(default_factory=Contact)
    education: list[Education] = Field(default_factory=list, max_length=6)
    skills: list[SkillGroup] = Field(default_factory=list, max_length=8)
    extra: list[ExtraSection] = Field(default_factory=list, max_length=6)
    hidden: list[int] = Field(default_factory=list, max_length=500)
    descriptions: dict[str, str] = Field(default_factory=dict, max_length=200)
    achievement_order: list[int] = Field(default_factory=list, max_length=500)
    section_order: list[str] = Field(default_factory=list, max_length=12)

    def cleaned(self) -> dict:
        data = self.model_dump()
        for g in data["skills"]:
            g["items"] = list(dict.fromkeys(i.strip()[:60] for i in g["items"] if i.strip()))
        for x in data["extra"]:
            x["items"] = [i.strip()[:300] for i in x["items"] if i.strip()]
        data["section_order"] = [s for s in data["section_order"] if s in builder.SECTIONS]
        data["descriptions"] = {k: v.strip()[:600] for k, v in data["descriptions"].items()
                                if k.isdigit() and v.strip()}
        return data


class TailorIn(BaseModel):
    role: str = Field(min_length=2, max_length=80)
    company: Optional[str] = Field(default=None, max_length=120)
    job_description: Optional[str] = Field(default=None, max_length=4000)


class SnapshotIn(BaseModel):
    label: Optional[str] = Field(default=None, max_length=80)


def _view(db: Session, student: Student, variant: Optional[RoleResume] = None) -> dict:
    if variant:
        content = builder.merge(builder.defaults(db, student), variant.content)
    else:
        content = builder.load(db, student)
    view = {
        "content": content,
        "resume": builder.assemble(db, student, content),
        # Every achievement as the resume would print it, hidden ones too, so
        # the editor's preview can follow a tick without a round trip.
        "pool": [{**i, "kind": sec["key"]}
                 for sec in builder.assemble(db, student, {**content, "hidden": []})["sections"]
                 for i in sec.get("items") or []],
        "achievements": builder.editor_rows(db, student, content),
        "resume_url": student.resume_url,
        "semester": student.semester,
    }
    if variant:
        view["variant"] = {**role_resume.summary(variant), "job_description": variant.job_description,
                           "notes": variant.notes or {"changes": [], "gaps": []}}
        view.update(snapshots=[], snapshot_due=False)
    else:
        view.update(snapshots=builder.snapshots(db, student), snapshot_due=builder.snapshot_due(db, student),
                    roles=role_resume.listing(db, student), role_options=role_resume.role_options(student),
                    role_access=role_resume.access(db, student))
    return view


def _filename(name: str, suffix: str = "") -> str:
    base = re.sub(r"[^A-Za-z0-9]+", "_", name or "Resume").strip("_") or "Resume"
    return f"{base}_Resume{suffix}.pdf"


def _pdf(data: dict, filename: str) -> Response:
    return Response(builder.render_pdf(data), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("")
def get_resume(db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    view = _view(db, student)
    db.commit()  # the first read may lift old free text into achievement rows
    return view


@router.put("")
def save_resume(payload: ResumeContent, db: Session = Depends(get_db),
                student: Student = Depends(get_current_student)):
    builder.save(db, student, payload.cleaned())
    return _view(db, student)


@router.get("/pdf")
def download(db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    data = builder.assemble(db, student)
    db.commit()
    return _pdf(data, _filename(data["name"]))


def _use(db: Session, student: Student, data: dict) -> dict:
    """Make this resume the one sent with drive applications - the same file
    an uploaded PDF would be. Each drive keeps the copy it was sent."""
    pdf = builder.render_pdf(data)
    resume_dir = os.path.join(settings.UPLOAD_DIR, "resumes")
    os.makedirs(resume_dir, exist_ok=True)
    filename = f"{uuid.uuid4().hex}.pdf"
    with open(os.path.join(resume_dir, filename), "wb") as out:
        out.write(pdf)
    student.resume_url = f"/api/uploads/resumes/{filename}"
    db.commit()
    return {"resume_url": student.resume_url}


@router.post("/use")
def use_as_resume(db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    return _use(db, student, builder.assemble(db, student))


@router.post("/snapshots", status_code=201)
def save_snapshot(payload: SnapshotIn, db: Session = Depends(get_db),
                  student: Student = Depends(get_current_student)):
    builder.snapshot(db, student, payload.label)
    return {"snapshots": builder.snapshots(db, student), "snapshot_due": builder.snapshot_due(db, student)}


def _own_snapshot(db: Session, student: Student, snapshot_id: int) -> ResumeSnapshot:
    row = db.get(ResumeSnapshot, snapshot_id)
    if row is None or row.student_id != student.id:
        raise HTTPException(status_code=404, detail="Not found")
    return row


@router.get("/snapshots/{snapshot_id}/pdf")
def snapshot_pdf(snapshot_id: int, db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    row = _own_snapshot(db, student, snapshot_id)
    return _pdf(row.data, _filename(row.data.get("name") or "", "_" + re.sub(r"[^A-Za-z0-9]+", "_", row.label)))


@router.delete("/snapshots/{snapshot_id}", status_code=204)
def delete_snapshot(snapshot_id: int, db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    db.delete(_own_snapshot(db, student, snapshot_id))
    db.commit()


# --- Role-specific versions (Premium) ----------------------------------------------------


def _own_role(db: Session, student: Student, role_id: int) -> RoleResume:
    row = db.get(RoleResume, role_id)
    if row is None or row.student_id != student.id:
        raise HTTPException(status_code=404, detail="Not found")
    return row


@router.post("/roles", status_code=201)
def tailor(payload: TailorIn, db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    """Tailor the resume to a role with AI. Spends one of the month's
    role-specific resumes (Premium 5, Gold 20); a failed call spends none."""
    try:
        row = role_resume.create(db, student, role=payload.role.strip(),
                                 company=(payload.company or "").strip() or None,
                                 job_description=(payload.job_description or "").strip() or None)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except CoachUnavailable as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail=str(exc))
    return _view(db, student, row)


@router.get("/roles/{role_id}")
def get_role(role_id: int, db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    return _view(db, student, _own_role(db, student, role_id))


@router.put("/roles/{role_id}")
def save_role(role_id: int, payload: ResumeContent, db: Session = Depends(get_db),
              student: Student = Depends(get_current_student)):
    row = _own_role(db, student, role_id)
    row.content = payload.cleaned()
    db.commit()
    return _view(db, student, row)


@router.delete("/roles/{role_id}", status_code=204)
def delete_role(role_id: int, db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    db.delete(_own_role(db, student, role_id))
    db.commit()


def _role_data(db: Session, student: Student, row: RoleResume) -> dict:
    return builder.assemble(db, student, builder.merge(builder.defaults(db, student), row.content))


@router.get("/roles/{role_id}/pdf")
def role_pdf(role_id: int, db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    row = _own_role(db, student, role_id)
    data = _role_data(db, student, row)
    return _pdf(data, _filename(data["name"], "_" + re.sub(r"[^A-Za-z0-9]+", "_", row.role)))


@router.post("/roles/{role_id}/use")
def use_role(role_id: int, db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    return _use(db, student, _role_data(db, student, _own_role(db, student, role_id)))
