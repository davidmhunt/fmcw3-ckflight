"""ana-05 audit survey (analysis/35_supply_noise): the corner table against the code, and the survey's headlines computed again
here from netlist values, the rail table, datasheet constants written in this file and the physics of each effect (not by calling
the survey's functions). Upstream levels (the tone at a pin from paths.json, a full scale at the antenna port from effects.json)
are inputs of the survey, read here as data; the hand calculation is what the survey does with them."""
from __future__ import annotations

import csv
import importlib.util
import json
import math
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
A = ROOT / "analysis" / "35_supply_noise"
for p in (ROOT / "tools", ROOT / "analysis" / "31_power", ROOT / "analysis" / "34_if_adc"):
    sys.path.insert(0, str(p))
CORNERS = yaml.safe_load((A / "data" / "corners.yaml").read_text())["factors"]
SV = json.loads((A / "sim" / "survey.json").read_text())
ROWS = SV["rows"]


def J(name):
    return json.loads((A / "sim" / name).read_text())


def load(name):
    """A module of this folder by path (34_if_adc and 31_power have modules of the same names)."""
    spec = importlib.util.spec_from_file_location("sn_" + name, A / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(A))
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(str(A))
    return mod


def rail(r, p):
    return next(x for x in csv.DictReader(open(ROOT / "analysis/31_power/rail_voltage.csv")) if x["rail"] == r and x["part"] == p)


def tap_worst(key, tap):
    """(V, f, case) of the largest tone of a tap over every case of paths.json."""
    best = None
    for c, v in J("paths.json")["paths"][key]["taps"][tap]["cases"].items():
        for t in v["tones"]:
            if best is None or t["level_v"] > best[0]:
                best = (t["level_v"], t["f_hz"], c)
    return best


# ---------------------------------------------------------------------------------------------- the corner table
def test_corner_rows_are_well_formed():
    for k, row in CORNERS.items():
        assert row["kind"] in ("factor", "placeholder", "inherited"), k
        assert row["lo"] <= row["typ"] <= row["hi"], k
        assert row.get("source") and row.get("code") and row.get("worst") and row.get("what"), k


