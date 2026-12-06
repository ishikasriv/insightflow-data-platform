# AI questions (M7)

The **Ask a question** page takes a question in plain English, such as "net revenue last month vs budget, by region", and answers it with the same governed metric, receipt, SQL and "Run it yourself" as the Metrics page.

**The model never writes SQL and never produces the number.** It has two narrow jobs:
1. fill in a metric request form
2. write one or two sentences about a result that has already been computed

```mermaid
flowchart LR
  Q[Question] --> P["Groq model<br/>fills in the request form<br/>(strict JSON schema)"]
  P --> V["Checks in code<br/>metric in catalogue · period resolves<br/>filter values exist in gold<br/>compiler's own rules"]
  V -- refused --> R[Plain reason shown, nothing runs]
  V -- valid --> C["Metric compiler<br/>(same as Metrics page)"]
  C --> S[(gold, read-only)]
  S --> N["Groq model<br/>one or two sentences from the result"]
  N --> G{"Number guard<br/>every number in the result?"}
  G -- yes --> A[Answer + how it was read + receipt + SQL]
  G -- no --> F[Plain template sentence instead] --> A
```

## The request form
The model fills in a JSON schema. Groq enforces it (`strict: true`), so the reply always has exactly these fields:

| Field | Allowed values |
|---|---|
| `answerable`, `reason_if_not` | false plus a reason when the catalogue can't answer it: a forecast, a "why", a metric that doesn't exist, two metrics at once, anything off-topic |
| `metric_id` | only the catalogue's 23 ids (an enum in the schema) |
| `period` | the app's period grammar: `2026-08`, `2026-04..2026-06`, `Q1 FY27`, `FY26`, `latest`, `current_quarter`, `last_quarter`, `fytd`, `last_12_months` |
| `comparison` | `none`, `target` (budget), `prior_year`, `prior_period` |
| `breakdown` | dimension names (an enum) |
| `filters` | a dimension plus values |
| `assumptions` | one sentence on any interpretation, shown to the user |

The prompt gives the model:
- the catalogue: each metric's meaning, the dimensions it allows, and whether it has a budget
- every dimension value (the 180 customer ids are only described)
- the reporting month and the fiscal calendar

## Checks before anything runs (`src/insightflow/ai/planner.py`)
- **The metric must exist,** and the **period must resolve** with the same resolver as the Metrics page.
- **Every filter value must be a real value in gold,** matched without regard to case. For example, "emea" becomes `EMEA`, and "Mars" is refused with the list of known regions.
- **The request must pass the compiler's own validation:** allowed dimensions, at most two breakdowns, and budget comparisons only by month or region.
- **A refused plan runs no SQL.** The user sees why, and the refusal is logged.

## What the user sees
- **The answer sentence,** and who wrote it:
  - the model, with every number checked, or
  - a plain template, when the guard rejected the model's sentence
- **"How I read your question":** the metric, the resolved period, the comparison, breakdowns, filters and any assumption. A wrong reading is visible, not hidden.
- **The same result view as the Metrics page:** the number, chart and table, receipt, SQL, and **Run it yourself**.

## The number guard (`src/insightflow/ai/narrate.py`)
The sentence model sees only the result's facts, as formatted strings: the value, comparison, change and up to 15 breakdown rows.
- **Every number in its sentence must appear in those facts,** either exactly or rounded to fewer decimal places. For example, £707,951.16 may be written £707,951.
- **A total, difference or share it worked out itself fails,** and so does any made-up figure.
- **On a failure, the sentence is thrown away** and replaced by a template built from the same facts. The rejected numbers are logged.

## Safety
- **The question is untrusted input.** It can only influence which valid request is chosen, and the user sees that request spelled out.
- **There's no free text in the SQL:**
  - identifiers come from the catalogue
  - values are bound parameters
  - the queries run read-only, as the app's role
- **Guests can ask too,** so there are limits:
  - 15 questions per browser session
  - a daily cap across all users (`AI_DAILY_LIMIT`, default 200)
  - at most 300 characters per question
  
  Groq's free tier allows about 30 requests a minute and 1,000 a day for this model. Each question makes two calls.
- **Every question is logged** in `audit.ai_log` (migration 009): the question, the plan, the outcome, the sentence and where it came from, tokens and time. The app can add rows but can't change or delete them. Each answered question's SQL is also logged in `audit.query_log`, like any metric query.

## Model and settings
| Setting | Default | Where |
|---|---|---|
| `GROQ_API_KEY` | none (the page explains it's off) | `.env` locally; Streamlit secrets when hosted, above any `[...]` heading |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | supports strict JSON schema on Groq; other models fall back to JSON-object mode, still validated |
| `AI_DAILY_LIMIT` | 200 | questions per 24 hours, all users together |

## Measuring it: plan accuracy
- **What:** `evaluation/ai_questions.yaml` has 41 questions:
  - 34 with the exact request they should become
  - 7 that must not run anything: a forecast, a "why", a missing metric, a single invoice, an injection attempt, the weather, and a budget split the budget doesn't have
- **How to run it:** `make ai-eval` runs every case through the planner and the same checks the app applies. No metric SQL runs. It writes `evaluation/results/ai_eval.json`.
- **What counts as a pass:**
  - the same metric (some cases accept two, such as "sales"), the same resolved months, the comparison, the breakdowns in any order, and the filters
  - for the 7 refusal cases, nothing runs
- **Why only plans are scored:** the numbers themselves come from the metric layer, which the metric benchmark already checks against independent ground truth.

**Result:** not measured yet. It needs a Groq key, and the first run's figure goes here and in the README.
