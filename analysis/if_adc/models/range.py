"""IFA-07: the thermal-noise range of the planning chirp, from the noise floor of IFA-02 (as built) and the radar equation.

    P_r(R) = P_t G^2 lambda^2 sigma / ((4 pi)^3 R^4)          the echo power at the antenna port (no atmosphere, no polarisation loss)
    N_bin(f_b) = floor(f_b) + 10 log10(1 / T_ramp)            the floor at the beat frequency over one range bin of the ramp's own FFT
    f_b(R) = 2 S R / c                                        the beat frequency of a target at R for the chirp slope S

A target is detected where `P_r - N_bin - L >= SNR_detect`, L the losses of the window (Hann: its equivalent noise bandwidth and its worst scalloping, both
computed here from the window, not typed). The range is the first one out from the lowest IF edge where that fails; if it never fails inside the output
band (the as-built decimator's Nyquist frequency) the range is capped by the alias limit `c f_nyq / (2 S)` and the row says so.

Inputs that no sheet or hand-over holds: the target's cross-section and the detection SNR (spec/targets.yaml has neither; the findings register's I10 states
1 m^2 and 13 dB as the working values) are placeholders and carry `placeholder: true` through the rows. Antenna gain (18 dBi, open) is the user's.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

C_M_S = 299792458.0
TARGET_RCS_M2 = 1.0          # placeholder: spec/targets.yaml has no target size; the register's I10 evidence states 1 m^2
DETECT_SNR_DB = 13.0         # placeholder: spec/targets.yaml has no detection SNR; the register's I10 evidence states 13 dB


def window_losses_db(n: int = 4096) -> dict[str, float]:
    """Hann window: noise-bandwidth loss and the worst scalloping loss (a tone half a bin from a bin centre), from the window itself."""
    w = np.hanning(n + 1)[:-1]                           # the periodic Hann of an FFT
    enbw = n * float(np.sum(w ** 2)) / float(np.sum(w)) ** 2     # bins
    k = np.arange(n)
    half = abs(np.sum(w * np.exp(-1j * 2 * math.pi * 0.5 * k / n))) / np.sum(w)     # response at half a bin
    return {"enbw_bins": enbw, "enbw_db": 10 * math.log10(enbw), "scallop_db": -20 * math.log10(float(half))}


def echo_dbm(pt_dbm: float, g_dbi: float, f_hz: float, rcs_m2: float, r_m) -> np.ndarray | float:
    lam = C_M_S / f_hz
    return pt_dbm + 2 * g_dbi + 20 * np.log10(lam) + 10 * np.log10(rcs_m2) - 30 * np.log10(4 * math.pi) - 40 * np.log10(r_m)


def beat_hz(r_m, slope_hz_s: float):
    return 2.0 * slope_hz_s * np.asarray(r_m) / C_M_S


def range_of_beat(f_hz, slope_hz_s: float):
    return C_M_S * np.asarray(f_hz) / (2.0 * slope_hz_s)


def floor_allowed_dbm_hz(pt_dbm, g_dbi, f_hz, rcs_m2, r_m, ramp_s, loss_db, snr_db) -> float:
    """The noise density the receiver may have for a target at `r_m` to reach the detection SNR (the register's rx_noise_floor_max_dbm formula)."""
    return float(echo_dbm(pt_dbm, g_dbi, f_hz, rcs_m2, r_m) - loss_db - snr_db - 10 * math.log10(1.0 / ramp_s))


def thermal_range(f_curve_hz, floor_dbm_hz, *, slope_hz_s, ramp_s, pt_dbm, g_dbi, f_carrier_hz, rcs_m2=TARGET_RCS_M2, snr_db=DETECT_SNR_DB, loss_db=0.0) -> dict[str, Any]:
    """Range at which the echo falls to the detection SNR, searching out from the lowest IF edge over the frequency range the floor curve covers."""
    f = np.asarray(f_curve_hz, dtype=float)
    fl = np.asarray(floor_dbm_hz, dtype=float)
    r = np.linspace(float(range_of_beat(f[0], slope_hz_s)), float(range_of_beat(f[-1], slope_hz_s)), 4001)
    nb = np.interp(beat_hz(r, slope_hz_s), f, fl) + 10 * np.log10(1.0 / ramp_s)
    snr = echo_dbm(pt_dbm, g_dbi, f_carrier_hz, rcs_m2, r) - nb - loss_db
    ok = snr >= snr_db
    bad = np.flatnonzero(~ok)
    if len(bad) == 0:
        rng, capped = float(r[-1]), True
    elif bad[0] == 0:
        rng, capped = 0.0, False
    else:
        i = bad[0]
        rng, capped = float(r[i - 1] + (r[i] - r[i - 1]) * (snr[i - 1] - snr_db) / (snr[i - 1] - snr[i])), False
    return {"range_m": rng, "capped_by_alias": capped, "r_lo_m": float(r[0]), "r_nyq_m": float(r[-1]), "snr_at_nyq_db": float(snr[-1]), "snr_at_lo_db": float(snr[0]),
            "snr_min_db": float(snr.min())}
