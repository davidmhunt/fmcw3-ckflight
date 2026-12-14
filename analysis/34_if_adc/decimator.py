"""ana-04 step 4: aliasing and the decimator (analysis/34_if_adc).

    ./run --native python3 analysis/34_if_adc/decimator.py [--check] [--show] [--set NAME=VALUE ...]

What the decimation filter has to do so that what folds into the output band costs at most the noise-figure allowance of
limits.yaml (alias_rejection_db), given the analog roll-off of the IF chain, and whether a candidate does it:

  requirement  (1) the limit as set: a flat stop band from the edge fs_out - if_max to the ADC Nyquist (20 MHz), no credit for the
               analog roll-off, 10 log10((M - 1)/(10^(0.5/10) - 1)) with M the decimation ratio (tools/limits.py);
               (2) the same with credit for the analog response: the density of the noise (mixer + IF stage shaped by the analog gain,
               ADC flat, noise.py) in each image band against its density in the output band, so a flat stop band of R dB costs
               sum_k r_k (W_k / w) 10^(-R/10) with r_k the density ratio and W_k the width of image band k (k fs_out +- w);
  filters      the firmware's as-built high-pass (fir_hpf_400khz_gain16.coe), the firmware repo's fir20.coe at its own 2 MSPS and
               at the required rate, and a candidate low-pass designed here (weighted least squares, 16-bit coefficients) for the required
               and the stretch rate;
  cost         the excess noise at the output against an ideal band-limited decimator (noise.py to_output), integrated over the
               20 kHz to if_max band and its worst point, for the typical and the worst-tolerance noise;
  tones        where the 1.1 MHz switching tone of the buck converters (U17 to U19, LMR51420 Y variant, 0.95 to 1.25 MHz) and its
               harmonics land at each output rate, and the frequency U17 settles at in the frequency fold-back of ana-01.

The tone's amplitude at the ADC is ana-05's (supply-borne spurs); this step gives where it lands, the analog gain and the
decimator's attenuation there. Cases are those of noise.py. The candidate keeps a flat pass band (the high-pass corner of the
as-built filter belongs to the usable-range window of step 3 and is not designed here).
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))
import whatif  # noqa: E402
whatif.early(__doc__)           # --help, and the relaunch with the --set overrides (the targets are read at import)
import ifwhatif  # noqa: E402
import limits as L  # noqa: E402
import noise as N  # noqa: E402
import targets as T  # noqa: E402

SIM = HERE / "sim"
DATA = HERE / "data"
OUT = SIM / "decimator.json"
BUCKS = ROOT / "analysis" / "31_power" / "sim" / "bucks.json"
FIR20 = ROOT / "analysis" / "30_requirements" / "data" / "fir20.coe"      # byte copy of the firmware repo's, commit cb7f097 (README there)
FIR20_FW = ROOT / "runs" / "fnd-01" / "fw" / "fir20.coe"
COE_BITS = 16                   # fir_compiler_0.xci Coefficient_Width 16
PASS_RIPPLE_DB = 0.25           # the filter's share of the +-1 dB flatness limit (the analog response takes the rest, step 5)
MARGIN_DB = 3.0                 # design margin of the stop band over the flat requirement
TONE_HARMONICS = 8
FW_FILES = {                    # firmware file and line each requirement replaces (commit cb7f097, docs/firmware-asbuilt.md section 3)
    "coefficient_file": ["FMCW3.srcs/sources_1/ip/fir_compiler_0/fir_compiler_0.xci", 15],
    "decimation_rate": ["FMCW3.srcs/sources_1/ip/fir_compiler_0/fir_compiler_0.xci", 21],
    "coefficient_width": ["FMCW3.srcs/sources_1/ip/fir_compiler_0/fir_compiler_0.xci", 35],
    "no_fir_valid_every_20": ["FMCW3.srcs/sources_1/new/adc.vhd", 130],
    "fir_instances": ["FMCW3.srcs/sources_1/new/adc.vhd", 103],
    "filter_design": ["fir_generator.py", 9],
}


def coe_path(name: str) -> Path:
    return {"fir20": FIR20}[name]


def quantise(h: np.ndarray, bits: int = COE_BITS) -> np.ndarray:
    """Coefficients as the FIR core holds them: scaled so the largest magnitude fills the signed word, rounded."""
    full = 2 ** (bits - 1) - 1
    s = full / np.max(np.abs(h))
    return np.round(h * s) / s


def ls_lowpass(taps: int, w: float, edge: float, wt: float) -> np.ndarray:
    """Linear-phase (symmetric, odd length) weighted least-squares low-pass: pass 0 to w towards 1, stop edge to 20 MHz towards 0 with
    weight wt, the transition left free; numpy only. Unit sum (0 dB at DC)."""
    m = (taps - 1) // 2
    fp = np.linspace(0, w, 400)
    fs_ = np.linspace(edge, N.FS_ADC / 2, 1600)
    f = np.concatenate([fp, fs_])
    d = np.concatenate([np.ones_like(fp), np.zeros_like(fs_)])
    wgt = np.sqrt(np.concatenate([np.ones_like(fp), np.full_like(fs_, wt) * len(fp) / len(fs_)]))
    basis = np.cos(2 * np.pi * np.outer(f, np.arange(m + 1)) / N.FS_ADC)
    basis[:, 1:] *= 2
    a = np.linalg.lstsq(basis * wgt[:, None], d * wgt, rcond=None)[0]
    h = np.concatenate([a[:0:-1], a])
    return h / h.sum()


def design(fs_out: float, w: float, edge: float, req_db: float):
    """The shortest odd-length weighted-least-squares low-pass (pass 0 to w, stop edge to 20 MHz) whose stop band, with 16-bit
    coefficients, is req_db + MARGIN_DB below the pass band and whose pass-band ripple is within PASS_RIPPLE_DB."""
    f = np.arange(N.DF, N.FS_ADC / 2 + N.DF / 2, N.DF)
    for taps in range(21, 401, 2):
        for wt in (1, 3, 10, 30, 100, 300, 1000):
            h = ls_lowpass(taps, w, edge, wt)
            m = metrics(quantise(h), f, w, edge)
            if m["stop_rejection_db"] >= req_db + MARGIN_DB and m["pass_ripple_db"] <= PASS_RIPPLE_DB:
                return h, m, wt
    raise RuntimeError("no filter up to 400 taps")


def metrics(h: np.ndarray, f: np.ndarray, w: float, edge: float) -> dict:
    p = N.fir_power(h, f)
    band = (f >= 20e3) & (f <= w)
    ref = np.mean(p[band])
    db = 10 * np.log10(p / ref)
    stop = f >= edge
    return {"taps": len(h), "pass_ripple_db": float((db[band].max() - db[band].min()) / 2),
            "pass_droop_at_w_db": float(db[np.argmin(abs(f - w))]),
            "stop_rejection_db": float(-db[stop].max()), "stop_edge_hz": edge,
            "dc_gain_db": float(10 * math.log10(N.fir_power(h, np.array([0.0]))[0]))}


def noise_density(case: str, ac: dict, mixers: dict, f_grid: np.ndarray) -> np.ndarray:
    """The total noise density at the ADC pins sampled at 40 MSPS (V^2/Hz): mixer and IF stage folded by the sampling, ADC flat."""
    typ = case == "typical"
    m = mixers["typ" if typ else "tol_high"]
    ik = "typ" if typ else ac["noise_corner"]
    gcur, gf = ac["gain"]["typ" if typ else "hi"], ac["gain"]["f"]
    d_if = ac["if"][ik]

    def s_mixer(ff):
        return (m["v200_nv"] * 1e-9 * 10 ** (np.interp(np.log10(ff), np.log10(gf), 20 * np.log10(gcur)) / 20)) ** 2

    def s_if(ff):
        return (N.interp(d_if["f"], d_if["pins_nv"], ff) * 1e-9) ** 2
    s_adc = N.adc_density_pins_v("typ" if typ else "min") ** 2
    return N.sample_fold(f_grid, s_mixer) + N.sample_fold(f_grid, s_if) + s_adc


def excess(s: np.ndarray, f_grid: np.ndarray, hp: np.ndarray, fs_out: float, w: float, if_min: float) -> dict:
    """Folded noise over an ideal band-limited decimator at the same rate, referred to the ADC input (noise.py to_output)."""
    f_o, tot, _ = N.to_output(s, f_grid, hp, fs_out, w, "fir")
    _, bl, _ = N.to_output(s, f_grid, hp, fs_out, w, "bandlimited")
    band = (f_o >= if_min) & (f_o <= w)
    ratio = tot[band] / bl[band]
    return {"integrated_db": float(10 * math.log10(tot[band].sum() / bl[band].sum())), "worst_point_db": float(10 * math.log10(ratio.max())),
            "worst_point_hz": float(f_o[band][np.argmax(ratio)])}


def image_bands(fs_out: float, w: float):
    """Image bands k fs_out +- w inside 0 to the ADC Nyquist: (k, lo, hi), clipped at 20 MHz."""
    out, k = [], 1
    while k * fs_out - w < N.FS_ADC / 2:
        out.append((k, k * fs_out - w, min(k * fs_out + w, N.FS_ADC / 2)))
        k += 1
    return out


def requirement(s: np.ndarray, f_grid: np.ndarray, fs_out: float, w: float, if_min: float, allowance_db: float, m_ratio: int) -> dict:
    eps = 10 ** (allowance_db / 10) - 1
    inband = (f_grid >= if_min) & (f_grid <= w)
    s_in = s[inband].mean()
    rows, weight = [], 0.0
    for k, lo, hi in image_bands(fs_out, w):
        sel = (f_grid >= lo) & (f_grid <= hi)
        r = float(s[sel].mean() / s_in)
        wk = (hi - lo) / (w - if_min)
        rows.append({"k": k, "lo_hz": lo, "hi_hz": hi, "density_ratio_db": 10 * math.log10(r), "width_ratio": wk})
        weight += r * wk
    return {"flat_no_credit_db": L.alias_rejection_db(m_ratio, allowance_db), "flat_with_credit_db": 10 * math.log10(weight / eps),
            "bands": rows, "image_weight": weight, "allowance_db": allowance_db}


def tone_table(fs_list: dict, ac: dict, filters: dict, f_grid: np.ndarray):
    """The switching tone and its harmonics at each output rate: where it lands, the analog gain there (re 100 kHz, highest corner)
    and each filter's gain at the tone against its gain at the frequency it lands on (a signal of the same amplitude there)."""
    b = json.loads(BUCKS.read_text())
    fsw = b["lmr"]["fsw"]["Y"]
    ton_min = b["lmr"]["ton_min_s"]
    vin_hi = b["vin_v"]["max"]
    rail = b["rails"]["1V0"]["by_case"]["ambient"]
    fb = {"vout_min_v": rail["vout_min_v"], "vout_max_v": rail["vout_max_v"], "vin_v": vin_hi, "t_on_min_s": ton_min,
          "f_hz": [min(fsw["max"], v / (vin_hi * ton_min)) for v in (rail["vout_min_v"], b["rails"]["1V0"]["vout_v"]["typ"], rail["vout_max_v"])],
          "starts_above_vin_v": {"typ": b["summary"]["1V0"]["vin_foldback_typ_v"], "fsw_max": b["summary"]["1V0"]["vin_foldback_fsw_max_v"],
                                 "worst": b["summary"]["1V0"]["vin_foldback_worst_v"]},
          "note": "t_on_min is the sheet's typical 70 ns (p5, no min or max); the frequency settles at Vout/(Vin t_on_min) above the fold-back voltage "
                  "(ti-lmr51420 p13 eq. 4 and 6); with the input at most 12.6 V it stays within the sheet's own 0.95 to 1.25 MHz"}
    f_fb_lo, f_fb_typ, f_fb_hi = fb["f_hz"]
    cases = {"fsw min": fsw["min"], "fsw typ": fsw["typ"], "fsw max": fsw["max"], "U17 fold-back low": min(fb["f_hz"]),
             "U17 fold-back high": max(fb["f_hz"])}
    g = ac["gain"]
    g_ref = float(N.interp(g["f"], g["typ"], 1e5))
    rows = []
    for cn, f0 in cases.items():
        for n in range(1, TONE_HARMONICS + 1):
            ft = n * f0
            if ft >= N.FS_ADC / 2:
                continue
            row = {"case": cn, "harmonic": n, "f_hz": ft, "analog_gain_db": float(20 * math.log10(N.interp(g["f"], g["hi"], ft) / g_ref)),
                   "rates": {}}
            for rn, (fs_out, w, _m) in fs_list.items():
                a = ft % fs_out
                a = fs_out - a if a > fs_out / 2 else a
                entry = {"lands_hz": float(a), "in_band": bool(20e3 <= a <= w), "folds": bool(ft > fs_out / 2)}
                f_land = max(a, f_grid[0])
                entry["filters_db"] = {fn: float(10 * math.log10(np.interp(ft, f_grid, fl["power"]) / np.interp(f_land, f_grid, fl["power"])))
                                       for fn, fl in filters.items() if fl["rate"] == rn}
                row["rates"][rn] = entry
            rows.append(row)
    return {"fold_back": fb, "fsw_hz": fsw, "rows": rows, "analog_reference_hz": 1e5}


