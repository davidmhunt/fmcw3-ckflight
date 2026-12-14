"""The RF-chain survey (analysis/33_rf_chain, ana-03 audit 2026-12-12): its headline rows again from netlist values and
datasheet constants written here (never by calling the models), the LTspice runs against the hand solution, the one corner
table against the code, and the committed results current.

    ./run uv run pytest tests/test_rf_survey.py -q
"""
from __future__ import annotations

import cmath
import csv
import json
import math
import re
import subprocess
import sys
import zipfile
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
    for script in ("survey_cascade.py", "bias_dc.py", "coupler_lines.py"):
        names = set(re.findall(r'\bKC?\("([a-z0-9_]+)"', (A / script).read_text()))
        assert names, script
        assert names <= set(CORNERS), f"{script}: factors not in data/corners.yaml: {sorted(names - set(CORNERS))}"
    used = (set(J("survey_cascade.json")["factors_used"]) | set(J("bias_dc.json")["factors_used"])
            | set(J("coupler_lines.json")["factors_used"]))
    cov = (A / "coverage.yaml").read_text()
    for k, row in CORNERS.items():
        assert row["kind"] in ("factor", "placeholder", "inherited"), k
        assert row["lo"] <= row["typ"] <= row["hi"], k
        assert row.get("source"), k
        # a row no survey model uses is a placeholder the coverage file or the target set carries
        assert k in used or f"factors.{k}" in cov or "analysis/targets/default.yaml" in row["source"], \
            f"corner row {k} is used by no model"


def test_temperature_curves_are_the_datasheet_readings():
    # the PA gain and VCO power curves of the corner table are txdata.py's readings less their 25 C value, and each row's
    # ends are the curve at the local clamp (85 C) and the cold ambient (0 C), whichever is lower or higher
    sys.path.insert(0, str(A))
    import txdata
    for row, src in (("pa_gain_temp_db", {t: v - txdata.PA_GAIN_T_DB[25] for t, v in txdata.PA_GAIN_T_DB.items()}),
                     ("vco_pout_temp_db", dict(txdata.VCO_P_T_DELTA_DB))):
        c = {float(t): float(v) for t, v in CORNERS[row]["curve_c"].items()}
        assert c == pytest.approx({float(t): v for t, v in src.items()}, abs=1e-9), row

        def at(t):
            xs = sorted(c)
            k = max(i for i, x in enumerate(xs[:-1]) if x <= t)
            a, b = xs[k], xs[k + 1]
            return c[a] + (c[b] - c[a]) * (t - a) / (b - a)
        ends = [at(0.0), c[25.0], at(85.0)]
        assert CORNERS[row]["lo"] == pytest.approx(min(ends), abs=1e-3), row
        assert CORNERS[row]["hi"] == pytest.approx(max(ends), abs=1e-3), row


