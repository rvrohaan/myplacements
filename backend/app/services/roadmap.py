"""The semester-wise career roadmap.

Two halves:

* **Courses.** The student's courses, semester by semester, each tagged with
  the competency areas it builds (``models.curriculum.AREAS``). They come from
  the college's curriculum for the student's programme and branch when the
  college has entered one; otherwise from a *typical* curriculum for the
  programme (``TEMPLATES``), always labelled as typical, since no college's
  real course list is being claimed.
* **Milestones.** What to do outside class at each stage - a goal, a resume, a
  project, a competition, an internship, aptitude practice, interviews - each
  ticked off from what the student has actually done on the platform.

``classify`` suggests the areas for a course name with plain keyword rules;
staff correct them where they're wrong. No AI is involved, so it costs nothing.
"""

from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.achievement import CERTIFICATION, COMPETITION, INTERNSHIP, PROJECT, REJECTED, Achievement
from app.models.coach import EXAM, INTERVIEW, PracticeAttempt
from app.models.company_directory import DirectoryUnlock
from app.models.competition import CompetitionInterest
from app.models.curriculum import AREAS, CurriculumCourse, StudentCourse
from app.models.drive import DriveParticipant
from app.models.exam_pathway import ExamFollow
from app.models.resume import ResumeDraft
from app.models.student import Student
from app.services import readiness, skills

AREA_LABEL = {
    "problem_solving": "Problem solving",
    "critical_thinking": "Critical thinking",
    "creativity": "Creativity",
    "theory": "Theory",
    "programming": "Programming",
    "lab": "Labs & hands-on",
}

#: Keyword -> areas. Matched on the lower-cased course name; a course can build
#: several areas. Anything that matches nothing is a theory course.
_RULES: list[tuple[tuple[str, ...], tuple[str, ...]]] = [
    (("lab", "laboratory", "practical", "workshop"), ("lab",)),
    (("programming", "python", "java", "data structures", "object-oriented", "object oriented", "oop",
      "web technolog", "compiler", "software", "database", "dbms", "machine learning", "cloud", "analytics",
      "spreadsheet", "computer applications"), ("programming",)),
    (("mathematic", "calculus", "statistic", "probability", "discrete", "algorithm", "data structures",
      "problem solving", "accounting", "taxes", "income tax", "gst", "logic", "theory of computation", "quantitative",
      "operations", "finance", "financial", "machine learning", "analytics", "compiler", "project"),
     ("problem_solving",)),
    (("ethic", "values", "communication", "english", "language", "economic", "research", "seminar", "law",
      "strategic", "management", "organisational", "organizational", "behaviour", "behavior", "audit",
      "governance", "environment", "human resource", "case"), ("critical_thinking",)),
    (("design", "innovation", "entrepreneur", "project", "capstone", "graphics", "marketing", "creative",
      "internship"), ("creativity",)),
    (("physics", "chemistry", "electronics", "electrical", "organization", "organisation", "architecture",
      "operating system", "network", "theory", "fundamentals", "economic", "law", "environment", "security",
      "banking", "markets", "artificial intelligence"), ("theory",)),
]


def classify(name: str) -> list[str]:
    text = f" {name.lower()} "
    found: list[str] = []
    for words, areas in _RULES:
        if any(w in text for w in words):
            for a in areas:
                if a not in found:
                    found.append(a)
    # Nothing matched: a lecture course in its subject.
    return [a for a in AREAS if a in found] or ["theory"]


# --- Typical curricula ------------------------------------------------------------------

_ENGG_YEAR_ONE = {
    1: ["Mathematics I (Calculus and Linear Algebra)", "Engineering Physics", "Basic Electrical Engineering",
        "Programming for Problem Solving", "Engineering Graphics and Design", "Physics Lab", "Programming Lab",
        "Workshop Practice"],
    2: ["Mathematics II (Probability and Statistics)", "Engineering Chemistry", "English Communication",
        "Basic Electronics", "Chemistry Lab", "Language Lab", "Design Thinking and Innovation"],
}

