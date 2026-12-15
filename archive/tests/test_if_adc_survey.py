"""ana-04 audit survey: the corner table against the code, and the survey's headlines again from netlist values, rail rows and
datasheet constants written here (not by calling the models)."""
from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
A = ROOT / "analysis" / "34_if_adc"
sys.path.insert(0, str(A))
sys.path.insert(0, str(ROOT / "tools"))
CORNERS = yaml.safe_load((A / "data" / "corners.yaml").read_text())["factors"]


def J(name):
    return json.loads((A / "sim" / name).read_text())


def rail(r, p):
    return next(x for x in csv.DictReader(open(ROOT / "analysis/31_power/rail_voltage.csv")) if x["rail"] == r and x["part"] == p)


# ---------------------------------------------------------------------------------------------- a hand model of the IF chain
# Written here, not imported (gap 4 of the audit's independent check): the differential half circuit of channel A from the
# netlist's values, an ideal inverting amplifier (its gain-bandwidth is 200 MHz, far above the band), the mixer as the Norton
# source the reference V200 implies. Every value is read from the netlist by tools/coverage.py's reader; the datasheet figures
# are typed with their page. The checker of 2026-12-13 reproduced 13.80 / 15.70 dB at 20 / 100 kHz the same way.
R_INT_LEG = (127.5, 100.0, 132.5)    # adi-adl5802-datasheet p10 Fig 23 (255 +- 10 ohm differential) and p24 (100 ohm): typ, lo, hi
R_LINK = 0.05                        # dk-0402wgf0000tce p5: a 0 ohm link is under 50 mohm
KB = 1.380649e-23
SI = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "k": 1e3, "M": 1e6}
HAND_PARTS = {"pull": "R54", "l": "L13", "cdiff": "C13", "cdc": "C16", "rin": "R28", "rf": "R30", "cf": "C34", "rser": "R97",
              "cg": "C163", "cx": "C164"}
# tolerance (relative; cf absolute in F) and temperature coefficient per kelvin, from the MPN letters and the part sheets:
# 0402WGF 1 % and 100 ppm/C (dk-0402wgf1001tce, dk-0402wgf499jtce p6); C0G 30 ppm/C (dk-0402cg101j500nt p5); C13 G 2 %,
# C16 J 5 %, C163/C164 J 5 %, C34 C +-0.25 pF; L13 K 10 % with no tempco on its sheet (dk-cmi201209u2r2kt p3)
HAND_TOL = {"pull": (0.01, 100e-6), "rin": (0.01, 100e-6), "rf": (0.01, 100e-6), "rser": (0.01, 100e-6), "cdiff": (0.02, 30e-6),
            "cdc": (0.05, 30e-6), "cg": (0.05, 30e-6), "cx": (0.05, 30e-6), "cf": (0.25e-12, 30e-6), "l": (0.10, 0.0)}


def _si(s):
    return float(s[:-1]) * SI[s[-1]] if s[-1] in SI else float(s)


def hand_values():
    import coverage
    nl = coverage.read_netlist("kicad")
    v = {k: _si(nl.comps[r]["value"]) for k, r in HAND_PARTS.items()}
    v["rint"] = R_INT_LEG[0]
    return v


def hand_h(f, v):
    """(V(pinp) - V(pinn)) / V200 of the half circuit, complex; f a number or an array."""
    import numpy as np
    s = 2j * np.pi * np.asarray(f, float)
    i = 1 / (2 * (v["rint"] * 100.0 / (v["rint"] + 100.0)))        # Norton current per leg for 1 V into 200 ohm differential
    zs = 1 / (1 / v["rint"] + 1 / v["pull"])
    zbr = 1 / (s * v["cdc"]) + v["rin"]                             # DC block and input resistor to the virtual ground
    zf_node = 1 / (s * 2 * v["cdiff"] + 1 / zbr)                     # half of the differential capacitor in parallel
    zser = R_LINK + s * v["l"] + zf_node
    vf = i * (zs * zser / (zs + zser)) * zf_node / zser
    q = -(vf / zbr) / (1 / v["rf"] + s * v["cf"])
    zl = 1 / (s * (v["cg"] + 2 * v["cx"]))
    return 2 * q * zl / (R_LINK + v["rser"] + zl)


def hand_gain(f, v):
    """|V(pinp) - V(pinn)| / V200 (linear)."""
    return float(abs(hand_h(f, v)))


