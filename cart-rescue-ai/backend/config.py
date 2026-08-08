"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Final

DEFAULT_CORS_ORIGINS: Final[str] = "http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173,http://127.0.0.1:8000"


@dataclass(frozen=True)
class Settings:
    """Runtime configuration for Cart Rescue AI."""

    cors_origins: tuple[str, ...]
    audit_db_path: Path | None
    risk_threshold: float
    api_key: str | None
    log_level: str
    serve_frontend: bool
    frontend_dist: Path

    @classmethod
    def from_env(cls) -> Settings:
        raw_origins = os.getenv("CORS_ORIGINS", DEFAULT_CORS_ORIGINS)
        origins = tuple(o.strip() for o in raw_origins.split(",") if o.strip())

        db_path = os.getenv("AUDIT_DB_PATH")
        project_root = Path(__file__).resolve().parent.parent
        frontend_dist = project_root / "frontend" / "dist"

        return cls(
            cors_origins=origins or ("*",),
            audit_db_path=Path(db_path) if db_path else None,
            risk_threshold=float(os.getenv("RISK_THRESHOLD", "0.65")),
            api_key=os.getenv("API_KEY") or None,
            log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
            serve_frontend=os.getenv("SERVE_FRONTEND", "true").lower() in {"1", "true", "yes"},
            frontend_dist=frontend_dist,
        )


def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings.from_env()
