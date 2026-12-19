"""RFC-05 and RFC-11: RX1 and RX2 from the SMA to the mixer's IF output, and the isolation between them (`brd-04` step 6).

    RX1: P1 -> C48 (0.5 pF shunt) -> U11 SKY65404-31 -> C46 -> U9 TRF37A73 (L1 bias) -> C42 -> balun U27 -> legs -> C111/C112 -> U29 RF2+/RF2-
    RX2: P2 -> C57 (0.5 pF shunt) -> U16            -> C55 -> U13             (L3)      -> C52 -> balun U28 -> legs -> C113/C114 -> U29 RF1+/RF1-
    (the netlist crosses the channels: RX1 enters the mixer's channel 2, RX2 its channel 1; the IF pair of RX2 is IF1.)

Gain and noise figure are a Friis cascade of the stage figures (gain, NF) with the loss stages computed from the files: the balun's three-port
Johanson file terminated in the mixer's 25 ohm a leg through each leg's layout line (R23), the 0.5 pF shunt by its admittance, the DC blocks
assumed (no file). Input match at the SMA: the shunt C, the layout line and the LNA's own return loss (10 dB typ, 6 dB max, sheet p3) at an
unknown phase, found by searching the phase on the final quantity (return loss at the SMA).
Stages without a vendor S-parameter file (SKY65404-31, TRF37A73 beyond its S2P, ADL5802, the DC blocks, the SMA) are behavioural from their
sheets and flagged (R24). Temperatures: tables are read at the local temperature clamped to the sheet's range (`common.eval_t`); a part beyond
it is read at the edge and flagged (T9, P9).
Mixer: conversion gain and noise figure at VSET 4.8 V (Table 1, p4) typical; over the VSET span 2 to 5 V (R11, R12) the figures of p18 and p19
(read from graphs) give the bounds below. The VSET pin voltage itself is not known (`bias.py`, R11), so the whole span is a bound, not a case.
RFC-11: the sheet's RFI1-to-RFI2 channel isolation (typical only, one column); the LNAs' reverse isolation is in the same row's note.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from analysis.rf_chain import inputs as IN
from analysis.rf_chain.models import common as C

SKY, TRF, ADL, JOH = "skyworks-sky65404-datasheet", "ti-trf37a73-datasheet", "adi-adl5802-datasheet", "johanson-5400bl15b0050001e-datasheet"
BALUN_FILE = "datasheets/files/johanson/5400bl15b050.s3p"
LNA = {"gain": (C.Ds(13.0, SKY, 3, "Table 4 (4900-5900 MHz) Gain typ 13 dB"), 11.0, 16.0), "nf": (C.Ds(1.0, SKY, 3, "Table 4 Noise figure typ 1.0 dB"), 0.8, 1.5),
       "rl": (C.Ds(10.0, SKY, 3, "Table 4 Input/output return loss typ -10 dB"), 6.0), "s12": (C.Ds(-26.0, SKY, 3, "Table 4 Reverse isolation S12 typ -26 dB (max -20)"), -20.0)}
LNA_RANGE_C = (-40.0, 85.0)                         # operating range of the sheet; no gain-against-temperature numbers are used (the min and max columns bound it)
GB = {"gain_t": {-40.0: 11.2, 25.0: 10.8, 85.0: 10.1}, "gain_typ": C.Ds(10.8, TRF, 6, "Fig. 2 gain vs temperature, 3.3 V, read at 5.8 GHz (+-0.2 dB)"),
      "nf": (C.Ds(5.7, TRF, 7, "Fig. 7 NF vs frequency, 25 C, 3.3 V, read at 5.8 GHz (+-0.2 dB)"), 5.1, 6.3)}
GB_RANGE_C = (-40.0, 85.0)                          # the graph's temperatures (the part is rated to 125 C, but the gain curve stops at 85 C)
MIX = {"gain": (C.Ds(-3.0, ADL, 4, "Table 1 Power Conversion Gain -3 dB, 5.8 GHz column, VSET 4.8 V, LO 0 dBm"), -3.5, -0.7),
       "nf": (C.Ds(14.0, ADL, 4, "Table 1 SSB Noise Figure 14 dB, same column"), 12.6, 19.2),
       "chan_iso": C.Ds(33.0, ADL, 4, "Table 1 RFI1 to RFI2 Channel Isolation 33 dBc typ, 5.8 GHz column (no minimum)"),
       "vset_span_v": (2.0, 5.0), "vset_note": "min and max read from Fig. 54, 55 (gain, p18) and Fig. 57 (NF vs VSET, p18) by an earlier reading, +-0.5 dB: to be re-read by the audit"}
MIX_RANGE_C = (-40.0, 85.0)
DCB = {"typ": 0.1, "worst": 0.18}                   # dB per block pair, ASSUMED (no file for the 0402 C0G parts)
LEG_REF_OHM = 25.0                                  # the mixer's RF port, 50 ohm differential, taken as 25 ohm a leg (R23; the Johanson file S22 0.41 shows the legs are not 50 ohm)
CH = {"RX1": dict(sma="P1", shunt="C48", cshunt_f=0.5e-12, lna="U11", gb="U9", balun="U27", n_lna_in="Net-(U11-RF_IN)", n_lna_out="Net-(U11-RF_OUT)",
                  n_gb_in="Net-(U9-RFIN)", n_gb_out="Net-(U9-RFOUT)", n_bal_in="/RF1", legs=("Net-(U27-OUTP)", "Net-(U27-OUTN)"), mixer_legs=("Net-(U29-RF2+)", "Net-(U29-RF2-)")),
      "RX2": dict(sma="P2", shunt="C57", cshunt_f=0.5e-12, lna="U16", gb="U13", balun="U28", n_lna_in="Net-(U16-RF_IN)", n_lna_out="Net-(U16-RF_OUT)",
                  n_gb_in="Net-(U13-RFIN)", n_gb_out="Net-(U13-RFOUT)", n_bal_in="/RF2", legs=("Net-(U28-OUTP)", "Net-(U28-OUTN)"), mixer_legs=("Net-(U29-RF1+)", "Net-(U29-RF1-)"))}
_B: dict = {}


def balun_s(f_ghz: float) -> np.ndarray:
    if "S" not in _B:
        _B["f"], _B["S"] = C.read_touchstone(BALUN_FILE)
    return C.at(_B["f"], _B["S"], f_ghz)


def leg_gamma(z0: float, theta_deg: float, zl: float = LEG_REF_OHM, zref: float = 50.0) -> complex:
    """Reflection (against `zref`) of the load `zl` seen through a lossless line z0, theta, as the balun port sees it."""
    t = math.tan(math.radians(theta_deg))
    zin = z0 * (zl + 1j * z0 * t) / (z0 + 1j * zl * t)
    return (zin - zref) / (zin + zref)


def balun_transfer(f_ghz: float, legs: tuple[str, str], with_legs: bool = True) -> dict:
    """Power transfer (dB, negative) from the balun's unbalanced port into the two mixer legs, and the input reflection, from the 3-port file."""
    S = balun_s(f_ghz)
    gl = []
    for n in legs:
        s = C.seg(n)
        z = np.mean(s["z_range"]) if s["z_range"] else 50.0
        gl.append(leg_gamma(z, s["phase_deg"] * f_ghz / 5.8) if with_legs else (LEG_REF_OHM - 50) / (LEG_REF_OHM + 50))
    G = np.diag([0, *gl])
    a1 = np.array([1, 0, 0], complex)
    b = np.linalg.solve(np.eye(3) - S @ G, S @ a1)
    p_load = sum(abs(b[i + 1]) ** 2 * (1 - abs(gl[i]) ** 2) for i in range(2))
    return {"il_db": -10 * math.log10(p_load), "s11": b[0], "gamma_legs": [complex(g) for g in gl]}