TEMPLATES: dict[str, dict] = {
    "btech_cse": {"label": "B.Tech / B.E. in Computer Science (typical)", "semesters": 8, "courses": {
        **_ENGG_YEAR_ONE,
        3: ["Discrete Mathematics", "Data Structures", "Digital Logic Design", "Object-Oriented Programming",
            "Data Structures Lab", "Object-Oriented Programming Lab", "Environmental Science"],
        4: ["Design and Analysis of Algorithms", "Computer Organization and Architecture", "Operating Systems",
            "Database Management Systems", "Theory of Computation", "DBMS Lab", "Operating Systems Lab"],
        5: ["Computer Networks", "Software Engineering", "Compiler Design", "Professional Elective I",
            "Computer Networks Lab", "Mini Project", "Economics for Engineers"],
        6: ["Web Technologies", "Artificial Intelligence", "Cloud Computing", "Professional Elective II",
            "Web Technologies Lab", "Universal Human Values and Ethics", "Internship / Seminar"],
        7: ["Machine Learning", "Information Security", "Professional Elective III", "Open Elective I",
            "Machine Learning Lab", "Project Phase I"],
        8: ["Professional Elective IV", "Open Elective II", "Project Phase II", "Research Methodology"],
    }},
    "btech_other": {"label": "B.Tech / B.E. (typical common first year and projects)", "semesters": 8, "courses": {
        **_ENGG_YEAR_ONE,
        5: ["Economics for Engineers", "Mini Project"],
        6: ["Universal Human Values and Ethics", "Internship / Seminar"],
        7: ["Project Phase I"],
        8: ["Project Phase II", "Research Methodology"],
    }},
    "mba": {"label": "MBA / PGDM (typical)", "semesters": 4, "courses": {
        1: ["Managerial Economics", "Financial Accounting", "Organisational Behaviour", "Marketing Management",
            "Business Statistics", "Business Communication", "Spreadsheet Modelling Lab"],
        2: ["Corporate Finance", "Operations Management", "Human Resource Management", "Business Research Methods",
            "Business Analytics", "Business Analytics Lab"],
        3: ["Strategic Management", "Elective I", "Elective II", "Entrepreneurship and Innovation",
            "Summer Internship Project"],
        4: ["Business Ethics and Corporate Governance", "Elective III", "Elective IV", "Capstone Project"],
    }},
    "bca": {"label": "BCA (typical)", "semesters": 6, "courses": {
        1: ["Mathematics for Computing", "Fundamentals of Computers", "Programming in C", "Communication Skills",
            "C Programming Lab"],
        2: ["Data Structures", "Digital Electronics", "Discrete Mathematics", "Data Structures Lab",
            "Environmental Studies"],
        3: ["Object-Oriented Programming with Java", "Database Management Systems", "Operating Systems", "Java Lab",
            "DBMS Lab"],
        4: ["Web Technologies", "Software Engineering", "Computer Networks", "Web Technologies Lab", "Mini Project"],
        5: ["Python Programming", "Data Analytics", "Cloud Computing", "Python Lab", "Elective I"],
        6: ["Major Project", "Internship", "Elective II"],
    }},
    "bcom": {"label": "B.Com (typical)", "semesters": 6, "courses": {
        1: ["Financial Accounting I", "Business Economics", "Business Communication",
            "Business Organisation and Management", "Computer Applications in Business Lab"],
        2: ["Financial Accounting II", "Business Mathematics and Statistics", "Corporate Law",
            "Environmental Studies", "Spreadsheet Lab"],
        3: ["Corporate Accounting", "Cost Accounting", "Income Tax", "Banking and Insurance"],
        4: ["Management Accounting", "GST and Indirect Taxes", "Financial Markets", "Entrepreneurship Development"],
        5: ["Auditing", "Financial Management", "Elective I", "Data Analysis for Business Lab"],
        6: ["Business Ethics", "Elective II", "Project / Internship"],
    }},
}

