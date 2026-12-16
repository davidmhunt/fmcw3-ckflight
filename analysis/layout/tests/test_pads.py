"""LAY-07: exposed-pad vias and land patterns against the datasheet pages."""
from __future__ import annotations

import pathlib
import sys

import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.layout.models import extract as EX  # noqa: E402
from analysis.layout.models import pads as PD  # noqa: E402


def test_judge_eq_rule_has_a_tolerance_and_names_the_direction():
    rule = PD.R("pad_len", "eq", 0.5, 1, "x", 0.1)
    assert PD._judge(rule, 0.55)[0] == "meets"
    assert PD._judge(rule, 0.60)[0] == "meets"          # exactly on the tolerance
    v, t = PD._judge(rule, 0.75)
    assert v == "differs" and "larger" in t
    v, t = PD._judge(rule, 0.30)
    assert v == "differs" and "smaller" in t


def test_judge_floor_ceiling_range_and_info():
    assert PD._judge(PD.R("a", "ge", 25, 1, "x"), 9)[0] == "flag"
    assert PD._judge(PD.R("a", "ge", 25, 1, "x"), 25)[0] == "meets"
    assert PD._judge(PD.R("a", "le", 0, 1, "x"), 4)[0] == "flag"
    assert PD._judge(PD.R("a", "le", 0, 1, "x"), 0)[0] == "meets"
    assert PD._judge(PD.R("a", "range", 0.30, 1, "x", hi=0.33), 0.254)[0] == "flag"
    assert PD._judge(PD.R("a", "range", 0.30, 1, "x", hi=0.33), 0.31)[0] == "meets"
    assert PD._judge(PD.R("a", "info", None, 1, "x"), 3.0)[0] == "no_limit"
    assert PD._judge(PD.R("a", "eq", 1.0, 1, "x", 0.1), None)[0] == "no_geometry"


def test_min_nn_and_gap():
    assert PD._min_nn([(0, 0), (3, 4), (0, 1)]) == 1.0
    assert PD._min_nn([(0, 0)]) is None
    assert PD._gap((0, 0, 1, 1), (2, 0, 3, 1)) == 1.0


def test_every_land_row_cites_a_held_datasheet_page():
    ids = {e["id"] for e in yaml.safe_load((ROOT / "datasheets" / "manifest.yaml").read_text())["entries"]}
    for ref, spec in PD.LAND.items():
        assert spec["src"] in ids, ref
        for r in spec["rules"]:
            assert r["src"] is None or r["src"] in ids
            assert isinstance(r["page"], int) and r["page"] >= 1
            assert r["says"]
            assert r["rule"] in ("eq", "ge", "le", "range", "info")
            if r["rule"] != "info":
                assert r["value"] is not None
            if r["rule"] == "eq":
                assert r["tol"] is not None


def test_measure_reads_the_footprint_not_the_paste_pads():
    board = EX.read_board()
    m = PD.measure(board, "U22", "9")
    # the four paste-only pieces of the DFN8 footprint carry no copper and are not counted as signal or exposed pad
    assert m["ep_pieces"] == 1 and m["signal_pads"] == 8
    assert m["ep_long"] == pytest.approx(3.24, abs=1e-3) and m["ep_short"] == pytest.approx(2.30, abs=1e-3)
    assert m["pitch"] == pytest.approx(0.8, abs=1e-3)


def test_vias_in_the_exposed_pad_are_counted_once_from_footprint_and_board():
    board = EX.read_board()
    u14 = PD.measure(board, "U14", "21")
    assert u14["via_from_footprint"] == 9 and u14["via_count"] == u14["via_from_footprint"] + u14["via_from_board"]
    u8 = PD.measure(board, "U8", "65")
    assert u8["via_from_footprint"] == 0 and u8["via_from_board"] == u8["via_count"] > 0


def test_rows_use_known_verdicts_and_no_geometry_parts_are_listed():
    r = PD.analyse()
    assert all(x["verdict"] in ("meets", "differs", "flag", "no_limit", "no_geometry") for x in r["rows"])
    assert "U21" in r["no_geometry"] and "U23" in r["no_geometry"]
    assert not {x["ref"] for x in r["rows"]} & set(r["no_geometry"])
    assert sum(r["by_verdict"].values()) == len(r["rows"])


def test_every_part_with_a_land_entry_has_rows_or_a_reason():
    r = PD.analyse()
    for ref in PD.LAND:
        assert ref in r["parts"] or ref in r["no_geometry"], ref


def test_w25q128_via_rule_is_a_ceiling_of_zero():
    rows = {(x["ref"], x["item"]): x for x in PD.analyse()["rows"]}
    x = rows[("U40", "via_count")]
    assert x["rule"] == "le" and x["datasheet"] == 0 and x["page"] == 70
    assert x["verdict"] == ("flag" if x["board"] > 0 else "meets")
