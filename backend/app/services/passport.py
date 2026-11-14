"""The placement passport: one shareable page a recruiter can trust.

The whole value of a passport over a resume is that a reader can tell what was
checked from what was claimed, so every item carries how it is backed:

* ``verified``  - evidenced by something the college ran: a completed training
                  module, attendance recorded by faculty.
* ``college``   - on the college's own record (CGPA, a skill an officer entered),
                  but not independently tested.
* ``assessed``  - scored by the platform: AI-evaluated mock-interview answers,
                  and mock exams marked on the server (services.question_bank).
* ``self``      - the student's own word.

Projects, internships and certifications carry the same levels from their
achievement rows: ``verified`` once staff checked one, ``college`` for an entry
the placement office made, ``self`` otherwise. A rejected one is left off.

What is deliberately *not* on it: mock exam scores from before the question
bank (marked in the student's browser, so self-reported), real drive outcomes (a rejection is nobody's
business but the student's and the college's), the risk band, and the roll
number. CGPA and contact links are the student's choice to show.
"""

import re
import secrets
from typing import Optional

from sqlalchemy.orm import Session

from app.models.achievement import INTERNSHIP, CERTIFICATION, OFFICER as OFFICE_ENTRY, REJECTED, VERIFIED
from app.models.coach import EXAM, INTERVIEW, PracticeAttempt
from app.models.college import College
from app.models.student import Student
from app.models.student_skill import OFFICER, STUDENT, TRAINING
from app.models.training import StudentTraining, TrainingModule
from app.services import achievements
from app.services.question_bank import SERVER_MARKED
from app.services.readiness import targets_of
from app.services.skills import grouped

DEFAULT_SETTINGS = {"show_cgpa": True, "show_links": True, "show_resume": False}

_LEVEL = {TRAINING: "verified", OFFICER: "college", STUDENT: "self"}


def new_token() -> str:
    return secrets.token_urlsafe(24)


def settings_of(student: Student) -> dict:
    saved = student.passport_settings if isinstance(student.passport_settings, dict) else {}
    return {k: bool(saved.get(k, v)) for k, v in DEFAULT_SETTINGS.items()}


def _lines(text: Optional[str]) -> list[str]:
    if not text or not text.strip():
        return []
    parts = [p.strip(" -•\t") for p in re.split(r"[\n;|]+", text) if p.strip(" -•\t")]
    return parts[:10]


def _achievement_sections(db: Session, student: Student) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {"projects": [], "internships": [], "certifications": []}
    rows = achievements.rows_for(db, student.id)
    if not rows:
        # Nothing lifted out of the free text yet: show it as the student's word.
        for key in out:
            out[key] = [{"title": t, "level": "self"} for t in _lines(getattr(student, key))]
        return out
    # Verified first within each section - it is what a recruiter should see first.
    for r in sorted(rows, key=lambda r: (r.status != VERIFIED, r.id)):
        if r.status == REJECTED:
            continue
        key = ("internships" if r.kind == INTERNSHIP
               else "certifications" if r.kind == CERTIFICATION else "projects")
        if len(out[key]) >= 10:
            continue
        out[key].append({
            "title": r.title,
            "organisation": r.organisation,
            "kind": r.kind,
            "url": r.url,
            "skills": (r.skills or [])[:6],
            "level": ("verified" if r.status == VERIFIED
                      else "college" if r.source == OFFICE_ENTRY else "self"),
            "verified_on": r.reviewed_at.date().isoformat() if r.status == VERIFIED and r.reviewed_at else None,
        })
    return out


def build(db: Session, student: Student) -> dict:
    prefs = settings_of(student)
    college = db.get(College, student.college_id) if student.college_id else None

    skills = []
    for e in grouped(db, student.id):
        top = e["sources"][0]
        skills.append({
            "label": e["label"],
            "level": _LEVEL.get(top["source"], "self"),
            "evidence": top["evidence"] if top["source"] == TRAINING else None,
        })

    training_rows = (
        db.query(TrainingModule.name, TrainingModule.category, StudentTraining.status,
                 StudentTraining.attendance_percent, StudentTraining.mock_test_score,
                 StudentTraining.completed_at)
        .join(StudentTraining, StudentTraining.module_id == TrainingModule.id)
        .filter(StudentTraining.student_id == student.id)
        .all()
    )
    completed = [
        {"module": t.name, "category": t.category, "attendance": t.attendance_percent,
         "score": t.mock_test_score,
         "completed_at": t.completed_at.date().isoformat() if t.completed_at else None}
        for t in training_rows if t.status == "completed"
    ]
    attendance = [t.attendance_percent for t in training_rows if t.attendance_percent is not None]

    answers = (
        db.query(PracticeAttempt.score, PracticeAttempt.created_at)
        .filter(PracticeAttempt.student_id == student.id, PracticeAttempt.kind == INTERVIEW)
        .order_by(PracticeAttempt.created_at.desc())
        .limit(20)
        .all()
    )

    exams = [
        e for e in (
            db.query(PracticeAttempt.score, PracticeAttempt.detail, PracticeAttempt.created_at)
            .filter(PracticeAttempt.student_id == student.id, PracticeAttempt.kind == EXAM)
            .order_by(PracticeAttempt.created_at.desc())
            .limit(40)
        )
        if (e.detail or {}).get("marked") == SERVER_MARKED
    ][:20]

    links = {}
    if prefs["show_links"]:
        links.update({"linkedin": student.linkedin_url, "github": student.github_url})
    if prefs["show_resume"]:
        links["resume"] = student.resume_url
    return {
        "name": student.full_name,
        "branch": student.branch,
        "batch_year": student.batch_year,
        "college": college.name if college else None,
        "academics": (
            {"cgpa": student.cgpa, "no_backlogs": not (student.backlogs or 0)}
            if prefs["show_cgpa"] and student.cgpa is not None else None
        ),
        "skills": skills,
        "training": completed,
        "training_attendance": round(sum(attendance) / len(attendance)) if attendance else None,
        "interview_practice": (
            {"answers": len(answers), "average": round(sum(a.score for a in answers) / len(answers)),
             "last_at": answers[0].created_at.date().isoformat()}
            if answers else None
        ),
        "mock_exams": (
            {"papers": len(exams), "average": round(sum(e.score for e in exams) / len(exams)),
             "last_at": exams[0].created_at.date().isoformat()}
            if exams else None
        ),
        **_achievement_sections(db, student),
        "interests": [t["role"] for t in targets_of(student)],
        "links": {k: v for k, v in links.items() if v},
        "updated_at": student.updated_at.date().isoformat() if student.updated_at else None,
    }
