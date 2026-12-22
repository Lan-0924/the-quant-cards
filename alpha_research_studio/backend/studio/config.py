"""Runtime settings, read from environment variables (and an optional ``.env`` file).

Every limit and secret is configurable here; nothing is hard-coded elsewhere. Paths default
to locations *inside* ``alpha_research_studio/`` (storage) or derived from the repository
layout (QuantCard code and data), never to machine-specific absolute paths.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

#: ``alpha_research_studio/backend``
BACKEND_DIR = Path(__file__).resolve().parents[1]
#: ``alpha_research_studio``
STUDIO_DIR = BACKEND_DIR.parent
#: Repository root (``alpha_research_studio`` lives directly under it).
DEFAULT_REPO_ROOT = STUDIO_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(BACKEND_DIR / ".env"),),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- environment -------------------------------------------------------------------
    env: Literal["development", "test", "production"] = Field("development", alias="STUDIO_ENV")
    log_level: str = Field("INFO", alias="STUDIO_LOG_LEVEL")

    # --- secrets (proxy <-> backend) -------------------------------------------------------
    api_key: SecretStr | None = Field(None, alias="STUDIO_API_KEY")
    identity_jwt_secret: SecretStr | None = Field(None, alias="STUDIO_IDENTITY_JWT_SECRET")
    identity_jwt_issuer: str = Field("studio-proxy", alias="STUDIO_IDENTITY_JWT_ISSUER")
    identity_jwt_audience: str = Field("studio-backend", alias="STUDIO_IDENTITY_JWT_AUDIENCE")
    identity_jwt_max_age_s: int = Field(120, alias="STUDIO_IDENTITY_JWT_MAX_AGE_S", ge=10, le=600)
    identity_jwt_leeway_s: int = Field(10, alias="STUDIO_IDENTITY_JWT_LEEWAY_S", ge=0, le=60)

    # --- storage -------------------------------------------------------------------------
    storage_dir: Path = Field(STUDIO_DIR / "data", alias="STUDIO_STORAGE_DIR")
    database_url: str | None = Field(None, alias="DATABASE_URL")

    # --- QuantCard integration (read-only) ------------------------------------------------
    quantcard_repo_root: Path = Field(DEFAULT_REPO_ROOT, alias="QUANTCARD_REPO_ROOT")
    quant_data_dir: Path | None = Field(None, alias="QUANT_DATA_DIR")

    # --- HTTP ----------------------------------------------------------------------------
    max_request_bytes: int = Field(64 * 1024, alias="STUDIO_MAX_REQUEST_BYTES", ge=1024)
    cors_origins: str = Field("", alias="STUDIO_CORS_ORIGINS")
    enable_docs: bool = Field(True, alias="STUDIO_ENABLE_DOCS")

    # --- expression limits -----------------------------------------------------------------
    max_expression_length: int = Field(2000, alias="STUDIO_MAX_EXPRESSION_LENGTH")
    max_expression_depth: int = Field(10, alias="STUDIO_MAX_EXPRESSION_DEPTH")
    max_expression_nodes: int = Field(64, alias="STUDIO_MAX_EXPRESSION_NODES")
    max_window: int = Field(5000, alias="STUDIO_MAX_WINDOW")

    # --- rate limiting (in-process token buckets; see docs/operations/RATE_LIMITING.md) -----
    rate_validate_per_min: int = Field(120, alias="STUDIO_RATE_VALIDATE_PER_MIN")
    rate_submit_per_min: int = Field(20, alias="STUDIO_RATE_SUBMIT_PER_MIN")
    rate_sync_per_min: int = Field(30, alias="STUDIO_RATE_SYNC_PER_MIN")
    rate_default_per_min: int = Field(300, alias="STUDIO_RATE_DEFAULT_PER_MIN")

    # --- per-user quotas ---------------------------------------------------------------------
    user_max_running: int = Field(1, alias="STUDIO_USER_MAX_RUNNING", ge=1)
    user_max_queued: int = Field(3, alias="STUDIO_USER_MAX_QUEUED", ge=0)
    user_max_alphas: int = Field(500, alias="STUDIO_USER_MAX_ALPHAS", ge=1)
    alpha_max_versions: int = Field(200, alias="STUDIO_ALPHA_MAX_VERSIONS", ge=1)
    user_daily_limit: int = Field(50, alias="STUDIO_USER_DAILY_LIMIT", ge=1)

    # --- global protection ---------------------------------------------------------------------
    global_max_queue: int = Field(50, alias="STUDIO_GLOBAL_MAX_QUEUE", ge=1)
    global_daily_job_limit: int = Field(2000, alias="STUDIO_GLOBAL_DAILY_JOB_LIMIT", ge=1)
    global_daily_compute_seconds: int = Field(
        6 * 3600, alias="STUDIO_GLOBAL_DAILY_COMPUTE_SECONDS", ge=60
    )
    worker_heartbeat_stale_s: int = Field(60, alias="STUDIO_WORKER_HEARTBEAT_STALE_S", ge=5)
    min_available_memory_mb: int = Field(1024, alias="STUDIO_MIN_AVAILABLE_MEMORY_MB", ge=0)
    overload_retry_after_s: int = Field(60, alias="STUDIO_OVERLOAD_RETRY_AFTER_S", ge=1)

    # --- worker ---------------------------------------------------------------------------------
    worker_concurrency: int = Field(1, alias="STUDIO_WORKER_CONCURRENCY", ge=1, le=64)
    job_timeout_s: int = Field(300, alias="STUDIO_JOB_TIMEOUT_S", ge=5)
    job_memory_limit_mb: int = Field(0, alias="STUDIO_JOB_MEMORY_LIMIT_MB", ge=0)
    matrix_cache_bytes: int = Field(2 * 1024**3, alias="STUDIO_MATRIX_CACHE_BYTES", ge=0)
    worker_poll_interval_s: float = Field(1.0, alias="STUDIO_WORKER_POLL_INTERVAL_S", gt=0)
    worker_heartbeat_interval_s: float = Field(5.0, alias="STUDIO_WORKER_HEARTBEAT_INTERVAL_S", gt=0)
    #: "quantcard" (real data, required in production) or "synthetic" (tests / local demos).
    data_provider: Literal["quantcard", "synthetic"] = Field("quantcard", alias="STUDIO_DATA_PROVIDER")
    #: Test hook for the synthetic provider only: artificial seconds of work per job.
    synthetic_delay_s: float = Field(0.0, alias="STUDIO_SYNTHETIC_DELAY_S", ge=0)

    @model_validator(mode="after")
    def _production_requirements(self) -> "Settings":
        if self.env == "production" and self.data_provider != "quantcard":
            raise ValueError("production requires STUDIO_DATA_PROVIDER=quantcard")
        if self.env == "production":
            missing = [
                name
                for name, value in (
                    ("STUDIO_API_KEY", self.api_key),
                    ("STUDIO_IDENTITY_JWT_SECRET", self.identity_jwt_secret),
                )
                if value is None or len(value.get_secret_value()) < 32
            ]
            if missing:
                raise ValueError(
                    "production requires secrets of at least 32 characters: " + ", ".join(missing)
                )
        return self

    # --- derived -------------------------------------------------------------------------------
    @property
    def resolved_database_url(self) -> str:
        if self.database_url:
            return self.database_url
        path = (self.storage_dir / "studio.db").resolve()
        return f"sqlite:///{path.as_posix()}"

    @property
    def resolved_data_dir(self) -> Path:
        """QuantCard research data root, resolved exactly like ``shared.paths.DATA_DIR``."""
        return Path(self.quant_data_dir) if self.quant_data_dir else Path(self.quantcard_repo_root) / "research_data"

    @property
    def matrix_cache_dir(self) -> Path:
        return self.resolved_data_dir / "cache" / "matrix"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]


def reset_settings_cache() -> None:
    """Testing hook: forget cached settings so new environment values are read."""
    get_settings.cache_clear()
