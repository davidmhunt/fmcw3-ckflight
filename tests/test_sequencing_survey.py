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
    assert t90 > 50.0, "the slow corner is over Table 7's 50 ms"
    assert ROWS["t7_1v8"]["local_typ"] == pytest.approx(t90, rel=0.05)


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


def test_u21_tree_ramp_against_figure_20():
    """TPS7A49 Figure 20 (p10, 10 nF): exponential with tau about 2.9 ms, so 10 to 90 % is tau ln 9 = 6.4 ms; the tree ramps
    linearly over equation 1's 1.4 ms/nF x 10 nF = 14 ms, 0.8 x 14 = 11.2 ms. The survey reports the gap (row u21_softstart)."""
    u = SV["anchors"]["u21"]
    assert u["sheet_fig20_ramp_10_90_ms"] == pytest.approx(2.9 * math.log(9.0), rel=1e-6)
    assert u["tree_ramp_ms"]["typ"] == pytest.approx(0.8 * 1.4 * 10.0, rel=0.01)


def test_corner_table_holds_every_factor_of_the_runs():
    """The corner table names every factor the survey's runs vary (survey.jobs) and every placeholder."""
    keys = {c["key"] for c in SV["corners"]}
    assert {"tss", "uvlo", "vadj", "iadj", "rdiv", "cbyp", "capk", "temp", "sup", "von", "ton", "u39", "tssk", "ld_t90", "tr12",
            "adapter", "loads", "drv"} <= keys
    temps = {m["temp_case"] for m in json.loads((SEQ / "sim" / "survey_runs.json").read_text())["cases"].values()}
    assert temps == {"typ", "ambient", "local_typ", "local_worst"}
