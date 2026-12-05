-- M6: let the login that runs the migrations switch to the three group roles.
--
-- Locally (Postgres.app, CI) that login is a superuser, which can SET ROLE to anything, so this
-- changes nothing there. On Supabase the `postgres` login is NOT a superuser: since Postgres 16,
-- creating a role only gives its creator the ADMIN option, not the right to SET ROLE to it.
-- Without this grant every `SET LOCAL ROLE if_app` in the app would fail on the hosted database.
GRANT if_pipeline, if_app, if_readonly TO CURRENT_USER;
