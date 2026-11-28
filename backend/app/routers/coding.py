"""Coding practice (``services.coding``). The student's own rows only; the code
is run in their browser, never here."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_student
from app.models.student import Student
from app.services import coding

portal_router = APIRouter(prefix="/portal/coding", tags=["coding"])


def _problem(slug: str) -> dict:
    p = coding.problem(slug)
    if p is None:
        raise HTTPException(status_code=404, detail="Not found")
    return p


@portal_router.get("")
def list_problems(student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    return coding.listing(db, student)


@portal_router.get("/{slug}")
def get_problem(slug: str, student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    return coding.detail(db, student, _problem(slug))


class AttemptIn(BaseModel):
    language: Literal["python", "javascript"]
    code: str = Field(max_length=coding.MAX_CODE)
    passed: int = Field(ge=0)
    total: int = Field(ge=0)


@portal_router.put("/{slug}/attempt")
def save_attempt(slug: str, payload: AttemptIn, student: Student = Depends(get_current_student),
                 db: Session = Depends(get_db)):
    p = _problem(slug)
    if payload.total not in (0, len(p["tests"])) or payload.passed > payload.total:
        raise HTTPException(status_code=422, detail="Those results don't match this problem's tests.")
    coding.save(db, student, p, language=payload.language, code=payload.code,
                passed=payload.passed, total=payload.total)
    return coding.detail(db, student, p)
