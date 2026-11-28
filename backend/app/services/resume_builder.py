"""The resume builder (``models.resume``).

* ``defaults`` pre-fills a first draft from what the platform already knows -
  name, email, college, programme, branch, CGPA, skills - so a first-semester
  student starts from something, not a blank page.
* ``assemble`` builds the resume to show: the student's own text plus their
  achievements, read live, minus the ones they chose to leave off. Rejected
  achievements never appear; nothing is marked verified or not - on a resume
  the claim is the student's, as it always is.
* ``render_pdf`` lays it out as a plain, single-column, text-based PDF: the
  kind an applicant-tracking system can read.
"""

from datetime import date
from typing import Optional
from xml.sax.saxutils import escape

from sqlalchemy.orm import Session

from app.models.achievement import (
    CERTIFICATION, COMPETITION, INTERNSHIP, PROJECT, PUBLICATION, REJECTED, Achievement,
)
from app.models.college import College
from app.models.resume import ResumeDraft, ResumeSnapshot
from app.models.student import Student
from app.services import achievements, skills

#: Achievement kind -> resume section title, in the default order.
ACHIEVEMENT_SECTIONS = {
    INTERNSHIP: "Experience",
    PROJECT: "Projects",
    COMPETITION: "Achievements & Competitions",
    CERTIFICATION: "Certifications",
    PUBLICATION: "Publications",
}
#: Every section key, in the default order. "extra" is the student's own.
SECTIONS = ("summary", "education", "skills", INTERNSHIP, PROJECT, COMPETITION, CERTIFICATION,
            PUBLICATION, "extra")
MAX_SNAPSHOTS = 20


def _college_name(db: Session, student: Student) -> str:
    if student.college_id is None:
        return ""
    college = db.get(College, student.college_id)
    return college.name if college else ""


def defaults(db: Session, student: Student) -> dict:
    labels = [g["label"] for g in skills.grouped(db, student.id)]
    return {
        "headline": "",
        "summary": "",
        "contact": {
            "email": student.user.email if student.user else "",
            "phone": "",
            "location": "",
            "linkedin": student.linkedin_url or "",
            "github": student.github_url or "",
            "portfolio": "",
        },
        "education": [{
            "institution": _college_name(db, student),
            "degree": student.programme or "",
            "field": student.branch or "",
            "start": "",
            "end": str(student.batch_year) if student.batch_year else "",
            "score": f"CGPA {student.cgpa:g}" if student.cgpa is not None else "",
            "details": "",
        }],
        "skills": [{"group": "Technical skills", "items": labels[:30]}] if labels else [],
        "extra": [],
        "hidden": [],
        #: Achievement id (as a string: JSON keys) -> the description to print
        #: on this resume instead of the achievement's own.
        "descriptions": {},
        #: Achievement ids in the order to print them; unlisted ones follow.
        "achievement_order": [],
        "section_order": list(SECTIONS),
    }


def load(db: Session, student: Student) -> dict:
    """The student's draft, with any key it lacks taken from the defaults."""
    row = db.query(ResumeDraft).filter(ResumeDraft.student_id == student.id).first()
    return merge(defaults(db, student), row.content if row else None)


def merge(base: dict, stored: Optional[dict]) -> dict:
    """Stored content over the defaults, with every key present and a full,
    valid section order - for the draft and for role versions alike."""
    if not stored:
        return base
    content = {**base, **stored}
    content["contact"] = {**base["contact"], **(content.get("contact") or {})}
    order = [s for s in content.get("section_order") or [] if s in SECTIONS]
    content["section_order"] = order + [s for s in SECTIONS if s not in order]
    return content


def save(db: Session, student: Student, content: dict) -> dict:
    row = db.query(ResumeDraft).filter(ResumeDraft.student_id == student.id).first()
    if row is None:
        row = ResumeDraft(student_id=student.id, content=content)
        db.add(row)
    else:
        row.content = content
    db.commit()
    return load(db, student)


def _when(d: Optional[date]) -> str:
    return d.strftime("%b %Y") if d else ""


def _dates(r: Achievement) -> str:
    start, end = _when(r.start_date), _when(r.end_date)
    if start and end and start != end:
        return f"{start} – {end}"
    if start and not end and r.kind == INTERNSHIP:
        return f"{start} – Present"
    return end or start


