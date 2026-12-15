"""ana-04 step 3: range of the receive path for the required chirp (analysis/34_if_adc).

    ./run --native python3 analysis/34_if_adc/range_model.py [--check] [--show] [--set NAME=VALUE ...]

The radar equation  Pr = Pt Gt Gr lambda^2 sigma / ((4 pi)^3 R^4 L)  against the noise of the whole receive path to the decimated
output (noise.py, step 2), for the chirp of the target set (bandwidth B, ramp T, the beat frequency 2 R B / (c T)).

Noise.  The floor at the output is the sum of the mixer, IF stage and ADC noise after the decimator, referred to the ADC input at the
output frequency (noise.py).  A tone of antenna power P gives P G 200 g(f)^2 V^2 at the ADC input (G the gain to the mixer output, 200 ohm
the mixer's reference load, g the IF gain re the mixer's V200, if_chain.py), so the floor at the antenna port, in W/Hz, is
N_adc(f) / (G 200 g(f)^2): this is kT0 F_both with the IF stage, the ADC, the roll-off and (as built) the fold of the decimator in F.
The signal and the noise of one case use the same mixer case (gain and noise figure) and the same IF gain curve, so the case is
consistent (the worst case is the low gain with the high noise figure, not a mix of the ends).  The both-sideband noise figure is the
one that counts for a beat tone (the mixer folds the noise of both sidebands onto the IF, the echo is in one).
SNR in a range bin = Pr / (floor_ant(f) / T) / (window loss x scalloping).  Detection needs snr_detect (level_plan ASSUMED, 13 dB).

Losses named (all in dB, applied to Pr):  antenna feed 0 (the user's antennas are specified at the SMA: no cable is modelled),
window (Hann processing loss 1.76 dB: the host's window is not in the firmware, assumption, 0 for a rectangular one), scalloping
(worst-case target between two bins, Hann 1.42 dB), atmosphere (not applied: ITU-R P.676 order 0.01 dB/km at 5.8 GHz, under
0.1 dB at 2 km, not verified here), polarisation and radome (the user's: 0).  The TX power, the front-end gain, the mixer, IF stage,
ADC and decimator losses are inside the cases (tx.csv, rx_path.csv, the IF model, noise.py), not repeated.  Phase noise on the
leakage and supply spurs raise the floor near the strong returns: ana-06 and ana-05 add them; this range is the thermal floor only.

Window.  Lower edge: the highest of the analog high-pass -3 dB corner (the IF model's AC coupling), the decimator's own -3 dB corner
(as built: the 400 kHz FIR high-pass, from the coefficients) and, for the requirement, if_min_hz.  Upper edge: the band the decimator
passes without alias (as built fs_out/2 = 1 MHz; required if_max; stretch if_max_stretch), with the analog -3 dB and -10 dB points
beside.  Range = f c T / (2 B).  A range whose beat frequency is above the upper edge is never quoted (it aliases or is attenuated):
the quoted range is the smaller of the SNR range and the range of the upper edge.

Worst cases take the envelope (lowest) IF gain at every frequency for the signal and for the mixer noise, with the IF noise of the simulated worst corner: up to about 1 dB more
pessimistic than noise.py at 1 MHz (its IF stage uses its own corner gain).

Validity: the chirp is linear and ideal (no nonlinearity of the sweep), the target is a point scatterer with fixed RCS at the band
centre 5.8 GHz, the noise is white inside each bin, one chirp is processed (no integration over chirps).  Antenna gain, RCS, detection SNR,
ramp time and maximum range are the user's open link-budget items (analysis/targets/default.yaml: placeholders): the table shows the
dependence on the ramp.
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
import noise as N  # noqa: E402
import rf_inputs as RFI  # noqa: E402
import targets as T  # noqa: E402

OUT = HERE / "sim" / "range.json"
C = T.C_M_S
F_RF = 5.8e9                                     # band centre of 5.6 to 5.9 GHz (level_plan F_RF)
KT0_DBM_HZ = 10 * math.log10(N.K_B * N.T0 * 1000)
RCS_M2, SNR_DETECT_DB = 1.0, 13.0                # level_plan.ASSUMED rcs_m2 and snr_detect_db (not in the target set)
LOSSES_DB = {"antenna feed": 0.0, "window (Hann)": 1.76, "scalloping (Hann, worst)": 1.42, "atmosphere (not applied)": 0.0,
             "polarisation and radome": 0.0}
OWN_INPUTS = ("rcs_m2", "snr_detect_db", "extra_loss_db")        # beside every target of the set (chirp, antenna gain, TX power, IF band, rate)
RAMPS_S = (0.1e-3, 0.2e-3, 0.5e-3, 1e-3, 2e-3)
# case: (mixer case, tx.csv case, IF noise corner (None = the simulated worst), ADC SNR, IF gain curve)
CASES = {"typical": ("typ", "typ", "typ", "typ", "typ"),
         "worst over tolerance": ("tol_low", "tol_low", None, "min", "lo"),
         "worst with the local temperature": ("temp_low", "temp_low", None, "min", "lo_wt")}
# ana-04 audit: the spread split by analysis. "own" holds the RF chain (TX, mixer-chain gain and noise) at 33's typical figures and
# takes this analysis's worst with the local temperature (IF noise corner, ADC SNR minimum, lowest IF gain with the local shift);
# "inherited" takes 33's worst with the local temperature and holds the IF chain and converter at their typical.
SPLIT_CASES = {"own worst alone (RF chain typical)": ("typ", "typ", None, "min", "lo_wt"),
               "inherited worst alone (IF chain typical)": ("temp_low", "temp_low", "typ", "typ", "typ")}


def db(x):
    return 10 * math.log10(x)


def wavelength(f=F_RF):
    return C / f


def pr_dbm(pt_dbm, g_dbi, rcs_m2, r_m, loss_db):
    """Pt Gt Gr lambda^2 sigma / ((4 pi)^3 R^4) in dBm (same antenna for TX and RX)."""
    return (pt_dbm + 2 * g_dbi + 20 * math.log10(wavelength()) + db(rcs_m2) - 30 * math.log10(4 * math.pi) - 40 * math.log10(r_m) - loss_db)


def beat_hz(r, b, t):
    return 2 * r * b / (C * t)


def range_of_beat(f, b, t):
    return f * C * t / (2 * b)


def tx_dbm(case):
    """TX power at the SMA of a case: the survey cascade of ana-03 (rf_inputs.py names the key)."""
    return RFI.tx_dbm(case)


def corner_hz(f, g_db, rel_db, side):
    """First frequency at which g_db is rel_db below its peak: side 'low' from below, 'high' from above (log interpolation)."""
    pk = int(np.argmax(g_db))
    thr = g_db[pk] - rel_db
    if side == "high":
        idx = [i for i in range(pk, len(f)) if g_db[i] < thr]
        i = idx[0]
        a, b_ = i - 1, i
    else:
        idx = [i for i in range(pk, -1, -1) if g_db[i] < thr]
        i = idx[0]
        a, b_ = i + 1, i
    x = (thr - g_db[a]) / (g_db[b_] - g_db[a])
    return float(10 ** (math.log10(f[a]) + x * (math.log10(f[b_]) - math.log10(f[a]))))


def floors_ant(case, ac, mixers, h, f_grid, hp, kind, fs_out, w):
    """(f_o, floor at the antenna port in W/Hz, antenna-referred noise figure dB) for one case and one decimator."""
    mc, _tx, ik, adc, gk = {**CASES, **SPLIT_CASES}[case]
    ik = ik or ac["noise_corner"]
    m = mixers[mc]
    gcur, gf = ac["gain"][gk], ac["gain"]["f"]
    d_if = ac["if"][ik]

    def s_mixer(ff):
        return (m["v200_nv"] * 1e-9 * np.interp(np.log10(ff), np.log10(gf), gcur)) ** 2

    def s_if(ff):
        return (N.interp(d_if["f"], d_if["pins_nv"], ff) * 1e-9) ** 2
    comps = {"mixer": N.sample_fold(f_grid, s_mixer), "IF stage": N.sample_fold(f_grid, s_if),
             "ADC": np.full_like(f_grid, N.adc_density_pins_v(adc) ** 2)}
    tot = None
    for s in comps.values():
        f_o, n_eq, _g = N.to_output(s, f_grid, hp, fs_out, w, kind)
        tot = n_eq if tot is None else tot + n_eq
    if kind == "fir":                               # the as-built FIR's output rounding (finding I14, noise.fir_rounding)
        tot = tot + N.fir_rounding(_g, fs_out)
    g_if = np.interp(np.log10(f_o), np.log10(gf), gcur)
    floor = tot / (m["g"] * N.R200 * g_if ** 2)
    with np.errstate(divide="ignore"):          # the band-limited decimator has no noise above its band
        nf = 10 * np.log10(floor / (N.K_B * N.T0))
    return f_o, floor, nf


def sweep(f_o, floor_w_hz, pt, g_dbi, t, b, loss, f_lo, f_hi, rcs=RCS_M2):
    """SNR (dB) against range for the beat frequencies inside [f_lo, f_hi]; returns r, snr arrays."""
    r = np.geomspace(range_of_beat(f_lo, b, t), range_of_beat(f_hi, b, t), 4000)
    f = beat_hz(r, b, t)
    fl = np.interp(f, f_o, floor_w_hz)
    p_w = 10 ** ((pt + 2 * g_dbi + 20 * math.log10(wavelength()) + db(rcs) - 30 * math.log10(4 * math.pi) - 40 * np.log10(r) - loss) / 10) * 1e-3
    return r, 10 * np.log10(p_w / (fl / t)), f


def derive(over=None):
    over = over or {}
    rcs_m2, snr_detect = over.get("rcs_m2", RCS_M2), over.get("snr_detect_db", SNR_DETECT_DB)
    ts = T.load("default")
    p = T.params(ts)
    v = {k: p[k]["value"] for k in p}
    b, t0 = v["chirp_bandwidth_hz"], v["chirp_duration_s"]
    g_dbi = v["antenna_gain_dbi"]
    if_min, if_max, if_str, fs_req = v["if_min_hz"], v["if_max_hz"], v["if_max_stretch_hz"], v["sample_rate_hz"]
    losses = dict(LOSSES_DB, **({"extra loss (what-if)": over["extra_loss_db"]} if "extra_loss_db" in over else {}))
    loss = sum(losses.values())
    h = N.load_coe()
    f_grid = np.arange(N.DF, N.FS_ADC / 2 + N.DF / 2, N.DF)
    hp = N.fir_power(h, f_grid)
    ac = N.analog_curves()
    mixers = {c: N.mixer_v200(c) for c in N.MIXER_CASES}
    dec = {"as built": ("fir", N.FS_ADC / N.DECIM, N.FS_ADC / N.DECIM / 2),
           "band-limited, required rate": ("bandlimited", fs_req, if_max),
           "band-limited, stretch rate": ("bandlimited", 8e6, if_str)}

    # ---- the analog corners and the decimator's own corner --------------------------------------------------------------------
    gf = ac["gain"]["f"]
    analog = {}
    for k in ("typ", "lo", "hi", "lo_wt", "hi_wt"):
        gdb = 20 * np.log10(ac["gain"][k])
        analog[k] = {"peak_db": float(gdb.max()), "f_peak_hz": float(gf[int(np.argmax(gdb))]),
                     "low_3db_hz": corner_hz(gf, gdb, 3, "low"), "high_3db_hz": corner_hz(gf, gdb, 3, "high"),
                     "high_10db_hz": corner_hz(gf, gdb, 10, "high"), "gain_at_if_max_db": float(np.interp(math.log10(if_max), np.log10(gf), gdb)),
                     "gain_at_if_max_stretch_db": float(np.interp(math.log10(if_str), np.log10(gf), gdb))}
    ff = np.arange(1e3, 2e6, 1e3)
    fir_db = 10 * np.log10(N.fir_power(h, ff))
    pb = float(10 * np.log10(hp[f_grid >= 1e6]).mean())
    fir_corner = float(ff[int(np.argmax(fir_db > pb - 3))])
    fir = {"passband_db": pb, "low_3db_hz": fir_corner, "gain_at_20khz_db": float(np.interp(2e4, ff, fir_db)),
           "gain_at_100khz_db": float(np.interp(1e5, ff, fir_db))}

    out = {"source": "analysis/34_if_adc/range_model.py", "chirp": {"bandwidth_hz": b, "ramp_s": t0, "resolution_m": C / (2 * b)},
           "antenna_gain_dbi": g_dbi, "rcs_m2": rcs_m2, "snr_detect_db": snr_detect, "losses_db": losses, "loss_total_db": loss,
           "kt0_dbm_hz": KT0_DBM_HZ, "f_rf_hz": F_RF, "analog": analog, "fir": fir,
           "limits": {"if_min_hz": if_min, "if_max_hz": if_max, "if_max_stretch_hz": if_str, "sample_rate_hz": fs_req,
                      "max_range_m_open": v["max_range_m"], "tx_power_dbm_required": v["tx_power_dbm"],
                      "range_per_ms_at_if_max_m": range_of_beat(if_max, b, 1e-3)},
           "cases": {}}
    for case, (mc, txc, ik, adc, gk) in CASES.items():
        pt = tx_dbm(txc)
        cres = {"tx_dbm": pt, "tx_case": txc, "mixer_case": mc, "decimators": {}}
        for dn, (kind, fo, w) in dec.items():
            f_o, floor, nf = floors_ant(case, ac, mixers, h, f_grid, hp, kind, fo, w)
            f_lo = max(if_min, analog[gk]["low_3db_hz"], fir_corner if kind == "fir" else 0.0)
            f_hi = w
            row = {"fs_out_hz": fo, "band_top_hz": w, "alias_limit_hz": fo - w,
                   "window_hz": [float(f_lo), float(f_hi)], "window_range_m_at_1ms": [range_of_beat(f_lo, b, 1e-3), range_of_beat(f_hi, b, 1e-3)],
                   "nf_antenna_db": {"%.0f kHz" % (fq / 1e3): float(np.interp(fq, f_o, nf)) for fq in (1e5, 5e5, 1e6) if fq <= f_o[-1]},
                   "floor_dbm_hz": {"%.0f kHz" % (fq / 1e3): float(KT0_DBM_HZ + np.interp(fq, f_o, nf)) for fq in (1e5, 5e5, 1e6) if fq <= f_o[-1]},
                   "ramps": {}}
            for t in sorted({t0, *RAMPS_S}):
                r, snr, fb = sweep(f_o, floor, pt, g_dbi, t, b, loss, f_lo, f_hi, rcs_m2)
                ok = snr >= snr_detect
                r_snr = float(r[ok].max()) if ok.any() else None
                r_edge = range_of_beat(f_hi, b, t)
                row["ramps"]["%g" % (t * 1e3)] = {
                    "ramp_s": t, "range_snr_limited_m": r_snr, "f_at_snr_range_hz": float(beat_hz(r_snr, b, t)) if r_snr else None,
                    "range_at_band_top_m": r_edge, "range_at_window_bottom_m": range_of_beat(f_lo, b, t),
                    "snr_at_band_top_db": float(snr[-1]), "quoted_range_m": min(r_snr, r_edge) if r_snr else None,
                    "limited_by": ("band top (beat above the band: aliases or is cut)" if r_snr and r_snr >= r_edge else "thermal noise")}
            cres["decimators"][dn] = row
        out["cases"][case] = cres
    # the same worst case, at the TX power the requirement states (ana-03 finds the worst-case TX below it)
    req = {}
    case = "worst over tolerance"
    for dn, (kind, fo, w) in dec.items():
        f_o, floor, nf = floors_ant(case, ac, mixers, h, f_grid, hp, kind, fo, w)
        f_lo = max(if_min, analog["lo"]["low_3db_hz"], fir_corner if kind == "fir" else 0.0)
        r, snr, fb = sweep(f_o, floor, v["tx_power_dbm"], g_dbi, t0, b, loss, f_lo, w, rcs_m2)
        ok = snr >= snr_detect
        r_snr = float(r[ok].max()) if ok.any() else None
        req[dn] = {"range_snr_limited_m": r_snr, "quoted_range_m": min(r_snr, range_of_beat(w, b, t0)) if r_snr else None}
    out["worst_at_required_tx"] = {"tx_dbm": v["tx_power_dbm"], "decimators": req}
    # the split of the spread: each half of the worst case alone, at the target set's ramp (the headline ramp)
    split = {}
    for case, (mc, txc, ik, adc, gk) in SPLIT_CASES.items():
        split[case] = {"tx_dbm": tx_dbm(txc), "mixer_case": mc, "decimators": {}}
        for dn, (kind, fo, w) in dec.items():
            f_o, floor, nf = floors_ant(case, ac, mixers, h, f_grid, hp, kind, fo, w)
            f_lo = max(if_min, analog[gk]["low_3db_hz"], fir_corner if kind == "fir" else 0.0)
            r, snr, fb = sweep(f_o, floor, tx_dbm(txc), g_dbi, t0, b, loss, f_lo, w, rcs_m2)
            ok = snr >= snr_detect
            r_snr = float(r[ok].max()) if ok.any() else None
            split[case]["decimators"][dn] = {"range_snr_limited_m": r_snr, "range_at_window_bottom_m": range_of_beat(f_lo, b, t0),
                                             "quoted_range_m": min(r_snr, range_of_beat(w, b, t0)) if r_snr else None}
    out["split"] = split
    return out


def show(d):
    L = ["chirp %.0f MHz, ramp %.3g ms (resolution %.2f m), antenna %.0f dBi each, RCS %.1f m2, detection %.0f dB, losses %.2f dB (%s)" % (
        d["chirp"]["bandwidth_hz"] / 1e6, d["chirp"]["ramp_s"] * 1e3, d["chirp"]["resolution_m"], d["antenna_gain_dbi"], d["rcs_m2"],
        d["snr_detect_db"], d["loss_total_db"], ", ".join("%s %.2f" % kv for kv in d["losses_db"].items()))]
    for k, a in d["analog"].items():
        L.append("analog gain %-3s: peak %.1f dB at %.0f kHz; -3 dB at %.1f kHz and %.0f kHz, -10 dB at %.0f kHz; at if_max %.1f dB, at the stretch %.1f dB" % (
            k, a["peak_db"], a["f_peak_hz"] / 1e3, a["low_3db_hz"] / 1e3, a["high_3db_hz"] / 1e3, a["high_10db_hz"] / 1e3,
            a["gain_at_if_max_db"], a["gain_at_if_max_stretch_db"]))
    L.append("decimator (as built) passband %.1f dB, -3 dB at %.0f kHz; gain at 20 kHz %.1f dB" % (d["fir"]["passband_db"], d["fir"]["low_3db_hz"] / 1e3, d["fir"]["gain_at_20khz_db"]))
    for cn, c in d["cases"].items():
        for dn, r in c["decimators"].items():
            L.append("%-33s %-28s TX %.2f dBm, window %.0f kHz to %.2f MHz, floor %s dBm/Hz" % (
                cn, dn, c["tx_dbm"], r["window_hz"][0] / 1e3, r["window_hz"][1] / 1e6,
                ", ".join("%s %.1f" % kv for kv in r["floor_dbm_hz"].items())))
            for tk, q in r["ramps"].items():
                L.append("      ramp %-4s ms: SNR range %s m, band top at %.0f m, SNR there %.1f dB, quoted %s m (%s); window %.0f to %.0f m" % (
                    tk, "none" if q["range_snr_limited_m"] is None else "%.0f" % q["range_snr_limited_m"], q["range_at_band_top_m"], q["snr_at_band_top_db"],
                    "none" if q["quoted_range_m"] is None else "%.0f" % q["quoted_range_m"], q["limited_by"], q["range_at_window_bottom_m"], q["range_at_band_top_m"]))
    for dn, r in d["worst_at_required_tx"]["decimators"].items():
        L.append("worst over tolerance at the required %.1f dBm, %s: quoted %s m" % (d["worst_at_required_tx"]["tx_dbm"], dn,
                 "none" if r["quoted_range_m"] is None else "%.0f" % r["quoted_range_m"]))
    return "\n".join(L)


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="rebuild in memory and compare with sim/range.json; writes nothing")
    ap.add_argument("--show", action="store_true", help="print the tables of the committed file")
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE",
                    help="override for one run, nothing written: a target of the set (chirp_duration_s, antenna_gain_dbi, tx_power_dbm, ...) or "
                         + ", ".join(OWN_INPUTS))
    a = ap.parse_args(argv)
    if a.show:
        print(show(json.loads(OUT.read_text())))
        return 0
    if a.set:
        own = ifwhatif.TargetNames(OWN_INPUTS)
        ifwhatif.check_names(a.set, own, "range_model")
        over = {k: float(v) for k, _, v in (it.partition("=") for it in a.set) if k in OWN_INPUTS}
        d = derive(over)
        ifwhatif.keep("range.json", d)
        ifwhatif.compare(a.set, show(json.loads(OUT.read_text())), show(d))
        return 0
    d = derive()
    text = json.dumps(d, indent=1) + "\n"
    if a.check:
        if json.loads(OUT.read_text()) != json.loads(text):
            print("stale: sim/range.json differs from what the inputs give now")
            return 1
        print("range: sim/range.json is current")
        return 0
    OUT.write_text(text)
    print(show(d))
    print("wrote %s" % OUT.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
