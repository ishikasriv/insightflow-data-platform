"""Settings, read from the environment (and a local .env file, if present).

Secrets are never stored in code: locally they live in .env (gitignored), when hosted in
the platform's secret manager.
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS = ROOT / "sql" / "migrations"
DEFAULT_DATABASE_URL = "postgresql://localhost:5432/insightflow"


def _load_dotenv(path: Path = ROOT / ".env") -> None:
    """Minimal .env reader (KEY=VALUE lines); real environment variables win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()


def database_url() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)


def current_user() -> str:
    return os.environ.get("INSIGHTFLOW_USER") or os.environ.get("USER") or "unknown"
