"""The learning library (``models.learning``).

``CATALOGUE`` is the starting set: well-known free resources from the people
who make the technology, universities and long-running learning sites, each
with its main page rather than a deep link that moves. ``ensure_catalogue``
adds any entry that is missing, by slug, and never changes an existing row, so
the platform owner's edits stay. A catalogue entry is hidden rather than
deleted (deleting would bring it back).

Recommendations come from the student's own target roles: the skills a role
asks for that the student doesn't have yet (``services.readiness``), matched to
resources by skill.
"""

import re
from typing import Optional

from sqlalchemy.orm import Session

from app.models.learning import LearningProgress, LearningResource
from app.models.student import Student
from app.services import readiness
from app.services.skills import normalise


def _r(slug, title, provider, url, kind, level, skills, about, hours=None, cost="free", order=100):
    return {"slug": slug, "title": title, "provider": provider, "url": url, "kind": kind, "level": level,
            "skills": skills, "about": about, "hours": hours, "cost": cost, "sort_order": order}


CATALOGUE: list[dict] = [
    _r("cs50x", "CS50x: Introduction to Computer Science", "Harvard University", "https://cs50.harvard.edu/x/",
       "course", "beginner", ["Programming", "C", "Python", "SQL", "Algorithms"],
       "Harvard's introductory computer science course, with lectures, problem sets and a final project.",
       cost="free_certificate_paid", order=10),
    _r("python-tutorial", "The Python Tutorial", "Python Software Foundation", "https://docs.python.org/3/tutorial/",
       "docs", "beginner", ["Python"], "The official tutorial: the language from the people who make it.", order=20),
    _r("freecodecamp", "freeCodeCamp curriculum", "freeCodeCamp", "https://www.freecodecamp.org/learn",
       "course", "beginner", ["HTML", "CSS", "JavaScript", "Web development", "Python", "SQL"],
       "Project-based certifications in web development, data and more, done in the browser.", order=30),
    _r("mdn-learn", "Learn web development", "MDN Web Docs", "https://developer.mozilla.org/en-US/docs/Learn_web_development",
       "docs", "beginner", ["HTML", "CSS", "JavaScript", "Web development"],
       "Mozilla's structured guide to how the web works and how to build for it.", order=40),
    _r("odin-project", "The Odin Project", "The Odin Project", "https://www.theodinproject.com/",
       "course", "beginner", ["JavaScript", "Web development", "Git", "Node.js", "React"],
       "A full-stack path built around projects you put on GitHub.", order=50),
    _r("react-learn", "Learn React", "React (Meta)", "https://react.dev/learn",
       "docs", "intermediate", ["React", "JavaScript"], "The official React guide, with exercises.", order=60),
    _r("typescript-handbook", "The TypeScript Handbook", "Microsoft", "https://www.typescriptlang.org/docs/handbook/intro.html",
       "docs", "intermediate", ["TypeScript", "JavaScript"], "The official guide to TypeScript.", order=65),
    _r("dev-java", "Learn Java", "Oracle (dev.java)", "https://dev.java/learn/",
       "docs", "beginner", ["Java"], "Oracle's official tutorials, from first program to the modern language.", order=70),
    _r("pro-git", "Pro Git", "git-scm.com", "https://git-scm.com/book/en/v2",
       "book", "beginner", ["Git"], "The whole book on Git, free to read online.", hours=15, order=80),
    _r("missing-semester", "The Missing Semester of Your CS Education", "MIT", "https://missing.csail.mit.edu/",
       "course", "beginner", ["Linux", "Shell", "Git", "Command line"],
       "The tools courses assume you know: the shell, editors, version control, debugging.", hours=12, order=85),
    _r("tlcl", "The Linux Command Line", "William Shotts", "https://linuxcommand.org/tlcl.php",
       "book", "beginner", ["Linux", "Shell"], "A complete introduction to the command line, free as a PDF.", order=90),
    _r("sqlbolt", "SQLBolt", "SQLBolt", "https://sqlbolt.com/",
       "practice", "beginner", ["SQL"], "Short interactive lessons that teach SQL by writing queries.", hours=3, order=100),
    _r("postgres-tutorial", "PostgreSQL tutorial", "PostgreSQL", "https://www.postgresql.org/docs/current/tutorial.html",
       "docs", "beginner", ["SQL", "PostgreSQL", "Databases"], "The official introduction to PostgreSQL and SQL.", order=105),
    _r("fastapi-tutorial", "FastAPI tutorial", "FastAPI", "https://fastapi.tiangolo.com/tutorial/",
       "docs", "intermediate", ["FastAPI", "Python", "REST APIs"], "Build an API step by step with the official tutorial.", order=110),
    _r("docker-learn", "Docker: get started", "Docker", "https://docs.docker.com/get-started/",
       "docs", "beginner", ["Docker", "Containers", "DevOps"], "The official introduction to containers and Docker.", order=120),
    _r("aws-skill-builder", "AWS Skill Builder", "Amazon Web Services", "https://skillbuilder.aws/",
       "course", "beginner", ["AWS", "Cloud computing"], "AWS's own training, with a large set of free courses.",
       cost="free_certificate_paid", order=130),
    _r("microsoft-learn", "Microsoft Learn training", "Microsoft", "https://learn.microsoft.com/en-us/training/",
       "course", "beginner", ["Azure", "Cloud computing", "C#", ".NET", "Power BI"],
       "Microsoft's free learning paths for Azure, .NET, data and more.", order=135),
    _r("kaggle-learn", "Kaggle Learn", "Kaggle", "https://www.kaggle.com/learn",
       "course", "beginner", ["Python", "Pandas", "Machine learning", "Data analysis", "SQL", "Data visualization"],
       "Short, hands-on courses in data science, run in free notebooks.", order=140),
    _r("pandas-start", "pandas: getting started", "pandas", "https://pandas.pydata.org/docs/getting_started/index.html",
       "docs", "beginner", ["Pandas", "Python", "Data analysis"], "The official introduction to pandas.", order=145),
    _r("google-ml-crash-course", "Machine Learning Crash Course", "Google", "https://developers.google.com/machine-learning/crash-course",
       "course", "intermediate", ["Machine learning", "Deep learning"], "Google's fast-paced introduction to machine learning.",
       hours=15, order=150),
    _r("leetcode", "LeetCode problem set", "LeetCode", "https://leetcode.com/problemset/",
       "practice", "intermediate", ["Data structures", "Algorithms", "Problem solving"],
       "The problems interviewers draw on. Most are free.", order=160),
    _r("hackerrank", "HackerRank practice", "HackerRank", "https://www.hackerrank.com/domains",
       "practice", "beginner", ["Problem solving", "Python", "Java", "SQL", "Data structures"],
       "Practice tracks by language and topic; many companies screen with it.", order=165),
    _r("gfg-dsa", "Data structures and algorithms", "GeeksforGeeks",
       "https://www.geeksforgeeks.org/dsa/dsa-tutorial-learn-data-structures-and-algorithms/",
       "docs", "beginner", ["Data structures", "Algorithms"], "Explanations and examples for every common data structure.", order=170),
    _r("exercism", "Exercism", "Exercism", "https://exercism.org/tracks",
       "practice", "beginner", ["Programming", "Python", "Java", "JavaScript", "C++", "Go"],
       "Coding exercises in over 70 languages, with free mentoring.", order=175),
    _r("indiabix-aptitude", "Aptitude questions and answers", "IndiaBIX", "https://www.indiabix.com/aptitude/questions-and-answers/",
       "practice", "beginner", ["Aptitude", "Quantitative aptitude"], "Topic-wise aptitude questions with worked answers.", order=180),
    _r("khan-math", "Khan Academy maths", "Khan Academy", "https://www.khanacademy.org/math",
       "course", "beginner", ["Mathematics", "Statistics", "Probability"], "Free maths from basics to calculus and statistics.", order=190),
    _r("nptel", "NPTEL courses", "IITs and IISc (NPTEL)", "https://nptel.ac.in/",
       "course", "any", ["Engineering", "Programming", "Data structures", "Machine learning", "Electronics", "Mechanical"],
       "Courses from IIT and IISc faculty; the certificate exam has a fee.", cost="free_certificate_paid", order=200),
    _r("swayam", "SWAYAM", "Government of India", "https://swayam.gov.in/",
       "course", "any", ["Engineering", "Management", "Commerce", "Sciences"],
       "The national platform for free online courses from Indian universities.", cost="free_certificate_paid", order=205),
    _r("mit-ocw", "MIT OpenCourseWare", "MIT", "https://ocw.mit.edu/",
       "course", "any", ["Algorithms", "Mathematics", "Electrical engineering", "Mechanical", "Computer science"],
       "Lecture notes, videos and problem sets from MIT courses.", order=210),
    _r("roadmap-sh", "roadmap.sh", "roadmap.sh", "https://roadmap.sh/",
       "docs", "any", ["Career planning", "Web development", "DevOps", "Data analysis"],
       "Step-by-step roadmaps for developer roles, with free resources for each step.", order=220),
]