_DEFAULT_SEMESTERS = {"b.tech": 8, "btech": 8, "b.e": 8, "be": 8, "mba": 4, "pgdm": 4, "m.tech": 4, "mtech": 4,
                      "mca": 4, "bca": 6, "b.com": 6, "bcom": 6, "b.sc": 6, "bsc": 6, "bba": 6, "b.a": 6, "m.sc": 4}


def _norm(text: Optional[str]) -> str:
    return " ".join((text or "").lower().replace(".", ". ").replace("  ", " ").split()).replace(". ", ".").strip(".")


def template_key(programme: Optional[str], branch: Optional[str]) -> Optional[str]:
    p, b = _norm(programme), (branch or "").lower()
    computing = any(w in f" {b} " for w in ("computer", "cse", " it ", "information technology", "data science",
                                             "artificial intelligence", "software"))
    if p in ("b.tech", "btech", "b.e", "be") or "engineering" in p:
        return "btech_cse" if computing else "btech_other"
    if p in ("mba", "pgdm") or "business administration" in p:
        return "mba"
    if p == "bca":
        return "bca"
    if p in ("b.com", "bcom"):
        return "bcom"
    return None


def semesters_for(programme: Optional[str], courses: dict[int, list]) -> int:
    known = _DEFAULT_SEMESTERS.get(_norm(programme))
    return max([known or 0, *courses.keys()] or [0]) or (known or 0)


# --- Courses for a student ---------------------------------------------------------------


def college_courses(db: Session, college_id: int, programme: str, branch: Optional[str]) -> list[CurriculumCourse]:
    """The college's courses for this programme: the branch's own and those
    common to every branch."""
    p = _norm(programme)
    b = (branch or "").strip().lower()
    rows = db.query(CurriculumCourse).filter(CurriculumCourse.college_id == college_id).all()
    return [r for r in rows if _norm(r.programme) == p and (not r.branch or r.branch.strip().lower() == b)]


MAX_OWN_COURSES = 150


def _item(row, mine: bool) -> dict:
    return {"id": row.id if mine else None, "mine": mine, "code": row.code, "name": row.name,
            "credits": row.credits, "areas": row.areas or classify(row.name)}


def own_courses(db: Session, student: Student) -> list[StudentCourse]:
    return (db.query(StudentCourse).filter(StudentCourse.student_id == student.id)
            .order_by(StudentCourse.semester, StudentCourse.id).all())


def courses_for(db: Session, student: Student) -> tuple[dict[int, list[dict]], Optional[str], Optional[str]]:
    """``(courses by semester, source, label)``.

    The college's curriculum, when it has one for the student's programme, is
    the base ("college"), with anything the student added merged in. Without
    one, the student's own courses are the curriculum ("student"); without
    those, a typical one ("template"), labelled as typical.
    """
    own = own_courses(db, student)
    out: dict[int, list[dict]] = {}
    if student.college_id is not None and student.programme:
        rows = college_courses(db, student.college_id, student.programme, student.branch)
        if rows:
            for r in sorted(rows, key=lambda r: (r.semester, r.code or "", r.name)):
                out.setdefault(r.semester, []).append(_item(r, False))
            for r in own:
                out.setdefault(r.semester, []).append(_item(r, True))
            return out, "college", f"{student.programme}{' — ' + student.branch if student.branch else ''}"
    if own:
        for r in own:
            out.setdefault(r.semester, []).append(_item(r, True))
        return out, "student", "Your courses"
    key = template_key(student.programme, student.branch)
    if key is None:
        return {}, None, None
    t = TEMPLATES[key]
    return ({sem: [{"id": None, "mine": False, "code": None, "name": n, "credits": None, "areas": classify(n)}
                   for n in names] for sem, names in t["courses"].items()}, "template", t["label"])


