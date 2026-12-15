#!/usr/bin/env python3
"""Cross-domain hand-over contract loader & validator (PLAN.md Rules 2, 3, 5 & Appendix A).

Every published cross-domain quantity lives in `analysis/_shared/handover/<owner>.yaml`.
Enforces:
  - Rule 2 (One hand-over file per owner): valid schema, `owner == path.stem`, known domain,
    and only `analysis/<owner>/freshness.yaml` may list `<owner>.yaml` under `data:`.
  - Rule 3 (Placeholders + convergence): tracks `placeholder: true` at file and quantity level,
    verifies placeholder propagation into downstream survey rows and derived hand-over entries,
    and fails on any placeholder when `--no-placeholders` is passed.
  - Rule 5 (No loop between power and thermal / acyclic hand-over DAG): validates the
    quantity-level dependency graph (`depends_on: [owner.quantity, ...]`) has no cycles and
    that `power.dissipation` never depends (directly or transitively) on `thermal.*`.

CLI:
  ./run uv run python tools/handover.py --check [--no-placeholders]
  ./run uv run python tools/handover.py --list
  ./run uv run python tools/handover.py --graph
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
HANDOVER_DIR = REPO_ROOT / "analysis" / "_shared" / "handover"
ANALYSIS_DIR = REPO_ROOT / "analysis"

DOMAINS = (
    "power",
    "thermal",
    "sequencing",
    "rf_chain",
    "if_adc",
    "supply_noise",
    "layout",
    "clocks",
    "digital_io",
    "spurs",
    "bringup",
    "system",
)

# All 10 publishing physics domains (PLAN.md Appendix A; `bringup` and `system` publish no hand-over)
HANDOVER_OWNERS = (
    "power",
    "thermal",
    "sequencing",
    "rf_chain",
    "if_adc",
    "supply_noise",
    "layout",
    "clocks",
    "digital_io",
    "spurs",
)

REQUIRED_TOP_KEYS = ("owner", "schema_version", "producer", "producer_hash", "placeholder", "quantities")
REQUIRED_QTY_KEYS = ("value", "unit", "case", "validity_range", "placeholder")


class HandoverError(ValueError):
    """Raised when a hand-over file is missing, malformed, or violates Rules 2/3/5."""


def handover_path(owner: str, handover_dir: Path = HANDOVER_DIR) -> Path:
    return Path(handover_dir) / f"{owner}.yaml"


def list_handover_files(handover_dir: Path = HANDOVER_DIR) -> list[Path]:
    d = Path(handover_dir)
    if not d.is_dir():
        return []
    return sorted(p for p in d.glob("*.yaml") if p.is_file())


def load(owner: str, handover_dir: Path = HANDOVER_DIR) -> dict[str, Any]:
    """Load `analysis/_shared/handover/<owner>.yaml`."""
    p = handover_path(owner, handover_dir)
    if not p.is_file():
        raise HandoverError(f"hand-over file not found: {p}")
    data = yaml.safe_load(p.read_text())
    if not isinstance(data, dict):
        raise HandoverError(f"{p.name}: expected a YAML mapping")
    return data


def get_quantity(owner: str, name: str, handover_dir: Path = HANDOVER_DIR) -> tuple[Any, dict[str, Any]]:
    """Return `(value, metadata_dict)` for `owner.name`, raising HandoverError if absent."""
    doc = load(owner, handover_dir)
    qtys = doc.get("quantities") or {}
    if name not in qtys:
        raise HandoverError(f"hand-over {owner}.yaml has no quantity {name!r}")
    entry = dict(qtys[name])
    entry["owner"] = owner
    entry["quantity"] = name
    entry["is_placeholder"] = bool(doc.get("placeholder", False) or entry.get("placeholder", False))
    return entry["value"], entry


def producer_hash(paths: list[Path], repo: Path = REPO_ROOT) -> str:
    """Deterministic SHA-256 over the contents of producer input files."""
    h = hashlib.sha256()
    for p in sorted({Path(x).resolve() for x in paths if Path(x).is_file()}):
        try:
            rel = p.relative_to(repo.resolve()).as_posix()
        except ValueError:
            rel = p.as_posix()
        h.update(rel.encode("utf-8"))
        h.update(b"\0")
        h.update(p.read_bytes())
        h.update(b"\0")
    return h.hexdigest()


def write_handover(
    owner: str,
    *,
    producer: str,
    producer_hash_val: str,
    quantities: dict[str, dict[str, Any]],
    consumes: list[str] | None = None,
    handover_dir: Path = HANDOVER_DIR,
) -> Path:
    """Validate and write `analysis/_shared/handover/<owner>.yaml` cleanly."""
    any_ph = any(bool(q.get("placeholder", False)) for q in quantities.values())
    doc: dict[str, Any] = {
        "owner": owner,
        "schema_version": 1,
        "producer": producer,
        "producer_hash": producer_hash_val,
        "placeholder": any_ph,
        "consumes": sorted(set(consumes or [])),
        "quantities": quantities,
    }
    errs = validate_document(doc, expected_stem=owner)
    if errs:
        raise HandoverError(f"refusing to write invalid handover {owner}.yaml:\n" + "\n".join(errs))
    out = handover_path(owner, handover_dir)
    out.parent.mkdir(parents=True, exist_ok=True)
    header = (
        f"# Published cross-domain hand-over owned exclusively by analysis/{owner}/ (PLAN.md Rule 2 & Appendix A).\n"
        f"# Generated by {producer}; do not hand-edit.\n"
    )
    body = yaml.safe_dump(doc, sort_keys=False, width=110, allow_unicode=True)
    out.write_text(header + body)
    return out


def validate_document(doc: Any, *, expected_stem: str) -> list[str]:
    """Validate a single hand-over YAML structure (Rule 2)."""
    errs: list[str] = []
    where = f"{expected_stem}.yaml"
    if not isinstance(doc, dict):
        return [f"{where}: top-level document must be a mapping"]

    for key in REQUIRED_TOP_KEYS:
        if key not in doc:
            errs.append(f"{where}: missing required top-level key {key!r}")

    owner = doc.get("owner")
    if owner is not None:
        if owner != expected_stem:
            errs.append(f"{where}: owner {owner!r} does not match filename stem {expected_stem!r} (Rule 2)")
        if owner not in HANDOVER_OWNERS:
            errs.append(f"{where}: owner {owner!r} is not a publishing hand-over domain (valid: {', '.join(HANDOVER_OWNERS)})")

    if doc.get("schema_version") != 1:
        errs.append(f"{where}: unsupported schema_version {doc.get('schema_version')!r} (expected 1)")

    ph = doc.get("producer_hash")
    if not isinstance(ph, str) or not ph.strip():
        errs.append(f"{where}: producer_hash must be a non-empty string")

    file_placeholder = doc.get("placeholder")
    if not isinstance(file_placeholder, bool):
        errs.append(f"{where}: top-level 'placeholder' must be a boolean")

    qtys = doc.get("quantities")
    if not isinstance(qtys, dict) or not qtys:
        errs.append(f"{where}: 'quantities' must be a non-empty mapping")
        return errs

    any_qty_ph = False
    for qname, q in qtys.items():
        qw = f"{where}#quantities.{qname}"
        if not isinstance(q, dict):
            errs.append(f"{qw}: quantity entry must be a mapping")
            continue
        for k in REQUIRED_QTY_KEYS:
            if k not in q or q[k] is None:
                errs.append(f"{qw}: missing required key {k!r}")
        if "unit" in q and not isinstance(q["unit"], str):
            errs.append(f"{qw}: 'unit' must be a string")
        if "case" in q and not isinstance(q["case"], str):
            errs.append(f"{qw}: 'case' must be a string")
        if "validity_range" in q and (not isinstance(q["validity_range"], str) or not q["validity_range"].strip()):
            errs.append(f"{qw}: 'validity_range' must be a non-empty string")
        if "placeholder" in q and not isinstance(q["placeholder"], bool):
            errs.append(f"{qw}: 'placeholder' must be a boolean")
        if q.get("placeholder"):
            any_qty_ph = True
        deps = q.get("depends_on", [])
        if not isinstance(deps, list) or not all(isinstance(d, str) and "." in d for d in deps):
            errs.append(f"{qw}: 'depends_on' must be a list of 'owner.quantity' strings")
        else:
            for d in deps:
                dep_owner = d.split(".", 1)[0]
                if dep_owner not in DOMAINS:
                    errs.append(f"{qw}: depends_on references unknown domain {dep_owner!r} in {d!r}")

    if isinstance(file_placeholder, bool) and any_qty_ph and not file_placeholder:
        errs.append(f"{where}: at least one quantity has placeholder: true, so top-level placeholder must be true (Rule 3)")
    return errs


def check_freshness_ownership(analysis_dir: Path = ANALYSIS_DIR, handover_dir: Path = HANDOVER_DIR) -> list[str]:
    """Verify only `analysis/<owner>/freshness.yaml` lists `handover/<owner>.yaml` under `data:` (Rule 2)."""
    errs: list[str] = []
    hdir = Path(handover_dir).resolve()
    adir = Path(analysis_dir).resolve()
    if not adir.is_dir():
        return errs
    for dom in DOMAINS:
        fyaml = adir / dom / "freshness.yaml"
        if not fyaml.is_file():
            continue
        cfg = yaml.safe_load(fyaml.read_text()) or {}
        for pat in cfg.get("data", []) or []:
            # Resolve literal or glob paths relative to analysis/<dom>/
            matches = list((adir / dom).glob(pat))
            if not matches:
                cand = (adir / dom / pat).resolve()
                matches = [cand]
            for m in matches:
                rm = m.resolve()
                if rm.parent == hdir and rm.suffix == ".yaml":
                    if rm.stem != dom:
                        errs.append(
                            f"Rule 2 ownership violation: analysis/{dom}/freshness.yaml lists "
                            f"handover/{rm.name} under data:, but only analysis/{rm.stem}/ may write it"
                        )
    return errs


def build_dependency_graph(docs: dict[str, dict[str, Any]]) -> dict[str, list[str]]:
    """Build quantity-level DAG: `{ 'owner.qty': ['dep_owner.dep_qty', ...] }`."""
    graph: dict[str, list[str]] = {}
    for owner, doc in sorted(docs.items()):
        for qname, q in (doc.get("quantities") or {}).items():
            node = f"{owner}.{qname}"
            deps = list(q.get("depends_on", []) or []) if isinstance(q, dict) else []
            graph[node] = deps
            for d in deps:
                graph.setdefault(d, [])
    return graph


def build_domain_dependency_graph(docs: dict[str, dict[str, Any]]) -> dict[str, list[str]]:
    """Build domain/file-level DAG: `{ 'owner': ['upstream_owner', ...] }` (Rule 5 Option A)."""
    graph: dict[str, list[str]] = {}
    for owner, doc in sorted(docs.items()):
        ups: set[str] = set()
        for ref in doc.get("consumes", []) or []:
            up = str(ref).split(".", 1)[0]
            if up and up != owner:
                ups.add(up)
        for q in (doc.get("quantities") or {}).values():
            if not isinstance(q, dict):
                continue
            for ref in q.get("depends_on", []) or []:
                up = str(ref).split(".", 1)[0]
                if up and up != owner:
                    ups.add(up)
        graph[owner] = sorted(ups)
        for up in ups:
            graph.setdefault(up, [])
    return graph


def find_cycles(graph: dict[str, list[str]]) -> list[list[str]]:
    """Return any directed cycles found in `graph` via DFS."""
    WHITE, GRAY, BLACK = 0, 1, 2
    color: dict[str, int] = {n: WHITE for n in graph}
    stack: list[str] = []
    cycles: list[list[str]] = []

    def dfs(u: str) -> None:
        color[u] = GRAY
        stack.append(u)
        for v in graph.get(u, []):
            if color.get(v, WHITE) == GRAY:
                idx = stack.index(v)
                cycles.append(stack[idx:] + [v])
            elif color.get(v, WHITE) == WHITE:
                dfs(v)
        stack.pop()
        color[u] = BLACK

    for n in sorted(graph):
        if color[n] == WHITE:
            dfs(n)
    return cycles


def _reachable(graph: dict[str, list[str]], start: str) -> set[str]:
    seen: set[str] = set()
    stack = list(graph.get(start, []))
    while stack:
        n = stack.pop()
        if n not in seen:
            seen.add(n)
            stack.extend(graph.get(n, []))
    return seen


def check_dag_and_placeholders(
    docs: dict[str, dict[str, Any]],
    *,
    analysis_dir: Path = ANALYSIS_DIR,
    no_placeholders: bool = False,
) -> list[str]:
    """Check Rules 3 & 5 across all loaded hand-over docs and populated domain survey.json files."""
    errs: list[str] = []
    graph = build_dependency_graph(docs)

    # Rule 5: Acyclic quantity-level AND domain/file-level DAG (Option A)
    for cyc in find_cycles(graph):
        errs.append(f"Rule 5 quantity-level hand-over DAG cycle detected: {' -> '.join(cyc)}")

    dom_graph = build_domain_dependency_graph(docs)
    for cyc in find_cycles(dom_graph):
        errs.append(f"Rule 5 domain-level hand-over DAG cycle detected: {' -> '.join(cyc)}")

    # Rule 5 Option A explicit power/thermal invariant: power/ must never depend on thermal/
    if "power" in dom_graph and "thermal" in _reachable(dom_graph, "power"):
        errs.append(
            "Rule 5 Option A violation: power hand-over depends on thermal; power/ must evaluate "
            "at ambient (0..70 C) + rated_bound (155 C) without consuming thermal.yaml"
        )
    if "power.dissipation" in graph:
        bad_thermal = sorted(n for n in _reachable(graph, "power.dissipation") if n.startswith("thermal."))
        if bad_thermal:
            errs.append(
                f"Rule 5 violation: power.dissipation depends on {bad_thermal}; FPGA static current "
                f"must be evaluated at 100 C rated junction so power -> thermal stays open-loop"
            )

    # Determine placeholder status of every known quantity
    qty_ph: dict[str, bool] = {}
    for owner, doc in docs.items():
        fph = bool(doc.get("placeholder", False))
        for qname, q in (doc.get("quantities") or {}).items():
            qty_ph[f"{owner}.{qname}"] = bool(fph or (isinstance(q, dict) and q.get("placeholder", False)))

    # Rule 3: Placeholder propagation inside hand-overs
    for owner, doc in sorted(docs.items()):
        for qname, q in (doc.get("quantities") or {}).items():
            if not isinstance(q, dict):
                continue
            node = f"{owner}.{qname}"
            for dep in q.get("depends_on", []) or []:
                if qty_ph.get(dep, False) and not qty_ph.get(node, False):
                    errs.append(
                        f"Rule 3 placeholder propagation violation: {node} depends_on placeholder {dep} "
                        f"but is not tagged placeholder: true"
                    )

    # Rule 3: Placeholder propagation into domain sim/survey.json rows
    adir = Path(analysis_dir)
    if adir.is_dir():
        for dom in DOMAINS:
            sfile = adir / dom / "sim" / "survey.json"
            if not sfile.is_file():
                continue
            try:
                sdata = json.loads(sfile.read_text())
            except json.JSONDecodeError as exc:
                errs.append(f"analysis/{dom}/sim/survey.json: invalid JSON ({exc})")
                continue
            consumed = sdata.get("consumed_handovers", []) or []
            rows_obj = sdata.get("rows", [])
            rows_iter = rows_obj.values() if isinstance(rows_obj, dict) else rows_obj
            for r in rows_iter:
                if not isinstance(r, dict):
                    continue
                rid = r.get("id", "<unknown>")
                uses = r.get("uses_handover")
                if uses is None:
                    uses = consumed
                if isinstance(uses, str):
                    uses = [uses]
                row_ph = bool(r.get("placeholder", False))
                for ref in uses:
                    # ref may be "owner.qty" or "owner"
                    if "." in ref:
                        is_ph = qty_ph.get(ref, False)
                    else:
                        is_ph = bool((docs.get(ref) or {}).get("placeholder", False))
                    if is_ph and not row_ph:
                        errs.append(
                            f"Rule 3 placeholder propagation violation: analysis/{dom}/sim/survey.json "
                            f"row {rid!r} uses placeholder hand-over {ref!r} but is not tagged placeholder: true"
                        )
                if no_placeholders and row_ph:
                    errs.append(
                        f"Rule 3 (--no-placeholders): analysis/{dom}/sim/survey.json row {rid!r} "
                        f"still carries placeholder: true"
                    )

    if no_placeholders:
        for owner, doc in sorted(docs.items()):
            if doc.get("placeholder", False):
                errs.append(f"Rule 3 (--no-placeholders): handover/{owner}.yaml still carries placeholder: true")
            for qname, q in (doc.get("quantities") or {}).items():
                if isinstance(q, dict) and q.get("placeholder", False):
                    errs.append(f"Rule 3 (--no-placeholders): handover/{owner}.yaml#{qname} still carries placeholder: true")

    return errs


def validate_all(
    handover_dir: Path = HANDOVER_DIR,
    analysis_dir: Path = ANALYSIS_DIR,
    *,
    no_placeholders: bool = False,
) -> list[str]:
    """Run all hand-over checks (Rules 2, 3, 5). Returns list of error strings ([] = pass)."""
    errs: list[str] = []
    docs: dict[str, dict[str, Any]] = {}
    for p in list_handover_files(handover_dir):
        try:
            doc = yaml.safe_load(p.read_text())
        except yaml.YAMLError as exc:
            errs.append(f"{p.name}: YAML parse error: {exc}")
            continue
        d_errs = validate_document(doc, expected_stem=p.stem)
        errs.extend(d_errs)
        if isinstance(doc, dict) and isinstance(doc.get("owner"), str):
            docs[p.stem] = doc
    errs.extend(check_freshness_ownership(analysis_dir=analysis_dir, handover_dir=handover_dir))
    errs.extend(check_dag_and_placeholders(docs, analysis_dir=analysis_dir, no_placeholders=no_placeholders))
    return errs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Validate and inspect analysis/_shared/handover/*.yaml (Rules 2, 3, 5).")
    ap.add_argument("--check", action="store_true", help="Validate all hand-overs, ownership, DAG, and placeholder propagation")
    ap.add_argument("--no-placeholders", action="store_true", help="Fail if any hand-over or survey row is still a placeholder")
    ap.add_argument("--list", action="store_true", help="List published hand-over files and quantities")
    ap.add_argument("--graph", action="store_true", help="Print the quantity-level hand-over dependency graph")
    args = ap.parse_args(argv)

    if args.list:
        files = list_handover_files()
        if not files:
            print("(no hand-over files published yet)")
            return 0
        for p in files:
            doc = yaml.safe_load(p.read_text()) or {}
            ph = " [PLACEHOLDER]" if doc.get("placeholder") else ""
            qtys = ", ".join((doc.get("quantities") or {}).keys())
            print(f"{p.name}{ph}: {qtys}")
        return 0

    if args.graph:
        docs = {p.stem: (yaml.safe_load(p.read_text()) or {}) for p in list_handover_files()}
        g = build_dependency_graph(docs)
        for node, deps in sorted(g.items()):
            print(f"{node} <- {', '.join(deps) if deps else '(root)'}")
        return 0

    errs = validate_all(no_placeholders=args.no_placeholders)
    if errs:
        print(f"[handover] {len(errs)} error(s):", file=sys.stderr)
        for e in errs:
            print(f"  - {e}", file=sys.stderr)
        return 1
    files = list_handover_files()
    print(f"[handover] OK ({len(files)} hand-over file(s) validated)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