def derive():
    ts = T.load("default")
    p = T.params(ts)
    if_max, if_str, if_min = (p[k]["value"] for k in ("if_max_hz", "if_max_stretch_hz", "if_min_hz"))
    fs_req = p["sample_rate_hz"]["value"]
    lims = L.load("default")
    flat = lims["alias_rejection_db"]
    edge = lims["alias_stopband_edge_hz"]
    allowance = L.NF_ALLOWANCE_DB
    f_grid = np.arange(N.DF, N.FS_ADC / 2 + N.DF / 2, N.DF)
    ac = N.analog_curves()
    mixers = {c: N.mixer_v200(c) for c in N.MIXER_CASES}
    dens = {c: noise_density(c, ac, mixers, f_grid) for c in ("typical", "worst over tolerance")}
    h_asb = N.load_coe()
    h_20 = N.load_coe(FIR20)
    fs_str = 8e6
    rates = {"as built 2 MSPS": (2e6, 1e6, int(round(N.FS_ADC / 2e6))), "required %g MSPS" % (fs_req / 1e6): (fs_req, if_max, int(round(N.FS_ADC / fs_req))),
             "stretch 8 MSPS": (fs_str, if_str, int(round(N.FS_ADC / fs_str)))}
    rn_req, rn_str = list(rates)[1], list(rates)[2]
    out = {"source": "analysis/34_if_adc/decimator.py", "fw_commit": N.FW_COMMIT, "firmware_files": FW_FILES, "allowance_db": allowance,
           "limits": {"alias_rejection_db": [flat["value"], flat["value_goal"]], "alias_stopband_edge_hz": [edge["value"], edge["value_goal"]]}}

    # ---- requirement per rate, with and without credit for the analog roll-off
    req = {}
    for rn, (fs_out, w, m_ratio) in rates.items():
        req[rn] = {"fs_out_hz": fs_out, "w_hz": w, "ratio": m_ratio, "stop_edge_hz": fs_out - w,
                   **{c: requirement(dens[c], f_grid, fs_out, w, if_min, allowance, m_ratio) for c in dens}}
    out["requirement"] = req

    # ---- candidate filters
    cand = {}
    for rn in (rn_req, rn_str):
        fs_out, w, _ = rates[rn]
        r_flat = req[rn]["typical"]["flat_no_credit_db"]
        h, m, wt = design(fs_out, w, fs_out - w, r_flat)
        cand[rn] = (h, m, wt)
    filt = {"as built (fir_hpf_400khz_gain16, 121 taps)": (h_asb, "as built 2 MSPS", None),
            "fir20.coe at 2 MSPS (120 taps)": (h_20, "as built 2 MSPS", None),
            "fir20.coe at the required rate": (h_20, rn_req, None),
            "candidate, required rate": (cand[rn_req][0], rn_req, cand[rn_req][2]),
            "candidate, stretch rate": (cand[rn_str][0], rn_str, cand[rn_str][2])}
    res, tone_filters = {}, {}
    for fn, (h, rn, wt) in filt.items():
        fs_out, w, _ = rates[rn]
        hq = quantise(h) if fn.startswith("candidate") else h
        hp = N.fir_power(hq, f_grid)
        band = (f_grid >= 20e3) & (f_grid <= w)
        ref = float(np.mean(hp[band]))
        ed = fs_out - w
        m = metrics(hq, f_grid, w, ed)
        row = {"rate": rn, "taps": len(h), "decimation": int(round(N.FS_ADC / fs_out)), "metrics": m, "stop_weight": wt,
               "meets_flat_requirement": bool(m["stop_rejection_db"] >= req[rn]["typical"]["flat_no_credit_db"]),
               "meets_credit_requirement": bool(m["stop_rejection_db"] >= req[rn]["worst over tolerance"]["flat_with_credit_db"]),
               "stop_rejection_by_image_band_db": [], "excess_noise_db": {}}
        for b in image_bands(fs_out, w):
            sel = (f_grid >= b[1]) & (f_grid <= b[2])
            row["stop_rejection_by_image_band_db"].append({"k": b[0], "lo_hz": b[1], "hi_hz": b[2],
                                                         "min_rejection_db": float(-10 * math.log10(hp[sel].max() / ref))})
        for c in dens:
            row["excess_noise_db"][c] = excess(dens[c], f_grid, hp, fs_out, w, if_min)
        row["passes_noise_allowance"] = bool(row["excess_noise_db"]["worst over tolerance"]["integrated_db"] <= allowance)
        res[fn] = row
        tone_filters[fn] = {"rate": rn, "power": hp, "ref": ref}
    out["filters"] = res
    out["candidate_coefficients"] = {rn: {"file": "analysis/34_if_adc/data/fir_lp_%gmsps_x%d.coe" % (rates[rn][0] / 1e6, rates[rn][2]),
                                          "taps": len(cand[rn][0]), "coefficients_float": cand[rn][0].tolist()} for rn in (rn_req, rn_str)}
    out["tones"] = tone_table(rates, ac, tone_filters, f_grid)
    ana = ac["gain"]
    band = (ana["f"] >= 20e3) & (ana["f"] <= if_max)
    out["analog_flatness_db"] = {"typ_20kHz_to_if_max_pp": float(20 * np.log10(ana["typ"][band].max() / ana["typ"][band].min())),
                                 "typ_at_if_max_re_100kHz": float(20 * math.log10(N.interp(ana["f"], ana["typ"], if_max) / N.interp(ana["f"], ana["typ"], 1e5))),
                                 "limit_pm_db": 1.0, "note": "the analog response alone is outside the +-1 dB flatness limit (step 5); the filter is designed flat"}
    out["rates"] = {k: {"fs_out_hz": v[0], "w_hz": v[1], "ratio": v[2]} for k, v in rates.items()}
    out["validity"] = ("noise shape: mixer and IF stage follow the analog gain, ADC flat (noise.py); the allowance is split over image bands by "
                       "their noise weight; the tone amplitude is not computed here (ana-05)")
    return out