def hand_corner(f, t_c, pick=max):
    """The highest (or lowest) gain over every sign combination of the 11 groups, the tempco at t_c in the sign's direction."""
    import itertools
    nom = hand_values()
    keys = list(HAND_TOL) + ["rint"]
    out = []
    for sg in itertools.product((-1, 1), repeat=len(keys)):
        v = dict(nom)
        for k, s in zip(keys, sg):
            if k == "rint":
                v[k] = R_INT_LEG[2] if s > 0 else R_INT_LEG[1]
            elif k == "cf":
                v[k] = (nom[k] + s * HAND_TOL[k][0]) * (1 + s * HAND_TOL[k][1] * abs(t_c - 25))
            else:
                v[k] = nom[k] * (1 + s * (HAND_TOL[k][0] + HAND_TOL[k][1] * abs(t_c - 25)))
        out.append((hand_gain(f, v), v))
    return pick(out, key=lambda x: x[0])


def hand_if_noise_v200(f, v, en, i_n, t_k=298.15):
    """Input-referred IF noise of both legs at V200 (V/rtHz): U45's voltage and current noise, the thermal noise of the input
    and feedback resistors and of the pull-up, each leg alone; the mixer's own leg resistance is the mixer's noise."""
    s = 2j * math.pi * f
    zs = 1 / (1 / v["rint"] + 1 / v["pull"])
    zcd = 1 / (s * 2 * v["cdiff"])
    zf = 1 / (1 / v["rf"] + s * v["cf"])
    zbr = v["rin"] + 1 / (s * v["cdc"])
    zback = zbr + 1 / (1 / zcd + 1 / (s * v["l"] + R_LINK + zs))
    out2 = (en * abs(1 + zf / zback)) ** 2 + (i_n * abs(zf)) ** 2 + 4 * KB * t_k / v["rf"] * abs(zf) ** 2 \
        + 4 * KB * t_k * v["rin"] * abs(zf / zback) ** 2
    zfn = 1 / (1 / zcd + 1 / zbr)
    zm = 1 / (1 / zs + 1 / (s * v["l"] + R_LINK + zfn))
    out2 += 4 * KB * t_k / v["pull"] * abs(zm * zfn / (s * v["l"] + R_LINK + zfn) / zbr * zf) ** 2
    return math.sqrt(2 * out2) / hand_gain(f, v)


def cascade():
    """ana-03's figures of record, read from its files (not through this analysis's models)."""
    s = json.loads((ROOT / "analysis/33_rf_chain/sim/survey_cascade.json").read_text())["summary"]
    core = json.loads((ROOT / "analysis/33_rf_chain/rx_path.json").read_text())["paths"]["rx_p2"]
    return s, core


def local_hot_c():
    """The hottest local temperature of the hand model's parts, each clamped at its rating (analysis/31_power files, the rule of
    the third case: a part over its rating is a thermal finding and takes its tempco at the rating)."""
    loc = {r["refdes"]: r for r in csv.DictReader(open(ROOT / "analysis/31_power/local_temperature.csv"))}
    rated = {}
    for r in csv.DictReader(open(ROOT / "analysis/31_power/temperature_audit.csv")):
        if r["board"] == "2-RX" and r["rated_max_c"]:
            for ref in r["line_refs"].split(";"):
                rated[ref] = float(r["rated_max_c"])
    return max(min(float(loc[r]["t_local_max_c"]), rated[r]) for r in HAND_PARTS.values())


def dbfs(p_mixer_dbm, g_if_lin):
    """A tone of p_mixer_dbm into the 200 ohm reference through the IF gain, against 1 V peak (full scale, LTC2292 p3)."""
    return 20 * math.log10(math.sqrt(2 * 10 ** (p_mixer_dbm / 10) * 1e-3 * 200.0) * g_if_lin / 1.0)


def test_hand_gain_reproduces_the_checker_at_20_and_100_khz():
    v = hand_values()
    assert 20 * math.log10(hand_gain(20e3, v)) == pytest.approx(13.80, abs=0.01)
    assert 20 * math.log10(hand_gain(100e3, v)) == pytest.approx(15.70, abs=0.01)


# ---------------------------------------------------------------------------------------------- the corner table
def test_corner_rows_are_well_formed():
    for k, row in CORNERS.items():
        assert row["kind"] in ("factor", "placeholder", "inherited"), k
        assert row["lo"] <= row["typ"] <= row["hi"], k
        assert row.get("source") and row.get("code") and row.get("worst"), k


