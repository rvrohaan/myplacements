"""TechRadar: what employers are building (``services.tech_radar``).

* Staff read it per company (``/tech-radar/companies/{id}``), for companies
  they can see.
* Students read it for a company they're aiming at (``/portal/me/tech-radar``),
  and get new items on their Today card.
* The platform owner runs it from the console: the weekly schedule switch, a
  "Scan now", the recent findings, and hiding an item that is wrong.
* The scheduler calls ``/tech-radar/cron/run`` hourly; it does anything only on
  the scan day, once a week, with the switch on.
"""

import logging
import secrets
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_staff, get_current_student, require_roles
from app.core.timeutil import local_now
from app.models.company import Company
from app.models.platform_setting import get_platform_settings
from app.models.student import Student
from app.models.tech_radar import TechDevelopment, TechRadarCompany, TechRadarScan
from app.models.user import User, UserRole
from app.routers.companies import _accessible_company
from app.services import tech_radar

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/tech-radar", tags=["tech-radar"])
portal_router = APIRouter(prefix="/portal/me/tech-radar", tags=["tech-radar"])
cron_router = APIRouter(prefix="/tech-radar", tags=["tech-radar"])

_owner = require_roles(UserRole.SUPER_ADMIN)


# --- Staff ------------------------------------------------------------------------


@router.get("/companies/{company_id}")
def company_radar(company_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_staff)):
    company = _accessible_company(company_id, db, user)
    return {
        "company": company.name,
        "tech_stack": company.tech_stack,
        "careers_url": company.careers_url,
        "engineering_blog_url": company.engineering_blog_url,
        "last_read": tech_radar.last_read(db, company.name),
        "developments": tech_radar.for_company(db, company.name),
        "schedule_enabled": bool(get_platform_settings(db).tech_radar_schedule_enabled),
    }


# --- Students -----------------------------------------------------------------------


