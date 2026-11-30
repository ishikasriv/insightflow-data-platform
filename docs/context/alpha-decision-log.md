# Decision Log — InsightFlow AI

Format: each decision records context, options, the recommendation, trade-offs, the owner's decision and its status. New decisions are appended; superseded decisions are marked, never deleted.

---

## DEC-001 — Initial scope: finance-first
- **Date:** 2026-11-25 · **Phase:** 1 · **Owner:** Product owner · **Status:** ✅ APPROVED
- **Context:** Plain-English questions over data are now standard in a dozen or more products (see `research/competitive-analysis.md` §3–5). A horizontal "AI BI for every function" competes head-on with Microsoft, Salesforce, Snowflake and Databricks.
- **Options:**
  1. Horizontal: Finance, Sales, Marketing and Ops at launch.
  2. **Finance-first, with architecture that can extend to other functions.**
  3. A different vertical first (e.g. Sales).
- **Recommendation:** Option 2. Finance has the strongest need for numbers people can defend, well-defined metrics, a recurring month-end rhythm, and the product owner's domain fit.
- **Trade-offs:** The addressable market starts smaller, and the finance-specific incumbents (Datarails, Fathom, Syft) become direct competitors. In return the positioning is clearer and a trustworthy metric catalogue is achievable.
- **Decision:** Approved. Focus on verified finance answers, variance analysis and repeatable month-end reporting from existing spreadsheets.

## DEC-002 — Primary and secondary users
- **Date:** 2026-11-25 · **Phase:** 1 · **Status:** ✅ APPROVED
- **Options:**
  1. Executives self-serving.
  2. **Finance Manager / FP&A Analyst as primary user, CFO as secondary.**
  3. Data analysts.
- **Recommendation:** Option 2. Executives rarely upload and prepare data. The FP&A analyst does the preparation and investigation; the CFO reviews and decides.
- **Trade-offs:** The product must serve two distinct workflows, which takes more UX design effort.
- **Decision:** Approved. The CFO is the secondary stakeholder and the consumer of executive reporting.

## DEC-003 — Defer Power BI connector and PBIP generation
- **Date:** 2026-11-25 · **Phase:** 1 · **Status:** ✅ APPROVED (deferred to P2). **PBIP part superseded by DEC-021** (PBIP export now in v1); the live connector remains deferred.
- **Context:** Microsoft's own Copilot and Fabric data agents already cover conversational access to Power BI models. The Execute Queries API does not support service principals on datasets with row-level security (per forum posts quoting the docs; verify before any spike). Producing a valid PBIP project is costly, and no user demand for it has been shown.
- **Options:**
  1. Build both in v1.
  2. Build the connector only.
  3. **Defer both; revisit after the core finance workflow is validated.**
- **Trade-offs:** We lose the "works with my Power BI" story at launch. We keep focus and avoid fighting the platform owner.
- **Decision:** Approved. Neither is built in v1. Design the metric catalogue and dashboard blueprint so they could be exported later.

## DEC-004 — Positioning: not a spreadsheet chatbot
- **Date:** 2026-11-25 · **Phase:** 1 · **Status:** ✅ APPROVED (product-owner refinement)
- **Decision:** InsightFlow must not be positioned or designed as "chat with your spreadsheet", which is commoditised (ChatGPT, Claude, Julius, Excel Agent Mode). Its differentiation is:
  1. Governed metric definitions.
  2. Deterministic calculations.
  3. Calculation receipts.
  4. Variance investigation.
  5. Repeatable month-end reporting.
- **Implication:** Chat is one way in, not the product. Messaging, navigation and the MVP scope must lead with the metric catalogue, variance investigation and the month-end pack.

## DEC-005 — Calculation transparency is a core product principle
- **Date:** 2026-11-25 · **Phase:** 1 · **Status:** ✅ APPROVED (product-owner refinement)
- **Decision:** Every numerical answer carries a traceable **calculation receipt** with at minimum:
  - Metric definition
  - Formula
  - Source (file, table, rows)
  - Reporting period
  - Filters applied

  Data freshness is recommended in addition.
