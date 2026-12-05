"""Who is using the app, and what they may do.

Hosted (an [auth] section in Streamlit secrets): visitors sign in with Google (Streamlit's built-in
OIDC: st.login / st.user / st.logout). Their role comes from audit.app_users; first-time users are
provisioned as reviewers, or as owners if listed in OWNER_EMAILS.

Local (no [auth] secrets): no sign-in; you are the OS user with role INSIGHTFLOW_ROLE (default owner).
The sidebar says so, so a screenshot never pretends local mode is the secured app.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

import lib
import streamlit as st

from insightflow.auth import roles


@dataclass(frozen=True)
class Viewer:
    email: str
    name: str
    role: str
    mode: str          # "google" | "local"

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


def viewer() -> Viewer:
    """The current viewer; shows the sign-in screen and stops the page if nobody is signed in."""
    if not _auth_configured():
        role = os.environ.get("INSIGHTFLOW_ROLE", "owner")
        return Viewer(lib.user(), lib.user(), role if role in roles.ROLES else "reviewer", "local")

    if not st.user.is_logged_in:
        st.title("InsightFlow Data Platform")
        st.markdown("Verified finance metrics with the SQL behind every number. Sign in to continue.")
        st.button("Sign in with Google", type="primary", on_click=st.login, args=("google",))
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
        else:
            st.caption("🔓 Local mode: sign-in is off (no `[auth]` secrets). Role from INSIGHTFLOW_ROLE.")


def require(action: str) -> Viewer:
    """Stop the page with a clear message unless the viewer may do `action`."""
    v = viewer()
    if not v.can(action):
        st.warning(f"Your role ({v.role}) can't do this. Ask an owner for {roles.PERMISSIONS[action]} access.")
        st.stop()
    return v
