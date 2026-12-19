"""IFA-03: the as-built decimator (the Xilinx FIR Compiler core of firmware commit cb7f097) against the limits, and an ideal reference.

Pure physics: the functions take the coefficient file's numbers and the extract of `spec/firmware/decimator.yaml`; nothing here reads a file but
`read_coe`. The response is a direct DFT of the quantised coefficients (no FFT size to choose, any frequency):

    H(f) = sum_n h[n] exp(-j 2 pi f n / fs_in),   h[n] = round(c[n] 2^F) / 2^F    (Coefficient_Width 16, F = 11 fractional bits, Quantize_Only)

The decimation by M = 20 then folds every image of the input spectrum onto the output band: the output density at f is
`sum_k S_in(f_k) |H(f_k)|^2` over the 2 M / ... images `k fs_out +- f` below the input Nyquist frequency (20 images at fs_out = 2 MSPS).

Reference: an ideal brick wall at the output Nyquist frequency, unity gain in the passband, no folding, no rounding, at the as-built 2 MSPS and at the
5 MSPS of REQ-03. Its folded noise is the in-band noise alone.
"""
from __future__ import annotations

import math
import pathlib
import re
from typing import Any

import numpy as np


def read_coe(path: pathlib.Path) -> np.ndarray:
    """The real-valued coefficients of a Xilinx .coe file (`Radix = 10`)."""
    txt = pathlib.Path(path).read_text()
    if not re.search(r"Radix\s*=\s*10\s*;", txt):
        raise ValueError("only Radix = 10 files are read")
    body = re.search(r"CoefData\s*=\s*([^;]*);", txt, re.S).group(1)
    return np.array([float(x) for x in body.replace("\n", " ").split(",") if x.strip()])


def quantise(c: np.ndarray, frac_bits: int, width_bits: int) -> np.ndarray:
    """Coefficients as the core stores them: round to `frac_bits` fractional bits, the word `width_bits` wide and signed (rounding half to even, as numpy does)."""
    q = np.round(c * 2 ** frac_bits)
    lim = 2 ** (width_bits - 1)
    if np.any(q >= lim) or np.any(q < -lim):
        raise ValueError(f"a coefficient does not fit {width_bits} bits with {frac_bits} fractional bits")
    return q / 2 ** frac_bits


def response(h: np.ndarray, f_hz, fs_in_hz: float) -> np.ndarray:
    """Complex response of the FIR `h` at the frequencies `f_hz` (direct DFT)."""
    f = np.atleast_1d(np.asarray(f_hz, dtype=float))
    n = np.arange(len(h))
    return np.exp(-2j * np.pi * np.outer(f, n) / fs_in_hz) @ h


