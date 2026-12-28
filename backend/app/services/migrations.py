"""Self-healing Postgres enum maintenance.

`Base.metadata.create_all` does NOT alter an existing enum type, so adding new
`exception_type` (or `ai_analysis_status`) values on an already-deployed Neon DB
requires explicit `ALTER TYPE ... ADD VALUE IF NOT EXISTS` statements (which
cannot run inside a transaction — callers must use an AUTOCOMMIT connection).

`ensure_exception_type_values()` is called from the `main.py` lifespan after
`init_db()` so every deployment is self-healing, and is also reused by the
standalone `scripts/patch_enum_module1_full.py` for manual ops.
"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Session

from app.config import settings
from app.models import (
    AI_ANALYSIS_STATUS,
    EXCEPTION_TYPES,
    REMEDIATION_ACTION_TYPES,
    User,
)
from app.security import hash_password


def _add_enum_values(conn: Connection, enum_name: str, values: tuple[str, ...]) -> None:
    for value in values:
        conn.execute(text(f"ALTER TYPE {enum_name} ADD VALUE IF NOT EXISTS '{value}'"))


def ensure_exception_type_values(conn: Connection) -> None:
    """Add every EXCEPTION_TYPES, AI_ANALYSIS_STATUS and
    REMEDIATION_ACTION_TYPES value to its Postgres enum if absent. Must be called
    on an AUTOCOMMIT connection.
    """
    _add_enum_values(conn, "exception_type", EXCEPTION_TYPES)
    _add_enum_values(conn, "ai_analysis_status", AI_ANALYSIS_STATUS)
    _add_enum_values(conn, "remediation_action_type", REMEDIATION_ACTION_TYPES)


def ensure_run_configs_column(conn: Connection) -> None:
    """Add the ``engagements.run_configs`` JSON column if the table predates it.

    `create_all` does not ALTER an existing table, so an already-deployed Neon
    DB would be missing the FR-0.4 persistence column. Idempotent: checks
    information_schema before altering. Safe to run on any connection
    (a plain ALTER outside a transaction is fine; callers use AUTOCOMMIT).
    """
    exists = conn.execute(
        text(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_name = 'engagements' AND column_name = 'run_configs'"
        )
    ).scalar()
    if not exists:
        conn.execute(
            text(
                "ALTER TABLE engagements ADD COLUMN run_configs JSONB NOT NULL DEFAULT '{}'::jsonb"
            )
        )


def ensure_seed_users(db: Session) -> None:
    """Idempotently create the two demo users if they don't already exist.

    Gated by ``settings.auth_seed_demo_users`` (default True for dev). Creates an
    ``auditor`` and a ``reviewer`` with the configured default passwords — so the
    app is usable out of the box. The seeded users are skipped (never overwritten)
    if they already exist, so changing the default password in the running DB
    sticks. No-op on a fresh session if seeding is disabled.
    """
    if not settings.auth_seed_demo_users:
        return
    seeds = [
        (
            settings.auth_demo_auditor_email,
            "Demo Auditor",
            "auditor",
            settings.auth_demo_auditor_password,
        ),
        (
            settings.auth_demo_reviewer_email,
            "Demo Reviewer",
            "reviewer",
            settings.auth_demo_reviewer_password,
        ),
    ]
    for email, full_name, role, password in seeds:
        if db.query(User).filter(User.email == email).first() is None:
            db.add(
                User(
                    email=email,
                    full_name=full_name,
                    role=role,
                    password_hash=hash_password(password),
                )
            )
    db.commit()
