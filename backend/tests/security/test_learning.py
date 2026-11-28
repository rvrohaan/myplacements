"""The learning library: a starting catalogue the console can change, picks
for the skills a student's target roles still need, and private progress."""

from app.models.learning import LearningProgress, LearningResource
from app.models.student_skill import StudentSkill
from app.services import learning

URL = "/api/portal/learning"


def test_the_catalogue_is_added_once_and_never_overwritten(db):
    assert learning.ensure_catalogue(db) == len(learning.CATALOGUE)
    r = db.query(LearningResource).filter_by(slug="sqlbolt").one()
    r.title = "Edited"
    db.commit()
    assert learning.ensure_catalogue(db) == 0
    assert db.query(LearningResource).filter_by(slug="sqlbolt").one().title == "Edited"
    assert len({e["slug"] for e in learning.CATALOGUE}) == len(learning.CATALOGUE)
    assert all(e["url"].startswith("https://") for e in learning.CATALOGUE)


def test_recommendations_follow_the_missing_skills(make_client, auth, db, rit):
    s = rit.student
    s.career_targets = [{"role": "Software Developer", "skills": []}]
    db.add_all([StudentSkill(student_id=s.id, skill="python", label="Python", source="student"),
                StudentSkill(student_id=s.id, skill="git", label="Git", source="student")])
    db.commit()
    c, h = make_client("rit"), auth(s.user)
    got = c.get(URL, headers=h).json()
    picked = {g["skill"]: [r["slug"] for r in g["resources"]] for g in got["recommended"]}
    assert "A programming language" not in picked and "Git" not in picked     # they have these
    assert "sqlbolt" in picked["SQL / databases"] or "postgres-tutorial" in picked["SQL / databases"]
    assert picked["Data structures & algorithms"]
    assert got["total"] == len(learning.CATALOGUE)

    only_sql = c.get(URL, headers=h, params={"skill": "SQL"}).json()["items"]
    assert only_sql and all("SQL" in r["skills"] for r in only_sql)
    assert [r["slug"] for r in c.get(URL, headers=h, params={"q": "shotts"}).json()["items"]] == ["tlcl"]
    assert all(r["kind"] == "book" for r in c.get(URL, headers=h, params={"kind": "book"}).json()["items"])


def test_progress_is_the_students_own(make_client, auth, db, rit, bmsce):
    c, h = make_client("rit"), auth(rit.student.user)
    rid = c.get(URL, headers=h).json()["items"][0]["id"]
    assert c.put(f"{URL}/{rid}/state", headers=h, json={"state": "started"}).json()["state"] == "started"
    assert c.put(f"{URL}/{rid}/state", headers=h, json={"state": "done"}).status_code == 200
    mine = c.get(URL, headers=h).json()
    assert mine["mine"]["done"] == 1 and mine["items"][0]["state"] == "done"
    assert c.put(f"{URL}/{rid}/state", headers=h, json={"state": "hacked"}).status_code == 422
    other = make_client("bmsce").get(URL, headers=auth(bmsce.student.user)).json()
    assert other["mine"]["done"] == 0 and other["items"][0]["state"] is None
    c.put(f"{URL}/{rid}/state", headers=h, json={"state": None})
    assert db.query(LearningProgress).count() == 0


def test_only_the_platform_owner_curates(make_client, auth, db, rit, platform_admin):
    learning.ensure_catalogue(db)
    body = {"title": "Pandas cookbook", "url": "https://example.org/pandas", "kind": "book", "skills": ["Pandas", "pandas"]}
    assert make_client("rit").post("/api/learning-resources", headers=auth(rit.head), json=body).status_code == 403
    admin = make_client("admin")
    h = auth(platform_admin)
    made = admin.post("/api/learning-resources", headers=h, json=body)
    assert made.status_code == 201 and made.json()["skills"] == ["Pandas"] and made.json()["catalogue"] is False
    assert admin.post("/api/learning-resources", headers=h, json={**body, "url": "javascript:alert(1)"}).status_code == 422
    starter = db.query(LearningResource).filter_by(slug="sqlbolt").one()
    assert admin.delete(f"/api/learning-resources/{starter.id}", headers=h).status_code == 409
    hidden = admin.put(f"/api/learning-resources/{starter.id}", headers=h,
                       json={**learning.to_admin(starter), "status": "draft"})
    assert hidden.status_code == 200
    slugs = [r["slug"] for r in make_client("rit").get(URL, headers=auth(rit.student.user)).json()["items"]]
    assert "sqlbolt" not in slugs and "pandas-cookbook" in slugs
    assert admin.delete(f"/api/learning-resources/{made.json()['id']}", headers=h).status_code == 204
