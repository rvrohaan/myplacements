"""A student's GitHub.

Public data only, through a stand-in for GitHub's API. A link starts
unverified and is proven by a code in the GitHub bio; a repository becomes an
ordinary project achievement once, and only its owner reaches any of it.
"""

import pytest

from app.models.achievement import Achievement
from app.models.github import GitHubAccount
from app.services import github

URL = "/api/portal/me/github"

USER = {"login": "Asha-Dev", "id": 77, "type": "User", "name": "Asha", "bio": "I build things",
        "avatar_url": "https://avatars.example/77", "public_repos": 2, "followers": 5}
REPOS = [
    {"id": 1, "name": "campus-bus-tracker", "description": "Live bus times", "html_url": "https://github.com/Asha-Dev/campus-bus-tracker",
     "language": "Python", "topics": ["fastapi", "maps"], "stargazers_count": 4, "forks_count": 1, "fork": False,
     "archived": False, "private": False, "created_at": "2025-08-01T10:00:00Z", "pushed_at": "2026-10-01T10:00:00Z"},
    {"id": 2, "name": "dotfiles", "description": None, "html_url": "https://github.com/Asha-Dev/dotfiles",
     "language": "Shell", "topics": [], "stargazers_count": 0, "forks_count": 0, "fork": True,
     "archived": False, "private": False, "created_at": "2024-01-01T10:00:00Z", "pushed_at": "2024-02-01T10:00:00Z"},
]


@pytest.fixture
def fake_github(monkeypatch):
    state = {"user": dict(USER), "calls": []}

    def get(path, params=None):
        state["calls"].append(path)
        if path.startswith("/users/") and path.endswith("/repos"):
            return REPOS
        if path.lower() == "/users/asha-dev":
            return state["user"]
        raise github.GitHubError("There's no GitHub account with that username.", 404)

    monkeypatch.setattr(github, "_get", get)
    return state


@pytest.mark.parametrize("text,login", [
    ("Asha-Dev", "Asha-Dev"), ("@Asha-Dev", "Asha-Dev"), ("https://github.com/Asha-Dev", "Asha-Dev"),
    ("github.com/Asha-Dev/campus-bus-tracker", "Asha-Dev"),
])
def test_usernames_are_read_from_links(text, login):
    assert github.parse_username(text) == login


@pytest.mark.parametrize("text", ["", "-bad", "a" * 40, "https://github.com/orgs/x", "two words"])
def test_bad_usernames_are_refused(text):
    with pytest.raises(github.GitHubError):
        github.parse_username(text)


def test_link_sync_verify_and_import(make_client, auth, db, rit, fake_github):
    c, h = make_client("rit"), auth(rit.student.user)
    assert c.get(URL, headers=h).json() == {"linked": False}
    r = c.post(URL, headers=h, json={"username": "https://github.com/asha-dev"})
    assert r.status_code == 200
    got = r.json()
    assert got["username"] == "Asha-Dev" and got["verified"] is False and got["verify_code"].startswith("mp-")
    assert [x["name"] for x in got["repos"]] == ["campus-bus-tracker", "dotfiles"]
    assert got["languages"] == [{"language": "Python", "repos": 1}]  # the fork doesn't count
    db.refresh(rit.student)
    assert rit.student.github_url == "https://github.com/Asha-Dev"

    # Too soon to sync again.
    assert c.post(f"{URL}/sync", headers=h).status_code == 429

    # Not verified until the code is in the bio.
    assert c.post(f"{URL}/verify", headers=h).status_code == 409
    fake_github["user"]["bio"] = f"I build things {got['verify_code']}"
    v = c.post(f"{URL}/verify", headers=h).json()
    assert v["verified"] is True and v["verify_code"] is None

    repo_id = got["repos"][0]["id"]
    made = c.post(f"{URL}/repos/{repo_id}/project", headers=h)
    assert made.status_code == 201
    a = db.get(Achievement, made.json()["achievement_id"])
    assert a.kind == "project" and a.title == "Campus bus tracker" and a.url.endswith("campus-bus-tracker")
    assert a.skills == ["Python", "fastapi", "maps"] and a.status == "unreviewed"
    assert made.json()["repos"][0]["project_id"] == a.id
    assert c.post(f"{URL}/repos/{repo_id}/project", headers=h).status_code == 409


def test_an_unknown_user_or_an_organisation_is_refused(make_client, auth, rit, fake_github):
    c, h = make_client("rit"), auth(rit.student.user)
    assert c.post(URL, headers=h, json={"username": "nobody-here"}).status_code == 404
    fake_github["user"]["type"] = "Organization"
    assert c.post(URL, headers=h, json={"username": "Asha-Dev"}).status_code == 422
    assert c.get(URL, headers=h).json() == {"linked": False}


def test_only_the_owner_reaches_their_repositories(make_client, auth, db, rit, bmsce, fake_github):
    c, h = make_client("rit"), auth(rit.student.user)
    repo_id = c.post(URL, headers=h, json={"username": "Asha-Dev"}).json()["repos"][0]["id"]
    other, oh = make_client("bmsce"), auth(bmsce.student.user)
    assert other.post(f"{URL}/repos/{repo_id}/project", headers=oh).status_code == 404
    assert other.get(URL, headers=oh).json() == {"linked": False}
    assert c.post(URL, headers=auth(rit.officer_user), json={"username": "Asha-Dev"}).status_code in (401, 403)


def test_unlinking_keeps_the_projects(make_client, auth, db, rit, fake_github):
    c, h = make_client("rit"), auth(rit.student.user)
    repo_id = c.post(URL, headers=h, json={"username": "Asha-Dev"}).json()["repos"][0]["id"]
    c.post(f"{URL}/repos/{repo_id}/project", headers=h)
    assert c.delete(URL, headers=h).json() == {"linked": False}
    assert db.query(GitHubAccount).count() == 0
    db.refresh(rit.student)
    assert rit.student.github_url is None
    assert db.query(Achievement).filter_by(student_id=rit.student.id, kind="project").count() == 1
