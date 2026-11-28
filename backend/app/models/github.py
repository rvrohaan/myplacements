"""A student's GitHub account and the public repositories read from it.

Only public data, read from GitHub's public REST API with no access to the
student's account: we never ask for a GitHub password or token. Anyone can
type anyone's username, so a link starts **unverified** and the student proves
it is theirs by putting a short code in their GitHub bio for a minute
(``verify_code``). Until then the repositories are shown to the student only,
and never on the passport.

``GitHubRepo`` rows are a cache of the last sync, replaced on each sync. A repo
the student turns into a project becomes an ordinary ``Achievement`` (kind
"project", the repo's URL), which staff verify like any other.
"""

from datetime import datetime

from sqlalchemy import JSON, Boolean, Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint

from app.core.database import Base


class GitHubAccount(Base):
    __tablename__ = "github_accounts"

    id = Column(Integer, primary_key=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, unique=True)
    #: As GitHub spells it (the API's ``login``).
    username = Column(String(39), nullable=False)
    github_id = Column(Integer, nullable=True)
    name = Column(String(200), nullable=True)
    avatar_url = Column(String(500), nullable=True)
    public_repos = Column(Integer, nullable=True)
    followers = Column(Integer, nullable=True)
    verify_code = Column(String(16), nullable=False)
    verified_at = Column(DateTime, nullable=True)
    synced_at = Column(DateTime, nullable=True)
    #: Why the last sync failed, for the student ("not found", "rate limited").
    last_error = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class GitHubRepo(Base):
    __tablename__ = "github_repos"
    __table_args__ = (UniqueConstraint("account_id", "repo_id", name="uq_github_repo"),)

    id = Column(Integer, primary_key=True)
    account_id = Column(Integer, ForeignKey("github_accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    repo_id = Column(Integer, nullable=False)
    name = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    html_url = Column(String(500), nullable=False)
    homepage = Column(String(500), nullable=True)
    language = Column(String(60), nullable=True)
    topics = Column(JSON, nullable=True)
    stars = Column(Integer, nullable=False, default=0)
    forks = Column(Integer, nullable=False, default=0)
    fork = Column(Boolean, nullable=False, default=False)
    archived = Column(Boolean, nullable=False, default=False)
    created_on = Column(DateTime, nullable=True)
    pushed_at = Column(DateTime, nullable=True)
