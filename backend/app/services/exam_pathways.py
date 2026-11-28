"""Competitive examination pathways (``models.exam_pathway``).

``CATALOGUE`` is the starting set, written to hold only facts that rarely
change - what an exam leads to, who it suits, its broad pattern, roughly when
it is held, and the conducting body's long-standing official site. Anything
that changes each year (dates, fees, cut-offs, GATE's organising IIT) is not
in it: that is the "current cycle", which the platform owner fills in, by hand
or from an AI check of the official pages, and which students always see with
the page it came from and the date it was checked.

``ensure_catalogue`` adds any catalogue exam that is missing, by slug. It never
touches a row that exists, so the owner's edits and hides stand.
"""

from sqlalchemy.orm import Session

from app.models.exam_pathway import ExamFollow, ExamPathway
from app.models.student import Student
from app.services.competitions import disciplines_of

_CHECK = "Dates change every year: check the official site before you plan."

CATALOGUE: list[dict] = [
    {
        "slug": "gate", "name": "GATE", "full_name": "Graduate Aptitude Test in Engineering",
        "conducting_body": "One of the IITs or IISc each year, for the Ministry of Education",
        "category": "postgraduate", "disciplines": ["engineering", "computer_science", "science"],
        "leads_to": "M.Tech / M.E. and direct Ph.D. admissions at IITs, NITs and other institutes, and recruitment "
                    "by many public sector undertakings (PSUs) that shortlist on GATE scores.",
        "who_for": "Final-year and graduated engineering, technology, architecture and science students.",
        "pattern": "A computer-based test in one or two subject papers you choose, with a common General Aptitude "
                   "section. Multiple-choice, multiple-select and numerical-answer questions.",
        "usual_timing": "Usually held in February; registration usually opens around August-September.",
        "official_url": None,
        "resources": [
            {"label": "NPTEL", "url": "https://nptel.ac.in", "note": "Free IIT/IISc lecture courses across GATE subjects."},
            {"label": "SWAYAM", "url": "https://swayam.gov.in", "note": "The government's free online course platform."},
        ],
        "sort_order": 10,
    },
    {
        "slug": "cat", "name": "CAT", "full_name": "Common Admission Test",
        "conducting_body": "The Indian Institutes of Management (IIMs), by rotation",
        "category": "postgraduate", "disciplines": ["any"],
        "leads_to": "MBA / PGP admissions at the IIMs and many other business schools that accept CAT scores.",
        "who_for": "Graduates of any discipline, and final-year students, aiming for management programmes.",
        "pattern": "A computer-based test in three sections: Verbal Ability and Reading Comprehension, Data "
                   "Interpretation and Logical Reasoning, and Quantitative Ability.",
        "usual_timing": "Usually held in late November; registration usually runs in August-September.",
        "official_url": "https://iimcat.ac.in",
        "resources": [{"label": "Official CAT website", "url": "https://iimcat.ac.in",
                       "note": "Notification, registration and the official mock test when it is released."}],
        "sort_order": 20,
    },
    {
        "slug": "gre", "name": "GRE", "full_name": "Graduate Record Examinations (General Test)",
        "conducting_body": "ETS", "category": "study_abroad", "disciplines": ["any"],
        "leads_to": "Master's and Ph.D. admissions abroad, mainly in the USA, and some business schools.",
        "who_for": "Students of any discipline planning graduate study abroad.",
        "pattern": "Verbal Reasoning, Quantitative Reasoning and Analytical Writing.",
        "usual_timing": "Offered year-round at test centres and at home; book a date that suits you.",
        "official_url": "https://www.ets.org/gre.html",
        "resources": [{"label": "Official GRE website", "url": "https://www.ets.org/gre.html",
                       "note": "Free official practice tests and test-day details."}],
        "sort_order": 30,
    },
    {
        "slug": "gmat", "name": "GMAT", "full_name": "Graduate Management Admission Test",
        "conducting_body": "GMAC", "category": "study_abroad", "disciplines": ["any"],
        "leads_to": "MBA and business master's admissions worldwide, including some Indian schools.",
        "who_for": "Graduates aiming for business school, especially abroad.",
        "pattern": "Quantitative Reasoning, Verbal Reasoning and Data Insights.",
        "usual_timing": "Offered year-round, at test centres and online.",
        "official_url": "https://www.mba.com",
        "resources": [{"label": "Official GMAT website", "url": "https://www.mba.com",
                       "note": "Registration and free official starter practice."}],
        "sort_order": 40,
    },
    {
        "slug": "ielts", "name": "IELTS", "full_name": "International English Language Testing System",
        "conducting_body": "British Council, IDP and Cambridge", "category": "study_abroad", "disciplines": ["any"],
        "leads_to": "Proof of English for study, work and migration in the UK, Australia, Canada and elsewhere.",
        "who_for": "Anyone applying to universities or jobs abroad that ask for an English test.",
        "pattern": "Listening, Reading, Writing and Speaking.",
        "usual_timing": "Many test dates every month.",
        "official_url": "https://ielts.org",
        "resources": [{"label": "Official IELTS website", "url": "https://ielts.org", "note": "Free official sample tests."}],
        "sort_order": 50,
    },
    {
        "slug": "toefl", "name": "TOEFL", "full_name": "Test of English as a Foreign Language",
        "conducting_body": "ETS", "category": "study_abroad", "disciplines": ["any"],
        "leads_to": "Proof of English for university admission, mainly in the USA and Canada.",
        "who_for": "Anyone applying to universities abroad that ask for an English test.",
        "pattern": "Reading, Listening, Speaking and Writing.",
        "usual_timing": "Many test dates through the year, at centres and at home.",
        "official_url": "https://www.ets.org/toefl.html",
        "resources": [{"label": "Official TOEFL website", "url": "https://www.ets.org/toefl.html",
                       "note": "Free official practice material."}],
        "sort_order": 60,
    },
    {
        "slug": "upsc-cse", "name": "UPSC CSE", "full_name": "Civil Services Examination",
        "conducting_body": "Union Public Service Commission", "category": "government", "disciplines": ["any"],
        "leads_to": "The IAS, IPS, IFS and other central civil services.",
        "who_for": "Graduates of any discipline (final-year students may apply), within the age limits.",
        "pattern": "Three stages: Preliminary (objective), Main (written papers including an optional subject) "
                   "and a Personality Test (interview).",
        "usual_timing": "Notified early in the year; the Preliminary is usually held in May-June.",
        "official_url": "https://upsc.gov.in",
        "resources": [
            {"label": "UPSC website", "url": "https://upsc.gov.in", "note": "Notifications, syllabus and previous question papers."},
            {"label": "NCERT textbooks", "url": "https://ncert.nic.in", "note": "Free school textbooks most aspirants start with."},
        ],
        "sort_order": 70,
    },
    {
        "slug": "upsc-ese", "name": "UPSC ESE", "full_name": "Engineering Services Examination",
        "conducting_body": "Union Public Service Commission", "category": "government",
        "disciplines": ["engineering"],
        "leads_to": "Group A engineering services in the Government of India (railways, CPWD, telecom and others).",
        "who_for": "Civil, mechanical, electrical, and electronics & telecommunication engineering graduates.",
        "pattern": "Preliminary (objective), Main (conventional papers) and a Personality Test.",
        "usual_timing": "Notified in the autumn; the Preliminary is usually held early in the following year.",
        "official_url": "https://upsc.gov.in",
        "resources": [{"label": "UPSC website", "url": "https://upsc.gov.in", "note": "Notification, syllabus and previous papers."},
                      {"label": "NPTEL", "url": "https://nptel.ac.in", "note": "Free engineering courses for the technical papers."}],
        "sort_order": 80,
    },
    {
        "slug": "ssc-cgl", "name": "SSC CGL", "full_name": "Combined Graduate Level Examination",
        "conducting_body": "Staff Selection Commission", "category": "government", "disciplines": ["any"],
        "leads_to": "Group B and C posts in central government ministries and departments.",
        "who_for": "Graduates of any discipline, within the age limits.",
        "pattern": "Computer-based tiers covering reasoning, quantitative aptitude, English and general awareness.",
        "usual_timing": "Usually once a year; check the commission's calendar.",
        "official_url": "https://ssc.gov.in",
        "resources": [{"label": "SSC website", "url": "https://ssc.gov.in", "note": "Notices, exam calendar and syllabus."}],
        "sort_order": 90,
    },
    {
        "slug": "ibps-po", "name": "IBPS PO", "full_name": "Probationary Officers / Management Trainees",
        "conducting_body": "Institute of Banking Personnel Selection", "category": "banking", "disciplines": ["any"],
        "leads_to": "Officer posts in participating public sector banks.",
        "who_for": "Graduates of any discipline, within the age limits.",
        "pattern": "Preliminary and Main exams (reasoning, quantitative aptitude, English, general and banking "
                   "awareness) followed by an interview.",
        "usual_timing": "Usually notified mid-year, with exams in the second half of the year.",
        "official_url": "https://www.ibps.in",
        "resources": [{"label": "IBPS website", "url": "https://www.ibps.in", "note": "Notifications and the tentative calendar."}],
        "sort_order": 100,
    },
    {
        "slug": "rbi-grade-b", "name": "RBI Grade B", "full_name": "Officers in Grade B",
        "conducting_body": "Reserve Bank of India", "category": "banking", "disciplines": ["any"],
        "leads_to": "Officer posts at the Reserve Bank of India.",
        "who_for": "Graduates and postgraduates meeting the marks and age criteria; some streams ask for economics or statistics.",
        "pattern": "Phase I and Phase II exams (including economic and social issues, finance and management) and an interview.",
        "usual_timing": "Usually once a year; check the RBI's recruitment notices.",
        "official_url": "https://www.rbi.org.in",
        "resources": [{"label": "RBI website", "url": "https://www.rbi.org.in", "note": "Recruitment notices are under Opportunities."}],
        "sort_order": 110,
    },
    {
        "slug": "clat", "name": "CLAT", "full_name": "Common Law Admission Test",
        "conducting_body": "Consortium of National Law Universities", "category": "law",
        "disciplines": ["law", "any"],
        "leads_to": "LL.M. admissions at national law universities (CLAT PG); also used by some PSUs for legal roles.",
        "who_for": "Law graduates for CLAT PG; school-leavers take CLAT UG for five-year law degrees.",
        "pattern": "CLAT PG tests constitutional law and other law subjects through passages.",
        "usual_timing": "Usually held in December.",
        "official_url": "https://consortiumofnlus.ac.in",
        "resources": [{"label": "Consortium of NLUs", "url": "https://consortiumofnlus.ac.in",
                       "note": "Notification, syllabus and sample papers."}],
        "sort_order": 120,
    },
    {
        "slug": "ugc-net", "name": "UGC NET", "full_name": "UGC National Eligibility Test",
        "conducting_body": "National Testing Agency, for the UGC", "category": "research",
        "disciplines": ["arts", "commerce", "management", "science", "law"],
        "leads_to": "Eligibility for Assistant Professor posts, Junior Research Fellowship (JRF) and Ph.D. admission.",
        "who_for": "Postgraduates (and final-year postgraduate students) in humanities, social sciences, commerce and related subjects.",
        "pattern": "Paper 1 on teaching and research aptitude, and Paper 2 in your subject.",
        "usual_timing": "Usually twice a year, in June and December cycles.",
        "official_url": "https://ugcnet.nta.ac.in",
        "resources": [{"label": "UGC NET (NTA)", "url": "https://ugcnet.nta.ac.in", "note": "Notices, syllabus and registration."}],
        "sort_order": 130,
    },
    {
        "slug": "csir-net", "name": "CSIR NET", "full_name": "CSIR-UGC National Eligibility Test",
        "conducting_body": "National Testing Agency, for CSIR", "category": "research", "disciplines": ["science"],
        "leads_to": "Junior Research Fellowship and lectureship eligibility in the sciences.",
        "who_for": "Postgraduates in chemical, earth, life, mathematical and physical sciences.",
        "pattern": "One paper per subject with three parts of multiple-choice questions.",
        "usual_timing": "Usually twice a year.",
        "official_url": "https://nta.ac.in",
        "resources": [{"label": "National Testing Agency", "url": "https://nta.ac.in", "note": "Notices for CSIR NET and other NTA exams."}],
        "sort_order": 140,
    },
    {
        "slug": "ca", "name": "CA", "full_name": "Chartered Accountancy (Foundation, Intermediate, Final)",
        "conducting_body": "Institute of Chartered Accountants of India", "category": "professional",
        "disciplines": ["commerce", "management"],
        "leads_to": "Qualification as a Chartered Accountant.",
        "who_for": "Commerce students and graduates; graduates can join directly at the Intermediate level if eligible.",
        "pattern": "Three levels of exams with practical training (articleship) in between.",
        "usual_timing": "Exams are held more than once a year; check the ICAI's announcements.",
        "official_url": "https://www.icai.org",
        "resources": [{"label": "ICAI website", "url": "https://www.icai.org", "note": "Registration, study material and exam notices."}],
        "sort_order": 150,
    },
    {
        "slug": "nptel-swayam", "name": "NPTEL / SWAYAM certification", "full_name": "NPTEL and SWAYAM proctored course exams",
        "conducting_body": "IITs and IISc (NPTEL); Ministry of Education (SWAYAM)", "category": "professional",
        "disciplines": ["any"],
        "leads_to": "Certificates from IIT/IISc courses that many employers and universities recognise, and credit transfer at some colleges.",
        "who_for": "Any student who wants a recognised certificate in a subject.",
        "pattern": "Weekly assignments during the course and a proctored exam at the end.",
        "usual_timing": "Courses run in January and July semesters each year.",
        "official_url": "https://nptel.ac.in",
        "resources": [{"label": "NPTEL", "url": "https://nptel.ac.in", "note": "Free courses; the certificate exam has a small fee."},
                      {"label": "SWAYAM", "url": "https://swayam.gov.in", "note": "More free courses across subjects."}],
        "sort_order": 160,
    },
]

