from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_token
from app.core.tenant import get_optional_college
from app.models.college import College
from app.models.user import User, UserRole

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


def get_current_user(
    request: Request,
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
    college: College | None = Depends(get_optional_college),
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_token(token)
        user_id: str = payload.get("sub")
        if user_id is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    user = db.query(User).filter(User.id == int(user_id)).first()
    if user is None or not user.is_active:
        raise credentials_exception

    # Enforce the tenant boundary: a token is only valid on its own college's
    # subdomain. SUPER_ADMIN is the platform owner and crosses tenants freely.
    if user.role != UserRole.SUPER_ADMIN and college is not None and user.college_id != college.id:
        raise credentials_exception
    # The student portal (students.myplacements.in) is for students who belong to
    # no college - and only for them, so a college account's token is no good
    # there, just as it is no good on another college's host.
    from app.core.tenant import is_recruiter_host, is_student_host

    if is_student_host(request) and not (user.role == UserRole.STUDENT and user.college_id is None):
        raise credentials_exception
    # Likewise the recruiter portal: employers there, and only there.
    if is_recruiter_host(request) != (user.role == UserRole.EMPLOYER):
        raise credentials_exception
    # Attribute any AI calls this request makes (services.ai_usage).
    from app.services.ai_usage import set_actor

    set_actor(user_id=user.id, college_id=user.college_id)
    return user


def get_current_staff(current_user: User = Depends(get_current_user)) -> User:
    """A signed-in member of staff.

    Students hold real accounts on their college's subdomain, so a student token
    passes get_current_user exactly like an officer's. Authentication alone is
    therefore not a gate on the staff app: before this existed, a student could
    read /api/students (every classmate's CGPA, backlogs and risk band),
    /api/hr-contacts (the college's whole contact list) and the Excel exports of
    both.

    Attached at the router level on every staff router, so a new endpoint is
    covered by default rather than by remembering. The student portal lives
    under /api/portal and is unaffected; so are /api/auth and /api/notifications,
    which students legitimately use.
    """
    # An allowlist, not "anyone but a student": a role added later (mentors were
    # the first) must be let in deliberately, never by default.
    from app.core.roles import STAFF_ROLES

    if current_user.role not in STAFF_ROLES:
        raise HTTPException(status_code=403, detail="Staff account required")
    return current_user


def require_roles(*roles: UserRole):
    def checker(current_user: User = Depends(get_current_user)):
        if current_user.role not in roles:
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        return current_user
    return checker


def get_current_student(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Resolve the Student profile for the signed-in user. Used by the student
    portal; 403 for non-students, 404 if no profile is linked."""
    from app.models.student import Student

    if current_user.role != UserRole.STUDENT:
        raise HTTPException(status_code=403, detail="Student account required")
    student = db.query(Student).filter(Student.user_id == current_user.id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student profile not found")
    return student


def get_college_student(student=Depends(get_current_student)):
    """A student who belongs to a college. For the parts of the portal that
    only make sense with one - its drives, its mentors, its staff verifying
    your work. Independent students (students.myplacements.in) get a clear 403
    rather than a page that quietly shows nothing."""
    if student.college_id is None:
        raise HTTPException(
            status_code=403,
            detail="This comes with a college's placement portal. Your own account has everything else.",
        )
    return student
