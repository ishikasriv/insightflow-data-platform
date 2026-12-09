"""InsightFlow Data Platform: Streamlit entry point. Run with `make app`."""
import sys
from pathlib import Path

# The `insightflow` package lives in src/. `uv run` installs it; on a host that only installs the
# dependencies, put src/ on the path so the app still finds it.
_SRC = str(Path(__file__).resolve().parents[1] / "src")
if _SRC not in sys.path:
    sys.path.append(_SRC)

import auth
import lib
import streamlit as st
import theme

st.set_page_config(page_title="InsightFlow Data Platform", page_icon=theme.MARK, layout="wide")
theme.apply()
lib._url()                 # hosted: make the database secret visible to the pipeline and dbt too
if problem := lib.hosted_database_problem():   # hosted but DATABASE_URL missing or misplaced
    st.error(problem)
    st.stop()

v = auth.viewer()          # shows the sign-in screen and stops if nobody is signed in (hosted)

data_pages = [
    st.Page("views/layers.py", title="Layers & lineage", icon=":material/account_tree:"),
    st.Page("views/data_quality.py", title="Data quality", icon=":material/verified:"),
    st.Page("views/profiling.py", title="Profiling", icon=":material/query_stats:"),
    st.Page("views/pipeline_runs.py", title="Pipeline runs", icon=":material/history:"),
]
if v.can("upload"):
    data_pages.append(st.Page("views/upload.py", title="Upload a month", icon=":material/cloud_upload:"))

pages = {
    "Overview": [st.Page("views/home.py", title="Home", icon=":material/space_dashboard:", default=True)],
    "Numbers": [
        st.Page("views/metrics.py", title="Metrics", icon=":material/monitoring:"),
        st.Page("views/ask.py", title="Ask a question", icon=":material/auto_awesome:"),
        st.Page("views/reconciliation.py", title="Reconciliation", icon=":material/balance:"),
        st.Page("views/sql_sandbox.py", title="SQL sandbox", icon=":material/terminal:"),
    ],
    "Data": data_pages,
}
if v.can("manage_users"):
    pages["Admin"] = [st.Page("views/admin.py", title="Users & activity", icon=":material/admin_panel_settings:")]

with st.sidebar:
    st.caption(":material/factory: Harbourline Components Ltd · synthetic sample data")
auth.sidebar(v)

st.navigation(pages).run()
