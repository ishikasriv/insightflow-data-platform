# Security Architecture — InsightFlow AI v1

**Phase:** 6 · **Status:** Draft · **Date:** 2026-11-25
**Context:** customers upload sensitive financial data to a new vendor (risk A6). Security is a precondition for acquisition, not a later hardening task.

## 1. Security principles
1. **Isolation by default.** Every byte of customer data is scoped to one workspace at every layer.
2. **Least data to the model.** The LLM sees schema, bounded samples and aggregates, never full tables.
3. **Nothing generated is executed.** LLM output is validated data, never code or SQL.
4. **Everything is attributable.** There is an append-only audit trail for data, definitions, answers and sharing.
5. **Secure defaults.** Links expire, files are private, and roles are least-privilege.

## 2. Threat model (STRIDE summary)

| Threat | Example | Mitigation |
|---|---|---|
| **Spoofing** | Stolen session; guessed review link | Managed auth with secure session handling; review links are 128-bit random tokens (stored hashed), expiring and revocable; optional reviewer sign-in |
| **Tampering** | Altered upload; modified pack after approval | Checksums on uploads; approved pack versions are immutable; audit events are append-only |
| **Repudiation** | "I didn't approve that catalogue" | Approvals record user + timestamp in the audit log |
| **Information disclosure** | Cross-tenant data leak; financial values in logs | Postgres RLS; per-workspace storage paths; per-request DuckDB scoped to workspace files; no financial values in logs or errors |
| **Denial of service** | Huge file; expensive query | File size and row limits; query timeouts and memory caps; rate limits per user and workspace |
| **Elevation of privilege** | Reviewer accessing uploads; prompt injection | Server-side role checks; reviewer API subset; LLM output never executed |

## 3. Controls

### 3.1 Identity & access
- Authentication through Supabase Auth (email + password with strong-password policy, or magic link). MFA is offered (P1: enforce for Owners).
- Roles: **Owner** (all, plus members and settings) · **Preparer** (data, mappings, catalogue, packs) · **Reviewer** (approved packs, receipts, follow-ups, flags).
- Authorisation is enforced in the API (FastAPI dependencies) **and** at the database (RLS). The frontend hides controls but is never trusted.

### 3.2 Tenant isolation
- Every metadata row carries `workspace_id`. RLS policies restrict reads and writes to members of that workspace. The API's service role is used only in audited system paths.
- Storage layout: `/{workspace_id}/raw/…` and `/{workspace_id}/parquet/…`. Buckets are private, accessed via short-lived signed URLs or the backend only.
- Query execution: a fresh in-memory DuckDB connection attaches only the resolved Parquet paths for that workspace. External file and network access and extension installation are disabled.
- **Automated test:** cross-workspace access attempts (API, storage, query) must fail. This is a release criterion.

### 3.3 File handling
- Allowed types: `.xlsx`, `.csv`. Validated by extension **and** magic bytes. Size cap (50 MB, to be tuned) and row cap.
- `.xlsx` is parsed with read-only, `data_only` mode (cached values). Macros, external links and embedded objects are never executed. `.xlsm`/`.xls` are rejected.
- **CSV/formula injection:** any exported text beginning with `= + - @` is escaped. v1 exports PDF only, but the rule is established now.
- Raw files are retained per workspace policy (default: until deleted). Users can delete uploads, and deletion cascades to Parquet and derived caches.

### 3.4 LLM data handling
- Data sent to the model: column names, types, ≤ 20 sample values per column (mapping only), dimension member names, aggregated results, the question.
- The provider is accessed under commercial API terms. **Verify the current data-retention and no-training terms for the chosen provider before launch**, record them on a public security page, and record whether zero-data-retention options are needed for target customers.
- Model output is treated as untrusted: schema-validated, escaped on render, never executed.

### 3.5 Secrets & configuration
- All secrets live in environment variables or the platform secret manager. `.env.example` lists variable names only. Pre-commit secret scanning (e.g. gitleaks).
- Separate keys per environment. Service-role keys are never exposed to the browser.

### 3.6 Transport & storage
- HTTPS everywhere (HSTS). Encryption at rest is provided by the managed Postgres and storage.
- Security headers: CSP (no inline scripts), X-Frame-Options/frame-ancestors, Referrer-Policy, X-Content-Type-Options.

### 3.7 Audit & monitoring
- `audit_events` is append-only. The DB role has no UPDATE/DELETE; deletion requests are recorded as new events.
- Events covered: upload, mapping approval, catalogue approval, question/plan/run, pack approval, link create/revoke/open, PDF export, member changes, deletions.
- Alerts on unusual volumes (e.g. many link opens, repeated auth failures).

### 3.8 Application security
- OWASP ASVS L1 as the baseline checklist; dependency scanning (Dependabot / pip-audit / npm audit).
- Rate limiting on auth, upload, ask and link endpoints.
- Input validation via Pydantic on all endpoints.

## 4. Privacy & data lifecycle
- Workspace deletion removes metadata, files, Parquet and exports within a defined window. Audit records are kept in minimal form (no financial values) for a defined period.
- Phase 3 research data: anonymised participant IDs; no real financial data collected (see `research/customer-discovery.md` §14).
- Compliance (SOC 2, GDPR DPA) is **not claimed** for the MVP. Document the controls now so a later audit is feasible.

## 5. Security review checklist (release criterion)
- [ ] Cross-tenant isolation tests pass (API, storage, query)
- [ ] Role matrix tests pass (Reviewer cannot reach Preparer endpoints)
- [ ] Malicious file tests (macro xlsx, zip bomb, huge CSV, formula injection strings) handled
- [ ] Prompt-injection test cases in the benchmark produce no execution, data leak or unreceipted number
- [ ] Review link expiry and revocation verified
- [ ] No secrets in the repo; `.env.example` present
- [ ] Logs contain no financial values
- [ ] Dependency scan: no known critical vulnerabilities
