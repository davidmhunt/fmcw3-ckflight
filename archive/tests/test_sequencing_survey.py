"""The survey of analysis/32_sequencing (ana-02 audit, 2026-12-12): headline rows recomputed from netlist values and datasheet
constants written here, without calling the model (docs/goals/analysis.md, "Tests from the physics")."""
import json
import math
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SEQ = ROOT / "analysis" / "32_sequencing"
SV = json.loads((SEQ / "sim" / "survey.json").read_text())
ROWS = SV["rows"]


def test_1v8_ramp_by_hand_at_the_local_typical_temperature():
    """P3: U23's 1V8 rises with tau = R45 x C97 towards VF = VADJ (1 + R45 / R46) - IADJ R45 (st-ld39200 p6: VADJ 0.5 V +-2 %,
    IADJ 100 nA); DS181 Table 7 reads the ramp to 90 % of nominal (1.62 V). The slow corner is the lowest final value: R45 low,
    R46 high (1 %, 100 ppm/C of opposite sign at the local typical 117.6 C; startup_inputs part temperatures), VADJ low, IADJ
    lowering it, C97 at nominal + 10 %."""
    dt = 117.6 - 25.0
    r1 = 49.9e3 * 0.99 * (1 - 100e-6 * dt)
    r2 = 18.7e3 * 1.01 * (1 + 100e-6 * dt)
    vadj, iadj, c = 0.5 * 0.98, 100e-9, 470e-9 * 1.10
    vf = vadj * (1 + r1 / r2) - iadj * r1
    t90 = r1 * c * math.log((vf - vadj) / (vf - 1.62)) * 1e3
    assert ROWS["t7_1v8"]["local_typ"] == pytest.approx(t90, rel=0.05)


def test_u51_release_margin_by_hand_at_the_local_typical_temperature():
    """P26: U51 (TPS3808G18) releases at most at VIT (1.67 V) + 1.5 % with 2.5 % hysteresis (ti-tps3808 p3, p6). The lowest
    final 1V8 is VADJ (1 + R45 / R46) - IADJ R45 at VADJ - 2 %, IADJ 100 nA (st-ld39200 p6), R45 low and R46 high (1 %,
    100 ppm/C of opposite sign) at the local typical 117.6 C (the dividers' rated range holds there; the local worst puts them
    above it). The margin is the final value less the release level, in mV."""
    dt = 117.6 - 25.0
    r1 = 49.9e3 * 0.99 * (1 - 100e-6 * dt)
    r2 = 18.7e3 * 1.01 * (1 + 100e-6 * dt)
    vf = 0.5 * 0.98 * (1 + r1 / r2) - 100e-9 * r1
    release = 1.67 * 1.015 * 1.025
    facts = json.loads((SEQ / "sim" / "facts.json").read_text())
    assert facts["u51_release_max_v"]["value"] == pytest.approx(release, abs=1e-4)
    assert facts["u51_margin_local_typ_mv"]["value"] == pytest.approx((vf - release) * 1e3, abs=1.0)


def test_3v3d_ramp_by_hand_from_figure_23():
    """P23: U25 has no bypass capacitor, so 3V3D follows the LD39200's own start-up, Figure 23 (st-ld39200 p13, the digitised
    points of ld39200_fig23.csv). DS181 Table 7 reads 1 % to 90 % of the nominal 3.3 V: the time between those two levels on
    the figure's own points, worked here, against the survey's typical. Fitted, not validated: the tree's U25 is fitted to this
    same figure, which is the only start-up curve on the sheet, so this reproduces the fitted curve and is not an independent
    check of the 3V3D ramp on the board (no spread is published either)."""
    import csv
    pts = [(float(r["t_us"]), float(r["vout_v"])) for r in csv.DictReader((SEQ / "ld39200_fig23.csv").open())]

    def cross(v):
        return next(t0 + (t1 - t0) * (v - v0) / (v1 - v0) for (t0, v0), (t1, v1) in zip(pts, pts[1:]) if v0 < v <= v1)
    hand_ms = (cross(0.9 * 3.3) - cross(0.01 * 3.3)) * 1e-3
    assert ROWS["t7_3v3d"]["typ"] == pytest.approx(hand_ms, rel=0.10)


