# Sign-in, roles and sharing

**How users log in:** with their Google account (Streamlit's built-in OpenID Connect: `st.login`). There are no passwords to manage and no shared accounts. Interviewers get a link and either sign in with Google or choose **Look around as a guest**.

**What they can do** depends on their role, stored in `audit.app_users`:

| Role | Can |
|---|---|
| **Reviewer** (default for anyone who signs in) | See everything: metrics, receipts, the SQL, "run it yourself", data quality, lineage, reconciliation, the SQL sandbox |
| **Preparer** | + upload a month, acknowledge reconciliation differences, approve a month |
| **Owner** | + add people and change roles (Users & activity page) |

- **First owner:** whoever signs in first with an e-mail in the `OWNER_EMAILS` setting.
- **Everyone else:** starts as a reviewer until an owner promotes them.

## Guests
The sign-in screen also offers **Look around as a guest**: a read-only Reviewer session with no Google account.

![The sign-in screen with the guest option](images/sign-in.png)

- **Why:** a portfolio link is opened by people who won't sign in, and while the Google app is in "Testing", only listed test users can. A guest still sees everything that matters: metrics, receipts, the SQL, "run it yourself", data quality, lineage and reconciliation.
- **What a guest can't do:** upload, acknowledge, approve or manage users. A guest is an ordinary `reviewer`, so the same three layers below apply; nothing new is trusted.
- **Audit:** each guest visit is logged as a `guest_visit` event, and their metric queries are logged as user `guest`.
- **Turning it off:** set `GUEST_ACCESS = false` at the top of the Streamlit secrets.

## Three layers of enforcement
1. **Navigation:** the Upload and Admin pages only appear for roles that can use them.
2. **The page itself:** every page that changes something checks the role again (`auth.require(...)`), so a hidden page can't be reached by URL.
3. **The database:**
   - The app reads in a read-only transaction as `if_app`, and writes as `if_app`. That role can read the layers, add audit events, acknowledge differences and add approvals, but it **can't change data and can't edit or delete the audit trail**.
   - "Run it yourself" and the SQL sandbox run as `if_readonly`, which reads **gold only**.
   - Approving with open differences and no reason is refused by a CHECK constraint.

   Tested in `tests/integration/test_roles.py`.

**Audit trail:** sign-ins, uploads, acknowledgements, approvals and role changes go to `audit.app_events`. Every metric query goes to `audit.query_log`, with its exact SQL. Owners see both on the Users & activity page.

## Local mode
Without an `[auth]` section in `.streamlit/secrets.toml`, the app runs in **local mode**:
- there is no sign-in
- you are your Mac user
- your role comes from `INSIGHTFLOW_ROLE` (default `owner`)

The sidebar says "Local mode", so a screenshot never passes off local mode as the secured app. To try another role locally:
```bash
INSIGHTFLOW_ROLE=reviewer make app
```

## Setting up Google sign-in (owner action, ~10 minutes, needed for the hosted demo)
1. Go to Google Cloud Console → **APIs & Services** → **OAuth consent screen**. Choose **External**, fill in the app name and your e-mail, and add yourself as a test user. While the app is in "Testing", only listed test users can sign in. Add interviewers' e-mails, or publish the app.
2. Go to **Credentials** → **Create credentials** → **OAuth client ID** → **Web application**. Add authorised redirect URIs:
   - `http://localhost:8501/oauth2callback` (local)
   - `https://<your-app>.streamlit.app/oauth2callback` (hosted, after M6)
3. Copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` and fill in:
   - `client_id` and `client_secret`
   - a random `cookie_secret`
   - your e-mail in `OWNER_EMAILS`

   The file is gitignored. Never commit it or paste it into chat.
4. Run `make app`, click **Sign in with Google**, and you'll land as the owner.

**Status:** sign-in is built and the role logic is tested. A real Google sign-in hasn't been run yet, because it needs your Google Cloud OAuth client (step 2).
