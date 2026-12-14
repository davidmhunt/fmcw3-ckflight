"""ana-04 step 1: the LTC2292 numbers of analysis 11's adc_numbers.py (moved here; the 1-RX AD9237, the 3V0 rail load and the
U39 figures stay behind, they are analysis 11's and the 1-RX is shelved) and the helper arithmetic the noise and range steps use.

One source: every datasheet constant of the ADC is written here once, with its sheet and PDF page, and imported by the
model, the simulation and the tests. The AD9238 of analysis 16 is not carried over: the board has the LTC2292 again (par-20).

Page numbers are PDF pages of datasheets/files/adi/ltc2293-2292-2291.pdf (the printed folio equals the PDF page).
"""
from __future__ import annotations

import math

LTC = "adi-ltc2293-2292-2291-datasheet"

# value, sheet, page, what
LTC2292 = {
    "span_vpp": (2.0, LTC, 3, "analog input range +-0.5 V to +-1 V, 2 V p-p at SENSE = VDD (the board straps SENSE high)"),
    "rin_ohm": (15.0, LTC, 16, "Figure 2: 15 ohm in series with each input, ahead of CPARASITIC and the sampling switch"),
    "cpar_pf": (1.0, LTC, 16, "Figure 2: CPARASITIC 1 pF at each input"),
    "csample_pf": (4.0, LTC, 16, "Figure 2: CSAMPLE 4 pF behind the NMOS sampling switch"),
    "vcm_v": (1.500, LTC, 4, "VCM output voltage, typ (min 1.475, max 1.525)"),
    "vcm_min_v": (1.475, LTC, 4, "VCM output voltage, min"),
    "vcm_max_v": (1.525, LTC, 4, "VCM output voltage, max"),
    "vcm_rout_ohm": (4.0, LTC, 4, "VCM output resistance 4 ohm"),
    "vcm_in_min_v": (1.0, LTC, 3, "VIN,CM analog input common mode, min (typ 1.5 V, max 1.9 V)"),
    "vcm_in_max_v": (1.9, LTC, 3, "VIN,CM analog input common mode, max"),
    "vin_absmax_over_vdd_v": (0.3, LTC, 2, "analog input voltage -0.3 V to VDD + 0.3 V (absolute maximum)"),
    "snr_dbc": (71.4, LTC, 3, "SNR LTC2292 typ, 5 MHz input, AIN = -1 dBFS (p.15: relative to the signal)"),
    "snr_min_dbc": (69.6, LTC, 3, "SNR LTC2292 min, 20 MHz input, full temperature"),
    "ain_dbfs": (-1.0, LTC, 3, "dynamic accuracy conditions AIN = -1 dBFS"),
    "sfdr_dbfs": (90.0, LTC, 3, "SFDR 2nd or 3rd harmonic typ, 5 MHz input (relative to full scale, p.15)"),
    "sfdr_min_dbfs": (74.0, LTC, 3, "SFDR 2nd or 3rd harmonic min, 20 MHz input"),
    "crosstalk_db": (-110.0, LTC, 3, "crosstalk, fIN = Nyquist, onto a -1 dBFS channel from a full-scale one"),
    "noise_lsb_rms": (0.25, LTC, 2, "transition noise, SENSE = 1 V"),
    "vdd_v": (3.0, LTC, 5, "VDD typ"),
    "vdd_min_v": (2.7, LTC, 5, "VDD recommended minimum"),
    "vdd_max_v": (3.4, LTC, 5, "VDD recommended maximum"),
    "full_power_bw_hz": (575e6, LTC, 3, "full power bandwidth, Figure 8 test circuit"),
}
LTC2292_FS_MAX_HZ = (40e6, LTC, 1, "LTC2292 sample rate 40 MSPS (the 65 and 25 MSPS parts are the LTC2293 and LTC2291); Y2 clocks it at 40 MHz")
# Sampling-switch on-resistance and the charge the sampling capacitor holds when a track phase starts are in no sheet:
# the model assumes RON and sweeps it; the assumption is a row of docs/findings.md (a bench or vendor answer settles it).
RON_ASSUMED_OHM = 10.0
RON_SWEEP_OHM = (50.0, 200.0)


def v(d, k):
    return d[k][0]


def src(d, k):
    x = d[k]
    return [x[1], x[2], x[3]]


def lsb_v(span_vpp: float = 2.0, bits: int = 12) -> float:
    return span_vpp / 2 ** bits


def snr_dbfs(snr_dbc: float, ain_dbfs: float) -> float:
    """Datasheet SNR is relative to the signal (p.15); referred to full scale it is the SNR plus the signal's level below it."""
    return snr_dbc - ain_dbfs


def noise_from_snr(span_vpp: float, snr_dbfs_: float, fs_hz: float):
    """Full-scale sine rms, noise rms over fs/2 and its density (white noise assumed)."""
    vfs_rms = span_vpp / 2 / math.sqrt(2)
    vn = vfs_rms * 10 ** (-snr_dbfs_ / 20)
    return vfs_rms, vn, vn / math.sqrt(fs_hz / 2)


def adc_noise(fs_hz: float) -> dict:
    """LTC2292 noise from its SNR: at the typical SNR and at the minimum (full temperature) one."""
    out = {}
    for tag, key in (("typ", "snr_dbc"), ("min", "snr_min_dbc")):
        s = snr_dbfs(v(LTC2292, key), v(LTC2292, "ain_dbfs"))
        vfs, vn, dens = noise_from_snr(v(LTC2292, "span_vpp"), s, fs_hz)
        out[tag] = {"snr_dbfs": s, "vfs_rms_v": vfs, "noise_rms_uv": vn * 1e6, "density_nv_rthz": dens * 1e9}
    return out
