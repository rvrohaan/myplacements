"""Competition discovery (``services.competitions``).

* Students - with a college or without - browse open competitions at
  ``/portal/competitions`` and mark them saved / registered / took part.
* The platform owner runs it from the console: the weekly scan switch, "Scan
  now", adding and editing competitions by hand, and hiding a wrong one.
* The scheduler calls ``/competitions/cron/run`` hourly; it does anything only
  on the scan day, once a week, with the switch on.
"""

import logging
import secrets
from datetime import date, datetime
from typing import Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_student, require_roles
from app.core.timeutil import local_now
from app.models.competition import DISCIPLINES, KINDS, Competition, CompetitionScan
from app.models.platform_setting import get_platform_settings
from app.models.student import Student
from app.models.user import User, UserRole
from app.services import competitions

logger = logging.getLogger(__name__)

portal_router = APIRouter(prefix="/portal/competitions", tags=["competitions"])
router = APIRouter(prefix="/competitions", tags=["competitions"])
cron_router = APIRouter(prefix="/competitions", tags=["competitions"])

_owner = require_roles(UserRole.SUPER_ADMIN)


# --- Students -----------------------------------------------------------------------


@portal_router.get("")
def browse(
    scope: Literal["for_you", "all", "mine"] = "for_you",
    kind: Optional[str] = Query(default=None, max_length=24),
    mode: Optional[Literal["online", "offline", "hybrid"]] = None,
    q: Optional[str] = Query(default=None, max_length=80),
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    return competitions.for_student(db, student, scope=scope, kind=kind, mode=mode, q=q)


class MarkIn(BaseModel):
    status: Optional[Literal["saved", "registered", "done"]] = None


@portal_router.put("/{competition_id}/mark")
def mark(competition_id: int, payload: MarkIn, student: Student = Depends(get_current_student),
         db: Session = Depends(get_db)):
    c = db.get(Competition, competition_id)
    if c is None or c.status != "published":
        raise HTTPException(status_code=404, detail="Not found")
    return {"mark": competitions.set_mark(db, student, c, payload.status)}


# --- Platform owner -----------------------------------------------------------------


def _scan_out(s: Optional[CompetitionScan]) -> Optional[dict]:
    if s is None:
        return None
    return {"id": s.id, "week": s.week.isoformat(), "status": s.status, "error": s.error,
            "started_at": s.started_at.isoformat(), "finished_at": s.finished_at.isoformat() if s.finished_at else None,
            "found": s.found, "new_count": s.new_count, "manual": s.triggered_by_id is not None}


@router.get("/platform")
def platform(db: Session = Depends(get_db), _: User = Depends(_owner)):
    today = local_now().date()
    rows = db.query(Competition).order_by(Competition.created_at.desc()).limit(300).all()
    scans = db.query(CompetitionScan).order_by(CompetitionScan.started_at.desc()).limit(5).all()
    return {
        "schedule_enabled": bool(get_platform_settings(db).competition_scan_schedule_enabled),
        "schedule": {"weekday": competitions.SCAN_WEEKDAY, "hour": competitions.SCAN_HOUR},
        "running": _scan_out(competitions.running(db)),
        "scans": [_scan_out(s) for s in scans],
        "items": [{**competitions.to_admin(c), "open": competitions.is_open(c, today)} for c in rows],
        "ai_available": bool(settings.ANTHROPIC_API_KEY.strip()),
    }


class PlatformIn(BaseModel):
    schedule_enabled: bool


@router.put("/platform")
def set_platform(payload: PlatformIn, db: Session = Depends(get_db), user: User = Depends(_owner)):
    row = get_platform_settings(db)
    if payload.schedule_enabled != bool(row.competition_scan_schedule_enabled):
        row.competition_scan_schedule_enabled = payload.schedule_enabled
        row.updated_by_id = user.id
        db.commit()
        logger.info("Competition weekly scan %s by %s", "started" if payload.schedule_enabled else "stopped", user.email)
    return platform(db, user)


@router.post("/scan", status_code=202)
def scan_now(background: BackgroundTasks, db: Session = Depends(get_db), user: User = Depends(_owner)):
    """Search for open competitions now, in the background (a few minutes).
    Costs credit like the weekly run."""
    if not settings.ANTHROPIC_API_KEY.strip():
        raise HTTPException(status_code=503, detail="No Anthropic API key is configured.")
    if competitions.running(db):
        raise HTTPException(status_code=409, detail="A scan is already running.")
    scan = competitions.claim_scan(db, triggered_by_id=user.id)
    background.add_task(competitions.execute_claimed_scan, scan.id)
    return _scan_out(scan)


class CompetitionIn(BaseModel):
    title: Optional[str] = Field(default=None, min_length=2, max_length=200)
    organiser: Optional[str] = Field(default=None, max_length=160)
    kind: Optional[str] = None
    mode: Optional[Literal["online", "offline", "hybrid"]] = None
    location: Optional[str] = Field(default=None, max_length=160)
    eligibility: Optional[str] = Field(default=None, max_length=1000)
    disciplines: Optional[list[str]] = Field(default=None, max_length=10)
    skills: Optional[list[str]] = Field(default=None, max_length=12)
    summary: Optional[str] = Field(default=None, max_length=1000)
    prizes: Optional[str] = Field(default=None, max_length=300)
    team_size: Optional[str] = Field(default=None, max_length=60)
    fee: Optional[str] = Field(default=None, max_length=60)
    registration_url: Optional[str] = Field(default=None, max_length=500)
    registration_deadline: Optional[date] = None
    starts_on: Optional[date] = None
    ends_on: Optional[date] = None
    status: Optional[Literal["published", "hidden"]] = None

    @field_validator("kind")
    @classmethod
    def _kind(cls, v):
        if v is not None and v not in KINDS:
            raise ValueError(f"kind must be one of {', '.join(KINDS)}")
        return v

    @field_validator("disciplines")
    @classmethod
    def _disciplines(cls, v):
        if v is None:
            return v
        bad = [d for d in v if d not in DISCIPLINES]
        if bad:
            raise ValueError(f"unknown discipline {bad[0]!r}")
        return list(dict.fromkeys(v)) or ["any"]

    @field_validator("skills")
    @classmethod
    def _skills(cls, v):
        return None if v is None else list(dict.fromkeys(s.strip()[:60] for s in v if s.strip()))

    @field_validator("registration_url")
    @classmethod
    def _url(cls, v):
        if v is not None and not v.strip().lower().startswith(("http://", "https://")):
            raise ValueError("The registration link must start with http:// or https://")
        return v.strip() if v else v


class NewCompetitionIn(CompetitionIn):
    title: str = Field(min_length=2, max_length=200)
    registration_url: str = Field(max_length=500)


def _apply(c: Competition, data: dict) -> None:
    for field, value in data.items():
        if isinstance(value, str):
            value = value.strip() or None
        setattr(c, field, value)
    if c.title and ("title" in data or "organiser" in data):
        c.dedupe_key = competitions.dedupe_key(c.title, c.organiser)


@router.post("", status_code=201)
def create(payload: NewCompetitionIn, db: Session = Depends(get_db), _: User = Depends(_owner)):
    key = competitions.dedupe_key(payload.title, payload.organiser)
    if db.query(Competition).filter(Competition.dedupe_key == key).first():
        raise HTTPException(status_code=409, detail="That competition is already listed.")
    c = Competition(dedupe_key=key, source="admin", status=payload.status or "published",
                    kind=payload.kind or "other", disciplines=payload.disciplines or ["any"])
    _apply(c, payload.model_dump(exclude_unset=True, exclude={"status"}))
    db.add(c)
    db.commit()
    return competitions.to_admin(c)


@router.put("/{competition_id}")
def update(competition_id: int, payload: CompetitionIn, db: Session = Depends(get_db), _: User = Depends(_owner)):
    c = db.get(Competition, competition_id)
    if c is None:
        raise HTTPException(status_code=404, detail="Not found")
    data = payload.model_dump(exclude_unset=True)
    _apply(c, data)
    # An owner-edited scan find is now curated: a later scan no longer touches it.
    c.source = "admin"
    clash = (db.query(Competition)
             .filter(Competition.dedupe_key == c.dedupe_key, Competition.id != c.id).first())
    if clash:
        db.rollback()
        raise HTTPException(status_code=409, detail="Another listing already has that title and organiser.")
    db.commit()
    return competitions.to_admin(c)


@router.delete("/{competition_id}", status_code=204)
def delete(competition_id: int, db: Session = Depends(get_db), _: User = Depends(_owner)):
    c = db.get(Competition, competition_id)
    if c is None:
        raise HTTPException(status_code=404, detail="Not found")
    db.delete(c)
    db.commit()


# --- Scheduler ----------------------------------------------------------------------


@cron_router.post("/cron/run")
def cron_run(request: Request, background: BackgroundTasks, db: Session = Depends(get_db)):
    """Hourly tick from ``run_cron.py``: prunes old listings (free), and on the
    scan day, from the scan hour, claims the week's run once - only while the
    switch is on, which is how it ships."""
    expected = settings.CRON_TOKEN.strip()
    if not expected or not secrets.compare_digest(request.headers.get("x-cron-token", ""), expected):
        raise HTTPException(status_code=404, detail="Not Found")
    now = local_now()
    week = competitions.week_of(now.date())
    summary = {"week": week.isoformat(), "scheduled": False, "queued": None, "resumed": [],
               "pruned": competitions.prune(db, now.date())}
    if not get_platform_settings(db).competition_scan_schedule_enabled:
        return summary
    summary["scheduled"] = True
    if now.weekday() < competitions.SCAN_WEEKDAY or (now.weekday() == competitions.SCAN_WEEKDAY
                                                      and now.hour < competitions.SCAN_HOUR):
        return summary
    for scan in competitions.stale_scans(db, week):
        scan.started_at = datetime.utcnow()
        scan.status, scan.error = "ok", None
        db.commit()
        background.add_task(competitions.execute_claimed_scan, scan.id)
        summary["resumed"].append(scan.id)
    if not summary["resumed"]:
        scan = competitions.claim_scan(db, week=week)
        if scan is not None:
            background.add_task(competitions.execute_claimed_scan, scan.id)
            summary["queued"] = scan.id
    return summary
