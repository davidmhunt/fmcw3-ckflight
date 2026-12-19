"""RFC-12: second and third harmonic at the SMA, from the VCO through the chain at those frequencies (`brd-04` step 9, R9, R17).

Sources and what each sheet gives:
  VCO U10   2nd -15 dBc, 3rd -30 dBc, typical only (HMC431LP4 p1 Electrical Specifications); no minimum, no maximum.
  Pad U12   YAT-3A+ (p2): attenuation 2.5 to 3.5 dB over 5 to 15 GHz (covers 11.6 GHz, ceiling uses the 2.5 dB minimum) and 2.5 to 3.8 dB (typ 3.11) over 15 to 18 GHz
            (covers 17.4 GHz, so the pad is NOT the reason the third harmonic is missing).
  PA U14    the QPA9501 sheet gives no harmonic output (R17) and its file stops at 8.5 GHz: its gain at 11.6 GHz is not on file. Its curve (p5) is falling
            at 7.8 GHz, so the file's gain at its last point (8.5 GHz) is used as a CEILING for 11.6 GHz, never as a value. The PA's own harmonic
            generation is unpublished: the row is flagged as a floor-less bound, "missing" for the PA part.
  Star R9, R11, R12 and DC block: resistive and 0.1 dB, taken frequency-independent (stated), the coupler Z1 and SMA U15 at harmonic frequencies: not on
            file (the EM model covers 5.6 to 5.9 GHz only): no loss is subtracted (a ceiling).
The second harmonic is a CEILING for the VCO-sourced part at the PA-output plane (brd-04 review round 1 A10): the pad at its 2.5 dB minimum, the star resistors 1 % low, no DC
block loss (the assumed 0.1 dB removed), the PA gain at the file's end and the VCO harmonic and level at their TYPICAL values: the sheet publishes no maximum for either, so the
ceiling is a ceiling only under that flagged assumption (R17). The third harmonic (17.4 GHz) is "missing": the PA's gain there is not on file (its file ends at 8.5 GHz). Emission limits are `brd-10`.
"""
from __future__ import annotations

from typing import Any

from analysis.rf_chain.models import cascade as K
from analysis.rf_chain.models import common as C

VCO_H = {2: C.Ds(-15.0, K.VCO, 1, "Electrical Specifications Harmonics 2nd -15 dBc typ (no min, no max)"), 3: C.Ds(-30.0, K.VCO, 1, "Harmonics 3rd -30 dBc typ (no min, no max)")}
F_FUND_GHZ = 5.8


def analyse(cas: dict) -> dict[str, Any]:
    q = cas["quantities"]
    f, S = K.pa_s2p()
    vco = K.VCO_P_TYP.value
    star = C.db(C.star3(K.R_STAR[0] * (1 - K.R_STAR[1]))[1, 0])           # ceiling: resistors 1 % low
    pad = -K.PAD_ATT["gmax"].value                                        # ceiling: the pad's minimum attenuation, 2.5 dB (YAT-3A+ p2)
    pa_g_ceiling = C.db(S[-1][1, 0])                      # S21 at the file's last point (8.5 GHz), a ceiling for 11.6 GHz
    pa_g_ceiling_f = float(f[-1] / 1e9)
    lines = sum(C.seg(n)["loss_db"] for n in ("Net-(U14-RFIN)",))
    out = {"vco_dbm": vco, "star_db": star, "pad_db": pad, "pa_gain_ceiling_db": pa_g_ceiling, "pa_gain_ceiling_f_ghz": pa_g_ceiling_f, "dcb_db": 0.0,
           "pa_in_line_db": lines, "fund_pa_out_dbm": q["pa_out"]["nominal_vented_5p8"]}
    h2 = vco + VCO_H[2].value + star + pad - lines + pa_g_ceiling
    out["h2"] = {"f_ghz": 2 * F_FUND_GHZ, "dbm_ceiling": h2, "dbc_ceiling": h2 - out["fund_pa_out_dbm"], "vco_dbm": vco + VCO_H[2].value, "src": VCO_H[2].src}
    out["h3"] = {"f_ghz": 3 * F_FUND_GHZ, "dbm_ceiling": None, "vco_dbm": vco + VCO_H[3].value, "src": VCO_H[3].src,
                 "missing": "the PA's gain at 17.4 GHz is not on file (its S-parameter file ends at 8.5 GHz); the pad is covered (YAT-3A+ p2 tabulates 15 to 18 GHz: 2.5 to 3.8 dB)"}
    out["pa_own"] = "missing: the QPA9501 sheet gives no harmonic output (R17)"
    return out
