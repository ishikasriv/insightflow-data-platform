"""Roles and permissions.

Three roles, each including the one below it:
  reviewer  read everything: metrics, receipts, SQL, quality, lineage, reconciliation
  preparer  + upload a month, acknowledge reconciliation differences, approve a month
  owner     + manage users and roles (Admin page)

Who gets which role:
  * listed in audit.app_users -> that role
  * an e-mail in OWNER_EMAILS (setting / secret) on first sign-in -> owner (recorded in app_users)
  * anyone else who signs in -> reviewer (recorded in app_users, so an owner can promote them)
"""
from __future__ import annotations

import psycopg
from psycopg.types.json import Jsonb

ROLES = ("reviewer", "preparer", "owner")
RANK = {r: i for i, r in enumerate(ROLES)}

PERMISSIONS = {
    "view": "reviewer",
    "upload": "preparer",
    "acknowledge": "preparer",
    "approve": "preparer",
    "manage_users": "owner",
}


def can(role: str, action: str) -> bool:
    return RANK.get(role, -1) >= RANK[PERMISSIONS[action]]


def normalise(email: str) -> str:
    return (email or "").strip().lower()


def resolve_role(conn: psycopg.Connection, email: str, owner_emails: set[str] | frozenset[str] = frozenset()) -> str:
    """Role for a signed-in e-mail, provisioning first-time users (see module docstring)."""
    email = normalise(email)
    if not email:
        raise ValueError("No e-mail address for the signed-in user.")
    row = conn.execute("SELECT role FROM audit.app_users WHERE email = %s", (email,)).fetchone()
    if row:
        return row[0]
    role = "owner" if email in {normalise(e) for e in owner_emails} else "reviewer"
    conn.execute("""INSERT INTO audit.app_users (email, role, added_by) VALUES (%s, %s, 'first sign-in')
                    ON CONFLICT (email) DO NOTHING""", (email, role))
    log_event(conn, email, role, "user_provisioned", {"role": role})
    return role


def set_role(conn: psycopg.Connection, by_email: str, by_role: str, email: str, role: str) -> None:
    if not can(by_role, "manage_users"):
        raise PermissionError("Only an owner can change roles.")
    if role not in ROLES:
        raise ValueError(f"Unknown role {role}. Use one of: {', '.join(ROLES)}.")
    email = normalise(email)
    if "@" not in email:
        raise ValueError("Enter a full e-mail address.")
    if email == normalise(by_email) and role != "owner" and _owner_count(conn) <= 1:
        raise ValueError("You're the only owner. Make someone else an owner first.")
    conn.execute("""INSERT INTO audit.app_users (email, role, added_by) VALUES (%s, %s, %s)
                    ON CONFLICT (email) DO UPDATE SET role = excluded.role""", (email, role, normalise(by_email)))
    log_event(conn, by_email, by_role, "role_change", {"email": email, "role": role})


def remove_user(conn: psycopg.Connection, by_email: str, by_role: str, email: str) -> None:
    if not can(by_role, "manage_users"):
        raise PermissionError("Only an owner can remove users.")
    email = normalise(email)
    if email == normalise(by_email):
        raise ValueError("You can't remove yourself.")
    conn.execute("DELETE FROM audit.app_users WHERE email = %s", (email,))
    log_event(conn, by_email, by_role, "user_removed", {"email": email})


def log_event(conn: psycopg.Connection, email: str, role: str, event: str, detail: dict | None = None) -> None:
    conn.execute("INSERT INTO audit.app_events (user_email, role, event, detail) VALUES (%s, %s, %s, %s)",
                 (normalise(email) or email, role, event, Jsonb(detail or {})))


def _owner_count(conn: psycopg.Connection) -> int:
    return conn.execute("SELECT count(*) FROM audit.app_users WHERE role = 'owner'").fetchone()[0]