def input_match(ch: dict, f_ghz: float, rl_lna_db: float) -> dict:
    """Return loss at the SMA: shunt C, layout line, LNA return loss at an unknown phase (power-averaged = typical; searched = worst)."""
    y = 1j * 2 * math.pi * f_ghz * 1e9 * ch["cshunt_f"] * 50.0
    shunt = np.array([[-y / (2 + y), 2 / (2 + y)], [2 / (2 + y), -y / (2 + y)]])
    pre = C.cascade(shunt, C.seg_2port(ch["n_lna_in"]))
    gl = 10 ** (-rl_lna_db / 20)

    def gin(g):
        return pre[0, 0] + pre[0, 1] * pre[1, 0] * g / (1 - pre[1, 1] * g)

    worst, ph = C.gen_phase_search(lambda g: abs(gin(g)), [gl], n_grid=24, want="max")
    typ = math.sqrt(abs(pre[0, 0]) ** 2 + abs(pre[0, 1] * pre[1, 0] * gl) ** 2)
    return {"typ_rl_db": -C.db(typ), "worst_rl_db": -C.db(worst), "worst_phase_deg": ph[0], "shunt_loss_db": -10 * math.log10(abs(pre[1, 0]) ** 2 / max(1e-9, 1))}


def friis(stages: list[tuple[str, float, float]]) -> tuple[float, float]:
    """Total gain (dB) and noise figure (dB) of a cascade of (name, gain_db, nf_db)."""
    g_lin, f_tot = 1.0, 1.0
    for _, g, nf in stages:
        f_tot += (10 ** (nf / 10) - 1) / g_lin
        g_lin *= 10 ** (g / 10)
    return 10 * math.log10(g_lin), 10 * math.log10(f_tot)


