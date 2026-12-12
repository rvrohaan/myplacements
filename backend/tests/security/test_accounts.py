"""The console's account count and export: right numbers, owner only."""

import csv
import io
from datetime import datetime

from app.models.user import User, UserRole
from tests import factories


def test_summary_counts_accounts_and_self_signups(make_client, auth, db, rit, bmsce, platform_admin):
    factories.make_user(db, college=None, role=UserRole.STUDENT, full_name="Indie Confirmed",
                        email_verified_at=datetime.utcnow())
    factories.make_user(db, college=None, role=UserRole.EMPLOYER, full_name="HR Pending", is_active=False)

    out = make_client("admin").get("/api/accounts/summary", headers=auth(platform_admin)).json()
    assert out["total"] == db.query(User).count()
    assert out["self_signups"] == 2 and out["self_signups_pending"] == 1
    assert out["new_this_month"] == out["total"]  # everything was made just now
    assert out["colleges"] == 2
    names = {c["name"] for c in out["by_college"]}
    assert {rit.college.name, bmsce.college.name, "No college (self sign-up)"} <= names
    assert len(out["by_month"]) == 12 and out["by_month"][-1]["count"] == out["total"]


def test_export_lists_every_account_without_secrets(make_client, auth, db, rit, platform_admin):
    factories.make_user(db, college=None, role=UserRole.STUDENT, full_name="=HYPERLINK(1)")
    r = make_client("admin").get("/api/accounts/export.csv", headers=auth(platform_admin))
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    rows = list(csv.reader(io.StringIO(r.text.lstrip("﻿"))))
    assert rows[0][0] == "Name" and not any("password" in h.lower() for h in rows[0])
    assert len(rows) - 1 == db.query(User).count()
    assert ["'=HYPERLINK(1)"] == [row[0] for row in rows[1:] if row[0].startswith("'=")]

    only_rit = make_client("admin").get("/api/accounts/export.csv", headers=auth(platform_admin),
                                        params={"college_id": rit.college.id})
    body = list(csv.reader(io.StringIO(only_rit.text.lstrip("﻿"))))[1:]
    assert body and all(row[3] == rit.college.name for row in body)


def test_only_the_platform_owner_sees_accounts(make_client, auth, rit):
    for user in (rit.head, rit.principal, rit.student.user):
        for path in ("/api/accounts/summary", "/api/accounts/export.csv"):
            assert make_client("rit").get(path, headers=auth(user)).status_code == 403