def test_coupler_corner_row_is_the_record_with_its_spreads():
    rec = J("coupler_lines.json")["record_5p8"]
    z = CORNERS["z1_model"]
    assert z["typ"] == pytest.approx(rec["coupling_db"], abs=1e-3)
    assert z["lo"] == pytest.approx(rec["coupling_db"] - rec["uncertainty_db"]["mesh"], abs=1e-3)
    assert z["hi"] == pytest.approx(rec["coupling_db"] + rec["uncertainty_db"]["mesh"] + rec["uncertainty_db"]["pour_one_sided"], abs=1e-3)
    assert rec["uncertainty_db"]["mesh"] == CORNERS["z1_mesh_db"]["hi"]
    cpj = json.loads((A / "coupler.json").read_text())["uncertainty"]["mesh_spread_coupling_db_5p8"]
    assert abs(CORNERS["z1_mesh_db"]["hi"] - cpj) <= 0.05          # the openEMS mesh spread, rounded to 0.5 dB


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
# Each level is worked in this file from the datasheet constants and netlist values below, by circuit theory written here
# (ABCD matrices, a Thevenin source, the terminated-port formula), never by calling survey_cascade.py. A matched chain adds
# the 50 ohm S21 of each part; what it leaves out is the interaction of reflections, and each test bounds that from the
# reflections themselves: a pair of reflections |Ga| |Gb| = x (with the two-way transmission between them) moves the level
# by -20 log10|1 - Ga Gb|, between -20 log10(1 + x) and -20 log10(1 - x); an added path of relative size x moves it by
# 20 log10|1 + x e^jp|. The tolerance is sum(-20 log10(1 - x)) on either side, which holds both.
F58 = 5.8e9
W58 = 2 * math.pi * F58
Z0 = 50.0
IMP = ROOT / "analysis" / "18_impedance" / "data" / "impedance_2rx.csv"
DS = ROOT / "datasheets" / "files"
# datasheet constants (each with its sheet; the corner table's typical where the sheet gives one)
VCO_DBM, VCO_MIN_DBM, VCO_G = 2.0, -1.0, 0.501       # adi-hmc431lp4-datasheet p1: +2 typ, -1 min dBm; 6 dB return loss
YAT_DB, YAT_MAX_DB, YAT_G, YAT_G_MAX = 2.98, 3.5, 0.2 / 2.2, 0.7 / 2.7   # minicircuits-yat-3a p2: 2.98 / 3.5 dB, VSWR 1.20 / 1.7
PAT_DB, PAT_G = 6.0, 0.1 / 2.1                       # pat1220 p1/p4: 6.0 dB, VSWR 1.1 (the corner table's typical)
LNA_DB, LNA_G, LNA_S12_DB = 13.0, 10 ** (-10 / 20), 26.0   # skyworks-sky65404 p3 Table 4: 13 dB, S11 S22 -10 dB, S12 -26 dB
R_STAR, ESL, ESL_MAX = 16.9, 0.3e-9, 0.5e-9          # netlist R9, R11, R12 16.9 ohm; corner row split_esl_nh 0.3 / 0.5 nH
R17 = 49.9                                           # netlist R17
PA_T70_DB, VCO_T70_DB = 29.0 - 31.5, -0.4            # PA gain and VCO power at 85 C less 25 C (qpa9501 p5, hmc431 p2 graphs)
CPL_LEN_MM, LINE_DB_MM = 8.17, 0.0274                # Z1 coupled length; analysis 18's 0.17 mm F.Cu line loss


def standin():
    p = json.loads((A / "passives.json").read_text())["models"]["standin"]     # Murata-fitted 0402 C0G parasitics
    return p["esr_ohm"], p["esl_h"]


def ts(text, n):
    """A Touchstone file at 5.8 GHz: {(i, j): complex}, ports from 1; between the two points either side of 5.8 GHz the
    magnitude and the phase are each interpolated linearly."""
    unit, fmt, nums = 1.0, "MA", []
    for ln in text.splitlines():
        ln = ln.split("!")[0].strip()
        if ln.startswith("#"):
            tok = ln[1:].upper().split()
            unit, fmt = {"HZ": 1.0, "KHZ": 1e3, "MHZ": 1e6, "GHZ": 1e9}[tok[0]], tok[2]
        elif ln:
            nums += [float(x) for x in ln.split()]
    per = 1 + 2 * n * n
    recs = [nums[k:k + per] for k in range(0, len(nums) - per + 1, per)]
    k1 = next(k for k, r in enumerate(recs) if r[0] * unit >= F58)
    r0, r1 = recs[max(k1 - 1, 0)], recs[k1]
    u = 0.0 if r1[0] == r0[0] else (F58 - r0[0] * unit) / ((r1[0] - r0[0]) * unit)
    order = [(1, 1), (2, 1), (1, 2), (2, 2)] if n == 2 else [(i, j) for i in range(1, n + 1) for j in range(1, n + 1)]

    def val(rec, k):
        a, b = rec[1 + 2 * k], rec[2 + 2 * k]
        return {"RI": complex(a, b), "MA": a * cmath.exp(1j * math.radians(b)),
                "DB": 10 ** (a / 20) * cmath.exp(1j * math.radians(b))}[fmt]
    out = {}
    for k, ij in enumerate(order):
        v0, v1 = val(r0, k), val(r1, k)
        dph = (cmath.phase(v1) - cmath.phase(v0) + math.pi) % (2 * math.pi) - math.pi
        out[ij] = ((1 - u) * abs(v0) + u * abs(v1)) * cmath.exp(1j * (cmath.phase(v0) + u * dph))
    return out


def pa_s2p():
    return ts((DS / "qorvo" / "qpa9501.s2p").read_text(errors="ignore"), 2)          # qorvo-qpa9501-sparams


def trf_s2p():
    with zipfile.ZipFile(DS / "ti" / "slam237.zip") as z:                           # ti-trf37a73-sparams
        return ts(z.read(next(n for n in z.namelist() if n.lower().endswith(".s2p"))).decode(errors="ignore"), 2)


