"""Application configuration loaded from environment variables.

No secrets are hardcoded (SRS NFR-S2 / SEC-2). Ollama has two modes:
- Local Ollama runtime (default) — no API key.
- Ollama Cloud (hosted, OpenAI-compatible) — requires a Bearer API key.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Neon Postgres — pooled connection string with sslmode=require
    database_url: str = "postgresql://user:pass@localhost/itgc?sslmode=require"

    # Ollama — local runtime (no key) or Ollama Cloud (Bearer key, OpenAI-compatible)
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.1:8b"
    ollama_api_key: str | None = None  # set only for Ollama Cloud

    # CORS
    cors_origins: str = "http://localhost:3000"

    # Optional PII redaction before LLM calls (off by default; flip on for cloud LLMs)
    redact_pii: bool = False

    # OpenTelemetry / Azure Monitor — unset locally, sourced from Key Vault in ACA
    otel_connection_string: str | None = None

    # Upload limits
    max_upload_mb: int = 50

    # ---- Authentication (P1 #5 — local JWT) ----
    # Secret MUST be overridden in production (e.g. via Key Vault). The default is
    # a dev-only value so the app is usable out of the box; it is NOT a secret.
    jwt_secret_key: str = (
        "dev-only-secret-change-in-prod-please-override-via-key-vault-in-production"
    )
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 480  # 8 hours

    # Seed two demo users on startup so the app is usable out of the box. Flip
    # to False in production (and set a real admin user via a CLI/script).
    auth_seed_demo_users: bool = True
    auth_demo_auditor_email: str = "auditor@itgc.local"
    auth_demo_auditor_password: str = "auditor-demo-2026"
    auth_demo_reviewer_email: str = "reviewer@itgc.local"
    auth_demo_reviewer_password: str = "reviewer-demo-2026"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
