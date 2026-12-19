"""RFC-07 and RFC-09: TX leakage into the receive chain, each stage against its compression point, the isolation the receiver tolerates, and the
cascade's IIP3 and IIP2 with the leakage and a strong target (`brd-04` step 7).

Leakage source. The TX power is the SMA power (`cascade.quantities.sma`) when the coupler EM result is cached; until then it is the power at the
PA-output plane (before Z1), an upper bound of the SMA power (Z1's through loss is a loss), and every row says so in `plane`. The code picks up the SMA
power by itself when the cache exists. Isolation is the target set's 40 dB placeholder (`spec/targets.yaml`, status open: the user's antennas and
cable), the same for RX1 and RX2.

Levels along a receive chain are the stage figures of `models/receive.py`: typical = typical gains with the typical TX power; worst = the highest TX
power (the PA's high case, held at its typical P1dB as an estimate: Psat is unpublished, R17), the highest stage gains (LNA 16 dB maximum, gain block at -40 C, mixer's best reading) and the lowest
compression points. A compression point the sheet gives only as a typical value is used in both columns and the row is flagged.
PA off (/PA_EN low): the QPA9501 sheet and file give no disabled-state transmission (R15), so the PA-off level is a stated bound: the VCO signal into the
PA (cascade.pa_in) passes with 0 dB, then the same isolation. The PA's file is a powered measurement.
Leakage delay A-DELAY: the antenna-to-antenna and cable path is the user's (isolation placeholder); a stated assumption of 0.3 m (typical, 1.0 ns) and
3 m (worst, 10.0 ns) in free space. Beat = chirp slope (`inputs.chirp()['asbuilt']`) times the delay.
Strong target A-TARGET: radar equation with the placeholder antenna gain (`spec/targets.yaml`), the typical TX power, 100 m2 (20 dBsm) at 50 m: a
stated assumption, not a requirement. Receiver noise floor = kT at 290 K over the REQ-02 IF band top, plus the cascade's NF.
"""
from __future__ import annotations

import math
from typing import Any

from analysis.rf_chain import inputs as IN
from analysis.rf_chain.models import cascade as K
from analysis.rf_chain.models import common as C
from analysis.rf_chain.models import receive as R

SKY, TRF, ADL = R.SKY, R.TRF, R.ADL
LNA_IP1DB = {"typ": C.Ds(-4.0, SKY, 3, "Table 4 In-band 1 dB compression point at input, typ -4 dBm"), "min": C.Ds(-5.0, SKY, 3, "Table 4 IP1dB min -5 dBm")}
LNA_IIP3 = {"typ": C.Ds(7.0, SKY, 3, "Table 4 Third order input intercept point typ +7 dBm"), "min": C.Ds(5.0, SKY, 3, "Table 4 IIP3 min +5 dBm")}
LNA_ABSMAX = C.Ds(1.0, SKY, 2, "Table 2 Absolute Maximum Ratings: RF input power, LNA enabled, +1 dBm")
GB_OP1DB = {"typ": C.Ds(9.5, TRF, 6, "Figure 4 OP1dB vs frequency at 5.8 GHz: -40 C 9.8, 85 C 9.2 dBm (the 25 C curve stops at 5.3 GHz): mean of the two", "curve"),
            "min": C.Ds(8.5, TRF, 6, "Figure 4 OP1dB vs frequency, 85 C curve, band minimum over 5.6 to 5.9 GHz: 9.0 dBm at 5.8 GHz falling to 8.5 dBm at 5.9 GHz (page rendered at 200 dpi), +-0.3 dB", "curve")}
