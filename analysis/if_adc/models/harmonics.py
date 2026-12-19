"""IFA-08: harmonics of the TX-leakage beat made in U45 and in the converter, against the noise in their bin, as false targets.

The leakage is a tone at the beat frequency `f_b = S tau` (slope S, leakage delay tau). A nonlinearity makes `k f_b`; the harmonic shows as a target at
`k` times the leakage's range `c f_b / (2 S)`. Levels are referred to the converter's full scale (dBFS, peak of the differential voltage against +-1 V):

  * U45: the sheet's distortion curves (lt6232 p13, Distortion vs Frequency, VS = +-2.5 V, AV = 2, VOUT = 2 Vp-p, RL = 1 k; read from the curve to about
    +-5 dB, conditions differ from the board's 3.3 V and gain of 10: no figure is on the sheet for the board's conditions). The reference output is 2 Vp-p per
    amplifier; at the board's full scale each leg swings 1 Vp-p, 6 dB under it. Harmonic amplitudes scale with the carrier: HD2 1 dB per dB, HD3 2 dB per dB
    (dBc against the carrier). No credit is taken for the differential pair cancelling even harmonics.
  * the converter: SFDR 90 dB typical (5 MHz input) and 74 dB minimum (20 MHz input), ltc2292 p3, applied as dBc at every level (no low-level or low-frequency
    figure is on the sheet).

When U45 clips (IFA-04: the placeholder isolation of 40 dB) the figures do not apply; the carrier level examined is the one at which the peak just reaches
full scale. The noise in the bin is the floor of IFA-02 referred to the converter in dBFS per hertz at the harmonic's frequency plus the bin width `1 / T`
plus the window's noise bandwidth (`range.window_losses_db`).
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from analysis.if_adc.models import range as RG

HD_REF_DBC = {"typ": {2: -80.0, 3: -85.0}, "worst": {2: -75.0, 3: -80.0}}       # read from lt6232 p13 G33 (10 to 100 kHz, RL = 1 k); the worst is 5 dB higher
REF_OUT_VPP = 2.0                                                                   # sheet's output amplitude per amplifier, Vp-p
LEG_VPP_AT_FS = 1.0                                                                 # each leg at the converter's +-1 V full scale
LEG_RATIO_DB = 20 * math.log10(LEG_VPP_AT_FS / REF_OUT_VPP)                         # -6.02 dB


def u45_harmonic_dbfs(carrier_dbfs: float, k: int, case: str) -> float:
    """Level of the k-th harmonic made in U45 for a carrier at `carrier_dbfs`: the sheet's dBc at the 2 Vp-p reference scaled by (k - 1) per dB of level."""
    dbc_ref = HD_REF_DBC[case][k]
    level_vs_ref = carrier_dbfs + LEG_RATIO_DB
    return carrier_dbfs + dbc_ref + (k - 1) * level_vs_ref


def u8_harmonic_dbfs(carrier_dbfs: float, sfdr_db: float) -> float:
    return carrier_dbfs - sfdr_db


def bin_floor_dbfs(dbfs_hz: float, ramp_s: float) -> float:
    """Noise in one range bin, dBFS: the density times the bin width 1 / T and the Hann window's noise bandwidth."""
    return dbfs_hz + 10 * math.log10(1.0 / ramp_s) + RG.window_losses_db()["enbw_db"]


def interp_curve(f_hz, curve, f: float) -> float:
    return float(np.interp(f, np.asarray(f_hz, dtype=float), np.asarray(curve, dtype=float)))


def false_target(f_b: float, k: int, slope_hz_s: float) -> dict[str, float]:
    return {"f_hz": k * f_b, "range_m": float(RG.range_of_beat(k * f_b, slope_hz_s)), "leak_range_m": float(RG.range_of_beat(f_b, slope_hz_s))}


def u45_carrier_for(snr_db: float, bin_floor_dbfs: float, k: int, case: str) -> float:
    """Carrier level (dBFS) at which U45's k-th harmonic reaches `snr_db` over the bin floor: solves `C + dbc + (k - 1)(C + LEG_RATIO_DB) = floor + snr`."""
    return (bin_floor_dbfs + snr_db - HD_REF_DBC[case][k] - (k - 1) * LEG_RATIO_DB) / k


def u8_carrier_for(snr_db: float, bin_floor_dbfs: float, sfdr_db: float) -> float:
    return bin_floor_dbfs + snr_db + sfdr_db
