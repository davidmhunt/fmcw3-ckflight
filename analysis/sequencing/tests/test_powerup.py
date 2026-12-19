"""SEQ-01: hand checks of the power-up simulation. Each expected value is arithmetic on the netlist, the datasheet constants and the hand-overs; the simulated values are read from `sim/survey.json`, never from the model."""
from __future__ import annotations

import json
import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest

from analysis.sequencing import inputs as IN
from analysis.sequencing import parts_seq as P

SURVEY = json.loads((ROOT / "analysis/sequencing/sim/survey.json").read_text())
ROWS, DETAIL = SURVEY["rows"], SURVEY["detail"]["powerup"] if "powerup" in SURVEY["detail"] else SURVEY["detail"]


def _adj(ref: str):
    a = IN.adj_networks()[ref]
    return a["rtop_ohm"], a["rbot_ohm"], a["cap_f"], a["rtop_tol"]


@pytest.mark.handcheck("SEQ-01")
def test_u23_bypass_ramp_by_hand():
    """1V8 rises as Vref + (Vf - Vref)(1 - exp(-t / (Rtop Cbyp))) once the output has followed the reference to Vref: 1 % to 90 % in -tau ln(1 - x), x = (0.9 Vf - Vref) / (Vf - Vref)."""
    rt, rb, c, tol = _adj("U23")
    vref = 0.5                                                  # st-ld39200-datasheet p6 Table 5, VADJ typ
    vf = vref * (1 + rt / rb)
    assert vf == pytest.approx(IN.rail_v("1V8")["nom"], abs=1e-6)                                  # the power hand-over's set point
    tau = rt * c
    assert tau == pytest.approx(23.45e-3, rel=1e-3)
    x = (0.9 * vf - vref) / (vf - vref)
    hand = -tau * math.log(1 - x)
    assert hand * 1e3 == pytest.approx(46.54, abs=0.02)
    typ = ROWS["seq01_ramp_max_1v8"]["typ"]
    assert typ == pytest.approx(hand * 1e3, rel=0.005)                                              # the reference's own 0.17 ms start is the rest
    # slow side: R +1 % on the top and -1 % on the bottom, C +10 %: the worst corner of the row
    rts, rbs, cs = rt * (1 + tol), rb * (1 - tol), c * 1.10
    vfs = vref * (1 + rts / rbs)
    xs = (0.9 * vfs - vref) / (vfs - vref)
    hand_slow = -(rts * cs) * math.log(1 - xs)
    assert hand_slow * 1e3 == pytest.approx(51.85, abs=0.05)
    assert ROWS["seq01_ramp_max_1v8"]["worst"] == pytest.approx(hand_slow * 1e3, rel=0.005)
    assert hand_slow * 1e3 > 50.0 and ROWS["seq01_ramp_max_1v8"]["status"] == "Gap"             # P3: over the FPGA's 50 ms (DS181 p9 Table 7)


@pytest.mark.handcheck("SEQ-01")
def test_u25_fixed_ldo_ramp_by_hand():
    """U25 has no ADJ pin: first-order start with EN to 90 % in 172 us (Figure 23), so 1 % to 90 % is tau ln(0.99 / 0.1) with tau = t90 / ln 10 = 74.7 us."""
    tau = P.LD_T90_FIG23_S / math.log(10)
    hand = tau * math.log(0.99 / 0.10)
    assert hand * 1e3 == pytest.approx(0.1713, abs=0.0005)
    assert ROWS["seq01_ramp_min_3v3d"]["typ"] == pytest.approx(hand * 1e3, rel=0.02)
    assert hand * 1e3 < 0.2 and ROWS["seq01_ramp_min_3v3d"]["status"] == "Gap"                     # P23: under DS181's 0.2 ms minimum