GB_OIP3 = {"typ": C.Ds(19.9, TRF, 6, "Figure 6 OIP3 vs frequency, 25 C curve at 5.8 GHz, +-0.3 dB", "curve"), "min": C.Ds(19.5, TRF, 6, "Figure 6, 85 C curve at 5.8 GHz", "curve")}
GB_ABSMAX = C.Ds(10.0, TRF, 4, "6.1 Absolute Maximum Ratings: Input Power 10 dBm")
MIX_IP1DB = C.Ds(13.0, ADL, 4, "Table 1 Input 1 dB Compression Point 13 dBm, fRF = 5500 MHz column (typical only, no minimum)")
MIX_IIP3 = C.Ds(23.0, ADL, 4, "Table 1 Input Third Order Intercept 23 dBm, fRF = 5500 MHz column (typical only)")
# source_kind: curve. ADL5802 PDF p18 Figure 57 (Input IP3 vs VSET, left axis; the figure is measured at the sheet's Figure 54 to 59 conditions, VSET swept): 15.0 dBm at VSET 2 V (the lowest of the 2 to 5 V span), 23 dBm at 5 V,
# page rendered at 300 dpi, +-0.5 dB. The board's VSET voltage is unknown (R11), so the worst case reads the span minimum, as gain and NF do.
MIX_IIP3_SPAN_MIN = C.Ds(15.0, ADL, 18, "Figure 57 Input IP3 vs VSET, value at VSET 2 V (lowest of the 2 to 5 V span), +-0.5 dB", "curve")
# Figure 57 is at 5500 MHz (the Table 1 column). Figure 56 (same page, IP3 vs RF frequency, VSET 4.8 V) falls above 5.5 GHz: at 5500 MHz the +25 C curve reads 22.7 dBm; at 5900 MHz
# the -40 C curve reads about 19.5 dBm (the lowest), the +25 C and +85 C curves about 21 dBm. The worst case (band edge 5.9 GHz, coldest) takes the 3.2 dB between the 25 C value at 5.5 GHz and the
# lowest curve at 5.9 GHz, +-0.5 dB (page rendered at 200 dpi and read). It assumes the roll-off is the same at VSET 2 V as at 4.8 V (the sheet gives no frequency curve at 2 V).
MIX_IIP3_ROLL_DB = C.Ds(3.2, ADL, 18, "Figure 56 Input IP3 vs RF frequency: 25 C at 5500 MHz 22.7 dBm to the -40 C curve at 5900 MHz 19.5 dBm, +-0.5 dB", "curve")
MIX_IIP3_WORST = MIX_IIP3_SPAN_MIN.value - MIX_IIP3_ROLL_DB.value
MIX_IIP2 = C.Ds(35.0, ADL, 4, "Table 1 Input Second Order Intercept 35 dBm, fRF = 5500 MHz column (typical only)")
MIX_ABSMAX = C.Ds(20.0, ADL, 5, "Table 2 Absolute Maximum Ratings: RF Input Power 20 dBm")
DELAY_M = {"typ": 0.3, "worst": 3.0}                    # A-DELAY, metres of free-space path
C_LIGHT = 299_792_458.0
TARGET = {"sigma_m2": 100.0, "range_m": 50.0}           # A-TARGET
LAMBDA_M = C_LIGHT / 5.8e9


def tx_power(cas: dict) -> dict:
    """TX power the leakage starts from: SMA if the EM result is cached, else the PA-output plane (upper bound)."""
    q = cas["quantities"]
    if q.get("sma") is not None:
        s, plane = q["sma"], "SMA U15"
    else:
        s, plane = q["pa_out"], "PA-output plane (EM run not cached: the SMA power is lower by Z1's through loss)"
    return {"plane": plane, "at_sma": q.get("sma") is not None, "typ": s["nominal_vented_5p8"], "high": s["corner_max"]["value"], "low": s["corner_min"]["value"]}


def chain(name: str, p_tx: float, iso_db: float, gains: str) -> dict:
    """Levels (dBm) along one receive chain for a TX power and an isolation; `gains` = 'typ' | 'max'."""
    st = [list(s) for s in R.channel(name, "typ", "vented")["stages"]]
    g = [s[1] for s in st]
    if gains == "max":
        g[1], g[3], g[7] = R.LNA["gain"][2], max(R.GB["gain_t"].values()), R.MIX["gain"][2]
    p_sma = p_tx - iso_db
    p_lna_in = p_sma + g[0]
    p_lna_out = p_lna_in + g[1]
    p_gb_in = p_lna_out + g[2]
    p_gb_out = p_gb_in + g[3]
    p_mix_in = p_gb_out + g[4] + g[5] + g[6]
    return {"sma": p_sma, "lna_in": p_lna_in, "gb_in": p_gb_in, "gb_out": p_gb_out, "mix_in": p_mix_in, "mix_out": p_mix_in + g[7], "g": g, "g_to_lna_in": g[0],
            "g_to_gb_in": g[0] + g[1] + g[2], "g_to_mix_in": g[0] + g[1] + g[2] + g[3] + g[4] + g[5] + g[6]}


def radar_target_dbm(p_tx_dbm: float, gain_dbi: float) -> float:
    four_pi3 = (4 * math.pi) ** 3
    return (p_tx_dbm + 2 * gain_dbi + 20 * math.log10(LAMBDA_M) + 10 * math.log10(TARGET["sigma_m2"]) - 10 * math.log10(four_pi3) - 40 * math.log10(TARGET["range_m"]))


def casc_iip3(iips: list[tuple[float, float]]) -> float:
    """Input-referred IIP3 (dBm) of a cascade of (IIP3 of the stage referred to its own input, dBm; gain ahead of it, dB), 1/IIP3 = sum(G/IIP3_i) in mW."""
    inv = sum(10 ** (g / 10) / 10 ** (p / 10) for p, g in iips)
    return -10 * math.log10(inv)