def balun_s3p():
    return ts((DS / "johanson" / "5400bl15b050.s3p").read_text(errors="ignore"), 3)  # johanson-5400bl15b050-sparams


# ---- two-ports as ABCD matrices (2 x 2 nested tuples)
def mul(*ms):
    out = ((1, 0), (0, 1))
    for m in ms:
        out = ((out[0][0] * m[0][0] + out[0][1] * m[1][0], out[0][0] * m[0][1] + out[0][1] * m[1][1]),
               (out[1][0] * m[0][0] + out[1][1] * m[1][0], out[1][0] * m[0][1] + out[1][1] * m[1][1]))
    return out


def ser(z):
    return ((1, z), (0, 1))


def shunt(z):
    return ((1, 0), (1 / z, 1))


def tline(z, er, length_mm, loss_db):
    g = loss_db / 8.686 + 1j * W58 * math.sqrt(er) * length_mm * 1e-3 / 299792458.0
    return ((cmath.cosh(g), z * cmath.sinh(g)), (cmath.sinh(g) / z, cmath.cosh(g)))


def abcd_of_s(s11, s12, s21, s22):
    """A two-port's S matrix at 50 ohm as its ABCD matrix (the standard conversion)."""
    d = 2 * s21
    return ((((1 + s11) * (1 - s22) + s12 * s21) / d, Z0 * ((1 + s11) * (1 + s22) - s12 * s21) / d),
            (((1 - s11) * (1 - s22) - s12 * s21) / (Z0 * d), ((1 - s11) * (1 + s22) + s12 * s21) / d))


def pad_abcd(t, g):
    """A symmetric pad of transmission t and reflection g at both ports (S11 = S22 = g, S21 = S12 = t) as ABCD."""
    return abcd_of_s(g, t, t, g)


def route(net):
    """The net's segments of analysis 18 (impedance, effective permittivity, length, loss; a segment without an impedance
    is its loss alone)."""
    rows = sorted((r for r in csv.DictReader(open(IMP)) if r["board"] == "2rx" and r["net"] == net), key=lambda r: int(r["seg"]))
    ms = []
    for r in rows:
        ln, loss = float(r["length_mm"] or 0), float(r["loss_jlc_db"] or 0)
        if r["z_jlc_ohm"] and r["er_eff"]:
            ms.append(tline(float(r["z_jlc_ohm"]), float(r["er_eff"]), ln, loss))
        elif loss:
            ms.append(pad_abcd(10 ** (-loss / 20), 0.0))
    return mul(*ms)


def s_of(m):
    (a, b), (c, d) = m
    den = a + b / Z0 + c * Z0 + d
    return {"s11": (a + b / Z0 - c * Z0 - d) / den, "s21": 2 / den, "s22": (-a + b / Z0 - c * Z0 + d) / den}


def s21_db(m):
    return 20 * math.log10(abs(s_of(m)["s21"]))


def gam(m):
    return abs(s_of(m)["s11"])


def zin(m, zl):
    (a, b), (c, d) = m
    return (a * zl + b) / (c * zl + d)


def gz(z):
    return (z - Z0) / (z + Z0)


def dcb(c_f):
    esr, esl = standin()
    return ser(esr + 1j * W58 * esl + 1 / (1j * W58 * c_f))


def mis(*xs):
    """The tolerance of a matched chain: sum(-20 log10(1 - x)) over the left-out interactions x."""
    return sum(-20 * math.log10(1 - x) for x in xs)


def leg_power(m, zl):
    """A leg (ABCD m) between a 50 ohm port and the load zl: (its reflection at the port, the fraction of the power that
    enters it which reaches the load)."""
    zi = zin(m, zl)
    (a, b), (c, d) = m
    i2_per_v1 = 1 / (a * zl + b)
    p_load = abs(i2_per_v1) ** 2 * zl.real if isinstance(zl, complex) else abs(i2_per_v1) ** 2 * zl
    p_in = (1 / zi).real                      # power into the leg per |V1|^2 (factor 1/2 on both sides cancels)
    return gz(zi), p_load / p_in


