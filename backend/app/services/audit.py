"""Append-only, hash-chained audit trail (SRS FR-7.3 / SEC-6).

Every state change appends an :class:`AuditEvent` row whose ``hash`` is
``sha256(canonical_payload || prev_hash)``. ``prev_hash`` is the previous event's
``hash`` (``None`` for the first), forming a ledger. Editing any historical row
breaks the chain from that point onward — :func:`verify_chain` recomputes the
chain and reports the break, giving tamper-evidence.

Design notes:

- ``record`` runs **inside the caller's transaction**: it does not commit. If the
  caller rolls back, the audit row rolls back too — a failed state change leaves
  no audit trace. Conversely, if ``record`` raises (e.g. a hashing bug), the
  caller's commit never happens — a failed audit entry blocks the state change.
  This is the tamper-evident-by-construction guarantee.
- The "latest event" lookup is scoped to the **whole table**, not per engagement,
  so the chain is a single global ledger. A per-engagement chain would be cheaper
  to verify but would let an attacker reorder events across engagements; the
  global chain is the stronger guarantee.
- ``created_at`` uses a Python-side microsecond clock (not the DB server clock) so
  the ``created_at``-then-``id`` ordering used by the chain matches insertion
  order even on SQLite (seconds-precision CURRENT_TIMESTAMP) and under fast
  batched inserts. ``created_at`` is NOT part of the hash payload — ordering is
  for verification only; tamper-evidence comes from the hash chain itself.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditEvent


def _canonical(payload: dict[str, Any]) -> bytes:
    """Stable serialization for hashing: sorted keys, no extra whitespace,
    ``default=str`` coerces datetimes/UUIDs deterministically."""
    return json.dumps(payload, sort_keys=True, default=str, separators=(",", ":")).encode("utf-8")


def _latest_hash(db: Session) -> str | None:
    row = (
        db.query(AuditEvent.hash)
        .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
        .first()
    )
    return row[0] if row else None


def record(
    db: Session,
    *,
    engagement_id: str | None,
    actor: str,
    action: str,
    entity_type: str,
    entity_id: str | None = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> AuditEvent:
    """Append one tamper-evident audit event. Does NOT commit (caller's txn).

    The hash covers the canonical payload PLUS ``prev_hash`` (and ``prev_hash``
    itself chains to the previous event), so changing any historical field
    invalidates every subsequent hash. Raises on a hashing/serialization error,
    aborting the caller's transaction.
    """
    prev_hash = _latest_hash(db)
    # NOTE: engagement_id is intentionally EXCLUDED from the hash payload. It is a
    # scoping/index key stored on the row (for per-engagement filtering), not
    # integrity-critical content. On SEC-5 purge the engagement row is deleted and
    # the surviving events' engagement_id is SET NULL by the FK — if it were part
    # of the hash, that nulling would invalidate every stored hash and break the
    # chain. Excluding it lets the ledger survive a purge intact while the chain
    # still protects the substantive fields (actor / action / entity / before /
    # after / prev_hash).
    payload = {
        "actor": actor,
        "action": action,
        "entity_type": entity_type,
        "entity_id": entity_id,
        "before": before,
        "after": after,
        "prev_hash": prev_hash,
    }
    digest = hashlib.sha256(_canonical(payload)).hexdigest()
    event = AuditEvent(
        engagement_id=engagement_id,
        actor=actor,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        before=before,
        after=after,
        prev_hash=prev_hash,
        hash=digest,
    )
    db.add(event)
    db.flush()  # populate event.id/created_at without committing the caller's txn
    return event


def verify_chain(db: Session, engagement_id: str | None = None) -> dict[str, Any]:
    """Recompute the hash chain and report integrity.

    When ``engagement_id`` is given, only that engagement's events are verified
    (each event's ``prev_hash`` is checked against the previous event in the
    *filtered* sequence — note this is a best-effort per-engagement view; the
    full guarantee is the global chain). When ``None``, the entire global ledger
    is verified in insertion order.

    Returns ``{"valid": bool, "broken_at": id | None, "events_checked": int}``.
    """
    q = db.query(AuditEvent)
    if engagement_id is not None:
        # A purge event has engagement_id=None; include it when verifying so the
        # fact-of-purge is part of the engagement's story only if requested via
        # the global call. Per-engagement verify stays scoped to that engagement.
        q = q.filter(AuditEvent.engagement_id == engagement_id)
    events = q.order_by(AuditEvent.created_at.asc(), AuditEvent.id.asc()).all()

    prev_hash: str | None = None
    for ev in events:
        # engagement_id excluded from the hash (see record() for why) — purge
        # SET NULLs it on surviving events, and that must not break the chain.
        payload = {
            "actor": ev.actor,
            "action": ev.action,
            "entity_type": ev.entity_type,
            "entity_id": ev.entity_id,
            "before": ev.before,
            "after": ev.after,
            "prev_hash": prev_hash,
        }
        expected = hashlib.sha256(_canonical(payload)).hexdigest()
        # The chain is broken if either this row's stored hash was tampered with,
        # or its prev_hash doesn't match the previous recomputed hash (which
        # happens when an earlier row was edited/removed).
        if ev.hash != expected or ev.prev_hash != prev_hash:
            return {"valid": False, "broken_at": ev.id, "events_checked": len(events)}
        prev_hash = ev.hash

    return {"valid": True, "broken_at": None, "events_checked": len(events)}
