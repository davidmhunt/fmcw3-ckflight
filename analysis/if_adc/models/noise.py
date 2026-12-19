"""IFA-02: board noise figure and noise floor, antenna port to the decimated samples, as built and against an ideal decimator.

The chain, one channel, all as one-sided densities in V^2/Hz at the converter's differential input unless said otherwise:

  front end (rf_chain hand-over: gain G_fe and noise figure F_fe from the SMA to the mixer's IF output, the mixer's own noise included)
      kT0 F_fe G_fe, delivered into the mixer's 200 ohm sheet load: S_fe = kT0 F_fe G_fe 200 |G_if(f)|^2   (G_if from `if_network`: V_adc / V_200)
  IF network and U45 (this file): the thermal noise of every resistor of the network at its local temperature, U45's input voltage and
      current noise; each source reaches the converter pins through the same nodal system as the gain (`if_network.system`), by the
      adjoint solve (one solve per frequency gives every source's transfer). The mixer's output resistance is noiseless here: its noise is in F_fe.
  sampler: the converter takes every noise density in 0 to 20 MHz plus the images k 40 MHz +- f (up to 540 MHz, the sampler's 575 MHz bandwidth
      rolls them off) onto 0 to 20 MHz, and adds its own noise (the sheet SNR at -1 dBFS over the sampled bandwidth, but not below the quantisation plus transition-noise floor of ltc2292 p2: `adc_noise_lsb_rms`)
  decimator: the as-built filter folds the 20 images of the 0 to 20 MHz density through |H(f_k)|^2 (`decimator.folded_gain`) and adds its rounding noise
      (output step 32 converter codes, convergent rounding, `decimator.words`); the ideal reference is a brick wall at the output Nyquist frequency,
      unity gain, no folding and no rounding.

Referred to the antenna port: N_ant(f) = (output density / |H(f)|^2) / (G_fe 200 |G_if(f)|^2) in W/Hz; the board noise figure is N_ant / kT0, so the front
end alone gives F_fe. The firmware's share is the as-built figure minus the ideal one (dB), at one frequency and over the band.

Clock jitter is signal-dependent (a tone's jitter noise is proportional to the tone), so it is not a floor: `jitter_snr_db` gives the SNR a full-scale tone of
frequency f is limited to by the board clock's own jitter (the converter's 0.2 ps aperture jitter is already in its sheet SNR).
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from analysis._shared.parts import ltc2292 as ADC
from analysis.if_adc import inputs as IN
from analysis.if_adc.models import decimator as DEC
from analysis.if_adc.models import if_network as N

K_B = 1.380649e-23          # J/K, CODATA 2019 (spec/limits.yaml noise_density_dbm_hz)
T0_K = 290.0                # K, IEEE reference temperature for noise figure
Z_LOAD = N.Z_REF            # ohm, the mixer's sheet load
FS_ADC = IN.adc_clock()["adc_sample_rate_hz"]   # Hz, converter clock (clocks.yaml clock_frequencies adc_sample_rate, adc.vhd)
IMAGES_MAX = 13             # sampler images included: k = 1 to 13 give up to 540 MHz
SH_BW_HZ = 575e6            # Hz, converter full-power bandwidth (ltc2292 p3)
ADC_FS_PEAK_V = 1.0         # V, the converter's +-1 V range (SENSE tied to VDD)
ADC_BITS = 12
LSB_V = 2 * ADC_FS_PEAK_V / 2 ** ADC_BITS
SNR_TEST_LEVEL_DBFS = -1.0  # the sheet's SNR is at AIN = -1 dBFS
FS_SINE_POWER_V2 = ADC_FS_PEAK_V ** 2 / 2   # V^2 of a full-scale differential sine (rms^2)


def kt0() -> float:
    return K_B * T0_K


# ---------------------------------------------------------------------------------------------------------------- transfers
def transfers(circ: dict[str, Any], P: dict[str, Any], f: np.ndarray, chunk: int = 4000) -> dict[str, np.ndarray]:
    """Noise coefficients at the converter's differential input, per source group, on the frequencies `f`.

    Resistor groups: `4 k sum |T|^2 / R` per kelvin (V^2/Hz per K); `en`: sum over the amplifiers of |A0-weighted transfer|^2 (V^2/Hz per (V/rtHz)^2);
    `i_inv`, `i_non`: transfer^2 of a current at the inverting or non-inverting input (V^2/Hz per (A/rtHz)^2); `gif`: |V_adc / V_200| (the signal gain)."""
    G, Cm, b, idx = N.system(circ, P)
    els = N.elements(circ, P)
    cls_of = {e["name"]: e["cls"] for e in circ["elements"]}
    group_of: dict[str, str] = {}
    for e in els:
        nm = e["name"]
        if e["kind"] != "R" or nm in ("ROP", "ROM") or "_rd" in nm:
            continue
        if nm.startswith("RL_"):
            group_of[nm] = "loss"
        else:
            group_of[nm] = {"Rpu": "pull_ups", "Rin": "input_r", "Rfb": "feedback_r", "Radc": "series_r"}[cls_of[nm]]
    res = [e for e in els if e["name"] in group_of]
    nodes = idx["nodes"]

    def nid(n):
        return -1 if n == "0" else nodes[n]
    sel = np.zeros(idx["n"])
    sel[idx["adc_p"]] += 1.0
    sel[idx["adc_m"]] -= 1.0
    a0, _ = N.amp_params(P)
    groups = sorted(set(group_of.values()))
    out = {k: np.zeros(len(f)) for k in groups + ["en", "i_inv", "i_non"]}
    out["gif"] = np.zeros(len(f))
    f = np.asarray(f, dtype=float)
    for s in range(0, len(f), chunk):
        fs = f[s:s + chunk]
        w = 2 * math.pi * fs
        A = G[None] + 1j * w[:, None, None] * Cm[None]
        y = np.linalg.solve(np.transpose(A, (0, 2, 1)), np.broadcast_to(sel.astype(complex), (len(fs), idx["n"]))[:, :, None])[:, :, 0]
        yp = np.concatenate([y, np.zeros((len(fs), 1), dtype=complex)], axis=1)       # index -1 reads the ground column
        # signal gain: the same system with the source vector b; x = A^-1 b, output = sel . x = y . b
        sig = (y * b[None, :]).sum(axis=1)
        out["gif"][s:s + chunk] = np.abs(sig) * (P["rout"] + Z_LOAD) / Z_LOAD
        for e in res:
            i, j = nid(e["n1"]), nid(e["n2"])
            tf = yp[:, j] - yp[:, i]
            out[group_of[e["name"]]][s:s + chunk] += 4 * K_B * np.abs(tf) ** 2 / e["value"]
        for a in idx["amps"]:
            k = idx["branch"][a["name"]]
            out["en"][s:s + chunk] += np.abs(a0 * y[:, k]) ** 2
            out["i_inv"][s:s + chunk] += np.abs(yp[:, nid(a["inm"])]) ** 2
            out["i_non"][s:s + chunk] += np.abs(yp[:, nid(a["inp"])]) ** 2
    return out


def analog_psd(tr: dict[str, np.ndarray], temps_k: dict[str, float], en_v: float, in_a: float) -> dict[str, np.ndarray]:
    """V^2/Hz at the converter pins from the network and U45, by group. `temps_k`: pull_ups, loss, input_r, feedback_r (U45 and U29 local), series_r (U8 local)."""
    out = {g: tr[g] * temps_k[g] for g in ("pull_ups", "loss", "input_r", "feedback_r", "series_r")}
    out["u45_voltage_noise"] = tr["en"] * en_v ** 2
    out["u45_current_noise"] = (tr["i_inv"] + tr["i_non"]) * in_a ** 2
    return out


def front_end_psd(tr: dict[str, np.ndarray], g_fe_db: float, nf_db: float) -> np.ndarray:
    """V^2/Hz at the converter pins from the front end: kT0 F G into the mixer's 200 ohm load, through the IF network."""
    return kt0() * 10 ** (nf_db / 10) * 10 ** (g_fe_db / 10) * Z_LOAD * tr["gif"] ** 2