def test_10v_over_12v_at_removal_by_rc_discharge():
    """U21 at 12 V removal (rows u21_reverse, fall_10v). 12 V feeds the three bucks: at about 3.6 W they take its 10.4 uF from
    12 V to their falling UVLO (3.58 V typical, ti-lmr51420 p5) in C (V0^2 - Vuv^2) / 2P, a fraction of a millisecond. U21
    cannot sink, so 10V then falls only by its own RC: its load 1.66 mA (U7) at 10.07 V = 1.185 (1 + 150k / 20k)
    (ti-tps7a49 p5), into C98 10 uF derated at 10 V by the vendor curve plus C21 100 nF. So the largest OUT-over-IN is
    10.07 V less the UVLO, and 10V reaches 10 % after tau ln 10."""
    import csv
    import numpy as np
    rows = [(float(r["dc_volts"]), float(r["delta_c_percent"])) for r in
            csv.DictReader(open(ROOT / "analysis" / "31_power" / "dcbias_cl21a106.csv"))]
    vout = 1.185 * (1 + 150.0 / 20.0)
    c10 = 10e-6 * (1 + float(np.interp(vout, *zip(*rows))) / 100.0) + 100e-9
    tau = vout / 1.6592e-3 * c10
    p_in = (1.008 * 0.159 + 3.809 * (0.005 + 0.097 + 0.078 + 0.164 + 0.023 + 0.104) + 5.6 * (0.0046 + 0.220)) / 0.9
    t_uv = 10.4e-6 * (12.0 ** 2 - 3.58 ** 2) / (2 * p_in)
    assert t_uv < 1e-3 < tau
    hand_diff = vout * math.exp(-t_uv / tau) - 3.58
    assert ROWS["d10v_over_12v_down"]["typ"] == pytest.approx(hand_diff, rel=0.05)
    assert ROWS["fall_10v"]["typ"] == pytest.approx(tau * math.log(10.0) * 1e3, rel=0.05)


def test_vbus_into_bcbus7_by_hand():
    """P28: VBUS (5.25 V, USB 2.0 maximum) through R82 4.7k into R83 10k (the netlist) with 3V3D at 0."""
    assert ROWS["usb_bcbus7"]["worst"] == pytest.approx(5.25 * 10e3 / (4.7e3 + 10e3), rel=1e-6)


def test_charge_pump_current_by_hand():
    """U7's input current is at most U1's ICP = 25.5 / RSET (adi-adf4158 p8), RSET = R1 = 5.49k (the netlist): under the 10 mA
    of ti-tlv172 p7 note 2."""
    i = 25.5 / 5490.0 * 1e3
    assert ROWS["cp_current"]["worst"] == pytest.approx(i, rel=1e-6)
    assert i < 10.0


def test_overshoot_headroom_of_each_fpga_rail():
    """The headroom a start-up overshoot may use: DS181 p1 VCCINT 1.1 V over 1.008 V, VCCAUX 2.0 V over 1.8 V, VCCO 3.6 V over
    3.3 V."""
    for rail, vmax, vnom in (("1v0", 1.1, 1.008), ("1v8", 2.0, 1.8), ("3v3d", 3.6, 3.3)):
        assert ROWS["over_" + rail]["lim"] == pytest.approx(100 * (vmax / vnom - 1), rel=1e-9)
        assert ROWS["over_" + rail]["worst"] < ROWS["over_" + rail]["lim"]


def test_if_coupling_by_hand():
    """The 5V ramp couples i = C dV/dt through C9 (10 nF) into U45's input: 0.8 x 5 V over the fastest 10 to 90 % ramp."""
    ms = ROWS["ramp_5v"]["fast"]["worst"]
    assert ROWS["if_coupling"]["worst"] == pytest.approx(10e-9 * 0.8 * 5.0 / (ms * 1e-3) * 1e3, rel=1e-9)
    assert ROWS["if_coupling"]["worst"] < 40.0          # adi-lt6232 p2: input current +-40 mA