def image_freqs(f_hz, fs_in_hz: float, fs_out_hz: float) -> np.ndarray:
    """The input frequencies that fold onto output frequency `f_hz` (0 to fs_out/2): k fs_out +- f inside 0 to fs_in/2. Shape (len(f), n_images)."""
    f = np.atleast_1d(np.asarray(f_hz, dtype=float))
    n = int(round(fs_in_hz / fs_out_hz))
    out = []
    for k in range(n // 2 + 1):
        for s in (1, -1):
            if k == 0 and s == -1:
                continue
            g = k * fs_out_hz + s * f
            out.append(g)
    out = np.stack(out, axis=1)
    return np.where((out >= -1e-9) & (out <= fs_in_hz / 2 + 1e-9), out, np.nan)


def folded_gain(h: np.ndarray, f_hz, fs_in_hz: float, fs_out_hz: float, s_in=None) -> np.ndarray:
    """Output noise density at `f_hz` per unit input density: sum over the images of S_in(f_k) |H(f_k)|^2 (`s_in(f)` defaults to 1, white).
    An image at f_k = 0 or at the input Nyquist frequency is counted once by the half-weight rule of a real signal's two-sided spectrum."""
    img = image_freqs(f_hz, fs_in_hz, fs_out_hz)
    ok = ~np.isnan(img)
    g = np.zeros(img.shape)
    flat = np.where(ok, img, 0.0)
    mag2 = np.abs(response(h, flat.ravel(), fs_in_hz)).reshape(img.shape) ** 2
    s = 1.0 if s_in is None else s_in(flat)
    g = np.where(ok, mag2 * s, 0.0)
    return g.sum(axis=1)


def ideal_folded_gain(f_hz, fs_out_hz: float, s_in=None) -> np.ndarray:
    """The brick wall at fs_out/2: unity gain below it, nothing above, so only the in-band image remains."""
    f = np.atleast_1d(np.asarray(f_hz, dtype=float))
    return (np.ones_like(f) if s_in is None else s_in(f)) * (f <= fs_out_hz / 2 + 1e-9)


def alias_rejection_db(h: np.ndarray, fs_in_hz: float, fs_out_hz: float, f_band_hz: float, f_lo_hz: float, n: int = 40001) -> dict[str, float]:
    """Rejection of the image bands against the passband.

    Passband: `f_lo` to `f_band` (the band the decimator keeps, at most fs_out/2). Image bands: k fs_out +- (0 to f_band), k = 1 to the input Nyquist frequency,
    and with f_band = fs_out/2 they are the whole range from the output Nyquist frequency up. Rejection = the passband's highest gain minus the images' highest gain (dB),
    the worst image anywhere in the bands, on a grid of `n` points per band edge-to-edge (plus the band edges)."""
    nyq = fs_in_hz / 2
    pb = np.linspace(f_lo_hz, f_band_hz, n)
    gp = np.abs(response(h, pb, fs_in_hz))
    k = np.arange(1, int(math.ceil(nyq / fs_out_hz)) + 1)
    worst = (-np.inf, math.nan)
    for ki in k:
        for lo, hi in ((ki * fs_out_hz - f_band_hz, ki * fs_out_hz), (ki * fs_out_hz, ki * fs_out_hz + f_band_hz)):
            lo, hi = max(lo, 0.0), min(hi, nyq)
            if hi <= lo:
                continue
            fr = np.linspace(lo, hi, 2001)
            g = np.abs(response(h, fr, fs_in_hz))
            i = int(np.argmax(g))
            if 20 * math.log10(g[i] + 1e-300) > worst[0]:
                worst = (20 * math.log10(g[i] + 1e-300), float(fr[i]))
    peak = 20 * math.log10(gp.max())
    return {"passband_peak_db": peak, "passband_peak_hz": float(pb[int(np.argmax(gp))]), "image_peak_db": worst[0], "image_peak_hz": worst[1], "rejection_db": peak - worst[0]}


def passband(h: np.ndarray, fs_in_hz: float, f_lo_hz: float, f_hi_hz: float, n: int = 20001) -> dict[str, float]:
    """Gain in the band `f_lo` to `f_hi`: peak, ripple (peak to peak, dB), the lower -3 dB corner against the band's peak, gain at the band edges."""
    f = np.linspace(f_lo_hz, f_hi_hz, n)
    g = 20 * np.log10(np.abs(response(h, f, fs_in_hz)) + 1e-300)
    pk = float(g.max())
    fc = math.nan
    idx = np.nonzero(g >= pk - 3.0)[0]
    if len(idx):
        i = int(idx[0])
        fc = float(f[0]) if i == 0 else float(np.interp(pk - 3.0, [g[i - 1], g[i]], [f[i - 1], f[i]]))
    return {"peak_db": pk, "ripple_db": float(g.max() - g.min()), "corner_hz": fc, "gain_lo_edge_db": float(g[0]), "gain_hi_edge_db": float(g[-1])}


def words(c_q: np.ndarray, acc_bits: int, out_bits: int, coef_frac: int, data_bits: int, data_frac: int, adc_bits: int, pass_gain: float) -> dict[str, float]:
    """The output word under assumption A-OUTPUT-BITS (the top `out_bits` of the `acc_bits` accumulator, convergent rounding of the rest).

    One accumulator LSB is 2^-(coef_frac + data_frac) input codes; one output code is 2^(acc_bits - out_bits) accumulator LSBs. Rounding to the nearest code, half to even,
    is a uniform error of step/sqrt(12) rms. Headroom: the full-scale sine of the converter through the passband gain against the output word's full scale, and the worst-case
    accumulator against its own."""
    acc_lsb_codes = 2.0 ** -(coef_frac + data_frac)
    step_codes = 2.0 ** (acc_bits - out_bits) * acc_lsb_codes                 # input codes per output code
    fs_out = 2.0 ** (out_bits - 1)
    adc_fs = 2.0 ** (adc_bits - 1)
    acc_fs = 2.0 ** (acc_bits - 1) * acc_lsb_codes
    worst_in = adc_fs * float(np.sum(np.abs(c_q)))
    return {"step_input_codes": step_codes, "rounding_rms_output_step_fraction": 1 / math.sqrt(12.0), "rounding_rms_input_referred_codes": step_codes / pass_gain / math.sqrt(12.0), "output_codes_per_input_code": pass_gain / step_codes,
            "sine_fullscale_output_codes": adc_fs * pass_gain / step_codes, "output_headroom_db": 20 * math.log10(fs_out / (adc_fs * pass_gain / step_codes)),
            "accumulator_headroom_db": 20 * math.log10(acc_fs / worst_in), "output_word_fullscale": fs_out}


def ideal_reference(fs_out_hz: float, if_max_hz: float, if_goal_hz: float) -> dict[str, Any]:
    """The brick wall at the output Nyquist frequency: what it keeps of the IF band, its folded noise gain (1: in-band only) and its rounding (none)."""
    nyq = fs_out_hz / 2
    return {"fs_out_hz": fs_out_hz, "nyquist_hz": nyq, "covers_if_max": nyq >= if_max_hz, "covers_if_goal": nyq >= if_goal_hz, "folded_gain_db": 0.0, "image_rejection_db": None,   # unbounded: nothing above the Nyquist frequency passes
            "rounding_rms_input_referred_codes": 0.0}


def required_rejection_db(m: float, nf_allowance_db: float = 0.5) -> float:
    """The limit's formula (spec/limits.yaml alias_rejection_db): 10 log10((M - 1) / (10^(allowance/10) - 1)) for `m` bands folding."""
    return 10 * math.log10((m - 1) / (10 ** (nf_allowance_db / 10) - 1))
