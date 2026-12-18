#!/usr/bin/env python3
"""Render docs/findings.md from spec/findings.yaml.

    ./run uv run python tools/render_findings.py          # write docs/findings.md
    ./run uv run python tools/render_findings.py --check  # exit 1 when it is stale

The register data is the YAML file (one mapping per finding: id, board, severity, what, evidence,
answered_by, options, status); the markdown is what the user reads. tests/test_findings.py checks the
format of the data and that docs/findings.md is this render.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REGISTER = ROOT / "spec" / "findings.yaml"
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
# Step 5 Depth-backlog ranking & Order-Gate disposition optional fields (PLAN.md §3, §5 Step 3/5)
DISPOSITIONS = ("accept_risk", "verify_on_bringup", "deferred_post_rev1")
RANKING_AND_DISPOSITION_FIELDS = (
    "severity_reason",
    "fails_at",
    "reversible_after_order",
    "blocked_by",
    "fix_cost",
    "disposition",
    "disposition_rationale",
    "next_step",
    "sources",
    "as_built",
)
# Severity is the consequence if the condition occurs, worst first (A), not the size of the margin. An A names what breaks in
# `severity_reason`. `fails_at` is the second ranking key of the Depth Backlog: where the limit is missed.
SEVERITIES = ("A", "B", "C")
FAILS_AT = ("typical", "worst_case", "unscreened")
STATUSES = ("open", "confirmed", "corrected", "closed")
LEGACY_TEMPLATE_RE = re.compile(r"\{data:\s*analysis/\d\d_[^}]+\}")

INTRO = """# Findings register

