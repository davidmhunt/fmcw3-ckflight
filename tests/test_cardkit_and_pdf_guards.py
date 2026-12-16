"""Unit tests for Step 3 cardkit anti-drift guards and curve-aware PDF table-text verification."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import analysis_kit as AK  # noqa: E402
from cardkit import schema as SC  # noqa: E402


# ---------------------------------------------------------------------------- Curve-aware PDF table-text check
def test_constants_pdf_table_check_catches_typo_and_wrong_page_and_exempts_curve_derived():
    manifest = yaml.safe_load((ROOT / "datasheets" / "manifest.yaml").read_text())["entries"]
    tbl = AK.Constants()
    # Valid table constant (ST LD39200 VDROP max 250 mV on p6)
    tbl.const("ld39200_vdo_max_v", 0.250, "st-ld39200-datasheet", 6, "Table 5 VDROP max 250 mV")
    # Curve & derived entries intentionally use values not printed verbatim in tables -> exempt
    tbl.const("ld39200_vdo_curve_v", 0.085, "st-ld39200-datasheet", 11, "Fig. 9 curve", source_kind="curve")
    tbl.const("u30_derived_v", 3.135, "amd-ds181-artix7-datasheet", 3, "3.3 V - 5%", source_kind="derived")
    assert tbl.verify_pdf_tables(manifest) == []

    # Transcription typo (0.257 V = 257 mV not on p6) -> caught
    bad_val = AK.Constants()
    bad_val.const("ld39200_vdo_max_v", 0.257, "st-ld39200-datasheet", 6, "Table 5 VDROP max")
    errs_val = bad_val.verify_pdf_tables(manifest)
    assert any("ld39200_vdo_max_v" in e and "no normalized match" in e for e in errs_val)

    # Wrong PDF page (p1 cover page has no 0.591 Vfb) -> caught
    bad_page = AK.Constants()
    bad_page.const("lmr51420_vfb_min_v", 0.591, "ti-lmr51420-datasheet", 1, "Sec. 7.5 EC Vfb min")
    errs_pg = bad_page.verify_pdf_tables(manifest)
    assert any("lmr51420_vfb_min_v" in e for e in errs_pg)

    # Invalid source_kind -> ValueError
    with pytest.raises(ValueError, match="source_kind"):
        AK.Constants().const("x", 1.0, "st-ld39200-datasheet", 6, "bad", source_kind="guess")


# ---------------------------------------------------------------------------- Cardkit anti-drift checks
class _DummyRow:
    def __init__(self, status: str = "Gap", finding: str | None = None, flagged: bool = True):
        self.status = status
        self.flagged = flagged
        self.spec = {"finding": finding} if finding else {}


def _base_bundle(cards: list[dict], rows: dict, proposed_changes: list[dict] | None = None) -> dict:
    return {
        "resolver_errors": [],
        "typed_number_warnings": [],
        "strict_numbers": False,
        "slice_only": True,
        "rows": rows,
        "cards": cards,
        "proposed_changes": proposed_changes or [],
    }


def _card(cid: str, **kw) -> dict:
    base = {
        "id": cid,
        "short": cid,
        "kind": "survey",
        "rows": [],
        "raised_by": [],
        "findings": [],
        "inputs": [],
        "deep": None,
        "no_follow": "",
        "row_next_steps": {},
        "row_no_follow": {},
        "visual_note": "",
    }
    base.update(kw)
    return base


def test_attention_list_puts_severity_a_first_then_worst_status():
    items = [
        {"finding": "P1", "status": "Marginal"},
        {"finding": "P2", "status": "Gap"},
        {"finding": "P4", "status": "Marginal", "severity_a": True},
    ]
    assert [i["finding"] for i in sorted(items, key=SC.attention_key)] == ["P4", "P2", "P1"]
    assert SC.finding_label(items[2]) == "P4 (severity A)" and SC.finding_label(items[0]) == "P1"


def test_attention_list_shows_every_findings_severity_from_the_register():
    reg = {"R7": {"severity": "B"}, "LY1": {"severity": "C"}, "P4": {"severity": "A"}}
    sev = lambda f: {x: reg[x]["severity"] for x in SC.finding_ids(f)}  # noqa: E731
    assert SC.finding_label({"finding": "R7", "severities": sev("R7")}) == "R7 (severity B)"
    assert SC.finding_label({"finding": "LY1", "severities": sev("LY1")}) == "LY1 (severity C)"
    assert SC.finding_label({"finding": "P4", "severities": sev("P4"), "severity_a": True}) == "P4 (severity A)"
    assert SC.finding_label({"finding": "R7, P4", "severities": sev("R7, P4")}) == "R7 (severity B), P4 (severity A)"
    assert SC.severity_suffix({"severity": "C"}) == " (severity C)" and SC.severity_suffix({}) == ""


def test_built_attention_lists_never_show_a_finding_without_its_severity():
    """Every domain's built cards.md: each bold finding id in the attention table carries `(severity X)`."""
    import re
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "reports/cards"
    mds = sorted(root.glob("*/*_cards.md"))
    if not mds:
        pytest.skip("no built cards")
    reg = SC._load_findings()
    bad = []
    for md in mds:
        for ln in md.read_text().splitlines():
            m = re.match(r"\| \*\*([A-Za-z]+\d+)(?: \(severity ([ABC])\))?[^*]*\*\* \| \*\*(Gap|Marginal)", ln)
            if m and m.group(1) in reg and reg[m.group(1)].get("severity") and not m.group(2):
                bad.append(f"{md.name}: {m.group(1)}")
    assert not bad, bad