def test_corner_table_equals_the_code():
    import if_model as M
    import adc_numbers as AN
    import large_signal as LS
    import range_model as RM
    import headroom as HR
    import survey as SV
    import rf_inputs as RFI
    c = CORNERS
    assert c["r_tol"]["hi"] == pytest.approx(M.R_TOL["F"] * 100)
    assert c["r_tcr_ppm"]["hi"] == M.TCR_R_PPM and c["c_tc_ppm"]["hi"] == M.TCC_C0G_PPM
    assert c["c_tol_g"]["hi"] == pytest.approx(M.C_TOL_LETTER["G"] * 100) and c["c_tol_j"]["hi"] == pytest.approx(M.C_TOL_LETTER["J"] * 100)
    assert c["l_tol"]["hi"] == pytest.approx(M.L_TOL * 100)
    assert (c["r_int_leg_ohm"]["typ"], c["r_int_leg_ohm"]["lo"], c["r_int_leg_ohm"]["hi"]) == (M.R_INT_LEG_TYP, M.R_INT_LEG_LOW, M.R_INT_LEG_HIGH)
    assert (c["lt_avol"]["typ"], c["lt_avol"]["lo"]) == (M.LT_AVOL_TYP, M.LT_AVOL_MIN)
    assert (c["vcm_v"]["typ"], c["vcm_v"]["lo"], c["vcm_v"]["hi"]) == tuple(AN.v(AN.LTC2292, k) for k in ("vcm_v", "vcm_min_v", "vcm_max_v"))
    assert (c["adc_snr_dbc"]["typ"], c["adc_snr_dbc"]["lo"]) == (AN.v(AN.LTC2292, "snr_dbc"), AN.v(AN.LTC2292, "snr_min_dbc"))
    assert c["ron_ohm"]["typ"] == AN.RON_ASSUMED_OHM and c["ron_ohm"]["hi"] == max(AN.RON_SWEEP_OHM)
    assert c["i_leg_a"]["typ"] == LS.I_LEG_A and c["clamp_knee_v"]["typ"] == LS.CLAMP_KNEE_V
    assert (c["pad_pf"]["typ"], c["pad_pf"]["hi"]) == SV.PAD_PF
    assert (c["mode_edges"]["lo"], c["mode_edges"]["hi"]) == pytest.approx(SV.MODE_EDGES, abs=1e-3)
    assert c["rcs_m2"]["typ"] == RM.RCS_M2 and c["snr_detect_db"]["typ"] == RM.SNR_DETECT_DB
    assert c["near_range_m"]["typ"] == HR.RANGES_M[0] and c["near_range_m"]["hi"] == HR.RANGES_M[-1]
    for k, (r, p) in {"va_v": ("3V3A", "U45"), "vdd_v": ("ADC 3V0", "U8"), "ovdd_v": ("3V3D", "U8")}.items():
        row = rail(r, p)
        assert (c[k]["typ"], c[k]["lo"], c[k]["hi"]) == pytest.approx((float(row["typ_v"]), float(row["min_ambient_v"]), float(row["max_ambient_v"]))), k
    tx = RFI.tx()
    assert (c["tx_dbm"]["typ"], c["tx_dbm"]["lo"], c["tx_dbm"]["hi"]) == pytest.approx((tx["typ"], tx["temp_low"], tx["high"]), abs=1e-3)
    fe = RFI.front_end()
    assert (c["g_front_db"]["typ"], c["g_front_db"]["lo"], c["g_front_db"]["hi"]) == pytest.approx(
        (fe["typ"]["gain_db"], fe["low"]["gain_db"], fe["high"]["gain_db"]), abs=1e-3)
    assert (c["nf_front_db"]["typ"], c["nf_front_db"]["hi"]) == pytest.approx((fe["typ"]["nf_db"], fe["low"]["nf_db"]), abs=1e-3)
    ho = json.loads((ROOT / "analysis/33_rf_chain/overload.json").read_text())["handover"]["delay_ns"]
    assert (c["leak_delay_ns"]["typ"], c["leak_delay_ns"]["lo"], c["leak_delay_ns"]["hi"]) == pytest.approx((ho["typ"], ho["min"], ho["max"]), abs=1e-3)
    t = yaml.safe_load((ROOT / "analysis/targets/default.yaml").read_text())["performance"]
    for k in ("tx_rx_isolation_db", "antenna_gain_dbi"):
        assert c[k]["kind"] == "placeholder" and c[k]["typ"] == t[k]["value"], k


def test_every_rf_input_is_a_corner_row():
    # each figure rf_inputs.py reads from ana-03 is an inherited row of the table
    import rf_inputs as RFI
    names = {"front_gain_db": "g_front_db", "front_nf_db": "nf_front_db", "tx_dbm": "tx_dbm", "mixer_core": "g_mixer_core_db"}
    for k in RFI.KEYS:
        assert CORNERS[names[k]]["kind"] == "inherited", k