def achievement_rows(db: Session, student: Student) -> list[Achievement]:
    """Every achievement that may appear: the student's, minus rejected ones,
    newest first by when it happened."""
    achievements._seed_from_free_text(db, student)
    rows = [r for r in achievements.rows_for(db, student.id) if r.status != REJECTED]
    return sorted(rows, key=lambda r: (r.end_date or r.start_date or date.min, r.id), reverse=True)


def assemble(db: Session, student: Student, content: Optional[dict] = None) -> dict:
    """The resume as it reads now: one dict the page and the PDF both draw."""
    content = content or load(db, student)
    hidden = set(content.get("hidden") or [])
    overrides = content.get("descriptions") or {}
    rank = {aid: i for i, aid in enumerate(content.get("achievement_order") or [])}
    rows = sorted(achievement_rows(db, student), key=lambda r: rank.get(r.id, len(rank)))  # stable: date order otherwise
    by_kind: dict[str, list[dict]] = {k: [] for k in ACHIEVEMENT_SECTIONS}
    for r in rows:
        if r.id in hidden:
            continue
        by_kind.setdefault(r.kind, []).append({
            "id": r.id, "title": r.title, "organisation": r.organisation, "dates": _dates(r),
            "description": (overrides.get(str(r.id)) or "").strip() or r.description,
            "skills": [str(s) for s in (r.skills or [])][:8], "url": r.url,
        })
    sections = []
    for key in content["section_order"]:
        if key in ACHIEVEMENT_SECTIONS and by_kind.get(key):
            sections.append({"key": key, "title": ACHIEVEMENT_SECTIONS[key], "items": by_kind[key]})
        elif key in ("summary", "education", "skills", "extra"):
            sections.append({"key": key})
    return {
        "name": student.user.full_name if student.user else "",
        "headline": content.get("headline") or "",
        "contact": content["contact"],
        "summary": content.get("summary") or "",
        "education": [e for e in content.get("education") or [] if (e.get("institution") or e.get("degree"))],
        "skills": [g for g in content.get("skills") or [] if g.get("items")],
        "extra": [x for x in content.get("extra") or [] if x.get("title") and x.get("items")],
        "sections": sections,
    }


def editor_rows(db: Session, student: Student, content: dict) -> list[dict]:
    """Every achievement with whether it is on the resume, for the editor."""
    hidden = set(content.get("hidden") or [])
    return [{"id": r.id, "kind": r.kind, "title": r.title, "organisation": r.organisation, "dates": _dates(r),
             "status": r.status, "included": r.id not in hidden, "description": r.description}
            for r in achievement_rows(db, student)]


# --- Snapshots ----------------------------------------------------------------------


def snapshot(db: Session, student: Student, label: Optional[str] = None) -> ResumeSnapshot:
    data = assemble(db, student)
    label = (label or "").strip()[:80] or (f"Semester {student.semester}" if student.semester
                                           else date.today().strftime("%b %Y"))
    row = ResumeSnapshot(student_id=student.id, semester=student.semester, label=label, data=data)
    db.add(row)
    db.flush()
    extra = (db.query(ResumeSnapshot).filter(ResumeSnapshot.student_id == student.id)
             .order_by(ResumeSnapshot.created_at.desc(), ResumeSnapshot.id.desc()).offset(MAX_SNAPSHOTS).all())
    for old in extra:
        db.delete(old)
    db.commit()
    return row


def snapshots(db: Session, student: Student) -> list[dict]:
    rows = (db.query(ResumeSnapshot).filter(ResumeSnapshot.student_id == student.id)
            .order_by(ResumeSnapshot.created_at.desc(), ResumeSnapshot.id.desc()).all())
    return [{"id": s.id, "label": s.label, "semester": s.semester, "created_at": s.created_at.isoformat(),
             "items": sum(len(sec.get("items") or []) for sec in (s.data or {}).get("sections", []))}
            for s in rows]


def snapshot_due(db: Session, student: Student) -> bool:
    """A semester the student is in that has no snapshot yet."""
    if not student.semester:
        return False
    return not db.query(ResumeSnapshot.id).filter(
        ResumeSnapshot.student_id == student.id, ResumeSnapshot.semester == student.semester).first()


# --- PDF ------------------------------------------------------------------------------