def rounded(o, sig: int = 8):
    """Floats to `sig` significant figures: the least-squares solve differs in the last bits between BLAS builds."""
    if isinstance(o, float):
        return float("%.*g" % (sig, o))
    if isinstance(o, dict):
        return {k: rounded(v, sig) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [rounded(v, sig) for v in o]
    return o


def write_coe(d: dict) -> list[Path]:
    DATA.mkdir(exist_ok=True)
    paths = []
    for rn, c in d["candidate_coefficients"].items():
        p = ROOT / c["file"]
        text = "; candidate decimation low-pass from analysis/34_if_adc/decimator.py (ana-04 step 4), %s, not loaded by the firmware\n" % rn
        text += "Radix = 10;\nCoefData= " + ",\n".join(repr(float(x)) for x in c["coefficients_float"]) + ";\n"
        p.write_text(text)
        paths.append(p)
    return paths


def show(d):
    L_ = []
    for rn, r in d["requirement"].items():
        L_.append("%-18s edge %.2f MHz, M=%d: flat %.1f dB (limit), with analog credit %.1f dB typ / %.1f dB worst (image weight %.2f / %.2f)" % (
            rn, r["stop_edge_hz"] / 1e6, r["ratio"], r["typical"]["flat_no_credit_db"], r["typical"]["flat_with_credit_db"],
            r["worst over tolerance"]["flat_with_credit_db"], r["typical"]["image_weight"], r["worst over tolerance"]["image_weight"]))
    for fn, f in d["filters"].items():
        m = f["metrics"]
        L_.append("%-42s %-18s taps %3d: stop %.1f dB, ripple +-%.2f dB, droop at w %.2f dB; excess noise typ %.2f / worst %.2f dB (worst point %.2f dB at %.0f kHz); "
                  "flat %s credit %s allowance %s" % (fn, f["rate"], f["taps"], m["stop_rejection_db"], m["pass_ripple_db"], m["pass_droop_at_w_db"],
                                                       f["excess_noise_db"]["typical"]["integrated_db"], f["excess_noise_db"]["worst over tolerance"]["integrated_db"],
                                                       f["excess_noise_db"]["worst over tolerance"]["worst_point_db"],
                                                       f["excess_noise_db"]["worst over tolerance"]["worst_point_hz"] / 1e3,
                                                       f["meets_flat_requirement"], f["meets_credit_requirement"], f["passes_noise_allowance"]))
    fb = d["tones"]["fold_back"]
    L_.append("U17 fold-back: frequency %s MHz (Vin %.1f V), starts above %s V" % (", ".join("%.3f" % (x / 1e6) for x in fb["f_hz"]), fb["vin_v"], fb["starts_above_vin_v"]))
    for r in d["tones"]["rows"]:
        if r["harmonic"] > 4:
            continue
        L_.append("tone %-18s n=%d %.3f MHz analog %+.1f dB: " % (r["case"], r["harmonic"], r["f_hz"] / 1e6, r["analog_gain_db"]) + "; ".join(
            "%s lands %.3f MHz%s [%s]" % (rn, v["lands_hz"] / 1e6, " IN BAND" if v["in_band"] else "",
                                       ", ".join("%s %.0f dB" % (fn.split(",")[0].split(" (")[0], x) for fn, x in v["filters_db"].items())) for rn, v in r["rates"].items()))
    return "\n".join(L_)


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="rebuild in memory and compare with sim/decimator.json; writes nothing")
    ap.add_argument("--show", action="store_true", help="print the tables of the committed file")
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE",
                    help="override for one run, nothing written: a target of the set (sample_rate_hz, if_max_hz, if_min_hz, ...)")
    a = ap.parse_args(argv)
    if a.show:
        print(show(json.loads(OUT.read_text())))
        return 0
    if a.set:
        ifwhatif.check_names(a.set, ifwhatif.TargetNames(), "decimator")
        d = rounded(derive())
        ifwhatif.keep("decimator.json", d)
        ifwhatif.compare(a.set, show(json.loads(OUT.read_text())), show(d))
        return 0
    d = rounded(derive())
    text = json.dumps(d, indent=1) + "\n"
    if a.check:
        if json.loads(OUT.read_text()) != json.loads(text):
            print("stale: sim/decimator.json differs from what the inputs give now")
            return 1
        print("decimator: sim/decimator.json is current")
        return 0
    OUT.write_text(text)
    for p in write_coe(d):
        print("wrote %s" % p.relative_to(ROOT))
    print(show(d))
    print("wrote %s" % OUT.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