# ---------------------------------------------------------------------------------------------- headlines by hand
def test_restart_peak_by_hand_from_the_cascade_and_the_gated_beat():
    # worst leakage at the mixer output: TX high - 40 dB + front-end gain high + mixer core tol_high (ana-03 keys), into 200 ohm.
    # The as-built chirp: a beat of cos phase restarting every 110 us (100 us ramp, 10 us gap with the PA off). Its steady
    # periodic response through the hand model (an FFT of one period on a 40 MHz grid), sampled at 2 MSPS from the ramp start
    # as large_signal.py samples LTspice: within 0.1 dB at each of the three delays (the hand model's peak gain alone, the
    # earlier form, is 0.3 dB under: the step rings in the inductor and C13 above the passband gain).
    import numpy as np
    s, core = cascade()
    p_dbm = s["tx_high_max_dbm"] - _target("tx_rx_isolation_db") + max(s["rx1_gain_high_max_db"], s["rx2_gain_high_max_db"]) \
        + core["tol_high"]["g_core_db"]
    v = hand_values()
    ho = json.loads((ROOT / "analysis/33_rf_chain/overload.json").read_text())["handover"]["beat_hz"]["as_built"]
    fs, n_per, n_ramp = 40e6, 4400, 4000
    n = np.arange(n_per)
    f = np.fft.rfftfreq(n_per, 1 / fs)
    h = np.zeros(len(f), complex)
    h[1:] = hand_h(f[1:], v)
    ls = J("large_signal.json")["chirp"]
    for key in ("typ", "min", "max"):
        x = np.where(n < n_ramp, np.cos(2 * np.pi * ho[key] * n / fs), 0.0)
        y = np.fft.irfft(np.fft.rfft(x) * h, n_per)
        hand = dbfs(p_dbm, float(np.abs(y[0:n_ramp:20]).max()))
        assert ls["as_built " + key]["tol_high"]["linear_peak_dbfs"] == pytest.approx(hand, abs=0.1), key
    assert ls["as_built typ"]["tol_high"]["linear_peak_dbfs"] > 30.0     # the audit's estimate, about +32 dBFS, against +18.5 steady


def test_restart_spoils_the_ramp_and_the_firmware_discards_nothing():
    sv = J("survey.json")["restart"]
    assert sv["discarded_by_firmware"] == 0
    assert sv["usable_worst"] == 0 and sv["usable_typ"] < 0.1 * sv["samples_per_ramp"]


def test_pin_overdrive_against_vdd_of_the_real_rail():
    # U45's output saturates at 3V3A (3.487 V at its highest); the pin follows it (no DC current in R97); the limit is 3V0 + 0.3 V
    va_hi, vdd_lo = float(rail("3V3A", "U45")["max_ambient_v"]), float(rail("ADC 3V0", "U8")["min_ambient_v"])
    od = J("large_signal.json")["overdrive"]["od_32"]
    assert va_hi - 0.05 < od["pin_max_v"] <= va_hi + 1e-3
    assert J("survey.json")["overdrive"]["absmax_worst_v"] == pytest.approx(vdd_lo + 0.3)
    assert od["pin_max_v"] - (vdd_lo + 0.3) == pytest.approx(0.23, abs=0.02)


def test_logic_inputs_against_vdd_plus_0p3_by_hand():
    hi = float(rail("3V3D", "U8")["max_ambient_v"])
    lim = float(rail("ADC 3V0", "U8")["min_ambient_v"]) + 0.3          # LTC2292 p2: digital inputs -0.3 V to VDD + 0.3 V
    assert J("survey.json")["logic_in"]["margin_worst_v"] == pytest.approx(lim - hi, abs=1e-9)
    assert lim - hi == pytest.approx(-0.126, abs=1e-3)


def test_mode_strap_by_hand_from_the_netlist():
    import coverage
    nl = coverage.read_netlist("kicad")
    assert (nl.comps["R91"]["value"], nl.comps["R92"]["value"]) == ("4.7k", "10k")
    k = 10e3 / (10e3 + 4.7e3)
    assert J("survey.json")["mode"]["ratio_typ"] == pytest.approx(k, rel=1e-9)
    assert 0.5 < 0.6726 and 0.6879 < 5 / 6                                  # the 1 % and 3 uA ends stay between the decision points


def test_headroom_spread_is_mostly_inherited():
    h = J("survey.json")["headlines"]["headroom_10m"]
    hr = J("headroom.json")["cases"]
    inh = (hr["worst with the local temperature"]["tx_dbm"] - hr["typical"]["tx_dbm"]) + \
          (hr["worst with the local temperature"]["rx_gain_to_mixer_output_db"] - hr["typical"]["rx_gain_to_mixer_output_db"])
    assert h["inherited_db"] == pytest.approx(inh) and h["inherited_db"] + h["own_db"] == pytest.approx(h["spread_db"])
    assert h["inherited_db"] > 0.9 * h["spread_db"]


def test_worst_if_noise_is_not_better_than_typical_with_the_lowest_gain_corner():
    n = J("survey.json")["noise_lo"]
    assert n["if_v200_nv_highest_gain"] < n["if_v200_nv_typ"]           # the audit's point: the highest-gain corner alone is lower
    assert n["if_v200_nv_lowest_gain"] > n["if_v200_nv_typ"]            # the lowest-gain corner's own run is higher
    assert n["if_v200_nv_used_worst"] >= n["if_v200_nv_typ"]            # noise.py's worst cases now take the larger
    assert n["nf_worst_local_db_now"] == pytest.approx(n["nf_worst_local_db_with_lowest_gain_noise"])


