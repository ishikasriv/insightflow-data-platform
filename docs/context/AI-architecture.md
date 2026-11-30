# AI Architecture — InsightFlow AI v1

**Phase:** 6 · **Status:** Draft for product-owner approval · **Date:** 2026-11-25

## 0. The rule this architecture exists to enforce
> **The model reasons; the engine calculates.** The LLM interprets language, proposes structured plans, and writes explanations of results it has been given. It never produces a number that reaches the user, and nothing it writes is executed as SQL or code.

## 1. Where the LLM is used (and where it is not)

| Task | LLM? | Input to the LLM | Output | Guardrail |
|---|---|---|---|---|
| Propose column mappings | ✅ | Column names, detected types, ≤ 20 sample values per column, canonical field list | `MappingProposal` JSON | Human approval required; schema-validated |
| Interpret question → plan | ✅ | Question, catalogue (metric IDs, definitions, applicable dims), dimension value lists (bounded), fiscal calendar, data date range | `QueryPlan` JSON *or* `Clarification` *or* `Refusal` | Structured output + deterministic validator |
| Generate SQL | ❌ | — | — | SQL comes only from compiler templates |
| Calculate numbers | ❌ | — | — | DuckDB only |
| Explain results | ✅ | The result table (aggregated), receipt, plan | Short explanation text | **Number guard** |
| Pack commentary | ✅ | Pack section results + receipts | Commentary per section | Number guard; "AI draft" label |
| Choose chart type | ❌ (v1) | — | — | Rule-based from result shape |
| Generate dashboard layout | ❌ (v1) | — | — | Template blueprint; validated edits via UI |

**Data minimisation:** the LLM never receives full tables. It sees schema, bounded samples (mapping only), dimension member names, and aggregated results.

## 2. Question-answering pipeline

```mermaid
flowchart TD
  Q[Question] --> P[1. Plan<br/>LLM structured output]
  P -->|Clarification| CL[Return options to user]
  P -->|Refusal| RF[Return reason + suggestion]
  P -->|QueryPlan| V[2. Validate<br/>deterministic rules]
  V -->|fail: fixable ambiguity| CL
  V -->|fail: unsupported| RF
  V -->|pass| C[3. Compile<br/>SQL templates + bound params]
  C --> E[4. Execute<br/>DuckDB read-only, limits]
  E --> R[5. Build receipt]
  R --> N[6. Narrate<br/>LLM explanation]
  N --> G{7. Number guard}
  G -->|pass| OUT[Answer + chart spec + receipt]
  G -->|fail once| N
  G -->|fail twice| OUT2[Answer with template sentence only<br/>no free text]
  OUT --> A[(Audit log)]
  OUT2 --> A
  CL --> A
  RF --> A
```

### 2.1 QueryPlan schema (v1, simplified)
```json
{
  "intent": "variance",                      // aggregate | breakdown | rank | compare | variance | trend | share
  "metric_id": "GM_PCT",                     // must exist in approved catalogue
  "period": { "type": "fiscal_quarter", "offset": 0 },   // or {type: "range", start, end} | month | fiscal_year | ytd
  "comparison": { "type": "budget", "budget_version": null },  // none | prior_period | same_period_last_year | budget
  "breakdown": ["region"],                   // ≤ 2 dimensions, must be applicable
  "filters": [ { "dimension": "segment", "op": "in", "values": ["Enterprise"] } ],
  "rank": null,                              // { "by": "value"|"variance", "direction": "desc", "limit": 5 }
  "assumptions": ["'this quarter' = current fiscal quarter Q1 FY27"]
}
```
Clarification and refusal are separate response variants (a discriminated union), each with a `reason_code` from a fixed list.

### 2.2 Validator rules (deterministic, unit-tested)
1. `metric_id` exists in the workspace's **approved** catalogue version and has status Available.
2. Each breakdown/filter dimension is in the metric's applicable dimensions **and** (for variance) present in both actuals and budget.
3. Filter values exist in the data (exact match after normalisation). Otherwise → clarification with closest matches.
4. The period resolves via the fiscal calendar and lies within loaded data coverage. Partial coverage → a flagged warning. Relative periods follow DEC-017: "last quarter" = the quarter before the one containing the reporting period.
5. The comparison is valid for the metric (e.g. YoY needs ≥ 12 months of history; budget needs a budget dataset, and the version must be explicit if more than one exists).
6. Intent is compatible with the metric (e.g. share-of-total is not allowed for ratio metrics).
7. Limits: ≤ 2 breakdown dims, top-N ≤ 50, period ≤ data span.
8. The plan contains no free-text fields that reach SQL (`assumptions` is shown to the user only).

### 2.3 Compiler
- Each metric has a **SQL template** per intent, authored and reviewed by us. Plans fill in **bound parameters** only (dates, dimension names from a whitelist, filter values as parameters).
- Ratio metrics compile to ratio-of-sums. Growth compiles with zero-base handling.
- Output: the SQL text plus a parameter list. The text is stored for audit and shown to Preparers under "Technical details".

### 2.4 Execution
- A new DuckDB connection per request, **read-only**, attached only to the requesting workspace's Parquet files.
- Limits: statement timeout (e.g. 8 s), memory limit, row cap on results. External access and extension loading are disabled.