def test_buck_ramp_is_0p8_tss_in_both_models():
    """A linear soft start from 0 to the set point over tSS has its 10 to 90 % in 0.8 tSS (ti-lmr51420 p5, Figure 9-4 p20 is
    linear): the tree and analysis 31's averaged model both give it."""
    b = SV["anchors"]["buck"]
    for ref in ("U17", "U18", "U19"):
        for tss, ramp in b[ref]["model31_ramp_ms"].items():
            assert ramp == pytest.approx(0.8 * float(tss), rel=0.01)
        assert b[ref]["model31_mono_mv"] == 0


def test_buck_typical_soft_start_reproduces_figure_9_4():
    """The tree's typical buck uses the sheet's typical tSS, 4.0 ms (ti-lmr51420 p5): a linear soft start gives 10 to 90 % in
    0.8 x 4.0 = 3.2 ms. Figure 9-4 (p20, drawn at the typical) rises 0 to 5 V in 4.2 +- 0.3 ms, so 3.36 +- 0.24 ms 10 to 90 %:
    the anchor the typical model must reproduce."""
    b = SV["anchors"]["buck"]
    for ref in ("U17", "U18", "U19"):
        assert b[ref]["tree_ramp_ms"]["typ"] == pytest.approx(0.8 * 4.0, rel=0.01)
        assert abs(b[ref]["tree_ramp_ms"]["typ"] - 0.8 * 4.2) <= 0.8 * 0.3


def test_u21_model_at_figure_20_conditions_against_figure_20():
    """TPS7A49 Figure 20 (p10, CNR/SS 10 nF, FB on OUT: no divider and no feed-forward capacitor): the digitised points
    (tps7a49_fig20.csv) fitted here to Vend (1 - exp(-t / tau)) by least squares on -ln(1 - v / Vend), 5 % to 95 %; the model
    run at the figure's conditions (startup.tps_fig20_text) ramps 10 to 90 % in tau ln 9; and the figure's own 10 and 90 %
    crossings. The board's 10V is not compared with the figure: it has R306, R307 and C309 (the next two tests)."""
    import csv
    pts = [(float(r["t_ms"]), float(r["vout_v"])) for r in csv.DictReader((SEQ / "tps7a49_fig20.csv").open())]
    s = [(t, -math.log(1 - v / 1.2)) for t, v in pts if 0.05 < v / 1.2 < 0.95]
    tau = sum(t * t for t, _ in s) / sum(t * y for t, y in s)

    def cross(f):
        return next(t0 + (t1 - t0) * (f * 1.2 - v0) / (v1 - v0) for (t0, v0), (t1, v1) in zip(pts, pts[1:]) if v0 < f * 1.2 <= v1)
    u = SV["anchors"]["u21"]
    assert u["sheet_fig20_ramp_10_90_ms"] == pytest.approx(cross(0.9) - cross(0.1), rel=1e-6)
    assert u["model_fig20_ramp_ms"] == pytest.approx(tau * math.log(9.0), rel=0.03)
    assert abs(u["model_fig20_ramp_ms"] - (cross(0.9) - cross(0.1))) <= 2 * u["sheet_fig20_err_ms"]
    assert u["model_fig20_minus_sheet_ms"] == pytest.approx(abs(u["model_fig20_ramp_ms"] - (cross(0.9) - cross(0.1))), abs=1e-9)


def test_corner_table_holds_every_factor_of_the_runs():
    """The corner table names every factor the survey's runs vary (survey.jobs) and every placeholder."""
    keys = {c["key"] for c in SV["corners"]}
    assert {"tss", "uvlo", "vadj", "iadj", "rdiv", "cbyp", "capk", "temp", "sup", "von", "ton", "u39", "tssk", "ld_t90", "tr12",
            "adapter", "loads", "drv", "u21_body", "muxout"} <= keys
    temps = {m["temp_case"] for m in json.loads((SEQ / "sim" / "survey_runs.json").read_text())["cases"].values()}
    assert temps == {"typ", "ambient", "local_typ", "local_worst"}
    # one corner table (audit review fix): the factors the deck's old 48-case slide held that the survey's lacked
    assert {"if", "clamp", "cases"} <= keys


