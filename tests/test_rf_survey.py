"""The RF-chain survey (analysis/33_rf_chain, ana-03 audit 2026-12-12): its headline rows again from netlist values and
datasheet constants written here (never by calling the models), the LTspice runs against the hand solution, the one corner
table against the code, and the committed results current.

    ./run uv run pytest tests/test_rf_survey.py -q
"""
from __future__ import annotations

import csv
import json
import math
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
A = ROOT / "analysis" / "33_rf_chain"
SIM = A / "sim"
sys.path.insert(0, str(ROOT / "tools"))


def J(name):
    return json.loads((SIM / name).read_text())


CORNERS = yaml.safe_load((A / "data" / "corners.yaml").read_text())["factors"]


# ---------------------------------------------------------------------------------------------- the corner table
def test_every_factor_the_models_vary_is_a_row_of_the_corner_table():
    for script in ("survey_cascade.py", "bias_dc.py"):
        names = set(re.findall(r'\bK\("([a-z0-9_]+)"', (A / script).read_text()))
        assert names, script
        assert names <= set(CORNERS), f"{script}: factors not in data/corners.yaml: {sorted(names - set(CORNERS))}"
    used = set(J("survey_cascade.json")["factors_used"]) | set(J("bias_dc.json")["factors_used"])
    cov = (A / "coverage.yaml").read_text()
    for k, row in CORNERS.items():
        assert row["kind"] in ("factor", "placeholder", "inherited"), k
        assert row["lo"] <= row["typ"] <= row["hi"], k
        assert row.get("source"), k
        # a row no survey model uses is a placeholder the coverage file or the target set carries
        assert k in used or f"factors.{k}" in cov or "analysis/targets/default.yaml" in row["source"], \
            f"corner row {k} is used by no model"


def test_every_placeholder_of_the_target_set_is_a_row_with_its_range():
    t = yaml.safe_load((ROOT / "analysis" / "targets" / "default.yaml").read_text())["performance"]
    for k in ("tx_rx_isolation_db", "antenna_gain_dbi", "max_range_m"):
        assert CORNERS[k]["kind"] == "placeholder"
        assert CORNERS[k]["typ"] == t[k]["value"], k
        assert CORNERS[k]["lo"] < CORNERS[k]["hi"], k


# ---------------------------------------------------------------------------------------------- bias networks by hand
def netlist_values():
    import coverage
    nl = coverage.read_netlist("kicad")
    return {r: v["value"] for r, v in nl.comps.items()}


def test_bias_resistors_are_the_netlist_values():
    v = netlist_values()
    assert v["R302"] == "27" and v["R22"] == "100" and v["R23"] == "100" and v["R49"] == "2k"
    assert all(v[r] == "49.9" for r in ("R51", "R52", "R53", "R54"))
    assert v["R300"].lower() == "1k" and v["R301"].lower() == "1k" and v["R50"] == "DNP"


def test_pa_first_stage_pin_by_hand():
    # /5V 5.0 V typical; FB4 0.042 ohm (BLM18KG221SN1D SPICE model R4); 520 mA total (QPA9501 p2 Icc at 22 dBm), of which an
    # assumed 20 mA flows through R302 27 ohm to VCC1
    v = 5.0 - 0.042 * 0.520 - 27 * 0.020
    assert J("bias_dc.json")["pins"]["u14_vcc1"]["typ_v"] == pytest.approx(v, abs=1e-4)
    # worst: 4.70 V (analysis 31), 0.050 ohm max, 650 mA, 40 mA in the first stage
    w = 4.70 - 0.050 * 0.650 - 27 * 0.040
    assert J("bias_dc.json")["pins"]["u14_vcc1"]["worst_v"] == pytest.approx(w, abs=1e-4)


def test_lna_enable_pin_by_hand():
    # 2.94 V rail low, BLM18PG181SN1D 0.09 ohm max carrying the drain 15 mA max and the enable current 3.0 mA max (SKY65404
    # p3), the enable current through R22 100 ohm: 2.64 V against the 2.5 V high-state minimum
    w = 2.94 - 0.09 * (0.015 + 0.003) - 100 * 0.003
    assert J("bias_dc.json")["pins"]["u11_ven"]["worst_v"] == pytest.approx(w, abs=1e-4)
    assert w - 2.5 < 0.1 * 2.5          # inside 10 % of the limit: the survey flags it


