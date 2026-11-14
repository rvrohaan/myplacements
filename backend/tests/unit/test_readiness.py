"""Role readiness: deterministic, evidence-only, and honest about what it hasn't seen."""

from datetime import date

import pytest

from app.models.drive import DriveParticipant, DriveRoundResult, ParticipantStatus
from app.routers.coach import _streak, stage_of
from app.services import readiness
from app.services.readiness import Evidence, Requirement, catalogue_role, score_role


def _skill(name, source="student"):
    return {"skill": name, "label": name, "sources": [{"source": source}]}


@pytest.mark.parametrize("title, expected", [
    ("Software Engineer", "Software Developer"),
    ("SDE-1", "Software Developer"),
    ("Associate Data Analyst", "Data Analyst"),
    ("Power BI Developer", "Data Analyst"),
    ("MERN Full Stack Developer", "Full Stack Developer"),
    ("QA Engineer", "QA / Test Engineer"),
    ("Machine Learning Engineer", "Data Scientist"),
    ("Underwater Basket Weaver", None),
])
def test_job_titles_map_to_the_catalogue(title, expected):
    assert catalogue_role(title) == expected


@pytest.mark.parametrize("alias, skill, hit", [
    ("r", "react", False),
    ("r", "r", True),
    ("c", "c++", False),
    ("c++", "c++", True),
    ("data structures", "data structures and algorithms", True),
    ("sql", "mysql", False),
])
def test_skill_matching_is_whole_word(alias, skill, hit):
    assert readiness._skill_matches(alias, skill) is hit


def test_no_evidence_means_not_assessed_not_a_guess():
    out = score_role(Evidence(), "Software Developer", [])
    by = {c["key"]: c["score"] for c in out["components"]}
    for key in ("technical", "aptitude", "communication", "interview", "professional"):
        assert by[key] is None
    # Resume and projects are always scored: "nothing on file" is a real 0.
    assert by["resume"] == 0 and by["projects"] == 0
    assert out["score"] == 0
    assert out["coverage"] == 0.25


def test_score_is_taken_over_assessed_components_only():
    reqs = [Requirement("Python", ["python"])]
    ev = Evidence(skills=[_skill("python", "training")], has_resume=True, linkedin=True,
                  github=True, certifications="AWS", projects="A\nB\nC", internships="X\nY")
    out = score_role(ev, "Dev", reqs)
    # technical 100 (25), resume 80 (10), projects 70 (15) -> (2500+800+1050)/50.
    # Free-text projects and certifications are the student's word, so they
    # count at 0.7 - see the verified-achievement tests below.
    assert out["score"] == 87
    assert out["coverage"] == 0.5
    assert out["band"] == "ready"


def _ach(kind, status="unreviewed", source="student"):
    from app.models.achievement import Achievement
    return Achievement(kind=kind, title=f"{kind} {status}", status=status, source=source)


def _component(ev, key):
    return next(c for c in score_role(ev, "Dev", [])["components"] if c["key"] == key)


def test_a_verified_project_counts_for_more_than_a_listed_one():
    from app.services.achievements import counts

    listed = [_ach("project") for _ in range(3)] + [_ach("internship") for _ in range(2)]
    checked = [_ach("project", "verified") for _ in range(3)] + [_ach("internship", "verified") for _ in range(2)]
    assert _component(Evidence(achievements=counts(listed)), "projects")["score"] == 70
    full = _component(Evidence(achievements=counts(checked)), "projects")
    assert full["score"] == 100 and "5 verified" in full["evidence"]
    # An office entry nobody has checked sits between the two, as officer skills do.
    office = counts([_ach("project", source="officer") for _ in range(3)])
    assert _component(Evidence(achievements=office), "projects")["score"] == 51


def test_rows_never_score_below_the_same_free_text():
    from app.services.achievements import counts

    text = Evidence(projects="A\nB", internships="X")
    rows = Evidence(achievements=counts([_ach("project"), _ach("project"), _ach("internship")]))
    assert _component(text, "projects")["score"] == _component(rows, "projects")["score"]


