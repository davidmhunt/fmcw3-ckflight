"""ana-04 step 2: noise of the receive path to the decimated output (analysis/34_if_adc).

    ./run --native python3 analysis/34_if_adc/noise.py [--check] [--show] [--set NAME=VALUE ...]

Three noise sources are kept apart, all differential, one-sided densities, referred to the mixer's V200 (the voltage into its 200 ohm
reference load, adl5802 p4 fn 4, the reference of if_chain.py):
  mixer  the receive chain up to and including the mixer, from ana-03 through rf_inputs.py (the survey cascade's front end and
         rx_path.json's mixer core): V200 noise density
         sqrt(k T0 F_both G 200) with F the both-sideband noise figure and G the gain to the mixer output of the case;
  IF     the IF stage (pull-ups, input network, filter, U45, the ADC input network) from the LTspice noise run of if_chain
         (sim/if_sim.json), with the thermal noise of the mixer's own leg resistance taken out (it is in the mixer's noise figure);
  ADC    the LTC2292's own noise, from its SNR (adc_numbers.py), white over its Nyquist band, referred to the pins.
Then the noise is sampled at 40 MSPS (the analog noise above 20 MHz folds), passed through the decimation filter and folded into the
output band. The filter is the firmware's as built (fir_hpf_400khz_gain16.coe, 121 taps, decimation 20, response computed here from
the coefficients by a direct DFT sum) or a band-limited decimator (ideal: unity to w, nothing from fs_out - w up). The floor is given
in dBFS per hertz referred to the ADC input at the output frequency (the noise divided by the filter's power gain at that frequency, so
a signal at x dBFS at the ADC input sits x dBFS above it whatever the filter's gain): the as-built high-pass takes a signal at 100 kHz
down about 19 dB against its own passband gain and leaves the folded noise, and that shows here. 0 dBFS is the power of a full-scale sine, (1 V peak)^2 / 2 = 0.5 V^2.

Validity: the mixer noise is taken white to 100 MHz (the sheet gives one NF figure at 5.5 GHz); the analog noise above 100 MHz is
dropped (the IF gain there is below -20 dB); the ADC noise is white (its SNR is for a 5 MHz input at -1 dBFS and holds over the band
as a density by assumption); the FIR's output rounding (the top 16 of 32 accumulator bits, a step of 32 input codes, finding I14) is added to the
as-built floors since the ana-04 audit; the FIR's internal coefficient rounding is in the coefficients themselves. Cases (audit rules): typical; worst over tolerance and
supply (the mixer's tol cases; the IF's worst corner is simulated at 70 C, so its tolerance and ambient cannot be split: stated); worst
with the local temperature (the mixer's temp cases, and the gain curves of the IF network with every passive at its own local temperature,
clamped at its rating: the analytic shift of the corner envelope against the ambient-only one added to the simulated corners; U45 is the C
grade 0 to 70 C = the ambient range, so the clamp changes nothing there; the thermal noise of the IF passives at their local temperature
is not recomputed: stated). The IF stage's own noise referred to V200 in the noise figure of both worst cases is the larger of the
highest-gain corner's and the lowest-gain corner's (large_signal.py's LTspice noise run; ana-04 audit: the highest-gain corner alone
came out below the typical); the floors at the pins keep the highest-gain corner, whose noise at the pins is the highest.
"""
from __future__ import annotations

import csv
import json
import math
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))
import whatif  # noqa: E402
whatif.early(__doc__)           # --help, and the relaunch with the --set overrides (the targets are read at import)
import adc_numbers as AN  # noqa: E402
import ifwhatif  # noqa: E402
import if_chain as IC  # noqa: E402
import if_model as M  # noqa: E402
import rf_inputs as RFI  # noqa: E402
import targets as T  # noqa: E402

SIM = HERE / "sim"
OUT = SIM / "noise.json"
K_B = 1.380649e-23
T0 = 290.0                      # the reference of the noise figure (rx_path.py T0, IEEE)
R200 = M.V200_LOAD_OHM
FS_ADC = 40e6                   # fir_compiler_0.xci Sample_Frequency 40.0 (docs/firmware-asbuilt.md section 3); the ADC clock
DECIM = 20                      # fir_compiler_0.xci Decimation_Rate 20
COE = ROOT / "analysis" / "33_rf_chain" / "data" / "fir_hpf_400khz_gain16.coe"   # identical to the firmware file at the commit below
FW_COMMIT = "cb7f097eaf21b407d9dcd2f65e28b1143f1d12d5"                             # docs/firmware-asbuilt.md
FW_COE_PATH = ROOT / "runs" / "fnd-01" / "fw" / "fir_hpf_400khz_gain16.coe"
RX_JSON = ROOT / "analysis" / "33_rf_chain" / "rx_path.json"
DF = 10e3                       # the grid of the fold sums
FULL_SCALE_W = 0.5              # V^2: a full-scale sine of 1 V peak (span 2 V p-p, adc_numbers span_vpp)
MIXER_CASES = ("typ", "tol_low", "tol_high", "temp_low", "temp_high")


