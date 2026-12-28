"""Test fixtures — in-memory SQLite, isolated per test, get_db overridden.

Existing rule-engine tests are pure unit tests and don't touch these fixtures.
The new auth/audit/export/purge/report tests use TestClient against an isolated
in-memory SQLite DB so they never need Neon (or network) to run.
"""

import os

# Set a ≥32-byte JWT secret and DISABLE demo-user seeding BEFORE app.config is
# imported — security.create_access_token reads settings.jwt_secret_key, and we
# want to create test users explicitly rather than rely on the seeded defaults.
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-at-least-32-bytes-long-for-hs256!!")
os.environ.setdefault("AUTH_SEED_DEMO_USERS", "false")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# Replace the Neon-bound engine/SessionLocal in app.db BEFORE app.main imports
# them. create_engine itself is lazy (no connection), but this keeps every code
# path that touches app.db.engine — including any future import-time probe —
# off the network during tests.
from app import db as db_module
from app import models  # noqa: F401 — register metadata with Base
from app.db import Base, get_db
from app.models import User
from app.security import hash_password


def _make_engine():
    eng = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    # SQLite ignores FK constraints unless this pragma is on. Enable it per
    # connection so ondelete=CASCADE (extracts/exceptions/findings) and
    # ondelete=SET NULL (audit_events) behave like Postgres in router tests.
    @event.listens_for(eng, "connect")
    def _enable_fk(dbapi_conn, _):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    return eng


db_module.engine = _make_engine()
db_module.SessionLocal = sessionmaker(
    bind=db_module.engine, autoflush=False, autocommit=False, future=True
)

# Import the app now that the DB layer is swapped to SQLite. The lifespan is NOT
# triggered (we use TestClient without a `with` context), so init_db / enum
# self-heal / user seeding never run — tests own their schema and users.
from app.main import app  # noqa: E402


def _override_get_db_factory(session):
    def _override():
        yield session

    return _override


@pytest.fixture()
def engine():
    """A fresh in-memory SQLite engine with all tables created, per test."""
    eng = _make_engine()
    Base.metadata.create_all(bind=eng)
    yield eng
    eng.dispose()


@pytest.fixture()
def db(engine):
    """A per-test SQLAlchemy session bound to the isolated engine."""
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    session = Session()
    yield session
    session.close()


@pytest.fixture()
def client(db):
    app.dependency_overrides[get_db] = _override_get_db_factory(db)
    yield TestClient(app)
    app.dependency_overrides.clear()


def make_user(db, *, email, full_name, role, password="pw-12345678"):
    """Insert a user with a bcrypt-hashed password and return the row."""
    user = User(email=email, full_name=full_name, role=role, password_hash=hash_password(password))
    db.add(user)
    db.commit()
    db.refresh(user)
    return user, password


def login_token(client, email, password):
    """Helper: log in and return the access token."""
    resp = client.post("/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def auth_headers(token):
    return {"Authorization": f"Bearer {token}"}