def test_pending_and_rejected_items_earn_no_more_than_their_word():
    from app.services.achievements import counts

    pending = counts([_ach("project", "pending")])
    rejected = counts([_ach("project", "rejected")])
    assert pending["weighted_projects"] == 0.7
    assert rejected["projects"] == 0 and rejected["weighted_projects"] == 0


def test_a_verified_certificate_earns_the_full_resume_points():
    from app.services.achievements import counts

    listed = _component(Evidence(achievements=counts([_ach("certification")])), "resume")["score"]
    checked = _component(Evidence(achievements=counts([_ach("certification", "verified")])), "resume")["score"]
    assert (listed, checked) == (10, 15)


def test_a_verified_skill_counts_for_more_than_a_claimed_one():
    reqs = [Requirement("Python", ["python"])]
    trained = score_role(Evidence(skills=[_skill("python", "training")]), "Dev", reqs)
    claimed = score_role(Evidence(skills=[_skill("python", "student")]), "Dev", reqs)
    tech = lambda r: next(c for c in r["components"] if c["key"] == "technical")["score"]  # noqa: E731
    assert tech(trained) == 100
    assert tech(claimed) == 70


def test_the_same_student_scores_differently_for_different_roles():
    ev = Evidence(skills=[_skill("python", "officer"), _skill("data structures", "officer"), _skill("git", "officer")])
    dev, _ = readiness.requirements_for(None, role="Software Developer")
    analyst, _ = readiness.requirements_for(None, role="Data Analyst")
    assert score_role(ev, "SD", dev)["score"] > score_role(ev, "DA", analyst)["score"]


def test_aptitude_reads_only_the_aptitude_sections_of_an_exam():
    ev = Evidence(exams=[{"score": 50, "detail": {"by_category": {
        "Quantitative Aptitude": [4, 5], "Logical Reasoning": [4, 5], "Technical": [0, 5]}}}])
    out = score_role(ev, "Dev", [])
    assert next(c for c in out["components"] if c["key"] == "aptitude")["score"] == 80


def test_communication_comes_from_evaluated_answers():
    ev = Evidence(interviews=[{"score": 60, "detail": {"scores": {"clarity": 8, "confidence": 6}}}])
    out = score_role(ev, "Dev", [])
    by = {c["key"]: c["score"] for c in out["components"]}
    assert by["communication"] == 70
    assert by["interview"] == 60


def test_explicit_target_skills_override_the_catalogue():
    reqs, source = readiness.requirements_for(None, role="Software Developer", explicit_skills=["Rust", "rust", "WASM"])
    assert [r.label for r in reqs] == ["rust", "wasm"]
    assert source == "your target role"


def test_a_job_description_adds_the_skills_it_names():
    reqs, _ = readiness.requirements_for(None, role="Graduate Trainee", job_description="Must know Docker and Kubernetes")
    labels = {r.label for r in reqs}
    assert {"docker", "kubernetes"} <= labels


def test_streak_counts_back_from_today_or_yesterday():
    today = date(2026, 10, 3)
    days = {date(2026, 10, 2), date(2026, 10, 1), date(2026, 9, 29)}
    assert _streak(days, today) == 2  # nothing yet today: not shown as broken
    assert _streak(days | {today}, today) == 3
    assert _streak(set(), today) == 0


def test_a_rejection_is_placed_at_the_furthest_stage_reached():
    p = DriveParticipant(status=ParticipantStatus.REJECTED)
    assert stage_of(p) == (0, "rejected")
    p.round_results = [DriveRoundResult(appeared=True, passed=False)]
    assert stage_of(p) == (2, "rejected")
    p.round_results = [DriveRoundResult(appeared=True, passed=True), DriveRoundResult(appeared=True, passed=False)]
    assert stage_of(p) == (3, "rejected")
    assert stage_of(DriveParticipant(status=ParticipantStatus.SELECTED)) == (4, "selected")


@pytest.mark.parametrize("text, n", [
    ("Library app\nWeather dashboard", 2),
    ("Library app; Weather dashboard; Chat bot", 3),
    ("Library app, Weather dashboard", 2),
    ("Summer intern, web team at a local startup", 1),
    ("", 0),
])
def test_counting_projects_and_internships(text, n):
    assert readiness._count_items(text) == n