- **Implication:** This is a release-blocking requirement for the PRD and the architecture. If a number cannot be given a receipt, it is not shown; the system explains why instead.

## DEC-006 — Separate workflows for the two personas
- **Date:** 2026-11-25 · **Phase:** 1 · **Status:** ✅ APPROVED (product-owner refinement)
- **Decision:** Design two distinct workflows:
  - **Finance Manager / FP&A Analyst — preparation and investigation:** upload, profile, approve metric mappings, investigate variances, build and approve the month-end pack.
  - **CFO — review and decision-making:** review approved packs and dashboards, ask follow-up questions against approved metrics, inspect receipts, flag items back to the analyst.
- **Implication:** Phase 5 (UX) must cover both journeys and the hand-off between them (analyst approves → CFO reviews).

---

## DEC-007: Strategic direction, Option A now with a path to C
- **Date:** 2026-11-25 · **Phase:** 2 · **Status:** ✅ APPROVED (2026-11-25)
- **Options:**
  - A: standalone, file-based
  - B: AI layer over Power BI
  - C: hybrid
- **Weighted score (/100, judgment-based):** A 78 · B 43 · C 52. The ranking holds when weights change (see `strategy/product-strategy.md` §1).
- **Recommendation:** Option A for the MVP. Design the metric catalogue and dashboard blueprint so a Power BI adapter can be added later (toward C).
- **Trade-offs:** no live data in v1 and only moderate defensibility, in exchange for differentiation, speed to MVP, and self-serve acquisition without IT approval.

## DEC-008: CFO experience is lightweight (refines DEC-006)
- **Date:** 2026-11-25 · **Phase:** 2 · **Status:** ✅ APPROVED (2026-11-25)
- **Context:** CFOs are time-poor and may never log into a new tool (hypothesis A9).
- **Recommendation:** Make the reviewer workflow link- and PDF-first: a shared review link for an approved pack, an inline receipt view, follow-up questions limited to approved metrics, and a "flag to analyst" action. No full analytics workspace for the CFO in v1.
- **Trade-offs:** less "wow" for executives, much less unused UI. Revisit after Phase 3.

## DEC-009: Packaging hypothesis is role-based seats
- **Date:** 2026-11-25 · **Phase:** 2 · **Status:** ✅ APPROVED as a hypothesis to test (no price points)
- **Recommendation:** Paid Preparer seats plus low-cost or included Reviewer seats, alongside a free demo workspace on synthetic data. Price points are set only after willingness-to-pay testing (Phase 3 and Phase 10).

---

## DEC-010: Run Phases 4–6 in parallel with discovery
- **Date:** 2026-11-25 · **Phase:** 3 · **Status:** ✅ APPROVED
- **Decision:** Write the MVP definition, PRD, design and architecture while interviews run. Add a hard checkpoint (G1) before any Phase 7 code: score the interviews, re-run RICE, and confirm or re-plan the MVP.

## DEC-011: MVP scope (P0 list)
- **Date:** 2026-11-25 · **Phase:** 4 · **Status:** ✅ APPROVED
- **Recommendation:** 14 P0 features + 5 enablers (`product/feature-prioritisation.md` §3). Every P0 scores RICE ≥ 33; every P1 scores ≤ 32.
- **Judgement calls:**
  - CFO review link (F14) kept at P0 despite a low score (needed for DEC-006).
  - Conversational pack edits (F11) moved to P1.
  - The metric catalogue is fixed at 12 KPIs, with editable mappings and definition options; no custom formulas.
- **Trade-off:** a narrow, repeatable product vs flexibility. Custom metrics, connectors and free-form dashboards wait for evidence.