def test_corner_table_equals_the_code():
    P = load("paths")
    E = load("effects")
    S = load("sources")
    SU = load("survey")
    import rf_inputs as RFI
    import targets as T
    c = CORNERS
    assert (c["bead_scale"]["lo"], c["bead_scale"]["hi"]) == pytest.approx((1 - P.BEAD_TOL, 1 + P.BEAD_TOL))
    assert (c["esr_ohm"]["lo"], c["esr_ohm"]["hi"]) == pytest.approx(P.ESR_RANGE)
    assert (c["esl_h"]["lo"], c["esl_h"]["hi"]) == pytest.approx(tuple(x * 1e9 for x in P.ESL_RANGE), abs=0.01)
    assert c["psrr_hold"]["typ"] == P.HOLD
    for row, fam in (("lp5907_psrr_read_db", "LP5907"), ("ld39200_psrr_read_db", "LD39200"), ("tps7a49_psrr_read_db", "TPS7A49")):
        assert c[row]["hi"] == P.CURVES[fam]["unc_db"], row
    assert c["tps7a49_psrr_read_db"]["hi"] == E.U21_READ_ERR_DB
    assert c["tlv172_psrr_shift_db"]["hi"] == pytest.approx(E.TLV_PSRR_READ_ERR_DB + E.TLV_GBW_SPREAD_DB)
    assert (c["push_mhz_per_v"]["typ"], c["push_mhz_per_v"]["hi"]) == pytest.approx((E.PUSH_HZ_PER_V / 1e6, E.PUSH_HZ_PER_V * E.PUSH_WORST / 1e6))
    assert (c["kv_mhz_per_v"]["typ"], c["kv_mhz_per_v"]["hi"]) == pytest.approx((E.kv_hz_per_v("typ") / 1e6, E.kv_hz_per_v("worst") / 1e6), abs=0.05)
    assert (c["fsw_hz"]["lo"], c["fsw_hz"]["typ"], c["fsw_hz"]["hi"]) == (S.FSW["min"], S.FSW["typ"], S.FSW["max"])
    assert c["l_buck_tol"]["hi"] == pytest.approx(S.L_TOL * 100)
    for row, key in (("trf37a73_db_per_v", "trf37a73"), ("sky65404_db_per_v", "sky65404"), ("tqp5525_db_per_v", "tqp5525"),
                     ("hmc431_am_db_per_v", "hmc431_am"), ("adl5802_db_per_v", "adl5802"), ("fpga_iload_ma", "fpga_iload_ma")):
        assert (c[row]["typ"], c[row]["hi"]) == pytest.approx(SU.SENS[key]), row
    assert (c["adl5802_ipos_ma_per_v"]["typ"], c["adl5802_ipos_ma_per_v"]["hi"]) == pytest.approx(tuple(x * 1e3 for x in SU.SENS["adl5802_ipos_leg"]))
    assert (c["lt6232_psrr_split"]["typ"], c["lt6232_psrr_split"]["hi"]) == SU.LT_SPLIT
    t = RFI.tx()
    assert (c["tx_dbm"]["typ"], c["tx_dbm"]["lo"], c["tx_dbm"]["hi"]) == pytest.approx((t["typ"], t["temp_low"], t["high"]), abs=1e-3)
    g = [RFI.row(k)["gain_to_mixer_output_db"] for k in RFI.CASES]
    assert (c["rx_gain_mixout_db"]["typ"], c["rx_gain_mixout_db"]["lo"], c["rx_gain_mixout_db"]["hi"]) == pytest.approx(
        (RFI.row("typ")["gain_to_mixer_output_db"], min(g), max(g)), abs=1e-3)
    assert c["tx_rx_isolation_db"]["typ"] == float(T.value(T.load("default"), "tx_rx_isolation_db"))
    d = json.loads((ROOT / "analysis/33_rf_chain/overload.json").read_text())["handover"]["delay_ns"]
    assert (c["leak_delay_ns"]["lo"], c["leak_delay_ns"]["typ"], c["leak_delay_ns"]["hi"]) == pytest.approx((d["min"], d["typ"], d["max"]))
    assert c["u25_zout_ohm"]["typ"] == pytest.approx(J("loadstep.json")["inputs"]["r_hf_ohm"][0] if isinstance(
        J("loadstep.json")["inputs"]["r_hf_ohm"], list) else J("loadstep.json")["inputs"]["r_hf_ohm"], rel=0.01)
    nf = {k: v["nf_both_db"] for k, v in json.loads((ROOT / "analysis/34_if_adc/sim/noise.json").read_text())["mixer"].items()}
    assert (c["nf_mixer_chain_db"]["lo"], c["nf_mixer_chain_db"]["hi"]) == pytest.approx((min(nf.values()), max(nf.values())), abs=1e-3)
    assert c["spur_limit_dbm"]["typ"] == pytest.approx(J("compare.json")["reference"]["floor_dbm"], abs=0.05)
    assert c["pullup_mismatch"]["typ"] == pytest.approx(J("effects.json")["inputs"]["pull_up_mismatch"] * 100)


def test_survey_reads_the_corner_table():
    """The survey's numbers move with the table: the isolation offset and the TX power of record."""
    assert SV["isolation_db"]["typ"] == CORNERS["tx_rx_isolation_db"]["typ"]
    assert SV["tx_dbm"]["high"] == pytest.approx(CORNERS["tx_dbm"]["hi"], abs=1e-3)
    for k in ("gain_blocks", "tune", "vco"):
        r = ROWS[k]
        assert r["worst_iso_low"] - r["worst"] == pytest.approx(CORNERS["tx_rx_isolation_db"]["typ"] - CORNERS["tx_rx_isolation_db"]["lo"])


# ---------------------------------------------------------------------------------------------- the reference floor
def test_reference_floor_by_hand():
    """kT0 + NF + 10 log10(1 / T): -174 dBm/Hz (290 K), the lowest mixer-chain NF of analysis 34, the as-built 100 us ramp."""
    kt0 = 10 * math.log10(1.380649e-23 * 290 / 1e-3)
    nf = CORNERS["nf_mixer_chain_db"]["lo"]
    floor = kt0 + nf + 10 * math.log10(1 / 100e-6)
    assert SV["reference_floor_dbm"] == pytest.approx(floor, abs=0.05)


