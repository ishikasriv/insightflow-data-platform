"""Roles, provisioning and database-level limits on the app role (throwaway database, no data needed)."""
from urllib.parse import urlparse, urlunparse

import psycopg
import pytest
from psycopg import sql

from insightflow.auth import roles
from insightflow.config import database_url
from insightflow.db import migrate

TEST_DB = "insightflow_test_roles"


def _url(db):
    return urlunparse(urlparse(database_url())._replace(path=f"/{db}"))


@pytest.fixture(scope="module")
def url():
    try:
        admin = psycopg.connect(_url("postgres"), autocommit=True, connect_timeout=3)
    except psycopg.OperationalError:
        pytest.skip("Postgres isn't running")
    with admin:
        admin.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(TEST_DB)))
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(TEST_DB)))
    u = _url(TEST_DB)
    migrate(u)
    return u


def test_permission_matrix():
    assert roles.can("reviewer", "view") and not roles.can("reviewer", "upload")
    assert roles.can("preparer", "approve") and not roles.can("preparer", "manage_users")
    assert all(roles.can("owner", a) for a in roles.PERMISSIONS)
    assert not roles.can("stranger", "view")


def test_first_sign_in_provisioning(url):
    with psycopg.connect(url) as conn:
        assert roles.resolve_role(conn, "Boss@Example.com", {"boss@example.com"}) == "owner"
        assert roles.resolve_role(conn, "visitor@example.com", {"boss@example.com"}) == "reviewer"
        assert roles.resolve_role(conn, "boss@example.com") == "owner"          # remembered, case-insensitive
        events = conn.execute("SELECT count(*) FROM audit.app_events WHERE event = 'user_provisioned'").fetchone()[0]
        assert events == 2


def test_owner_manages_roles_with_guards(url):
    with psycopg.connect(url) as conn:
        with pytest.raises(PermissionError):
            roles.set_role(conn, "visitor@example.com", "reviewer", "visitor@example.com", "owner")
        roles.set_role(conn, "boss@example.com", "owner", "visitor@example.com", "preparer")
        assert roles.resolve_role(conn, "visitor@example.com") == "preparer"
        with pytest.raises(ValueError, match="only owner"):
            roles.set_role(conn, "boss@example.com", "owner", "boss@example.com", "reviewer")
        with pytest.raises(ValueError, match="remove yourself"):
            roles.remove_user(conn, "boss@example.com", "owner", "boss@example.com")
        with pytest.raises(ValueError, match="full e-mail"):
            roles.set_role(conn, "boss@example.com", "owner", "not-an-email", "reviewer")


def test_app_role_cannot_change_data_or_rewrite_audit(url):
    with psycopg.connect(url) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS gold.t_guard (x int)")
        conn.commit()
        conn.execute("SET ROLE if_app")
        conn.execute("INSERT INTO audit.app_events (user_email, role, event) VALUES ('a@b.c', 'owner', 'test')")
        for stmt in ("INSERT INTO gold.t_guard VALUES (1)",
                     "UPDATE audit.app_events SET event = 'tampered'",
                     "DELETE FROM audit.app_events",
                     "DELETE FROM audit.query_log",
                     "CREATE TABLE gold.t_new (x int)",
                     "UPDATE ops.reconciliation SET value_a = 0"):
            with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
                conn.execute(stmt)
        conn.execute("RESET ROLE")


def test_readonly_role_reads_gold_only(url):
    with psycopg.connect(url) as conn:
        conn.execute("SET ROLE if_readonly")
        conn.execute("SELECT count(*) FROM gold.t_guard")
        for stmt in ("SELECT count(*) FROM bronze.revenue_invoices", "SELECT count(*) FROM audit.app_users",
                     "SELECT count(*) FROM ops.pipeline_runs"):
            with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
                conn.execute(stmt)