## DEC-012: Navigation and information architecture
- **Date:** 2026-11-25 · **Phase:** 5 · **Status:** ✅ APPROVED
- **Recommendation:** replace the 8-item hypothesis with 6 items: Home · Ask · Packs · Metrics · Data · Settings.
  - File Intelligence + Data Sources merge into **Data**.
  - Dashboard Studio + My Dashboards + Reports merge into **Packs**.
  - **Metrics** is a new item (the governed catalogue).
  - The CFO uses a link-based Review view with no navigation.
- **Trade-off:** fewer, task-based areas vs feature-named menus. Less to learn; the catalogue is visible.

## DEC-013: Technology stack and LLM provider
- **Date:** 2026-11-25 · **Phase:** 6 · **Status:** ✅ APPROVED
- **Recommendation:**
  - **Frontend:** Next.js + TypeScript + Tailwind + shadcn/ui + Recharts.
  - **Backend and data:** FastAPI + Pydantic, DuckDB over Parquet, Supabase (Postgres + Auth + Storage), Playwright for PDF.
  - **LLM:** Anthropic Claude API, starting all tasks on **Claude Opus 5.5**.
  - **Hosting:** Vercel for the frontend, Fly.io or Render for the API.
- **Alternatives:**
  - OpenAI API instead of Claude.
  - Plotly instead of Recharts.
  - Clerk instead of Supabase Auth.
  - Node backend instead of FastAPI.
- **Trade-offs:** two languages (TypeScript and Python) in exchange for the best data tooling. One provider for speed, with a provider interface to keep switching possible.
- **Cost (rough, unmeasured):** ~US$0.05 per question on Opus 5.5. Moving any task to Sonnet 5.5 or Haiku 5.5 is the product owner's call, and only after benchmark evidence.

## DEC-014: Sprint 0 clickable prototype before backend work
- **Date:** 2026-11-25 · **Phase:** 6 · **Status:** ✅ APPROVED
- **Recommendation:** build a high-fidelity, clickable prototype in code (Next.js with real design tokens and simulated data, clearly labelled) for the Phase 3 prototype tests.
  - Figma is available but needs authorisation; building in code means the work carries into Sprint 1.
- **Trade-off:** less freeform design exploration than Figma, but no throwaway work.

## DEC-015: How the Sprint 0 prototype was built (amends DEC-014)
- **Date:** 2026-11-25 · **Phase:** 5 · **Status:** ✅ DONE (implementation detail; flagged for the owner)
- **Context:** Node.js is not installed on this machine, so a local Next.js app could not run without installing software.
- **What was done instead:** a single-page React prototype (React 18 + htm via CDN, no build step) using the same design tokens and components, published as a private claude.ai artifact: https://claude.ai/artifact/HxvAJxf7ABBJvXLjfBJL1y
- **Trade-offs:**
  - *Gain:* a shareable link for prototype tests, with no hosting needed.
  - *Loss:* the code isn't Next.js/shadcn, so Sprint 1 reimplements the components. The design tokens, component specs and all data logic carry over.
