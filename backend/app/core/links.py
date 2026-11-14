"""Absolute links into the app, for messages that leave the building.

A link in an email has to name the tenant's own host, because that is the only
host where the account can sign in (see auth.login). Anything sent to a
college-less account - a platform admin - points at the console subdomain
instead.
"""

from app.core.config import settings
from app.models.college import College


def _link_domain() -> str:
    return settings.LINK_BASE_DOMAIN.strip() or settings.BASE_DOMAIN


def student_url(path: str) -> str:
    """An absolute URL on the independent-student portal."""
    return f"{settings.LINK_SCHEME}://{settings.STUDENT_SUBDOMAIN}.{_link_domain()}{path}"


def recruiter_url(path: str) -> str:
    """An absolute URL on the open recruiter portal."""
    return f"{settings.LINK_SCHEME}://{settings.RECRUITER_SUBDOMAIN}.{_link_domain()}{path}"


def tenant_url(college: College | None, path: str) -> str:
    """An absolute URL for ``path`` on the college's own host."""
    host = (
        f"{college.code}.{_link_domain()}"
        if college
        else f"{settings.ADMIN_SUBDOMAIN}.{_link_domain()}"
    )
    return f"{settings.LINK_SCHEME}://{host}{path}"
