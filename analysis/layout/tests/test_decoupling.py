"""LAY-06: capacitors at the power pins: value and distance, each against its datasheet page."""
from __future__ import annotations

import pathlib
import sys

import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.layout.models import decoupling as DC  # noqa: E402
from analysis.layout.models import extract as EX  # noqa: E402

VERDICTS = {"meets", "flag", "differs", "no_limit", "no_geometry"}


def _spec(**kw):
    base = {"min_uf": None, "max_uf": None, "need": None, "max_mm": None, "kind": "requirement"}
    base.update(kw)
    return base


def _near(d, uf=0.1):
    return {"ref": "C1", "uf": uf, "value": "x", "distance_mm": d, "gap_mm": d, "same_side": True, "layer": "F.Cu"}


def test_judge_min_value_uses_the_sum_within_the_radius():
    near = _near(1.0)
    assert DC._judge(_spec(min_uf=0.1), near, [near], 0.1)[0] == "meets"
    assert DC._judge(_spec(min_uf=0.2), near, [near], 0.1)[0] == "flag"
    assert DC._judge(_spec(min_uf=0.2), near, [near, _near(2.0)], 0.2)[0] == "meets"


def test_judge_max_value_and_distance():
    near = _near(3.0)
    assert DC._judge(_spec(max_uf=10.0), near, [near], 11.0)[0] == "flag"
    assert DC._judge(_spec(max_mm=2.0), near, [near], 0.1)[0] == "flag"
    assert DC._judge(_spec(max_mm=4.0), near, [near], 0.1)[0] == "meets"


def test_judge_need_ranges_each_must_be_filled():
    a, b = _near(1.0, 4.7), _near(1.5, 0.1)
    need = [(4.7, None), (0.05, 0.5)]
    assert DC._judge(_spec(need=need), a, [a, b], 4.8)[0] == "meets"
    v, why = DC._judge(_spec(need=need), a, [a], 4.7)
    assert v == "flag" and "0.05 uF to 0.5 uF" in why[0]
    # a picofarad range reads in pF
    assert "5 pF to 20 pF" in DC._judge(_spec(need=[(5e-6, 2e-5)]), a, [a], 4.7)[1][0]


def test_judge_nothing_stated_is_no_limit_and_a_reference_only_differs():
    near = _near(1.0)
    assert DC._judge(_spec(kind="none"), near, [near], 0.1)[0] == "no_limit"
    assert DC._judge(_spec(kind="reference", min_uf=1.0), near, [near], 0.1)[0] == "differs"
    assert DC._judge(_spec(kind="requirement", min_uf=1.0), near, [near], 0.1)[0] == "flag"


def test_judge_no_capacitor_nearby_is_flagged_even_without_a_stated_limit():
    far = _near(9.0)
    assert DC._judge(_spec(kind="none"), far, [], 0.0)[0] == "flag"
    assert DC._judge(_spec(kind="none"), None, [], 0.0)[0] == "flag"


def test_every_spec_cites_a_held_datasheet_page():
    manifest = yaml.safe_load((ROOT / "datasheets" / "manifest.yaml").read_text())["entries"]
    ids = {e["id"] for e in manifest}
    for s in DC.SPEC:
        assert s["src"] in ids, s
        assert s["kind"] in ("requirement", "reference", "none")
        assert s["page"] is None or (isinstance(s["page"], int) and s["page"] >= 1)
        assert s["says"] and s["pins"]
        if s["kind"] == "none":
            assert s["min_uf"] is None and s["max_uf"] is None and not s["need"] and s["max_mm"] is None


def test_rows_cover_every_spec_pin_and_use_known_verdicts():
    r = DC.analyse()
    want = {(ref, pin) for s in DC.SPEC for ref in s["refs"] for pin in s["pins"]}
    got = {(x["ref"], x["pin"]) for x in r["rows"]}
    assert want <= got
    assert all(x["verdict"] in VERDICTS for x in r["rows"])
    assert sum(r["by_verdict"].values()) == len(r["rows"])


def test_u30_has_a_row_for_every_supply_pad_that_is_not_ground():
    board = EX.read_board()
    pads = {p.number for p in board.footprints["U30"].pads if p.ptype == "power_in" and p.net != DC.GROUND}
    got = {x["pin"] for x in DC.analyse()["rows"] if x["ref"] == "U30"}
    assert got == pads and len(pads) > 20
    assert all(x["verdict"] == "no_limit" for x in DC.analyse()["rows"] if x["ref"] == "U30")


def test_part_with_no_geometry_is_listed_with_its_reason_and_not_measured():
    r = DC.analyse()
    assert "U21" in r["no_geometry"] and "no geometry yet" in r["no_geometry"]["U21"]
    for x in r["rows"]:
        if x["ref"] in r["no_geometry"]:
            assert x["verdict"] == "no_geometry" and x["nearest"] is None


def test_distance_is_the_nearest_pad_centre_to_pad_centre_distance():
    import math
    board = EX.read_board()
    checked = 0
    for x in DC.analyse()["rows"]:
        n = x["nearest"]
        if not n or n.get("through"):
            continue
        ic = [p for p in board.footprints[x["ref"]].pads if p.number == x["pin"]]
        cap = [p for p in board.footprints[n["ref"]].pads if p.net == x["net"]]
        d = min(math.dist(a.at, b.at) for a in ic for b in cap)
        assert d == pytest.approx(n["distance_mm"], abs=1e-9)
        assert 0 <= n["gap_mm"] <= n["distance_mm"] + 1e-9
        checked += 1
    assert checked > 50


def test_cap_behind_a_series_part_is_named():
    rows = {(x["ref"], x["pin"]): x for x in DC.analyse()["rows"]}
    x = rows[("U11", "6")]
    assert x["nearest"] and x["nearest"]["through"] == "L2"
    assert any("behind series part" in w for w in x["reasons"])


def test_ltc2292_vdd_pins_are_judged_against_the_page_value():
    rows = [x for x in DC.analyse()["rows"] if x["ref"] == "U8" and x["group"] == "VDD"]
    assert {x["pin"] for x in rows} == {"7", "10", "18", "63"}
    assert all(x["limits"]["min_uf"] == 0.1 and x["src"] == "adi-ltc2292-datasheet" and x["page"] == 8 for x in rows)
