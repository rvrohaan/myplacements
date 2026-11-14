"""Projects, internships, certifications and the like - each one checkable.

``Student.projects``, ``internships`` and ``certifications`` are free text, so a
recruiter reading them cannot tell a project a faculty member watched being
built from one the student typed the night before. These rows keep every item
separate with what backs it: a link that can be opened, who checked it, when.

The three free-text columns survive as a **derived cache**, exactly as
``Student.skills`` does for ``student_skills`` - they are read by the AI prompts,
the matcher, risk scoring and the exports. Their one writer is
``services.achievements.resync``.
"""

from datetime import datetime

from sqlalchemy import JSON, Column, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.core.database import Base

#: What kind of thing it is. The first three map onto the free-text columns.
PROJECT = "project"
INTERNSHIP = "internship"
CERTIFICATION = "certification"
COMPETITION = "competition"
PUBLICATION = "publication"
KINDS = (PROJECT, INTERNSHIP, CERTIFICATION, COMPETITION, PUBLICATION)

#: Who put it there. ``import`` is what the free-text columns held before these
#: rows existed - nobody can now say whether a student or an officer typed it.
STUDENT = "student"
OFFICER = "officer"
IMPORT = "import"
SOURCES = (STUDENT, OFFICER, IMPORT)

#: Where it stands. Plain strings, like ``student_skills.source``, so the list
#: can grow without an enum migration.
UNREVIEWED = "unreviewed"  # on the profile, nobody has been asked to check it
PENDING = "pending"        # the student asked staff to verify it
VERIFIED = "verified"      # a member of staff checked it
REJECTED = "rejected"      # checked and not accepted; kept so the student sees why
STATUSES = (UNREVIEWED, PENDING, VERIFIED, REJECTED)


class Achievement(Base):
    __tablename__ = "achievements"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(
        Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True
    )
    college_id = Column(Integer, ForeignKey("colleges.id"), nullable=True, index=True)

    kind = Column(String(24), nullable=False)
    title = Column(String(200), nullable=False)
    #: The company, issuer or event - "Infosys", "AWS", "Smart India Hackathon".
    organisation = Column(String(200), nullable=True)
    description = Column(Text, nullable=True)
    #: Display labels, as typed.
    skills = Column(JSON, nullable=True)
    #: Something a reviewer can open: a repository, a certificate, a letter.
    url = Column(String(500), nullable=True)
    start_date = Column(Date, nullable=True)
    end_date = Column(Date, nullable=True)

    source = Column(String(16), nullable=False, default=STUDENT)
    status = Column(String(16), nullable=False, default=UNREVIEWED, index=True)
    submitted_at = Column(DateTime, nullable=True)
    reviewed_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    #: Why it was rejected, or what was checked. Shown to the student.
    review_note = Column(Text, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    student = relationship("Student", backref="achievement_rows")
    reviewed_by = relationship("User")

    @property
    def reviewer_name(self) -> str | None:
        return self.reviewed_by.full_name if self.reviewed_by else None