def sampler_grid(n: int = 2000) -> np.ndarray:
    """Output-side frequencies, 0 to 20 MHz in `n` equal steps (cell centres)."""
    return (np.arange(n) + 0.5) * (FS_ADC / 2 / n)


def alias_freqs(f: np.ndarray) -> np.ndarray:
    """Every analog frequency that lands on `f` (0 to 20 MHz) at the 40 MHz sampler: f, then k 40 MHz -+ f for k = 1 .. IMAGES_MAX. Shape (n_f, 1 + 2 k_max)."""
    cols = [f]
    for k in range(1, IMAGES_MAX + 1):
        cols += [k * FS_ADC - f, k * FS_ADC + f]
    return np.stack(cols, axis=1)


def sh_rolloff(f: np.ndarray) -> np.ndarray:
    """Sample-and-hold bandwidth as one pole at the full-power bandwidth (power)."""
    return 1.0 / (1.0 + (f / SH_BW_HZ) ** 2)


def sampled(circ: dict[str, Any], P: dict[str, Any], f: np.ndarray | None = None) -> dict[str, Any]:
    """Transfers folded by the sampler: for every group the density (per unit temperature etc.) on `f`, summed over `alias_freqs`, and the signal gain at `f`."""
    f = sampler_grid() if f is None else f
    af = alias_freqs(f)
    tr = transfers(circ, P, af.ravel())
    shape = af.shape
    roll = sh_rolloff(af)
    fold = {}
    for k, v in tr.items():
        if k == "gif":
            continue
        fold[k] = (v.reshape(shape) * roll).sum(axis=1)
    gif2 = tr["gif"].reshape(shape) ** 2
    return {"f": f, "fold": fold, "gif2_fold": (gif2 * roll).sum(axis=1), "gif": tr["gif"].reshape(shape)[:, 0], "first_image_share": {k: float(((v.reshape(shape) * roll)[:, 0]).sum() / max((v.reshape(shape) * roll).sum(), 1e-300)) for k, v in tr.items() if k != "gif"}}


