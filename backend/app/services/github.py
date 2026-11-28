"""Reading a student's public GitHub (``models.github``).

Everything here is public data from GitHub's REST API. With no
``GITHUB_TOKEN`` configured GitHub allows 60 requests an hour per server IP,
shared by every student; a link plus a sync costs two, so a token (any
fine-grained token with no permissions at all) is worth setting in
production. Syncs are throttled per student either way.
"""

import re
import secrets
from datetime import datetime, timedelta
from typing import Optional

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.achievement import PROJECT, Achievement
from app.models.github import GitHubAccount, GitHubRepo
from app.models.student import Student
from app.services import achievements

API = "https://api.github.com"
SYNC_MINUTES = 5
MAX_REPOS = 100

_LOGIN = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$")
#: Paths on github.com that are not people.
_RESERVED = {"orgs", "settings", "about", "features", "topics", "explore", "marketplace", "login", "join",
             "pricing", "sponsors", "collections", "trending", "enterprise", "apps", "search"}


class GitHubError(Exception):
    """Something to tell the student, with the HTTP status that fits it."""

    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


def parse_username(text: str) -> str:
    """"octocat", "@octocat", "github.com/octocat" or a repo link of theirs."""
    t = (text or "").strip()
    m = re.match(r"^(?:https?://)?(?:www\.)?github\.com/([^/?#\s]+)", t, re.I)
    if m:
        t = m.group(1)
    t = t.lstrip("@").strip()
    if not _LOGIN.match(t) or t.lower() in _RESERVED:
        raise GitHubError("That doesn't look like a GitHub username. Use the name in your profile link, "
                          "github.com/<username>.")
    return t


def _get(path: str, params: Optional[dict] = None):
    """One call to GitHub's API. Tests replace this."""
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "MyPlacements",
               "X-GitHub-Api-Version": "2022-11-28"}
    if settings.GITHUB_TOKEN.strip():
        headers["Authorization"] = f"Bearer {settings.GITHUB_TOKEN.strip()}"
    try:
        r = httpx.get(f"{API}{path}", params=params, headers=headers, timeout=10)
    except httpx.HTTPError:
        raise GitHubError("GitHub didn't answer. Try again in a minute.", 503)
    if r.status_code == 404:
        raise GitHubError("There's no GitHub account with that username.", 404)
    if r.status_code in (403, 429):
        raise GitHubError("GitHub is limiting how often we can read it right now. Try again in an hour.", 503)
    if r.status_code >= 400:
        raise GitHubError("GitHub couldn't be read just now. Try again later.", 503)
    return r.json()