def channel(name: str, level: str, case: str, f_ghz: float = 5.8, legs: bool = True) -> dict:
    """One channel's SMA-to-mixer-output gain and NF at a level ('typ' | 'worst') and thermal case; `worst` = lowest gain, highest NF, extremes together."""
    ch = CH[name]
    w = level == "worst"
    tl, tg, tm = (C.eval_t(ch["lna"], case, *LNA_RANGE_C), C.eval_t(ch["gb"], case, *GB_RANGE_C), C.eval_t("U29", case, *MIX_RANGE_C))
    lna_g, lna_nf = (LNA["gain"][1], LNA["nf"][2]) if w else (LNA["gain"][0].value, LNA["nf"][0].value)
    gb_g = C.interp_t(GB["gain_t"], tg["t_eval_c"]) - (0.2 if w else 0.0)             # -0.2 dB: the graph's reading uncertainty, on the worst case only
    gb_nf = GB["nf"][2] if w else GB["nf"][0].value
    mx_g, mx_nf = (MIX["gain"][1], MIX["nf"][2]) if w else (MIX["gain"][0].value, MIX["nf"][0].value)
    dcb = DCB["worst" if w else "typ"]
    s_shunt = input_match(ch, f_ghz, LNA["rl"][1] if w else LNA["rl"][0].value)
    y = 2 * math.pi * f_ghz * 1e9 * ch["cshunt_f"] * 50.0
    shunt_loss = 10 * math.log10(1 + (y / 2) ** 2)                                    # mismatch loss of a shunt susceptance in 50 ohm
    lines = {k: C.seg(ch[k])["loss_db"] for k in ("n_lna_in", "n_lna_out", "n_gb_in", "n_gb_out", "n_bal_in")}
    bt = balun_transfer(f_ghz, ch["legs"], with_legs=legs)
    leg_lines = sum(C.seg(n)["loss_db"] for n in ch["legs"]) / 2
    stages = [("shunt+line", -(shunt_loss + lines["n_lna_in"]), shunt_loss + lines["n_lna_in"]), ("LNA", lna_g, lna_nf),
              ("line+DCB", -(lines["n_lna_out"] + lines["n_gb_in"] + dcb), lines["n_lna_out"] + lines["n_gb_in"] + dcb), ("gain block", gb_g, gb_nf),
              ("line+DCB", -(lines["n_gb_out"] + lines["n_bal_in"] + dcb), lines["n_gb_out"] + lines["n_bal_in"] + dcb),
              ("balun+legs", -(bt["il_db"] + (leg_lines if legs else 0.0)), bt["il_db"] + (leg_lines if legs else 0.0)),
              ("DCB", -dcb, dcb), ("mixer", mx_g, mx_nf)]
    g, nf = friis(stages)
    return {"channel": name, "level": level, "case": case, "f_ghz": f_ghz, "gain_db": g, "nf_db": nf, "stages": stages, "balun": bt, "match": s_shunt,
            "temps": {"lna": tl, "gain_block": tg, "mixer": tm}, "beyond": [t["ref"] for t in (tl, tg, tm) if t["beyond"]]}


def analyse() -> dict[str, Any]:
    out: dict[str, Any] = {"channels": {}, "assumptions": {"dcb_db": DCB, "leg_ref_ohm": LEG_REF_OHM}}
    for name in CH:
        d: dict[str, Any] = {"typ": {c: channel(name, "typ", c) for c in ("vented", "still", "hot")}}
        d["worst"] = channel(name, "worst", "hot")
        d["worst_f"] = max((channel(name, "worst", "hot", f) for f in C.BAND_GHZ), key=lambda x: x["nf_db"])
        d["worst_gain_f"] = min((channel(name, "worst", "hot", f) for f in C.BAND_GHZ), key=lambda x: x["gain_db"])
        d["typ_noleg"] = channel(name, "typ", "vented", legs=False)
        d["leg_delta_db"] = d["typ"]["vented"]["gain_db"] - d["typ_noleg"]["gain_db"]
        d["match"] = {"typ_rl_db": min(input_match(CH[name], f, LNA["rl"][0].value)["typ_rl_db"] for f in C.BAND_GHZ),
                      "worst_rl_db": min(input_match(CH[name], f, LNA["rl"][1])["worst_rl_db"] for f in C.BAND_GHZ)}
        out["channels"][name] = d
    out["isolation"] = {"mixer_db": MIX["chan_iso"].value, "lna_s12_db": (LNA["s12"][0].value, LNA["s12"][1]), "src": MIX["chan_iso"].src}
    out["mixer"] = {"gain": MIX["gain"][1:], "nf": MIX["nf"][1:], "vset_span_v": MIX["vset_span_v"], "note": MIX["vset_note"]}
    return out