def analyse(cas: dict, rx: dict) -> dict[str, Any]:
    tx = tx_power(cas)
    ph = IN.isolation_placeholder()
    iso = float(ph["tx_rx_isolation_db"]["value"])
    ant = float(IN._load(IN.ROOT / "spec" / "targets.yaml")["performance"]["antenna_gain_dbi"]["value"])
    chirp = IN.chirp()["asbuilt"]
    t = IN._load(IN.ROOT / "spec" / "targets.yaml")
    if_max_hz = float(next(sec["if_max_hz"]["value"] for sec in t.values() if isinstance(sec, dict) and "if_max_hz" in sec))
    out: dict[str, Any] = {"tx": tx, "isolation_db": iso, "channels": {}, "assumptions": {"A-DELAY_m": DELAY_M, "A-TARGET": TARGET}, "if_max_hz": if_max_hz}
    for name in R.CH:
        typ = chain(name, tx["typ"], iso, "typ")
        hi = chain(name, tx["high"], iso, "max")
        # isolation the receiver needs: the lowest isolation that keeps each stage at or below its compression point (highest TX, highest gains, lowest compression)
        need = {"lna_in": tx["high"] + hi["g_to_lna_in"] - LNA_IP1DB["min"].value,
                "gb_out": tx["high"] + hi["g_to_gb_in"] + hi["g"][3] - GB_OP1DB["min"].value,
                "mix_in": tx["high"] + hi["g_to_mix_in"] - MIX_IP1DB.value}
        need_typ = {"lna_in": tx["typ"] + typ["g_to_lna_in"] - LNA_IP1DB["typ"].value,
                    "gb_out": tx["typ"] + typ["g_to_gb_in"] + typ["g"][3] - GB_OP1DB["typ"].value,
                    "mix_in": tx["typ"] + typ["g_to_mix_in"] - MIX_IP1DB.value}
        # PA off
        off_typ = cas["quantities"]["pa_in"]["nominal_vented_5p8"] - iso + typ["g_to_lna_in"]
        off_hi = cas["quantities"]["pa_in"]["corner_max"]["value"] - iso + hi["g_to_lna_in"]
        # linearity
        ip3_typ = casc_iip3([(LNA_IIP3["typ"].value, typ["g"][0]),
                             (GB_OIP3["typ"].value - typ["g"][3], typ["g"][0] + typ["g"][1] + typ["g"][2]),
                             (MIX_IIP3.value, typ["g_to_mix_in"])])
        ip3_w = casc_iip3([(LNA_IIP3["min"].value, hi["g"][0]), (GB_OIP3["min"].value - hi["g"][3], hi["g"][0] + hi["g"][1] + hi["g"][2]), (MIX_IIP3_WORST, hi["g_to_mix_in"])])
        ip2_typ, ip2_w = MIX_IIP2.value - typ["g_to_mix_in"], MIX_IIP2.value - hi["g_to_mix_in"]
        tgt = radar_target_dbm(tx["typ"], ant)
        nf_t, nf_w = rx["channels"][name]["typ"]["vented"]["nf_db"], rx["channels"][name]["worst"]["nf_db"]
        floor = -174.0 + 10 * math.log10(if_max_hz)
        pl_t, pl_h = typ["sma"], hi["sma"]
        out["channels"][name] = {
            "typ": typ, "high": hi, "need_db": need, "need_typ_db": need_typ,
            "pa_off_lna_in_typ_dbm": off_typ, "pa_off_lna_in_high_dbm": off_hi,
            "iip3_typ_dbm": ip3_typ, "iip3_worst_dbm": ip3_w, "iip2_typ_dbm": ip2_typ, "iip2_worst_dbm": ip2_w,
            "target_dbm": tgt, "floor_typ_dbm": floor + nf_t, "floor_worst_dbm": floor + nf_w,
            "im3_typ_dbm": 2 * pl_t + tgt - 2 * ip3_typ, "im3_worst_dbm": 2 * pl_h + tgt - 2 * ip3_w,
            "im2_typ_dbm": pl_t + tgt - ip2_typ, "im2_worst_dbm": pl_h + tgt - ip2_w}
    slope = chirp["slope_hz_per_s"]
    out["delay"] = {k: {"path_m": d, "delay_s": d / C_LIGHT, "beat_hz": slope * d / C_LIGHT} for k, d in DELAY_M.items()}
    out["slope_hz_per_s"] = slope
    out["chirp"] = {"bandwidth_mhz": chirp["bandwidth_mhz"], "ramp_us": chirp["ramp_us"]}
    out["limits"] = {"lna_ip1db": LNA_IP1DB["min"].value, "lna_absmax": LNA_ABSMAX.value, "gb_op1db": GB_OP1DB["min"].value, "gb_absmax": GB_ABSMAX.value,
                     "mix_ip1db": MIX_IP1DB.value, "mix_absmax": MIX_ABSMAX.value}
    return out