def balun_legs(leg_p, leg_n, zl=25.0):
    """The balun (vendor S3P, port 1 unbalanced, 2 and 3 balanced) with each balanced port into its leg: the power reaching
    the two loads per watt incident at port 1, and the reflection at port 1 (the terminated-port formula, written out)."""
    s = balun_s3p()
    gp, ep = leg_power(leg_p, zl)
    gn, en = leg_power(leg_n, zl)
    # b = S a with a1 = 1, a2 = gp b2, a3 = gn b3: solve the 2 x 2 for b2, b3
    m11, m12, m21, m22 = 1 - s[(2, 2)] * gp, -s[(2, 3)] * gn, -s[(3, 2)] * gp, 1 - s[(3, 3)] * gn
    det = m11 * m22 - m12 * m21
    b2 = (s[(2, 1)] * m22 - m12 * s[(3, 1)]) / det
    b3 = (m11 * s[(3, 1)] - m21 * s[(2, 1)]) / det
    b1 = s[(1, 1)] + s[(1, 2)] * gp * b2 + s[(1, 3)] * gn * b3
    p = abs(b2) ** 2 * (1 - abs(gp) ** 2) * ep + abs(b3) ** 2 * (1 - abs(gn) ** 2) * en
    return 10 * math.log10(p), b1


def star_s(esl):
    """The star alone, 50 ohm ports: its S21 (any arm to any arm) and the reflection at a port (others matched)."""
    z = R_STAR + 1j * W58 * esl
    zp = (z + Z0) / 2
    return abs(2 * (zp / (Z0 + z + zp)) * Z0 / (z + Z0)), abs(gz(z + zp))


def tx_hand_typ():
    """The TX path at 5.8 GHz, typical, as a matched chain to the PA output wave and on to the TX port, with the
    reflections the chain leaves out (each with the two-way transmission between it and the PA port it faces)."""
    pa = pa_s2p()
    s21_star, g_star = star_s(ESL)
    t_yat2 = 10 ** (-2 * YAT_DB / 20)
    in_parts = [route("Net-(U12-RF-IN)"), None, route("Net-(U12-RF-OUT)"), dcb(10e-12), route("Net-(U14-RFIN)")]
    up_to_pa = (VCO_DBM + s21_db(route("Net-(U10-RFOUT)")) + 20 * math.log10(s21_star) + s21_db(in_parts[0]) - YAT_DB
                + sum(s21_db(m) for m in in_parts[2:]) + 20 * math.log10(abs(pa[(2, 1)])))
    # the input side: from the PA input outward, C300 (and the routes), the YAT-3A+'s reflection, and the star's port
    # reflection returning through the pad (its two-way loss)
    g_c300 = gam(dcb(10e-12))
    near = [gam(in_parts[4]), g_c300, gam(in_parts[2]), YAT_G]
    far = [gam(in_parts[0]) * t_yat2, g_star * t_yat2]
    x_in = abs(pa[(1, 1)]) * (sum(near) + sum(far))
    x_pairs = [YAT_G * g_c300, YAT_G * g_star, g_c300 * g_star * t_yat2]        # the passives among themselves
    # the output side: Z1's port match (openEMS of record) and the output routes, against the PA's S22
    ems = J("coupler_lines.json")["openems_cu35"]["5.80"]
    g_z1 = 10 ** (-ems["return_loss_db"] / 20)
    out_r = [route("Net-(U14-RFOUT)"), route("Net-(U15-Pad1)")]
    x_out = abs(pa[(2, 2)]) * (gam(out_r[0]) + g_z1 + gam(out_r[1]))
    z1_through = ems["through_loss_lossless_db"] + LINE_DB_MM * CPL_LEN_MM
    fit = J("coupler_lines.json")["fit_record"]["worst_residual_db"]
    tx = up_to_pa + s21_db(out_r[0]) - z1_through + s21_db(out_r[1])
    return dict(tx=tx, pa_out=up_to_pa, x=[x_in, x_out, *x_pairs, g_z1 * gam(out_r[1])], fit_s21=fit["s21"],
                fit_s31=fit["s31"], g_star=g_star, g_c300=g_c300, out_r=out_r, ems=ems, s21_star=s21_star)


def test_tx_typical_against_a_matched_chain():
    h = tx_hand_typ()
    got = J("survey_cascade.json")["summary"]["tx_typ_5p8_dbm"]
    tol = mis(*h["x"]) + h["fit_s21"]          # plus the residual of Z1's fitted 4-port against openEMS
    assert got == pytest.approx(h["tx"], abs=tol), (got, h["tx"], tol)
    # the table-gain figure is the same chain on the sheet's 32 dB
    s = J("survey_cascade.json")["summary"]
    assert s["tx_table_gain_typ_5p8_dbm"] == pytest.approx(got + 32.0 - 20 * math.log10(abs(pa_s2p()[(2, 1)])), abs=2e-3)