def load_coe(path: Path = COE) -> np.ndarray:
    """The coefficients of a Vivado .coe file (radix 10)."""
    text = path.read_text()
    m = re.search(r"CoefData\s*=\s*([^;]+);", text, re.S)
    return np.array([float(x) for x in m.group(1).replace("\n", " ").split(",") if x.strip()])


def fir_power(h: np.ndarray, f: np.ndarray, fs: float = FS_ADC) -> np.ndarray:
    """|H(f)|^2 by the direct sum of the coefficients (no FFT: a second method for the test)."""
    n = np.arange(len(h))
    z = np.exp(-2j * np.pi * np.outer(f, n) / fs)
    return np.abs(z @ h) ** 2


def mixer_v200(case: str) -> dict:
    """The receive chain to the mixer output of a case: the survey cascade of ana-03 for the front end and rx_path.json for the
    mixer core (rf_inputs.py names every key)."""
    r = RFI.row(case)
    f_both, g = 10 ** (float(r["nf_both_sidebands_db"]) / 10), 10 ** (float(r["gain_to_mixer_output_db"]) / 10)
    f_one = 10 ** (float(r["nf_single_count_db"]) / 10)
    return {"case": case, "gain_db": float(r["gain_to_mixer_output_db"]), "nf_both_db": float(r["nf_both_sidebands_db"]),
            "nf_single_db": float(r["nf_single_count_db"]), "f_both": f_both, "f_single": f_one, "g": g,
            "v200_nv": math.sqrt(K_B * T0 * f_both * g * R200) * 1e9, "kt_g_200": K_B * T0 * g * R200}


def analog_curves():
    """Pins noise densities (nV/rtHz, ex the mixer leg resistance) and gain curves (linear, re V200) from the LTspice stage."""
    raw = json.loads((SIM / "if_sim.json").read_text())
    nl = M.netlist()
    out = {"if": {}, "gain": {}}
    for k in ("typ", raw["meta"]["noise_corner"]):
        c = raw["noise"][k]
        f = np.asarray(c["f"], float)
        on = np.asarray(c["onoise_nv"], float)
        fg, gg = IC.curve(raw["corners"][k])
        g_lin = 10 ** (np.interp(np.log10(f), np.log10(fg), gg) / 20)
        t_c = raw["corners"][k]["T_c"]
        rint = M.values("a", None, 25.0, nl)["rint_leg"] if k == "typ" else M.values("a", raw["corners"][k]["signs"], t_c, nl)["rint_leg"]
        ge = g_lin * R200 / (2 * rint + R200)
        n_rint = np.sqrt(4 * K_B * (t_c + 273.15) * 2 * rint) * ge * 1e9
        on_if = np.sqrt(np.maximum(on ** 2 - n_rint ** 2, 0))
        out["if"][k] = {"f": f, "pins_nv": on_if, "gain": g_lin}
    cors = {k: v for k, v in raw["corners"].items() if k != "b"}
    fg = np.asarray(cors["typ"]["f"], float)
    allg = np.array([10 ** (np.asarray(c["gain_db"], float) / 20) for c in cors.values()])
    out["gain"] = {"f": fg, "typ": 10 ** (np.asarray(cors["typ"]["gain_db"], float) / 20), "hi": allg.max(0), "lo": allg.min(0)}
    # the third case: every passive at its own local temperature (clamped at its rating). As in if_chain.py the analytic model gives the shift
    # of the corner envelope against the ambient-only envelope at each frequency and it is added to the simulated corner curves.
    env_a = M.envelope(fg, "a", nl=nl)
    env_l = M.envelope(fg, "a", nl=nl, local=M.local_temps(nl))
    out["gain"]["hi_wt"] = out["gain"]["hi"] * 10 ** ((env_l["hi_db"] - env_a["hi_db"]) / 20)
    out["gain"]["lo_wt"] = out["gain"]["lo"] * 10 ** ((env_l["lo_db"] - env_a["lo_db"]) / 20)
    out["noise_corner"] = raw["meta"]["noise_corner"]
    return out


