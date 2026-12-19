"""Co-located physics, netlist, datasheet, handover, and card tests for `analysis/power/`.

Rules enforced:
- Never mutates tracked files (Rule 11).
- By-hand physics checks compute formulas independently from first principles rather than
  calling the model's own helper functions (Appendix B).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import yaml

HERE = Path(__file__).resolve().parent
DOM = HERE.parent
ROOT = DOM.parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import analyze as AN  # noqa: E402
import coverage as COV  # noqa: E402
import handover as HO  # noqa: E402
from analysis._shared import netlist as NL  # noqa: E402
from analysis._shared.parts import ALL_TABLES  # noqa: E402
from analysis.power import survey, views  # noqa: E402
from analysis.power.models import bucks, input_rail, ldos, spice_tree, supply_pins  # noqa: E402


def _survey() -> dict:
    return json.loads((DOM / "sim" / "survey.json").read_text())


def test_pure_models_are_independently_callable():
    """Verify each pure model under models/ runs standalone without touching disk."""
    nl = NL.read()
    r12 = input_rail.evaluate(nl, vin_nom_v=12.0, vin_min_v=11.4, vin_max_v=12.6, i12_max_a=1.119)
    assert r12["rail"] == "12V" and abs(r12["fb11_drop_max_v"] - 1.119 * 0.020) < 1e-6
    b_rails = bucks.evaluate(nl, vin_max_v=12.6, amb_min_c=0.0, amb_max_c=70.0)
    assert set(b_rails) == {"1V0", "3V8", "5V6"}
    rails = {"12V": r12, **b_rails}
    l_rails, hr = ldos.evaluate(nl, rails, amb_min_c=0.0, amb_max_c=70.0)
    assert len(l_rails) == 7 and len(hr) == 7
    rails.update(l_rails)
    pins = supply_pins.evaluate(nl, rails, amb_min_c=0.0)
    assert len(pins) == 39
    tbls = views.build_tables(rails, hr, pins)
    assert len(tbls["rails"]) == 11 and len(tbls["headroom"]) == 7


def test_shared_datasheet_constants_match_manifest():
    manifest = yaml.safe_load((ROOT / "datasheets" / "manifest.yaml").read_text())
    entries = manifest["entries"]
    ids = {e["id"] for e in entries}
    for fam, tbl in ALL_TABLES.items():
        assert tbl.problems(ids) == [], f"{fam}: {tbl.problems(ids)}"
        pdf_errs = tbl.verify_pdf_tables(entries)
        assert pdf_errs == [], f"{fam} PDF table-text mismatches:\n" + "\n".join(pdf_errs)


def test_live_netlist_dividers_match_survey_data():
    nl = NL.read()
    sv = _survey()
    expected = {
        "1V0": ("R32", "R33"),
        "3V8": ("R34", "R35"),
        "5V6": ("R36", "R37"),
        "10V": ("R306", "R307"),
        "5V": ("R43", "R44"),
        "1V8": ("R45", "R46"),
        "3V3A": ("R47", "R48"),
    }
    for rail, (rt, rb) in expected.items():
        div = sv["rails"][rail]["divider"]
        assert div["r_top"] == rt and div["r_bot"] == rb
        assert div["r_top_ohm"] == nl.r(rt)
        assert div["r_bot_ohm"] == nl.r(rb)


def test_independent_hand_calc_u22_5v_and_headroom():
    """Independent first-principles check of U22 (5V) set point, U29 pin drop, and P10 headroom."""
    sv = _survey()
    # U22 LD39200DPUR: Vadj = 0.5 V +-2%, R43 = 18k, R44 = 2k, +-1%, +-100 ppm/C, T clamped 155 C (dT = 130 C)
    dt = 155.0 - 25.0
    tcr = 100e-6 * dt  # 0.013
    r_hi = 1.01 * (1.0 + tcr)
    r_lo = 0.99 * (1.0 - tcr)
    v5_typ = 0.5 * (1.0 + 18e3 / 2e3)
    v5_max = 0.5 * 1.02 * (1.0 + (18e3 * r_hi) / (2e3 * r_lo)) + 100e-9 * (18e3 * r_hi)
    v5_min = 0.5 * 0.98 * (1.0 + (18e3 * r_lo) / (2e3 * r_hi)) - 100e-9 * (18e3 * r_lo)

    c5 = sv["rails"]["5V"]["cases"]["rated_bound"]
    assert abs(c5["nom"] - v5_typ) < 1e-4
    assert abs(c5["max"] - v5_max) < 1e-4
    assert abs(c5["min"] - v5_min) < 1e-4

    # U29 behind FB13 (BLM18PG181SN1D post-test max 0.18 ohm * 0.300 A = 54.0 mV)
    u29 = sv["pins"]["pin_5v_u29_vpos"]
    assert abs(u29["pin_min_v"] - (v5_min - 0.18 * 0.300)) < 1e-4
    assert u29["status"] == "Gap" and u29["finding"] == "P14"

    # U19 (5V6): Vfb = 0.591 V min, R36 = 100k, R37 = 12k, clamped 155 C, IFB = -50 nA
    v56_min = 0.591 * (1.0 + (100e3 * r_lo) / (12e3 * r_hi)) - 50e-9 * (100e3 * r_lo)
    c56 = sv["rails"]["5V6"]["cases"]["rated_bound"]
    assert abs(c56["min"] - v56_min) < 1e-4

    # U22 headroom must be negative by ~279 mV (Vin_min - half_ripple - V5_max - 0.250 V)
    u22_hr = sv["headroom"]["U22"]
    hand_margin = (v56_min - sv["rails"]["5V6"]["ripple_pp_v"] / 2.0) - (v5_max + 0.250)
    assert abs(u22_hr["margin"] - hand_margin) < 2e-4
    assert u22_hr["margin"] < -0.25 and u22_hr["status"] == "Gap"


def test_independent_hand_calc_u11_ven_includes_r22_drop():
    """Verify ground-up catch: 100 ohm R22/R23 series drop at 3.0 mA enable current is included."""
    sv = _survey()
    # 3V0 min = 3.0 * 0.98 = 2.940 V; FB6 drop = 0.018 A * 0.18 ohm = 3.24 mV;
    # R22 max at 155 C = 100 * 1.01 * 1.013 = 102.313 ohm -> 3.0 mA * 102.313 = 306.94 mV
    expected_min = 2.940 - (0.018 * 0.18) - (0.003 * 100.0 * 1.01 * 1.013)
    u11_ven = sv["pins"]["pin_3v0_u11_ven"]
    assert abs(u11_ven["pin_min_v"] - expected_min) < 1e-3
    assert u11_ven["status"] == "Meets"  # 2.630 V vs 2.50 V min (+130 mV, 13.0%)


def test_independent_hand_calc_u30_vcco_3v3_hr_bank_floor():
    """Verify PDF-verified DS181 Table 2 Note 5 floor (3.135 V) is used for 3.3 V HR banks."""
    sv = _survey()
    vcco = sv["pins"]["pin_3v3d_u30_vcco"]
    assert vcco["rec_min_v"] == 3.135
    assert vcco["rec_max_v"] == 3.465
    # 3V3D = 3.234..3.366 V -> margin = min(3.234 - 3.135, 3.465 - 3.366) = 99 mV (30.0%)
    assert abs(vcco["margin"] - 0.099) < 1e-4
    assert vcco["status"] == "Meets"


def test_handover_published_non_placeholder():
    # Structure of every hand-over; placeholders only for power's own file. Other domains may publish placeholder
    # rows until the end-of-breadth `--no-placeholders` pass (PLAN.md Step 4), e.g. clocks' planning chirp (brd-08).
    assert HO.validate_all() == []
    assert [e for e in HO.validate_all(no_placeholders=True) if "power.yaml" in e] == []
    doc = HO.load("power")
    assert doc["owner"] == "power"
    assert doc["placeholder"] is False  # Rule 5 Option A: no thermal.yaml dependency
    assert doc["consumes"] == []
    assert set(doc["quantities"]) >= {"rail_setpoints", "rail_voltage_at_pin", "ldo_headroom"}


def test_spice_power_tree_results_agree_with_analytical():
    """Verify committed Breadth SPICE cross-check agrees within 1 mV and flags P10 dropout rails."""
    sv = _survey()
    sp = sv["spice"]
    assert sp["max_in_reg_delta_mv"] < 1.0
    assert set(sp["dropout_clamped_rails"]) == {"5V", "3V3A", "3V3D"}
    assert len(sp["rails"]) == 11
    assert len(sp["pins"]) == 5
    assert (DOM / "sim" / "power_tree.cir").is_file()
    assert (DOM / "sim" / "power_tree.asc").is_file()


def test_spice_power_tree_topology_and_mpns_match_live_kicad():
    """Verify power_tree.{cir,asc} fitted MPNs, packages, and pin-net connectivity against live kicad/."""
    nl = NL.read()
    NL.assert_spice_topology(
        nl,
        parts={
            "U17": {"mpn": "LMR51420YFDDCR", "fp": "SOT23_6"},
            "U18": {"mpn": "LMR51420YFDDCR", "fp": "SOT23_6"},
            "U19": {"mpn": "LMR51420YFDDCR", "fp": "SOT23_6"},
            "U20": {"mpn": "LP5907MFX-3.0/NOPB", "fp": "SOT-23-5"},
            "U21": {"mpn": "TPS7A4901DGNR", "fp_contains": "HVSSOP-8"},
            "U22": {"mpn": "LD39200DPUR", "fp_contains": "DFN-8"},
            "U23": {"mpn": "LD39200DPUR", "fp_contains": "DFN-8"},
            "U24": {"mpn": "LD39200DPUR", "fp_contains": "DFN-8"},
            "U25": {"mpn": "LD39200PU33R", "fp_contains": "DFN-6"},
            "U39": {"mpn": "LP5907MFX-3.0/NOPB", "fp": "SOT-23-5"},
            "FB11": {"mpn": "MPZ2012S101AT000"},
            "FB13": {"mpn": "BLM18PG181SN1D"},
        },
        connections={
            "U17": {"3": "/power/12V", "4": "Net-(U17-FB)"},
            "U18": {"3": "/power/12V", "4": "Net-(U18-FB)"},
            "U19": {"3": "/power/12V", "4": "Net-(U19-FB)"},
            "U22": {"1": "/5V", "3": "Net-(U22-ADJ)", "6": "/power/5V6"},
            "U24": {"1": "/3V3A", "3": "Net-(U24-ADJ)", "6": "/3V8"},
            "U25": {"1": "/3V3D", "6": "/3V8"},
            "R43": {"/5V", "Net-(U22-ADJ)"},
            "R44": {"Net-(U22-ADJ)", "GND"},
            "FB13": {"/5V", "/mixer/5VF"},
        },
        cir_path=DOM / "sim" / "power_tree.cir",
    )


@pytest.mark.sim
def test_spice_power_tree_live_ngspice_run():
    """Live ngspice execution via shared analysis/_shared/sim/runner.py (runs under `pytest -m sim`)."""
    nl = NL.read()
    r12 = input_rail.evaluate(nl, vin_nom_v=12.0, vin_min_v=11.4, vin_max_v=12.6, i12_max_a=1.119)
    b_rails = bucks.evaluate(nl, vin_max_v=12.6, amb_min_c=0.0, amb_max_c=70.0)
    rails = {"12V": r12, **b_rails}
    l_rails, hr = ldos.evaluate(nl, rails, amb_min_c=0.0, amb_max_c=70.0)
    rails.update(l_rails)
    pins = supply_pins.evaluate(nl, rails, amb_min_c=0.0)
    res = spice_tree.evaluate(
        nl, rails, hr, pins,
        vin_nom_v=12.0, vin_min_v=11.4, vin_max_v=12.6, i12_max_a=1.119,
        amb_min_c=0.0, amb_max_c=70.0, write_files=False,
    )
    assert res["max_in_reg_delta_mv"] < 1.0
    assert set(res["dropout_clamped_rails"]) == {"5V", "3V3A", "3V3D"}


def test_coverage_and_rule9_clean():
    cov = COV.evaluate(DOM)
    assert cov.errors == [], cov.errors
    assert len(cov.missing) == 0
    # 58 rail, headroom and pin rows + input path + 7 feedback dividers + 16 load rows (PWR-02) + 9 dissipation rows (PWR-10)
    # + 12 buck rows (PWR-03: on-time, fold-back, ripple and inductor peak of U17, U18, U19)
    # + 6 loop rows (PWR-04: phase margin and start-up peak of U17-U19) + 10 load-step rows (PWR-06, one per regulated rail)
    # + 14 output-window rows (PWR-05: capacitance and ESR of U20-U25 and U39)
    # + 12 input rows (PWR-07: steady range, hot plug, plug-in current, reversed supply, input ripple; the buck switch short of P20)
    # + 22 rating rows (PWR-08: 13 capacitor-voltage groups, 4 bead and choke rows, 3 resistor groups plus R302 not evaluated, the LEDs)
    # + 16 fault rows (PWR-09: inductor peak and input current of each buck, source demand of each linear regulator, 3 bead rows)
    assert len(cov.rows) == 183
    assert AN.check_survey_rule9("power") == []


def test_survey_whatif_set_override(capsys):
    rc = survey.main(["--set", "R47=17.4k"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "3V3A" in out
    assert "U24" in out
    # R47=17.4k shifts 3V3A nominal from 3.320 V down to 3.136 V (U24 headroom -> +26 mV at 155 C rated_bound)
    assert "3.136" in out
    assert "+26mV" in out


# ---- PWR-02 / PWR-10: loads and dissipation (hand arithmetic, not the model's helpers) ----

def test_loads_hand_arithmetic():
    """LED, LDO input current and buck input current by hand against the published rows."""
    from analysis.power.models import loads

    sv = _survey()
    # LED D3 on the 12 V rail: (12.0 V - 2.1 V typical VF) / 1 kOhm = 9.9 mA
    assert abs(sv["rows"]["load_leds"]["typ"] - (12.0 - 2.1) / 1000.0 * 1000.0) < 0.01
    # LDO input current = output current + quiescent current (U22: 1 mA typical IQ at the 2 A row)
    u22 = next(r for r in sv["loads"]["reg_inputs"] if r["ref"] == "U22")
    assert abs(u22["typ_a"] - (u22["out_typ_a"] + 0.001)) < 1e-9
    # Buck input power = Vout*Iout + loss; the input current is that power over the 12.0 V input
    u18 = next(r for r in sv["loads"]["reg_inputs"] if r["ref"] == "U18")
    v3v8 = float(next(r for r in sv["tables"]["rails"] if r["rail"] == "3V8")["typ_v"])
    p_in = v3v8 * u18["out_typ_a"] + u18["loss_typ_w"]
    assert abs(u18["typ_a"] - p_in / 12.0) < 1e-4  # the table voltage is rounded to 1 mV
    # The same formula on a flat 80 % curve: P_in = Vout*I/0.8
    p, loss = loads.buck_input_power(3.3, 0.5, 3.3, [(0.01, 0.8), (2.0, 0.8)], derate=0.0)
    assert abs(p - 3.3 * 0.5 / 0.8) < 1e-9 and abs(loss - (3.3 * 0.5 / 0.8 - 3.3 * 0.5)) < 1e-9
    # The 12 V sum is the direct 12 V loads plus the three bucks and the 10 V LDO input
    r12 = sv["rows"]["load_12v"]
    ins = sum(r["typ_a"] for r in sv["loads"]["reg_inputs"] if r["rail_in"] == "12V")
    assert abs(r12["typ"] - (ins + 0.0099)) < 1e-3  # the only direct 12 V load is LED D3 (9.9 mA typical)
    assert r12["worst"] <= 3.0  # REQ-06 goal


def test_loads_every_load_is_accounted_and_constants_match_manifest():
    from analysis.power.models import loads

    nl = NL.read()
    sv = _survey()
    assert sv["rows"]["load_12v"]["floor_max_a"] <= sv["rows"]["load_12v"]["worst"]
    manifest = yaml.safe_load((ROOT / "datasheets" / "manifest.yaml").read_text())
    entries = manifest["entries"]
    ids = {e["id"] for e in entries}
    assert loads.TABLE.problems(ids) == [], loads.TABLE.problems(ids)
    errs = loads.TABLE.verify_pdf_tables(entries)
    assert errs == [], "\n".join(errs)
    assert sv["loads"]["assumptions"], "named assumptions must be published"
    assert loads.fpga_report()["Vccint"]["dynamic"] > 0.0
    assert nl is not None


# ---- PWR-03: the bucks U17-U19 (hand arithmetic from the netlist and the sheet numbers, not the model's helpers) ----

def test_buck_operating_points_hand_arithmetic():
    nl = NL.read()
    sv = _survey()
    # U17: R32 / R33 divider from the live netlist, Vfb 0.600 V typical (TI SLUSEF6C p5)
    rt, rb = nl.r("R32"), nl.r("R33")
    vo = 0.600 * (1.0 + rt / rb)
    # typical on-time at 12.0 V and 1.1 MHz: D / fsw
    assert abs(sv["rows"]["buck_ton_u17"]["typ"] - vo / 12.0 / 1.1e6 * 1e9) < 0.1
    # worst on-time: lowest set point of the rated-bound case, 12.6 V, 1.25 MHz (shortest period)
    vlo = sv["rails"]["1V0"]["cases"]["rated_bound"]["min"]
    assert abs(sv["rows"]["buck_ton_u17"]["worst"] - vlo / 12.6 / 1.25e6 * 1e9) < 0.1
    assert sv["rows"]["buck_ton_u17"]["worst"] < 70.0 <= sv["rows"]["buck_ton_u17"]["typ"]   # folds back at the corner, not typically
    # input above which the frequency folds back: Vout / (fsw tON_min), 70 ns typical
    assert abs(sv["rows"]["buck_fold_u17"]["typ"] - vo / (1.1e6 * 70e-9)) < 0.01
    assert abs(sv["rows"]["buck_fold_u17"]["worst"] - vlo / (1.25e6 * 70e-9)) < 0.01
    assert sv["rows"]["buck_fold_u17"]["worst"] < 12.6 < sv["rows"]["buck_fold_u17"]["typ"]
    # typical ripple of 5V6 (U19, L7 33 uH): Vout (1 - Vout / Vin) / (L fsw); share of the 2 A rating
    rt, rb = nl.r("R36"), nl.r("R37")
    vo = 0.600 * (1.0 + rt / rb)
    di = vo * (1.0 - vo / 12.0) / (33e-6 * 1.1e6)
    assert abs(sv["rows"]["buck_ripple_u19"]["typ"] - 100.0 * di / 2.0) < 0.01
    # peak: load + half the ripple. 5V6: the maximum load of the rail from the load sums (PWR-02)
    row = sv["rows"]["buck_peak_u19"]
    rrow = sv["rows"]["buck_ripple_u19"]
    imax = sv["loads"]["rails"]["5V6"]["max_a"]
    assert abs(row["worst"] - (imax + rrow["ripple_max_a"] / 2.0)) < 1e-3
    # the largest ripple: highest set point, 12.6 V, 0.95 MHz, 33 uH - 20 %
    vhi = sv["rails"]["5V6"]["cases"]["rated_bound"]["max"]
    assert abs(rrow["ripple_max_a"] - vhi * (1.0 - vhi / 12.6) / (0.8 * 33e-6 * 0.95e6)) < 1e-3
    assert row["worst"] < 3.53                      # saturation current of the APS0650M330A (sheet p6)
    assert abs(row["ilim_over_isat"] - 5.1 / 3.53) < 0.01    # the high-side current limit maximum is above saturation
    # ripple is under the sheet's 20 % on every buck, so P2 stays on the rows
    assert all(sv["rows"][f"buck_ripple_u{n}"]["status"] == "Below reference minimum" for n in (17, 18, 19))


def test_buck_constants_match_manifest():
    from analysis.power.models import bucks

    manifest = yaml.safe_load((ROOT / "datasheets" / "manifest.yaml").read_text())
    entries = manifest["entries"]
    ids = {e["id"] for e in entries}
    assert bucks.TABLE.problems(ids) == [], bucks.TABLE.problems(ids)
    errs = bucks.TABLE.verify_pdf_tables(entries)
    assert errs == [], "\n".join(errs)
