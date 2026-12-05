"""Metric benchmark: does every number the platform produces match an independent calculation?

For each case in evaluation/metric_cases.yaml:
  platform     : metric layer -> one SQL statement on gold (exactly what users see)
  ground truth : evaluation/ground_truth.py, plain Python on the raw CSV files (no shared code)
Values must agree within 0.005 (money, counts) or 1e-7 (ratios); breakdowns must return the
same keys. The database must have been loaded with exactly the files the ground truth reads;
otherwise the comparison would be meaningless and the run stops.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import uuid
from dataclasses import dataclass, field
from pathlib import Path

import psycopg
import yaml
from psycopg.types.json import Jsonb

from insightflow.config import ROOT, current_user
from insightflow.metrics import registry
from insightflow.metrics.service import data_context, run_metric

CASES = ROOT / "evaluation" / "metric_cases.yaml"
RESULTS = ROOT / "evaluation" / "results"
TOL_ABS, TOL_RATIO = 0.005, 1e-7


def _load_ground_truth():
    spec = importlib.util.spec_from_file_location("ground_truth", ROOT / "evaluation" / "ground_truth.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@dataclass
class CaseResult:
    id: str
    status: str                      # pass | fail | skipped
    metric: str
    period: str
    detail: str = ""
    mismatches: list[dict] = field(default_factory=list)
    keys_checked: int = 0


@dataclass
class BenchmarkResult:
    cases: list[CaseResult]
    files: dict[str, str]
    benchmark_id: uuid.UUID | None = None

    @property
    def passed(self) -> int:
        return sum(c.status == "pass" for c in self.cases)

    @property
    def failed(self) -> int:
        return sum(c.status == "fail" for c in self.cases)

    @property
    def skipped(self) -> int:
        return sum(c.status == "skipped" for c in self.cases)

    @property
    def accuracy(self) -> float | None:
        n = self.passed + self.failed
        return self.passed / n if n else None

    def line(self) -> str:
        acc = f"{self.accuracy:.1%}" if self.accuracy is not None else "n/a"
        return (f"Metric accuracy {acc}: {self.passed} of {self.passed + self.failed} cases match the independent "
                f"calculation ({self.failed} failed, {self.skipped} skipped)")


def _close(a, b, ratio: bool) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return abs(float(a) - float(b)) <= (TOL_RATIO if ratio else TOL_ABS)


def _norm_key(keys: dict[str, str], by: list[str]) -> tuple:
    return tuple(keys[d][:7] if d == "month" else keys[d] for d in by)


def file_hashes(folders: list[Path]) -> dict[str, str]:
    out = {}
    for f in folders:
        for p in sorted(Path(f).glob("*.csv")):
            out[str(p)] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def check_alignment(conn: psycopg.Connection, files: dict[str, str]) -> None:
    loaded = {r[0] for r in conn.execute("SELECT file_sha256 FROM ops.load_batches WHERE status = 'loaded'")}
    given = set(files.values())
    if loaded != given:
        raise RuntimeError(
            f"The database was loaded with different files than the ground truth will read "
            f"({len(loaded)} loaded vs {len(given)} given; {len(given - loaded)} not loaded, "
            f"{len(loaded - given)} loaded but not given). Pass the same --data folders that were loaded.")


def run_benchmark(conn: psycopg.Connection, folders: list[Path], record: bool = True) -> BenchmarkResult:
    gt_mod = _load_ground_truth()
    files = file_hashes(folders)
    check_alignment(conn, files)
    gt = gt_mod.GroundTruth([Path(f) for f in folders])
    cat, _, _ = registry.load()
    db_months = {r[0] for r in conn.execute("SELECT DISTINCT to_char(month_start, 'YYYY-MM') FROM gold.fct_sales_line")}
    cases = yaml.safe_load(CASES.read_text(encoding="utf-8"))["cases"]
    results = []
    for c in cases:
        by, flt, cmp = c.get("by") or [], c.get("filter") or {}, c.get("compare", "none")
        res = CaseResult(c["id"], "pass", c["metric"], c["period"])
        req_m = c.get("requires_month")
        if req_m and (req_m not in db_months or req_m not in gt.months()):
            res.status, res.detail = "skipped", f"needs {req_m}, which isn't loaded"
            results.append(res)
            continue
        start, end = gt_mod.period_months(c["period"])
        r = run_metric(conn, c["metric"], f"{start}..{end}", by, flt, cmp, log=False)
        if (r.request.period.start, r.request.period.end) != (start, end):
            res.status, res.detail = "fail", f"period resolved to {r.request.period} instead of {start}..{end}"
            results.append(res)
            continue
        ratio = cat.get(c["metric"]).format == "percent"
        exp = gt.value(c["metric"], start, end, by, flt)
        exp_cmp = None
        if cmp == "target":
            exp_cmp = gt.value(gt.targets[c["metric"]], start, end, by, flt)
        elif cmp in ("prior_year", "prior_period"):
            k = 12 if cmp == "prior_year" else gt_mod.months_in(start, end)
            exp_cmp = gt.value(c["metric"], gt_mod._shift(start, -k), gt_mod._shift(end, -k), by, flt, shift=k)

        actual = {(): (r.total.value, r.total.comparison_value)}
        if by:
            actual = {_norm_key(x.keys, by): (x.value, x.comparison_value) for x in r.rows}
        expected_keys = set(exp) | set(exp_cmp or {})
        if by and set(actual) != expected_keys:
            res.status = "fail"
            res.detail = f"keys differ: platform-only {sorted(set(actual) - expected_keys)[:5]}, " \
                         f"truth-only {sorted(expected_keys - set(actual))[:5]}"
        for key in sorted(expected_keys, key=str):
            got_v, got_c = actual.get(key, (None, None))
            checks = [("value", got_v, exp.get(key))]
            if exp_cmp is not None:
                checks.append(("comparison", got_c, exp_cmp.get(key)))
            for what, got, want in checks:
                res.keys_checked += 1
                if not _close(got, want, ratio):
                    res.status = "fail"
                    res.mismatches.append({"key": list(key), "what": what, "platform": got, "truth": want})
        if res.mismatches and not res.detail:
            res.detail = f"{len(res.mismatches)} value(s) differ"
        results.append(res)

    out = BenchmarkResult(results, files)
    if record:
        _record(conn, out)
    return out


def _record(conn: psycopg.Connection, b: BenchmarkResult) -> None:
    ctx = data_context(conn)
    _, text, sha = registry.load()
    version = registry.publish(conn, text, sha, current_user())
    b.benchmark_id = uuid.uuid4()
    details = [c.__dict__ for c in b.cases]
    conn.execute(
        """INSERT INTO ops.benchmark_runs (benchmark_id, pipeline_run_id, catalogue_version, cases, passed, failed,
               skipped, accuracy, data_files, details, created_by)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
        (b.benchmark_id, ctx["run_id"], version, len(b.cases), b.passed, b.failed, b.skipped, b.accuracy,
         Jsonb({Path(k).name + f" ({Path(k).parent.name})": v for k, v in b.files.items()}),
         Jsonb(json.loads(json.dumps(details, default=str))), current_user()))
    conn.commit()
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "latest.json").write_text(json.dumps({
        "summary": b.line(), "accuracy": b.accuracy, "passed": b.passed, "failed": b.failed, "skipped": b.skipped,
        "catalogue_version": version, "pipeline_run_id": str(ctx["run_id"]), "cases": details}, indent=2,
        default=str), encoding="utf-8")
