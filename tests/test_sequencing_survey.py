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
