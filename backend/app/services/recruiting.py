"""Who a recruiter may see for a drive, and what they see of each student.

**Eligible** means the drive's own rules - CGPA floor, backlog ceiling, branch
list - applied exactly as the student-side apply check applies them, to students
still seeking placement. A recruiter never sees a student the drive's criteria
exclude, a placed student, or anyone from another college.

**What they see** is the college's placement record of the student, framed the
way the placement passport frames it: every skill labelled by what backs it, so
a recruiter can tell training-verified Python from self-declared Python. What
they never see: roll number, email, phone, the risk band, the readiness score
(which mixes in self-marked practice), and any other drive's outcomes.
"""

from sqlalchemy.orm import Session, joinedload

from app.models.drive import Drive, DriveParticipant, ParticipantStatus
from app.models.student import PlacementStatus, Student
from app.services import passport, readiness

# Statuses a recruiter's shortlist owns: they may set and undo these, and
# nothing past them - rounds, selection and offers stay with the placement cell.
RECRUITER_MUTABLE = (ParticipantStatus.REGISTERED, ParticipantStatus.SHORTLISTED)


def is_eligible(drive: Drive, student: Student) -> bool:
    from app.routers.portal import _is_eligible

    return student.placement_status == PlacementStatus.UNPLACED and _is_eligible(drive, student)


def eligible_students(db: Session, drive: Drive) -> list[Student]:
    college_id = drive.college_id or (drive.company.college_id if drive.company else None)
    students = (
        db.query(Student)
        .options(joinedload(Student.user))
        .filter(Student.college_id == college_id, Student.placement_status == PlacementStatus.UNPLACED)
        .all()
    )
    return [s for s in students if is_eligible(drive, s)]


def candidates(db: Session, drive: Drive) -> tuple[list[dict], dict]:
    """Every eligible student for the drive, with skill fit and pipeline state,
    and the requirement list the fit was measured against."""
    students = eligible_students(db, drive)
    participants = {
        p.student_id: p
        for p in db.query(DriveParticipant).filter(DriveParticipant.drive_id == drive.id)
    }
    reqs, source = readiness.requirements_for(
        db, role=drive.job_role, college_id=drive.college_id, job_description=drive.job_description,
    )
    evidence = readiness.gather_many(db, students)
    out = []
    for s in students:
        ev = evidence[s.id]
        fit = readiness.skill_fit(ev, reqs)
        p = participants.get(s.id)
        verified = sum(1 for sk in ev.skills if sk["sources"][0]["source"] == "training")
        out.append({
            "student_id": s.id,
            "name": s.full_name,
            "branch": s.branch,
            "batch_year": s.batch_year,
            "cgpa": s.cgpa,
            "backlogs": s.backlogs or 0,
            "skill_match": fit["score"],
            "matched": [m["requirement"] for m in fit.get("matched", [])],
            "missing": fit.get("missing", []),
            "skills": [sk["label"] for sk in ev.skills][:12],
            "verified_skills": verified,
            "projects": ev.achievements["projects"] if ev.achievements else readiness._count_items(s.projects),
            "internships": (ev.achievements["internships"] if ev.achievements
                            else readiness._count_items(s.internships, commas=False)),
            "verified_achievements": (
                ev.achievements["verified_projects"] + ev.achievements["verified_internships"]
                if ev.achievements else 0
            ),
            "has_resume": bool(s.resume_url),
            "applied": bool(p and p.source != "recruiter"),
            "status": p.status if p else None,
            "shortlisted": bool(p and p.status not in (ParticipantStatus.REGISTERED,
                                                       ParticipantStatus.REJECTED, ParticipantStatus.WITHDRAWN)),
        })
    out.sort(key=lambda c: (-(c["skill_match"] or 0), -(c["cgpa"] or 0), c["name"] or ""))
    return out, {"requirements": [r.label for r in reqs], "source": source}


def profile(db: Session, drive: Drive, student: Student) -> dict:
    """One candidate in full, as the recruiter sees them."""
    base = passport.build(db, student)
    # The passport honours the student's own sharing choices. This is the
    # college's record shared with an employer for a drive the student is
    # eligible for, so CGPA and the resume are always part of it - the same
    # things the placement cell would put on a shortlist sheet.
    base["academics"] = {"cgpa": student.cgpa, "backlogs": student.backlogs or 0, "no_backlogs": not (student.backlogs or 0)}
    base["links"] = {k: v for k, v in {
        "linkedin": student.linkedin_url, "github": student.github_url, "resume": student.resume_url,
    }.items() if v}
    reqs, _ = readiness.requirements_for(
        db, role=drive.job_role, college_id=drive.college_id, job_description=drive.job_description,
    )
    fit = readiness.skill_fit(readiness.gather(db, student), reqs)
    base["skill_fit"] = {
        "score": fit["score"],
        "matched": fit.get("matched", []),
        "missing": fit.get("missing", []),
        # _technical speaks to the student ("your profile"); here a recruiter reads it.
        "evidence": fit["evidence"].replace("your profile", "their profile"),
    }
    p = (
        db.query(DriveParticipant)
        .filter(DriveParticipant.drive_id == drive.id, DriveParticipant.student_id == student.id)
        .first()
    )
    base["student_id"] = student.id
    base["status"] = p.status if p else None
    base["applied"] = bool(p and p.source != "recruiter")
    return base