def test_vtune_set_point_and_ripple_by_hand():
    """u10_vtune deep dive: VTUNE is U7's output from 10V, so it can be no higher than 10V plus the ripple on it. 10V is U21's
    VFB (1.185 V +-2.5 %, ti-tps7a49 p6) x (1 + R306 / R307) + IFB x R306 (150k and 20k, +-1 %, 100 ppm/C of opposite sign at
    the dividers' local typical 117.6 C, the rated range; IFB 100 nA max), worked here; the ripple is analysis 35's bound at
    the tune line (the largest v_local_bound_v of sim/effects.json, the local capacitors' bound). Against the HMC431's 11 V
    absolute maximum (adi-hmc431lp4 p3): typical and worst."""
    typ = 1.185 * (1 + 150e3 / 20e3)
    dt = 117.6 - 25.0
    r1, r2 = 150e3 * 1.01 * (1 + 100e-6 * dt), 20e3 * 0.99 * (1 - 100e-6 * dt)
    setpoint = 1.185 * 1.025 * (1 + r1 / r2) + 100e-9 * r1
    tune = json.loads((ROOT / "analysis" / "35_supply_noise" / "sim" / "effects.json").read_text())["effects"]["tune"]["cases"]
    ripple = max(r["v_local_bound_v"] for c in tune.values() for r in c["rows"])
    row = ROWS["v10_setpoint"]
    assert row["typ"] == pytest.approx(typ, abs=1e-3) and typ == pytest.approx(10.0725, abs=1e-4)
    assert row["set_local_typ_v"] == pytest.approx(setpoint, abs=0.02)          # analysis 31's figure, with its own temperatures
    assert row["ripple_bound_v"] == pytest.approx(ripple, rel=1e-9)
    worst = setpoint + ripple
    assert row["worst"] == pytest.approx(worst, abs=0.02) and worst < 11.0
    margin = 11.0 - row["worst"]
    assert 0.0 < margin < 0.1 * 11.0                                            # Marginal: inside 10 % of the maximum
    assert row["local_worst"] > row["worst"]                                    # the local-worst board only is further up


def test_control_pins_driven_high_by_hand():
    """i_adc_control: the FPGA's control pins into U8 judged driven as well as pulled up. Pulled up the current is the pull-up's
    (at most 330 uA, amd-ds181 p3); driven high through the LVCMOS output (40 ohm assumed) it is the output's, at most
    3.3 V / 40 ohm = 82 mA, and a diode carrying that much more current stands higher by at least n Vt ln(I2 / I1)."""
    r = ROWS["ctl_driven"]
    assert r["pullup_i_ma"] <= 0.330 and r["ro_ohm"] == 40.0
    assert r["driven_i_ma"] <= 3.3 / r["ro_ohm"] * 1e3
    assert r["driven_i_ma"] > 10.0 > r["pullup_i_ma"]                           # over the 10 mA proposed (P24) only when driven
    dv = r["driven_over_v"] - r["pullup_over_v"]
    assert dv >= 0.02585 * math.log(r["driven_i_ma"] / r["pullup_i_ma"]) - 0.01
    assert r["worst"] == -r["driven_over_v"] and r["typ"] == -r["pullup_over_v"]


