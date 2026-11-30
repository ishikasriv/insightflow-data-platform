# Product Requirements Document — InsightFlow AI v1 (MVP)

**Phase:** 5 · **Status:** Draft for product-owner approval · **Date:** 2026-11-25 (revised for DEC-019 to DEC-022) · **Owner:** Product owner
**Related:** `product/feature-prioritisation.md` (P0 scope), `product/personas.md`, `product/user-journeys.md`, `architecture/*`, `decision-log.md`

> Written while discovery interviews run in parallel. Requirements tied to untested assumptions are tagged **[A#]** and must be re-checked at the Phase 3 checkpoint.

---

## 1. Problem statement
Mid-market finance teams without a BI developer produce monthly performance reporting by hand, from spreadsheet exports. Typically, several people each produce one report (revenue, operations, discounts, margins), and one person collates them into the CFO report. That collation is the most time-consuming step. Each month they rebuild variance analysis, metric definitions drift between files, and CFO follow-up questions trigger slow rework. Enterprise AI-BI tools need a governed semantic model before their answers are reliable. General AI tools answer once, with no persistent definitions or traceability. As a result, finance teams spend too long producing numbers that leadership cannot easily verify.

## 2. Goals
| # | Goal | Measure (target, to be tested) |
|---|---|---|
| G1 | Cut the time to collate source reports into the monthly CFO report | ≥ 50% reduction in self-reported time vs current process (prototype/pilot) |
| G2 | Make every number traceable | 100% of displayed numbers have a receipt; 0 unsupported numbers in the benchmark |
| G3 | Answer finance questions accurately | ≥ 98% numerical accuracy on supported benchmark questions |
| G4 | Make reporting repeatable | ≥ 70% of piloting workspaces complete a second-month refresh |
| G5 | Give the CFO a fast, trusted review | Median "trust" rating ≥ 4/5 in reviewer tests |

## 3. Non-goals (v1)
- Not a general "chat with any spreadsheet" tool (DEC-004).
- No live Power BI connector (DEC-003). **PBIP export is in v1 (DEC-021).** No live data connectors or scheduled refresh.
- No summarised or pivoted report ingestion: v1 needs row-level data (DEC-019). No contributor logins: one Preparer collects (DEC-019).
- No free-form user-authored formulas. Added metrics use a closed set of formula types (DEC-022, proposed).
- No budgeting, forecasting or planning workflows.
- No PDF/OCR ingestion, no .xls/.xlsm.
- No RLS, SSO or granular permissions beyond Preparer/Reviewer.
- Not a replacement for the accounting system or the close process.

## 4. Personas and JTBD
- **Preparer** (Finance Manager / FP&A Analyst, primary) and **Reviewer** (CFO, secondary). See `product/personas.md`.
- JTBD 1–6 in `strategy/product-strategy.md` §6.

## 5. Core concepts (glossary)
| Term | Definition |
|---|---|
| **Workspace** | One company's isolated space: data, catalogue, packs, members |
| **Source report** | A recurring monthly row-level file type (e.g. Revenue, Operations, Discounts, Margins, Budget) with a named owner, an expected layout and approved mappings (DEC-019) |
| **Dataset** | The stored, mapped data from a source report, made up of monthly **uploads** |
| **Collection tracker** | This month's status per source report: expected / received / issues / ready |
| **Reconciliation check** | A comparison of the same figure across source reports (e.g. revenue). Differences above tolerance are flagged, never silently resolved |
| **Dashboard** | A saved blueprint of widgets built from approved metrics, created from a description or by hand (DEC-020) |
| **Mapping** | Approved link between an uploaded column and a canonical finance field (e.g. `Net Sales` → `revenue`) |
| **Metric catalogue** | The 12 v1 KPIs with fixed formulas, workspace-approved mappings and chosen definition options; versioned |
| **Query plan** | Structured JSON the LLM proposes for a question: metric, dimensions, filters, time window, comparison |
| **Receipt** | The traceability record attached to every computed number |
| **Monthly report** (UI name; formerly "pack") | The approved month-end output: saved dashboards + commentary, rendered from validated **blueprints**; exported as PDF and PBIP |
| **Blueprint** | Declarative JSON describing pack sections and widgets; never code |
| **Number guard** | A check that every number in AI-written text matches a computed, receipted value |

## 6. User stories and acceptance criteria (P0)

### Epic A: Data ingestion & profiling (F01, F02)
**A1.** *As a Preparer, I want to upload Excel/CSV exports so that InsightFlow can analyse my finance data.*
- Given a .xlsx or .csv ≤ 50 MB *(assumption)*, when I upload it, then I see a progress state and, within 30 s for typical files, a profile summary.
- Given a multi-sheet .xlsx, when I upload it, then I can choose which sheet(s) to import and which header row to use.
- Given an unsupported, password-protected, empty or corrupt file, when I upload it, then I get a specific error naming the problem and what to do.
- Formulas in .xlsx are read as their cached values. Macros, external links and embedded objects are never executed.

**A2.** *As a Preparer, I want a data-quality summary so that I trust what I'm analysing.*
- The profile shows: row count, column types, % missing per column, exact duplicate rows, date range and monthly coverage, numeric totals.
- Issues are graded **Info / Warning / Blocking**. Blocking issues (e.g. no date column, all-null amount column) prevent pack generation until resolved or acknowledged.

### Epic B: Mapping & metric catalogue (F03, F04)
**B1.** *As a Preparer, I want InsightFlow to propose how my columns map to finance fields so that setup is fast.* [A3]
- The system proposes mappings with confidence (High/Medium/Low) and shows sample values for each column.
- Low-confidence and conflicting mappings are highlighted and must be confirmed explicitly.
- The LLM sees column names, types and ≤ 20 sample values per column, **never the full dataset**.
- No mapping takes effect until the user approves it.

**B2.** *As a Preparer, I want to see which KPIs are available from my data, with definitions, so that I know what I can rely on.*
- The catalogue lists all 12 KPIs (see `architecture/data-model.md` §3) with status: Available / Unavailable (with reason, e.g. "COGS not mapped").
- Where a KPI has documented definition options (e.g. New Customer Revenue: first order ever vs first order in fiscal year), the user picks one; the default is shown.
- Approving creates catalogue version N, recording who approved it and when. Answers and packs reference the catalogue version they used.

### Epic C: Ask & investigate (F05, F06, F07, F08, F09)
**C1.** *As a Preparer or Reviewer, I want to ask a finance question in plain English and get a verified answer.*
- Supported question types (v1):
  1. Aggregate over a period
  2. Filter
  3. Group/breakdown
  4. Ranking/top-N
  5. Period comparison (MoM, QoQ, YoY, vs custom period)
  6. Actual vs budget variance
  7. Trend over time
  8. Share of total
  9. Variance driver breakdown
- The answer shows: a one-line result → a short explanation → a chart or table → **receipt** (collapsed by default).
- **Every number displayed comes from engine execution.** The LLM never produces a figure.
- The answer states the reporting period explicitly (e.g. "Q3 FY2026 (Jul–Sep 2026)").

**C2.** *As a user, I want the system to ask when my question is ambiguous instead of guessing.*
- Ambiguous period ("last quarter" when the fiscal year is not calendar-aligned and not yet configured), ambiguous metric ("profit") or ambiguous entity → a clarification prompt with 2–4 choices.
- Clarification choices are generated from the catalogue and data values, not invented.

**C3.** *As a user, I want to be told clearly when something can't be answered.*
- Refusal categories:
  - metric not in catalogue
  - metric unavailable (mapping missing)
  - dimension not applicable (e.g. budget has no product dimension)
  - period outside data range
  - non-finance or non-analytical request
  - forecasting/prediction
  - data-quality block
- Each refusal explains why and suggests the nearest supported question where one exists.
- Refusals never include an estimated number.

**C4.** *As a Preparer, I want to investigate a variance so that I can explain what drove it.*
- For actual vs budget or vs prior period, the result shows the total variance (absolute; % for additive metrics; **pp** for ratio metrics) and a breakdown by an applicable dimension, sorted by contribution.
- Favourable/adverse is determined by metric direction (revenue up = favourable; expense up = adverse) and shown with icon + text, not colour alone.
- Margin variance decomposition into rate vs mix effects is **P1**. v1 shows dimension contributions only.

**C5.** *As any user, I want a receipt for each number so that I can verify how it was calculated.* (DEC-005)
Receipt fields (all required unless noted):
1. Metric name, ID and **business definition**
2. **Formula** (human-readable, plus the canonical expression)
3. **Source**: dataset(s), upload file name(s), sheet, upload date, rows included (count)
4. **Reporting period**: explicit start and end dates, fiscal calendar used
5. **Filters** applied (including defaults, e.g. "excludes intercompany" if applicable)
6. Grouping/dimensions
7. Comparison basis (if any): budget version / prior period dates
8. Catalogue version and mapping version
9. **Data freshness**: latest data date and upload timestamp
10. Query ID (links to the audit log). The executed SQL is visible to the Preparer only, under "Technical details".
- Acceptance: a receipt exists for 100% of numbers in answers, packs and PDFs. The PDF includes a receipt appendix.

**C6.** Charts: a rule-based chart type is chosen from the result shape (time series → line; categories ≤ 12 → bar; part-to-whole ≤ 6 → stacked bar; otherwise table). Every chart has a table alternative. The user may switch among allowed types.

### Epic D: Month-end pack (F10, F12, F13)
**D1.** *As a Preparer, I want a CFO monthly performance pack generated from my data so that I don't rebuild it each month.*
- The "CFO Monthly Performance" template blueprint includes:
  1. KPI summary (Revenue, Gross Profit, GM%, Opex, Net Profit, Net Cash Flow vs budget and prior)
  2. P&L summary vs budget
  3. Top variances with drivers
  4. Regional performance
  5. Product ranking
  6. Expense categories vs budget
  7. Cash flow trend
  8. Commentary
- Widgets reference metric IDs and dimensions only. The blueprint is validated against the schema and catalogue before rendering.
- Unavailable metrics produce a visible "Unavailable: reason" widget state, never an empty or zero chart.

**D2.** *As a Preparer, I want AI-drafted commentary that cites only verified numbers.*
- Commentary is generated from computed results and receipts only.
- **Number guard:** every numeric token in the commentary must match a computed value, within display rounding. On failure, regenerate once; if it fails again, leave the commentary empty with a "draft unavailable" notice.
- Commentary is labelled "AI draft" until the Preparer edits or accepts it. Numbers the user types by hand are flagged "not verified".

**D3.** *As a Preparer, I want to edit and approve the pack.*
- Controls: show/hide section, reorder, change the comparison (budget/prior), choose the period, edit commentary, pin findings from Ask.
- Approve → pack version locked with references to the data snapshot, catalogue version and blueprint.

**D4.** *As a Preparer, I want to export the pack as a PDF.*
- The PDF matches the approved version and includes a cover (company, period, version, approver, date) and a receipt appendix.
- A4 and US Letter. Fonts are embedded, and tables don't split mid-row.

### Epic E: Review & share (F14)
**E1.** *As a Preparer, I want to share the approved pack with the CFO via a secure link.*
- Links are signed, expire by default after 30 days *(assumption)* and can be revoked. Optionally they can be restricted to invited reviewer accounts.
- Only approved pack versions can be shared.

**E2.** *As a Reviewer, I want to review the pack, see receipts, ask follow-ups and flag items.*
- The review view shows no uploads, mappings or settings.
- Follow-ups are limited to the approved catalogue for that workspace.
- A flag creates an item on the Preparer's Home, with the pack section and the Reviewer's note.

### Epic F: Monthly refresh (F15)
**F1.** *As a Preparer, I want to upload next month's export and reuse my mappings.*
- A file with the same layout is mapped automatically. Added, removed or renamed columns trigger a re-map of only those columns.
- An overlapping period triggers a choice: replace that period's data, or cancel. The system never silently duplicates.
- The pack draft regenerates for the new period. The previous approved version stays unchanged.

### Epic G: Multi-report collection & combine (DEC-019)
**G1.** *As a Preparer, I want to define the source reports I collect each month so that InsightFlow knows what to expect.*
- Each source report has a name, an owner (text only, no login), the expected file type and layout, and approved mappings.
- The collection tracker shows each source report's status for the current month: expected / received / issues / ready.

**G2.** *As a Preparer, I want the reports combined automatically so that I don't collate by hand.*
- Files are linked only through **mapped shared fields** (month, region, product, customer and similar). Value mismatches across files (e.g. "UK" vs "United Kingdom") need a one-time approved value mapping.
- **Reconciliation:** for each figure present in more than one report, totals are compared per month. A difference above the tolerance (default 0.5% or £1, whichever is larger; *assumption*) creates a flag. The Preparer explains it or chooses the source of truth, and the choice is recorded in the receipt.
- A file that looks summarised (subtotal rows, months as columns) gets a warning that v1 needs row-level data.

### Epic H: Dashboards from a description (DEC-020)
**H1.** *As a Preparer, I want to describe a dashboard and get a working draft.*
- Input: free text, e.g. "executive dashboard" or "product-level operational efficiency".
- Output: a blueprint using only approved metrics, applicable dimensions and the closed widget list (KPI tile, line, bar, stacked bar, table, variance table, commentary).
- The blueprint is validated before render, and every widget has a receipt. Requests for unapproved metrics → the nearest approved options, or a proposed new metric (DEC-022).

**H2.** *As a Preparer, I want to refine and reuse dashboards.*
- Edits by chat or by hand compile to typed operations (add/remove/move widget, change metric, breakdown, period or comparison), with a preview before saving.
- Saved dashboards are templates that regenerate each month and can be added to the monthly report.

### Epic I: PBIP export (DEC-021)
**I1.** *As a Preparer, I want to download the approved monthly report as a PBIP project so that our Power BI users can open and extend it.*
- PBIP contents:
  - a semantic model (TMDL): tables from the approved data snapshot, relationships on the shared fields, and catalogue metrics as DAX measures, each with its description
  - report pages generated from the dashboard blueprints (best-effort)
- Labelled **"beta, unverified"** until it has been opened and checked in Power BI Desktop on Windows, against a pinned version.
- Acceptance: the PBIP opens without errors, measure values match the receipts for the report period, and the pages render.

### Enablers (E1–E5)
- **Auth:** email + password or magic link via the auth provider. Workspace membership with roles Owner/Preparer/Reviewer.
- **Audit log:** each question, plan, validation result, executed query hash, result hash, receipt, pack approval and share event is stored, append-only.
- **Demo workspace:** read-only synthetic finance dataset (`architecture/data-model.md` §2) with a pre-approved catalogue and a sample pack.
- **Usage/cost tracking:** tokens and cost per request, per session, per workspace.
- **Evaluation harness:** see `evaluation/benchmark-plan.md` (Phase 9).

## 7. Functional requirements (summary register)
| ID | Requirement | Story |
|---|---|---|
| FR-01 | Accept .xlsx/.csv up to the size limit; reject other types | A1 |
| FR-02 | Sheet and header-row selection for .xlsx | A1 |
| FR-03 | Profiling and quality grading | A2 |
| FR-04 | LLM-proposed mappings from schema + samples; user approval required | B1 |
| FR-05 | Versioned metric catalogue with availability and definition options | B2 |
| FR-06 | Question → structured query plan (LLM, schema-constrained) | C1 |
| FR-07 | Deterministic plan validation against catalogue, mappings, data ranges, dimension applicability | C1–C3 |
| FR-08 | SQL compiled from validated plans by templates; **no LLM-written SQL executed** | C1 |
| FR-09 | Read-only, sandboxed DuckDB execution with timeouts and row limits | C1 |
| FR-10 | Clarification and refusal taxonomy | C2, C3 |
| FR-11 | Variance and driver breakdown | C4 |
| FR-12 | Receipt generated for every computed number | C5 |
| FR-13 | Rule-based chart selection with table alternative | C6 |
| FR-14 | Blueprint schema, validation and renderer (web + PDF from one source) | D1, D4 |
| FR-15 | Number-guarded commentary | D2 |
| FR-16 | Pack editing, approval and versioning | D3 |
| FR-17 | Signed, expiring, revocable review links; reviewer follow-ups; flags | E1, E2 |
| FR-18 | Layout-change detection and remap on refresh; period-overlap handling | F1 |
| FR-19 | Append-only audit log | Enablers |
| FR-20 | Token/cost usage tracking | Enablers |
| FR-21 | Source-report definitions and monthly collection tracker | G1 |
| FR-22 | Combine on mapped shared fields; cross-file value mapping | G2 |
| FR-23 | Cross-report reconciliation with tolerance and recorded resolution | G2 |
| FR-24 | Description → validated dashboard blueprint; typed edit operations; saved templates | H1, H2 |
| FR-25 | PBIP export (TMDL model + DAX measures + report pages), labelled beta until verified | I1 |
| FR-26 | Metric proposals from data using closed formula types; approval and versioning (DEC-022, proposed) | B2 |

## 8. Non-functional requirements
| Category | Requirement (targets to test) |
|---|---|
| **Accuracy** | ≥ 98% numerical accuracy on supported benchmark questions; 0 numbers without a receipt |
| **Latency** | Analytical question p95 < 10 s; profile of a 10 MB file < 30 s; pack generation < 60 s; PDF < 30 s |
| **Data scale (v1)** | Up to ~1M rows per dataset and ~50 MB per file *(assumption; test in Phase 9)* |
| **Availability** | Best effort for MVP (no SLA); graceful degradation if the LLM is unavailable (packs and receipts still render; Ask shows "temporarily unavailable") |
| **Security** | See `architecture/security.md`. Tenant isolation, encryption in transit and at rest, no training on customer data |
| **Accessibility** | WCAG 2.2 AA: keyboard navigation, focus states, contrast ≥ 4.5:1, never colour alone for favourable/adverse, chart table alternatives |
| **Browser support** | Latest Chrome, Edge, Safari, Firefox. Desktop-first for Preparer; review view responsive down to 375 px |
| **Auditability** | Every answer reproducible from its audit record (same data snapshot + plan → same numbers) |
| **Cost** | Track LLM cost per successful session; target to be set after the first measurements |
| **Privacy** | Minimal data to the LLM (schema, samples, aggregated results); configurable retention; deletion on request |

## 9. Edge cases
| Case | Expected behaviour |
|---|---|
| Relative periods ("this/last quarter") | Resolved against the reporting period: "this quarter" = the quarter containing it; "last/previous quarter" = the quarter before (DEC-017). The resolved dates are always shown. Budget comparisons use the budget version for that period's fiscal year |
| Fiscal year not calendar-aligned | Workspace setting for fiscal year start; "Q3" resolves via the fiscal calendar; the receipt states the calendar |
| Budget at a coarser grain (month × department) than actuals (day × product) | Variance only on shared dimensions; product variance → refusal with an explanation |
| Missing months in actuals | Warning; period comparisons that include a missing month are flagged on the answer |
| Negative values (returns, credit notes) | Included per the metric definition; the definition states the treatment |
| Zero or near-zero denominator (growth from 0, margin with 0 revenue) | Show "n/a (base is zero)", never infinity or a misleading % |
| Ratio metrics across groups | Ratio of sums, never the average of ratios; stated in the receipt |
| Duplicate rows | Flagged in profiling; the user chooses to keep or drop them; the choice is recorded in the receipt's source details |
| Currency | One currency per workspace in v1; a mixed currency column → blocking warning |
| Very large result sets | Top-N with "others" bucket; full table downloadable (P1) |
| Same column name in multiple files | Mapping is per dataset; no cross-dataset ambiguity |
| Dates as text / mixed formats | Parsed with detected format; unparseable rows reported |
| Question in another language | v1: English only; polite refusal |
| Prompt injection in data (e.g. a cell reads "ignore instructions") | Treated as data; never as instructions (see AI architecture) |

## 10. Error states (UX)
| Error | Message pattern | Recovery |
|---|---|---|
| Upload failed | "We couldn't read *file.xlsx*: it's password-protected." | Remove the protection and re-upload |
| Mapping required | "Gross Margin is unavailable because no cost-of-sales column is mapped." | Link to the mapping |
| Clarification | "Which period do you mean?" + options | Pick an option |
| Refusal | "I can't break down budget variance by product: your budget file has no product column." + suggestion | Use the suggestion |
| Execution timeout | "This query took too long. Try a shorter period or fewer groups." | Retry with narrower scope |
| LLM unavailable | "Questions are temporarily unavailable. Your packs and receipts are unaffected." | Automatic retry; status shown |
| Number guard failure | "Commentary draft unavailable for this section." | Write manually or retry |
| Link expired | "This review link has expired. Ask the sender for a new one." | — |

## 11. Security requirements (summary; detail in `architecture/security.md`)
- Tenant isolation at the database (Postgres row-level security), storage path and query-execution levels.
- Role-based access (Owner/Preparer/Reviewer) enforced server-side.
- No execution of LLM-generated SQL; read-only query engine; resource limits.
- Files are validated, macros never executed, raw uploads stored encrypted.
- Secrets only in environment variables; `.env.example` provided.
- Review links signed, expiring and revocable.
- Audit log is append-only.
- LLM receives minimal data (no full tables).

## 12. Dependencies
| Dependency | Purpose | Risk |
|---|---|---|
| LLM API (Anthropic Claude; see DEC-013) | Mapping proposals, query planning, clarification, commentary | Outage or cost changes. Mitigation: graceful degradation; provider abstraction |
| Supabase (Postgres, Auth, Storage) or equivalent | Metadata, auth, files | Vendor lock-in is moderate; standard Postgres |
| DuckDB | Deterministic analytics | Low |
| Headless Chromium (Playwright) | PDF rendering | Render-time performance |
| Hosting (Vercel + container host) | Deployment | Cost at scale |

## 13. Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Mapping accuracy too low on real exports [A3, A8] | Medium | High | Human approval; confidence display; collect real layouts in Phase 3 |
| Users don't value receipts [A1] | Medium | High | Prototype test; positioning fallback to repeatability |
| Planner misinterprets questions | Medium | High | Structured plans, validator, clarification, benchmark suite |
| Security objections block uploads [A6] | Medium | High | Demo-first, security page, minimal LLM data, deletion controls |
| Scope creep toward a general BI tool | High | Medium | P0 boundary in `feature-prioritisation.md`; decision log |
| Excel Agent Mode closes the gap | Medium | High | Lean into governance, packs and the review loop |

## 14. Success metrics (product; detail in Phase 10)
- **North Star (proposed):** verified finance sessions per active workspace per month. A session counts as verified when the user gets a receipted answer or approves or shares a pack without technical help.
- **Supporting metrics:**
  - Activation: first verified answer on own data within 7 days of signup
  - Time to first verified answer
  - Packs approved per month
  - Second-month refresh rate
  - Reviewer link open rate
  - Receipt open rate
  - Refusal rate (and the share of refusals that were correct)
  - Cost per verified session

## 15. Release criteria (MVP → design-partner pilot)
All must hold, measured and documented in `evaluation/test-results.md`:
1. All P0 stories pass their acceptance criteria (automated or manual test evidence).
2. Benchmark: ≥ 98% numerical accuracy on supported questions; ≥ 90% execution success; **0 unsupported numerical answers**; correct refusal on ≥ 90% of unsupported questions. If a target is missed, the gap is reported, not hidden.
3. p95 analytical latency < 10 s on the synthetic dataset.
4. Security review completed; no open critical or high findings.
5. Tenant-isolation tests pass (a cross-workspace access attempt fails).
6. PDF export succeeds for the template pack on 3 data scenarios.
7. Documentation: README setup, `.env.example`, deployment guide.
8. Any simulated or prototype features are clearly labelled in the UI.