def lo_legs(nets):
    return [mul(route(a), dcb(10e-12), route(b)) for a, b in nets]


def test_lo_typical_by_hand():
    """The PA output wave, Z1's coupling (openEMS of record with the line loss of the coupled path), the LO pad, the route
    and its vias, then the balun (its S3P) into the two legs of 25 ohm (half the ADL5802's 50 ohm differential input)."""
    h = tx_hand_typ()
    lp = json.loads((A / "coupler.json").read_text())["lo_path"]["via_loss_db"]
    r_pa, r_u3, r_lo = route("Net-(U14-RFOUT)"), route("Net-(U3-Pad2)"), route("/LO")
    legs = lo_legs([("Net-(U26-OUTP)", "Net-(U29-LOIN)"), ("Net-(U26-OUTN)", "Net-(U29-LOIP)")])
    bal_db, g_bal = balun_legs(*legs)
    g_bal = abs(g_bal)
    cpl = J("coupler_lines.json")["record_5p8"]["coupling_db"] + LINE_DB_MM * CPL_LEN_MM
    lo = (h["pa_out"] + s21_db(r_pa) - cpl + s21_db(r_u3) - PAT_DB + s21_db(r_lo) - lp["F1"] - lp["F2"] + bal_db)
    got = J("survey_cascade.json")["summary"]["lo_typ_5p8_dbm"]
    ems = h["ems"]
    s31, s41 = 10 ** (-ems["coupling_db"] / 20), 10 ** (-ems["isolation_db"] / 20)
    t_pat2 = 10 ** (-2 * PAT_DB / 20)
    # the TX port's route reflection returns to Z1 and reaches the coupled port at the isolation (the directivity), and
    # R17 (49.9 ohm with 0.3 nH) reflects the isolated port's wave back along the coupled line: added paths of relative size
    g_r17 = abs(gz(R17 + 1j * W58 * ESL))
    x_dir = gam(h["out_r"][1]) * s41 / s31
    x_r17 = s41 * g_r17 / s31
    # the coupled port's match against the pad, and the balun's input against the pad and the LO route
    g_z1 = 10 ** (-ems["return_loss_db"] / 20)
    x_cp = g_z1 * (PAT_G + gam(r_u3))
    x_bal = g_bal * (gam(r_lo) + PAT_G + gam(r_u3) * t_pat2)
    tol = mis(*h["x"][:2], *h["x"][2:], x_dir, x_r17, x_cp, x_bal) + h["fit_s31"]
    assert got == pytest.approx(lo, abs=tol), (got, lo, tol)


def pll_thevenin(esl, z_tx, pin_load=None):
    """The PLL arm as a Thevenin source at the pin: the VCO (1 W into 50 ohm, so |Vs|^2 = 8 x 50) through its route and R9
    into the star node, loaded by the TX arm z_tx, then R12, the route, C11 and the route to the pin. Returns the available
    power at the pin in dB relative to the VCO's power into 50 ohm (or, with `pin_load`, the power into that load)."""
    z = R_STAR + 1j * W58 * esl
    m = mul(route("Net-(U10-RFOUT)"), ser(z), shunt(z + z_tx), ser(z), route("Net-(C11-Pad1)"), dcb(10e-12),
            route("Net-(U1-RFINA)"))
    (a, b), (c, d) = m
    vs2 = 8 * Z0
    voc = 1 / (a + c * Z0)
    zth = (b + d * Z0) / (a + c * Z0)
    if pin_load is None:
        return 10 * math.log10(vs2 * abs(voc) ** 2 / (8 * zth.real))
    i = voc / (zth + pin_load)
    return 10 * math.log10(vs2 * abs(i) ** 2 * pin_load.real / 2)


def tx_arm_z(yat_g):
    """The TX arm after R11 (route, YAT-3A+ with its reflection, route, C300, route) into the PA input (its S11)."""
    pa = pa_s2p()
    zpa = Z0 * (1 + pa[(1, 1)]) / (1 - pa[(1, 1)])
    m = mul(route("Net-(U12-RF-IN)"), pad_abcd(10 ** (-YAT_DB / 20), yat_g), route("Net-(U12-RF-OUT)"), dcb(10e-12),
            route("Net-(U14-RFIN)"))
    return zin(m, zpa)