def test_u21_c309_feed_forward_lag_by_hand():
    """C309 by hand: with an ideal loop the board's output is Vref (1 + (R306 / R307) / (1 + s R306 C309)) / (1 + R306 / R307)
    of its final value, and C309 (10 nF across R306 150k, tau 1.5 ms; startup_inputs) lags it. Vref rises as 1 - exp(-t / tau),
    tau = Figure 20's fit x C95; the 10 to 90 % of the board's output then is 8.4 ms, the figure of analysis 31's model and of
    the tree (both have C309 since the ana-02 audit review fix); without C309 it would be tau ln 9, 7.4 ms (Figure 20 is at
    1.2 V with no divider and no C309)."""
    u = SV["anchors"]["u21"]
    tau1 = u["fit_tau_ms"] * 1.0              # ms, at C95 = 10 nF
    tau2 = 150e3 * 10e-9 * 1e3                # ms
    k = 150e3 / 20e3

    def vout(t):
        lp = 1 - (tau1 * math.exp(-t / tau1) - tau2 * math.exp(-t / tau2)) / (tau1 - tau2)
        return ((1 - math.exp(-t / tau1)) + k * lp) / (1 + k)

    def cross(f):
        lo, hi = 0.0, 200.0
        for _ in range(80):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if vout(mid) < f else (lo, mid)
        return lo
    ramp = cross(0.9) - cross(0.1)
    assert ramp == pytest.approx(u["model31_ramp_ms"]["typ"], abs=u["sheet_fig20_err_ms"])      # 31's model has C309
    assert ramp == pytest.approx(u["tree_ramp_ms"]["typ"], abs=u["sheet_fig20_err_ms"])         # and so has the tree
    assert ramp - tau1 * math.log(9.0) > u["sheet_fig20_err_ms"]                                 # C309 is not negligible


def test_one_u21_start_up_model_across_31_and_32():
    """The two U21 start-up models agree to the figure's reading error: the tree's (analysis 32, with R306, R307 and C309 from
    the netlist) and analysis 31's own (sv_ldo_u21_step.cir with the reference ramped as the tree ramps it), and the bench
    sim/tps_u21.cir (startup.json tps typ) with them. The tree and the bench carry C309 as an element of the netlist."""
    u = SV["anchors"]["u21"]
    assert abs(u["model31_ramp_ms"]["typ"] - u["tree_ramp_ms"]["typ"]) <= u["sheet_fig20_err_ms"]
    assert u["tree_minus_model31_ms"] == pytest.approx(abs(u["model31_ramp_ms"]["typ"] - u["tree_ramp_ms"]["typ"]), abs=1e-9)
    st = json.loads((SEQ / "sim" / "startup.json").read_text())["tps"]["typ"]
    assert abs(st["ramp_10_90_ms"] - u["model31_ramp_ms"]["typ"]) <= u["sheet_fig20_err_ms"]
    cir = (SEQ / "sim" / "tps_u21.cir").read_text().splitlines()
    assert any(ln.split()[:3] == ["C309", "out", "fb"] for ln in cir)
    assert any(ln.split()[:3] == ["R306", "out", "fb"] for ln in cir)


# ================================================================================ the 2026-12-13 audit of the evidence cards (A1 to A7)
def _cov_rows():
    import yaml
    return {r["id"]: r for r in yaml.safe_load((SEQ / "coverage.yaml").read_text())["rows"]}


def _runs():
    return json.loads((SEQ / "sim" / "survey_runs.json").read_text())["cases"]