# ---------------------------------------------------------------------------------------------- the effects by hand
def test_tune_line_worst_by_hand():
    """The worst spur of the tune line from the corner it names: TLV172 rejection 18 dB at 1 MHz (Fig. 6 p11) falling 20 dB per decade,
    less 7 dB; the gain 1 + R6 / R5 of the netlist; beta = Kv v_tune / fm; the sideband of a small index with range correlation
    beta |sin(pi fm tau)|; on the leakage (TX high less 40 dB)."""
    import netlist as N
    nl = N.read()
    g = 1 + N.ohms(nl.comps["R6"]["value"]) / N.ohms(nl.comps["R5"]["value"])
    c = ROWS["tune"]["corner"]
    f, v = c["f_hz"], c["v_v"]
    psrr = 18.0 - 20 * math.log10(f / 1e6) - 7.0
    beta = 149.6e6 * v * 10 ** (-psrr / 20) * g / f
    assert beta < 0.2                                                     # small index: J1 / J0 = b / 2 within 0.1 dB
    sb = 20 * math.log10(beta * abs(math.sin(math.pi * f * c["tau_s"])))
    spur = CORNERS["tx_dbm"]["hi"] - 40.0 + sb
    assert ROWS["tune"]["worst"] == pytest.approx(spur, abs=0.15)
    # the search found the worst spur: no tone at /10V in any case of paths.json gives a larger one by the same hand formula
    def hand(vv, ff):
        pp = 18.0 - 20 * math.log10(ff / 1e6) - 7.0
        b = 149.6e6 * vv * 10 ** (-pp / 20) * g / ff
        return CORNERS["tx_dbm"]["hi"] - 40.0 + 20 * math.log10(b * abs(math.sin(math.pi * ff * c["tau_s"])))
    tones = [(t["level_v"], t["f_hz"]) for cv in J("paths.json")["paths"]["10V"]["taps"]["/10V"]["cases"].values() for t in cv["tones"]]
    assert max(hand(vv, ff) for vv, ff in tones) == pytest.approx(spur, abs=0.01)
    # and the time-domain check agrees with the closed form
    assert abs(ROWS["tune"]["td_difference_db"]) < 0.1


def test_tone_at_10v_by_hand():
    """A tone at /10V is the converter's input current times the 12 V node's impedance times U21's rejection at that frequency."""
    rows = J("effects.json")["effects"]["tune"]["cases"]["ambient"]["rows"]
    r = max(rows, key=lambda x: x["v_ripple_v"])
    assert r["v_ripple_v"] == pytest.approx(r["i_input_a"] * r["z_node_ohm"] * 10 ** (r["u21_gain_db"] / 20), rel=1e-3)


def test_gain_block_am_by_hand():
    """AM: m = S v / 8.686 with S = 0.25 dB over 0.45 V (TRF37A73 Fig. 1 p6), each sideband m / 2 of the leakage (TX high less 40 dB)."""
    v = max(tap_worst("3V0", "Net-(U9-VCC)")[0], tap_worst("3V0", "Net-(U13-VCC)")[0])
    s = CORNERS["trf37a73_db_per_v"]["hi"]
    assert s == pytest.approx(0.25 / 0.45, abs=0.01)                       # the table's high end is the curve reading, rounded
    m = s * v / (20 / math.log(10))
    spur = CORNERS["tx_dbm"]["hi"] - 40.0 + 20 * math.log10(m / 2)
    assert ROWS["gain_blocks"]["worst"] == pytest.approx(spur, abs=0.05)
    assert abs(ROWS["gain_blocks"]["td_difference_db"]) < 0.1


def test_vco_pushing_by_hand():
    v, f, _c = tap_worst("3V0", "Net-(U10-VCC)")
    best = max(20 * math.log10(24e6 * v / ff * abs(math.sin(math.pi * ff * 10.0069e-9)))
               for vv, ff in [(v, f)])
    assert ROWS["vco"]["worst"] <= CORNERS["tx_dbm"]["hi"] - 40.0 + best + 0.5      # the search may find a lower tone with a larger 1/fm
    assert ROWS["vco"]["worst"] >= CORNERS["tx_dbm"]["hi"] - 40.0 + best - 0.01


def test_adc_supply_level_by_hand():
    """The worst ADC row: the ripple in dBFS against 1 V peak full scale (2 V p-p, LTC2292 p3) plus that row's full scale at the antenna
    port; the low-gain full scale differs from the typical by the receive-gain spread of analysis 33 (the IF gain moves too)."""
    c = ROWS["adc_supply"]["corner"]
    assert ROWS["adc_supply"]["worst"] == pytest.approx(20 * math.log10(c["v_ripple_v"] / 1.0) + c["p_fs_dbm"], abs=1e-6)
    assert c["f_out_hz"] == pytest.approx(abs(c["f_hz"] - round(c["f_hz"] / 5e6) * 5e6))      # folds at the 5 MSPS output rate