def render_pdf(data: dict) -> bytes:
    """A4, one column, standard fonts, real text throughout."""
    from io import BytesIO

    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import HRFlowable, KeepTogether, Paragraph, SimpleDocTemplate, Spacer

    ink, muted = colors.HexColor("#111827"), colors.HexColor("#4b5563")
    name = ParagraphStyle("name", fontName="Helvetica-Bold", fontSize=18, leading=22, alignment=TA_CENTER, textColor=ink)
    headline = ParagraphStyle("headline", fontName="Helvetica", fontSize=10.5, leading=14, alignment=TA_CENTER, textColor=muted)
    contact = ParagraphStyle("contact", fontName="Helvetica", fontSize=9, leading=12, alignment=TA_CENTER, textColor=muted)
    heading = ParagraphStyle("heading", fontName="Helvetica-Bold", fontSize=10.5, leading=13, spaceBefore=8, textColor=ink)
    body = ParagraphStyle("body", fontName="Helvetica", fontSize=9.5, leading=12.5, textColor=ink)
    item = ParagraphStyle("item", parent=body, fontName="Helvetica-Bold")
    small = ParagraphStyle("small", parent=body, fontSize=8.5, leading=11, textColor=muted)
    bullet = ParagraphStyle("bullet", parent=body, leftIndent=10, bulletIndent=2)

    def t(value) -> str:
        return escape(str(value or "")).replace("\n", "<br/>")

    story = [Paragraph(t(data.get("name")), name)]
    if data.get("headline"):
        story.append(Paragraph(t(data["headline"]), headline))
    c = data.get("contact") or {}
    line = " | ".join(t(c[k]) for k in ("email", "phone", "location", "linkedin", "github", "portfolio") if c.get(k))
    if line:
        story.append(Paragraph(line, contact))
    story.append(Spacer(1, 4))

    def section(title: str, flow: list) -> None:
        if not flow:
            return
        story.append(KeepTogether([Paragraph(t(title).upper(), heading),
                                   HRFlowable(width="100%", thickness=0.6, color=muted, spaceBefore=1, spaceAfter=3),
                                   flow[0]]))
        story.extend(flow[1:])

    def two_sides(left: str, right: str) -> Paragraph:
        right_html = f'<font color="#4b5563">{t(right)}</font>' if right else ""
        return Paragraph(f"<b>{t(left)}</b>{' &nbsp;·&nbsp; ' + right_html if right_html else ''}", body)

    for sec in data.get("sections") or []:
        key = sec["key"]
        if key == "summary" and data.get("summary"):
            section("Summary", [Paragraph(t(data["summary"]), body)])
        elif key == "education":
            flow = []
            for e in data.get("education") or []:
                degree = ", ".join(x for x in (e.get("degree"), e.get("field")) if x)
                years = " – ".join(x for x in (e.get("start"), e.get("end")) if x)
                flow.append(two_sides(e.get("institution") or degree, years))
                sub = " · ".join(x for x in (degree if e.get("institution") else "", e.get("score")) if x)
                if sub:
                    flow.append(Paragraph(t(sub), body))
                if e.get("details"):
                    flow.append(Paragraph(t(e["details"]), small))
                flow.append(Spacer(1, 3))
            section("Education", flow)
        elif key == "skills":
            flow = [Paragraph(f"<b>{t(g.get('group') or 'Skills')}:</b> {t(', '.join(g['items']))}", body)
                    for g in data.get("skills") or []]
            section("Skills", flow)
        elif key == "extra":
            for x in data.get("extra") or []:
                section(x["title"], [Paragraph(t(i), bullet, bulletText="•") for i in x["items"] if str(i).strip()])
        elif sec.get("items"):
            flow = []
            for i in sec["items"]:
                title = i["title"] + (f" — {i['organisation']}" if i.get("organisation") else "")
                flow.append(two_sides(title, i.get("dates") or ""))
                if i.get("description"):
                    flow.append(Paragraph(t(i["description"]), body))
                extras = []
                if i.get("skills"):
                    extras.append("Skills: " + ", ".join(i["skills"]))
                if i.get("url"):
                    extras.append(i["url"])
                if extras:
                    flow.append(Paragraph(t(" · ".join(extras)), small))
                flow.append(Spacer(1, 3))
            section(sec["title"], flow)

    out = BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=14 * mm,
                            bottomMargin=14 * mm, title=f"{data.get('name') or 'Resume'} - Resume",
                            author=data.get("name") or "")
    doc.build(story)
    return out.getvalue()