def test_a1_order_table_is_the_2rx_survey_not_the_1rx_sequence_csv():
    """A1: the order card reads sim/survey.json#orders (the 2-RX, from the survey runs), not sequence.csv (the 1-RX order map
    with the AD9237 and R993, kept only as the record of analysis/15). The FPGA rules are DS181 p.8's order, worked here from
    the stored 90 % times and falls; the pin rules are the survey rows' own numbers, so their verdicts follow the rows."""
    import yaml
    cards = yaml.safe_load((SEQ / "cards.yaml").read_text())
    text = (SEQ / "cards.yaml").read_text()
    assert "sequence.csv" not in text and "fixes.csv" not in text and "sequence.py" not in text
    card = next(c for c in cards["cards"] if c["id"] == "order_requirements")
    assert card["visual"]["data"] == "sim/survey.json#orders"
    fresh = yaml.safe_load((SEQ / "freshness.yaml").read_text())
    assert "sequence.csv" not in fresh["data"] and "fixes.csv" not in fresh["data"]
    orders = {o["id"]: o for o in SV["orders"]}
    assert not any("AD9237" in o["requirement"] or "R993" in o["enforced_by"] for o in orders.values())
    cases = [m for m in _runs().values() if not m.get("u21_body") and m["temp_case"] != "local_worst"]
    up = [m["rails"]["1V8"]["t90_nom_ms"] - m["rails"]["1V0"]["t90_nom_ms"] for m in cases if not m["wall"]]
    assert orders["on_1v0_1v8"]["margin_worst"] == pytest.approx(min(up), abs=1e-9) and min(up) > 0
    dn = [m["rails"]["1V0"]["fall_10_ms"] - m["rails"]["1V8"]["fall_10_ms"] for m in cases]
    assert orders["off_1v8_1v0"]["margin_worst"] == pytest.approx(min(dn), abs=1e-9)
    assert orders["off_1v8_1v0"]["n_wrong"] == sum(1 for x in dn if x < 0)
    for o in orders.values():                          # every rule has a margin and a verdict of the margin's sign
        assert o["margin_worst"] is not None and o["verdict"]
        if o["direction"] == "pins":
            assert (o["margin_worst"] >= 0) == (o["verdict"] == "inside"), o["id"]
            assert o["row"] in _cov_rows()
    assert orders["ltc_ovdd"]["margin_worst"] == pytest.approx(0.3 - ROWS["d3v3d_over_3v0"]["worst"], abs=1e-12)
    assert orders["adf_io"]["margin_worst"] == pytest.approx(0.3 - ROWS["d3v3d_over_3v3a_down"]["worst"], abs=1e-12)


def test_a2_u51_hand_value_is_the_record_and_the_tree_is_truncated():
    """A2: the tree's 1V8 at the removal (150 ms) is still rising (U23 starts after U50's delay; tau = R45 C97, 25 ms), so its
    value there is a truncated transient. Its extrapolated asymptote is the hand value (VADJ (1 + R45/R46) + IADJ R45, the
    number of record) less the model's reference scale (the enable switch, 1 ohm into 1 kohm: VREF x 1000 / 1001) and loop
    error (the 1V8 load over gm 1000 A/V, times the divider gain), worked here."""
    r = ROWS["u51_release"]
    t = r["tree"]
    assert t["case"] == ROWS["final_1v8"]["worst_case"] and t["v_at_removal"] == ROWS["final_1v8"]["worst"]
    assert t["slope_end_mv_per_ms"] > 0.1 and ROWS["final_1v8"]["truncated"]
    assert t["v_at_removal"] < r["lim"] < r["worst"]               # the truncated value would read as a failure; the record passes
    dt = 117.6 - 25.0
    r1 = 49.9e3 * 0.99 * (1 - 100e-6 * dt)
    r2 = 18.7e3 * 1.01 * (1 + 100e-6 * dt)
    ref = 0.5 * 0.98 * (1 + r1 / r2)
    hand = ref - 100e-9 * r1
    assert r["worst"] == pytest.approx(hand, abs=2e-4)
    load = json.loads((SEQ / "sim" / "survey_runs.json").read_text())["loads_a"]["1V8"]
    model = -(ref / 1001.0) - load / 1000.0 * (1 + r1 / r2)
    assert t["asymptote_minus_hand_mv"] * 1e-3 == pytest.approx(model, abs=2e-4)
    # the IADJ statement: the headline already takes 100 nA lowering 1V8; IADJ = 0 is the larger margin
    facts = json.loads((SEQ / "sim" / "facts.json").read_text())
    assert facts["u51_iadj_shift_mv"]["value"] == pytest.approx(r["margin_no_iadj_mv"] - r["margin_mv"], abs=1e-9)
    assert facts["u51_iadj_shift_mv"]["value"] == pytest.approx(100e-9 * r1 * 1e3, rel=0.01)
    text = (SEQ / "cards.yaml").read_text()
    assert "(it is already in the headline)" not in text and "u51_margin_local_typ_no_iadj_mv" in text
    reg = (ROOT / "analysis" / "30_requirements" / "findings_register.yaml").read_text()
    assert "%.3f V" % t["v_at_removal"] in reg and "%.3f V" % t["v_asymptote"] in reg


