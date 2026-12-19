"""RFC-10: stability factor of the RF amplifiers where a vendor S-parameter file exists, else flagged (`brd-04` step 8, R24).

Rollett K and the single-parameter mu (mu > 1 and K > 1 together: unconditionally stable at the frequencies of the file). Only U14's file
(`datasheets/files/qorvo/qpa9501.s2p`, 10 MHz to 8.5 GHz, a 25 C measurement) exists; U11, U16 (SKY65404-31), U9, U13 (TRF37A73) have the datasheet's
S-parameter graphs only, whose phase is not printed, so a factor cannot be formed: those rows are flagged, never estimated. Every file point inside the band (5.6 to 5.9 GHz, 31 points) is evaluated. The points outside it below 1 (30 to 120 MHz, |S22| above 0 dB at the file's DC-blocked low-frequency calibration
edge) are reported as a file artefact beside the sheet's own stability test (QPA9501 p2: a large-signal spurious-output test, Pout +28 dBm, VSWR 6:1, all phases, a different criterion from Rollett K and mu).
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from analysis.rf_chain.models import cascade as K
from analysis.rf_chain.models import common as C

NO_FILE = {"U11": "SKY65404-31", "U16": "SKY65404-31", "U9": "TRF37A73", "U13": "TRF37A73"}


def k_mu(S: np.ndarray) -> tuple[float, float, float]:
    s11, s12, s21, s22 = S[0, 0], S[0, 1], S[1, 0], S[1, 1]
    d = s11 * s22 - s12 * s21
    p = abs(s12 * s21)
    k = (1 - abs(s11) ** 2 - abs(s22) ** 2 + abs(d) ** 2) / (2 * p) if p > 0 else math.inf
    mu = (1 - abs(s11) ** 2) / (abs(s22 - d * np.conj(s11)) + p)
    mu2 = (1 - abs(s22) ** 2) / (abs(s11 - d * np.conj(s22)) + p)
    return float(k), float(mu), float(mu2)


QPA = "qorvo-qpa9501-datasheet"
STAB_SHEET = C.Ds(-50.0, QPA, 2, "Electrical Specifications, Stability: Pout = +28 dBm, VSWR = 6:1, all phases: all non-harmonically related outputs < -50 dBc/100 kHz")
BAND = (5.6e9, 5.9e9)                                  # REQ-01 band, every file point inside it is evaluated (31 points at 10 MHz)


def analyse() -> dict[str, Any]:
    f, S = K.pa_s2p()
    km = [k_mu(S[i]) for i in range(len(f))]
    k = np.array([x[0] for x in km])
    mu = np.array([min(x[1], x[2]) for x in km])
    ib = [i for i in range(len(f)) if BAND[0] <= f[i] <= BAND[1]]
    f58 = k_mu(C.at(f, S, 5.8))
    bad = [i for i in range(len(f)) if k[i] < 1 or mu[i] < 1]
    i_k, i_mu = min(ib, key=lambda i: k[i]), min(ib, key=lambda i: mu[i])
    return {"U14": {"file": K.PA_FILE, "f_ghz": (float(f[0] / 1e9), float(f[-1] / 1e9)), "points": len(f), "band_points": len(ib),
                    "k_band_min": float(k[i_k]), "k_band_min_f_ghz": float(f[i_k] / 1e9), "mu_band_min": float(mu[i_mu]), "mu_band_min_f_ghz": float(f[i_mu] / 1e9),
                    "k_5p8": f58[0], "mu_5p8": min(f58[1], f58[2]), "unstable_points": len(bad), "unstable_f_ghz": (float(f[bad[0]] / 1e9), float(f[bad[-1]] / 1e9)) if bad else None,
                    "unstable_in_band": sum(1 for i in bad if i in ib), "s22_max_unstable": float(max(abs(S[i][1, 1]) for i in bad)) if bad else 0.0,
                    "k_min": float(k.min()), "mu_min": float(mu.min()), "sheet": STAB_SHEET.src},
            "no_file": {r: p for r, p in NO_FILE.items()}}
