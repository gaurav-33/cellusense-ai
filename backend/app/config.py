"""Runtime configuration from environment variables (prefix CELLUSENSE_)."""
from __future__ import annotations

import logging
import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path

log = logging.getLogger("cellusense")


def _bool(name: str, default: bool) -> bool:
    return os.environ.get(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


@dataclass
class Settings:
    database_url: str = "sqlite:///./data/cellusense.db"
    model_dir: Path = Path("./data/models")
    secret_key: str = ""
    token_minutes: int = 12 * 60
    cors_origins: list = field(default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"])
    training_n_jobs: int = -1
    allow_registration: bool = True

    @classmethod
    def from_env(cls) -> "Settings":
        s = cls()
        s.database_url = os.environ.get("CELLUSENSE_DATABASE_URL", s.database_url)
        s.model_dir = Path(os.environ.get("CELLUSENSE_MODEL_DIR", str(s.model_dir)))
        s.secret_key = os.environ.get("CELLUSENSE_SECRET_KEY", "")
        s.token_minutes = int(os.environ.get("CELLUSENSE_TOKEN_MINUTES", s.token_minutes))
        origins = os.environ.get("CELLUSENSE_CORS_ORIGINS")
        if origins:
            s.cors_origins = [o.strip() for o in origins.split(",") if o.strip()]
        s.training_n_jobs = int(os.environ.get("CELLUSENSE_TRAINING_N_JOBS", s.training_n_jobs))
        s.allow_registration = _bool("CELLUSENSE_ALLOW_REGISTRATION", True)
        return s

    def ensure(self) -> "Settings":
        if not self.secret_key:
            self.secret_key = secrets.token_urlsafe(48)
            log.warning("CELLUSENSE_SECRET_KEY not set: generated an ephemeral key; logins reset on restart")
        self.model_dir = Path(self.model_dir)
        self.model_dir.mkdir(parents=True, exist_ok=True)
        if self.database_url.startswith("sqlite:///") and ":memory:" not in self.database_url:
            Path(self.database_url.replace("sqlite:///", "", 1)).parent.mkdir(parents=True, exist_ok=True)
        return self
