"""RFC-10: stability factor of the RF amplifiers where a vendor S-parameter file exists, else flagged (`brd-04` step 8, R24).

Rollett K and the single-parameter mu (mu > 1 and K > 1 together: unconditionally stable at the frequencies of the file). Only U14's file
(`datasheets/files/qorvo/qpa9501.s2p`, 10 MHz to 8.5 GHz, a 25 C measurement) exists; U11, U16 (SKY65404-31), U9, U13 (TRF37A73) have the datasheet's
S-parameter graphs only, whose phase is not printed, so a factor cannot be formed: those rows are flagged, never estimated. The file's own band
points (5.6 to 5.9 GHz) are reported beside its minimum over the whole file, because a PA unstable out of band oscillates there.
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


def analyse() -> dict[str, Any]:
    f, S = K.pa_s2p()
    km = [k_mu(S[i]) for i in range(len(f))]
    k = np.array([x[0] for x in km])
    mu = np.array([min(x[1], x[2]) for x in km])
    i_k, i_mu = int(np.argmin(k)), int(np.argmin(mu))
    band = [k_mu(C.at(f, S, g)) for g in C.BAND_GHZ]
    return {"U14": {"file": K.PA_FILE, "f_ghz": (float(f[0] / 1e9), float(f[-1] / 1e9)), "points": len(f), "k_min": float(k[i_k]), "k_min_f_ghz": float(f[i_k] / 1e9),
                    "mu_min": float(mu[i_mu]), "mu_min_f_ghz": float(f[i_mu] / 1e9), "k_band_min": min(x[0] for x in band), "mu_band_min": min(min(x[1], x[2]) for x in band),
                    "unstable_points": int(np.sum((k < 1) | (mu < 1)))},
            "no_file": {r: p for r, p in NO_FILE.items()}}