def adc_noise_from_snr_lsb(snr_db: float) -> float:
    """Converter noise (LSB rms over 0 to 20 MHz) the sheet's SNR gives at its test level: the -1 dBFS sine's power over the SNR."""
    p = FS_SINE_POWER_V2 * 10 ** (SNR_TEST_LEVEL_DBFS / 10) / 10 ** (snr_db / 10)
    return math.sqrt(p) / LSB_V


def adc_noise_floor_lsb() -> float:
    """What the converter cannot be quieter than: ideal 12-bit quantisation (LSB/sqrt(12)) plus the sheet's transition noise (ltc2292 p2, 0.25 LSB rms), in quadrature."""
    return math.sqrt(1.0 / 12.0 + ADC.TRANSITION_NOISE_LSB ** 2)


def adc_noise_lsb_rms(snr_db: float) -> float:
    """Converter noise used: the larger of the SNR-derived figure and the quantisation plus transition floor. The sheet's 71.4 dB typical at -1 dBFS reads
    0.347 LSB, under the floor of 0.382 LSB the same sheet implies (p2 transition noise, ideal quantisation), so the typical case rests on the floor; the 69.6 dB minimum gives 0.427 LSB, above it."""
    return max(adc_noise_from_snr_lsb(snr_db), adc_noise_floor_lsb())


def adc_noise_basis(snr_db: float) -> str:
    return "quantisation plus transition-noise floor (SNR-derived figure is below it)" if adc_noise_from_snr_lsb(snr_db) < adc_noise_floor_lsb() else "sheet SNR at -1 dBFS"


def adc_psd(snr_db: float) -> float:
    """One-sided density (V^2/Hz) of the converter's own noise over 0 to 20 MHz, white: `adc_noise_lsb_rms` over the sampled bandwidth."""
    return (adc_noise_lsb_rms(snr_db) * LSB_V) ** 2 / (FS_ADC / 2)


def jitter_snr_db(f_hz: float, sigma_s: float) -> float:
    """SNR of a tone of frequency f limited by clock jitter alone: -20 log10(2 pi f sigma)."""
    return -20 * math.log10(2 * math.pi * f_hz * sigma_s)