def test_ifamp_ltspice_mismatch_within_the_noise_gain_bound():
    """One section's supply error is at most an input-referred term times the noise gain 1 + R30 / R28 = 11; with the input and feedback
    resistors 1 % apart the two legs' noise gains differ by at most 4 / 11 (11.20 against 10.80): the LTspice difference must not exceed
    that fraction of the leg (it is smaller: part of the error is the output stage, not divided by the noise gain)."""
    import netlist as N
    nl = N.read()
    ng = 1 + N.ohms(nl.comps["R30"]["value"]) / N.ohms(nl.comps["R28"]["value"])
    assert ng == pytest.approx(11.0)
    p = 1 + 10 * 1.01 / 0.99
    n = 1 + 10 * 0.99 / 1.01
    frac = (p - n) / ng
    lt = ROWS["ifamp"]["ltspice_at_1p1mhz"]
    assert 0 < lt["diff"] <= frac * lt["leg"] * 1.05
    assert lt["cm"] == pytest.approx(lt["leg"], rel=0.02)


def test_buck_1v0_limit_by_hand():
    r = rail("1V0", "U30")
    hi = max(float(r[k]) for k in ("max_ambient_v", "max_local_typ_v", "max_local_worst_v"))
    assert ROWS["buck_1v0"]["lim"] == pytest.approx(2 * (1.05 - hi) * 1e3, abs=0.01)


def test_buck_ripple_by_hand():
    """The 1V0 ripple is at least the capacitive term dIL / (8 fsw C) of the typical point (ti-lmr51420 eq. 12, p18), dIL = Vout (VIN - Vout) /
    (VIN L fsw) with L = 33 uH (L5) at 12 V and 1.1 MHz, C the typical capacitance sources.json uses."""
    s = J("sources.json")["rails"]["1V0"]["cases"]["typ"]
    vout, vin, f = s["vout_v"], 12.0, 1.1e6
    di = vout * (vin - vout) / (vin * 33e-6 * f)
    pp_c = di / (8 * f * s["c_uf"] * 1e-6)
    assert ROWS["buck_1v0"]["typ"] * 1e-3 >= pp_c * 0.999
    assert ROWS["buck_1v0"]["typ"] * 1e-3 == pytest.approx(pp_c + di * s["esr_ohm"], rel=1e-3)


def test_supervisors_by_hand():
    for rid, part, rl, vit in (("sup_u50", "U50", "1V0", 0.84), ("sup_u51", "U51", "1V8", 1.67)):
        r = rail(rl, part)
        lo = min(float(r[k]) for k in ("min_ambient_v", "min_local_typ_v", "min_local_worst_v"))
        assert ROWS[rid]["lim"] == pytest.approx(vit * 1.015)
        assert ROWS[rid]["worst"] == pytest.approx(lo - ROWS[rid]["ripple_pk_v"])
        assert ROWS[rid]["worst"] > ROWS[rid]["lim"]


def test_digital_load_noise_by_hand():
    """The assumed largest step (300 mA) through the LD39200's fitted high-frequency output impedance (50 mV / 1.99 A, +20 %)."""
    assert ROWS["digital_3v3d"]["worst"] == pytest.approx(0.300 * 0.030 * 1e3, rel=1e-6)


def test_12v_node_second_method_agrees_at_one_node():
    """The nodal model's in-phase fundamentals against analysis 31's switching circuit at one node: the waveform's peak to peak holds
    harmonics the fundamental does not, so the model sits under the circuit, within 6.5 dB (a square-ish wave's peak to peak is up
    to pi / 2 of twice its fundamental, a triangle's pi^2 / 8)."""
    r = ROWS["node_12v"]
    assert -6.5 < r["ratio_model_to_sim_db"] < 0.5


def test_ldo_u23_dc_dominates():
    r = ROWS["ldo_u23"]
    assert r["worst_v_total"] - r["dc_worst_v"] == pytest.approx(r["worst"] * 1e-6)
    assert r["worst"] < 100.0                                                # microvolts: the 1V8 exceedance is the DC (P16)


def test_survey_rows_are_the_coverage_rows():
    cov = yaml.safe_load((A / "coverage.yaml").read_text())
    for row in cov["rows"]:
        for k in ("typ", "worst"):
            ref = (row.get("result") or {}).get(k, {}).get("data", "")
            if ref.startswith("sim/survey.json#rows."):
                key = ref.split("#rows.", 1)[1]
                cur = ROWS
                for part in key.split("."):
                    cur = cur[part]
                assert isinstance(cur, (int, float)), (row["id"], k)