def _f_both(nf_fe_db, g_fe_db, nf_ssb_db):
    # the RF chain analysis's both-sideband count: F = 2 F_fe + (F_mixer,SSB - 2) / G_fe
    return 2 * 10 ** (nf_fe_db / 10) + (10 ** (nf_ssb_db / 10) - 2) / 10 ** (g_fe_db / 10)


def _nf_hand(f_both, g_db, g_if, v, snr_dbfs, en, i_n, f=1e5):
    """F = F_both (1 + (e_IF^2 + e_ADC^2) / e_mixer^2), every e at V200: e_mixer from F kT G into 200 ohm, e_ADC from the
    converter's SNR (2 V p-p, white over 20 MHz) through the IF gain, e_IF the hand model's with the sheet's noise."""
    kt = KB * 290
    e_m = math.sqrt(f_both * kt * 10 ** (g_db / 10) * 200)
    e_adc = (1 / math.sqrt(2)) * 10 ** (-snr_dbfs / 20) / math.sqrt(20e6) / g_if
    e_if = hand_if_noise_v200(f, v, en, i_n)
    return 10 * math.log10(f_both * (1 + (e_if ** 2 + e_adc ** 2) / e_m ** 2))


# LT6232 noise (adi-lt6232-datasheet p3, 10 kHz, VS = 5 V): voltage 1.1 nV/rtHz typical, 1.7 maximum; current 1.0 pA/rtHz
# balanced, 2.4 unbalanced. LTC2292 SNR (adi-ltc2293-2292-2291-datasheet p3): 71.4 dBc typical, 69.6 minimum, at -1 dBFS.
LT_EN, LT_IN = (1.1e-9, 1.7e-9), (1.0e-12, 2.4e-12)
ADC_SNR_DBFS = (71.4 + 1.0, 69.6 + 1.0)


def test_noise_figure_by_friis_from_the_cascade_and_the_part_noise():
    # typical, every term computed here from ana-03's files, the netlist and the sheets (nothing from noise.json's components).
    # The hand IF noise has no flicker and takes the sheet's 10 kHz figures: with the typical figures it is about 1 dB under
    # the LTspice vendor model (the anchor of the deck), with the maximum figures above it, so the model's noise figure lies
    # between the two hand values (0.6 dB apart) and within 0.4 dB of either.
    s, core = cascade()
    fb = _f_both(s["rx1_nf_fe_typ_db"], s["rx1_gain_typ_5p8_db"], core["typ"]["nf_core_ssb_db"])
    g_db = s["rx1_gain_typ_5p8_db"] + core["typ"]["g_core_db"]
    v = hand_values()
    g = hand_gain(1e5, v)
    lo = _nf_hand(fb, g_db, g, v, ADC_SNR_DBFS[0], LT_EN[0], LT_IN[0])
    hi = _nf_hand(fb, g_db, g, v, ADC_SNR_DBFS[0], LT_EN[1], LT_IN[1])
    got = J("noise.json")["nf_analog"]["typical"]["100 kHz"]["nf_both_db"]
    assert lo - 0.05 <= got <= hi + 0.05
    assert got == pytest.approx(0.5 * (lo + hi), abs=0.4)


def test_worst_noise_figure_11p7_db_by_hand():
    # the worst with the local temperature: ana-03's worst front end (NF high, gain low) and mixer core (temp_low: lowest gain,
    # highest SSB NF), the lowest-gain IF corner of the hand model at the local temperature, the converter at its minimum SNR,
    # U45 at the sheet's maximum noise. The model takes the lowest-gain corner's own LTspice noise (between the sheet's typical
    # and maximum); with the maximum figures the hand value is within 0.2 dB, with the typical ones it is a lower bound.
    s, core = cascade()
    g_fe = min(s["rx1_gain_low_min_db"], s["rx2_gain_low_min_db"])
    nf_fe = max(s["rx1_nf_fe_worst_db"], s["rx2_nf_fe_worst_db"])
    fb = _f_both(nf_fe, g_fe, core["temp_low"]["nf_core_ssb_db"])
    g_db = g_fe + core["temp_low"]["g_core_db"]
    g, v = hand_corner(1e5, local_hot_c(), pick=min)
    hi = _nf_hand(fb, g_db, g, v, ADC_SNR_DBFS[1], LT_EN[1], LT_IN[1])
    lo = _nf_hand(fb, g_db, g, v, ADC_SNR_DBFS[1], LT_EN[0], LT_IN[0])
    got = J("noise.json")["nf_analog"]["worst with the local temperature"]["100 kHz"]["nf_both_db"]
    assert got == pytest.approx(hi, abs=0.2)
    assert got >= lo
    assert round(got, 1) == 11.7                     # the one figure of every slide, the register and BP-10


