"""Auth + RBAC tests (P1 #5): login, /auth/me, 401 without token, 403 on wrong
role, bad password, and auto-identity of auditor/reviewer fields.
"""

from app.models import Engagement, ExceptionModel, Finding
from tests.conftest import auth_headers, login_token, make_user


def test_login_returns_token_and_user(client, db):
    user, pw = make_user(db, email="aud@itgc.local", full_name="Audrey Audit", role="auditor")
    resp = client.post("/auth/login", json={"email": user.email, "password": pw})
    assert resp.status_code == 200
    body = resp.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["user"]["email"] == user.email
    assert body["user"]["role"] == "auditor"
    assert body["user"]["full_name"] == "Audrey Audit"


def test_me_round_trips(client, db):
    user, pw = make_user(db, email="rev@itgc.local", full_name="Rory Review", role="reviewer")
    token = login_token(client, user.email, pw)
    resp = client.get("/auth/me", headers=auth_headers(token))
    assert resp.status_code == 200
    assert resp.json()["email"] == user.email
    assert resp.json()["role"] == "reviewer"


def test_protected_endpoint_401_without_token(client, db):
    # No Authorization header → 401.
    resp = client.get("/engagements")
    assert resp.status_code == 401


def test_bad_password_401(client, db):
    user, _ = make_user(db, email="aud2@itgc.local", full_name="A2", role="auditor")
    resp = client.post("/auth/login", json={"email": user.email, "password": "wrong-password-99"})
    assert resp.status_code == 401


def test_unknown_email_same_401_message(client, db):
    # Non-enumerable: unknown user returns the same detail as a bad password.
    resp = client.post(
        "/auth/login", json={"email": "nobody@itgc.local", "password": "anything-12345"}
    )
    assert resp.status_code == 401
    assert resp.json()["detail"] == "Invalid email or password."


def test_admin_only_purge_403_for_auditor(client, db):
    auditor, apw = make_user(db, email="a@itgc.local", full_name="A", role="auditor")
    a_token = login_token(client, auditor.email, apw)

    # Auditor creates an engagement (allowed), then tries to purge it (403).
    eng = client.post(
        "/engagements",
        json={"client_label": "Co", "period": "2026H1"},
        headers=auth_headers(a_token),
    )
    eng_id = eng.json()["id"]
    resp = client.request(
        "DELETE", f"/engagements/{eng_id}", json={"confirm": True}, headers=auth_headers(a_token)
    )
    assert resp.status_code == 403


def test_invalid_token_401(client, db):
    resp = client.get("/engagements", headers=auth_headers("not.a.real.jwt"))
    assert resp.status_code == 401


def test_auto_identity_finding_auditor_defaults_to_user(client, db):
    """When the client omits `auditor` on a finding update, it defaults to the
    authenticated user's full_name (P1 #5 — real identity replaces free-text)."""
    auditor, apw = make_user(db, email="a3@itgc.local", full_name="Auto Auditor", role="auditor")
    token = login_token(client, auditor.email, apw)

    # Create engagement + an exception + a draft finding directly in the DB.
    eng = Engagement(client_label="Co", period="2026H1", auditor="old-free-text")
    db.add(eng)
    db.commit()
    exc = ExceptionModel(
        engagement_id=eng.id,
        control_id="1.2",
        rule_id="test_1_2.active_account",
        exception_type="active_account",
        severity="High",
        status="open",
        evidence_rows={},
        evidence_refs=[],
        summary={},
    )
    db.add(exc)
    db.commit()
    finding = Finding(exception_id=exc.id, observation="o", source="LLM", status="draft")
    db.add(finding)
    db.commit()
    db.refresh(finding)

    # Update WITHOUT passing `auditor` → should default to the signed-in user.
    resp = client.put(
        f"/findings/{finding.id}",
        json={"observation": "updated obs", "status": "accepted"},
        headers=auth_headers(token),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["auditor"] == "Auto Auditor"