def test_pll_input_typical_by_hand():
    pa = pa_s2p()
    p = VCO_DBM + pll_thevenin(ESL, tx_arm_z(YAT_G))
    got = J("survey_cascade.json")["summary"]["pll_typ_5p8_dbm"]
    # left out: the PA's reverse path, which moves its input reflection by |S12 S21 GL / (1 - S22 GL)| with GL the
    # output side's reflection (Z1 and the routes, as in the TX test); seen through the YAT's two-way loss
    h = tx_hand_typ()
    g_l = gam(h["out_r"][0]) + 10 ** (-h["ems"]["return_loss_db"] / 20) + gam(h["out_r"][1])
    d_pa = abs(pa[(1, 2)] * pa[(2, 1)]) * g_l / (1 - abs(pa[(2, 2)]) * g_l)
    tol = mis(d_pa * 10 ** (-2 * YAT_DB / 20))
    assert got == pytest.approx(p, abs=max(tol, 2e-3)), (got, p, tol)


def test_receive_gain_typical_by_hand():
    """Chain one at 5.8 GHz: the connector route, the LNA (Table 4), C46, the gain block (its S2P) with the choke L1 and
    its cold end as a shunt, C42 and /RF1, then the balun into the two 25 ohm legs through C111 and C112. Worked twice: as
    the matched chain with its bound, and exactly, every two-port as its ABCD matrix (the LNA as its Table 4 figures with
    the reflections real and positive and both transmissions at -120 degrees, the behavioural block's definition), the
    product into the balun's reflection with its legs: G = |S21|^2 G_balun / |1 - S22 G_in,balun|^2."""
    trf = trf_s2p()
    esr, esl = standin()
    chk = json.loads((A / "passives.json").read_text())["models"]["chk99"]
    zl = chk["r_ohm"] + 1j * W58 * chk["l_h"]
    zc = 1 / (1j * W58 * chk["cp_f"])
    cold = 1 / sum(1 / (esr + 1j * W58 * esl + 1 / (1j * W58 * c)) for c in (10e-12, 100e-12, 10e-9))   # C44, C180, C179
    choke = shunt(zl * zc / (zl + zc) + cold)
    r_in, r_lo, r_ti = route("Net-(U11-RF_IN)"), route("Net-(U11-RF_OUT)"), route("Net-(U9-RFIN)")
    r_to, r_rf = route("Net-(U9-RFOUT)"), route("/RF1")
    c46, c42 = dcb(18e-12), dcb(18e-12)
    # balun port 2 to OUTN, port 3 to OUTP on the receive sheets (as the cascade's receive network connects them)
    legs = lo_legs([("Net-(U27-OUTN)", "Net-(U29-RF2-)"), ("Net-(U27-OUTP)", "Net-(U29-RF2+)")])
    bal_db, g_bal_c = balun_legs(*legs)
    g_bal = abs(g_bal_c)
    ph = cmath.exp(-1j * math.radians(120))
    lna = abcd_of_s(LNA_G, 10 ** (-LNA_S12_DB / 20) * ph, 10 ** (LNA_DB / 20) * ph, LNA_G)
    gb = abcd_of_s(trf[(1, 1)], trf[(1, 2)], trf[(2, 1)], trf[(2, 2)])
    s = s_of(mul(r_in, lna, r_lo, c46, r_ti, gb, choke, r_to, c42, r_rf))
    exact = 20 * math.log10(abs(s["s21"])) + bal_db - 20 * math.log10(abs(1 - s["s22"] * g_bal_c))
    assert J("survey_cascade.json")["summary"]["rx1_gain_typ_5p8_db"] == pytest.approx(exact, abs=0.01)
    g = (s21_db(r_in) + LNA_DB + s21_db(r_lo) + s21_db(c46) + s21_db(r_ti) + 20 * math.log10(abs(trf[(2, 1)]))
         + s21_db(choke) + s21_db(r_to) + s21_db(c42) + s21_db(r_rf) + bal_db)
    got = J("survey_cascade.json")["summary"]["rx1_gain_typ_5p8_db"]
    s12_lna = 10 ** (-LNA_S12_DB / 20)
    g_lna21 = 10 ** (LNA_DB / 20)
    after_lna = [gam(r_lo), gam(c46), gam(r_ti), abs(trf[(1, 1)])]
    after_trf = [gam(choke), gam(r_to), gam(c42), gam(r_rf), g_bal]
    x = [LNA_G * gam(r_in),                                   # the LNA input against the connector route
         LNA_G * sum(after_lna),                              # the LNA output against what follows it to the gain block
         abs(trf[(2, 2)]) * sum(after_trf),                   # the gain block's output against the choke, C42, /RF1, balun
         s12_lna * g_lna21 * gam(r_in) * sum(after_lna),      # the reverse paths of the two amplifiers
         abs(trf[(1, 2)] * trf[(2, 1)]) * LNA_G * sum(after_trf)]
    assert got == pytest.approx(g, abs=mis(*x)), (got, g, mis(*x))


