import uuid

import auth
import charts
import lib
import streamlit as st

from insightflow.auth import roles
from insightflow.pipeline import reconcile

lib.page_header("Reconciliation", "The revenue report and the margin report must agree on net sales by month and "
                                  "region. Differences are never resolved silently: they're flagged until someone "
                                  "acknowledges them with a reason.")
if lib.no_data_notice():
    st.stop()
v = auth.viewer()

run = lib.latest_run()
df = lib.query("""SELECT month, region, value_a::float AS revenue_report, value_b::float AS margin_report, diff::float AS diff,
                         round(diff_pct * 100, 2) AS "diff %%", status, ack_by, ack_reason,
                         to_char(ack_at, 'YYYY-MM-DD HH24:MI') AS ack_at
                  FROM ops.reconciliation WHERE run_id = %s ORDER BY month, region""", (run["run_id"],))
open_df = df[df.status == "open"]
lib.kpi_cards([
    ("error", "Open differences", len(open_df), "flagged until someone gives a reason"),
    ("fact_check", "Acknowledged", int((df.status == "acknowledged").sum()), "reviewed, with a reason on record"),
    ("check_circle", "Within tolerance", int((df.status == "ok").sum()), "months × regions that agree"),
])
st.caption("Tolerance: a difference is flagged when it's more than £1 and more than 0.5% of the revenue-report value. "
           "Budget is never reconciled against actuals.")

chart = df.groupby(["month", "region"], as_index=False)["diff"].sum()
charts.grouped(chart, "month", "diff", "region", height=230, y_title="difference £")

st.subheader("Differences that need a look")
flagged = df[df.status != "ok"]
if flagged.empty:
    st.success("Every month and region agrees within tolerance.")
else:
    st.dataframe(flagged, hide_index=True, width="stretch")

if not open_df.empty and v.can("acknowledge"):
    with st.form("ack"):
        st.markdown("**Acknowledge a difference**")
        choice = st.selectbox("Difference", open_df.index,
                              format_func=lambda i: f"{open_df.month[i]} {open_df.region[i]}: "
                                                    f"{lib.fmt_gbp(open_df['diff'][i])}")
        reason = st.text_area("Reason (at least 10 characters)",
                              placeholder="e.g. APAC Aug invoices missing from the margin report; Tom B. is reissuing it.")
        if st.form_submit_button("Acknowledge"):
            try:
                with lib.as_app() as conn:
                    reconcile.acknowledge(conn, run["run_id"], "net_sales", open_df.month[choice],
                                          open_df.region[choice], v.email, reason)
                    roles.log_event(conn, v.email, v.role, "acknowledge",
                                    {"month": open_df.month[choice], "region": open_df.region[choice],
                                     "reason": reason.strip()})
                st.success("Acknowledged. It stays acknowledged on later runs only while the difference is unchanged.")
                st.rerun()
            except (ValueError, LookupError) as e:
                st.error(str(e))

with st.expander("All months and regions"):
    st.dataframe(df, hide_index=True, width="stretch")

st.subheader("Month-end sign-off")
month = lib.scalar("SELECT to_char(max(month_start), 'YYYY-MM') FROM gold.fct_sales_line")
open_upto = open_df[open_df.month <= month]

def signoff_form() -> None:
    with st.form("signoff"):
        st.markdown(f"Sign off **{month}** as reviewed.")
        approver = st.text_input("Approved by", value=v.name)
        ack, why = False, ""
        if len(open_upto):
            st.warning(f"{len(open_upto)} open difference(s) up to {month}. To approve anyway, tick and give a reason.")
            ack = st.checkbox("I've reviewed these differences and approve with them open.")
            why = st.text_area("Reason (at least 10 characters)", key="signoff_reason")
        if not st.form_submit_button("Approve month"):
            return
        if len(open_upto) and (not ack or len(why.strip()) < 10):
            st.error("Tick the box and give a reason of at least 10 characters.")
        elif not approver.strip():
            st.error("Enter the approver's name.")
        else:
            with lib.as_app() as conn:
                conn.execute("""INSERT INTO audit.approvals (approval_id, run_id, report_month, approver, decision,
                                    open_recon_count, ack_reason) VALUES (%s, %s, %s, %s, 'approved', %s, %s)""",
                             (uuid.uuid4(), run["run_id"], month, approver.strip(), len(open_upto),
                              why.strip() or None))
                roles.log_event(conn, v.email, v.role, "approve",
                                {"month": month, "open_differences": len(open_upto)})
            st.success(f"{month} approved by {approver.strip()}.")


if v.can("approve"):
    signoff_form()
else:
    st.info(f"Read-only: your role ({v.role}) can see differences and approvals but not acknowledge or approve.")
st.dataframe(lib.query("""SELECT report_month AS month, approver, decision, open_recon_count AS "open differences",
                                 ack_reason AS reason, to_char(decided_at, 'YYYY-MM-DD HH24:MI') AS at
                          FROM audit.approvals ORDER BY decided_at DESC LIMIT 20"""),
             hide_index=True, width="stretch")
st.caption("The database itself refuses an approval with open differences and no reason (a CHECK constraint on "
           "audit.approvals), so this rule can't be bypassed from another tool.")
