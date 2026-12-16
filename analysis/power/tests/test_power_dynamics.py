"""PWR-04 (buck phase margin and start-up peak) and PWR-06 (load step per rail): the committed results against hand arithmetic.

The checks below read the results of the decks (sim/survey.json) and recompute what a designer would by hand from the
netlist and the datasheet numbers; none calls the models' own functions (Appendix B). The decks are run by survey.py.
"""
from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
DOM = HERE.parent
ROOT = DOM.parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

from analysis._shared import netlist as NL  # noqa: E402

BUCKS = {"1V0": ("U17", "R32", "R33"), "3V8": ("U18", "R34", "R35"), "5V6": ("U19", "R36", "R37")}


def _survey() -> dict:
    return json.loads((DOM / "sim" / "survey.json").read_text())


def test_dynamics_constants_match_manifest():
    from analysis.power.models import buck_loop, ldo_step, output_caps

    entries = yaml.safe_load((ROOT / "datasheets" / "manifest.yaml").read_text())["entries"]
    ids = {e["id"] for e in entries}
    for tbl in (buck_loop.TABLE, ldo_step.TABLE, output_caps.TABLE):
        assert tbl.problems(ids) == [], tbl.problems(ids)
        errs = tbl.verify_pdf_tables(entries)
        assert errs == [], "\n".join(errs)


def test_anchor_dc_gain_by_hand():
    """Figure 9-6 (p20): 0.5 to 1.5 A on the 5 V output moves it 14 mV for good, so K0 = dI / (beta dV), beta = 0.6 / 5."""
    sv = _survey()
    k0 = sv["buck_loop"]["fits"][0]["comp"]["k0"]
    assert abs(k0 - 1.0 / ((0.6 / 5.0) * 0.014)) / k0 < 0.01


def test_anchor_switching_model_reproduces_figure():
    """The second method (cycle-by-cycle switching deck) against the figure's own peak and DC shift, read from the plot."""
    a = _survey()["buck_loop"]["anchor_sw"]
    assert abs(a["over_mv"] - 222.0) / 222.0 < 0.05
    assert abs(a["under_mv"] - 225.0) / 225.0 < 0.05
    assert abs(a["dc_mv"] - 14.0) < 1.5


def test_sheet_designs_keep_their_margin():
    """The sheet's own 1.1 MHz designs (Table 9-2) keep at least 45 deg under every fit and amplifier hypothesis."""
    assert all(t["pm_min_deg"] >= 45.0 for t in _survey()["buck_loop"]["table_y"])


def test_buck_crossover_by_hand():
    """Above the inductor's pole a current-mode buck is a current source into C: |T| = beta KM / (2 pi f C) = 1 at fc."""
    nl = NL.read()
    sv = _survey()
    km = sv["buck_loop"]["fits"][0]["comp"]["km"]     # the typical corner keeps the 500 kHz network (H1)
    for rail, (ref, rt, rb) in BUCKS.items():
        b = sv["buck_loop"]["bucks"][rail]
        beta = nl.r(rb) / (nl.r(rt) + nl.r(rb))
        fc_hand = beta * km / (2 * math.pi * b["caps"]["typ_f"])
        assert abs(b["pm"]["fc_typ_hz"] - fc_hand) / fc_hand < 0.10, (rail, b["pm"]["fc_typ_hz"], fc_hand)


def test_buck_step_by_hand():
    """First dip of a current-mode buck about dI / (2 pi fc C), a little less because the loop starts to act during the edge."""
    sv = _survey()
    for rail in BUCKS:
        b = sv["buck_loop"]["bucks"][rail]
        hand = b["step"]["typ_a"] / (2 * math.pi * b["pm"]["fc_typ_hz"] * b["caps"]["typ_f"])
        ratio = b["step_resp"]["typ_v"] / hand
        assert 0.6 < ratio < 1.0, (rail, ratio)


