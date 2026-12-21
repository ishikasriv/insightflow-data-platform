"""Lineage diagram (bronze -> silver -> gold) generated from dbt's manifest.

Writes docs/lineage.md with a Mermaid flowchart that GitHub renders, so the lineage in the
docs is always the lineage that actually ran. Ephemeral "typed" models are shown as the
silver parsing step they are.
"""
from __future__ import annotations

from pathlib import Path

from insightflow.config import ROOT
from insightflow.pipeline.dbt_runner import manifest

# The hosted app never runs dbt before its first upload, so it has no manifest. It draws this committed
# snapshot instead. `make lineage` rewrites it; an integration test fails if it falls behind the models.
DOT_SNAPSHOT = ROOT / "docs" / "lineage.dot"

LAYER_ORDER = ["bronze", "seed", "silver", "gold"]


def _layer(node: dict) -> str:
    if node["resource_type"] == "source":
        return "bronze"
    if node["resource_type"] == "seed":
        return "seed"
    return node.get("schema") or "silver"


def mermaid(m: dict | None = None) -> str:
    m = m or manifest()
    nodes = {**m["nodes"], **m["sources"]}
    keep = {uid: n for uid, n in nodes.items() if n["resource_type"] in ("model", "source", "seed")}
    label = {uid: (f"bronze.{n['name']}" if n["resource_type"] == "source" else n["name"]) for uid, n in keep.items()}
    ids = {uid: f"n{i}" for i, uid in enumerate(sorted(keep))}
    lines = ["flowchart LR"]
    for layer in LAYER_ORDER:
        members = sorted(u for u, n in keep.items() if _layer(n) == layer)
        if not members:
            continue
        title = {"bronze": "Bronze (raw, as received)", "seed": "Reference data",
                 "silver": "Silver (typed, cleaned, quarantined)", "gold": "Gold (star schema)"}[layer]
        lines.append(f'  subgraph {layer}["{title}"]')
        lines.extend(f'    {ids[u]}["{label[u]}"]' for u in members)
        lines.append("  end")
    for uid in sorted(keep):
        for dep in sorted(set(keep[uid].get("depends_on", {}).get("nodes", []))):
            if dep in keep:
                lines.append(f"  {ids[dep]} --> {ids[uid]}")
    return "\n".join(lines)


def app_graph() -> str:
    """The graph for the app: from this machine's latest dbt run, or the committed snapshot if there is none."""
    try:
        return dot()
    except FileNotFoundError:
        return DOT_SNAPSHOT.read_text(encoding="utf-8")


def dot(m: dict | None = None) -> str:
    """Graphviz DOT version of the same lineage (for the app's lineage view)."""
    m = m or manifest()
    nodes = {**m["nodes"], **m["sources"]}
    keep = {uid: n for uid, n in nodes.items() if n["resource_type"] in ("model", "source", "seed")}
    # Dark theme: charcoal boxes, each layer told apart by its outline (bronze, grey, silver, gold).
    colours = {"bronze": ("#24170F", "#B8693A"), "seed": ("#1B1C20", "#5B6069"),
               "silver": ("#1A1D22", "#9AA7B5"), "gold": ("#251E10", "#E2A93B")}
    lines = ['digraph lineage {',
             ('  rankdir=LR; bgcolor="transparent"; fontcolor="#ECE8E3"; fontname="Helvetica"; '
              'node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=10, fontcolor="#ECE8E3", '
              'penwidth=1.2]; edge [color="#E2582B80", arrowsize=0.6];')]
    for layer in LAYER_ORDER:
        members = sorted(u for u, n in keep.items() if _layer(n) == layer)
        lines.append(f'  subgraph cluster_{layer} {{ label="{layer.title()}"; style="dashed,rounded"; color="#3A3D44";')
        for u in members:
            n = keep[u]
            name = f"bronze.{n['name']}" if n["resource_type"] == "source" else n["name"]
            lines.append(f'    "{u}" [label="{name}", fillcolor="{colours[layer][0]}", color="{colours[layer][1]}"];')
        lines.append("  }")
    for uid in sorted(keep):
        for dep in sorted(set(keep[uid].get("depends_on", {}).get("nodes", []))):
            if dep in keep:
                lines.append(f'  "{dep}" -> "{uid}";')
    lines.append("}")
    return "\n".join(lines)


def write_lineage_doc(path: Path = ROOT / "docs" / "lineage.md") -> Path:
    m = manifest()
    n_tests = sum(1 for n in m["nodes"].values() if n["resource_type"] == "test")
    body = (
        "# Data lineage\n\n"
        "Generated from dbt's manifest by `insightflow lineage`; regenerate after changing models.\n\n"
        "Each arrow means \"is built from\". Bronze tables are loaded by the Python bronze loader; "
        "everything to the right is built by dbt. `int_*__typed` models are the silver parsing step "
        "(compiled into the silver tables, not stored separately).\n\n"
        f"{n_tests} data-quality tests run between these layers; results are stored per run in `ops.dq_results`.\n\n"
        "```mermaid\n" + mermaid(m) + "\n```\n"
    )
    path.write_text(body, encoding="utf-8")
    DOT_SNAPSHOT.write_text(dot(m) + "\n", encoding="utf-8")
    return path
