"""A student's GitHub, on the portal (``services.github``). Own rows only."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_student
from app.models.github import GitHubRepo
from app.models.student import Student
from app.services import github
from app.services.github import GitHubError

portal_router = APIRouter(prefix="/portal/me/github", tags=["github"])


def _fail(exc: GitHubError):
    raise HTTPException(status_code=exc.status, detail=str(exc))


def _account(db: Session, student: Student):
    acct = github.account_of(db, student)
    if acct is None:
        raise HTTPException(status_code=404, detail="Link your GitHub account first.")
    return acct


@portal_router.get("")
def get_github(student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    return github.to_dict(db, student, github.account_of(db, student))


class LinkIn(BaseModel):
    username: str = Field(min_length=1, max_length=200)


@portal_router.post("")
def link_github(payload: LinkIn, student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    try:
        acct = github.link(db, student, payload.username)
    except GitHubError as exc:  # nothing is written before GitHub answers
        _fail(exc)
    return github.to_dict(db, student, acct)


@portal_router.post("/sync")
def sync_github(student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    acct = _account(db, student)
    try:
        github.sync(db, acct)
    except GitHubError as exc:
        _fail(exc)
    return github.to_dict(db, student, acct)


@portal_router.post("/verify")
def verify_github(student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    acct = _account(db, student)
    try:
        ok = github.verify(db, acct)
    except GitHubError as exc:
        _fail(exc)
    if not ok:
        raise HTTPException(status_code=409, detail=f"The code {acct.verify_code} isn't in your GitHub bio yet. "
                                                    "GitHub can take a minute to show a change.")
    return github.to_dict(db, student, acct)


@portal_router.delete("")
def unlink_github(student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    github.unlink(db, student)
    return {"linked": False}


@portal_router.post("/repos/{repo_id}/project", status_code=201)
def repo_to_project(repo_id: int, student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    acct = _account(db, student)
    repo = db.get(GitHubRepo, repo_id)
    if repo is None or repo.account_id != acct.id:
        raise HTTPException(status_code=404, detail="Not found")
    try:
        row = github.import_repo(db, student, repo)
    except GitHubError as exc:
        _fail(exc)
    return {"achievement_id": row.id, **github.to_dict(db, student, acct)}