def test_gain_block_output_pin_and_mixer_outputs_by_hand():
    # TRF37A73 55.6 mA (p7 Fig. 9 at 3.45 V, taken as the highest) through FB5 0.09 ohm and L1 0.081 ohm max (LQW15AN9N9J80D)
    # ... the worst corner uses the higher 0.10 ohm of the two inductor types
    w = 2.94 - (0.09 + 0.10) * 0.0556
    assert J("bias_dc.json")["pins"]["u9_rfout"]["worst_v"] == pytest.approx(w, abs=1e-4)
    # mixer output leg: 45 mA (ADL5802 p26) through R51 49.9 ohm in parallel with the 100 ohm load inside (p24)
    b = J("bias_dc.json")
    v5f = b["typ"]["nodes"]["mix_5vf"]
    assert b["pins"]["if1p"]["typ_v"] == pytest.approx(v5f - 0.045 * (49.9 * 100 / 149.9), abs=1e-4)


def test_ltspice_netlist_and_schematic_agree_with_the_hand_solution():
    op, hand = J("bias_dc_op.json"), J("bias_dc.json")
    assert op["from_asc"] is not None, "the schematic was not run"
    for run in ("from_cir", "from_asc"):
        for k, case in (("k0", "typ"), ("k1", "worst")):
            got = op[run][k]
            assert len(got) >= 12
            for node, v in got.items():
                assert v == pytest.approx(hand[case]["nodes"][node], abs=1e-3), (run, k, node)


def test_schematic_is_drawn_with_wires_and_board_refdes():
    asc = (SIM / "bias_dc.asc").read_text()
    assert asc.count("WIRE ") >= 30
    for ref in ("RFB3", "R302", "C304", "R303", "RL1", "R22", "R49", "R51", "D5", "R300", "C162"):
        assert f"SYMATTR InstName {ref}\n" in asc, ref


# ---------------------------------------------------------------------------------------------- the cascade by hand
def route_loss(net):
    rows = [r for r in csv.DictReader(open(ROOT / "analysis" / "18_impedance" / "data" / "impedance_2rx.csv"))
            if r["board"] == "2rx" and r["net"] == net]
    return sum(float(r["loss_jlc_db"] or 0) for r in rows)


def test_tx_typical_on_the_table_gain_against_a_matched_db_chain():
    f = 5.8e9
    w = 2 * math.pi * f
    # star of three 16.9 ohm resistors (netlist) with 0.3 nH each, 50 ohm ports: S21 = 2 V2 / Vs
    z = 16.9 + 1j * w * 0.3e-9
    zp = (z + 50) / 2
    s21_star = 20 * math.log10(abs(2 * (zp / (50 + z + zp)) * 50 / (z + 50)))
    # C300 10 pF with the stand-in 0.421 nH and 1.116 ohm (passives.json): a series element between 50 ohm
    zc = 1.116 + 1j * (w * 0.421e-9 - 1 / (w * 10e-12))
    s21_c300 = 20 * math.log10(abs(100 / (100 + zc)))
    routes = sum(route_loss(n) for n in ("Net-(U10-RFOUT)", "Net-(U12-RF-IN)", "Net-(U12-RF-OUT)", "Net-(U14-RFIN)",
                                          "Net-(U14-RFOUT)", "Net-(U15-Pad1)"))
    rec = J("coupler_lines.json")["record_5p8"]
    z1_through = rec["through_loss_lossless_db"] + 0.0274 * 8.57   # openEMS of record (35 um copper) and analysis 18's line loss
    chain = 2.0 + s21_star - 2.98 + s21_c300 + 32.0 - z1_through - routes   # VCO typ, YAT-3A+ typ, QPA9501 table typ
    got = J("survey_cascade.json")["summary"]["tx_table_gain_typ_5p8_dbm"]
    # the mismatch the matched chain leaves out, bounded at the two PA ports: QPA9501 S22 0.368 and S11 0.276 (its S2P at
    # 5.8 GHz) against the load it sees (Z1's openEMS return loss and the output routes', the reflections added in magnitude)
    # and the YAT-3A+'s VSWR 1.2 (|G| 0.091) ahead of it
    r_out = 10 ** (-27.16 / 20) + sum(10 ** (-J("survey_cascade.json")["routes_5p8"][n]["rl_db"] / 20)
                                      for n in ("Net-(U14-RFOUT)", "Net-(U15-Pad1)"))
    tol = 20 * math.log10(1 + 0.368 * r_out) + 20 * math.log10(1 + 0.276 * 0.091) + 0.1   # 0.1: the star and C300 ports
    assert got == pytest.approx(chain, abs=tol), "the network differs from the matched chain by more than its mismatch"