def test_a3_u50_release_level_and_lowest_1v0_by_hand():
    """A3: U50 (TPS3808G09) releases at most at VIT x (1 + 1.5 %) x (1 + VHYS max 2.5 %) (ti-tps3808 p.3, p.6), not x 1.015
    twice; the limit is timing.py's, not typed. The lowest 1V0 is analysis 31's U17 set point at its lowest (VFB and the
    divider varied), not the tree's 1.000 V, where U17 sits at its nominal set point in every run."""
    r = ROWS["u50_release"]
    assert r["lim"] == pytest.approx(0.84 * 1.015 * 1.025, abs=1e-9)
    row = _cov_rows()["u50_release"]
    assert row["limit"].get("data") == "sim/survey.json#rows.u50_release.lim" and "value" not in row["limit"]
    b = json.loads((ROOT / "analysis" / "31_power" / "sim" / "bucks.json").read_text())
    assert r["worst"] == b["rails"]["1V0"]["by_case"]["local_typ"]["vout_min_v"]
    vfb = b["lmr"]["vfb"]
    assert vfb["min"] == pytest.approx(0.6 * 0.985, abs=1e-9)
    assert r["worst"] < 1.008 * vfb["min"] / vfb["typ"] < r["tree_final_v"]       # below the VFB end alone: the divider too
    assert r["worst"] > r["lim"]


def test_a4_every_corner_comes_from_the_data():
    """A4: a row's corner is the words of its worst case's tag (survey.corner_words), read from sim/survey.json; the rows
    that keep typed words are the datasheet rows, the Figure 20 agreement, and rows with no worst."""
    import subprocess
    import sys
    # survey.py's words in a fresh interpreter: other tests import other folders' limits.py and survey.py under the same names
    def corner_words(tag):
        return subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, %r); import survey; print(survey.corner_words(%r))"
                               % (str(SEQ), tag)], capture_output=True, text=True, check=True).stdout.strip()
    typed, seen = set(), {}
    for rid, r in _cov_rows().items():
        res = r.get("result") or {}
        c = res.get("corner")
        if res.get("worst") is None:
            continue
        if not isinstance(c, dict):
            typed.add(rid)
            continue
        key = c["data"].split("#", 1)[1].rsplit(".", 1)[0]
        node = SV
        for k in key.split("."):
            node = node[k] if k in node else node[k.replace("_corner", "")]
        if isinstance(node, dict) and node.get("worst_case") and not node.get("corner", "").startswith("every case"):
            tag = node["worst_case"]
            if tag not in seen:
                seen[tag] = corner_words(tag)
            assert seen[tag] in node.get("corner", ""), rid
    assert typed == {"u21_softstart", "u29_enbl", "i_mix_enbl"}, typed
    assert "U18 slow" in ROWS["over_12v"]["corner"] and "U18 fast" not in ROWS["over_12v"]["corner"]
    assert "regulators slow" in ROWS["d5v_over_10v_up"]["corner"]


def test_a5_usb_parts_is_the_usb_back_power_current():
    """A5: row usb_parts reads the USB back-power current (VBUS 5.25 V through R82 4.7k into 3V3D at 0 V), not an LTC2292
    figure."""
    row = _cov_rows()["usb_parts"]
    assert row["result"]["worst"]["data"] == "sim/survey.json#rows.usb_backpower.worst" and row["unit"] == "mA"
    facts = json.loads((SEQ / "sim" / "facts.json").read_text())
    assert ROWS["usb_backpower"]["worst"] == facts["usb_i_ma"]["value"] == pytest.approx(5.25 / 4.7e3 * 1e3, rel=1e-6)


