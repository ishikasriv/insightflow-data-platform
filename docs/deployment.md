# Deployment: the hosted demo

**Shape:** Streamlit Community Cloud runs the app, Supabase runs Postgres, and GitHub Actions seeds the database and keeps it awake. All three are free tiers. No secret is in the repo: each one lives in the secret store of the platform that uses it.

```mermaid
flowchart LR
  U[Interviewer's browser] -->|Google sign-in| S[Streamlit Community Cloud<br/>app/streamlit_app.py]
  S -->|session pooler, TLS<br/>SET ROLE if_app / if_readonly| DB[(Supabase Postgres<br/>bronze · silver · gold · ops · audit)]
  GH[GitHub Actions] -->|CI: fresh Postgres 17 on every push| CI[(throwaway DB)]
  GH -->|Seed hosted database: manual| DB
  GH -->|Keep awake: twice a week| DB
  G[Google OAuth] -.-> S
```

| Piece | Where | Secret it needs (stored in) |
|---|---|---|
| App | Streamlit Community Cloud, from this GitHub repo, branch `main`, file `app/streamlit_app.py`, Python 3.12 | `DATABASE_URL`, `OWNER_EMAILS`, `[auth]` (Streamlit app → Settings → Secrets) |
| Database | Supabase (Postgres 17) | its password (your password manager) |
| Seeding and keep-alive | GitHub Actions: `seed-hosted.yml`, `keep-alive.yml` | `SUPABASE_DB_URL` (GitHub repo → Settings → Secrets and variables → Actions) |
| Sign-in | Google Cloud OAuth client | client ID and secret (in the Streamlit secrets) |

## Why these choices
- **Supabase's session pooler, not the direct connection or the transaction pooler.** The direct connection is IPv6-only on the free tier, and neither Streamlit Cloud nor GitHub runners reliably reach IPv6. The transaction pooler (port 6543) hands each statement to whichever server connection is free, which breaks `SET ROLE` inside a transaction, the pipeline's advisory lock and prepared statements. The session pooler (port 5432) keeps one server connection per client session, so the app behaves exactly as it does locally.
- **Supabase's `postgres` login isn't a superuser.** Two things follow:
  - **Migration 008** grants it membership of the three group roles. Without it, every `SET ROLE if_app` would be refused.
  - **Migration 007 was amended** to drop a grant on `information_schema` that only a superuser can make. That grant was redundant: those tables are already readable by everyone.

  Both were found by running the whole pipeline and all 75 tests on a local server where the login is a non-superuser with `CREATEROLE`, the same setup as Supabase. See "Rehearsal" below.
- **Our schemas aren't exposed by Supabase's REST API.** Supabase's auto-generated API serves only the schemas listed under Settings → API (by default `public`). `bronze`, `silver`, `gold`, `ops` and `audit` are not in that list. Keep it that way: the app is the only way in.

## Steps (owner, about 30 minutes)
1. **Supabase project.** Go to supabase.com → New project. Choose **East US (North Virginia)**: Streamlit Community Cloud runs apps in the US, and every page's queries go from there to the database, so the database's region matters more than where viewers are and a strong database password, saved in your password manager. When it's ready: **Connect** → **Session pooler** → copy the URI and add `?sslmode=require`. It looks like:
   `postgresql://postgres.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require`
2. **Give GitHub the URL.** In a terminal in this folder, run the line below and paste the URI when asked. It never appears in the repo or the chat.
   ```bash
   gh secret set SUPABASE_DB_URL
   ```
3. **Seed the database.** GitHub only offers the "Run workflow" button for workflows on the default branch, so merge the M1–M6 pull requests into `main` first. Then:
   ```bash
   gh workflow run seed-hosted.yml
   ```
   It applies the migrations, runs the backfill (Jul 2024–Aug 2026) through the full pipeline, and stores the benchmark result (35 of 35 cases; the 3 September cases wait for the September upload). September is left for the Upload demo. Re-running is safe: files already loaded are skipped.
4. **Google OAuth client.** Follow [auth-and-sharing.md](auth-and-sharing.md) step 1–2. Add the redirect URI `https://<your-subdomain>.streamlit.app/oauth2callback`.
5. **Streamlit Community Cloud.** Go to share.streamlit.io and sign in with GitHub, allowing access to private repos. **Create app** → this repo, branch `main`, main file `app/streamlit_app.py`, a custom subdomain (e.g. `insightflow-data-platform`). Under **Advanced settings**:
   - **Python:** 3.12. The project requires it.
   - **Secrets:** paste the contents of `.streamlit/secrets.toml.example` with real values:
     - `DATABASE_URL`: the same session-pooler URI
     - `OWNER_EMAILS`: your Google address
     - `redirect_uri`: the hosted callback
     - `cookie_secret`: a fresh random string
     - the Google client ID and secret
     - optional, for AI questions: `GROQ_API_KEY`, above the `[auth]` heading (see [ai.md](ai.md))

   Community Cloud installs from `uv.lock`, the first dependency file it looks for, so it gets the same versions as CI.
