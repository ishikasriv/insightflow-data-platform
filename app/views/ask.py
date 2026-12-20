"""Ask a question in plain English. The model fills in a metric request; the same compiler as the
Metrics page runs it, so the answer comes with the same receipt, SQL and "Run it yourself"."""
import os

import auth
import lib
import result_view
import streamlit as st

from insightflow.ai.ask import ask, asked_today
from insightflow.ai.groq_client import DEFAULT_MODEL, groq_complete
from insightflow.ai.planner import MAX_QUESTION_CHARS, load_dimension_values
from insightflow.metrics import registry
from insightflow.metrics.periods import Period

SESSION_LIMIT = 15
EXAMPLES = [
    "What was net revenue last month compared with budget, by region?",
    "How has the on-time shipping rate trended over the last 12 months?",
    "Which product category had the highest gross margin this fiscal year?",
    "Freight expense in APAC vs last year, by month, for Q1 FY27",
]

lib.page_header("Ask a question", "Ask about the metrics in plain English. An AI model only fills in the request "
                "(metric, period, filters); the number comes from the same governed SQL as the Metrics page.")
if lib.no_data_notice():
    st.stop()


def setting(name: str, default: str = "") -> str:
    try:
        if name in st.secrets:
            return str(st.secrets[name])
    except FileNotFoundError:
        pass
    return os.environ.get(name, default)


api_key, model = setting("GROQ_API_KEY"), setting("GROQ_MODEL", DEFAULT_MODEL)
daily_limit = int(setting("AI_DAILY_LIMIT", "200") or 200)
if not api_key:
    st.info("AI questions are switched off here: there's no `GROQ_API_KEY` secret. Add a free key from "
            "console.groq.com to `.env` (local) or the Streamlit secrets (hosted). Everything else works without it.")
    st.stop()

v = auth.viewer()
cat, _, _ = registry.load()


@st.cache_data(ttl=600, show_spinner=False)
def dimension_values() -> dict[str, list[str]]:
    with lib.as_app() as conn:
        return load_dimension_values(conn, cat)


with st.container(border=True):
    st.caption("Try one:")
    cols = st.columns(2)
    for i, ex in enumerate(EXAMPLES):
        if cols[i % 2].button(ex, key=f"ex{i}", width="stretch"):
            st.session_state.ask_text = ex
            st.session_state.ask_now = True
    with st.form("ask"):
        question = st.text_input("Your question", key="ask_text", max_chars=MAX_QUESTION_CHARS,
                                 placeholder="e.g. Discount rate in EMEA vs last year, by month")
        go = st.form_submit_button("Ask", type="primary")

if (go or st.session_state.pop("ask_now", False)) and question.strip():
    used = st.session_state.get("ask_count", 0)
    with lib.as_app() as conn:
        today = asked_today(conn)
    if used >= SESSION_LIMIT:
        st.warning(f"That's {SESSION_LIMIT} questions in this session, the limit for the free AI key. "
                   "The Metrics page has no limit.")
    elif today >= daily_limit:
        st.warning("The demo's daily AI allowance is used up. Try again tomorrow, or use the Metrics page.")
    else:
        st.session_state.ask_count = used + 1
        with st.spinner("Reading the question…"), lib.as_app() as conn:
            st.session_state.answer = ask(conn, question, groq_complete(api_key, model), model, v.email,
                                          dimension_values())
        st.session_state.pop("ask_ryo", None)

a = st.session_state.get("answer")
if a is None:
    st.html("""
<div class="if-steps">
  <div class="if-step"><div class="if-step-n">1</div><div><b>You ask</b><span>in plain English, up to 300 characters.</span></div></div>
  <div class="if-step"><div class="if-step-n">2</div><div><b>The model fills in a form</b><span>metric, period, filters. Code checks
    every field against the catalogue and gold.</span></div></div>
  <div class="if-step"><div class="if-step-n">3</div><div><b>Governed SQL answers</b><span>the same compiler as the Metrics page,
    with its receipt and SQL. The model never writes SQL.</span></div></div>
</div>""")
    st.caption(f"Model: {model} on Groq. Questions are logged with the plan the model made.")
    st.stop()

st.markdown(f"**Q:** {a.question}")
if a.result is None:
    if a.status == "not_answerable":
        st.info(f"The metric catalogue can't answer that: {a.message}")
    elif a.status == "invalid_plan":
        st.warning(f"I couldn't turn that into a valid request: {a.message} Try rephrasing, or build it on the "
                   "Metrics page.")
    else:
        st.error(a.message)
    with st.expander("What can I ask about?"):
        for m in cat.metrics:
            st.markdown(f"- **{m.name}**: {m.description}")
    st.stop()

st.success(a.narrative)
if a.narrative_source == "model":
    st.caption(f"Written by {model}. Every number in it was checked against the result below.")
elif a.rejected_numbers:
    st.caption(f"The model's sentence was withheld: it had numbers that aren't in the result "
               f"({', '.join(a.rejected_numbers)}). This plain summary is built from the result instead.")
else:
    st.caption("Plain summary built from the result.")

req = a.request
per: Period = req.period
cmp_text = {"none": "none", "target": "budget", "prior_year": "same period last year",
            "prior_period": "previous period"}[req.comparison]
with st.container(border=True):
    st.markdown(":material/fact_check: **How I read your question** (check this: it's what was run)")
    c1, c2, c3 = st.columns(3)
    c1.markdown(f"**Metric:** {cat.get(req.metric_id).name} (`{req.metric_id}`)")
    c1.markdown(f"**Period:** {per.label} (`{req.period_text}`)")
    c2.markdown(f"**Compare with:** {cmp_text}")
    c2.markdown(f"**Break down by:** {', '.join(req.breakdown) or 'nothing'}")
    c3.markdown("**Filters:** " + ("; ".join(f"{k} = {', '.join(vs)}" for k, vs in req.filters.items()) or "none"))
    if req.assumptions:
        c3.markdown(f"**Assumed:** {req.assumptions}")

result_view.render(a.result, cat, "ask")