- **Sprint 1 dependency:** install Node.js LTS (owner action, or with the owner's approval).

## DEC-016: Synthetic company renamed "Harbourline Components Ltd"
- **Date:** 2026-11-25 · **Status:** ✅ DONE
- **Why:** "Northwind" is a well-known Microsoft sample-database name. A distinct fictional name avoids confusion in a portfolio context.

## DEC-017: Meaning of "last quarter"
- **Date:** 2026-11-25 · **Phase:** 9 · **Status:** ✅ DECIDED by the product owner: **option B**
- **Decision:** "last quarter" and "previous quarter" mean the **quarter before the current one**. With the reporting period at Sep 2026 (current quarter Q1 FY27), "last quarter" = **Q4 FY26 (Apr–Jun 2026)**. "This quarter" stays Q1 FY27. Answers still state the resolved period.
- **Alternative not chosen:** "last completed quarter" (Q1 FY27), which I had recommended. Option B is the more literal reading, and avoids "this quarter" and "last quarter" meaning the same thing.
- **Consequence:**
  - A comparison for a period in an earlier fiscal year uses that year's budget (Q4 FY26 → FY26 Original).
  - Applied to the validator rules (period resolution), benchmark items B030 and B037, and the prototype answers.

## DEC-018: Benchmark design
- **Date:** 2026-11-25 · **Phase:** 9 · **Status:** 🟡 PROPOSED
- **Recommendation:** 64-item benchmark v0 (`evaluation/benchmark-plan.md`).
  - Ground truth comes from an **independent** calculator (`evaluation/ground_truth.py`) with no code shared with the product.
  - Every run happens 3 times.
  - Hard gate: **0 numbers without a valid plan and receipt**.
- **Trade-off:** one wording per question for now; paraphrases and interview wording come in v1.

## DEC-019: Monthly multi-report collection by one collector
- **Date:** 2026-11-25 · **Phase:** 5 (revised) · **Status:** ✅ DECIDED by the product owner
- **Context:** The real monthly job: several finance staff each produce one report (e.g. revenue, operations, discounts, margins). Someone collates them by hand into one CFO report. That collation is where the hours go.
- **Decisions (owner's answers, 2026-11-25):**
  1. **Row-level data.** The source files are transaction-level rows (e.g. one row per invoice line), not summarised or pivoted reports. InsightFlow can therefore recalculate every figure and drill down.
  2. **One person collects.** A single **Preparer** uploads all the monthly reports. Each source report has a named **owner** recorded as information only (no login), so the tracker shows "4 of 5 reports received" and who to chase.
- **Consequences:**
  - New concept, the **source report**: a recurring monthly file type (e.g. "Discounts report") with an owner, an expected layout and approved mappings.
  - New step, **combine**: files are linked through shared fields (month, region, product, customer, etc.).
  - New check, **cross-report reconciliation**: when two reports give different totals for the same figure (e.g. revenue), the difference is flagged for the Preparer to resolve. InsightFlow never silently picks one.
  - Multi-user roles and permissions for contributors stay out of v1.
- **Alternatives not chosen:** contributors uploading themselves (needs accounts, roles and notifications, which is more v1 scope); summary-report ingestion (no recalculation or drill-down, and a double-counting risk).

## DEC-020: Dashboards generated from a description, in v1
- **Date:** 2026-11-25 · **Status:** ✅ DECIDED by the product owner (moved from P1 to v1)
- **What:** the user describes a dashboard ("executive dashboard", "product-level operational efficiency"). The LLM proposes a dashboard **blueprint JSON** that uses only approved metrics, valid dimensions and a closed list of widget types. The user previews it, adjusts it by chat or by hand, and saves it as a reusable template.
- **Guardrails (unchanged principles):**
  - The LLM never writes code, SQL or numbers. Every widget compiles to a validated query plan and has a receipt.
  - Typed edit operations only (add/remove/move widget, change metric, breakdown, period or comparison).
- **Effect on the monthly report:** the report is assembled from saved dashboards plus number-checked commentary. It regenerates each month.
- **Trade-off:** more v1 scope (blueprint generation, layout engine, edit operations). It reuses the blueprint design from `architecture/AI-architecture.md` §3, so no new architecture is needed.

## DEC-021: PBIP export in v1 (reverses the PBIP half of DEC-003)
- **Date:** 2026-11-25 · **Status:** ✅ APPROVED by the product owner, with a condition
- **What:** each approved monthly report can be downloaded as a **PDF** and as a **PBIP project**. The PBIP contains:
  - a semantic model: tables from the approved data, catalogue metrics as DAX measures, relationships
  - report pages generated from the dashboard blueprints
- **Condition:** PBIP output must be opened and checked in **Power BI Desktop (Windows)** before we claim it works. Until then it is labelled **"PBIP export (beta, unverified)"**. I can't run Power BI Desktop in this environment.
- **Still deferred:** a live Power BI connector (reading from or publishing to the Power BI Service). The DEC-003 reasons for that half still hold.
- **Risk:** Microsoft's PBIP report format (PBIR) is still evolving. Mitigation: generate the semantic model (TMDL) first, treat report pages as best-effort, and pin a tested Power BI Desktop version.

## DEC-022: Metric catalogue beyond the 12 core KPIs
- **Date:** 2026-11-25 · **Status:** 🟡 PROPOSED (follows from DEC-019)
- **Context:** source reports include operations and discount data, which the 12 core finance KPIs don't cover.
- **Recommendation:**
  - Keep the 12 core KPIs fixed.
  - Let InsightFlow **propose additional metrics** from the uploaded data, e.g. Discount % = discounts ÷ gross sales.
  - Proposed metrics may only use a **closed set of formula types**: sum, count, distinct count, average, ratio of sums, growth vs period, share of total.
  - Each added metric needs the Preparer's approval and becomes a versioned catalogue entry.
  - No free-form formulas in v1.
- **Why:** it covers operational and discount reporting without letting the AI invent calculation logic. Every new metric is still deterministic and receipted.
- **Trade-off:** metrics such as weighted averages or custom allocations can't be built in v1. They would come later as reviewed formula types.

## DEC-023: Working alpha built as an in-browser app (artifact)
- **Date:** 2026-11-25 · **Status:** ✅ DECIDED by the product owner ("Working app in browser")
- **What:** a real, working InsightFlow alpha at https://claude.ai/artifact/Gm1R96CRr3m8vN12gmc2PM (private). Source: `app/`.
  - **Files and data:** SheetJS parses .xlsx and .csv. Profiling, cleaning and mapping are written by us.
  - **Calculation:** **DuckDB-WASM** calculates every number.
  - **AI:** Claude, through the artifact `sample` capability, returns only JSON: mappings, metric proposals, query plans and dashboard blueprints. Deterministic validators check each one.
  - **Exports:** jsPDF builds the PDF and JSZip builds the PBIP.
- **Why:** nothing to install and no API key, the result is shareable as a link, and files never leave the viewer's browser.
- **Trade-offs:**
  - Not the production architecture (DEC-013). Data lives in one browser (IndexedDB), with no multi-user workspace or audit log server.
  - Claude calls use the **viewer's** Claude account.
  - The engine, validator and prompt logic port to the FastAPI backend later.
- **Not verified yet:**
  - ~~the published page with real Claude~~ (done 2026-11-25; see `evaluation/test-results.md`)
  - PBIP opened in Power BI Desktop (DEC-021)

---

## Open decisions
- DEC-022 (catalogue beyond the 12 KPIs) needs your review.
- DEC-018 (benchmark design) needs your review. It doesn't block anything now.
- The next gate is G1: interview results before Sprint 1 code.

## DEC-024: Approving with open cross-report differences needs an acknowledgement
- **Date:** 2026-11-26 · **Status:** ✅ DECIDED by the product owner ("make approval require acknowledging open differences")
- **What:** if any cross-report difference up to the report month is still open, "Approve and lock" stays disabled until the approver:
  - ticks "I've reviewed these differences and approve the report with them open", and
  - gives a reason of at least 10 characters.
- **Recorded:** the count, each difference (measure, month, both files' values, the gap), the reason, the approver and the time. These are shown on the locked report and printed in the PDF under the approval line.
- **Each approval needs a fresh acknowledgement.** Reopening the report clears the approval and the acknowledgement.
- **Why:** a CFO report shouldn't go out with unexplained disagreements between source reports, but month-end can't always wait for a reissued file. A recorded, reasoned acknowledgement keeps both the deadline and the audit trail.
- **Alternatives rejected:**
  - Warning only (the previous behaviour): easy to miss, and leaves no record.
  - Hard block until resolved: stops month-end when one owner is late.
- **Note:** reports approved before this change keep their approval, with no acknowledgement recorded.