def _when(v: Optional[str]) -> Optional[datetime]:
    if not v:
        return None
    try:
        return datetime.fromisoformat(v.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


def account_of(db: Session, student: Student) -> Optional[GitHubAccount]:
    return db.query(GitHubAccount).filter(GitHubAccount.student_id == student.id).first()


def link(db: Session, student: Student, text: str) -> GitHubAccount:
    login = parse_username(text)
    user = _get(f"/users/{login}")
    if user.get("type") != "User":
        raise GitHubError("That's an organisation, not a person. Link your own GitHub account.")
    acct = account_of(db, student)
    if acct is None or acct.github_id != user.get("id"):
        if acct is not None:
            db.query(GitHubRepo).filter(GitHubRepo.account_id == acct.id).delete()
            db.delete(acct)
            db.flush()
        acct = GitHubAccount(student_id=student.id, verify_code=f"mp-{secrets.token_hex(3)}")
        db.add(acct)
    _profile(acct, user)
    student.github_url = f"https://github.com/{acct.username}"
    db.flush()
    sync(db, acct, force=True)
    return acct


def _profile(acct: GitHubAccount, user: dict) -> None:
    acct.username = user["login"]
    acct.github_id = user.get("id")
    acct.name = (user.get("name") or "")[:200] or None
    acct.avatar_url = user.get("avatar_url")
    acct.public_repos = user.get("public_repos")
    acct.followers = user.get("followers")


def sync(db: Session, acct: GitHubAccount, *, force: bool = False) -> None:
    if not force and acct.synced_at and acct.synced_at > datetime.utcnow() - timedelta(minutes=SYNC_MINUTES):
        raise GitHubError(f"Synced a moment ago. You can sync again in {SYNC_MINUTES} minutes.", 429)
    try:
        repos = _get(f"/users/{acct.username}/repos",
                     {"type": "owner", "sort": "pushed", "per_page": MAX_REPOS})
    except GitHubError as exc:
        acct.last_error = str(exc)
        db.commit()
        raise
    db.query(GitHubRepo).filter(GitHubRepo.account_id == acct.id).delete()
    for r in repos[:MAX_REPOS]:
        if r.get("private"):
            continue
        db.add(GitHubRepo(
            account_id=acct.id, repo_id=r["id"], name=r["name"][:200],
            description=(r.get("description") or "")[:2000] or None, html_url=r["html_url"][:500],
            homepage=(r.get("homepage") or "")[:500] or None, language=(r.get("language") or "")[:60] or None,
            topics=[t for t in (r.get("topics") or [])][:10], stars=r.get("stargazers_count") or 0,
            forks=r.get("forks_count") or 0, fork=bool(r.get("fork")), archived=bool(r.get("archived")),
            created_on=_when(r.get("created_at")), pushed_at=_when(r.get("pushed_at")),
        ))
    acct.synced_at = datetime.utcnow()
    acct.last_error = None
    db.commit()


def verify(db: Session, acct: GitHubAccount) -> bool:
    """The account is theirs if their GitHub bio shows the code right now."""
    user = _get(f"/users/{acct.username}")
    if user.get("id") != acct.github_id:
        raise GitHubError("That GitHub account has changed. Link it again.", 409)
    _profile(acct, user)
    if acct.verify_code.lower() in (user.get("bio") or "").lower():
        acct.verified_at = acct.verified_at or datetime.utcnow()
        db.commit()
        return True
    db.commit()
    return False


def unlink(db: Session, student: Student) -> None:
    acct = account_of(db, student)
    if acct is not None:
        # The profile link came from linking; one the student typed themselves stays.
        if (student.github_url or "").rstrip("/").lower() == f"https://github.com/{acct.username}".lower():
            student.github_url = None
        db.query(GitHubRepo).filter(GitHubRepo.account_id == acct.id).delete()
        db.delete(acct)
    db.commit()


def _title(name: str) -> str:
    words = re.sub(r"[-_.]+", " ", name).strip()
    return (words[:1].upper() + words[1:])[:200] if words else name[:200]


def import_repo(db: Session, student: Student, repo: GitHubRepo) -> Achievement:
    """Turn a repository into a project on the student's Achievements."""
    if db.query(Achievement.id).filter(Achievement.student_id == student.id,
                                       Achievement.url == repo.html_url).first():
        raise GitHubError("That repository is already one of your projects.", 409)
    skills = []
    for s in [repo.language, *(repo.topics or [])]:
        if s and s.lower() not in {x.lower() for x in skills}:
            skills.append(s[:60])
    row = achievements.create(db, student, {
        "kind": PROJECT, "title": _title(repo.name), "description": repo.description,
        "skills": skills[:8], "url": repo.html_url,
        "start_date": repo.created_on.date() if repo.created_on else None,
    }, submit=False)
    db.commit()
    return row


def languages(repos: list[GitHubRepo]) -> list[dict]:
    """The languages of their own (not forked) repositories, most used first."""
    counts: dict[str, int] = {}
    for r in repos:
        if r.language and not r.fork:
            counts[r.language] = counts.get(r.language, 0) + 1
    return [{"language": k, "repos": v} for k, v in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]


def to_dict(db: Session, student: Student, acct: Optional[GitHubAccount]) -> dict:
    if acct is None:
        return {"linked": False}
    repos = (db.query(GitHubRepo).filter(GitHubRepo.account_id == acct.id)
             .order_by(GitHubRepo.pushed_at.desc().nullslast(), GitHubRepo.name).all())
    projects = {url: aid for aid, url in db.query(Achievement.id, Achievement.url)
                .filter(Achievement.student_id == student.id, Achievement.url.isnot(None))}
    return {
        "linked": True, "username": acct.username, "name": acct.name, "avatar_url": acct.avatar_url,
        "profile_url": f"https://github.com/{acct.username}", "public_repos": acct.public_repos,
        "followers": acct.followers, "verified": acct.verified_at is not None,
        "verify_code": None if acct.verified_at else acct.verify_code,
        "synced_at": acct.synced_at.isoformat() if acct.synced_at else None, "last_error": acct.last_error,
        "languages": languages(repos),
        "repos": [{
            "id": r.id, "name": r.name, "description": r.description, "url": r.html_url, "homepage": r.homepage,
            "language": r.language, "topics": r.topics or [], "stars": r.stars, "forks": r.forks,
            "fork": r.fork, "archived": r.archived,
            "pushed_at": r.pushed_at.isoformat() if r.pushed_at else None,
            "project_id": projects.get(r.html_url),
        } for r in repos],
    }