def test_tx_low_worst_case_by_hand():
    """TX low at 70 C, 5.8 GHz (the reviewer's hand chain): the parts at their low ends and the 70 C curves (about -7.1
    dB from the typical), the PLL arm's open pin at the phase that loads the star most and the VCO's reflection at its worst
    phase (about -7 dB together, the 0.5 nH resistors included: the star solved here as a circuit, every phase), the
    YAT-3A+ at VSWR 1.7 (about -1 dB, in the bound). The network searches the same phases at once, so it may find a lower
    level than the parts taken one at a time; the bound holds both."""
    h = tx_hand_typ()
    pa = pa_s2p()
    # parts and temperature (70 C is 45/60 of the way from 25 to 85 C on both curves)
    d_parts = (VCO_MIN_DBM - VCO_DBM) + 0.75 * VCO_T70_DB + (29.5 - 30.94) + 0.75 * PA_T70_DB - (YAT_MAX_DB - YAT_DB)
    # the star with the VCO's reflection and the open PLL pin at every phase (15 degrees), the TX arm into 50 ohm: the power
    # into the TX arm's 50 ohm relative to the typical star (matched VCO, matched pin, 0.3 nH)
    z = R_STAR + 1j * W58 * ESL_MAX
    pll_tail = mul(route("Net-(C11-Pad1)"), dcb(10e-12), route("Net-(U1-RFINA)"))
    def p_arm(zs, z_r, z_pll):
        """Power into the TX arm's 50 ohm per watt the VCO (source impedance zs) gives a 50 ohm load: the VCO behind R9,
        the node loaded by the TX arm (R11 + 50 ohm) and the PLL arm z_pll. |Vs|^2 = 2 P50 |zs + 50|^2 / 50."""
        z_arm = z_r + Z0
        zn = 1 / (1 / z_arm + 1 / z_pll)
        return abs(zn / (zs + z_r + zn)) ** 2 * abs(zs + Z0) ** 2 / abs(z_arm) ** 2
    z_typ = R_STAR + 1j * W58 * ESL
    ref = p_arm(Z0, z_typ, z_typ + Z0)
    worst, g_b = 1e9, 0.0
    for kv in range(24):
        gv = VCO_G * cmath.exp(1j * math.pi * kv / 12)
        zs = Z0 * (1 + gv) / (1 - gv)
        for kp in range(24):
            gp = cmath.exp(1j * math.pi * kp / 12)
            z_pll = z + zin(pll_tail, Z0 * (1 + gp) / (1 - gp) if kp else 1e12)
            pw = p_arm(zs, z, z_pll)
            if pw < worst:
                worst = pw
                g_b = abs(gz(z + 1 / (1 / (zs + z) + 1 / z_pll)))   # the star's TX port looking back, at that phase
    d_star = 10 * math.log10(worst / ref)
    hand = h["tx"] + d_parts + d_star
    got = J("survey_cascade.json")["tx"]
    i = got["f_ghz"].index(5.8)
    model = got["low"]["tx_dbm"][i]
    # left out: the YAT at VSWR 1.7 against C300, the PA input and the star's port at that phase; the rest as typical
    t_yat2 = 10 ** (-2 * YAT_MAX_DB / 20)
    x = [abs(pa[(1, 1)]) * (h["g_c300"] + YAT_G_MAX + g_b * t_yat2), YAT_G_MAX * h["g_c300"], YAT_G_MAX * g_b,
         h["g_c300"] * g_b * t_yat2, *h["x"][1:2], h["x"][-1]]
    tol = mis(*x) + h["fit_s21"]
    assert model == pytest.approx(hand, abs=tol), (model, hand, d_parts, d_star, tol)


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