def _return_dbm(tx_dbm, r_m):
    # 1 m^2 at r_m, Pr = Pt G^2 lambda^2 sigma / ((4 pi)^3 R^4), the antennas of the target set
    t = yaml.safe_load((ROOT / "analysis/targets/default.yaml").read_text())["performance"]
    lam = 299792458.0 / 5.8e9
    g = t["antenna_gain_dbi"]["value"]
    return tx_dbm + 2 * g + 10 * math.log10(lam ** 2 * 1.0 / ((4 * math.pi) ** 3 * r_m ** 4))


def _target(name):
    t = yaml.safe_load((ROOT / "analysis/targets/default.yaml").read_text())
    return next(g[name]["value"] for g in t.values() if isinstance(g, dict) and isinstance(g.get(name), dict))


def _beat_hz(r_m):
    # the target set's chirp: 300 MHz in 1 ms; beat = 2 R B / (c T)
    return 2 * r_m * _target("chirp_bandwidth_hz") / (299792458.0 * _target("chirp_duration_s"))


def test_headroom_by_the_radar_equation_and_the_netlist_gain():
    # typical: ana-03's TX and receive gain, the radar equation, the hand model's IF gain at the return's beat (20 kHz at 10 m);
    # within 0.05 dB (the hand model against LTspice at 20 kHz differs by 0.004 dB)
    s, core = cascade()
    hr = J("headroom.json")["cases"]["typical"]["returns"][0]
    r = hr["range_m"]
    assert r == 10.0
    g_if = hand_gain(_beat_hz(r), hand_values())
    p = _return_dbm(s["tx_typ_5p8_dbm"], r) + s["rx1_gain_typ_5p8_db"] + core["typ"]["g_core_db"]
    assert hr["headroom_db"] == pytest.approx(-dbfs(p, g_if), abs=0.05)


def test_worst_headroom_minus_8p0_db_by_hand():
    # the worst with the local temperature: ana-03's highest TX and receive gain, the hand model's highest-gain corner at the
    # local temperature (every sign combination, tempco at the hottest clamped part); within 0.1 dB (one temperature for every
    # part against the model's own per part; the reference tolerance is the row's uncertainty, not in the headline)
    s, core = cascade()
    r = 10.0
    g_if, _ = hand_corner(_beat_hz(r), local_hot_c(), pick=max)
    p = _return_dbm(s["tx_high_max_dbm"], r) + max(s["rx1_gain_high_max_db"], s["rx2_gain_high_max_db"]) + core["tol_high"]["g_core_db"]
    hand = -dbfs(p, g_if)
    got = J("headroom.json")["cases"]["worst with the local temperature"]["returns"][0]["headroom_db"]
    assert got == pytest.approx(hand, abs=0.1)
    assert round(got, 1) == -8.0


def test_worst_steady_leakage_18p5_dbfs_by_hand():
    # TX high - isolation (the 40 dB placeholder) + the receive gain high, at the beat of the longest leakage delay (ana-03's
    # 10 ns: 3.0 kHz on the target set's slope), through the hand model's highest-gain corner at the local temperature;
    # within 0.1 dB
    s, core = cascade()
    t = yaml.safe_load((ROOT / "analysis/targets/default.yaml").read_text())
    ho = json.loads((ROOT / "analysis/33_rf_chain/overload.json").read_text())["handover"]
    fb = ho["delay_ns"]["max"] * 1e-9 * _target("chirp_bandwidth_hz") / _target("chirp_duration_s")
    g_if, _ = hand_corner(fb, local_hot_c(), pick=max)
    p = s["tx_high_max_dbm"] - t["performance"]["tx_rx_isolation_db"]["value"] + max(s["rx1_gain_high_max_db"], s["rx2_gain_high_max_db"]) \
        + core["tol_high"]["g_core_db"]
    hand = dbfs(p, g_if)
    got = J("headroom.json")["cases"]["worst with the local temperature"]["leakage"]["target_set max"]["level_dbfs"]
    assert got == pytest.approx(hand, abs=0.1)
    assert round(got, 1) == 18.5


def test_typical_steady_leakage_at_the_corner_tables_delay_by_hand():
    # the controller's record: the typical row is at the corner table's typical delay (ana-03's 1.0 ns: 0.3 kHz on the target
    # set's slope); TX typical - the 40 dB placeholder + the receive gain typical, through the hand model's nominal gain; 0.1 dB
    s, core = cascade()
    t = yaml.safe_load((ROOT / "analysis/targets/default.yaml").read_text())
    ho = json.loads((ROOT / "analysis/33_rf_chain/overload.json").read_text())["handover"]
    corners = yaml.safe_load((A / "data" / "corners.yaml").read_text())
    assert ho["delay_ns"]["typ"] == corners["factors"]["leak_delay_ns"]["typ"]
    fb = ho["delay_ns"]["typ"] * 1e-9 * _target("chirp_bandwidth_hz") / _target("chirp_duration_s")
    p = s["tx_typ_5p8_dbm"] - t["performance"]["tx_rx_isolation_db"]["value"] + s["rx1_gain_typ_5p8_db"] + core["typ"]["g_core_db"]
    hand = dbfs(p, hand_gain(fb, hand_values()))
    lk = J("survey.json")["headlines"]["leakage_target_set"]
    assert lk["typ_delay_ns"] == ho["delay_ns"]["typ"]
    assert lk["typ_dbfs"] == pytest.approx(hand, abs=0.1)
    assert round(lk["typ_dbfs"], 1) == -17.9
    assert lk["worst_delay_ns"] == ho["delay_ns"]["max"]


