"""Audit-trail tests (FR-7.3 / SEC-6): record() appends a chained event,
verify_chain is valid, tampering with a stored row flips valid to False, and a
purge event (engagement_id=None) survives engagement deletion.
"""

from sqlalchemy import update

from app.models import AuditEvent, Engagement
from app.services.audit import record, verify_chain


def test_record_appends_chained_event(db):
    eng = Engagement(client_label="Co", period="2026H1")
    db.add(eng)
    db.commit()

    e1 = record(
        db,
        engagement_id=eng.id,
        actor="a@itgc.local",
        action="engagement.created",
        entity_type="engagement",
        entity_id=eng.id,
        after={"client_label": "Co"},
    )
    assert e1.prev_hash is None  # first event in the global ledger
    assert e1.hash

    e2 = record(
        db,
        engagement_id=eng.id,
        actor="a@itgc.local",
        action="engagement.run_config_saved",
        entity_type="engagement",
        entity_id=eng.id,
        after={"control_id": "1.2"},
    )
    db.commit()
    assert e2.prev_hash == e1.hash  # chained to the previous event

    result = verify_chain(db, engagement_id=eng.id)
    assert result["valid"] is True
    assert result["events_checked"] == 2
    assert result["broken_at"] is None


def test_tamper_detected(db):
    """Editing a stored `after` payload changes the recomputed hash → verify_chain
    reports the chain broken at that row (tamper-evidence)."""
    eng = Engagement(client_label="Co", period="2026H1")
    db.add(eng)
    db.commit()

    record(
        db,
        engagement_id=eng.id,
        actor="a@itgc.local",
        action="engagement.created",
        entity_type="engagement",
        after={"client_label": "Original"},
    )
    e2 = record(
        db,
        engagement_id=eng.id,
        actor="a@itgc.local",
        action="engagement.run_config_saved",
        entity_type="engagement",
        after={"control_id": "1.2"},
    )
    db.commit()

    assert verify_chain(db, engagement_id=eng.id)["valid"] is True

    # Tamper with the second event's `after` directly in the DB.
    db.execute(
        update(AuditEvent).where(AuditEvent.id == e2.id).values(after={"control_id": "TAMPERED"})
    )
    db.commit()

    result = verify_chain(db, engagement_id=eng.id)
    assert result["valid"] is False
    assert result["broken_at"] == e2.id


def test_purge_event_survives_engagement_deletion(db):
    """The audit ledger is immutable: when an engagement is deleted, its audit
    events are NOT removed (FK ondelete=SET NULL). The engagement's prior event
    survives with engagement_id nulled, the engagement.purged event survives
    (already engagement_id=None), and the global chain stays contiguous & valid
    — SEC-5 evidence that a purge happened survives the purge itself, with no hole
    in the hash chain."""
    eng = Engagement(client_label="Doomed Co", period="2026H1")
    db.add(eng)
    db.commit()

    # One normal event scoped to the engagement.
    record(
        db,
        engagement_id=eng.id,
        actor="a@itgc.local",
        action="engagement.created",
        entity_type="engagement",
        entity_id=eng.id,
        after={"client_label": "Doomed Co"},
    )
    # The purge event — recorded with engagement_id=None before the delete.
    record(
        db,
        engagement_id=None,
        actor="root@itgc.local",
        action="engagement.purged",
        entity_type="engagement",
        entity_id=eng.id,
        before={"client_label": "Doomed Co", "exceptions": 0},
    )
    db.commit()
    assert db.query(AuditEvent).count() == 2

    db.delete(eng)
    db.commit()

    # Both events survive (the ledger is immutable); the scoped event's FK is
    # nulled, the purge event was already null.
    remaining = db.query(AuditEvent).order_by(AuditEvent.created_at.asc()).all()
    assert len(remaining) == 2
    assert all(e.engagement_id is None for e in remaining)
    actions = [e.action for e in remaining]
    assert "engagement.created" in actions
    assert "engagement.purged" in actions

    # The global chain is STILL valid — no hole where the deleted engagement's
    # rows used to be. This is the key property the SET NULL design preserves.
    assert verify_chain(db)["valid"] is True
