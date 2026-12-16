"""LAY-05: the ERC/DRC join, the dispositions, and the design rules against JLC's limits."""
from __future__ import annotations

import copy
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.layout.models import rules as RL  # noqa: E402


def _run(types_drc=(), types_erc=(), errors=()):
    """A synthetic run: lists of (type, severity, [item uuids])."""
    def v(t, s, uu):
        return {"type": t, "severity": s, "description": t,
                "items": [{"description": f"item {u}", "pos": {"x": 0, "y": 0}, "uuid": u + "-0000"} for u in uu]}
    return {"erc": {"sheets": [{"path": "/", "violations": [v(*x) for x in types_erc]}]},
            "drc": {"violations": [v(*x) for x in types_drc], "unconnected_items": [], "schematic_parity": []},
            "fresh": False, "kicad_version": "x", "date": "d"}


DISP = {"erc": {"w": {"action": "accept", "reason": "r"}, "e": {"action": "per_error", "reason": "r"}},
        "drc": {"d": {"action": "exclude", "reason": "r"}},
        "errors": [{"id": "E1", "check": "erc", "type": "e", "items": ["aaaaaaaa"], "action": "fix", "reason": "r"}]}


def test_join_disposes_by_type_not_count():
    one = RL.join(_run(types_drc=[("d", "warning", ["x1"])]), DISP)
    many = RL.join(_run(types_drc=[("d", "warning", ["x%d" % i]) for i in range(7)]), DISP)
    assert not one["undisposed_types"] and not many["undisposed_types"]
    assert many["types"][0]["count"] == 7


def test_a_new_type_is_undisposed():
    j = RL.join(_run(types_drc=[("brand_new", "warning", ["x1"])]), DISP)
    assert j["undisposed_types"] == ["drc:brand_new"]


def test_every_error_needs_its_own_row():
    ok = RL.join(_run(types_erc=[("e", "error", ["aaaaaaaa"])]), DISP)
    assert not ok["undisposed_errors"] and ok["errors"][0]["id"] == "E1"
    other = RL.join(_run(types_erc=[("e", "error", ["bbbbbbbb"])]), DISP)
    assert len(other["undisposed_errors"]) == 1
    assert other["stale_errors"] == ["E1"]


def test_bad_action_and_empty_reason_are_caught():
    d = copy.deepcopy(DISP)
    d["drc"]["d"]["action"] = "ignore"
    assert RL.join(_run(types_drc=[("d", "warning", ["x1"])]), d)["bad_actions"]
    d = copy.deepcopy(DISP)
    d["drc"]["d"]["reason"] = ""
    assert RL.join(_run(types_drc=[("d", "warning", ["x1"])]), d)["undisposed_types"] == ["drc:d"]


def test_stale_type_is_reported_not_failed():
    j = RL.join(_run(), DISP)
    assert "drc:d" in j["stale_types"] and not j["undisposed_types"]


def test_shipped_dispositions_are_well_formed():
    d = RL.load_dispositions()
    for chk in ("erc", "drc"):
        for typ, row in d[chk].items():
            assert row["action"] in RL.ACTIONS + ("per_error",), (chk, typ)
            assert len(row["reason"]) > 40, (chk, typ)
    ids = [e["id"] for e in d["errors"]]
    assert len(ids) == len(set(ids))
    for e in d["errors"]:
        assert e["action"] in RL.ACTIONS and len(e["reason"]) > 40
        assert d[e["check"]][e["type"]]["action"] == "per_error"


def test_extra_cost_via_rule():
    assert RL.jlc_extra_cost(0.46, 0.254) is False      # 0.46 clears the 0.45 mm threshold
    assert RL.jlc_extra_cost(0.40, 0.254) is True
    assert RL.jlc_extra_cost(0.40, 0.20) is True
    assert RL.jlc_extra_cost(0.70, 0.40) is False
    assert RL.jlc_extra_cost(0.60, 0.15) is True         # a 0.15 mm hole costs at any diameter
    assert RL.jlc_extra_cost(0.50, 0.10) is True


def test_every_jlc_row_label_is_in_the_reference_file():
    text = RL.reference_text()
    for r in RL.JLC_LIMITS:
        assert r["label"] in text, r["label"]


def test_rule_verdicts_and_flags():
    rows = RL.design_rules()
    by = {(r["rule"], r["label"]): r for r in rows}
    assert by[("min_clearance", "Min. track width and spacing (1 oz)")]["verdict"] == "meets"
    assert by[("min_via_annular_width", "PTH annular ring")]["verdict"] == "weaker"
    assert by[("min_hole_clearance", "Via hole to Track")]["verdict"] == "weaker"
    # every row the reference file calls unpublished, unconfirmed or ambiguous is flagged
    for r in rows:
        if r["mark"] != "published":
            assert r["flagged"], r["label"]
    assert by[(None, "BGA")]["flagged"] and by[(None, "NPTH hole size tolerance")]["flagged"]
    assert by[("min_clearance", "Min. track width and spacing (1 oz)")]["flagged"]   # inner/outer split unpublished


def test_the_vias_on_the_board_are_not_charged_extra():
    t = RL.via_table(RL.EX.read_board())
    assert t["n_vias"] == sum(r["n"] for r in t["rows"])
    assert t["n_extra_cost"] == 0
    assert all(r["margin_to_0p45"] >= 0.01 - 1e-9 for r in t["rows"])


@pytest.mark.skipif(RL._kicad_cli() is None and not (RL.RUN_DIR / "drc.json").exists(), reason="no kicad-cli, no cache")
def test_current_run_is_fully_disposed():
    j = RL.join()
    assert not j["undisposed_types"], j["undisposed_types"]
    assert not j["undisposed_errors"], j["undisposed_errors"]
    assert not j["bad_actions"], j["bad_actions"]
    assert j["drc_unconnected"] == 0 and j["drc_parity"] == 0
    # coupler Z1: every clearance error on this board is a Z1 item, each with its own row
    z1 = [e for e in j["errors"] if e["type"] == "clearance"]
    assert z1 and all(any("Z1" in i for i in e["items"]) for e in z1)
    assert all(e["id"] for e in j["errors"])