def copy_template(db: Session, student: Student) -> int:
    """Start the student's own list from the typical curriculum, to edit.
    Only into an empty list."""
    key = template_key(student.programme, student.branch)
    if key is None or own_courses(db, student):
        return 0
    n = 0
    for sem, names in TEMPLATES[key]["courses"].items():
        for name in names:
            db.add(StudentCourse(student_id=student.id, semester=sem, name=name, areas=classify(name)))
            n += 1
    db.commit()
    return n


# --- Milestones ----------------------------------------------------------------------------

STAGES = [
    ("foundation", "Foundations", "Settle in, pick a direction and start your record."),
    ("build", "Build skills", "Turn what you learn into things you can show."),
    ("prove", "Prove it", "Get real experience and start preparing for selection."),
    ("launch", "Launch", "Placements, interviews and what comes next."),
]


def stage_of(semester: int, total: int) -> str:
    share = semester / max(total, 1)
    if share <= 0.25:
        return "foundation"
    if share <= 0.5:
        return "build"
    if share <= 0.75:
        return "prove"
    return "launch"


def _facts(db: Session, student: Student) -> dict:
    rows = [r for r in db.query(Achievement).filter(Achievement.student_id == student.id) if r.status != REJECTED]
    kinds = {r.kind for r in rows}
    practice = {k for (k,) in db.query(PracticeAttempt.kind).filter(PracticeAttempt.student_id == student.id).distinct()}
    return {
        "goal": bool(readiness.targets_of(student) or (student.career_goal or "").strip()),
        "resume": bool(db.query(ResumeDraft.id).filter(ResumeDraft.student_id == student.id).first() or student.resume_url),
        "achievement": bool(rows),
        "skills": len(skills.grouped(db, student.id)) >= 3,
        "project": any(r.kind == PROJECT and r.url for r in rows),
        "competition": COMPETITION in kinds or bool(db.query(CompetitionInterest.id).filter(
            CompetitionInterest.student_id == student.id, CompetitionInterest.status == "done").first()),
        "certification": CERTIFICATION in kinds,
        "internship": INTERNSHIP in kinds,
        "aptitude": EXAM in practice,
        "employers": any(t.get("company") or t.get("company_id") for t in readiness.targets_of(student))
                     or bool(db.query(DirectoryUnlock.id).filter(DirectoryUnlock.student_id == student.id).first()),
        "interview": INTERVIEW in practice,
        "applied": bool(db.query(DriveParticipant.id).filter(DriveParticipant.student_id == student.id).first()),
        "exams": bool(db.query(ExamFollow.id).filter(ExamFollow.student_id == student.id).first()),
        "final_resume": bool(student.resume_url),
    }


def milestones(db: Session, student: Student) -> dict[str, list[dict]]:
    f = _facts(db, student)
    apply_link = "/portal/drives" if student.college_id else "/portal/openings"
    m = {
        "foundation": [
            ("Set a career goal", "goal", "/portal/career"),
            ("Start your resume", "resume", "/portal/resume-builder"),
            ("Record your first achievement", "achievement", "/portal/achievements"),
            ("List at least three skills you can show", "skills", "/portal/skills"),
        ],
        "build": [
            ("Build a project and share its link (GitHub or similar)", "project", "/portal/achievements"),
            ("Take part in a hackathon or competition", "competition", "/portal/competitions"),
            ("Earn a certification (NPTEL, SWAYAM or similar)", "certification", "/portal/exams"),
        ],
        "prove": [
            ("Do an internship", "internship", "/portal/achievements"),
            ("Practise aptitude tests", "aptitude", "/portal/practice"),
            ("Research the employers you want", "employers", "/portal/companies"),
        ],
        "launch": [
            ("Practise mock interviews", "interview", "/portal/practice"),
            ("Apply for jobs or drives", "applied", apply_link),
            ("Decide on higher-studies exams, if any", "exams", "/portal/exams"),
            ("Set a polished resume for applications", "final_resume", "/portal/resume-builder"),
        ],
    }
    return {stage: [{"title": t, "done": f[k], "link": link} for t, k, link in items] for stage, items in m.items()}


