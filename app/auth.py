"""Who is using the app, and what they may do.

Hosted (an [auth] section in Streamlit secrets): visitors sign in with Google (Streamlit's built-in
OIDC: st.login / st.user / st.logout). Their role comes from audit.app_users; first-time users are
provisioned as reviewers, or as owners if listed in OWNER_EMAILS.

Guests: the sign-in screen also offers "Look around as a guest", a read-only Reviewer session with no
Google account, so a portfolio visitor never meets a sign-in wall. Set GUEST_ACCESS = false to turn it off.

Local (no [auth] secrets): no sign-in; you are the OS user with role INSIGHTFLOW_ROLE (default owner).
The sidebar says so, so a screenshot never pretends local mode is the secured app.
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass

import lib
import streamlit as st

from insightflow.auth import roles


@dataclass(frozen=True)
class Viewer:
    email: str
    name: str
    role: str
    mode: str          # "google" | "guest" | "local"

    def can(self, action: str) -> bool:
        return roles.can(self.role, action)


def _auth_configured() -> bool:
    try:
        return "auth" in st.secrets
    except FileNotFoundError:
        return False


def _owner_emails() -> set[str]:
    raw = os.environ.get("OWNER_EMAILS", "")
    try:
        raw = st.secrets.get("OWNER_EMAILS", raw)
    except FileNotFoundError:
        pass
    return {e.strip().lower() for e in str(raw).split(",") if e.strip()}


def guests_allowed() -> bool:
    """Guests are on unless the GUEST_ACCESS secret says false."""
    try:
        value = st.secrets.get("GUEST_ACCESS", True)
    except FileNotFoundError:
        value = True
    return str(value).strip().lower() not in ("false", "0", "no", "off")


GUEST = Viewer("guest", "Guest", "reviewer", "guest")


def _start_guest() -> None:
    st.session_state["_guest"] = True
    try:
        with lib.as_app() as conn:
            roles.log_event(conn, GUEST.email, GUEST.role, "guest_visit", {})
    except Exception as e:  # noqa: BLE001 - a failed audit row must not block a read-only visit
        print(f"guest_visit not logged: {e}", file=sys.stderr)


def _leave_guest() -> None:
    st.session_state.pop("_guest", None)
    st.login("google")


def viewer() -> Viewer:
    """The current viewer; shows the sign-in screen and stops the page if nobody is signed in."""
    if not _auth_configured():
        role = os.environ.get("INSIGHTFLOW_ROLE", "owner")
        return Viewer(lib.user(), lib.user(), role if role in roles.ROLES else "reviewer", "local")

    if not st.user.is_logged_in:
        if st.session_state.get("_guest") and guests_allowed():
            return GUEST
        st.title("InsightFlow Data Platform")
        st.markdown("Verified finance metrics with the SQL behind every number, built on Postgres "
                    "(bronze, silver, gold), dbt data-quality checks and sample data.")
        st.button("Sign in with Google", type="primary", on_click=st.login, args=("google",))
        if guests_allowed():
            st.button("Look around as a guest", on_click=_start_guest)
            st.caption("A guest sees everything read-only: metrics, the SQL behind them, data quality and "
                       "lineage. Uploading and approving need a signed-in preparer.")
        else:
            st.caption("New visitors get read-only (Reviewer) access. An owner can grant more.")
        st.stop()

    email = roles.normalise(st.user.email or "")
    cached = st.session_state.get("_viewer")
    if cached and cached.email == email:
        return cached
    with lib.as_app() as conn:
        role = roles.resolve_role(conn, email, _owner_emails())
        roles.log_event(conn, email, role, "sign_in", {})
    v = Viewer(email, st.user.name or email, role, "google")
    st.session_state["_viewer"] = v
    return v


def sidebar(v: Viewer) -> None:
    with st.sidebar:
        st.markdown(f"**{v.name}**")
        st.caption(f"{v.email} · role: **{v.role}**")
        if v.mode == "google":
            st.button("Sign out", on_click=st.logout)
        elif v.mode == "guest":
            st.caption("👀 Guest: read-only, nothing you do here is saved to an account.")
            st.button("Sign in with Google", on_click=_leave_guest)
        else:
            st.caption("🔓 Local mode: sign-in is off (no `[auth]` secrets). Role from INSIGHTFLOW_ROLE.")


def require(action: str) -> Viewer:
    """Stop the page with a clear message unless the viewer may do `action`."""
    v = viewer()
    if not v.can(action):
        st.warning(f"Your role ({v.role}) can't do this. Ask an owner for {roles.PERMISSIONS[action]} access.")
        st.stop()
    return v
