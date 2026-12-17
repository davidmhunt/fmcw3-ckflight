"""brd-02 step 1: the thermal inputs are read from their sources and never recomputed.

Expected values are read straight from the YAML files here, not through the model's own loaders.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.thermal.models import inputs as I  # noqa: E402

SHARED = ROOT / "analysis" / "_shared"


@pytest.fixture(scope="module")
def inp():
    return I.load()


def _power_rows():
    doc = yaml.safe_load((SHARED / "handover" / "power.yaml").read_text())
    return doc["quantities"]["dissipation_per_part"]["value"]


def test_film_and_fpga_bound_from_corners(inp):
    th = yaml.safe_load((SHARED / "corners.yaml").read_text())["thermal"]
    assert inp["film"]["still"]["h_w_m2k"] == th["h_still_w_m2k"] == 10.0
    assert inp["film"]["vented"]["h_w_m2k"] == th["h_vented_w_m2k"] == 20.0
    assert inp["film"]["fpga_tj_max_c"] == th["fpga_tj_max_c"] == 100.0


def test_ambient_cases_are_req05(inp):
    t = {k: v["t_c"] for k, v in inp["ambient"].items()}
    assert t == {"req_min": 0.0, "typ": 25.0, "req_max": 70.0, "goal_min": -40.0, "goal_max": 85.0}


def test_dissipation_equals_power_yaml_row_for_row(inp):
    rows = _power_rows()
    assert inp["power_rows_without_part"] == []
    pub = {r: v for r, v in inp["parts"].items() if v["heat"] == "published"}
    for row in rows:
        rec = inp["parts"][row["ref"]]
        if rec["heat"] == "published":
            assert rec["typ_w"] == row["typ_w"] and rec["max_w"] == row["max_w"]
    # total over published rows equals the sum of the file's rows, nothing added or dropped
    assert sum(v["typ_w"] for v in pub.values()) == pytest.approx(
        sum(r["typ_w"] for r in rows if r["ref"] not in {k for k, v in inp["parts"].items() if v["heat"] != "published"}))
    assert not inp["power_placeholder"]


def test_physical_sense_of_board_total(inp):
    typ = sum(v["typ_w"] or 0 for v in inp["parts"].values())
    mx = sum(v["max_w"] or 0 for v in inp["parts"].values())
    assert 0.5 * 12 * 0.5 < typ < mx < 25  # a few watts to a dozen watts on a 12 V, ~1 A board
    u30 = inp["parts"]["U30"]
    assert u30["mpn"] == "XC7A100T-1FTG256I" and u30["value"] == "XC7A100T-1FTG256C"
    assert u30["heat"] == "published" and 0.1 < u30["typ_w"] < u30["max_w"] < 3


def test_every_netlist_part_has_one_record_and_a_class(inp):
    from analysis._shared import board as BD
    bom = BD.board_parts()
    assert set(inp["parts"]) == set(bom)
    classes = {v["heat"] for v in inp["parts"].values()}
    assert classes <= {"published", "flagged_no_row", "flagged_unknown", "passive_no_row", "no_heat", "non_part"}
    for ref, v in inp["parts"].items():
        if v["heat"] in ("flagged_no_row", "flagged_unknown", "passive_no_row", "no_heat", "non_part"):
            assert v["typ_w"] is None or v["heat"] == "flagged_unknown", ref  # never a silent zero


def test_missing_dissipation_is_flagged_not_zero(inp):
    flagged = {r["ref"]: r for r in I.flagged(inp)}
    for ref in ("U3", "U12", "Z1", "Y1", "L12", "L13", "L14", "L15", "U26", "U27", "U28"):
        assert flagged[ref]["heat"] == "flagged_no_row" and flagged[ref]["typ_w"] is None
    # R302's row says "not computed": its 0 W is unknown, finding T3
    assert flagged["R302"]["heat"] == "flagged_unknown" and flagged["R302"]["finding"] == "T3"


def test_unplaced_parts_are_flagged(inp):
    for ref in ("R306", "R307", "R308", "U50", "U51", "C308", "C309"):
        assert not inp["parts"][ref]["placed"] and inp["parts"][ref]["position_flag"]
        assert ref in {r["ref"] for r in I.flagged(inp)}


def test_faces_and_extent(inp):
    ex = inp["extent"]
    assert ex["x_min_mm"] < ex["x_max_mm"] and ex["y_min_mm"] < ex["y_max_mm"]
    assert 90 < ex["x_max_mm"] - ex["x_min_mm"] < 110 and 40 < ex["y_max_mm"] - ex["y_min_mm"] < 50  # a ~100 x 45 mm board
    assert ex["n_top"] > 0 and ex["n_bottom"] > 0
    assert inp["parts"]["U30"]["bottom"] is False


def test_copper_layers_from_stackup(inp):
    cu = inp["copper"]
    assert [c["name"] for c in cu] == ["L1", "L2", "L3", "L4", "L5", "L6"]
    assert sum(c["thickness_m"] for c in cu) == pytest.approx(2 * 35e-6 + 4 * 15.2e-6)


def test_classify_rules():
    assert I.classify("C1", {"fp": "C_0402"}, None)[0] == "passive_no_row"
    assert I.classify("U4", {"fp": "SolderPad_1_1.0mm"}, None)[0] == "non_part"
    assert I.classify("JP1", {"fp": "x"}, None)[0] == "no_heat"
    assert I.classify("U99", {"fp": "SOT23"}, None)[0] == "flagged_no_row"
    assert I.classify("R1", {"fp": "0402"}, {"typ_w": 0.0, "max_w": 0.001, "basis": "x"})[0] == "published"
    assert I.classify("R2", {"fp": "0402"}, {"typ_w": 0.0, "max_w": 0.0, "basis": "not computed: x"})[0] == "flagged_unknown"
