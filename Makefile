# InsightFlow Data Platform. Targets grow milestone by milestone (see README "Roadmap").
# Requires: uv (Python 3.12) and Postgres.app on PATH. See README "Setup".

PY := uv run python
GEN := $(PY) -m insightflow.generator.source_reports

.PHONY: setup doctor generate test

setup:            ## Create the virtual env and install dependencies
	uv sync

doctor:           ## Check the toolchain: uv, Python 3.12, Postgres client
	@uv --version
	@uv run python -c "import sys; assert sys.version_info[:2] == (3, 12), sys.version; print('Python', sys.version.split()[0])"
	@psql --version
	@psql -d postgres -c "select version();" -tA

generate:         ## Write the backfill (Jul 2024-Aug 2026) and the Sep 2026 "new month" drop
	$(GEN) --out data/sources --through 2026-08
	$(GEN) --out data/drops/2026-09 --month 2026-09

test:             ## Run the test suite
	uv run pytest -q
