"""A college's own competency framework: the roles it prepares students for.

The platform ships a standard catalogue of campus roles in code
(``services.readiness.ROLE_CATALOGUE``) - but it is engineering-shaped, and a
college running MBA, pharmacy or nursing programmes needs roles the catalogue
will never have, with competencies its own faculty define.

One row per role a college has defined or changed. A row whose name matches a
standard role *replaces* it for that college; ``active = False`` on such a row
hides the standard role instead. Deleting the row brings the standard one back.
Requirements are kept as one JSON list rather than a child table: they are
always read and edited as a whole, and the list is short by design.
"""

from datetime import datetime

from sqlalchemy import JSON, Boolean, Column, DateTime, ForeignKey, Integer, String, UniqueConstraint

from app.core.database import Base


class CompetencyRole(Base):
    __tablename__ = "competency_roles"
    __table_args__ = (
        UniqueConstraint("college_id", "name", name="uq_competency_role_college_name"),
    )

    id = Column(Integer, primary_key=True, index=True)
    college_id = Column(Integer, ForeignKey("colleges.id"), nullable=False, index=True)
    name = Column(String(120), nullable=False)
    #: Programmes the role is for ("MBA", "B.Pharm"). Empty means every programme.
    programmes = Column(JSON, nullable=False, default=list)
    #: Words in a job title that mean this role ("pharmacist", "qa officer").
    #: Checked before the standard title rules.
    title_keywords = Column(JSON, nullable=False, default=list)
    #: [{"label": str, "aliases": [str], "weight": 0.1-1.0}] - a competency and
    #: the recorded skills that satisfy it.
    requirements = Column(JSON, nullable=False, default=list)
    active = Column(Boolean, nullable=False, default=True)
    updated_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