EDITABLE = ("name", "full_name", "conducting_body", "category", "leads_to", "who_for", "disciplines", "pattern",
            "usual_timing", "official_url", "resources", "cycle_label", "cycle_dates", "cycle_registration",
            "cycle_url", "cycle_checked_on", "status", "sort_order")


def ensure_catalogue(db: Session) -> int:
    """Add any catalogue exam that is missing. Never changes an existing row."""
    have = {s for (s,) in db.query(ExamPathway.slug)}
    added = 0
    for entry in CATALOGUE:
        if entry["slug"] not in have:
            db.add(ExamPathway(**entry, status="published"))
            added += 1
    if added:
        db.commit()
    return added


def to_dict(e: ExamPathway) -> dict:
    return {
        "id": e.id, "slug": e.slug, "name": e.name, "full_name": e.full_name, "conducting_body": e.conducting_body,
        "category": e.category, "leads_to": e.leads_to, "who_for": e.who_for, "disciplines": e.disciplines or ["any"],
        "pattern": e.pattern, "usual_timing": e.usual_timing, "official_url": e.official_url,
        "resources": e.resources or [],
        "cycle": ({"label": e.cycle_label, "dates": e.cycle_dates, "registration": e.cycle_registration,
                   "url": e.cycle_url, "checked_on": e.cycle_checked_on.isoformat() if e.cycle_checked_on else None}
                  if (e.cycle_dates or e.cycle_registration or e.cycle_url) else None),
        "check_note": _CHECK,
    }


