import logging
import os
import re
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.core.config import settings
from app.core.database import Base, engine

# Without this, Python only prints warnings and errors, so the app's own info
# lines ("Opportunity scan: 3 found ...") never reach the Railway logs. Uvicorn
# keeps its own handlers; this covers the "app.*" loggers.
logging.basicConfig(format="%(levelname)s:     %(name)s: %(message)s")
logging.getLogger("app").setLevel(logging.INFO)
from app.core.migrations import run_migrations
from app.services.ai_usage import ActorMiddleware
from app.services.entitlements import QuotaExceeded
from app.routers import (
    accounts,
    achievements,
    ai_usage,
    analytics,
    auth,
    coach,
    colleges,
    competencies,
    curriculum,
    entitlements,
    communications,
    companies,
    company_directory,
    competitions,
    contact,
    exam_pathways,
    github,
    hiring_patterns,
    learning,
    coding,
    project_ideas,
    daily_updates,
    drives,
    employer_accounts,
    hr_contacts,
    job_leads,
    mentoring,
    notifications,
    offers,
    officers,
    passport,
    payments,
    recruiters,
    portal,
    insights,
    reports,
    resume_builder,
    roadmap,
    student_accounts,
    students,
    talent,
    tech_radar,
    training,
    users,
)

import app.models  # ensure all models are registered before create_all


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Bring the schema up to date once, on startup.

    This deliberately does not run at import time: importing ``app.main`` must
    not need a reachable database, or the test suite could not build a client
    without one. uvicorn runs this on boot, which is the only place it matters.
    """
    Base.metadata.create_all(bind=engine)
    run_migrations(engine)  # add columns to pre-existing tables
    yield


app = FastAPI(
    title="MyJobCoach",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    lifespan=lifespan,
)

# Allow the apex domain and any college subdomain (in prod), plus localhost and
# *.localhost subdomains (in dev). Regex is required because the set of tenant
# subdomains is open-ended.
_base = re.escape(settings.BASE_DOMAIN)
@app.exception_handler(QuotaExceeded)
async def _quota_exceeded(_request, exc: QuotaExceeded):
    # 402: the request was fine; the plan's allowance for it is spent.
    return JSONResponse(status_code=402, content={"detail": str(exc)})


# Who each request is, for the AI usage ledger (services.ai_usage).
app.add_middleware(ActorMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=rf"https?://([a-z0-9-]+\.)*({_base}|localhost)(:\d+)?",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    # Pagination total on list endpoints; custom response headers are hidden from
    # JS unless explicitly exposed.
    expose_headers=["X-Total-Count"],
)

app.include_router(auth.router, prefix="/api")
app.include_router(contact.router, prefix="/api")
app.include_router(student_accounts.router, prefix="/api")
app.include_router(employer_accounts.router, prefix="/api")
app.include_router(users.router, prefix="/api")
app.include_router(colleges.router, prefix="/api")
app.include_router(companies.router, prefix="/api")
app.include_router(students.router, prefix="/api")
app.include_router(drives.router, prefix="/api")
app.include_router(offers.router, prefix="/api")
app.include_router(insights.router, prefix="/api")
app.include_router(reports.router, prefix="/api")
app.include_router(officers.router, prefix="/api")
app.include_router(communications.router, prefix="/api")
app.include_router(hr_contacts.router, prefix="/api")
app.include_router(daily_updates.router, prefix="/api")
app.include_router(job_leads.router, prefix="/api")
# The tokenless scheduler ticks, kept off the staff-gated routers above.
app.include_router(daily_updates.cron_router, prefix="/api")
app.include_router(job_leads.cron_router, prefix="/api")
app.include_router(notifications.router, prefix="/api")
app.include_router(training.router, prefix="/api")
app.include_router(analytics.router, prefix="/api")
app.include_router(portal.router, prefix="/api")
app.include_router(coach.router, prefix="/api")
app.include_router(passport.router, prefix="/api")
app.include_router(passport.public_router, prefix="/api")
app.include_router(mentoring.staff_router, prefix="/api")
app.include_router(mentoring.portal_router, prefix="/api")
app.include_router(mentoring.mentor_router, prefix="/api")
app.include_router(recruiters.staff_router, prefix="/api")
app.include_router(recruiters.recruiter_router, prefix="/api")
app.include_router(achievements.staff_router, prefix="/api")
app.include_router(achievements.portal_router, prefix="/api")
app.include_router(competencies.router, prefix="/api")
app.include_router(curriculum.router, prefix="/api")
app.include_router(ai_usage.router, prefix="/api")
app.include_router(accounts.router, prefix="/api")
app.include_router(entitlements.portal_router, prefix="/api")
app.include_router(entitlements.admin_router, prefix="/api")
app.include_router(payments.portal_router, prefix="/api")
app.include_router(payments.webhook_router, prefix="/api")
app.include_router(talent.employer_router, prefix="/api")
app.include_router(talent.student_router, prefix="/api")
app.include_router(talent.college_router, prefix="/api")
app.include_router(talent.admin_router, prefix="/api")
app.include_router(tech_radar.router, prefix="/api")
app.include_router(tech_radar.portal_router, prefix="/api")
app.include_router(tech_radar.feed_router, prefix="/api")
app.include_router(tech_radar.cron_router, prefix="/api")
app.include_router(company_directory.portal_router, prefix="/api")
app.include_router(company_directory.admin_router, prefix="/api")
app.include_router(resume_builder.router, prefix="/api")
app.include_router(competitions.portal_router, prefix="/api")
app.include_router(competitions.router, prefix="/api")
app.include_router(competitions.cron_router, prefix="/api")
app.include_router(exam_pathways.portal_router, prefix="/api")
app.include_router(exam_pathways.admin_router, prefix="/api")
app.include_router(roadmap.portal_router, prefix="/api")
app.include_router(roadmap.router, prefix="/api")
app.include_router(github.portal_router, prefix="/api")
app.include_router(hiring_patterns.portal_router, prefix="/api")
app.include_router(learning.portal_router, prefix="/api")
app.include_router(learning.admin_router, prefix="/api")
app.include_router(coding.portal_router, prefix="/api")
app.include_router(project_ideas.portal_router, prefix="/api")

# Serve uploaded files (student resumes) read-only. Under /api so the dev proxy
# forwards it and it stays same-origin in production.
os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
app.mount("/api/uploads", StaticFiles(directory=settings.UPLOAD_DIR), name="uploads")


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "MyJobCoach"}


# Serve the built React SPA in production. The Docker build compiles the frontend
# and copies it to ./static; when that directory is present we serve its hashed
# assets and fall back to index.html for every non-API route so client-side
# routing (deep links, page refresh) works. In local dev the directory is absent
# and Vite serves the frontend via its own proxy, so this block is a no-op.
_STATIC_DIR = "static"
if os.path.isdir(_STATIC_DIR):
    app.mount(
        "/assets",
        StaticFiles(directory=os.path.join(_STATIC_DIR, "assets")),
        name="assets",
    )

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        # Never let the SPA fallback mask the API: an unmatched /api path here
        # means a genuine 404, not an index.html page.
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404)
        # Serve a real static file when one matches (e.g. favicon); otherwise
        # return index.html and let React Router handle the route.
        candidate = os.path.join(_STATIC_DIR, full_path)
        if full_path and os.path.isfile(candidate):
            return FileResponse(candidate)
        return FileResponse(os.path.join(_STATIC_DIR, "index.html"))
