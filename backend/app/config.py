"""Runtime configuration from environment variables (prefix CELLUSENSE_)."""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

log = logging.getLogger("cellusense")


@dataclass
class Settings:
    database_url: str = "sqlite:///./data/cellusense.db"
    model_dir: Path = Path("./data/models")
    cors_origins: list = field(default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"])
    training_n_jobs: int = -1
    enable_external_lookup: bool = True

    @classmethod
    def from_env(cls) -> "Settings":
        s = cls()
        s.database_url = os.environ.get("CELLUSENSE_DATABASE_URL", s.database_url)
        s.model_dir = Path(os.environ.get("CELLUSENSE_MODEL_DIR", str(s.model_dir)))
        origins = os.environ.get("CELLUSENSE_CORS_ORIGINS")
        if origins:
            s.cors_origins = [o.strip() for o in origins.split(",") if o.strip()]
        s.training_n_jobs = int(os.environ.get("CELLUSENSE_TRAINING_N_JOBS", s.training_n_jobs))
        s.enable_external_lookup = os.environ.get("CELLUSENSE_ENABLE_EXTERNAL_LOOKUP", "true").strip().lower() in (
            "1", "true", "yes", "on"
        )
        return s

    def ensure(self) -> "Settings":
        self.model_dir = Path(self.model_dir)
        self.model_dir.mkdir(parents=True, exist_ok=True)
        if self.database_url.startswith("sqlite:///") and ":memory:" not in self.database_url:
            Path(self.database_url.replace("sqlite:///", "", 1)).parent.mkdir(parents=True, exist_ok=True)
        return self
