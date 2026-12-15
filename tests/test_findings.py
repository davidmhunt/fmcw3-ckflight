"""Findings register validation (`spec/findings.yaml`, rendered to `docs/findings.md` by `tools/render_findings.py`).

Modernized in Step 3 (`PLAN.md` §5 Step 3):
- Preserves all 94 seeded finding IDs while allowing new Step 4 (`brd-*`) / Step 5 (`dep-*`) findings.
- Accepts `brd-*` / `dep-*` directives and `analysis-breadth` / `analysis-depth` goals alongside
  historical `analysis` / `layout-review` directives (`ana-01`..`ana-09`, `lay-01`..`lay-04`).
- Validates `severity` (an A needs a one-line `severity_reason`), each domain's finding-ID prefix, and the
  optional Step 5 ranking metadata (`fails_at`, `reversible_after_order`, `blocked_by`, `fix_cost`)
  and Order-Gate `disposition` (`accept_risk` | `verify_on_bringup` | `deferred_post_rev1`).
- Flags legacy `{data: analysis/NN_...}` template paths for migration as each `brd-*` domain lands.
"""
from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import analyze as AN  # noqa: E402
import lane  # noqa: E402
from helpers.old_refs import finding_old_refs  # noqa: E402

DIRS = ROOT / "docs" / "directives"
HISTORY_DIRS = ROOT / "docs" / "history" / "directives"


def directive_path(d: str) -> Path:
    """docs/directives/<d>.md, or docs/history/directives/<d>.md once the directive has been moved there."""
    live = DIRS / f"{d}.md"
    return live if live.is_file() else HISTORY_DIRS / f"{d}.md"
_spec = importlib.util.spec_from_file_location("render_findings", ROOT / "tools/render_findings.py")
rf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rf)

F = rf.load()
BY = {f["id"]: f for f in F}
REVIEW_IDS = [f"P{i}" for i in range(1, 10)] + [f"R{i}" for i in range(1, 10)] + [f"I{i}" for i in range(1, 6)]
SEEDED_IDS = set(
    REVIEW_IDS
    + [f"N{i}" for i in range(1, 8)]
    + [f"P{i}" for i in range(10, 43)]
    + [f"R{i}" for i in range(10, 25)]
    + [f"T{i}" for i in range(1, 8)]
    + [f"I{i}" for i in range(6, 15)]
)
DIRECTIVE = re.compile(r"\b(spec-01|ana-0[1-9]|lay-0[1-4]|brd-\d{2}|dep-\d{2})\b")
VALID_GOALS = {"analysis", "layout-review", "analysis-breadth", "analysis-depth"}
PLANNED = {"lay-04"} | {f"brd-{i:02d}" for i in range(1, 13)}


def goal_of(directive: str) -> str:
    m = re.search(r"^Goal: (\S+)", directive_path(directive).read_text(), re.M)
    return m.group(1)


def test_all_94_seeded_findings_are_preserved_and_ids_unique():
    ids = [f["id"] for f in F]
    assert len(ids) == len(set(ids)), "duplicate finding IDs in spec/findings.yaml"
    assert len(SEEDED_IDS) == 94
    missing = sorted(SEEDED_IDS - set(ids))
    assert missing == [], f"seeded finding ID(s) removed from spec/findings.yaml: {missing}"


def test_every_row_is_well_formed():
    for f in F:
        assert tuple(k for k in f if k in rf.FIELDS) == rf.FIELDS, f["id"]
        assert all(str(f[k]).strip() for k in rf.FIELDS), f["id"]
        assert f["severity"] in rf.SEVERITIES, f["id"]
        assert f["board"] in ("2-RX", "1-RX"), f["id"]
        assert f["status"] in rf.STATUSES, f["id"]
    # the 1-RX is shelved: only I5 is a 1-RX row, and it says so
    assert [f["id"] for f in F if f["board"] == "1-RX"] == ["I5"]
    assert "shelved" in BY["I5"]["evidence"]


