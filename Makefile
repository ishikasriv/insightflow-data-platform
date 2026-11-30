# InsightFlow Data Platform. Targets grow milestone by milestone (see README "Roadmap").
# Requires: uv (Python 3.12) and Postgres.app. See README "Setup".

# Find uv and Postgres.app even in a shell that hasn't picked up the new PATH yet.
export PATH := $(HOME)/.local/bin:/Applications/Postgres.app/Contents/Versions/latest/bin:$(PATH)
# macOS ships GNU make 3.81, which looks up commands with the *original* PATH; running every
# recipe through a shell with the PATH above avoids that.
SHELL := env PATH=$(PATH) /bin/bash

IF := uv run insightflow

.PHONY: setup doctor db-init generate load status test lint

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

status:           ## Bronze row counts and recent load batches
	$(IF) status

test:             ## Run the test suite (integration tests need Postgres)
	uv run pytest -q

lint:
	uv run ruff check src tests