def test_cardkit_multi_finding_card_requires_row_next_steps():
    rows = {"r1": _DummyRow("Gap", "P14"), "r2": _DummyRow("Gap", "P15")}
    c_bad = _card(
        "multi",
        rows=["r1", "r2"],
        findings=[{"id": "P14", "known": True}, {"id": "P15", "known": True}],
    )
    errs = SC.validate(_base_bundle([c_bad], rows))
    assert any("row_next_steps:" in e and "multi" in e for e in errs)

    c_ok = dict(c_bad, row_next_steps={"r1": "fix P14", "r2": "fix P15"})
    assert SC.validate(_base_bundle([c_ok], rows)) == []


def test_cardkit_deep_dive_finding_must_appear_in_proposed_changes():
    rows = {"r1": _DummyRow("Gap", "P10")}
    dd = _card("dd_p10", kind="deep_dive", raised_by=["r1"], findings=[{"id": "P10", "known": True}])
    errs = SC.validate(_base_bundle([dd], rows, proposed_changes=[]))
    assert any("missing from top-level `proposed_changes:`" in e and "P10" in e for e in errs)

    errs_ok = SC.validate(_base_bundle([dd], rows, proposed_changes=[{"findings": ["P10"]}]))
    assert errs_ok == []


def test_cardkit_no_follow_and_row_no_follow_forbid_mandatory_depth_findings():
    rows = {
        "r_loop": _DummyRow("Gap", "P18"),
        "r_wide": _DummyRow("Marginal", "P15"),
    }
    # Card-level no_follow on mandatory-depth finding P18 -> rejected
    c_bad_card = _card(
        "buck_loop",
        rows=["r_loop"],
        findings=[{"id": "P18", "known": True}],
        no_follow="closing in breadth",
    )
    errs1 = SC.validate(_base_bundle([c_bad_card], rows))
    assert any("mandatory-depth" in e and "P18" in e for e in errs1)

    # Row-level row_no_follow on mandatory-depth finding P18 -> rejected
    c_bad_row = _card(
        "buck_loop2",
        rows=["r_loop"],
        findings=[{"id": "P18", "known": True}],
        row_no_follow={"r_loop": "closing row"},
    )
    errs2 = SC.validate(_base_bundle([c_bad_row], rows))
    assert any("row_no_follow:" in e and "P18" in e for e in errs2)

    # Row-level row_no_follow on non-mandatory wide-band Marginal finding P15 -> allowed and satisfies flagged-row check!
    c_ok_row = _card(
        "wide_band",
        rows=["r_wide"],
        findings=[],
        row_no_follow={"r_wide": "Benign wide-band Marginal (+143 mV on 3..10 V)"},
    )
    assert SC.validate(_base_bundle([c_ok_row], rows)) == []
