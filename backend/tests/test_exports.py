"""FR-5.3 export tests — findings.json / findings.csv / exceptions.csv return the
right content-type, Content-Disposition, and rows.
"""

from app.models import Engagement, ExceptionModel, Finding
from tests.conftest import auth_headers, login_token, make_user


def _seed_engagement_with_data(db):
    eng = Engagement(client_label="Export Co", period="2026H1", auditor="A")
    db.add(eng)
    db.commit()
    exc = ExceptionModel(
        engagement_id=eng.id,
        control_id="1.2",
        rule_id="test_1_2.active_account",
        exception_type="active_account",
        severity="High",
        status="open",
        evidence_rows={"account": "jdoe"},
        evidence_refs=[{"extract_id": "x", "row_index": 3}],
        summary={"account_name": "jdoe"},
    )
    db.add(exc)
    db.commit()
    finding = Finding(
        exception_id=exc.id,
        observation="Active account observed",
        risk="Risk text",
        root_cause="Root cause text",
        recommendation="Fix it",
        source="manual",
        status="accepted",
        auditor="A",
    )
    db.add(finding)
    db.commit()
    return eng, exc, finding


def test_findings_json(client, db):
    user, pw = make_user(db, email="a@itgc.local", full_name="A", role="auditor")
    token = login_token(client, user.email, pw)
    eng, _, finding = _seed_engagement_with_data(db)

    resp = client.get(f"/engagements/{eng.id}/findings.json", headers=auth_headers(token))
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("application/json")
    assert "attachment" in resp.headers["content-disposition"]
    body = resp.json()
    assert body["engagement_id"] == eng.id
    assert body["rule_pack_version"]
    assert len(body["findings"]) == 1
    assert body["findings"][0]["id"] == finding.id
    assert body["findings"][0]["observation"] == "Active account observed"


def test_findings_csv(client, db):
    user, pw = make_user(db, email="a@itgc.local", full_name="A", role="auditor")
    token = login_token(client, user.email, pw)
    eng, _, _ = _seed_engagement_with_data(db)

    resp = client.get(f"/engagements/{eng.id}/findings.csv", headers=auth_headers(token))
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/csv")
    assert "attachment" in resp.headers["content-disposition"]
    text = resp.text
    assert "finding_id,exception_id,status" in text  # header row
    assert "Active account observed" in text
    assert "accepted" in text


def test_exceptions_csv(client, db):
    user, pw = make_user(db, email="a@itgc.local", full_name="A", role="auditor")
    token = login_token(client, user.email, pw)
    eng, _, _ = _seed_engagement_with_data(db)

    resp = client.get(f"/engagements/{eng.id}/exceptions.csv", headers=auth_headers(token))
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/csv")
    assert "attachment" in resp.headers["content-disposition"]
    text = resp.text
    assert "exception_id,control_id,rule_id" in text
    assert "test_1_2.active_account" in text
    assert "High" in text


def test_exports_require_auth(client, db):
    eng = Engagement(client_label="X", period="2026H1")
    db.add(eng)
    db.commit()
    resp = client.get(f"/engagements/{eng.id}/findings.json")
    assert resp.status_code == 401