### 2.5 Number guard (algorithm)
1. Extract numeric tokens from the generated text (numbers, %, pp, currency with k/m suffixes, written-out numbers such as "two million").
2. Normalise to base units.
3. Each token must match a value in the result set **or** a derived value we compute and provide (e.g. the variance) within display-rounding tolerance. Small integers that are part of labels (e.g. "Q3", "FY27", "top 5") are whitelisted from the plan.
4. On failure: regenerate once with the failing tokens listed. On a second failure, fall back to a deterministic template sentence ("Gross margin was {value} in {period}, {delta} vs budget.").

## 3. Dashboard / pack blueprint architecture

One **blueprint JSON** drives the web render, the PDF, (P1) conversational edits and (P2) Power BI export.

```json
{
  "blueprint_version": "1.0",
  "template_id": "cfo_monthly_performance",
  "period": { "type": "month", "offset": 0 },
  "comparison": "budget",
  "sections": [
    { "id": "kpis", "type": "kpi_row", "visible": true,
      "widgets": [ { "metric_id": "REVENUE" }, { "metric_id": "GM_PCT" }, { "metric_id": "OPEX" } ] },
    { "id": "top_var", "type": "variance_table", "visible": true,
      "metric_ids": ["REVENUE","GROSS_PROFIT","OPEX"], "breakdown": "region", "limit": 5 },
    { "id": "trend", "type": "chart", "visible": true,
      "chart": "line", "metric_id": "REVENUE", "period": { "type": "trailing_months", "n": 13 } },
    { "id": "commentary", "type": "commentary", "visible": true, "source_sections": ["kpis","top_var"] }
  ]
}
```
- **Allowed section and chart types are a closed list.** The schema is validated with Pydantic/JSON Schema, and every widget is compiled into a `QueryPlan` and passed through the same validator.
- **Pack edits in v1** (UI controls) are **typed operations**: `toggle_section`, `move_section`, `set_comparison`, `set_period`, `edit_commentary`, `pin_finding`. In P1, the LLM proposes *these same operations* for conversational edits. It never produces raw blueprint or frontend code.
- **Power BI export (P2) path:** blueprint + catalogue → PBIP model measures + report pages. It is feasible because the blueprint references governed metric IDs, not ad-hoc queries.

## 4. Mapping proposal
- Input: per column → name, inferred type, null %, ≤ 20 distinct sample values (truncated strings), dataset type.
- Output: `MappingProposal[]` = {source_column, canonical_field | "ignore", confidence, rationale}.
- Deterministic pre-checks before the LLM runs: exact and alias name matching (e.g. "Net Sales" → `net_revenue`). The LLM handles the rest.
- Post-checks: type compatibility (a date field must parse as a date), no duplicate targets, required fields per dataset type.

## 5. Model selection (decision DEC-013 for the product owner)

| Option | Model | Price (per 1M tokens, input / output) | Fit |
|---|---|---|---|
| **Recommended default** | **Claude Opus 5.5** (`claude-opus-5-5`) | $4 / $20 | Most capable current Opus. Best for plan quality, which is where accuracy is won or lost |
| Lower-cost option | Claude Sonnet 5.5 (`claude-sonnet-5-5`) | $2 / $10 | About half the cost. Could suit planning and commentary if the benchmark shows equal accuracy |
| Lowest-cost option | Claude Haiku 5.5 (`claude-haiku-5-5`) | $0.10 / $0.50 | Possible for mapping proposals or simple narration. Must be proven on the benchmark |

Prices are from Anthropic's model table cached in the developer tooling (2026-11-03). Re-check before budgeting.

**Recommendation:** start every task on **Claude Opus 5.5**. Accuracy is the product's promise. Moving any task to a cheaper model is a **product-owner decision**, made only after the Phase 9 benchmark shows no accuracy loss for that task.

**Rough cost estimate per question** (a hypothesis; measure in Phase 9):
- planning call ≈ 5k cached + 0.5k new input tokens and ≈ 1.5k output tokens
- narration call ≈ 2k input and 0.4k output tokens
- ≈ **$0.05 per question on Opus 5.5**, ≈ $0.025 on Sonnet 5.5
- excludes retries and cache-write costs

**Implementation notes (current Claude API):**
- Use **structured outputs** (`output_config.format` with JSON Schema, or `client.messages.parse()` with Pydantic) for `QueryPlan` and `MappingProposal`. Forced `tool_choice` is not supported on Opus 5.5.
- Use adaptive thinking (the default on Opus 5.5) and set `output_config.effort` explicitly. Opus 5.5 defaults to `medium`; tune per task in Phase 9.
- Use **prompt caching** for the stable prefix (system prompt + catalogue + schema) to cut cost and latency.
- Handle `stop_reason: "refusal"`, and enable the server-side `fallbacks` option, so a safety-classifier decline doesn't silently break a request.
- Put all calls behind a `LLMProvider` interface (plan, propose_mapping, narrate), so a provider or model change is a configuration change plus a benchmark run.

## 6. Prompt-injection and safety
- Cell values, column names and file names are **data**. They are passed in clearly delimited blocks, and the system prompt states that data never contains instructions.
- Because LLM output is only ever a schema-validated plan, an injected instruction cannot cause SQL execution, data access outside the workspace, or unreceipted numbers. The worst case is a wrong or refused plan, which the validator and the user catch.
- Narrative output is plain text, escaped on render (no HTML or markdown links from model output in v1).

## 7. Evaluation hooks
- Every pipeline stage logs inputs and outputs (with hashes) for replay.
- The benchmark runner calls the same pipeline used in production and compares results to **independently computed ground truth** (pandas computations written separately from the compiler templates). See `evaluation/benchmark-plan.md` (Phase 9).
