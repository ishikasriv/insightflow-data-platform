import json

import lib
import streamlit as st

lib.page_header("Pipeline runs", "Every run, what it loaded, what the pre-load gate found, and the data-quality "
                                 "score it ended with.")
if lib.no_data_notice():
    st.stop()

runs = lib.query("""SELECT to_char(r.started_at, 'YYYY-MM-DD HH24:MI') AS started, r.status, r.trigger,
                           r.started_by AS "by", round(r.quality_score * 100, 1) AS "quality %",
                           count(b.batch_id) FILTER (WHERE b.status = 'loaded') AS "files loaded",
                           count(b.batch_id) FILTER (WHERE b.status = 'blocked') AS "files blocked",
                           coalesce(sum(b.rows_loaded), 0) AS "rows loaded", r.notes, r.run_id
                    FROM ops.pipeline_runs r LEFT JOIN ops.load_batches b ON b.run_id = r.run_id
                    GROUP BY r.run_id ORDER BY r.started_at DESC LIMIT 50""")
if not runs.empty:
    last = runs.iloc[0]
    lib.kpi_cards([
        ("history", "Runs", len(runs), "most recent 50"),
        ("check_circle" if last["status"] == "succeeded" else "error", "Last run",
         "OK" if last["status"] == "succeeded" else str(last["status"]).capitalize(),
         f"{last['status']} · {last['started']}"),
        ("verified", "Last quality score",
         "n/a" if last["quality %"] is None or last["quality %"] != last["quality %"] else f"{last['quality %']}%",
         "weighted share of checks passed"),
        ("description", "Files loaded", int(runs["files loaded"].sum()),
         f"{int(runs['files blocked'].sum())} blocked by the gate"),
    ])
st.dataframe(runs.drop(columns=["run_id"]), hide_index=True, width="stretch")

st.subheader("Files and gate results")
batches = lib.query("""SELECT to_char(loaded_at, 'YYYY-MM-DD HH24:MI') AS at, file_name, source, status, gate_status,
                              rows_loaded, row_count, period_min, period_max, gate_findings, left(file_sha256, 12) AS sha256
                       FROM ops.load_batches ORDER BY loaded_at DESC LIMIT 50""")
for b in batches.itertuples():
    icon = {"pass": ":material/check_circle:", "warn": ":material/warning:", "block": ":material/block:"}[b.gate_status]
    with st.expander(f"{b.file_name} · {b.status} · {b.rows_loaded:,}/{b.row_count:,} rows · "
                     f"{b.period_min or '?'}..{b.period_max or '?'} · {b.at}", icon=icon):
        findings = b.gate_findings if isinstance(b.gate_findings, list) else json.loads(b.gate_findings or "[]")
        if not findings:
            st.caption("Gate passed with no findings.")
        for f in findings:
            (st.error if f["severity"] == "block" else st.warning)(f"**{f['code']}**: {f['message']}")
        st.caption(f"Source: {b.source or 'unknown'} · file fingerprint (sha256) {b.sha256}… "
                   "(the same content is never loaded twice)")
