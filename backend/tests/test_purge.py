"""SEC-5 purge tests — DELETE /engagements/{id} requires admin + confirm=true,
removes the engagement's rows + on-disk extract files, and leaves a surviving
engagement.purged audit event (engagement_id=None) in the immutable ledger.
"""

from app.models import AuditEvent, Engagement, ExceptionModel, Extract
from tests.conftest import auth_headers, login_token, make_user


def _make_admin_and_token(client, db):
    admin, pw = make_user(db, email="root@itgc.local", full_name="Root Admin", role="admin")
    return admin, login_token(client, admin.email, pw)


def test_purge_requires_confirm_true(client, db):
    _, token = _make_admin_and_token(client, db)
    eng = client.post(
        "/engagements",
        json={"client_label": "Co"},
        headers=auth_headers(token),
    ).json()

    resp = client.request(
        "DELETE", f"/engagements/{eng['id']}", json={"confirm": False}, headers=auth_headers(token)
    )
    assert resp.status_code == 400
    # Engagement still exists.
    assert client.get(f"/engagements/{eng['id']}", headers=auth_headers(token)).status_code == 200


def test_purge_requires_admin(client, db):
    auditor, apw = make_user(db, email="a@itgc.local", full_name="A", role="auditor")
    a_token = login_token(client, auditor.email, apw)
    eng = client.post(
        "/engagements",
        json={"client_label": "Co"},
        headers=auth_headers(a_token),
    ).json()
    resp = client.request(
        "DELETE", f"/engagements/{eng['id']}", json={"confirm": True}, headers=auth_headers(a_token)
    )
    assert resp.status_code == 403


def test_purge_removes_rows_and_disk_files_and_records_audit(client, db, tmp_path):
    _, token = _make_admin_and_token(client, db)

    # Create the engagement via the API (records engagement.created audit).
    eng = client.post(
        "/engagements",
        json={"client_label": "Doomed Co", "period": "2026H1"},
        headers=auth_headers(token),
    ).json()
    eng_id = eng["id"]

    # Add an exception + an extract with real on-disk files under a per-extract dir.
    exc = ExceptionModel(
        engagement_id=eng_id,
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

    extract_dir = tmp_path / "ext_dir"
    extract_dir.mkdir()
    file_path = extract_dir / "users.csv"
    file_path.write_text("col\nval\n")
    ext = Extract(
        engagement_id=eng_id,
        module="access_management",
        source_system="AD",
        filename="users.csv",
        file_hash="a" * 64,
        row_count=1,
        stored_path=str(file_path),
        is_mapped=False,
    )
    db.add(ext)
    db.commit()

    assert extract_dir.is_dir()  # exists before purge

    # Purge with confirm=true.
    resp = client.request(
        "DELETE", f"/engagements/{eng_id}", json={"confirm": True}, headers=auth_headers(token)
    )
    assert resp.status_code == 204
    assert resp.content == b""

    # Engagement + its rows are gone.
    assert client.get(f"/engagements/{eng_id}", headers=auth_headers(token)).status_code == 404
    db.expire_all()
    assert db.query(Engagement).filter(Engagement.id == eng_id).count() == 0
    assert db.query(ExceptionModel).filter(ExceptionModel.engagement_id == eng_id).count() == 0
    assert db.query(Extract).filter(Extract.engagement_id == eng_id).count() == 0

    # On-disk extract files were removed.
    assert not extract_dir.exists()

    # The purge audit event survived, with engagement_id=None.
    purge_events = (
        db.query(AuditEvent)
        .filter(AuditEvent.action == "engagement.purged", AuditEvent.entity_id == eng_id)
        .all()
    )
    assert len(purge_events) == 1
    assert purge_events[0].engagement_id is None
    assert purge_events[0].before["extracts"] == 1
    assert purge_events[0].before["exceptions"] == 1
