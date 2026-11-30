# Changelog

## 2026-11-30: M0 started
- New project, separate from the InsightFlow AI prototype (left unchanged; reference docs copied to `docs/context/`).
- `src/insightflow/generator/source_reports.py`: Python port of the alpha's sample-data generator.
  - Verified identical to the alpha: 12,100 / 12,065 / 216 / 3,215 / 180 rows; 366 DD/MM dates, 244 "£" amounts, 24 duplicates; Aug 2026 APAC reconciliation gap of £49,381.
  - Adds a backfill/new-month split (`--through 2026-08`, `--month 2026-09`) for the upload demo.
- 7 generator tests (pass on Python 3.9 and pytest).
- Scaffold: `pyproject.toml` (Python 3.12, psycopg 3, dbt-core/dbt-postgres, Streamlit, pydantic), Makefile, `.env.example`, `.gitignore`.
- Decision log DEC-001 to DEC-008.
- **Not done yet:** Python 3.12 and Postgres aren't installed, so `make setup` and `make doctor` haven't run. Dependency pins are unverified.
