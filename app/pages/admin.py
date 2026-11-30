import auth
import lib
import streamlit as st

from insightflow.auth import roles

v = auth.require("manage_users")
lib.page_header("Users & activity", "Who can use the platform, with which role, and what they've done. "
                                    "Reviewers read; Preparers also upload, acknowledge and approve; Owners also "
                                    "manage users.")

st.subheader("Users")
users = lib.query("""SELECT email, role, added_by AS "added by", to_char(added_at, 'YYYY-MM-DD HH24:MI') AS added
                     FROM audit.app_users ORDER BY CASE role WHEN 'owner' THEN 0 WHEN 'preparer' THEN 1 ELSE 2 END,
                              email""")
st.dataframe(users, hide_index=True, width="stretch")
if users.empty:
    st.caption("No users yet. People are added the first time they sign in (as reviewers), or here.")

c1, c2 = st.columns(2)
with c1, st.form("set_role", clear_on_submit=True):
    st.markdown("**Add a user or change a role**")
    email = st.text_input("E-mail (their Google account)")
    role = st.selectbox("Role", list(roles.ROLES), index=0)
    if st.form_submit_button("Save"):
        try:
            with lib.as_app() as conn:
                roles.set_role(conn, v.email, v.role, email, role)
            st.success(f"{email.strip().lower()} is now {role}.")
            st.rerun()
        except (ValueError, PermissionError) as e:
            st.error(str(e))
with c2, st.form("remove"):
    st.markdown("**Remove a user**")
    who = st.selectbox("User", users.email.tolist() if not users.empty else [])
    if st.form_submit_button("Remove") and who:
        try:
            with lib.as_app() as conn:
                roles.remove_user(conn, v.email, v.role, who)
            st.success(f"Removed {who}. They'd come back as a reviewer if they sign in again.")
            st.rerun()
        except (ValueError, PermissionError) as e:
            st.error(str(e))

st.subheader("Recent activity")
st.dataframe(lib.query("""SELECT to_char(at, 'YYYY-MM-DD HH24:MI:SS') AS at, user_email AS "user", role, event,
                                 detail::text AS detail
                          FROM audit.app_events ORDER BY at DESC LIMIT 200"""),
             hide_index=True, width="stretch")
st.caption("Append-only: the app's database role can add events but never change or delete them.")

st.subheader("Recent metric queries")
st.dataframe(lib.query("""SELECT to_char(created_at, 'YYYY-MM-DD HH24:MI:SS') AS at, user_email AS "user", metric_id,
                                 request->>'purpose' AS part, value, rows_used, duration_ms AS ms,
                                 catalogue_version AS catalogue
                          FROM audit.query_log ORDER BY created_at DESC LIMIT 100"""),
             hide_index=True, width="stretch")