def to_admin(e: ExamPathway) -> dict:
    return {**to_dict(e), "status": e.status, "sort_order": e.sort_order,
            "cycle_label": e.cycle_label, "cycle_dates": e.cycle_dates, "cycle_registration": e.cycle_registration,
            "cycle_url": e.cycle_url, "cycle_checked_on": e.cycle_checked_on.isoformat() if e.cycle_checked_on else None}


def for_student(db: Session, student: Student) -> dict:
    ensure_catalogue(db)
    tags = disciplines_of(student)
    following = {eid for (eid,) in db.query(ExamFollow.exam_id).filter(ExamFollow.student_id == student.id)}
    rows = (db.query(ExamPathway).filter(ExamPathway.status == "published")
            .order_by(ExamPathway.sort_order, ExamPathway.name).all())
    items = []
    for e in rows:
        d = set(e.disciplines or ["any"])
        relevant = bool(d & tags) or ("any" in d) or not tags
        # An exam aimed at the student's own discipline ranks above one open to all.
        specific = bool(d & tags)
        items.append({**to_dict(e), "relevant": relevant, "specific": specific, "following": e.id in following})
    items.sort(key=lambda i: (not i["following"], not i["specific"], not i["relevant"]))
    return {"items": items, "disciplines": sorted(tags)}


def set_follow(db: Session, student: Student, exam: ExamPathway, on: bool) -> bool:
    row = (db.query(ExamFollow)
           .filter(ExamFollow.student_id == student.id, ExamFollow.exam_id == exam.id).first())
    if on and not row:
        db.add(ExamFollow(student_id=student.id, exam_id=exam.id))
    elif not on and row:
        db.delete(row)
    db.commit()
    return on


def clean_resources(raw) -> list[dict]:
    out, seen = [], set()
    for r in raw if isinstance(raw, list) else []:
        if not isinstance(r, dict):
            continue
        url = str(r.get("url") or "").strip()
        label = str(r.get("label") or "").strip()[:80]
        if not label or not url.lower().startswith(("http://", "https://")) or url in seen:
            continue
        seen.add(url)
        note = str(r.get("note") or "").strip()[:200]
        out.append({"label": label, "url": url[:500], **({"note": note} if note else {})})
    return out[:10]


def apply(e: ExamPathway, data: dict) -> None:
    for field, value in data.items():
        if field not in EDITABLE:
            continue
        if field == "resources":
            value = clean_resources(value)
        elif isinstance(value, str):
            value = value.strip() or None
        setattr(e, field, value)
