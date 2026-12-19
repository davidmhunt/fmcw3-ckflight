"""RFC-05 and RFC-11: RX1 and RX2 from the SMA to the mixer's IF output, and the isolation between them (`brd-04` step 6).

    RX1: P1 -> C48 (0.5 pF shunt) -> U11 SKY65404-31 -> C46 -> U9 TRF37A73 (L1 bias) -> C42 -> balun U27 -> legs -> C111/C112 -> U29 RF2+/RF2-
    RX2: P2 -> C57 (0.5 pF shunt) -> U16            -> C55 -> U13             (L3)      -> C52 -> balun U28 -> legs -> C113/C114 -> U29 RF1+/RF1-
    (the netlist crosses the channels: RX1 enters the mixer's channel 2, RX2 its channel 1; the IF pair of RX2 is IF1.)

Gain and noise figure are a Friis cascade of the stage figures (gain, NF) with the loss stages computed from the files and the layout. Two sheet figures
already contain parts that this board fits, so they are NOT charged again (brd-04 review round 1):
  * SKY65404-31 p2 "requires only a shunt capacitor match at the RF input" and p5 Figure 10 puts C3 = 0.5 pF at RF_IN: Table 4 gain, NF and return loss include that
    shunt, so C48 and C57 (0.5 pF) are part of the LNA's specified match, not a mismatch stage (A2).
  * ADL5802 p4 footnote 16: the 5500 MHz conversion gain includes "RF and LO port transformers (5400BL15B050), and PCB loss" (and p18's header says the input and
    output baluns' insertion loss is in the gain): the balun U27/U28 loss is not subtracted on top of the -3 dB (A4a). What this board adds is the leg mismatch
    (layout lines about 29 ohm into a 25 ohm a leg, R23: the file's loss with the layout legs less its loss with ideal legs) and the leg lines' own loss.
The DC blocks are assumed (no file). Input match at the SMA: the layout line and the LNA's own return loss with its shunt (10 dB typ, 6 dB max, sheet p3 Table 4).
Stages without a vendor S-parameter file (SKY65404-31, TRF37A73 beyond its S2P, ADL5802, the DC blocks, the SMA) are behavioural from their
sheets and flagged (R24). Temperatures: tables are read at the local temperature clamped to the sheet's range (`common.eval_t`); a part beyond
it is read at the edge and flagged (T9, P9).
Mixer: conversion gain and noise figure at VSET 4.8 V (Table 1, p4) typical; over the VSET span 2 to 5 V (R11, R12) the figures of p18 and p19
(read from the rendered graphs, `MIX_GAIN_DS`, `MIX_NF_DS`) give the bounds below. The VSET pin voltage itself is not known (`bias.py`, R11), so the whole span is a bound, not a case.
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
# source_kind: curve, TRF37A73 PDF p6 Figure 2 (gain vs frequency, temperature curves, VCC 3.3 V, Pin -10 dBm) and p7 Figure 8 (NF vs frequency, temperature
# curves, VCC 3.3 V); the pages rendered at 400 dpi and read at 5.8 GHz, +-0.1 dB (gain), +-0.1 dB (NF).
GB_GAIN_T_DS = {-40.0: C.Ds(11.2, TRF, 6, "Figure 2 gain vs frequency, -40 C curve at 5.8 GHz", "curve"), 25.0: C.Ds(10.7, TRF, 6, "Figure 2, 25 C curve at 5.8 GHz", "curve"),
                85.0: C.Ds(10.1, TRF, 6, "Figure 2, 85 C curve at 5.8 GHz", "curve")}
GB_NF_DS = (C.Ds(5.7, TRF, 7, "Figure 8 NF vs frequency, 25 C curve at 5.8 GHz", "curve"), C.Ds(5.2, TRF, 7, "Figure 8, -40 C curve at 5.8 GHz (lowest)", "curve"),
            C.Ds(6.3, TRF, 7, "Figure 8, 85 C curve at 5.8 GHz (highest)", "curve"))
GB = {"gain_t": {k: d.value for k, d in GB_GAIN_T_DS.items()}, "gain_typ": GB_GAIN_T_DS[25.0], "nf": (GB_NF_DS[0], GB_NF_DS[1].value, GB_NF_DS[2].value)}
GB_RANGE_C = (-40.0, 85.0)                          # the graph's temperatures (the part is rated to 125 C, but the gain curve stops at 85 C)
# source_kind: curve. ADL5802 PDF p18, pages rendered at 300 dpi: Figure 55 (gain vs VSET, 25 C, 5.8 GHz): -2.55 dB at 2 V, -2.1 dB at 3 V (best), -3.3 dB at 5 V (worst);
# Figure 54 (gain vs RF frequency, VSET 4.8 V) at 5.8 GHz: -1.35 dB on the -40 C curve (best), -2.85 dB on the 25 C curve, -2.2 dB on the 85 C curve;
# Figure 57 (NF vs VSET, right axis): 13.5 dB at 2 V (lowest at 25 C), 19.2 dB at 5 V (highest); p19 Figure 61 (NF vs RF frequency, VSET 2 V): 11.6 dB at -40 C.
MIX_GAIN_DS = {"worst": C.Ds(-3.3, ADL, 18, "Figure 55 gain vs VSET, value at VSET 5 V (lowest of the 2 to 5 V span), +-0.1 dB", "curve"),
               "best": C.Ds(-1.35, ADL, 18, "Figure 54 gain vs RF frequency, -40 C curve at 5.8 GHz (highest over temperature), +-0.1 dB", "curve")}
MIX_NF_DS = {"worst": C.Ds(19.2, ADL, 18, "Figure 57 NF vs VSET, right axis, value at VSET 5 V (highest of the span), +-0.3 dB", "curve"),
             "best": C.Ds(11.6, ADL, 19, "Figure 61 NF vs RF frequency, VSET 2 V, -40 C curve (lowest over temperature), +-0.3 dB", "curve")}
# ADL5802 Table 1 (p4) SSB NF 14 dB (5500 MHz column, VSET 4.8 V) and p18 Figure 57 at the same VSET read about 18.7 dB: the sheet conflicts with itself. The typical takes the
# printed table; the worst takes the curve (19.2 dB at VSET 5 V, the top of the span). source_kind: curve, page rendered at 130 dpi, right axis, +-0.4 dB.
MIX_NF_FIG57_4P8 = C.Ds(18.7, ADL, 18, "Figure 57 NF vs VSET, right axis, at VSET 4.8 V (the Table 1 condition), +-0.4 dB", "curve")
MIX = {"gain": (C.Ds(-3.0, ADL, 4, "Table 1 Power Conversion Gain -3 dB, fRF = 5500 MHz column, VSET 4.8 V, LO 0 dBm"), MIX_GAIN_DS["worst"].value, MIX_GAIN_DS["best"].value),
       "nf": (C.Ds(14.0, ADL, 4, "Table 1 SSB Noise Figure 14 dB, same column"), MIX_NF_DS["best"].value, MIX_NF_DS["worst"].value),
       "chan_iso": C.Ds(33.0, ADL, 4, "Table 1 RFI1 to RFI2 Channel Isolation 33 dBc typ, fRF = 5500 MHz column (no minimum)"),
       "vset_span_v": (2.0, 5.0), "vset_note": "limits re-read from the datasheet PDF: gain Figures 54 and 55 (p18), NF Figure 57 (p18) and Figure 61 (p19), +-0.3 dB; source_kind curve"}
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
    """Return loss at the SMA: the layout line and the LNA's own return loss with its 0.5 pF shunt (Table 4 includes the shunt, so C48/C57 are not a stage).
    A single reflection behind a line of known loss has no phase dependence at the SMA; the phase is still searched on the final quantity for the 'worst'."""
    pre = C.seg_2port(ch["n_lna_in"])
    gl = 10 ** (-rl_lna_db / 20)

    def gin(g):
        return pre[0, 0] + pre[0, 1] * pre[1, 0] * g / (1 - pre[1, 1] * g)

    worst, ph = C.gen_phase_search(lambda g: abs(gin(g)), [gl], n_grid=24, want="max")
    typ = math.sqrt(abs(pre[0, 0]) ** 2 + abs(pre[0, 1] * pre[1, 0] * gl) ** 2)
    return {"typ_rl_db": -C.db(typ), "worst_rl_db": -C.db(worst), "worst_phase_deg": ph[0]}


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
    lines = {k: C.seg(ch[k])["loss_db"] for k in ("n_lna_in", "n_lna_out", "n_gb_in", "n_gb_out", "n_bal_in")}
    bt = balun_transfer(f_ghz, ch["legs"], with_legs=legs)
    leg_lines = sum(C.seg(n)["loss_db"] for n in ch["legs"]) / 2
    # the sheet's gain already has the balun's loss with the eval board's legs: this board's cost is the extra from its legs (R23) and the leg lines
    bal_extra = max(0.0, bt["il_db"] - balun_transfer(f_ghz, ch["legs"], with_legs=False)["il_db"]) + (leg_lines if legs else 0.0)
    stages = [("line", -lines["n_lna_in"], lines["n_lna_in"]), ("LNA incl. 0.5 pF shunt", lna_g, lna_nf),
              ("line+DCB", -(lines["n_lna_out"] + lines["n_gb_in"] + dcb), lines["n_lna_out"] + lines["n_gb_in"] + dcb), ("gain block", gb_g, gb_nf),
              ("line+DCB", -(lines["n_gb_out"] + lines["n_bal_in"] + dcb), lines["n_gb_out"] + lines["n_bal_in"] + dcb),
              ("balun legs (balun loss in the mixer gain)", -bal_extra, bal_extra),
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
