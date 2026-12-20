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
        import theme
        _, mid, _ = st.columns([1, 2.4, 1])
        with mid, st.container(border=True):
            st.image(theme.MARK, width=64)
            st.html('<div class="if-eyebrow">InsightFlow AI</div>')
            st.title("InsightFlow Data Platform")
            st.markdown("Verified finance metrics with the SQL behind every number, built on Postgres "
                        "(bronze, silver, gold), dbt data-quality checks and sample data.")
            st.html('<div class="if-hero-points">'
                    '<span class="if-chip">Medallion layers</span><span class="if-chip">dbt quality checks</span>'
                    '<span class="if-chip">SQL behind every metric</span>'
                    '<span class="if-chip">Ask in plain English</span></div>')
            st.button("Sign in with Google", type="primary", icon=":material/login:", on_click=st.login,
                      args=("google",))
            if guests_allowed():
                st.button("Look around as a guest", icon=":material/visibility:", on_click=_start_guest)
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


MODE_NOTES = {
    "google": "Signed in with Google",
    "guest": "Guest · read-only, nothing is saved to an account",
    "local": "Local mode · sign-in is off (no [auth] secrets), role from INSIGHTFLOW_ROLE",
}


def _initials(name: str) -> str:
    parts = [p for p in name.replace(".", " ").replace("@", " ").split() if p[:1].isalnum()]
    return "".join(p[0] for p in parts[:2]).upper() or "?"


def sidebar(v: Viewer) -> None:
    """A glass profile card at the bottom of the menu: avatar, name, email, role badge, how they got in."""
    from html import escape
    with st.sidebar:
        st.html(f"""
<div class="if-profile">
  <div class="if-profile-top">
    <div class="if-avatar">{escape(_initials(v.name))}</div>
    <div class="if-profile-who">
      <div class="if-profile-name">{escape(v.name)}</div>
      <div class="if-profile-email">{escape(v.email if "@" in v.email else "")}</div>
    </div>
    <span class="if-role if-role-{escape(v.role)}">{escape(v.role)}</span>
  </div>
  <div class="if-profile-note if-mode-{escape(v.mode)}">{escape(MODE_NOTES.get(v.mode, ""))}</div>
</div>""")
        if v.mode == "google":
            st.button("Sign out", icon=":material/logout:", on_click=st.logout, width="stretch")
        elif v.mode == "guest":
            st.button("Sign in with Google", icon=":material/login:", on_click=_leave_guest, type="primary",
                      width="stretch")


def require(action: str) -> Viewer:
    """Stop the page with a clear message unless the viewer may do `action`."""
    v = viewer()
    if not v.can(action):
        st.warning(f"Your role ({v.role}) can't do this. Ask an owner for {roles.PERMISSIONS[action]} access.")
        st.stop()
    return v