def test_a6_case_sets_are_labelled():
    """A6: powerup.py, options.py and port.py take the dividers at the local-worst temperature (startup.HEADLINE_CASE); the
    survey rows are judged on the local typical board. Each run's data says so, and the hand values exist on both boards."""
    inp = json.loads((SEQ / "sim" / "startup_inputs.json").read_text())
    opt = json.loads((SEQ / "sim" / "options.json").read_text())
    facts = json.loads((SEQ / "sim" / "facts.json").read_text())
    assert opt["case_set"] == inp["headline_case"] == "local_worst"
    for k in ("opt_c97_ramp_1v8_hi_ms", "ramp_1v8_none_hi_ms", "margin_ramp_1v8_none_ms", "hand_base_u23_t90_slow_ms"):
        assert "local_worst" in facts[k]["source"], k
    assert facts["hand_base_u23_t90_slow_ms"]["value"] == pytest.approx(facts["u23_t90_local_worst_slow_ms"]["value"], abs=1e-9)
    assert facts["hand_base_u23_t90_slow_local_typ_ms"]["value"] == pytest.approx(facts["u23_t90_local_typ_slow_ms"]["value"],
                                                                                  abs=1e-9)
    # the C97 option by hand on the row's board, inside 50 ms, and the simulated range bounds it
    assert facts["hand_c97_u23_t90_slow_local_typ_ms"]["value"] < facts["hand_c97_u23_t90_slow_ms"]["value"] < 50.0
    reg = (ROOT / "analysis" / "30_requirements" / "findings_register.yaml").read_text()
    assert "local-worst temperature" in reg.split("  - id: P4")[0].split("  - id: P3")[1]


def test_a7_stored_traces_are_the_rows_worst_cases_and_resolve_the_feature():
    """A7: for every survey key a row reads, the trace of its worst case (and typical), with the measured values beside the
    samples; the samples pass through each measured point, and the 0.143 ms 3V3D ramp is sampled by the simulator's own
    points. DS181 Table 7 reads 'from GND to 90 % of VCCAUX' (the nominal supply), as survey.py does: the card says so."""
    import numpy as np
    T = json.loads((SEQ / "sim" / "survey_traces.json").read_text())
    for rid, key in T["rows"].items():
        base, sub = T["traces"][key]["survey_key"], ("fast" if T["traces"][key]["column"].startswith("fast.") else None)
        row = ROWS[base][sub] if sub else ROWS[base]
        tr = T["traces"][key]["cases"]
        assert tr["worst"]["case"] == row["worst_case"], rid
    for key in ("t7_1v8", "t7_3v3d_fast"):
        base, sub = T["traces"][key]["survey_key"], ("fast" if T["traces"][key]["column"].startswith("fast.") else None)
        row = ROWS[base][sub] if sub else ROWS[base]
        c = T["traces"][key]["cases"]["worst"]
        m = c["measured"]
        assert m["ramp_01_90_nom_ms"] == pytest.approx(row["worst"], abs=1e-9)
        t, v = np.array(c["t_ms"]), np.array(c[c["nodes"][0]])
        assert np.interp(m["t90_nom_ms"], t, v) == pytest.approx(0.9 * m["nominal_v"], abs=1e-4)
        assert np.interp(m["t01_ms"], t, v) == pytest.approx(0.01 * m["nominal_v"], abs=5e-4)   # 0.5 mV: float32 samples
    c = T["traces"]["t7_3v3d_fast"]["cases"]["worst"]
    t = np.array(c["t_ms"])
    assert c["sampling"].startswith("simulator points") and ((t >= c["measured"]["t01_ms"]) & (t <= c["measured"]["t90_nom_ms"])).sum() >= 5
    c = T["traces"]["d3v3d_over_3v3a_down"]["cases"]["worst"]
    d = np.array(c[c["nodes"][0]]) - np.array(c[c["nodes"][1]])
    assert d.max() == pytest.approx(c["measured"]["max_v"], abs=1e-4) == pytest.approx(ROWS["d3v3d_over_3v3a_down"]["worst"], abs=1e-4)
    assert c["case"] == "typ_if0_nosink"
    assert "of its own final value" not in (SEQ / "cards.yaml").read_text()
