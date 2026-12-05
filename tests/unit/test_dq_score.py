"""Quality score: error-severity checks weigh 3, warn-severity checks weigh 1; skipped checks don't count."""
import unittest

from insightflow.pipeline.dq_results import check_rows, summarise


def row(severity, status):
    return {"severity": severity, "status": status}


class QualityScoreTests(unittest.TestCase):
    def test_all_pass(self):
        s = summarise([row("error", "pass"), row("warn", "pass")])
        self.assertEqual((s.passed, s.warned, s.failed, s.score), (2, 0, 0, 1.0))

    def test_weights(self):
        # 2 error checks pass (6), 1 warn check warns (0 of 1) -> 6 / 7
        s = summarise([row("error", "pass"), row("error", "pass"), row("warn", "warn")])
        self.assertAlmostEqual(s.score, 6 / 7)
        self.assertEqual(s.line(), "Quality score 85.7%: 2 of 3 checks passed (1 warning, 0 failed)")

    def test_error_failure_costs_more_than_warning(self):
        a = summarise([row("error", "fail"), row("warn", "pass")])   # 1 / 4
        b = summarise([row("error", "pass"), row("warn", "warn")])   # 3 / 4
        self.assertLess(a.score, b.score)
        self.assertEqual(a.failed, 1)

    def test_skipped_ignored_and_empty(self):
        self.assertEqual(summarise([row("error", "pass"), row("error", "skipped")]).score, 1.0)
        self.assertIsNone(summarise([]).score)

    def test_check_rows_reads_dbt_artifacts(self):
        run_results = {"results": [
            {"unique_id": "model.insightflow.fct_sales_line", "status": "success"},
            {"unique_id": "test.insightflow.unique_fct_sales_line_invoice_no.abc", "status": "pass", "failures": 0},
            {"unique_id": "test.insightflow.assert_net_sales_reconciles", "status": "warn", "failures": 1},
        ]}
        manifest = {"nodes": {
            "model.insightflow.fct_sales_line": {"schema": "gold"},
            "test.insightflow.unique_fct_sales_line_invoice_no.abc": {
                "config": {"severity": "ERROR"}, "test_metadata": {"name": "unique"}, "column_name": "invoice_no",
                "attached_node": "model.insightflow.fct_sales_line",
                "depends_on": {"nodes": ["model.insightflow.fct_sales_line"]}},
            "test.insightflow.assert_net_sales_reconciles": {
                "config": {"severity": "warn"}, "name": "assert_net_sales_reconciles",
                "depends_on": {"nodes": ["model.insightflow.fct_sales_line"]}},
        }}
        rows = {r["check_id"].split(".")[2]: r for r in check_rows(run_results, manifest)}
        self.assertEqual(len(rows), 2)  # models are not checks
        self.assertEqual((rows["unique_fct_sales_line_invoice_no"]["kind"],
                          rows["unique_fct_sales_line_invoice_no"]["severity"],
                          rows["unique_fct_sales_line_invoice_no"]["layer"]), ("unique", "error", "gold"))
        self.assertEqual((rows["assert_net_sales_reconciles"]["severity"],
                          rows["assert_net_sales_reconciles"]["status"],
                          rows["assert_net_sales_reconciles"]["failures"]), ("warn", "warn", 1))


if __name__ == "__main__":
    unittest.main()