def test_optional_decision_proposed_change_ranking_and_disposition_fields():
    assert rf.optional_problems(F) == []
    assert sum("decision" in f for f in F) >= 9 and sum("proposed_change" in f for f in F) >= 9

    # Valid Step 5 ranking & Order-Gate disposition metadata
    good = [
        dict(
            F[0],
            reversible_after_order=False,
            blocked_by=["P10"],
            fix_cost="BOM swap (8x 0402)",
            disposition="verify_on_bringup",
            disposition_rationale="Bench Bode plot on rev 1 board confirms phase margin.",
        ),
        dict(
            F[1],
            disposition={"kind": "accept_risk", "rationale": "Benign wide-band margin."},
        ),
    ]
    assert rf.optional_problems(good) == []
    assert rf.check_order_gate(good) == []

    # Malformed optional entries are caught
    bad = [
        dict(F[0], decision={"question": "q"}),
        dict(F[1], proposed_change={"see": "ZZ"}),
        dict(F[2], reversible_after_order="yes"),
        dict(F[3], blocked_by="P1"),
        dict(F[4], fix_cost=""),
        dict(F[5], disposition="ignore_it"),
    ]
    probs = rf.optional_problems(bad)
    assert len(probs) == 6, probs

    # Order-gate check rejects non-closed finding without disposition or without rationale
    undisp = [dict(F[0], status="confirmed"), dict(F[1], status="open", disposition="accept_risk")]
    og = rf.check_order_gate(undisp)
    assert len(og) == 2, og
    assert rf.check_order_gate(undisp, resolved_by_change_list={F[0]["id"], F[1]["id"]}) == []


def test_severity_a_needs_a_one_line_reason_and_fails_at_is_checked():
    ok = dict(F[0], severity="A", severity_reason="Reversed 12 V destroys U17 to U19.", fails_at="unscreened")
    assert rf.optional_problems([ok]) == []
    assert "| A: Reversed 12 V destroys U17 to U19. |" in rf.render([ok])
    assert f"| {F[0]['severity']} |" in rf.render([F[0]])
    for bad in (
        dict(F[0], severity="A"),
        dict(F[0], severity="A", severity_reason=" "),
        dict(F[0], severity="A", severity_reason="two\nlines"),
        dict(F[0], severity="D"),
        dict(F[0], fails_at="sometimes"),
    ):
        assert len(rf.optional_problems([bad])) == 1, bad


def test_new_finding_ids_use_their_domain_prefix():
    """Parallel lanes cannot create the same ID: every finding after the seeded 94 carries its domain's prefix."""
    assert set(lane.FINDING_PREFIX) == set(AN.DOMAINS)
    assert len(set(lane.FINDING_PREFIX.values())) == len(lane.FINDING_PREFIX)
    ok = re.compile(rf"^({'|'.join(lane.FINDING_PREFIX.values())})[1-9]\d*$")
    assert [f["id"] for f in F if f["id"] not in SEEDED_IDS and not ok.match(f["id"])] == []


def test_p8_i4_i2_remain_closed_by_ltc2292_decision():
    for i in ("I2", "I4", "P8"):
        assert BY[i]["status"] == "closed", i
        a = BY[i]["answered_by"]
        assert "2026-12-03" in a and "par-20" in a and "LTC2292" in a, i


def test_every_open_row_names_a_valid_directive():
    for f in F:
        if f["status"] != "open":
            continue
        named = DIRECTIVE.findall(f["answered_by"])
        assert named, f["id"]
        for d in named:
            if d in PLANNED or d.startswith("dep-"):
                continue
            assert directive_path(d).is_file(), (f["id"], d)
            assert goal_of(d) in VALID_GOALS, (f["id"], d)


