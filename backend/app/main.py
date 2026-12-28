"""FastAPI application entrypoint.

CORS, router registration, startup (create tables), and a health endpoint.
"""

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import settings
from app.db import SessionLocal, engine, get_db, init_db
from app.routers import auth, dependencies, engagements, extracts, findings, remediations, runs
from app.schemas import HealthOut
from app.services.migrations import (
    ensure_exception_type_values,
    ensure_run_configs_column,
    ensure_seed_users,
)
from app.services.narrative import probe_model


def _init_otel() -> None:
    """Initialize OpenTelemetry / Azure Monitor tracing.

    No-op when ``OTEL_CONNECTION_STRING`` is unset (local dev, tests) so nothing
    changes for the 148 existing tests. In ACA the connection string comes from Key
    Vault; azure-monitor-opentelemetry is imported lazily here so the package is
    only required in the deployed image, not on a dev laptop.
    """
    if not settings.otel_connection_string:
        return
    try:
        from azure.monitor.opentelemetry import configure_azure_monitor
        from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor

        configure_azure_monitor(connection_string=settings.otel_connection_string)
        # FastAPI is auto-instrumented by configure_azure_monitor; httpx is not in
        # its default set, so instrument it explicitly (narrative.py uses httpx).
        HTTPXClientInstrumentor().instrument()
    except Exception as exc:  # pragma: no cover — observability must not block startup
        print(f"[lifespan] OpenTelemetry init skipped: {exc}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Observability first (no-op locally / in tests).
    _init_otel()
    # Create tables on startup (demo scope — Alembic deferred). Best-effort: an
    # unreachable DB (e.g. the CI docker-compose smoke uses a placeholder
    # DATABASE_URL that fails DNS) must NOT crash the process — /health already
    # reports database status, and the app must stay up so liveness probes stay
    # green. Mirrors the enum self-heal guard below.
    try:
        init_db()
    except Exception as exc:  # pragma: no cover — best-effort, must not block startup
        print(f"[lifespan] init_db skipped: {exc}")
    # Self-heal the exception_type Postgres enum: create_all does not ALTER an
    # existing enum, so new Module 1 values (1.3/1.4/1.5) need an explicit,
    # idempotent ADD VALUE. Runs on an AUTOCOMMIT connection because
    # `ALTER TYPE ... ADD VALUE` cannot run inside a transaction.
    try:
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            ensure_exception_type_values(conn)
            ensure_run_configs_column(conn)
    except Exception as exc:  # pragma: no cover — best-effort, must not block startup
        print(f"[lifespan] enum self-heal skipped: {exc}")
    # Seed demo users (P1 #5) on a normal session — plain inserts, not AUTOCOMMIT.
    # Gated by settings.auth_seed_demo_users; idempotent. Best-effort like the
    # steps above so a transient DB issue never blocks startup.
    try:
        with SessionLocal() as db:
            ensure_seed_users(db)
    except Exception as exc:  # pragma: no cover — best-effort, must not block startup
        print(f"[lifespan] seed users skipped: {exc}")
    yield


app = FastAPI(
    title="ITGC Testing & Evidence Collector API",
    version="0.3.0",
    description=(
        "Automated ITGC testing — Modules 1–4: Access Management (1.1–1.5), "
        "Change Management (2.1–2.2), Computer Operations (3.1–3.2), and "
        "IT Dependencies (4.3 interfaces + AI-assisted document review)."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(engagements.router)
app.include_router(auth.router)
app.include_router(extracts.router)
app.include_router(runs.router)
app.include_router(findings.router)
app.include_router(remediations.router)
app.include_router(dependencies.router)


@app.get("/health", response_model=HealthOut, tags=["meta"])
def health(db: Session = Depends(get_db)) -> dict:
    db_ok = "ok"
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = "error"
    # Probe the Ollama provider with a short timeout so a down model never blocks
    # the health check (NFR-R3 visibility — UI shows the model status).
    try:
        model_reachable, model_provider, _ = probe_model()
    except Exception:  # pragma: no cover — probe must not break /health
        model_reachable, model_provider = False, "local"
    return {
        "status": "ok",
        "database": db_ok,
        "ollama_base_url": settings.ollama_base_url,
        "ollama_model": settings.ollama_model,
        "model_reachable": model_reachable,
        "model_provider": model_provider,
    }


@app.get("/", tags=["meta"])
def root() -> dict:
    return {"name": "ITGC Testing API", "docs": "/docs"}