def test_u45_junction_by_hand_from_the_sheet():
    # four amplifiers at the sheet's supply current (3.15 mA typical p3, 4.2 mA over temperature p4) at 3V3A typical / highest,
    # through theta JA 135 C/W (GN16, p2), on the board-local temperature of the power analysis
    g = J("survey.json")["u45_grade"]
    va = J("survey.json")["rails"]["va"]
    rise_t = 4 * 3.15e-3 * va["typ_v"] * 135.0
    rise_w = 4 * 4.2e-3 * va["max_v"] * 135.0
    assert g["rise_typ_c"] == pytest.approx(rise_t, rel=1e-6)
    assert g["rise_worst_c"] == pytest.approx(rise_w, rel=1e-6)
    loc = {r["refdes"]: r for r in csv.DictReader(open(ROOT / "analysis/31_power/local_temperature.csv"))}["U45"]
    assert g["tj_worst_c"] == pytest.approx(float(loc["t_local_max_c"]) + rise_w, abs=0.1)
    assert g["tj_worst_c"] >= g["tj_max_c"] - 0.5     # at the sheet's TJMAX: the reason it is a finding (T2, T7)


def test_u45_supply_margin_as_a_percentage_of_its_minimum():
    u = J("survey.json")["u45_supply"]
    assert u["rec_min_v"] == 3.0                         # LT6232 p3
    assert u["margin_pct_of_min"] == pytest.approx(100 * (u["min_v"] - 3.0) / 3.0)
    assert 0 < u["margin_pct_of_min"] < 10               # Marginal under the survey's ten percent


def test_restart_step_by_a_first_order_high_pass():
    # a step of height A through a first-order high-pass of corner f_c at passband gain G: G A exp(-t / tau); the samples until it
    # falls below 1 LSB, N = 2 MSPS * tau * ln(G A / LSB). f_c and G from the hand model; A is the typical leakage (ana-03's
    # typical TX and gain) at the isolation that keeps the worst step under full scale. The network is not first order (the
    # inductor and C13 add a second pole pair), so the count is inside a factor of two of restart_options.py's at the pins.
    import numpy as np
    v = hand_values()
    f = np.geomspace(1e3, 1e6, 3000)
    g = np.array([hand_gain(x, v) for x in f])
    peak = g.max()
    fc = float(f[np.argmax(g >= peak / math.sqrt(2))])
    tau = 1 / (2 * math.pi * fc)
    s, core = cascade()
    t = yaml.safe_load((ROOT / "analysis/targets/default.yaml").read_text())["performance"]
    p_w = s["tx_high_max_dbm"] - t["tx_rx_isolation_db"]["value"] + max(s["rx1_gain_high_max_db"], s["rx2_gain_high_max_db"]) \
        + core["tol_high"]["g_core_db"]
    iso_hand = t["tx_rx_isolation_db"]["value"] + dbfs(p_w, peak)                  # dB of isolation for the worst step at 0 dBFS
    p_t = s["tx_typ_5p8_dbm"] - iso_hand + s["rx1_gain_typ_5p8_db"] + core["typ"]["g_core_db"]
    a = math.sqrt(2 * 10 ** (p_t / 10) * 1e-3 * 200.0)
    n_hand = 2e6 * tau * math.log(peak * a / (2.0 / 4096))
    ro = J("restart_options.json")
    assert ro["iso_no_clip_db"] == pytest.approx(iso_hand, abs=1.0)
    assert 0.5 < ro["discard"]["no_clip"]["typ"]["n_pins"] / n_hand < 2.0


