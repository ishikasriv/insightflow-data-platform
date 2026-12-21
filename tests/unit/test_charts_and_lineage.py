"""Charts send real numbers to the browser, and the lineage graph works on a machine that never ran dbt."""
import sys
import types
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import charts

from insightflow.pipeline import lineage


@pytest.fixture
def drawn(monkeypatch):
    out = []
    monkeypatch.setattr(charts, "st", types.SimpleNamespace(altair_chart=lambda c, **_: out.append(c.to_dict())))
    return out


def _values(spec):
    return [row["v"] for rows in spec["datasets"].values() for row in rows]


def test_postgres_decimals_reach_the_browser_as_numbers(drawn):
    df = pd.DataFrame({"k": ["a", "b"], "g": ["x", "y"], "v": [Decimal("99.42"), Decimal("98.10")]})
    charts.trend(df, "k", "v", y_domain=(0, 100))
    charts.bars(df, "k", "v")
    charts.grouped(df, "k", "v", "g")
    assert len(drawn) == 3
    for spec in drawn:
        assert _values(spec) == [99.42, 98.10]


def test_trend_is_not_stacked_and_keeps_its_axis(drawn):
    charts.trend(pd.DataFrame({"k": ["a", "b"], "v": [99.42, 98.1]}), "k", "v", y_domain=(0, 100))
    y = drawn[0]["layer"][0]["encoding"]["y"]
    assert y["stack"] is None and y["scale"]["domain"] == [0, 100]


def test_lineage_falls_back_to_the_committed_snapshot(monkeypatch):
    def no_manifest():
        raise FileNotFoundError
    monkeypatch.setattr(lineage, "manifest", no_manifest)
    graph = lineage.app_graph()
    assert graph.startswith("digraph lineage") and "bronze.revenue_invoices" in graph and "fct_sales_line" in graph
