# Design System — InsightFlow AI

**Phase:** 5 · **Status:** v0.1 specification (to be implemented in code with Tailwind + shadcn/ui) · **Date:** 2026-11-25

## 1. Design principles
1. **Numbers first, calmly.** This is a finance tool: use quiet surfaces, strong typographic hierarchy, and no decorative gradients or "AI sparkle".
2. **Trust is visible.** Verification badges, receipts and data freshness are first-class UI, not footnotes.
3. **Tables are first-class citizens.** Finance users read tables. Charts support them; they don't replace them.
4. **Progressive disclosure.** Show the answer, then the explanation, then the receipt.
5. **Accessible by default.** Meet WCAG 2.2 AA. Never use colour alone to carry meaning.

## 2. Design tokens

### 2.1 Colour (light / dark)
| Token | Light | Dark | Use |
|---|---|---|---|
| `--bg` | `#FFFFFF` | `#0B0F17` | App background |
| `--surface` | `#F7F8FA` | `#121826` | Panels, sidebar |
| `--surface-raised` | `#FFFFFF` | `#182033` | Cards, drawers |
| `--border` | `#E3E6EB` | `#263048` | Dividers, inputs |
| `--text` | `#0F172A` | `#E6EAF2` | Primary text |
| `--text-muted` | `#526075` | `#9AA6BA` | Secondary text (≥ 4.5:1 on bg) |
| `--primary` | `#1D4ED8` | `#6B9BFF` | Primary actions, links, focus |
| `--primary-fg` | `#FFFFFF` | `#0B0F17` | Text on primary |
| `--favourable` | `#15803D` | `#4ADE80` | Favourable variance (always with ▲/▼ + word) |
| `--adverse` | `#B91C1C` | `#F87171` | Adverse variance (always with ▲/▼ + word) |
| `--warning` | `#B45309` | `#FBBF24` | Data-quality warnings, unverified text |
| `--verified` | `#0F766E` | `#2DD4BF` | Verification badge |
| `--focus-ring` | `#1D4ED8` @ 2px + 2px offset | `#6B9BFF` | Keyboard focus |

**Contrast rule:** every text/background pair must reach ≥ 4.5:1 (≥ 3:1 for large text and UI glyphs). The values above are chosen to meet this. Verify them with an automated contrast check during implementation, and don't assume the table is correct.

### 2.2 Data-visualisation palette
- **Categorical (max 6, colour-blind-aware order):** `#1D4ED8`, `#D97706`, `#0F766E`, `#9333EA`, `#64748B`, `#DB2777`. Group anything beyond 6 into "Other".
- **Actual vs budget:** actual = solid `--primary`; budget = outline or hatched `--text-muted`.
- **Variance bars:** favourable = `--favourable`, adverse = `--adverse`, always labelled with sign and value.
- **Sequential:** a single blue ramp (5 steps), used for heat tables only.

### 2.3 Typography
| Token | Spec | Use |
|---|---|---|
| Font (UI) | **Inter**, system-ui fallback | All UI |
| Font (technical) | **JetBrains Mono** (or ui-monospace) | Query IDs, SQL in technical details |
| Numerals | `font-variant-numeric: tabular-nums` **everywhere numbers align** | Tables, KPIs |
| `text-xs` | 12/16 | Meta, table footnotes |
| `text-sm` | 14/20 | Body (dense views), tables |
| `text-base` | 16/24 | Body (default), answers |
| `text-lg` | 18/28 | Section titles |
| `text-xl` | 20/28 | Page titles |
| `text-kpi` | 28/32, weight 600, tabular | KPI values |

### 2.4 Spacing, radius, elevation
- **Spacing scale (4 px base):** 4, 8, 12, 16, 24, 32, 48. Page padding is 24 on desktop and 16 on mobile.
- **Radius:** 6 for inputs and buttons, 8 for cards, 12 for drawers and dialogs.
- **Elevation:** use borders by default. A single soft shadow is allowed for drawers and popovers only.
- **Layout:** 240 px sidebar; content max-width 1280 px; 12-column grid for packs.