# -------------------------------------------------------------------------------------------------------------- the whole chain
def chain(smp: dict[str, Any], case: dict[str, Any], h: np.ndarray, fs_out: float, f_eval: np.ndarray, dec_words: dict[str, float], decimation: int) -> dict[str, Any]:
    """Noise at the antenna port for one channel and case, as built and ideal, on the output frequencies `f_eval` (0 to the output Nyquist frequency).

    `smp`: `sampled()` of the channel. `case`: g_fe_db, nf_db, temps_k, en_v, in_a, snr_db. Returns W/Hz at the antenna for every part and the totals."""
    f = smp["f"]
    psd = analog_psd({**smp["fold"], "gif": None}, case["temps_k"], case["en_v"], case["in_a"])
    fe = front_end_psd({"gif": np.sqrt(smp["gif2_fold"])}, case["g_fe_db"], case["nf_db"])      # sum over images of |G_if|^2 with the same roll-off
    adc = np.full(len(f), adc_psd(case["snr_db"]))
    parts_pins = {"front_end": fe, **psd, "converter": adc}
    total_pins = sum(parts_pins.values())
    # gain at the evaluation frequencies, signal side (one image: the signal is at f itself)
    g_sig = np.interp(f_eval, f, smp["gif"]) ** 2
    gp = 10 ** (case["g_fe_db"] / 10) * Z_LOAD * g_sig                    # V^2/W from the antenna to the converter pins
    n_img = int(round(FS_ADC / fs_out))
    # as built: fold the 0 to 20 MHz density through |H|^2 at the 20 image frequencies of each output frequency
    hf = f_eval
    img = DEC.image_freqs(hf, FS_ADC, fs_out)
    ok = ~np.isnan(img)
    flat = np.where(ok, img, 0.0)
    h2 = np.abs(DEC.response(h, flat.ravel(), FS_ADC)).reshape(img.shape) ** 2
    h2_sig = np.abs(DEC.response(h, hf, FS_ADC)) ** 2

    def fold(s: np.ndarray) -> np.ndarray:
        s_at = np.interp(flat, f, s)
        return np.where(ok, h2 * s_at, 0.0).sum(axis=1)
    rounding = (dec_words["step_input_codes"] ** 2 / 12.0) / (fs_out / 2) * LSB_V ** 2          # V^2/Hz at the filter output, in converter-input volts (gain included)
    out: dict[str, Any] = {"f": hf, "gain_signal_db": 10 * np.log10(gp), "h_signal_db": 10 * np.log10(h2_sig), "n_images": n_img}
    ab_parts, id_parts = {}, {}
    for k, s in parts_pins.items():
        ab_parts[k] = fold(s) / h2_sig / gp                                # W/Hz at the antenna
        id_parts[k] = np.interp(hf, f, s) / gp
    ab_parts["decimator_rounding"] = rounding / h2_sig / gp
    id_parts["decimator_rounding"] = np.zeros_like(hf)
    out["as_built_w_hz"] = {k: v for k, v in ab_parts.items()}
    out["ideal_w_hz"] = {k: v for k, v in id_parts.items()}
    out["as_built_total_w_hz"] = sum(ab_parts.values())
    out["ideal_total_w_hz"] = sum(id_parts.values())
    out["total_pins_v2_hz"] = total_pins
    out["f_grid"] = f
    return out


def ideal_at(smp: dict[str, Any], case: dict[str, Any], f_eval: np.ndarray) -> dict[str, np.ndarray]:
    """The brick-wall reference alone, on any frequencies (up to the Nyquist frequency of the output rate it stands for): W/Hz at the antenna by part and in total."""
    f = smp["f"]
    psd = analog_psd({**smp["fold"], "gif": None}, case["temps_k"], case["en_v"], case["in_a"])
    fe = front_end_psd({"gif": np.sqrt(smp["gif2_fold"])}, case["g_fe_db"], case["nf_db"])
    parts_pins = {"front_end": fe, **psd, "converter": np.full(len(f), adc_psd(case["snr_db"]))}
    gp = 10 ** (case["g_fe_db"] / 10) * Z_LOAD * np.interp(f_eval, f, smp["gif"]) ** 2
    parts = {k: np.interp(f_eval, f, s) / gp for k, s in parts_pins.items()}
    return {"parts_w_hz": parts, "total_w_hz": sum(parts.values())}


def nf_db(n_w_hz: np.ndarray) -> np.ndarray:
    return 10 * np.log10(n_w_hz / kt0())


def dbm_hz(n_w_hz: np.ndarray) -> np.ndarray:
    return 10 * np.log10(n_w_hz / 1e-3)


def band_nf_db(f: np.ndarray, n_w_hz: np.ndarray, lo: float, hi: float) -> float:
    """Noise figure over a band: the integrated noise density over the integrated kT0 (equal weights), by the trapezoid rule on the grid."""
    m = (f >= lo) & (f <= hi)
    return float(10 * math.log10(np.trapezoid(n_w_hz[m], f[m]) / (kt0() * (f[m][-1] - f[m][0]))))


def band_floor_dbm(f: np.ndarray, n_w_hz: np.ndarray, lo: float, hi: float) -> float:
    m = (f >= lo) & (f <= hi)
    return float(10 * math.log10(np.trapezoid(n_w_hz[m], f[m]) / 1e-3))
