"""Pre-load gate and column profiler: the planted issues are found, bad files are blocked."""
import csv
import io
import unittest

from insightflow.generator.source_reports import build_source_reports, to_csv
from insightflow.ingest.gate import check
from insightflow.profiling.profiler import classify, parse_number, profile_table


def _file(data, name):
    spec = data[name]
    rows = list(csv.reader(io.StringIO(to_csv(spec["header"], [r for _, r in spec["rows"]]))))
    return rows[0], rows[1:]


def _codes(result):
    return {f.code: f for f in result.findings}


class ProfilerTests(unittest.TestCase):
    def test_classify(self):
        self.assertEqual(classify("2026-09-30"), "iso_date")
        self.assertEqual(classify("30/09/2026"), "dd/mm/yyyy")
        self.assertEqual(classify("2026-02-30"), "text")          # not a real date
        self.assertEqual(classify("1234.5"), "plain_number")
        self.assertEqual(classify("£1,234.50"), "currency_text")
        self.assertEqual(classify(""), "empty")
        self.assertEqual(classify("EMEA"), "text")

    def test_parse_number(self):
        self.assertEqual(parse_number("£1,234.50"), 1234.5)
        self.assertEqual(parse_number("(£12.00)"), -12.0)
        self.assertEqual(parse_number("-3"), -3.0)
        self.assertIsNone(parse_number("EMEA"))

    def test_revenue_profile_shows_planted_patterns(self):
        h, body = _file(build_source_reports(), "revenue_invoices.csv")
        prof = {p.column: p for p in profile_table(h, body)}
        self.assertEqual(prof["invoice_date"].inferred_type, "date")
        self.assertEqual(prof["invoice_date"].pattern_counts["dd/mm/yyyy"], 366)
        self.assertEqual((prof["invoice_date"].min_value, prof["invoice_date"].max_value), ("2024-07-01", "2026-09-28"))
        self.assertEqual(prof["gross_sales"].inferred_type, "number")
        self.assertEqual(prof["gross_sales"].pattern_counts["currency_text"], 244)
        self.assertEqual(prof["region"].inferred_type, "text")
        self.assertEqual(prof["region"].distinct_count, 4)
        self.assertEqual(prof["invoice_no"].distinct_count, 12100 - 24)


class GateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = build_source_reports()

    def test_generated_files(self):
        expected = {"revenue_invoices.csv": "warn", "margin_report.csv": "pass", "operations_monthly.csv": "pass",
                    "expenses_ledger.csv": "pass", "budget_fy.csv": "pass"}
        for name, status in expected.items():
            h, body = _file(self.data, name)
            self.assertEqual(check(name, h, body).status, status, name)

    def test_revenue_warnings(self):
        h, body = _file(self.data, "revenue_invoices.csv")
        c = _codes(check("revenue_invoices.csv", h, body))
        self.assertEqual(c["MIXED_DATE_FORMATS"].count, 366)
        self.assertEqual(c["CURRENCY_TEXT_NUMBERS"].count, 244)
        self.assertEqual(c["DUPLICATE_ROWS"].count, 24)
        self.assertIn("AMBIGUOUS_SLASH_DATES", c)

    def test_blocks_summarised_report(self):
        h = ["region", "Jul 2026", "Aug 2026", "Sep 2026"]
        r = check("budget_fy.csv", h, [["EMEA", "1", "2", "3"]])
        self.assertEqual(r.status, "block")
        self.assertIn("SUMMARISED_REPORT", _codes(r))

    def test_blocks_missing_columns(self):
        h, body = _file(self.data, "margin_report.csv")
        i = h.index("cogs")
        r = check("margin_report.csv", h[:i] + h[i + 1:], [row[:i] + row[i + 1:] for row in body])
        self.assertEqual(r.status, "block")
        self.assertIn("cogs", _codes(r)["MISSING_COLUMNS"].message)

    def test_blocks_unknown_and_empty(self):
        self.assertIn("UNKNOWN_SOURCE", _codes(check("sales_pivot.xlsx", ["a"], [["1"]])))
        self.assertIn("EMPTY_FILE", _codes(check("budget_fy.csv", ["month", "region", "line", "amount"], [])))

    def test_blocks_non_numeric_and_bad_dates(self):
        h = ["month", "region", "line", "amount"]
        rows = [["2026-07-01", "EMEA", "Revenue", "n/a"]] * 10
        c = _codes(check("budget_fy.csv", h, rows))
        self.assertIn("NON_NUMERIC_COLUMN", c)
        rows = [["July", "EMEA", "Revenue", "100"]] * 10
        self.assertIn("NO_DATE_COLUMN", _codes(check("budget_fy.csv", h, rows)))

    def test_empty_thresholds(self):
        h = ["month", "region", "line", "amount"]
        mostly = [["2026-07-01", "" if i < 3 else "EMEA", "Revenue", "1"] for i in range(10)]
        self.assertEqual(_codes(check("budget_fy.csv", h, mostly))["COLUMN_MOSTLY_EMPTY"].count, 3)
        almost = [["2026-07-01", "" if i < 10 else "EMEA", "Revenue", "1"] for i in range(11)]
        self.assertEqual(check("budget_fy.csv", h, almost).status, "block")

    def test_extra_columns_warn_only(self):
        h, body = _file(self.data, "budget_fy.csv")
        r = check("budget_fy.csv", h + ["comment"], [row + [""] for row in body])
        self.assertEqual(r.status, "warn")
        self.assertIn("EXTRA_COLUMNS", _codes(r))


if __name__ == "__main__":
    unittest.main()
