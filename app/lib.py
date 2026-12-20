"""Shared helpers for the Streamlit app: database access, cached lookups, small UI pieces."""
from __future__ import annotations

import contextlib
import os
import re

import pandas as pd
import psycopg
import streamlit as st
from psycopg_pool import ConnectionPool

from insightflow.config import current_user, database_url

SANDBOX_ROW_LIMIT = 1000
SANDBOX_TIMEOUT_MS = 5000


def _url() -> str:
    """Hosted: st.secrets (Streamlit Community Cloud). Locally: DATABASE_URL / .env (no secrets file).

    A secret is also copied into the process environment, so code outside the app (the pipeline and
    dbt, run by the Upload page) connects to the same database instead of the localhost default."""
    with contextlib.suppress(FileNotFoundError, KeyError):
        if "DATABASE_URL" in st.secrets:
            os.environ["DATABASE_URL"] = st.secrets["DATABASE_URL"]
    return database_url()


def hosted_database_problem() -> str | None:
    """Hosted (an [auth] section in secrets) but no top-level DATABASE_URL secret: say why, in words.

    Without this the app silently falls back to localhost, which doesn't exist on Streamlit Cloud,
    and every page waits 30 seconds for a connection. Returns None when there is nothing to report."""
    try:
        secrets = st.secrets
        if "auth" not in secrets or "DATABASE_URL" in secrets:
            return None
        nested = [name for name, section in secrets.items()
                  if hasattr(section, "keys") and _contains_key(section, "DATABASE_URL")]
    except FileNotFoundError:
        return None
    if nested:
        return ("The `DATABASE_URL` secret is inside the `[" + nested[0] + "]` section, so the app can't see it. "
                "Move the `DATABASE_URL = \"...\"` line to the top of the Secrets box, above every `[...]` "
                "heading, then save and reboot the app.")
    return ("Sign-in is set up but there is no `DATABASE_URL` secret. Add `DATABASE_URL = \"...\"` (the Supabase "
            "session pooler address, port 5432, ending in `?sslmode=require`) at the top of the Secrets box, "
            "above every `[...]` heading, then save and reboot the app.")


def _contains_key(section, key: str) -> bool:
    if key in section:
        return True
    return any(hasattr(v, "keys") and _contains_key(v, key) for v in section.values())


@st.cache_resource(show_spinner=False)
def _pool_for(url: str) -> ConnectionPool:
    return ConnectionPool(url, min_size=1, max_size=4, open=True, kwargs={"connect_timeout": 5})


def pool() -> ConnectionPool:
    """One pool per database address. Keyed by the address, so changing the DATABASE_URL secret
    takes effect on the next rerun instead of reusing a pool cached before the secret existed."""
    return _pool_for(_url())


def db_host() -> str:
    """The database host only (never the user or password), for error messages."""
    from urllib.parse import urlparse
    return urlparse(_url()).hostname or "unknown host"


def query(sql: str, params: dict | tuple | None = None) -> pd.DataFrame:
    """Read-only query as the app's database role (if_app): it can read the layers but change nothing."""
    with pool().connection() as conn, conn.transaction():
        conn.execute("SET TRANSACTION READ ONLY")
        conn.execute("SET LOCAL ROLE if_app")
        cur = conn.execute(sql, params)
        cols = [d.name for d in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=cols)


def scalar(sql: str, params=None):
    df = query(sql, params)
    return None if df.empty else df.iat[0, 0]


@contextlib.contextmanager
def as_app():
    """A connection acting as if_app for the app's few writes (audit events, acknowledgements,
    approvals, users) and for metric queries. The role is reset before the connection goes back."""
    with pool().connection() as conn:
        conn.execute("SET ROLE if_app")
        conn.commit()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.execute("RESET ROLE")
            conn.commit()


def user() -> str:
    """Local-mode user name (the OS user); with Google sign-in, see auth.viewer()."""
    return os.environ.get("INSIGHTFLOW_USER") or current_user()


def latest_run() -> dict | None:
    df = query("""SELECT run_id, status, quality_score, trigger, started_by,
                         to_char(started_at, 'YYYY-MM-DD HH24:MI') AS started_at,
                         to_char(finished_at, 'YYYY-MM-DD HH24:MI') AS finished_at
                  FROM ops.pipeline_runs WHERE quality_score IS NOT NULL
                  ORDER BY started_at DESC LIMIT 1""")
    return None if df.empty else df.iloc[0].to_dict()


def run_read_only(sql_text: str, limit: int = SANDBOX_ROW_LIMIT) -> pd.DataFrame:
    """Run SQL as the gold-only read-only role, in a read-only transaction with a timeout.
    The role is the real guard: it can read gold and nothing else, and cannot write anywhere."""
    with pool().connection() as conn, conn.transaction():
        conn.execute("SET TRANSACTION READ ONLY")
        conn.execute(f"SET LOCAL statement_timeout = {SANDBOX_TIMEOUT_MS}")
        conn.execute("SET LOCAL ROLE if_readonly")
        cur = conn.execute(sql_text)
        cols = [d.name for d in cur.description]
        return pd.DataFrame(cur.fetchmany(limit), columns=cols)


def single_select(sql_text: str) -> str:
    """Basic shape check before the role-based guard: one statement that reads (SELECT / WITH)."""
    s = re.sub(r"--[^\n]*", "", sql_text).strip().rstrip(";").strip()
    if not s:
        raise ValueError("Enter a query.")
    if ";" in s:
        raise ValueError("Run one statement at a time.")
    if not re.match(r"(?is)^(select|with)\b", s):
        raise ValueError("Only SELECT queries can run here.")
    return s


# Which menu section each page sits in, for the label above its title.
SECTIONS = {
    "InsightFlow Data Platform": "Overview",
    "Metrics": "Numbers", "Ask a question": "Numbers · AI", "Reconciliation": "Numbers",
    "SQL sandbox": "Numbers",
    "Layers & lineage": "Data", "Data quality": "Data", "Profiling": "Data", "Pipeline runs": "Data",
    "Upload a month": "Data",
    "Users & activity": "Admin",
}


def page_header(title: str, caption: str) -> None:
    import theme
    theme.page_header(title, caption, SECTIONS.get(title, ""))


def no_data_notice() -> bool:
    """Show a friendly notice and return True when the pipeline hasn't run yet."""
    try:
        n = scalar("SELECT count(*) FROM ops.pipeline_runs WHERE quality_score IS NOT NULL")
    except psycopg.Error as e:
        host = db_host()
        if host in ("localhost", "127.0.0.1"):
            st.error(f"Can't reach the database on {host}: {e}. Is Postgres.app running and `make db-init` done?")
        else:
            st.error(f"Can't reach the database at {host}: {e}. Check the DATABASE_URL secret "
                     "(the session pooler on port 5432), then reboot the app.")
        return True
    if not n:
        st.info("No pipeline run yet. Run `make generate pipeline` in a terminal, or upload files on the Upload page.")
        return True
    return False


def fmt_pct(x) -> str:
    return "n/a" if x is None or pd.isna(x) else f"{float(x):.1%}"


def fmt_gbp(x) -> str:
    return "n/a" if x is None or pd.isna(x) else f"£{float(x):,.2f}"


def kpi_cards(cards: list[tuple]) -> None:
    """A row of glass headline cards: (icon, label, value) or (icon, label, value, caption, help)."""
    for col, card in zip(st.columns(len(cards)), cards, strict=True):
        icon, label, value, caption, help_ = (*card, None, None)[:5]
        with col, st.container(border=True):
            st.metric(f":material/{icon}: {label}", value, help=help_)
            if caption:
                st.caption(caption)