def interp(f_src, y_src, f):
    return np.interp(np.log10(f), np.log10(f_src), y_src)


def adc_density_pins_v(which: str) -> float:
    """One-sided density of the ADC's noise at its pins, V/rtHz differential, white over its Nyquist band."""
    d = AN.adc_noise(FS_ADC)[which]
    return d["density_nv_rthz"] * 1e-9


def sample_fold(f_grid, s_fn):
    """Noise density at the ADC output samples: the analog density sampled at 40 MSPS folds the images m*40 MHz +- f (to 100 MHz)."""
    tot = np.zeros_like(f_grid)
    for m in range(0, 3):
        for sgn in (+1, -1):
            if m == 0 and sgn == -1:
                continue
            ff = m * FS_ADC + sgn * f_grid
            ok = (ff >= 1e3) & (ff <= 100e6)
            tot[ok] += s_fn(np.where(ok, ff, 1e3))[ok]
    return tot


def to_output(s_samp, f_grid, hp, fs_out, w, kind):
    """Fold the sampled noise density s_samp (V^2/Hz on f_grid, 0 to 20 MHz) into the output band 0 to fs_out/2.
    Returns f_o and the density at the filter output divided by the filter's power gain at f_o (referred to the ADC input)."""
    nb = int(round(fs_out / 2 / DF))
    f_o = DF * np.arange(1, nb + 1)
    out = np.zeros(nb)
    gain_o = np.interp(f_o, f_grid, hp)
    img = np.zeros(nb)
    for i, fo in enumerate(f_o):
        acc = 0.0
        for k in range(0, int(FS_ADC / 2 // fs_out) + 2):
            for sgn in ((+1,) if k == 0 else (+1, -1)):
                fi = k * fs_out + sgn * fo
                if fi <= 0 or fi > FS_ADC / 2:
                    continue
                if kind == "bandlimited":
                    acc += float(np.interp(fi, f_grid, s_samp)) * (1.0 if fi <= w else 0.0)
                else:
                    acc += float(np.interp(fi, f_grid, s_samp * hp))
        img[i] = acc
    if kind == "bandlimited":
        out = img
        gain_o = np.ones(nb)
    else:
        out = img / gain_o
    return f_o, out, gain_o


# fir_compiler_0.xci (cb7f097): C_ACCUM_PATH_WIDTHS 32, Output_Width 16, Coefficient_Fractional_Bits 11: the output is the
# accumulator's top 16 bits, a step of 2^16 / 2^11 = 32 input codes (ana-04 audit, finding I14)
FIR_OUT_STEP_CODES = 2 ** (32 - 16) / 2 ** 11
LSB_V = 2.0 / 4096


def fir_rounding(g_o, fs_out):
    """The FIR output's rounding noise (white, step^2 / 12 over 0 to fs_out/2) referred to the ADC input by the filter's power
    gain at each output frequency g_o (V^2/Hz)."""
    return (FIR_OUT_STEP_CODES * LSB_V) ** 2 / 12 / (fs_out / 2) / np.asarray(g_o)


def dbfs(v2):
    return 10 * np.log10(np.maximum(v2, 1e-300) / FULL_SCALE_W)


def derive():
    ts = T.load("default")
    p = T.params(ts)
    if_max, if_str, if_min = (p[k]["value"] for k in ("if_max_hz", "if_max_stretch_hz", "if_min_hz"))
    fs_req = p["sample_rate_hz"]["value"]
    h = load_coe()
    f_grid = np.arange(DF, FS_ADC / 2 + DF / 2, DF)
    hp = fir_power(h, f_grid)
    ac = analog_curves()
    ncor = ac["noise_corner"]
    rho = json.loads(RX_JSON.read_text())["handover"]["source"]["rho"]

    # ---- the three sources at V200 (the input-referred comparison) --------------------------------------------------------------------
    probes = {"100 kHz": 1e5, "1 MHz": 1e6, "if_max": if_max}
    mixers = {c: mixer_v200(c) for c in MIXER_CASES}
    ifref = {}
    for k, d in ac["if"].items():
        ifref[k] = {name: float(interp(d["f"], d["pins_nv"] / d["gain"], f)) for name, f in probes.items()}
    # ana-04 audit: the worst cases took the highest-gain corner's IF noise, which referred to V200 is lower than the typical. The
    # lowest-gain corner's own noise run (large_signal.py, LTspice, 100 kHz and 1 MHz) scales the typical curve by its ratio, held
    # beyond 1 MHz; the worst cases use the larger of the two corners' input-referred IF noise at each probe.
    lsn = json.loads((SIM / "large_signal.json").read_text())["noise"]
    sim = json.loads((SIM / "if_sim.json").read_text())["corners"]

    def _g(c, f):
        return 10 ** (np.interp(np.log10(f), np.log10(sim[c]["f"]), sim[c]["gain_db"]) / 20)
    fr = np.asarray(lsn["noise_lo"]["f"], float)
    rat = np.array([(lsn["noise_lo"]["onoise_nv"][i] / _g(lsn["corner"], f)) / (lsn["noise_typ"]["onoise_nv"][i] / _g("typ", f))
                    for i, f in enumerate(fr)])
    ifref["lowest_gain"] = {name: ifref["typ"][name] * float(np.interp(np.log10(f), np.log10(fr), rat)) for name, f in probes.items()}
    ifref["worst"] = {name: max(ifref[ncor][name], ifref["lowest_gain"][name]) for name in probes}
    ifref_corner = {name: (ncor if ifref[ncor][name] >= ifref["lowest_gain"][name] else lsn["corner"]) for name in probes}
    g_lo = {name: float(interp(ac["gain"]["f"], ac["gain"]["lo"], f)) for name, f in probes.items()}
    g_lo_wt = {name: float(interp(ac["gain"]["f"], ac["gain"]["lo_wt"], f)) for name, f in probes.items()}
    g_typ = {name: float(interp(ac["gain"]["f"], ac["gain"]["typ"], f)) for name, f in probes.items()}
    g_ref = {"typ": g_typ, "lo": g_lo, "lo_wt": g_lo_wt}
    adc_pins = {w: AN.adc_noise(FS_ADC)[w]["density_nv_rthz"] for w in ("typ", "min")}
    adc_ref = {"typ": {n: adc_pins["typ"] / g_typ[n] for n in probes}, "min_at_lowest_gain": {n: adc_pins["min"] / g_lo[n] for n in probes}}
    out = {"source": "analysis/34_if_adc/noise.py", "reference": "V200 (adl5802 p4 fn 4), differential, one-sided densities",
           "fw_commit": FW_COMMIT, "coe": str(COE.relative_to(ROOT)), "taps": len(h), "decimation": DECIM, "fs_adc_hz": FS_ADC,
           "probes_hz": probes, "rho": rho,
           "mixer": {c: {k: v for k, v in m.items() if k not in ("f_both", "f_single", "g", "kt_g_200")} for c, m in mixers.items()},
           "if_stage_v200_nv": ifref, "adc_pins_nv": adc_pins, "adc_v200_nv": adc_ref, "gain_lin": {"typ": g_typ, "lowest": g_lo, "lowest_local_temperature": g_lo_wt}}

    # ---- cases: (name, mixer case for the floor, mixer case for the figure, IF corner, ADC SNR, gain envelope for the mixer's noise at the pins)
    # (last: the lowest-gain curve the ADC noise is referred through)
    cases = {"typical": ("typ", "typ", "typ", "typ", "typ", "typ"),
             "worst over tolerance": ("tol_high", "tol_low", "worst", "min", "hi", "lo"),
             "worst with the local temperature": ("temp_high", "temp_low", "worst", "min", "hi_wt", "lo_wt")}
    out["if_worst_corner"] = ifref_corner
    # ---- the receive noise figure (analog, before the decimator) -----------------------------------------------------------------------
    nf = {}
    for name, (mf, mn, ik, adc, gk, gl) in cases.items():
        m = mixers[mn]
        row = {}
        for pn, f in probes.items():
            v_m = m["v200_nv"]
            v_if = ifref[ik][pn]
            gg = g_ref[gl][pn]
            v_adc = (adc_pins["typ"] if adc == "typ" else adc_pins["min"]) / gg
            ex = (v_if ** 2 + v_adc ** 2) / v_m ** 2
            row[pn] = {"mixer_v200_nv": v_m, "if_v200_nv": v_if, "adc_v200_nv": v_adc, "excess_ratio": ex,
                       "nf_both_db": 10 * math.log10(m["f_both"] * (1 + ex)), "nf_single_db": 10 * math.log10(m["f_single"] + m["f_both"] * ex),
                       "if_adc_added_db": 10 * math.log10(1 + ex), "nf_mixer_chain_both_db": m["nf_both_db"], "nf_mixer_chain_single_db": m["nf_single_db"]}
        nf[name] = row
    out["nf_analog"] = nf

    # ---- floors at the decimated output ---------------------------------------------------------------------------------------------------
    rates = {"as built (2 MSPS)": (FS_ADC / DECIM, FS_ADC / DECIM / 2), "required (%g MSPS)" % (fs_req / 1e6): (fs_req, if_max),
             "stretch (8 MSPS)": (8e6, if_str)}
    dec = {"as-built FIR (121 taps, decimate 20)": ("fir", rates["as built (2 MSPS)"])}
    for rn, (fo, w) in rates.items():
        dec["band-limited, %s" % rn] = ("bandlimited", (fo, w))
    floors = {}
    for name, (mf, mn, ik, adc, gk, gl) in cases.items():
        m = mixers[mf]
        d_if = ac["if"][ncor if ik == "worst" else ik]     # at the pins the highest-gain corner's noise is the highest (a floor in dBFS)
        gcur = ac["gain"][gk]
        gf = ac["gain"]["f"]

        def s_mixer(ff, m=m, gcur=gcur):
            return (m["v200_nv"] * 1e-9 * 10 ** (np.interp(np.log10(ff), np.log10(gf), 20 * np.log10(gcur)) / 20)) ** 2

        def s_if(ff, d_if=d_if):
            return (interp(d_if["f"], d_if["pins_nv"], ff) * 1e-9) ** 2
        s_adc_flat = (adc_density_pins_v("typ" if adc == "typ" else "min")) ** 2
        comps = {"mixer": sample_fold(f_grid, s_mixer), "IF stage": sample_fold(f_grid, s_if), "ADC": np.full_like(f_grid, s_adc_flat)}
        # the ADC noise is already at its output samples (not folded again)
        fl = {}
        for dn, (kind, (fo, w)) in dec.items():
            res = {}
            tot = None
            for cn, s in comps.items():
                f_o, n_eq, g_o = to_output(s, f_grid, hp, fo, w, kind)
                res[cn] = n_eq
                tot = n_eq if tot is None else tot + n_eq
            if kind == "fir":                       # the as-built core's output rounding (finding I14), referred to the input
                res["FIR rounding"] = fir_rounding(g_o, fo)
                tot = tot + res["FIR rounding"]
            res["total"] = tot
            band = (f_o >= if_min) & (f_o <= min(w, fo / 2))
            pts = {}
            for fp in (1e5, 5e5, 9e5) if fo <= 2.5e6 else (1e5, 1e6, w):
                i = int(np.argmin(abs(f_o - fp)))
                pts["%.0f kHz" % (f_o[i] / 1e3)] = {"f_hz": float(f_o[i]), "filter_gain_db": float(10 * math.log10(g_o[i])) if kind == "fir" else 0.0,
                                                  **{cn: float(dbfs(res[cn][i])) for cn in res}}
            integ = {cn: float(dbfs(np.sum(res[cn][band]) * DF)) for cn in res}
            fl[dn] = {"fs_out_hz": fo, "w_hz": w, "points_dbfs_per_hz": pts, "band_integrated_dbfs": integ,
                      "band_hz": [float(f_o[band][0]), float(f_o[band][-1])], "grid": {"f_hz": f_o[::5].tolist(),
                      "total_dbfs": dbfs(tot)[::5].tolist()}}
        floors[name] = fl
    out["floors"] = floors

    # ---- the fold factor: white unit noise through the filter, against a band-limited decimator ------------------------------------------------
    one = np.ones_like(f_grid)
    ff = {}
    f_o, as_built, g_o = to_output(one, f_grid, hp, FS_ADC / DECIM, FS_ADC / DECIM / 2, "fir")
    f_o, bl, _ = to_output(one, f_grid, hp, FS_ADC / DECIM, FS_ADC / DECIM / 2, "bandlimited")
    for fp in (1e5, 2e5, 4e5, 5e5, 7e5, 9e5):
        i = int(np.argmin(abs(f_o - fp)))
        ff["%.0f kHz" % (f_o[i] / 1e3)] = {"filter_gain_db": float(10 * math.log10(g_o[i])), "folded_over_signal_db": float(10 * math.log10(as_built[i])),
                                           "fold_factor_db_vs_bandlimited": float(10 * math.log10(as_built[i] / bl[i]))}
    out["fold_factor"] = {"rate_hz": FS_ADC / DECIM, "points": ff, "images": int(FS_ADC / 2 / (FS_ADC / DECIM)),
                          "note": "folded noise over the noise of an ideal band-limited decimator, white noise in, both referred to the ADC input at the output frequency; "
                                  "10 log10(20 images / 2) = 10 dB would be the no-gain unfiltered fold; the high-pass's attenuation of the signal adds to it"}
    out["fir"] = {"gain_at_dc_db": float(10 * math.log10(fir_power(h, np.array([0.0]))[0])),
                  "gain_100kHz_db": float(10 * math.log10(fir_power(h, np.array([1e5]))[0])),
                  "gain_500kHz_db": float(10 * math.log10(fir_power(h, np.array([5e5]))[0])),
                  "gain_5MHz_db": float(10 * math.log10(fir_power(h, np.array([5e6]))[0])),
                  "gain_10MHz_db": float(10 * math.log10(fir_power(h, np.array([10e6]))[0])),
                  "gain_20MHz_db": float(10 * math.log10(fir_power(h, np.array([20e6]))[0])),
                  "gain_1_20MHz_ripple_db": [float(10 * math.log10(hp[(f_grid >= 1e6)].min())), float(10 * math.log10(hp[(f_grid >= 1e6)].max()))]}
    return out


def show(d):
    L = []
    L.append("noise (V200, nV/rtHz) at 100 kHz: mixer typ %.1f, tol_low %.1f, tol_high %.1f; IF stage typ %.1f, worst %.1f; ADC at the pins %.1f (typ) %.1f (min SNR)" % (
        d["mixer"]["typ"]["v200_nv"], d["mixer"]["tol_low"]["v200_nv"], d["mixer"]["tol_high"]["v200_nv"], d["if_stage_v200_nv"]["typ"]["100 kHz"],
        d["if_stage_v200_nv"][[k for k in d["if_stage_v200_nv"] if k != "typ"][0]]["100 kHz"], d["adc_pins_nv"]["typ"], d["adc_pins_nv"]["min"]))
    for name, row in d["nf_analog"].items():
        for pn, r in row.items():
            L.append("NF %-34s at %-8s mixer %.1f IF %.1f ADC %.1f nV: both-sideband NF %.2f dB (mixer chain %.2f, IF+ADC add %.2f); single-count %.2f dB" % (
                name, pn, r["mixer_v200_nv"], r["if_v200_nv"], r["adc_v200_nv"], r["nf_both_db"], r["nf_mixer_chain_both_db"], r["if_adc_added_db"], r["nf_single_db"]))
    for name, fl in d["floors"].items():
        for dn, r in fl.items():
            ip = r["band_integrated_dbfs"]
            L.append("floor %-33s %-42s integrated %.1f dBFS (mixer %.1f IF %.1f ADC %.1f) over %.0f to %.0f kHz" % (
                name, dn, ip["total"], ip["mixer"], ip["IF stage"], ip["ADC"], r["band_hz"][0] / 1e3, r["band_hz"][1] / 1e3))
            for k, pt in r["points_dbfs_per_hz"].items():
                L.append("      %-9s filter %.1f dB: total %.1f dBFS/Hz (mixer %.1f IF %.1f ADC %.1f)" % (k, pt["filter_gain_db"], pt["total"], pt["mixer"], pt["IF stage"], pt["ADC"]))
    for k, v in d["fold_factor"]["points"].items():
        L.append("fold %-8s filter gain %.1f dB, folded noise over band-limited %.1f dB" % (k, v["filter_gain_db"], v["fold_factor_db_vs_bandlimited"]))
    return "\n".join(L)


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="rebuild in memory and compare with sim/noise.json; writes nothing")
    ap.add_argument("--show", action="store_true", help="print the tables of the committed file")
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE",
                    help="override for one run, nothing written: a target of the set (sample_rate_hz, if_max_hz, ...)")
    a = ap.parse_args(argv)
    if a.show:
        print(show(json.loads(OUT.read_text())))
        return 0
    if a.set:
        ifwhatif.check_names(a.set, ifwhatif.TargetNames(), "noise")
        d = derive()
        ifwhatif.keep("noise.json", d)
        ifwhatif.compare(a.set, show(json.loads(OUT.read_text())), show(d))
        return 0
    d = derive()
    text = json.dumps(d, indent=1) + "\n"
    if a.check:
        if json.loads(OUT.read_text()) != json.loads(text):
            print("stale: sim/noise.json differs from what the inputs give now")
            return 1
        print("noise: sim/noise.json is current")
        return 0
    OUT.write_text(text)
    print(show(d))
    print("wrote %s" % OUT.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
