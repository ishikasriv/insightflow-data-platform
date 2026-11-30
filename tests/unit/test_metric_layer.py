"""Metric layer without a database: catalogue validation, periods, compiler safety rules, formatting."""
import unittest

import yaml
from pydantic import ValidationError

from insightflow.metrics import registry
from insightflow.metrics.compiler import MetricRequest, RequestError, compile_request
from insightflow.metrics.format import format_change, format_value, is_good
from insightflow.metrics.periods import Period, resolve


class CatalogueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat, cls.text, _ = registry.load()

    def test_catalogue_loads(self):
        self.assertGreaterEqual(len(self.cat.metrics), 20)
        self.assertEqual(self.cat.get("net_revenue").id, "NET_REVENUE")

    def test_dimensions_are_shared_across_base_facts(self):
        self.assertEqual(self.cat.dimensions("OPEX_PCT_REVENUE"), ["month", "region"])
        self.assertIn("product", self.cat.dimensions("GROSS_MARGIN_PCT"))
        self.assertEqual([a.id for a in self.cat.base_aggregates("GROSS_MARGIN_PCT")], ["MARGIN_NET_SALES", "COGS"])

    def _broken(self, mutate):
        data = yaml.safe_load(self.text)
        mutate(data)
        with self.assertRaises(ValidationError):
            registry.Catalogue.model_validate(data)

    def test_rejects_cycles_unknown_parts_and_bad_targets(self):
        def cycle(d):
            d["metrics"].append({"id": "LOOP_A", "name": "a", "description": "a", "type": "ratio",
                                 "numerator": "LOOP_B", "denominator": "NET_REVENUE", "format": "percent",
                                 "direction": "up"})
            d["metrics"].append({"id": "LOOP_B", "name": "b", "description": "b", "type": "difference",
                                 "a": "LOOP_A", "b": "NET_REVENUE", "format": "currency", "direction": "up"})
        self._broken(cycle)
        self._broken(lambda d: d["metrics"].append({"id": "X_RATIO", "name": "x", "description": "x", "type": "ratio",
                                                    "numerator": "NOPE", "denominator": "NET_REVENUE",
                                                    "format": "percent", "direction": "up"}))
        self._broken(lambda d: d["metrics"][0].update(target="GROSS_SALES"))       # target must be a budget metric
        self._broken(lambda d: d["metrics"][0].update(type="median"))               # closed set of formula types
        self._broken(lambda d: d["metrics"][0].update(fact="fct_unknown"))


class PeriodTests(unittest.TestCase):
    def test_fiscal_periods(self):
        self.assertEqual((resolve("Q1 FY27", "2026-09").start, resolve("Q1 FY27", "2026-09").end), ("2026-07", "2026-09"))
        self.assertEqual((resolve("FY26", "2026-09").start, resolve("FY26", "2026-09").end), ("2025-07", "2026-06"))
        self.assertEqual(resolve("fytd", "2026-08").start, "2026-07")
        self.assertEqual((resolve("last_quarter", "2026-08").start, resolve("last_quarter", "2026-08").end),
                         ("2026-04", "2026-06"))
        self.assertEqual(resolve("last_12_months", "2026-08").start, "2025-09")
        self.assertEqual(resolve("latest", "2026-08").label, "Aug 2026")
        self.assertEqual(resolve("Q1 FY27", "2026-09").label, "Q1 FY27 (Jul–Sep 2026)")

    def test_rejects_unknown_and_backwards(self):
        with self.assertRaises(ValueError):
            resolve("next year", "2026-08")
        with self.assertRaises(ValueError):
            resolve("2026-08..2026-01", "2026-08")


class CompilerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat, _, _ = registry.load()
        cls.aug = Period("2026-08", "2026-08", "Aug 2026")

    def test_budget_comparison_only_on_budget_dimensions(self):
        with self.assertRaisesRegex(RequestError, "budget isn't split by product"):
            compile_request(self.cat, MetricRequest("NET_REVENUE", self.aug, ["product"], {}, "target"))
        compile_request(self.cat, MetricRequest("NET_REVENUE", self.aug, ["region"], {}, "target"))  # allowed

    def test_unknown_dimension_and_no_target(self):
        with self.assertRaisesRegex(RequestError, "can't be broken down by 'region; drop table'"):
            compile_request(self.cat, MetricRequest("NET_REVENUE", self.aug, ["region; drop table"]))
        with self.assertRaisesRegex(RequestError, "no budget linked"):
            compile_request(self.cat, MetricRequest("DISCOUNT_RATE", self.aug, [], {}, "target"))
        with self.assertRaises(RequestError):
            compile_request(self.cat, MetricRequest("NET_REVENUE", self.aug, ["region", "product", "channel"]))

    def test_values_are_parameters_not_sql(self):
        evil = "EMEA'); DROP TABLE gold.fct_sales_line; --"
        cq = compile_request(self.cat, MetricRequest("NET_REVENUE", self.aug, [], {"region": [evil]}))
        self.assertEqual(cq.params["filter_region"], [evil])
        text = repr(cq.query)
        self.assertNotIn("DROP TABLE", text)

    def test_ratio_uses_ratio_of_totals_with_nullif(self):
        cq = compile_request(self.cat, MetricRequest("GROSS_MARGIN_PCT", self.aug))
        self.assertIn("NULLIF", repr(cq.query))


class FormatTests(unittest.TestCase):
    def test_values(self):
        self.assertEqual(format_value(707951.16, "currency"), "£707,951.16")
        self.assertEqual(format_value(0.4734, "percent"), "47.3%")
        self.assertEqual(format_value(None, "percent"), "n/a")
        self.assertEqual(format_value(1234, "number"), "1,234")

    def test_changes_and_flat(self):
        self.assertEqual(format_change(-58948.84, -0.0769, "currency"), ("−£58,948.84 (−7.7%)", False))
        self.assertEqual(format_change(0.021, None, "percent"), ("+2.1 pp", False))
        self.assertEqual(format_change(-0.0003, None, "percent"), ("±0.0 pp", True))
        self.assertTrue(is_good(-10, "down"))
        self.assertFalse(is_good(-10, "up"))
        self.assertIsNone(is_good(0, "up"))


if __name__ == "__main__":
    unittest.main()
