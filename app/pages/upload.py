import csv
import io
import tempfile
from pathlib import Path

import auth
import lib
import pandas as pd
import streamlit as st

from insightflow.auth import roles
from insightflow.ingest.gate import check
from insightflow.ingest.source_specs import BY_FILE
from insightflow.pipeline.run import run_pipeline

v = auth.require("upload")
lib.page_header("Upload a month", "Add the next month's source reports. Each file goes through the pre-load gate, "
                                  "then the full pipeline runs: bronze → silver → gold → 59 checks → reconciliation.")

st.markdown("Expected files (one per owner): " + ", ".join(f"`{n}`" for n in BY_FILE) +
            ". For the demo, the September 2026 files are in `data/drops/2026-09/` (created by `make generate`).")
files = st.file_uploader("Source report CSVs", type=["csv"], accept_multiple_files=True)

if files:
    st.subheader("Pre-load gate")
    results = []
    for f in files:
        rows = list(csv.reader(io.StringIO(f.getvalue().decode("utf-8-sig"))))
        g = check(f.name, rows[0] if rows else [], rows[1:] if rows else [])
        results.append(g)
        icon = {"pass": "🟢", "warn": "🟡", "block": "🔴"}[g.status]
        with st.expander(f"{icon} {f.name}: {g.status} · {g.rows:,} rows · {g.period_min or '?'}..{g.period_max or '?'}",
                         expanded=g.status != "pass"):
            for x in g.findings:
                (st.error if x.severity == "block" else st.warning)(f"**{x.code}**: {x.message}")
            if not g.findings:
                st.caption("No issues found.")
    blocked = [g.file_name for g in results if g.status == "block"]
    if blocked:
        st.error("Blocked files won't load: " + ", ".join(blocked) + ". The others will.")

    if st.button("Load and run the pipeline", type="primary"):
        with st.status("Running the pipeline…", expanded=True) as status, tempfile.TemporaryDirectory() as tmp:
            for f in files:
                (Path(tmp) / f.name).write_bytes(f.getvalue())
            st.write("Loading bronze, building silver and gold with dbt, running data-quality checks…")
            try:
                res = run_pipeline(Path(tmp), trigger="upload")
            except Exception as e:  # noqa: BLE001 - any failure is shown; the run is recorded as failed
                status.update(label="Pipeline failed", state="error")
                st.error(str(e))
                st.stop()
            with lib.as_app() as conn:
                roles.log_event(conn, v.email, v.role, "upload", {"files": [f.name for f in files],
                                                                "run_id": str(res.run_id), "status": res.status})
            status.update(label=f"Pipeline {res.status}", state="complete" if res.status == "succeeded" else "error")
        st.dataframe(pd.DataFrame([{"file": x.file_name, "result": x.status, "rows loaded": x.rows_loaded,
                                    "gate": x.gate.status if x.gate else "-"} for x in res.files]),
                     hide_index=True, width="stretch")
        if res.dq:
            st.success(res.dq.line())
        if res.recon:
            st.info("Reconciliation: " + ", ".join(f"{k} {v}" for k, v in sorted(res.recon.items())))
        st.caption("Re-run `make benchmark` with both data folders to extend the metric benchmark to the new month: "
                   "`uv run insightflow benchmark --data data/sources --data data/drops/2026-09`.")
