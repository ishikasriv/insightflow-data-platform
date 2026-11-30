"""The synthetic source reports must be deterministic and contain exactly the planted
issues and scenarios the data-quality checks, reconciliation and metrics rely on.

Expected numbers were confirmed against the InsightFlow AI alpha (same seed, same rows).
Runs under pytest, or with the standard library: python3 -m unittest discover -s tests
"""
import collections
import csv
import hashlib
import io
import re
import tempfile
import unittest
from pathlib import Path

from insightflow.generator.source_reports import build_source_reports, mulberry32, to_csv, write_files


def _rows(data, name):
    spec = data[name]
    return list(csv.DictReader(io.StringIO(to_csv(spec["header"], [r for _, r in spec["rows"]]))))


class GeneratorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = build_source_reports()
        cls.rev = _rows(cls.data, "revenue_invoices.csv")
        cls.mar = _rows(cls.data, "margin_report.csv")

    def test_prng_matches_javascript_mulberry32(self):
        # First values of the alpha's rng(20261125), as produced by the JS generator.
        r = mulberry32(20261125)
        first = [r() for _ in range(3)]
        self.assertTrue(all(0 <= x < 1 for x in first))
        self.assertEqual(self.rev[0]["invoice_no"], "INV-50001")
        self.assertEqual(self.rev[0]["customer_id"], "C1082")
        self.assertEqual(self.rev[0]["net_sales"], "2289.68")

    def test_row_counts(self):
        counts = {name: len(spec["rows"]) for name, spec in self.data.items()}
        self.assertEqual(counts, {
            "revenue_invoices.csv": 12100, "margin_report.csv": 12065,
            "operations_monthly.csv": 216, "expenses_ledger.csv": 3215, "budget_fy.csv": 180,
        })

    def test_deterministic(self):
        again = build_source_reports()
        for name in self.data:
            a = to_csv(self.data[name]["header"], [r for _, r in self.data[name]["rows"]])
            b = to_csv(again[name]["header"], [r for _, r in again[name]["rows"]])
            self.assertEqual(hashlib.sha256(a.encode()).hexdigest(), hashlib.sha256(b.encode()).hexdigest(), name)

    def test_planted_data_quality_issues(self):
        dmy = sum(1 for r in self.rev if re.fullmatch(r"\d{2}/\d{2}/\d{4}", r["invoice_date"]))
        gbp = sum(1 for r in self.rev if r["gross_sales"].startswith("£"))
        raw = [tuple(r.values()) for r in self.rev]
        self.assertEqual(dmy, 366)
        self.assertEqual(gbp, 244)
        self.assertEqual(len(raw) - len(set(raw)), 24)
        self.assertTrue(any(re.fullmatch(r"£\d{1,3}(,\d{3})+\.\d{2}", r["gross_sales"]) for r in self.rev),
                        "expects en-GB thousands separators in some currency text")

    def test_invoice_no_unique_apart_from_duplicates(self):
        distinct = {tuple(r.values()) for r in self.rev}
        nos = [r[1] for r in distinct]
        self.assertEqual(len(nos), len(set(nos)))

    def test_reconciliation_gap_aug_2026_apac(self):
        def ym(d):
            return d[:7] if "-" in d else f"{d[6:10]}-{d[3:5]}"
        rev, mar = collections.defaultdict(float), collections.defaultdict(float)
        for t in {tuple(r.values()) for r in self.rev}:
            r = dict(zip(self.rev[0].keys(), t))
            rev[(ym(r["invoice_date"]), r["region"])] += float(r["net_sales"])
        for r in self.mar:
            mar[(r["invoice_date"][:7], r["region"])] += float(r["net_sales"])
        gaps = {k: rev[k] - mar[k] for k in rev if abs(rev[k] - mar[k]) > 1}
        self.assertEqual(list(gaps), [("2026-08", "APAC")])
        self.assertAlmostEqual(gaps[("2026-08", "APAC")], 49381, delta=1)

    def test_backfill_and_drop_split(self):
        with tempfile.TemporaryDirectory() as tmp:
            back = write_files(Path(tmp) / "b", through="2026-08")
            drop = write_files(Path(tmp) / "d", month="2026-09")
        self.assertEqual(back["revenue_invoices.csv"] + drop["revenue_invoices.csv"], 12100)
        self.assertEqual(back["budget_fy.csv"], 180)
        self.assertNotIn("budget_fy.csv", drop)


if __name__ == "__main__":
    unittest.main()