def test_fir_output_word_from_the_core_settings():
    # the output keeps the accumulator's top 16 of 32 bits; coefficients carry 11 fractional bits: the output LSB is 2^16 / 2^11 = 32
    # input codes; a full-scale sine through the passband gain of 16 makes 2048 * 16 / 32 = 1024 output codes, 30 dB under 32768
    fw = J("survey.json")["fir_words"]
    assert fw["output_lsb_input_codes"] == 2 ** (32 - 16) / 2 ** 11
    assert fw["fullscale_output_codes"] == pytest.approx(2048 * 16 / 32, rel=0.01)
    assert fw["output_headroom_db"] == pytest.approx(20 * math.log10(32768 / 1024), abs=0.1)
    # the rounding noise, 32 / 16 / sqrt(12) = 0.577 ADC LSB, against the converter's 0.35 LSB (SNR 72.4 dBFS, 1448 LSB rms sine)
    assert fw["rounding_noise_input_lsb"] == pytest.approx(2 / math.sqrt(12), rel=0.01)
    assert fw["adc_noise_rms_lsb"]["typ"] == pytest.approx(2048 / math.sqrt(2) * 10 ** (-72.4 / 20), rel=0.02)


def test_corner_table_split_equals_the_data():
    sp = yaml.safe_load((A / "data" / "corners.yaml").read_text())["split"]
    h = J("survey.json")["headlines"]
    for key, hk, dig in (("headroom_10m_db", "headroom_10m", 1), ("nf_100khz_db", "nf_100khz", 1)):
        for a, b in (("typ", "typ_db"), ("worst", "worst_db"), ("own_alone", "own_alone_db"), ("inherited_alone", "inherited_alone_db")):
            assert sp[key][a] == round(h[hk][b], dig), (key, a)
    for a, b in (("typ", "typ_dbfs"), ("worst", "worst_dbfs"), ("own_alone", "own_alone_dbfs"), ("inherited_alone", "inherited_alone_dbfs")):
        assert sp["leakage_target_set_dbfs"][a] == round(h["leakage_target_set"][b], 1), a
    for key, hk in (("range_bandlimited_m", "range_bandlimited"), ("range_as_built_m", "range_as_built")):
        for a in ("typ", "worst", "own_alone", "inherited_alone"):
            v = h[hk][a + "_m" if a in ("typ", "worst") else a + "_m"]
            assert sp[key][a] == ("none" if v is None else round(v, -1)), (key, a)


def test_spread_split_halves_are_each_worst_case_alone():
    h = J("survey.json")["headlines"]
    for k in ("headroom_10m",):
        assert h[k]["inherited_alone_db"] == pytest.approx(h[k]["typ_db"] - h[k]["inherited_db"])
    rb = h["range_bandlimited"]
    assert rb["worst_m"] <= min(rb["own_alone_m"], rb["inherited_alone_m"]) <= max(rb["own_alone_m"], rb["inherited_alone_m"]) <= rb["typ_m"]


def test_channel_match_inside_its_tied_leg_bound():
    m = J("large_signal.json")["match"]
    assert m["bound_holds"]
    assert m["phase_diff_deg"]["max_abs"][2] < m["stacked_phase_spread_deg"][2]


def test_survey_json_is_current():
    import survey
    assert survey.main(["--check"]) == 0


def test_loop_gain_crossover_by_hand_and_circuit_current():
    # Hand estimate: a single-pole amplifier of gain-bandwidth GBW has |L| = GBW |beta(f)| / f with the feedback fraction
    # beta = Z_in / (Z_in + Z_f), Z_f = R30 || C34 and Z_in = R28 (C16 and C13 are short circuits there); with the sheet's
    # 200 MHz (adi-lt6232-datasheet p4, VS = 5 V; the 3.3 V figure is not on the sheet) the crossover is about 196 MHz, an
    # upper bound: the vendor model's further poles and the converter driver load (R97 into C163, C164) only lower it. The
    # LTspice crossover is about a quarter of it; the window is the bound and a fifth of it (the lower edge is a stated
    # allowance, not derived: no output resistance or second pole is on the sheet). The margins are LTspice's.
    import loop_gain
    assert loop_gain.main(["--check"]) == 0
    v = hand_values()

    def l_mag(f):
        zf = 1 / (1 / v["rf"] + 2j * math.pi * f * v["cf"])
        return 200e6 * abs(v["rin"] / (v["rin"] + zf)) / f
    lo, hi = 1e6, 1e9
    for _ in range(60):
        mid = math.sqrt(lo * hi)
        lo, hi = (mid, hi) if l_mag(mid) > 1 else (lo, mid)
    f_bound = math.sqrt(lo * hi)
    assert f_bound == pytest.approx(196e6, rel=0.02)
    lg = J("loop_gain.json")
    fc = lg["corners"]["typ"]["crossover_hz"]
    assert f_bound / 5 < fc < f_bound
    sv = J("survey.json")["loop_gain"]
    assert sv["phase_margin_worst_deg"] == lg["worst_phase_margin_deg"] and sv["phase_margin_worst_deg"] > 0


def test_one_temperature_per_case_moves_the_headroom_little():
    ot = J("survey.json")["one_temperature"]
    assert abs(ot["hi_gain_change_db_at_0c"]) < 0.2                # the audit's estimate: under 0.2 dB


def test_large_signal_circuits_are_current():
    import large_signal
    assert large_signal.main(["--check"]) == 0