def test_tx_typical_short_of_the_requirement_on_the_pa_s2p():
    s = J("survey_cascade.json")["summary"]
    # the S2P's 30.94 dB against the table's 32 dB: the typical moves by their difference
    assert s["tx_table_gain_typ_5p8_dbm"] - s["tx_typ_5p8_dbm"] == pytest.approx(32.0 - 30.94, abs=1e-3)
    assert s["tx_typ_5p8_dbm"] < 24.4


def test_lo_swing_with_an_open_tx_port_is_at_least_the_directivity_bound():
    # an open port returns the through wave; it reaches the coupled port at the isolation, so the LO moves by at least
    # 20 log10(1 +- 10^(-D/20)) with D the directivity (the 2D model's 3.5 to 4.0 dB)
    s = J("survey_cascade.json")["summary"]
    d = 4.0
    r = 10 ** (-d / 20) * 10 ** (-2 * 0.3 / 20)        # less the through loss twice
    assert s["lo_open_max_delta_db"] >= 20 * math.log10(1 + r) - 0.5
    assert s["lo_open_min_delta_db"] <= 20 * math.log10(1 - r) + 0.5


# ---------------------------------------------------------------------------------------------- Z1 second method
def test_single_strip_against_hammerstad():
    # 0.17 mm on 0.0994 mm, Er 4.1, zero thickness: Hammerstad and Jensen's closed form
    u, er = 0.17 / 0.0994, 4.1
    ee = (er + 1) / 2 + (er - 1) / 2 / math.sqrt(1 + 12 / u)
    z = 120 * math.pi / (math.sqrt(ee) * (u + 1.393 + 0.667 * math.log(u + 1.444)))
    m = J("coupler_lines.json")["anchor_single_line"]["model"]["thin"]
    assert m["er_eff"] == pytest.approx(ee, rel=0.03)
    assert m["z_ohm"] == pytest.approx(z, rel=0.04)


def test_coupling_against_the_even_odd_quarter_wave_formula_and_openems():
    c = J("coupler_lines.json")
    v = c["variants"]["thin_nopour"]
    k = (v["z0e_ohm"] - v["z0o_ohm"]) / (v["z0e_ohm"] + v["z0o_ohm"])
    # 8.17 mm against a quarter wave at 5.8 GHz with the mean permittivity: close to a quarter wave, so the coupling is near
    # its peak, -20 log10(k sin(theta)) with theta the mean electrical length
    theta = 2 * math.pi * 5.8e9 * math.sqrt((v["ere"] + v["ero"]) / 2) * 8.17e-3 / 299792458.0
    k_eff = k * math.sin(theta) / math.sqrt(1 - k * k * math.cos(theta) ** 2)
    assert v["sweep"]["5.80"]["coupling_db"] == pytest.approx(-20 * math.log10(k_eff), abs=0.6)
    ems = json.loads((A / "data" / "coupler_sim.json").read_text())["cases"]["bare"]
    i = ems["f_hz"].index(5.8e9)
    assert v["sweep"]["5.80"]["coupling_db"] == pytest.approx(-ems["db"]["s31"][i], abs=0.5)


# ---------------------------------------------------------------------------------------------- committed results current
@pytest.mark.parametrize("script", ["bias_dc.py", "survey_cascade.py", "coupler_lines.py"])
def test_committed_results_are_current(script):
    r = subprocess.run([sys.executable, str(A / script), "--check"], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stdout + r.stderr


def test_coverage_check_passes():
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "coverage.py"), str(A), "--check"], capture_output=True, text=True,
                       cwd=ROOT)
    assert r.returncode == 0, r.stdout + r.stderr
