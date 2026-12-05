"""Run dbt programmatically against the database in DATABASE_URL."""
from __future__ import annotations

import getpass
import json
import os
from pathlib import Path
from urllib.parse import unquote, urlparse

from insightflow.config import ROOT, database_url

DBT_DIR = ROOT / "dbt" / "insightflow"


def dbt_env(url: str | None = None) -> dict[str, str]:
    """IF_DB_* variables read by dbt/insightflow/profiles.yml, derived from the database URL."""
    p = urlparse(url or database_url())
    q = dict(part.split("=", 1) for part in p.query.split("&") if "=" in part)
    return {
        "IF_DB_HOST": p.hostname or "localhost",
        "IF_DB_PORT": str(p.port or 5432),
        "IF_DB_USER": unquote(p.username) if p.username else getpass.getuser(),
        "IF_DB_PASSWORD": unquote(p.password) if p.password else "",
        "IF_DB_NAME": p.path.lstrip("/") or "insightflow",
        "IF_DB_SSLMODE": q.get("sslmode", "prefer"),
    }


def run_dbt(args: list[str], url: str | None = None) -> tuple[bool, dict | None]:
    """Invoke dbt in-process. Returns (success, run_results.json as dict or None)."""
    from dbt.cli.main import dbtRunner

    os.environ.update(dbt_env(url))
    full = [*args, "--project-dir", str(DBT_DIR), "--profiles-dir", str(DBT_DIR)]
    res = dbtRunner().invoke(full)
    results_path = DBT_DIR / "target" / "run_results.json"
    results = json.loads(results_path.read_text()) if results_path.exists() else None
    return bool(res.success), results


def manifest() -> dict:
    return json.loads((DBT_DIR / "target" / "manifest.json").read_text())


def target_dir() -> Path:
    return DBT_DIR / "target"
