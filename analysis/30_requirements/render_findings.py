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
# Optional fields, read by tools/cardkit (decision and proposed-change tables of an analysis report); docs/findings.md does not
# show them. Each is a mapping with exactly these keys, or `{see: <finding id>}` to point to the entry that holds the text
# (one decision spanning several findings is written once). Their text may hold cardkit templates ({row: ..}, {expr: ..}),
# resolved against the analysis that lists the finding.
DECISION_KEYS = ("question", "recommendation", "gate")
PROPOSED_CHANGE_KEYS = ("area", "change", "effect", "cost", "owner", "gate")
OPTIONAL = {"decision": DECISION_KEYS, "proposed_change": PROPOSED_CHANGE_KEYS}
STATUSES = ("open", "confirmed", "corrected", "closed")

INTRO = """# Findings register

spec-01 step 5, seeded 2026-12-08 from the design, analysis and plan review of 2026-12-03
(`reports/temp/design_plan_review_2026-12-03.md`, untracked; ids P1 to P9, R1 to R9, I1 to I5, 23
findings), from the capability brief of 2026-12-08 (N1 to N3, N7) and from the 1-RX power-sequencing
fixes the user asked to carry to the 2-RX (N4 to N6). Each analysis of the goal `analysis` answers
its own rows and updates their status; ana-09 settles the register for the design review. Rows
that an analysis adds as it works are appended (T1 to T6: the temperature audit of ana-01 step 5; P10 to P12: the
regulator headroom, the U21 capacitance and the PA current, from ana-01 steps 1 and 3; P14 to P17: rails outside a load's
recommended supply range, from the rail-voltage table of ana-12 step 3; P18 to P22: what the power analysis cannot show,
each naming what settles it, ana-12 step 5; R10: the unpublished ADF4158 input impedance, ana-03 step 2; I6 to I11: what the IF chain and ADC analysis cannot show and the two numbers that rest on the user's limits, ana-04 step 10; P33 to P35: the tune line, the ADC and IF-amplifier supplies, and what the supply-noise analysis cannot show, ana-05 step 9). ana-12 step 9 restates the numbers of P4, P9 to P12 and T1 after the
audit corrections of its steps 1 to 5.

This file is rendered from `analysis/30_requirements/findings_register.yaml`
(`./run uv run python analysis/30_requirements/render_findings.py`): edit the data, then render.

**Board.** The 2-RX is the only board going forward (the 1-RX is shelved, goal `rx1-shelved`,
2026-12-08). A row for the 1-RX is kept for the record and says so.

**Severity** (the review's): B = marginal or outside a datasheet limit; C = robustness,
performance or bring-up convenience. No A (will not work, or damage in normal use) was found.
"Inherited" means upstream has it too, so it ran on hardware that way. Numbers called an estimate
are the reviewers', not re-derived; rows the review marked "checked" were checked against the
netlist, board file or datasheet by the review's author.

**Status.** `open`: the named directive answers it. `confirmed`: the analysis reproduced the finding
(its row carries the evidence). `corrected`: the analysis changed the finding (its row says how).
`closed`: a user decision closed it, named in the row. The register keeps the options so the design
review can decide each change; a confirmed or corrected row still waits for that decision.

"""


def load(path: Path = REGISTER) -> list[dict]:
    data = yaml.safe_load(path.read_text())
    return data["findings"]


def optional_problems(findings: list[dict]) -> list[str]:
    """Problems of the optional `decision` / `proposed_change` fields (empty when they are well formed)."""
    ids = {f["id"] for f in findings}
    bad = []
    for f in findings:
        extra = set(f) - set(FIELDS) - set(OPTIONAL)
        if extra:
            bad.append(f"{f['id']}: unknown field(s) {sorted(extra)}")
        for name, keys in OPTIONAL.items():
            if name not in f:
                continue
            v = f[name]
            if not isinstance(v, dict):
                bad.append(f"{f['id']}.{name}: not a mapping")
            elif set(v) == {"see"}:
                tgt = v["see"]
                if tgt not in ids or tgt == f["id"] or not isinstance(next(g for g in findings if g["id"] == tgt).get(name), dict) \
                        or "see" in next(g for g in findings if g["id"] == tgt)[name]:
                    bad.append(f"{f['id']}.{name}: see {tgt} does not point to an entry that holds the text")
            elif set(v) != set(keys) or not all(str(v[k]).strip() for k in keys):
                bad.append(f"{f['id']}.{name}: keys must be exactly {list(keys)} (or only `see`), none empty")
    return bad


def _cell(s) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ").strip()


def render(findings: list[dict]) -> str:
    lines = ["| " + " | ".join(HEADS) + " |", "|" + "---|" * len(HEADS)]
    for f in findings:
        lines.append("| " + " | ".join(_cell(f[k]) for k in FIELDS) + " |")
    n = {s: sum(f["status"] == s for f in findings) for s in STATUSES}
    tail = (f"\n{len(findings)} findings: {n['open']} open, {n['confirmed']} confirmed, {n['corrected']} corrected, "
            f"{n['closed']} closed.\n")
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
