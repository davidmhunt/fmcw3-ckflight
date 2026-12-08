#!/usr/bin/env python3
"""Render docs/findings.md from analysis/30_requirements/findings_register.yaml.

    ./run uv run python analysis/30_requirements/render_findings.py          # write docs/findings.md
    ./run uv run python analysis/30_requirements/render_findings.py --check  # exit 1 when it is stale

The register data is the YAML file (one mapping per finding: id, board, severity, what, evidence,
answered_by, options, status); the markdown is what the user reads. tests/test_findings.py checks the
format of the data and that docs/findings.md is this render.
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
REGISTER = HERE / "findings_register.yaml"
OUT = ROOT / "docs" / "findings.md"
FIELDS = ("id", "board", "severity", "what", "evidence", "answered_by", "options", "status")
HEADS = ("ID", "Board", "Sev", "What", "Evidence", "Answered by", "Options", "Status")

INTRO = """# Findings register

spec-01 step 5, seeded 2026-12-08 from the design, analysis and plan review of 2026-12-03
(`reports/temp/design_plan_review_2026-12-03.md`, untracked; ids P1 to P9, R1 to R9, I1 to I5, 23
findings), from the capability brief of 2026-12-08 (N1 to N3, N7) and from the 1-RX power-sequencing
fixes the user asked to carry to the 2-RX (N4 to N6). Each analysis of the goal `analysis` answers
its own rows and updates their status; ana-09 settles the register for the design review. Rows
that an analysis adds as it works are appended (T1 to T6: the temperature audit of ana-01 step 5).

This file is rendered from `analysis/30_requirements/findings_register.yaml`
(`./run uv run python analysis/30_requirements/render_findings.py`): edit the data, then render.

**Board.** The 2-RX is the only board going forward (the 1-RX is shelved, goal `rx1-shelved`,
2026-12-08). A row for the 1-RX is kept for the record and says so.

**Severity** (the review's): B = marginal or outside a datasheet limit; C = robustness,
performance or bring-up convenience. No A (will not work, or damage in normal use) was found.
"Inherited" means upstream has it too, so it ran on hardware that way. Numbers called an estimate
are the reviewers', not re-derived; rows the review marked "checked" were checked against the
netlist, board file or datasheet by the review's author.

**Status.** `open`: the named directive answers it. `closed`: a user decision closed it, named in the
row. An analysis ends a row `confirmed`, `corrected` or `closed` with its evidence; the register
keeps the options so the design review can decide each change.

"""


def load(path: Path = REGISTER) -> list[dict]:
    data = yaml.safe_load(path.read_text())
    return data["findings"]


def _cell(s) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ").strip()


def render(findings: list[dict]) -> str:
    lines = ["| " + " | ".join(HEADS) + " |", "|" + "---|" * len(HEADS)]
    for f in findings:
        lines.append("| " + " | ".join(_cell(f[k]) for k in FIELDS) + " |")
    n_open = sum(f["status"] == "open" for f in findings)
    tail = f"\n{len(findings)} findings: {n_open} open, {len(findings) - n_open} closed.\n"
    return INTRO + "\n".join(lines) + "\n" + tail


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    text = render(load())
    if "--check" in argv:
        ok = OUT.is_file() and OUT.read_text() == text
        print("docs/findings.md is current" if ok else "docs/findings.md is missing or stale: run render_findings.py")
        return 0 if ok else 1
    OUT.write_text(text)
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