STATES = ("saved", "started", "done")


def ensure_catalogue(db: Session) -> int:
    have = {s for (s,) in db.query(LearningResource.slug)}
    added = 0
    for entry in CATALOGUE:
        if entry["slug"] not in have:
            db.add(LearningResource(**entry, status="published"))
            added += 1
    if added:
        db.commit()
    return added


def is_catalogue(slug: str) -> bool:
    return any(e["slug"] == slug for e in CATALOGUE)


def _norm_skills(r: LearningResource) -> list[str]:
    return [normalise(s) for s in r.skills or [] if normalise(s)]


def to_dict(r: LearningResource, state: Optional[str] = None) -> dict:
    return {"id": r.id, "slug": r.slug, "title": r.title, "provider": r.provider, "url": r.url, "kind": r.kind,
            "level": r.level, "about": r.about, "skills": r.skills or [], "hours": r.hours, "cost": r.cost,
            "state": state}


def to_admin(r: LearningResource) -> dict:
    return {**to_dict(r), "status": r.status, "sort_order": r.sort_order, "catalogue": is_catalogue(r.slug)}


def missing_skills(db: Session, student: Student) -> list[dict]:
    """[{"label", "aliases", "role"}] for the skills the student's target roles
    ask for that they don't show yet, in role order, each label once."""
    ev = readiness.gather(db, student)
    owned = [e["skill"] for e in ev.skills]
    out, seen = [], set()
    for t in readiness.targets_of(student):
        reqs, _ = readiness.requirements_for(db, role=t["role"], college_id=student.college_id,
                                             explicit_skills=t["skills"])
        for r in reqs:
            if any(readiness._skill_matches(a, s) for a in r.aliases for s in owned):
                continue
            if r.label.lower() in seen:
                continue
            seen.add(r.label.lower())
            out.append({"label": r.label, "aliases": [normalise(a) for a in r.aliases], "role": t["role"]})
    return out


