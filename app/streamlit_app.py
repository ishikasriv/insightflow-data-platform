"""InsightFlow Data Platform: Streamlit entry point. Run with `make app`."""
import auth
import streamlit as st

st.set_page_config(page_title="InsightFlow Data Platform", page_icon="📊", layout="wide")

v = auth.viewer()          # shows the sign-in screen and stops if nobody is signed in (hosted)

data_pages = [
    st.Page("pages/layers.py", title="Layers & lineage", icon="🧱"),
    st.Page("pages/data_quality.py", title="Data quality", icon="✅"),
    st.Page("pages/profiling.py", title="Profiling", icon="📐"),
    st.Page("pages/pipeline_runs.py", title="Pipeline runs", icon="🕒"),
]
if v.can("upload"):
    data_pages.append(st.Page("pages/upload.py", title="Upload a month", icon="⬆️"))

pages = {
    "Overview": [st.Page("pages/home.py", title="Home", icon="🏠", default=True)],
    "Numbers": [
        st.Page("pages/metrics.py", title="Metrics", icon="🧮"),
        st.Page("pages/reconciliation.py", title="Reconciliation", icon="⚖️"),
        st.Page("pages/sql_sandbox.py", title="SQL sandbox", icon="🔎"),
    ],
    "Data": data_pages,
}
if v.can("manage_users"):
    pages["Admin"] = [st.Page("pages/admin.py", title="Users & activity", icon="👥")]

with st.sidebar:
    st.markdown("**InsightFlow Data Platform**")
    st.caption("Harbourline Components Ltd (sample data)")
auth.sidebar(v)

st.navigation(pages).run()
