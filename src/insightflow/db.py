"""Database connections and migrations."""
from __future__ import annotations

import hashlib
from collections.abc import Iterator
from contextlib import contextmanager
from urllib.parse import urlparse, urlunparse

import psycopg
from psycopg import sql

from insightflow.config import MIGRATIONS, database_url

# Pipeline runs take this advisory lock so two runs can never write at the same time.
PIPELINE_LOCK_KEY = 820_261_125


def connect(url: str | None = None, autocommit: bool = False) -> psycopg.Connection:
    return psycopg.connect(url or database_url(), autocommit=autocommit)


@contextmanager
def transaction(url: str | None = None) -> Iterator[psycopg.Connection]:
    with connect(url) as conn, conn.transaction():
        yield conn


def ensure_database(url: str | None = None) -> bool:
    """Create the target database if it doesn't exist. Returns True if it was created."""
    url = url or database_url()
    parts = urlparse(url)
    name = parts.path.lstrip("/")
    admin = urlunparse(parts._replace(path="/postgres"))
    with psycopg.connect(admin, autocommit=True) as conn:
        exists = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone()
        if exists:
            return False
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        return True


def migrate(url: str | None = None) -> list[str]:
    """Apply sql/migrations/*.sql in order, each once, each in its own transaction.

    A migration that was applied and later edited is reported (checksum mismatch), never
    silently re-run: schema changes go in a new numbered file.
    """
    applied_now: list[str] = []
    with connect(url) as conn:
        conn.execute("CREATE SCHEMA IF NOT EXISTS ops")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS ops.schema_migrations (
                file_name text PRIMARY KEY,
                sha256 char(64) NOT NULL,
                applied_at timestamptz NOT NULL DEFAULT now())""")
        conn.commit()
        done = dict(conn.execute("SELECT file_name, sha256 FROM ops.schema_migrations").fetchall())
        for path in sorted(MIGRATIONS.glob("*.sql")):
            text = path.read_text(encoding="utf-8")
            digest = hashlib.sha256(text.encode()).hexdigest()
            if path.name in done:
                if done[path.name] != digest:
                    raise RuntimeError(f"{path.name} changed after it was applied. Add a new migration instead.")
                continue
            with conn.transaction():
                conn.execute(text)
                conn.execute("INSERT INTO ops.schema_migrations (file_name, sha256) VALUES (%s, %s)",
                             (path.name, digest))
            applied_now.append(path.name)
    return applied_now