def _matches(aliases: list[str], skills: list[str]) -> bool:
    return any(readiness._skill_matches(a, s) or readiness._skill_matches(s, a) for a in aliases for s in skills)


def browse(db: Session, student: Student, *, q: Optional[str] = None, skill: Optional[str] = None,
           kind: Optional[str] = None) -> dict:
    ensure_catalogue(db)
    rows = (db.query(LearningResource).filter(LearningResource.status == "published")
            .order_by(LearningResource.sort_order, LearningResource.title).all())
    states = {rid: st for rid, st in db.query(LearningProgress.resource_id, LearningProgress.state)
              .filter(LearningProgress.student_id == student.id)}

    recommended = []
    used: set[int] = set()
    for gap in missing_skills(db, student)[:6]:
        picks = [r for r in rows if r.id not in used and _matches(gap["aliases"], _norm_skills(r))][:2]
        for r in picks:
            used.add(r.id)
        if picks:
            recommended.append({"skill": gap["label"], "role": gap["role"],
                                "resources": [to_dict(r, states.get(r.id)) for r in picks]})

    facets: dict[str, int] = {}
    for r in rows:
        for s in r.skills or []:
            facets[s] = facets.get(s, 0) + 1
    listed = rows
    if kind:
        listed = [r for r in listed if r.kind == kind]
    if skill:
        listed = [r for r in listed if normalise(skill) in _norm_skills(r)]
    if q and q.strip():
        words = [w for w in re.split(r"\s+", q.lower().strip()) if w]
        listed = [r for r in listed
                  if all(w in " ".join([r.title, r.provider or "", r.about or "", *(r.skills or [])]).lower() for w in words)]
    return {
        "recommended": recommended,
        "has_targets": bool(readiness.targets_of(student)),
        "items": [to_dict(r, states.get(r.id)) for r in listed],
        "total": len(rows),
        "skills": [{"name": k, "count": v} for k, v in sorted(facets.items(), key=lambda kv: (-kv[1], kv[0]))[:30]],
        "mine": {st: sum(1 for v in states.values() if v == st) for st in STATES},
    }


def set_state(db: Session, student: Student, resource: LearningResource, state: Optional[str]) -> None:
    row = (db.query(LearningProgress)
           .filter(LearningProgress.student_id == student.id, LearningProgress.resource_id == resource.id).first())
    if state is None:
        if row is not None:
            db.delete(row)
    elif row is None:
        db.add(LearningProgress(student_id=student.id, resource_id=resource.id, state=state))
    else:
        row.state = state
    db.commit()