spec-01 step 5, seeded 2026-12-08 from the design, analysis and plan review of 2026-12-03
(`reports/archive/temp/design_plan_review_2026-12-03.md`, untracked; ids P1 to P9, R1 to R9, I1 to I5, 23
findings), from the capability brief of 2026-12-08 (N1 to N3, N7) and from the 1-RX power-sequencing
fixes the user asked to carry to the 2-RX (N4 to N6). Each analysis of the goal `analysis` answers
its own rows and updates their status; ana-09 settles the register for the design review. Rows
that an analysis adds as it works are appended (T1 to T6: the temperature audit of ana-01 step 5; P10 to P12: the
regulator headroom, the U21 capacitance and the PA current, from ana-01 steps 1 and 3; P14 to P17: rails outside a load's
recommended supply range, from the rail-voltage table of ana-12 step 3; P18 to P22: what the power analysis cannot show,
each naming what settles it, ana-12 step 5; R10: the unpublished ADF4158 input impedance, ana-03 step 2; I6 to I11: what the IF chain and ADC analysis cannot show and the two numbers that rest on the user's limits, ana-04 step 10; P33 to P35: the tune line, the ADC and IF-amplifier supplies, and what the supply-noise analysis cannot show, ana-05 step 9). ana-12 step 9 restates the numbers of P4, P9 to P12 and T1 after the
audit corrections of its steps 1 to 5.

This file is rendered from `spec/findings.yaml`
(`./run uv run python tools/render_findings.py`): edit the data, then render.

**Board.** The 2-RX is the only board going forward (the 1-RX is shelved, goal `rx1-shelved`,
2026-12-08). A row for the 1-RX is kept for the record and says so.

**Severity.** A = damages the board, or the board will not work without rework, including in foreseeable
handling such as a reversed supply or hot-plugging; B = marginal or outside a datasheet limit; C = robustness,
performance or bring-up convenience. A is judged by the consequence, whatever the margin and even when the
failure cannot be modelled, and its reason is given with the letter. The seeded B and C are the review's of
2026-12-03, which found no A under a narrower wording (normal use only); each `brd-*` directive checks its own
findings against A when its domain lands.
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
    """Validate optional fields: `decision`, `proposed_change`, Step 5 ranking metadata, and Order-Gate `disposition`."""
    ids = {f["id"] for f in findings}
    allowed = set(FIELDS) | set(OPTIONAL) | set(RANKING_AND_DISPOSITION_FIELDS)
    bad = []
    for f in findings:
        fid = f["id"]
        extra = set(f) - allowed
        if extra:
            bad.append(f"{fid}: unknown field(s) {sorted(extra)}")
        for name, keys in OPTIONAL.items():
            if name not in f:
                continue
            v = f[name]
            if not isinstance(v, dict):
                bad.append(f"{fid}.{name}: not a mapping")
            elif set(v) == {"see"}:
                tgt = v["see"]
                if tgt not in ids or tgt == fid or not isinstance(next(g for g in findings if g["id"] == tgt).get(name), dict) \
                        or "see" in next(g for g in findings if g["id"] == tgt)[name]:
                    bad.append(f"{fid}.{name}: see {tgt} does not point to an entry that holds the text")
            elif set(v) != set(keys) or not all(str(v[k]).strip() for k in keys):
                bad.append(f"{fid}.{name}: keys must be exactly {list(keys)} (or only `see`), none empty")
        if f["severity"] not in SEVERITIES:
            bad.append(f"{fid}.severity: {f['severity']!r} must be one of {SEVERITIES}")
        reason = f.get("severity_reason")
        if (f["severity"] == "A" or "severity_reason" in f) and not (isinstance(reason, str) and reason.strip()):
            bad.append(f"{fid}.severity_reason: an A needs one line naming what breaks (PLAN.md Rule 9)")
        elif isinstance(reason, str) and "\n" in reason.strip():
            bad.append(f"{fid}.severity_reason: must be one line")
        if "fails_at" in f and f["fails_at"] not in FAILS_AT:
            bad.append(f"{fid}.fails_at: {f['fails_at']!r} must be one of {FAILS_AT}")
        if "reversible_after_order" in f and not isinstance(f["reversible_after_order"], bool):
            bad.append(f"{fid}.reversible_after_order: must be a boolean")
        if "blocked_by" in f:
            bb = f["blocked_by"]
            if not isinstance(bb, list) or not all(isinstance(x, str) and x.strip() for x in bb):
                bad.append(f"{fid}.blocked_by: must be a list of non-empty strings (finding IDs or decision/directive tags)")
        if "fix_cost" in f:
            if not isinstance(f["fix_cost"], str) or not f["fix_cost"].strip():
                bad.append(f"{fid}.fix_cost: must be a non-empty string")
        if "next_step" in f and (not isinstance(f["next_step"], str) or not f["next_step"].strip()):
            bad.append(f"{fid}.next_step: must be a non-empty string (what settles a finding that stays open)")
        if "disposition" in f:
            disp = f["disposition"]
            if isinstance(disp, dict):
                kind = disp.get("kind") or disp.get("value")
                rat = disp.get("rationale")
                if kind not in DISPOSITIONS:
                    bad.append(f"{fid}.disposition: kind {kind!r} must be one of {DISPOSITIONS}")
                if not isinstance(rat, str) or not rat.strip():
                    bad.append(f"{fid}.disposition.rationale: must be a non-empty string")
            elif disp not in DISPOSITIONS:
                bad.append(f"{fid}.disposition: {disp!r} must be one of {DISPOSITIONS}")
        if "disposition_rationale" in f:
            if not isinstance(f["disposition_rationale"], str) or not f["disposition_rationale"].strip():
                bad.append(f"{fid}.disposition_rationale: must be a non-empty string")
    return bad


def check_order_gate(findings: list[dict], *, resolved_by_change_list: set[str] | list[str] = ()) -> list[str]:
    """Enforce PLAN.md Step 5 Order Gate: zero un-dispositioned non-closed findings not resolved by Change List #1."""
    resolved = set(resolved_by_change_list)
    bad: list[str] = []
    for f in findings:
        if f.get("board") == "1-RX":
            continue
        if f.get("status") == "closed" or f["id"] in resolved:
            continue
        disp = f.get("disposition")
        if not disp:
            bad.append(
                f"{f['id']} (status={f.get('status')}): non-closed finding not resolved by Change List #1 "
                f"requires an explicit disposition ({', '.join(DISPOSITIONS)}) with rationale"
            )
        elif isinstance(disp, str) and not str(f.get("disposition_rationale", "")).strip():
            bad.append(f"{f['id']}: disposition {disp!r} requires a non-empty disposition_rationale")
    return bad


def legacy_template_paths(findings: list[dict]) -> list[tuple[str, str, str]]:
    """Return `[(finding_id, field_path, match), ...]` for legacy `{data: analysis/NN_...}` paths to migrate in Step 4."""
    hits: list[tuple[str, str, str]] = []
    for f in findings:
        fid = f["id"]
        for opt in ("decision", "proposed_change"):
            blk = f.get(opt)
            if not isinstance(blk, dict):
                continue
            for k, v in blk.items():
                if isinstance(v, str):
                    for m in LEGACY_TEMPLATE_RE.finditer(v):
                        hits.append((fid, f"{opt}.{k}", m.group(0)))
    return hits


def _source_text(s: dict) -> str:
    k = next(iter(s))
    if k == "netlist":
        return f"netlist {s[k]}"
    if k == "datasheet":
        return f"{s[k]} p.{s.get('page')}"
    if k == "firmware":
        return f"{s[k]}:{s.get('line')}"
    return f"{s.get('model')} row {s.get('row')}"


def evidence_cell(f: dict) -> str:
    """The evidence text, plus the typed `sources` and `as_built` when the finding has them (nothing added when absent)."""
    text = str(f["evidence"])
    if isinstance(f.get("sources"), list) and f["sources"]:
        text += " Sources: " + "; ".join(_source_text(s) for s in f["sources"] if isinstance(s, dict)) + "."
    ab = f.get("as_built")
    if isinstance(ab, dict):
        text += f" As built: {ab.get('state')} ({ab.get('firmware')}:{ab.get('line')})."
    return text


def _cell(s) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ").strip()


def render(findings: list[dict]) -> str:
    lines = ["| " + " | ".join(HEADS) + " |", "|" + "---|" * len(HEADS)]
    for f in findings:
        cells = {k: f[k] for k in FIELDS}
        cells["evidence"] = evidence_cell(f)
        if f.get("severity_reason"):
            cells["severity"] = f"{f['severity']}: {f['severity_reason']}"
        lines.append("| " + " | ".join(_cell(cells[k]) for k in FIELDS) + " |")
    n = {s: sum(f["status"] == s for f in findings) for s in STATUSES}
    tail = (f"\n{len(findings)} findings: {n['open']} open, {n['confirmed']} confirmed, {n['corrected']} corrected, "
            f"{n['closed']} closed.\n")
    return INTRO + "\n".join(lines) + "\n" + tail


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    findings = load()
    if "--list-legacy-paths" in argv:
        hits = legacy_template_paths(findings)
        for fid, field_path, match in hits:
            print(f"{fid} ({field_path}): {match}")
        print(f"{len(hits)} legacy analysis/NN_ template path(s) flagged for Step 4 migration")
        return 0
    if "--check-order-gate" in argv:
        probs = optional_problems(findings) + check_order_gate(findings)
        if probs:
            for p in probs:
                print(f"[findings order-gate] {p}", file=sys.stderr)
            return 1
        print("[findings order-gate] OK (zero un-dispositioned non-closed findings)")
        return 0
    text = render(findings)
    if "--check" in argv:
        ok = OUT.is_file() and OUT.read_text() == text
        print("docs/findings.md is current" if ok else "docs/findings.md is missing or stale: run render_findings.py")
        return 0 if ok else 1
    OUT.write_text(text)
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