@portal_router.get("")
def student_radar(
    company_id: Optional[int] = None,
    company_name: Optional[str] = Query(default=None, max_length=120),
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    """For a company on the student's college's books (by id), or one a student
    with no college typed in (by name). What employers publish about their own
    technology is public; only the matching is ours."""
    if company_id is not None:
        company = db.get(Company, company_id)
        if company is None or company.college_id != student.college_id or student.college_id is None:
            raise HTTPException(status_code=404, detail="Not found")
        name = company.name
    elif (company_name or "").strip():
        name = company_name.strip()
    else:
        raise HTTPException(status_code=422, detail="Name a company.")
    return {"company": name, "last_read": tech_radar.last_read(db, name),
            "developments": tech_radar.for_company(db, name, limit=6)}


feed_router = APIRouter(prefix="/portal/tech-news", tags=["tech-radar"])


@feed_router.get("")
def student_feed(
    scope: Optional[str] = Query(default=None, max_length=16),
    company: Optional[str] = Query(default=None, max_length=200),
    skill: Optional[str] = Query(default=None, max_length=80),
    page: int = Query(default=0, ge=0, le=500),
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    """The student's MyTechRadar page. Public information about employers'
    technology; only the matching to the student is personal."""
    return tech_radar.feed(db, student, scope=scope, company=company, skill=skill, page=page)


# --- Platform owner -----------------------------------------------------------------


def _scan_out(s: Optional[TechRadarScan]) -> Optional[dict]:
    if s is None:
        return None
    return {"id": s.id, "week": s.week.isoformat(), "status": s.status, "error": s.error,
            "started_at": s.started_at.isoformat(), "finished_at": s.finished_at.isoformat() if s.finished_at else None,
            "companies": s.companies, "found": s.found, "new_count": s.new_count, "manual": s.triggered_by_id is not None}


@router.get("/platform")
def platform(db: Session = Depends(get_db), _: User = Depends(_owner)):
    settings_row = get_platform_settings(db)
    scans = db.query(TechRadarScan).order_by(TechRadarScan.started_at.desc()).limit(5).all()
    recent = db.query(TechDevelopment).order_by(TechDevelopment.retrieved_at.desc()).limit(30).all()
    return {
        "schedule_enabled": bool(settings_row.tech_radar_schedule_enabled),
        "schedule": {"weekday": tech_radar.SCAN_WEEKDAY, "hour": tech_radar.SCAN_HOUR},
        "budget": {"companies_per_scan": tech_radar.COMPANIES_PER_SCAN, "refresh_days": tech_radar.REFRESH_DAYS},
        "followed": len(tech_radar.followed(db)),
        "read": db.query(TechRadarCompany).filter(TechRadarCompany.last_scanned_at.isnot(None)).count(),
        "due_next": [c["name"] for c in tech_radar.pick(db)],
        "running": _scan_out(tech_radar.running(db)),
        "scans": [_scan_out(s) for s in scans],
        "recent": [tech_radar.to_dict(d) for d in recent],
    }


class PlatformIn(BaseModel):
    schedule_enabled: bool


@router.put("/platform")
def set_platform(payload: PlatformIn, db: Session = Depends(get_db), user: User = Depends(_owner)):
    row = get_platform_settings(db)
    if payload.schedule_enabled != bool(row.tech_radar_schedule_enabled):
        row.tech_radar_schedule_enabled = payload.schedule_enabled
        row.updated_by_id = user.id
        db.commit()
        logger.info("TechRadar weekly scan %s by %s", "started" if payload.schedule_enabled else "stopped", user.email)
    return platform(db, user)


@router.post("/scan", status_code=202)
def scan_now(background: BackgroundTasks, db: Session = Depends(get_db), user: User = Depends(_owner)):
    """Read the next batch of companies now, in the background (a dozen
    companies take several minutes). Costs credit like the weekly run."""
    if not settings.ANTHROPIC_API_KEY.strip():
        raise HTTPException(status_code=503, detail="No Anthropic API key is configured.")
    if tech_radar.running(db):
        raise HTTPException(status_code=409, detail="A scan is already running.")
    if not tech_radar.pick(db):
        raise HTTPException(status_code=409, detail="Every company was read in the last "
                                                    f"{tech_radar.REFRESH_DAYS} days. Nothing is due.")
    scan = tech_radar.claim_scan(db, triggered_by_id=user.id)
    background.add_task(tech_radar.execute_claimed_scan, scan.id)
    return _scan_out(scan)


class DevelopmentIn(BaseModel):
    hidden: bool


@router.patch("/developments/{development_id}")
def set_hidden(development_id: int, payload: DevelopmentIn, db: Session = Depends(get_db),
               _: User = Depends(_owner)):
    d = db.get(TechDevelopment, development_id)
    if d is None:
        raise HTTPException(status_code=404, detail="Not found")
    d.hidden = payload.hidden
    db.commit()
    return tech_radar.to_dict(d)


# --- Scheduler ----------------------------------------------------------------------


@cron_router.post("/cron/run")
def cron_run(request: Request, background: BackgroundTasks, db: Session = Depends(get_db)):
    """Hourly tick from ``run_cron.py``. On the scan day, from the scan hour,
    claims the week's run (once) and reads in the background; resumes a run a
    restart stranded. Nothing at all while the switch is off, which is how it
    ships - apart from free housekeeping."""
    expected = settings.CRON_TOKEN.strip()
    if not expected or not secrets.compare_digest(request.headers.get("x-cron-token", ""), expected):
        raise HTTPException(status_code=404, detail="Not Found")

    now = local_now()
    week = tech_radar.week_of(now.date())
    summary = {"week": week.isoformat(), "scheduled": False, "queued": None, "resumed": [], "pruned": 0}
    summary["pruned"] = tech_radar.prune(db)
    if not get_platform_settings(db).tech_radar_schedule_enabled:
        return summary
    summary["scheduled"] = True
    if now.weekday() < tech_radar.SCAN_WEEKDAY or (now.weekday() == tech_radar.SCAN_WEEKDAY
                                                    and now.hour < tech_radar.SCAN_HOUR):
        return summary
    for scan in tech_radar.stale_scans(db, week):
        scan.started_at = datetime.utcnow()
        scan.status, scan.error = "ok", None
        db.commit()
        background.add_task(tech_radar.execute_claimed_scan, scan.id)
        summary["resumed"].append(scan.id)
    if not summary["resumed"] and tech_radar.pick(db, limit=1):
        scan = tech_radar.claim_scan(db, week=week)
        if scan is not None:
            background.add_task(tech_radar.execute_claimed_scan, scan.id)
            summary["queued"] = scan.id
    return summary