### 2.5 Motion
150–200 ms ease-out for drawers and expanders only. Respect `prefers-reduced-motion`. No animated "thinking" gimmicks: use a plain progress state that says what is happening ("Validating plan…", "Calculating…").

## 3. Number formatting rules
| Case | Rule | Example |
|---|---|---|
| Currency, large | Scale suffix, 2 decimals in KPIs; full precision in tables and receipts | 4.82m · 4,823,104.55 |
| Percent | 1 decimal | 41.2% |
| Change in a ratio metric | **Percentage points** | −2.1 pp |
| Change in an additive metric | Absolute + % | −0.18m (−3.6%) |
| Negative numbers | Minus sign by default; parentheses as a workspace option | −0.18m / (0.18m) |
| Zero or near-zero base | "n/a (base is zero)" | — |
| Periods | Always explicit in answers | Q1 FY27 (Jul–Sep 2026) |
| Rounding | Display rounding only. Calculations use full precision, and the receipt notes rounding | — |

## 4. Component library

Build these on shadcn/ui primitives (Button, Input, Dialog, Sheet, Tabs, Table, Tooltip, Badge, DropdownMenu, Toast, Skeleton).

| Component | Purpose | Key states |
|---|---|---|
| **AppShell** | Sidebar + top bar + period selector | Collapsed sidebar, mobile drawer |
| **PeriodSelector** | Fiscal-aware period picker | Month / quarter / FY / custom; shows fiscal label |
| **KpiTile** | Metric value + comparison + variance indicator + receipt trigger | Loading (skeleton), unavailable (reason), stale data |
| **VarianceIndicator** | ▲/▼ + "Favourable/Adverse" + colour | Neutral when within threshold |
| **AnswerCard** | Ask result: headline sentence, explanation, viz, actions | Verified, clarification, refusal, error, loading steps |
| **VerifiedBadge** | "✓ Verified · catalogue vN" | Hidden for clarification and refusal |
| **ReceiptDrawer** | Full calculation receipt | Collapsed technical details; copy receipt |
| **ClarificationPrompt** | 2–4 option chips + "something else" | — |
| **RefusalNotice** | Reason + suggestion | Per refusal category |
| **ChartFrame** | Wraps Recharts: title, unit, legend, table toggle, source line | Empty, unavailable, too many categories |
| **DataTable** | Sortable, tabular-nums, sticky header, totals row | Dense / comfortable density |
| **UploadDropzone** | Drag/drop + browse + constraints text | Uploading, validating, error |
| **ProfileSummary** | Row/column counts, coverage, issues | Info / warning / blocking |
| **MappingTable** | Column → finance field with confidence + samples | High / medium / low confidence, conflict, ignored |
| **MetricCatalogueRow** | KPI status, definition, options | Available / unavailable / changed |
| **StatusStepper** | Month-end status on Home | Done / current / todo / blocked |
| **PackSection** | Blueprint-rendered section | Hidden, reordering, unavailable widget |
| **CommentaryBlock** | AI draft text with number-guard state | AI draft, edited, verified (n/n), unverified number flagged |
| **FlagItem** | Reviewer flag card | Open / resolved |
| **ShareDialog** | Link, expiry, revoke, PDF | Link active / expired / revoked |
| **EmptyState** | Icon + one line + primary action | Per page |

## 5. Content style
- Use finance terms: "budget variance", "favourable/adverse", "prior period", "percentage points".
- Avoid: "magic", "instant insights", "AI-powered" as a badge, "genius", exclamation marks.
- In errors, say what happened, why, and what to do next.
- AI-generated text is labelled **"AI draft"** until a human edits or accepts it.

## 6. Accessibility checklist
- Every interactive element is reachable by keyboard with a visible focus ring.
- Drawers and dialogs trap focus and close with Esc.
- Charts have a table alternative and an aria-label summary.
- Status changes use `aria-live` (e.g. "Answer ready").
- The UI is usable at 200% zoom. The review view works down to 375 px.
