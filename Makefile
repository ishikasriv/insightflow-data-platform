# InsightFlow Data Platform. Targets grow milestone by milestone (see README "Roadmap").
# Requires: uv (Python 3.12) and Postgres.app. See README "Setup".

# Find uv and Postgres.app even in a shell that hasn't picked up the new PATH yet.
export PATH := $(HOME)/.local/bin:/Applications/Postgres.app/Contents/Versions/latest/bin:$(PATH)
# macOS ships GNU make 3.81, which looks up commands with the *original* PATH; running every
# recipe through a shell with the PATH above avoids that.
SHELL := env PATH=$(PATH) /bin/bash

IF := uv run insightflow

.PHONY: setup doctor db-init generate load pipeline dq-report benchmark ai-eval metric-demo app lineage docs status test lint

# dbt's profile reads the database user from IF_DB_USER (the pipeline sets it from DATABASE_URL).
export IF_DB_USER ?= $(USER)

setup:            ## Create the virtual env and install dependencies
	uv sync

doctor:           ## Check the toolchain: uv, Python 3.12, Postgres client and server
	@uv --version
	@uv run python -c "import sys; assert sys.version_info[:2] == (3, 12), sys.version; print('Python', sys.version.split()[0])"
	@psql --version
	@psql -d postgres -tAc "select version();"

db-init:          ## Create the database (if needed) and apply migrations
	$(IF) db-init

generate:         ## Write the backfill (Jul 2024-Aug 2026) and the Sep 2026 "new month" drop
	$(IF) generate --out data/sources --through 2026-08
	$(IF) generate --out data/drops/2026-09 --month 2026-09

load:             ## Load data/sources into bronze (gate, lineage, profiles)
	$(IF) load --dir data/sources

pipeline:         ## Load data/sources, rebuild silver/gold with dbt, record DQ results and reconciliation
	$(IF) pipeline --dir data/sources

dq-report:        ## Data-quality report for the latest pipeline run
	$(IF) dq-report

benchmark:        ## Check every metric case against the independent ground truth (data/sources)
	$(IF) benchmark --data data/sources

ai-eval:          ## Plan accuracy of the AI questions (needs GROQ_API_KEY in .env; ~6 minutes on the free tier)
	$(IF) ai-eval

metric-demo:      ## Example: net revenue vs budget by region, with receipt and runnable SQL
	$(IF) metric NET_REVENUE --period latest --by region --compare target

app:              ## Start the Streamlit app at http://localhost:8501
	uv run streamlit run app/streamlit_app.py --server.port 8501

lineage:          ## Regenerate docs/lineage.md from the dbt manifest
	$(IF) lineage

docs:             ## Interactive dbt docs with the lineage graph, at http://localhost:8080
	cd dbt/insightflow && uv run dbt docs generate --profiles-dir . && uv run dbt docs serve --profiles-dir . --port 8080

status:           ## Bronze row counts and recent load batches
	$(IF) status

test:             ## Run the test suite (integration tests need Postgres)
	uv run pytest -q

lint:
	uv run ruff check src tests evaluation app