6. **Check it.** Open the URL and sign in with Google. You should land as owner. Then check:
   - **Home:** quality 99.4% (58 of 59), metric accuracy 35 of 35, one open difference (APAC, Aug 2026). The same numbers CI reports.
   - **Metrics:** pick any KPI, click **Run it yourself**; it should say the numbers match.
   - **Upload a month:** "Use the sample September 2026 files" → **Load and run the pipeline**. Reconciliation then shows September.
7. **Share it.** In the Streamlit app's Share settings, let anyone view. Google sign-in is the real gate, and newcomers are read-only reviewers. In Google Cloud, either add interviewers as test users (while the consent screen is in Testing) or publish the consent screen. The app asks only for `openid email profile`, which doesn't need Google's verification.

## What went wrong on the first deploy, and the fixes
The first live deploy (2026-12-05/06) hit eight problems. Each fix is in the repo, so a redeploy shouldn't meet them again:

| Symptom | Cause | Fix |
|---|---|---|
| Seed: `invalid sslmode value: "require "` | A trailing space copied with the database URL | Re-set the secret; the secrets checker now flags spaces |
| Seed: `password authentication failed` | The password in the URL didn't match the project | New project with a letters-and-numbers password |
| Slow pages (planned) | First project was in Sydney, far from Streamlit's US servers | Rebuilt in East US before anything was loaded |
| Streamlit: "Invalid format: please enter valid TOML" | An invisible U+2028 line separator copied from Google's console into the client ID | `scripts/check_secrets.py` finds it; run it before pasting |
| Sign-in: "Internal Server Error" before reaching Google | Streamlit 1.67's sign-in needs `httpx`, which wasn't installed | Depend on `streamlit[auth]` |
| "Can't reach the database", even with the right URL | The connection pool was cached for the whole process and created before the secret existed, so it pointed at localhost | One pool per address (`app/lib.py`); the error now names the host it tried |
| After sign-in: `PoolTimeout`, log shows `host: 'localhost'` | `DATABASE_URL` was pasted below the `[auth]` heading, so it became part of the sign-in settings | The app now stops with a plain message saying where the line must go |
| Google: `Error 400: redirect_uri_mismatch` | The app's `/oauth2callback` address wasn't in the OAuth client's redirect URIs | Add it exactly, no trailing `/` |

### Checking secrets before pasting them
Fill in `.streamlit/hosted-secrets.toml` (gitignored), then:
```bash
uv run python scripts/check_secrets.py
```
It prints only problems and line numbers, never values. When it says OK, copy the whole file into Streamlit → app Settings → Secrets, replacing everything there, and reboot the app.

### Adding AI questions to a running deploy (M7)
1. Re-run the seed workflow once, which applies migration 009 (`audit.ai_log`). Files already loaded are skipped:
   ```bash
   gh workflow run seed-hosted.yml
   ```
   Without the migration, the Ask page still answers but can't log questions or enforce the daily cap.
2. In Streamlit Cloud → app → **Settings** → **Secrets**, add `GROQ_API_KEY = "gsk_..."` on its own line **above** `[auth]`, and save. Check the file first with `uv run python scripts/check_secrets.py`.

## Running costs and limits
- **Cost:** £0. The free tiers are enough for ~30k rows and a handful of viewers.
- **Supabase pausing:** free projects pause after about a week without activity. a paused project refuses connections (`tenant/user … not found`) and the app hangs.
  - **It happened once.** The first `keep-alive.yml` made one read twice a week. It succeeded on 15 December 2026, and the project was paused by the 17th.
  - **Now:** `keep-alive.yml` makes three reads, four times a day. Supabase's docs say "a few user requests to the database each day" is typically enough, but give no exact number and don't say whether scheduled jobs count. So this lowers the risk; only a paid plan removes it.
  - **If it's paused:** Supabase dashboard → the project → **Restore project**, and wait a few minutes. The data is kept. Supabase emails the owner about a week before pausing, and the keep-alive job fails once it's paused.
  - **Before an interview:** open the app as a guest the day before, and again a few minutes before.
- **Community Cloud memory:** limited. The heaviest thing the app does is the Upload page running dbt in-process; that's fine at this size, and the move-out path is in [scaling.md](scaling.md).
- **Groq free tier:** about 30 requests a minute and 1,000 a day for `openai/gpt-oss-120b`; each question uses two. The app caps questions per session (15) and per day (`AI_DAILY_LIMIT`).
- **Cold start:** an app nobody opened for a while sleeps; the first visit wakes it in under a minute.

## Rehearsal: proving it works on a non-superuser login
Before any hosted deploy, the setup was rehearsed locally:
1. A throwaway Postgres server was started where the login `postgres` has `CREATEROLE CREATEDB` but no superuser (Supabase's setup).
2. Migrations, backfill pipeline, September load and benchmark ran as that login: **99.4% (58 of 59), benchmark 38 of 38**.
3. Role checks passed:
   - `if_app` reads gold and is refused when it tries to delete audit rows.
   - `if_readonly` can't see `ops`.
4. The full test suite passed against that server: **75 passed**.

This caught the two non-superuser problems above before they could fail in front of anyone.

## Rollback
- **App:** Community Cloud deploys from `main`. Revert the commit, or point the app at an earlier branch.
- **Database:** the layers are rebuilt from bronze by dbt, and bronze from the generated files. To start over: delete the Supabase project's schemas (or the project) and run step 3 again.
