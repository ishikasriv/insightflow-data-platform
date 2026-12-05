"""Load and validate the governed metric catalogue (metrics/catalogue.yml).

Validation happens before any SQL exists:
  * formula types are a closed set (aggregate | ratio | difference)
  * aggregates name a known fact; avg/sum/count_distinct name a column; `where` uses the fact's dimensions
  * ratio/difference parts exist, and no metric depends on itself (directly or indirectly)
  * a `target` exists and is an aggregate on the budget fact
The catalogue is versioned by content: any change gets a new version number in
ops.metric_catalogue_versions the first time it is used (see `publish`).
"""
from __future__ import annotations

import hashlib
from functools import cached_property
from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, Field, model_validator

from insightflow.config import ROOT

CATALOGUE_PATH = ROOT / "metrics" / "catalogue.yml"
MONTH = "month"  # the time dimension every fact supports (through its month column)


class Fact(BaseModel):
    description: str = ""
    source_file: str
    month_column: str
    dimensions: dict[str, str]          # dimension name -> fact column


class WhereClause(BaseModel):
    dimension: str
    values: list[str] = Field(min_length=1)


class _MetricBase(BaseModel):
    id: str = Field(pattern=r"^[A-Z][A-Z0-9_]{1,40}$")
    name: str
    description: str
    format: Literal["currency", "percent", "number"]
    direction: Literal["up", "down"]
    target: str | None = None


class AggregateMetric(_MetricBase):
    type: Literal["aggregate"]
    fact: str
    agg: Literal["sum", "avg", "count_rows", "count_distinct"]
    column: str | None = None
    where: list[WhereClause] = Field(default_factory=list)

    @model_validator(mode="after")
    def _column_needed(self):
        if self.agg != "count_rows" and not self.column:
            raise ValueError(f"{self.id}: agg '{self.agg}' needs a column")
        return self


class RatioMetric(_MetricBase):
    type: Literal["ratio"]
    numerator: str
    denominator: str


class DifferenceMetric(_MetricBase):
    type: Literal["difference"]
    a: str
    b: str


Metric = Annotated[AggregateMetric | RatioMetric | DifferenceMetric, Field(discriminator="type")]


class Catalogue(BaseModel):
    facts: dict[str, Fact]
    metrics: list[Metric]

    @model_validator(mode="after")
    def _validate(self):
        ids = [m.id for m in self.metrics]
        dupes = {i for i in ids if ids.count(i) > 1}
        if dupes:
            raise ValueError(f"Duplicate metric ids: {sorted(dupes)}")
        by_id = {m.id: m for m in self.metrics}
        for m in self.metrics:
            if isinstance(m, AggregateMetric):
                if m.fact not in self.facts:
                    raise ValueError(f"{m.id}: unknown fact {m.fact}")
                for w in m.where:
                    if w.dimension not in self.facts[m.fact].dimensions:
                        raise ValueError(f"{m.id}: 'where' dimension {w.dimension} isn't on {m.fact}")
            else:
                for part in self.parts(m):
                    if part not in by_id:
                        raise ValueError(f"{m.id}: refers to unknown metric {part}")
            if m.target:
                t = by_id.get(m.target)
                if not isinstance(t, AggregateMetric) or t.fact != "fct_budget_monthly":
                    raise ValueError(f"{m.id}: target {m.target} must be an aggregate on fct_budget_monthly")
        for m in self.metrics:
            self._check_cycle(m.id, by_id, ())
        return self

    @staticmethod
    def parts(m) -> list[str]:
        if isinstance(m, RatioMetric):
            return [m.numerator, m.denominator]
        if isinstance(m, DifferenceMetric):
            return [m.a, m.b]
        return []

    def _check_cycle(self, mid: str, by_id: dict, path: tuple[str, ...]) -> None:
        if mid in path:
            raise ValueError("Circular metric definition: " + " -> ".join((*path, mid)))
        for p in self.parts(by_id[mid]):
            self._check_cycle(p, by_id, (*path, mid))

    # ---- lookups --------------------------------------------------------------------
    @cached_property
    def by_id(self) -> dict[str, AggregateMetric | RatioMetric | DifferenceMetric]:
        return {m.id: m for m in self.metrics}

    def get(self, metric_id: str):
        try:
            return self.by_id[metric_id.upper()]
        except KeyError:
            raise KeyError(f"Unknown metric {metric_id}. Known: {', '.join(sorted(self.by_id))}") from None

    def base_aggregates(self, metric_id: str) -> list[AggregateMetric]:
        """The aggregate metrics a metric is built from, in first-seen order, without repeats."""
        out: list[AggregateMetric] = []

        def walk(mid: str) -> None:
            m = self.by_id[mid]
            if isinstance(m, AggregateMetric):
                if m not in out:
                    out.append(m)
            else:
                for p in self.parts(m):
                    walk(p)

        walk(metric_id)
        return out

    def dimensions(self, metric_id: str) -> list[str]:
        """Dimensions a metric can be broken down or filtered by: shared by all its base facts, plus month."""
        sets = [set(self.facts[a.fact].dimensions) for a in self.base_aggregates(metric_id)]
        shared = set.intersection(*sets) if sets else set()
        return [MONTH, *sorted(shared)]

    def formula_text(self, metric_id: str) -> str:
        m = self.by_id[metric_id]
        if isinstance(m, AggregateMetric):
            inner = m.column if m.agg != "count_rows" else "*"
            fn = {"sum": "SUM", "avg": "AVG", "count_rows": "COUNT", "count_distinct": "COUNT(DISTINCT"}[m.agg]
            body = f"{fn}({inner}))" if m.agg == "count_distinct" else f"{fn}({inner})"
            where = "".join(f" where {w.dimension} in ({', '.join(w.values)})" for w in m.where)
            return f"{body} from gold.{m.fact}{where}"
        if isinstance(m, RatioMetric):
            return f"{m.numerator} ÷ {m.denominator} (ratio of totals)"
        return f"{m.a} − {m.b}"


def load(path: Path = CATALOGUE_PATH) -> tuple[Catalogue, str, str]:
    """Return (catalogue, raw yaml text, sha256 of the text)."""
    text = path.read_text(encoding="utf-8")
    return Catalogue.model_validate(yaml.safe_load(text)), text, hashlib.sha256(text.encode()).hexdigest()


def publish(conn, text: str, sha: str, by: str) -> int:
    """Return the catalogue version for this content, creating a new version if it's new."""
    row = conn.execute("SELECT version FROM ops.metric_catalogue_versions WHERE sha256 = %s", (sha,)).fetchone()
    if row:
        return row[0]
    version = conn.execute("SELECT coalesce(max(version), 0) + 1 FROM ops.metric_catalogue_versions").fetchone()[0]
    conn.execute("""INSERT INTO ops.metric_catalogue_versions (version, sha256, catalogue_yaml, published_by)
                    VALUES (%s, %s, %s, %s)""", (version, sha, text, by))
    return version