@pytest.mark.handcheck("SEQ-01")
def test_buck_soft_start_and_supervisor_release_by_hand():
    """1V0 ramps linearly over tSS from the 12 V UVLO crossing; U50 releases 20 ms after 1V0 passes VIT (1.01 x 0.84 V at the typical hysteresis); U23 EN follows."""
    t0 = P.LMR_UVLO_R_TYP_V / IN.rail_v("12V")["nom"] * 1e-3                                         # 12 V ramps in 1 ms: UVLO crossing
    gain = 0.6 * (1 + 68e3 / 100e3)                                                                  # VFB x (1 + R32 / R33) at the end of the soft start
    assert gain == pytest.approx(IN.rail_v("1V0")["nom"], abs=1e-3)
    vrel = P.SUP_VIT_G09_V * (1 + P.SUP_VHYS_TYP)
    t_cross = t0 + vrel / gain * P.LMR_TSS_TYP_S
    hand = t_cross + P.SUP_TD_TYP_S
    assert hand * 1e3 == pytest.approx(23.69, abs=0.02)
    assert ROWS["seq01_u23_release"]["typ"] == pytest.approx(hand * 1e3, abs=0.2)
    # the 1V0 ramp itself (1 % to 90 %): 89 % of tSS
    assert ROWS["seq01_ramp_max_1v0"]["typ"] == pytest.approx(0.89 * P.LMR_TSS_TYP_S * 1e3, rel=0.01)
    assert ROWS["seq01_ramp_max_1v0"]["worst"] == pytest.approx(0.89 * P.LMR_TSS_MAX_S * 1e3, rel=0.03)


@pytest.mark.handcheck("SEQ-01")
def test_every_rail_settles_to_the_power_set_point():
    for rail, d in DETAIL["rails"].items():
        assert d["settled"], rail
        assert d["final_typ"] == pytest.approx(IN.rail_v(rail)["nom"], abs=0.002), rail             # power.yaml set point within the model's loop error
        assert d["final_lo"] > d["band"][0] - 2e-4 and d["final_hi"] < d["band"][1] + 2e-4, rail     # the tolerance corners sit in the rated-bound band
    assert DETAIL["rails"]["3V3A"]["final_typ"] == pytest.approx(0.5 * (1 + 18700 / 3300), abs=2e-3)


@pytest.mark.handcheck("SEQ-01")
def test_fpga_order_and_vcco_rule_by_hand():
    o = DETAIL["order"]
    assert o["aux_after_int"]["min"] > 0 and o["vcco_after_aux"]["min"] > 0                         # VCCINT, VCCAUX, VCCO in the recommended order in every corner
    assert DETAIL["vcco_minus_vccaux"]["worst"] < 3.3 - 1.7 and DETAIL["vcco_minus_vccaux"]["time_over_s"] == 0.0
    assert ROWS["seq01_vcco_aux"]["limit"] == 2.625
    assert ROWS["seq01_order_aux"]["worst"] > 1 and ROWS["seq01_order_vcco"]["worst"] > 1


@pytest.mark.handcheck("SEQ-01")
def test_tau_rows_and_figure_24_consistency():
    for ref, row in (("U22", "seq01_tau_u22"), ("U23", "seq01_tau_u23"), ("U24", "seq01_tau_u24")):
        rt, rb, c, tol = _adj(ref)
        assert ROWS[row]["typ"] == pytest.approx(rt * c * 1e3, rel=1e-3)
        assert ROWS[row]["worst"] == pytest.approx(rt * (1 + tol) * c * 1.10 * 1e3, rel=1e-3)
    # Figure 24 (3.3 V out, 470 nF, 56.4 ms to 90 %) implies the resistor across the capacitor: it is a standard value near 56 kohm
    vref, vf = 0.5, 3.3
    x = (0.9 * vf - vref) / (vf - vref)
    rtop = P.LD_T90_FIG24_S / (-math.log(1 - x)) / 470e-9
    assert 50e3 < rtop < 62e3


def test_deck_carries_the_sourced_numbers():
    deck = (ROOT / "analysis/sequencing/sim/powerup.cir").read_text()
    assert "VFB=0.6" in deck and "UR=3.89" in deck and f"TSS={P.LMR_TSS_TYP_S:g}" in deck
    assert "R_R45 n1v8 fb_U23 49900" in deck and "C_C97 n1v8 fb_U23 4.7e-07" in deck
    assert "ILIM=3.5" in deck and "ILIM=2.7" in deck and "RDIS=230" in deck
    assert deck.count("Vsrc src 0 PWL(0 0 0.001 12)") == 1                                           # starts from 0 V, no uic
    assert ".tran" in deck and not any(l.split()[-1].lower() == "uic" for l in deck.splitlines() if l.lower().startswith(".tran"))


def test_divider_resistors_named_in_views_are_the_netlists():
    a = IN.adj_networks()
    assert {k: (a[k]["top"], a[k]["bot"]) for k in ("U17", "U18", "U19", "U21", "U22", "U23", "U24")} == {
        "U17": ("R32", "R33"), "U18": ("R34", "R35"), "U19": ("R36", "R37"), "U21": ("R306", "R307"), "U22": ("R43", "R44"), "U23": ("R45", "R46"), "U24": ("R47", "R48")}
