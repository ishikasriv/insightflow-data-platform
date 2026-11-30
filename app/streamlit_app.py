"""InsightFlow Data Platform: Streamlit entry point. Run with `make app`."""
import streamlit as st

st.set_page_config(page_title="InsightFlow Data Platform", page_icon="📊", layout="wide")

pages = {
    "Overview": [
        st.Page("pages/home.py", title="Home", icon="🏠", default=True),
    ],
    "Numbers": [
        st.Page("pages/metrics.py", title="Metrics", icon="🧮"),
        st.Page("pages/reconciliation.py", title="Reconciliation", icon="⚖️"),
        st.Page("pages/sql_sandbox.py", title="SQL sandbox", icon="🔎"),
    ],
    "Data": [
        st.Page("pages/layers.py", title="Layers & lineage", icon="🧱"),
        st.Page("pages/data_quality.py", title="Data quality", icon="✅"),
        st.Page("pages/profiling.py", title="Profiling", icon="📐"),
        st.Page("pages/pipeline_runs.py", title="Pipeline runs", icon="🕒"),
        st.Page("pages/upload.py", title="Upload a month", icon="⬆️"),
    ],
}

with st.sidebar:
    st.markdown("**InsightFlow Data Platform**")
    st.caption("Harbourline Components Ltd (sample data)")

st.navigation(pages).run()