def test_buck_methods_agree():
    """SPICE (the decks) against the Python loop, and the switching decks against the averaged deck."""
    sv = _survey()
    for rail, b in sv["buck_loop"]["bucks"].items():
        pm, s = b["pm"], b["step_resp"]
        assert abs(pm["typ_deg"] - pm["py_typ_deg"]) < 0.3 and abs(pm["worst_deg"] - pm["py_worst_deg"]) < 0.3, rail
        assert abs(s["typ_v"] - s["py_typ_v"]) / s["typ_v"] < 0.02, rail
        assert abs(s["sw_dip_typ_v"] - s["typ_v"]) / s["typ_v"] < 0.03, rail
        assert abs(s["sw_dip_worst_v"] - s["py_worst_v"]) / s["py_worst_v"] < 0.03, rail
        st = b["start"]
        assert abs(st["typ_over_v"] - st["avg_typ_over_v"]) < 1.5e-3, rail   # start-up at the typical corner: both models


def test_buck_command_stays_under_current_limit():
    """The averaged model has no current limit: its commanded peak must stay under the 2.7 A minimum (TI SLUSEF6C p5)."""
    for rail, b in _survey()["buck_loop"]["bucks"].items():
        assert b["cmd_max_a"] < 2.7, (rail, b["cmd_max_a"])


def test_ldo_fit_and_step_by_hand():
    """An LDO's first dip is about dI / G (G its output transconductance); G near the figure's dI / dip."""
    sv = _survey()
    figs = {"ld39200_byp": (1.99, 0.053), "ld39200_nobyp": (1.99, 0.045), "tps7a49": (0.119, 0.021), "lp5907": (0.249, 0.040)}
    for fam, (di, dip) in figs.items():
        g = sv["ldo_step"]["fits"][fam][0]["g"]
        assert 0.6 < g / (di / dip) < 1.05, (fam, g, di / dip)
    for rail, x in sv["ldo_step"]["ldos"].items():
        hand = x["step"]["typ_a"] / x["g_typ"]
        assert abs(x["typ_v"] - hand) / hand < 0.5, (rail, x["typ_v"], hand)
        assert abs(x["typ_v"] - x["py_typ_v"]) / x["typ_v"] < 0.02 and abs(x["worst_v"] - x["py_worst_v"]) / x["worst_v"] < 0.02, rail


def test_decks_are_built_from_the_netlist():
    nl = NL.read()
    sv = _survey()
    decks = sv["buck_loop"]["decks"] + sv["ldo_step"]["decks"]
    assert len(decks) == 1 + 3 * 5 + 7
    for d in decks:
        txt = (DOM / d).read_text()
        assert ".include ../../_shared/sim/spice/regulators_ac.lib" in txt, d
    for rail, (ref, rt, rb) in BUCKS.items():
        txt = (DOM / "sim" / f"buck_ss_{ref.lower()}.cir").read_text()
        assert re.search(rf"^Rtt x_t fb_t {nl.r(rt):g}$", txt, re.M) and re.search(rf"^Rbt fb_t 0 {nl.r(rb):g}$", txt, re.M), rail


def test_step_rows_judged_against_static_room():
    """Each step row's limit is the least room a pin on the rail has left (PWR-01 rows), recomputed here."""
    sv = _survey()
    for rid, r in sv["rows"].items():
        if not rid.startswith("step_"):
            continue
        pins = [p for p in sv["pin_list"] if p["rail"] == r["rail"]]
        lo = min((p["pin_min_v"] - p["rec_min_v"]) * 1e3 for p in pins if p["rec_min_v"] is not None)
        hi = min((p["rec_max_v"] - p["pin_max_v"]) * 1e3 for p in pins if p["rec_max_v"] is not None)
        assert abs(r["limit"] - min(lo, hi)) < 0.01, rid
        assert (r["status"] == "Gap") == (r["worst"] > r["limit"]), rid
    # the PA enable: the 5V6 dip and release are larger than the room under U22's 6.0 V maximum (P19)
    assert sv["rows"]["step_5v6"]["status"] == "Gap" and sv["rows"]["step_5v6"]["finding"] == "P19"


def test_buck_start_worst_not_below_typical():
    """Rubric monotonic rule: the worst start-up peak is the larger of the typical and the least-margin corner peaks."""
    rows = {k: v for k, v in _survey()["rows"].items() if k.startswith("buck_start_")}
    assert rows
    for rid, r in rows.items():
        assert r["worst"] >= r["typ"], (rid, r["typ"], r["worst"])
