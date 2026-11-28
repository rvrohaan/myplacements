"""Hiring patterns for a company on the student's own college's books
(``services.hiring_patterns``)."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_college_student
from app.models.company import Company
from app.models.student import Student
from app.services import hiring_patterns

portal_router = APIRouter(prefix="/portal/me/hiring-patterns", tags=["hiring-patterns"])


@portal_router.get("/{company_id}")
def company_patterns(company_id: int, student: Student = Depends(get_college_student), db: Session = Depends(get_db)):
    company = db.get(Company, company_id)
    if (company is None or company.college_id != student.college_id
            or company.review_status not in (None, "approved")):
        raise HTTPException(status_code=404, detail="Not found")
    return hiring_patterns.for_company(db, student, company)