def test_each_completed_analysis_directive_agrees_with_register_unless_migrated():
    """Pre-reset completed directives (ana-01..05) agree with the register unless migrated to brd-*/dep-*."""
    checked = 0
    for n in range(1, 6):
        p = directive_path(f"ana-0{n}")
        if not p.is_file():
            continue
        text = p.read_text()
        goal = text.split("## Goal", 1)[1].split("## Steps", 1)[0]
        for fid in sorted(set(re.findall(r"\b([PRI][1-9])\b", goal))):
            assert fid in BY, (p.stem, fid)
            if BY[fid]["status"] != "closed":
                ans = BY[fid]["answered_by"]
                assert (p.stem in ans) or bool(re.search(r"\b(brd|dep)-\d{2}\b", ans)), (p.stem, fid)
                checked += 1
    assert checked >= 14


def test_legacy_template_paths_helper_flags_unmigrated_analysis_nn_paths():
    hits = rf.legacy_template_paths(F)
    # Pre-reset register still carries legacy analysis/NN_ template paths flagged for Step 4 domain migration
    assert isinstance(hits, list)
    for fid, field_path, match in hits:
        assert fid in BY
        assert "analysis/" in match


def test_findings_md_is_the_rendered_register():
    out = rf.OUT
    assert out.is_file(), "docs/findings.md is missing: run tools/render_findings.py"
    text = out.read_text()
    assert text == rf.render(F), "docs/findings.md is stale: run tools/render_findings.py"
    rows = [line for line in text.splitlines() if line.startswith("| ") and not line.startswith("| ID")]
    assert len(rows) == len(F) >= 94
    n = {s: sum(f["status"] == s for f in F) for s in rf.STATUSES}
    expected_summary = (
        f"{len(F)} findings: {n['open']} open, {n['confirmed']} confirmed, "
        f"{n['corrected']} corrected, {n['closed']} closed."
    )
    assert expected_summary in text


BRD = re.compile(r"\bbrd-\d{2}\b")


def _directive_done(d: str) -> bool:
    p = directive_path(d)
    return p.is_file() and re.search(r"^Status:\s*done\b", p.read_text(), re.M) is not None


def old_refs_in_answered_findings(findings: list[dict], is_done=_directive_done) -> dict[str, list[tuple[str, str]]]:
    """Per finding id: old-analysis references in its text, for findings answered by a done brd-* directive."""
    out: dict[str, list[tuple[str, str]]] = {}
    for f in findings:
        if any(is_done(d) for d in BRD.findall(str(f.get("answered_by", "")))):
            hits = finding_old_refs(f)
            if hits:
                out[f["id"]] = hits
    return out


def test_findings_answered_by_a_done_brd_directive_cite_no_old_analysis():
    assert old_refs_in_answered_findings(F) == {}


def test_old_reference_check_on_made_up_findings():
    done = lambda d: d == "brd-01"  # noqa: E731
    base = {"id": "P99", "what": "A rail sags.", "answered_by": "brd-01 (power)", "evidence": "par-17 swap; margin 3 %"}
    check = lambda f: old_refs_in_answered_findings([f], done)  # noqa: E731
    assert check(base) == {}
    assert check({**base, "evidence": "ana-01 step 2 confirms it"}).get("P99")
    assert check({**base, "what": "see lay-02"}).get("P99")
    assert check({**base, "what": "rf-01 result"}).get("P99")
    assert check({**base, "what": "rx1-05"}).get("P99")
    assert check({**base, "evidence": "from analysis/31_power/sim"}).get("P99")
    assert check({**base, "evidence": "33_rf_chain cascade"}).get("P99")
    assert check({**base, "evidence": "archive/analysis/x"}).get("P99")
    # nested decision / proposed_change are scanned
    assert check({**base, "decision": {"options": ["keep", "ana-03 option"]}}).get("P99")
    assert check({**base, "proposed_change": {"note": "34_if_adc"}}).get("P99")
    # a finding not answered by a done brd directive is not checked
    assert check({**base, "answered_by": "brd-02", "evidence": "ana-01"}) == {}
    assert check({**base, "answered_by": "ana-01", "evidence": "ana-01"}) == {}
