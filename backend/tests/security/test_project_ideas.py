"""AI project ideas: Premium and Gold only, metered per kind, cleaned before
they are kept, never spent on a failed call, and the student's own."""

from datetime import date

import pytest

from app.core.config import settings
from app.models.coach import CoachUsage
from app.models.entitlement import PREMIUM, PlanGrant
from app.models.project_idea import ProjectIdea
from app.services import coach_ai, project_ideas
from app.services.coach_ai import CoachUnavailable

URL = "/api/portal/projects"

INDUSTRY = [
    {"title": "Campus canteen demand forecaster", "summary": "Predict daily demand.", "difficulty": "intermediate",
     "weeks": "6", "skills_used": ["Python", "python"], "skills_new": ["Time series"], "problem": "Food is wasted.",
     "why_it_matters": "Retail forecasting.", "steps": ["Collect", "Model", "Deploy"], "deliverables": "Repo",
     "related_to": ""},
    {"title": "", "summary": "no title: dropped"},
    {"title": "x" * 500, "difficulty": "impossible", "weeks": 999, "steps": "not a list"},
]
RESEARCH = [{"title": "Low-cost soil moisture sensing", "research_question": "Can a capacitive probe match lab readings?",
             "approach": "Calibrate against oven-dry samples.", "tools": ["Arduino"], "search_terms": ["capacitive soil sensor"],
             "outcome": "A report", "weeks": 10}]


@pytest.fixture
def premium(db, rit):
    db.add(PlanGrant(student_id=rit.student.id, plan=PREMIUM, starts_on=date(2000, 1, 1)))
    db.commit()


@pytest.fixture
def fake_ai(monkeypatch):
    calls = []
    monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "test")

    def suggest(*, kind, profile, focus, avoid):
        calls.append({"kind": kind, "profile": profile, "focus": focus, "avoid": avoid})
        return INDUSTRY if kind == "industry" else RESEARCH

    monkeypatch.setattr(coach_ai, "suggest_projects", suggest)
    return calls


def test_free_students_are_refused_before_any_ai_call(make_client, auth, rit, fake_ai):
    c, h = make_client("rit"), auth(rit.student.user)
    got = c.get(URL, headers=h).json()
    assert got["access"]["plan"] == "free" and got["access"]["industry"]["limit"] == 0
    r = c.post(f"{URL}/generate", headers=h, json={"kind": "industry"})
    assert r.status_code == 402 and "aren't included in the Free plan" in r.json()["detail"]
    assert fake_ai == []


def test_premium_gets_cleaned_ideas_and_spends_one(make_client, auth, db, rit, premium, fake_ai):
    c, h = make_client("rit"), auth(rit.student.user)
    r = c.post(f"{URL}/generate", headers=h, json={"kind": "industry", "focus": " fintech "})
    assert r.status_code == 201
    ideas = r.json()["ideas"]
    assert len(ideas) == 2                                       # the untitled one is dropped
    first = next(i for i in ideas if i["title"].startswith("Campus"))
    assert first["skills_used"] == ["Python"] and first["weeks"] == 6 and first["details"]["steps"] == ["Collect", "Model", "Deploy"]
    long = next(i for i in ideas if i["title"].startswith("x"))
    assert len(long["title"]) == 200 and long["difficulty"] is None and long["weeks"] == 52 and long["details"]["steps"] == []
    assert fake_ai[0]["focus"] == "fintech" and "target_roles" in fake_ai[0]["profile"]
    assert "what_their_target_employers_published" in fake_ai[0]["profile"]
    assert r.json()["access"]["industry"] == {"limit": 5, "used": 1}

    research = c.post(f"{URL}/generate", headers=h, json={"kind": "research"}).json()
    item = next(i for i in research["ideas"] if i["kind"] == "research")
    assert item["details"]["search_terms"] == ["capacitive soil sensor"]
    assert "what_their_target_employers_published" not in fake_ai[1]["profile"]
    assert "Campus canteen demand forecaster" in fake_ai[1]["avoid"]          # no repeats
    assert research["access"]["research"] == {"limit": 3, "used": 1}


def test_the_allowance_runs_out(make_client, auth, db, rit, premium, fake_ai):
    c, h = make_client("rit"), auth(rit.student.user)
    for _ in range(3):
        assert c.post(f"{URL}/generate", headers=h, json={"kind": "research"}).status_code == 201
    r = c.post(f"{URL}/generate", headers=h, json={"kind": "research"})
    assert r.status_code == 402 and "Gold includes 10 a month" in r.json()["detail"]


def test_a_failed_call_spends_nothing(make_client, auth, db, rit, premium, monkeypatch):
    monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "test")

    def broken(**kw):
        raise CoachUnavailable("The AI coach could not be reached. Please try again.")

    monkeypatch.setattr(coach_ai, "suggest_projects", broken)
    r = make_client("rit").post(f"{URL}/generate", headers=auth(rit.student.user), json={"kind": "industry"})
    assert r.status_code == 503
    assert db.query(CoachUsage).filter_by(student_id=rit.student.id).count() == 0
    assert db.query(ProjectIdea).count() == 0


def test_ideas_are_the_students_own(make_client, auth, db, rit, bmsce, premium, fake_ai):
    c, h = make_client("rit"), auth(rit.student.user)
    iid = c.post(f"{URL}/generate", headers=h, json={"kind": "industry"}).json()["ideas"][0]["id"]
    assert c.put(f"{URL}/{iid}", headers=h, json={"status": "started"}).json()["status"] == "started"
    assert c.put(f"{URL}/{iid}", headers=h, json={"status": "famous"}).status_code == 422
    other, oh = make_client("bmsce"), auth(bmsce.student.user)
    assert other.put(f"{URL}/{iid}", headers=oh, json={"status": "done"}).status_code == 404
    assert other.delete(f"{URL}/{iid}", headers=oh).status_code == 404
    assert other.get(URL, headers=oh).json()["ideas"] == []
    assert c.delete(f"{URL}/{iid}", headers=h).status_code == 204


def test_the_site_link_shows_only_once_set(make_client, auth, rit, monkeypatch):
    c, h = make_client("rit"), auth(rit.student.user)
    assert c.get(URL, headers=h).json()["site_url"] is None
    monkeypatch.setattr(settings, "PROJECTS_SITE_URL", "https://projects.example.org")
    assert c.get(URL, headers=h).json()["site_url"] == "https://projects.example.org"


def test_clean_keeps_only_known_fields():
    out = project_ideas.clean("research", {"title": "T", "evil": "x", "search_terms": ["a", "A", "b"]})
    assert set(out) == {"kind", "title", "summary", "details", "skills_used", "skills_new", "difficulty", "weeks"}
    assert out["details"]["search_terms"] == ["a", "b"]
