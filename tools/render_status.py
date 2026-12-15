#!/usr/bin/env python3
"""Render the live auto-generated status block inside STATUS.md.

Updates only the region between `<!-- status:begin -->` and `<!-- status:end -->`
from authoritative repo files:
  - live goals & directives (`docs/goals/*.md`, `docs/directives/*.md`)
  - Pillar 3 domain stages & survey counts (`analysis/index.yaml`)
  - planned evaluations & audit coverage (`spec/evaluations.yaml`, `tools/evaluations.py`, `analysis/*/audit.yaml`)
  - findings register counts (`spec/findings.yaml`)

Usage:
    ./run uv run python tools/render_status.py          # update STATUS.md in place
    ./run uv run python tools/render_status.py --check  # exit 1 if STATUS.md is behind; writes nothing
    ./run uv run python tools/render_status.py --print  # print the rendered block to stdout
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from pathlib import Path

import yaml

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import evaluations as EV  # noqa: E402

BEGIN = "<!-- status:begin -->"
END = "<!-- status:end -->"
STATUS_FILE = Path("STATUS.md")


def _header_field(text: str, key: str) -> str:
    m = re.search(rf"^{re.escape(key)}:\s*(.+?)\s*$", text, re.M)
    return m.group(1) if m else ""


def _read_goals(root: Path) -> list[dict]:
    goals_dir = root / "docs" / "goals"
    dirs_dir = root / "docs" / "directives"
    directives_by_goal: dict[str, list[tuple[str, str]]] = {}
    if dirs_dir.is_dir():
        for p in sorted(dirs_dir.glob("*.md")):
            txt = p.read_text()
            g = _header_field(txt, "Goal")
            st = _header_field(txt, "Status")
            if g:
                directives_by_goal.setdefault(g, []).append((p.stem, st))

    rows: list[dict] = []
    if goals_dir.is_dir():
        for p in sorted(goals_dir.glob("*.md")):
            txt = p.read_text()
            name = p.stem
            status = _header_field(txt, "Status") or "unknown"
            dlist = directives_by_goal.get(name, [])
            done = sum(1 for _, s in dlist if s == "done")
            rows.append({
                "name": name,
                "status": status,
                "done": done,
                "total": len(dlist),
            })
    return rows


def _read_domains(root: Path) -> dict:
    idx_path = root / "analysis" / "index.yaml"
    domains: list[dict] = []
    if idx_path.is_file():
        data = yaml.safe_load(idx_path.read_text()) or {}
        domains = [d for d in (data.get("domains") or []) if isinstance(d, dict)]

    stages = Counter(str(d.get("stage", "empty")) for d in domains)
    total_rows = sum(int(d.get("rows") or 0) for d in domains)
    total_flagged = sum(int(d.get("flagged") or 0) for d in domains)

    auditable = [str(d["name"]) for d in domains if d.get("name") and str(d["name"]) not in EV.NO_AUDIT]
    audited = [
        dom for dom in auditable
        if (root / "analysis" / dom / "audit.yaml").is_file()
    ]
    return {
        "total": len(domains),
        "stages": stages,
        "rows": total_rows,
        "flagged": total_flagged,
        "audited": len(audited),
        "auditable": len(auditable),
    }


def _read_evaluations(root: Path) -> dict:
    reg = EV.load_register(root)
    st = EV.statuses(root, reg)
    counts = Counter(st.values())
    return {
        "total": len(st),
        "planned": counts.get("planned", 0),
        "done": counts.get("done", 0),
        "flagged": counts.get("flagged", 0),
        "not_evaluated": counts.get("not evaluated", 0),
    }


def _read_findings(root: Path) -> dict:
    p = root / "spec" / "findings.yaml"
    findings: list[dict] = []
    if p.is_file():
        data = yaml.safe_load(p.read_text()) or {}
        findings = [f for f in (data.get("findings") or []) if isinstance(f, dict)]

    by_status = Counter(str(f.get("status", "unknown")) for f in findings)
    by_sev = Counter(str(f.get("severity", "?")) for f in findings)
    undisp = sum(
        1 for f in findings
        if f.get("status") != "closed" and not f.get("disposition")
    )
    return {
        "total": len(findings),
        "by_status": by_status,
        "by_sev": by_sev,
        "undispositioned": undisp,
    }


def render_block(root: Path = ROOT) -> str:
    """Render the markdown between BEGIN and END markers (exclusive of markers)."""
    goals = _read_goals(root)
    doms = _read_domains(root)
    ev = _read_evaluations(root)
    fn = _read_findings(root)

    lines: list[str] = [
        "*Generated from `docs/goals/`, `docs/directives/`, `analysis/index.yaml`, "
        "`spec/evaluations.yaml`, and `spec/findings.yaml` by `tools/render_status.py` — do not edit this block by hand.*",
        "",
        "### Live goals",
        "",
        "| Goal | Status | Directives |",
        "|---|---|---|",
    ]
    if goals:
        for g in goals:
            lines.append(f"| [`{g['name']}`](docs/goals/{g['name']}.md) | {g['status']} | {g['done']}/{g['total']} done |")
    else:
        lines.append("| *(none)* | — | — |")

    lines += [
        "",
        "Finished, superseded, and shelved goals live in [`docs/history/README.md`](docs/history/README.md).",
        "",
        "### Analysis & findings snapshot",
        "",
        "| Register | Snapshot | Details |",
        "|---|---|---|",
    ]

    stage_parts = []
    for k in ("prototype", "breadth", "depth", "empty"):
        if doms["stages"].get(k):
            stage_parts.append(f"{doms['stages'][k]} {k}")
    for k, v in sorted(doms["stages"].items()):
        if k not in ("prototype", "breadth", "depth", "empty"):
            stage_parts.append(f"{v} {k}")
    dom_str = (
        f"{doms['total']} domains ({', '.join(stage_parts) or 'none'}); "
        f"{doms['rows']} survey rows ({doms['flagged']} flagged); "
        f"{doms['audited']}/{doms['auditable']} audited"
    )
    ev_str = (
        f"{ev['total']} planned evaluations: "
        f"{ev['done']} done, {ev['flagged']} flagged, "
        f"{ev['not_evaluated']} not evaluated, {ev['planned']} planned"
    )
    bs = fn["by_status"]
    sv = fn["by_sev"]
    fn_str = (
        f"{fn['total']} findings "
        f"({bs.get('open', 0)} open, {bs.get('confirmed', 0)} confirmed, "
        f"{bs.get('corrected', 0)} corrected, {bs.get('closed', 0)} closed) — "
        f"severity A: {sv.get('A', 0)}, B: {sv.get('B', 0)}, C: {sv.get('C', 0)} — "
        f"{fn['undispositioned']} non-closed without Step 5 disposition"
    )

    lines += [
        f"| Domains (`analysis/index.yaml`) | {dom_str} | [`analysis/INDEX.md`](analysis/INDEX.md) |",
        f"| Evaluations (`spec/evaluations.yaml`) | {ev_str} | [`docs/evaluations.md`](docs/evaluations.md) |",
        f"| Findings (`spec/findings.yaml`) | {fn_str} | [`docs/findings.md`](docs/findings.md) |",
    ]
    return "\n".join(lines) + "\n"


def replace_block(text: str, block: str) -> str:
    """Replace the block between BEGIN and END markers in `text`."""
    if BEGIN not in text or END not in text:
        raise ValueError(f"STATUS.md must contain both {BEGIN!r} and {END!r} markers")
    start = text.index(BEGIN) + len(BEGIN)
    end = text.index(END)
    if end < start:
        raise ValueError(f"{END!r} appears before {BEGIN!r}")
    return text[:start] + "\n" + block + text[end:]


def without_progress(text: str) -> str:
    """`text` without the goal rows. friday itself changes a goal's status and done count (start, finish, accept, land)
    and does not render this page, so a test that compared them would fail in the middle of every goal."""
    return re.sub(r"^\| \[`[^`]+`\]\(docs/goals/.*\n", "", text, flags=re.M)


def main(argv: list[str] | None = None, *, root: Path = ROOT) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="exit 1 if STATUS.md is behind; write nothing")
    ap.add_argument("--print", dest="do_print", action="store_true", help="print the rendered block to stdout")
    a = ap.parse_args(argv)

    block = render_block(root)
    if a.do_print:
        sys.stdout.write(block)
        return 0

    status_path = root / STATUS_FILE
    if not status_path.is_file():
        print(f"error: {status_path} does not exist", file=sys.stderr)
        return 1
    current = status_path.read_text()
    try:
        updated = replace_block(current, block)
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    if a.check:
        if current != updated:
            print(
                "STATUS.md auto-status block is out of date: run `./run uv run python tools/render_status.py`",
                file=sys.stderr,
            )
            return 1
        print("STATUS.md auto-status block is current")
        return 0

    if current != updated:
        status_path.write_text(updated)
        print(f"updated {STATUS_FILE}")
    else:
        print(f"{STATUS_FILE} already current")
    return 0


if __name__ == "__main__":
    sys.exit(main())