# --- The roadmap ---------------------------------------------------------------------------

_SUGGEST = {
    "problem_solving": ("Practise aptitude and coding problems", "/portal/practice"),
    "critical_thinking": ("Try a case competition or quiz", "/portal/competitions"),
    "creativity": ("Build a project or enter a hackathon", "/portal/competitions"),
    "theory": ("Strengthen fundamentals with a free NPTEL course", "/portal/exams"),
    "programming": ("Take a programming course and build something with it", "/portal/exams"),
    "lab": ("Get hands-on: a project you build yourself counts", "/portal/achievements"),
}


def build(db: Session, student: Student) -> dict:
    courses, source, label = courses_for(db, student)
    # The programme's usual length when known; otherwise eight semesters (the
    # longest common undergraduate programme), never fewer than a course or
    # the student's own semester reaches - a student who has entered only
    # semester 1 is not in their final stage.
    current = student.semester if student.semester and 1 <= student.semester <= 12 else None
    known = _DEFAULT_SEMESTERS.get(_norm(student.programme))
    total = max(known or 8, *courses.keys(), current or 0)
    stones = milestones(db, student)

    profile = {a: 0.0 for a in AREAS}
    for sem, items in courses.items():
        if current is not None and sem > current:
            continue
        for c in items:
            weight = c["credits"] or 1.0
            for a in c["areas"]:
                profile[a] += weight
    peak = max(profile.values()) or 1.0
    ranked = sorted(AREAS, key=lambda a: profile[a])
    weakest = [a for a in ranked if profile[a] < 0.5 * peak][:2] if courses else []

    semesters = []
    for sem in range(1, total + 1):
        stage = stage_of(sem, total)
        semesters.append({
            "semester": sem,
            "stage": stage,
            "courses": courses.get(sem, []),
            "status": "current" if sem == current else ("done" if current and sem < current else "ahead"),
        })
    return {
        "programme": student.programme, "branch": student.branch, "current": current, "total": total,
        "source": source, "label": label,
        "semesters": semesters,
        "stages": [{"key": k, "title": t, "about": a, "milestones": stones[k]} for k, t, a in STAGES],
        "profile": [{"area": a, "label": AREA_LABEL[a], "score": round(profile[a], 1),
                     "share": round(profile[a] / peak, 2)} for a in AREAS],
        "profile_upto": current,
        "suggestions": [{"area": a, "label": AREA_LABEL[a], "text": _SUGGEST[a][0], "link": _SUGGEST[a][1]}
                        for a in weakest],
        "area_labels": AREA_LABEL,
        "own_count": sum(1 for items in courses.values() for c in items if c["mine"]),
        "template": ({"key": key, "label": TEMPLATES[key]["label"]}
                     if (key := template_key(student.programme, student.branch)) else None),
    }


def programmes_in(db: Session, college_id: int) -> list[dict]:
    """Programme/branch pairs the college's students are on, with how many
    courses each already has - for the staff editor's picker."""
    pairs = (db.query(Student.programme, Student.branch, func.count(Student.id))
             .filter(Student.college_id == college_id, Student.programme.isnot(None))
             .group_by(Student.programme, Student.branch).all())
    out = []
    for programme, branch, n in pairs:
        if not (programme or "").strip():
            continue
        out.append({"programme": programme, "branch": branch or "", "students": n,
                    "courses": len(college_courses(db, college_id, programme, branch)),
                    "template": template_key(programme, branch)})
    return sorted(out, key=lambda x: (-x["students"], x["programme"], x["branch"]))
