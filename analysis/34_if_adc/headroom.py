"""ana-04 step 5: headroom at the ADC and the consistency of the IF band, the output rate and the analog response (analysis/34_if_adc).

    ./run --native python3 analysis/34_if_adc/headroom.py [--check] [--show] [--set NAME=VALUE ...]

Headroom.  A tone of antenna power P gives, at the mixer's V200 (the differential voltage into its 200 ohm reference load, adl5802 p4
fn 4), the rms voltage sqrt(P G 200), G the gain from the antenna port to the mixer output (ana-03 through rf_inputs.py), and at the ADC pins
V200 g(f), g the IF gain re V200 (the analytic nodal model of if_model.py, which agrees with the LTspice run of if_chain.py).  Full scale
of the LTC2292 at SENSE = VDD is 2 V p-p differential (adc_numbers.py), so a sine of 1 V peak at the pins is 0 dBFS and

    P_fs(f) = 1 / (2 * 200 * G * g(f)^2)      (watt at the antenna port)

is the strongest single tone the ADC takes at beat frequency f.  Three cases (audit rules).  typical: typical gain, the typical TX;
worst over tolerance: the highest receive gain (rf_inputs tol_high), the highest IF gain over every sign combination of the tolerance groups
and both ambient ends (if_model.envelope), the highest TX power (the survey cascade's high corner: the PA held at its 1 dB output
point, rf_inputs.py); worst with the local temperature: the same with the temp_high receive case and the IF gain
envelope with every passive of the network at its own local temperature (clamped at its rating, if_model.local_temps; U45 is the C grade,
0 to 70 C = the ambient range, so the clamp changes nothing in the amplifier).

Returns.  The strongest return of a target of cross-section sigma at range R is the radar equation (range_model.pr_dbm, no processing
loss: a peak, not a floor), at the beat frequency 2 R B / (c T) of the chirp of the target set.  The cross-section and the range of the
strongest target are the user's link budget (limits.yaml adc_headroom_db is open), so the table gives the largest cross-section that
reaches full scale at each range (independent of any assumed target) and the headroom of a 1 m^2 target.  Leakage: the TX power less the
isolation (the target set's 40 dB is a placeholder, the user's antennas), at the beat frequency of the delay of the leakage path
(ana-03 handover: 0.33 to 10 ns, assumed) and of the chirp (target set and as built).  Levels are small signal: a stage that compresses
before the ADC (the mixer, finding R4 of ana-03) limits what arrives, so a level above full scale here is an upper bound.

Consistency.  if_max_hz against the output rate (Nyquist, the alias limit fs - if_max), the flatness of the analog response over
20 kHz to if_max against the +-1 dB limit, the corner spread of the gain, the ramp time at which the maximum range of the target set
has its beat frequency at if_max, and the as-built decimator's 535 kHz high-pass against if_min.

Validity: single tones at the centre frequency 5.8 GHz and at one beat frequency; the extended target is a point scatterer; the IF gain
below 1 kHz is the analytic model's (the AC coupling and the filter, no LTspice run there); the mixer's own DC offset and its LO
self-mixing product are not on the sheet (a bench item); no signal-dependent gain.
"""
from __future__ import annotations

import csv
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
whatif.early(__doc__)           # --help, and the relaunch with the --set overrides (a part value is read at import)
import ifwhatif  # noqa: E402
import adc_numbers as AN  # noqa: E402
import if_model as M  # noqa: E402
import noise as N  # noqa: E402
import range_model as RM  # noqa: E402
import rf_inputs as RFI  # noqa: E402
import targets as T  # noqa: E402

OUT = HERE / "sim" / "headroom.json"
OVERLOAD = ROOT / "analysis" / "33_rf_chain" / "overload.json"
R200 = M.V200_LOAD_OHM
V_PEAK_FS = AN.v(AN.LTC2292, "span_vpp") / 2          # 1 V peak differential at the pins is 0 dBFS
RANGES_M = (10.0, 30.0, 100.0, 300.0, 1000.0)
CASES = {"typical": ("typ", "typ", "typ"),
         "worst over tolerance": ("tol_high", "high", "hi"),
         "worst with the local temperature": ("temp_high", "high", "hi_wt")}
OVERRIDES = ("isolation_db", "rcs_m2", "ramp_s", "antenna_gain_dbi")


def dbw(p_w):
    return 10 * math.log10(p_w)


def rx_gain_db(case: str) -> float:
    """Gain from the antenna port to the mixer output of a case (rf_inputs.py: the survey cascade and the mixer core)."""
    return float(RFI.row(case)["gain_to_mixer_output_db"])


def pfs_dbm(f_hz, gdb_if, g_rx_db):
    """Antenna power (dBm) that gives a 1 V peak differential sine at the ADC pins, at beat f_hz with IF gain gdb_if (dB re V200)."""
    g = 10 ** (g_rx_db / 10)
    p_w = (V_PEAK_FS / 10 ** (gdb_if / 20)) ** 2 / (2 * R200 * g)
    return dbw(p_w) + 30


def level_dbfs(p_dbm, f_hz, gdb_if, g_rx_db):
    return p_dbm - pfs_dbm(f_hz, gdb_if, g_rx_db)


def spread_edge(f, g_db, f_lo, tol_db=2.0):
    """Highest f such that max - min of g over [f_lo, f] is within tol_db (the +-1 dB flatness is a 2 dB window)."""
    m = f >= f_lo
    ff, gg = f[m], g_db[m]
    run_max, run_min = np.maximum.accumulate(gg), np.minimum.accumulate(gg)
    ok = (run_max - run_min) <= tol_db
    return float(ff[ok].max()) if ok.any() else None, float((run_max - run_min)[-1])


def derive(over: dict | None = None):
    over = over or {}
    ts = T.load("default")
    p = T.params(ts)
    v = {k: p[k]["value"] for k in p}
    b = v["chirp_bandwidth_hz"]
    t_ramp = over.get("ramp_s", v["chirp_duration_s"])
    g_dbi = over.get("antenna_gain_dbi", v["antenna_gain_dbi"])
    rcs = over.get("rcs_m2", RM.RCS_M2)
    iso = over.get("isolation_db", v["tx_rx_isolation_db"])
    if_min, if_max, if_str, fs_req = v["if_min_hz"], v["if_max_hz"], v["if_max_stretch_hz"], v["sample_rate_hz"]
    ho = json.loads(OVERLOAD.read_text())["handover"]
    nl = M.netlist()
    typ_vals = M.values("a", None, 25.0, nl)
    t_amb = (float(T.value(ts, "ambient_min_c")), float(T.value(ts, "ambient_max_c")))

    # ---- the IF gain on one grid: typical and the envelope over the corners (analytic) ------------------------------------------
    leak_f = sorted({*ho["beat_hz"]["target_set"].values(), *ho["beat_hz"]["as_built"].values()})
    named = [1e3, 3e3, 2e4, 1e5, 1e6, if_max, if_str]
    grid = np.unique(np.concatenate([np.geomspace(50.0, 3.2e6, 70), named, leak_f, [if_min]]))
    g_typ = M.db(M.gain(typ_vals, grid, "a"))
    env = M.envelope(grid, "a", temps=t_amb, nl=nl)
    g_hi, g_lo = env["hi_db"], env["lo_db"]
    env_l = M.envelope(grid, "a", temps=t_amb, nl=nl, local=M.local_temps(nl))      # every passive at its own local temperature
    curves = {"typ": g_typ, "hi": g_hi, "lo": g_lo, "hi_wt": env_l["hi_db"], "lo_wt": env_l["lo_db"]}

    def at(kind, f):
        return float(np.interp(math.log10(f), np.log10(grid), curves[kind]))

    pk = int(np.argmax(g_typ))
    out = {"source": "analysis/34_if_adc/headroom.py", "v_peak_fs_v": V_PEAK_FS, "span_vpp": AN.v(AN.LTC2292, "span_vpp"),
           "inputs": {"chirp_bandwidth_hz": b, "ramp_s": t_ramp, "antenna_gain_dbi": g_dbi, "rcs_m2": rcs, "isolation_db": iso,
                      "if_min_hz": if_min, "if_max_hz": if_max, "if_max_stretch_hz": if_str, "sample_rate_hz": fs_req,
                      "ambient_c": list(t_amb)},
           "overrides": over,
           "if_gain_db": {"f_peak_hz": float(grid[pk]), "peak_typ_db": float(g_typ[pk]), "peak_hi_db": float(g_hi.max()),
                          "peak_lo_db": float(g_lo.max()), "peak_hi_local_temperature_db": float(env_l["hi_db"].max()),
                          "at": {("%g" % f): {"typ": at("typ", f), "lo": at("lo", f), "hi": at("hi", f), "lo_wt": at("lo_wt", f),
                                              "hi_wt": at("hi_wt", f)} for f in named}},
           "cases": {}}

    # ---- full scale at the antenna port, per case, at named beat frequencies ---------------------------------------------------
    fsl = sorted({100.0, 300.0, 1e3, 3e3, 2e4, float(grid[pk]), 1e5, 1e6, if_max, if_str})
    for case, (mc, txk, gk) in CASES.items():
        g_rx = rx_gain_db(mc)
        tx = RFI.tx_dbm(mc)
        c = {"rx_gain_to_mixer_output_db": g_rx, "tx_dbm": tx, "gain_curve": gk}
        c["p_full_scale_dbm"] = {("%g" % f): pfs_dbm(f, at(gk, f), g_rx) for f in fsl}
        # leakage
        leak_ant = tx - iso
        c["leak_at_antenna_dbm"] = leak_ant
        lk = {}
        for ch, dd in ho["beat_hz"].items():
            for k, fb in dd.items():
                gi = at(gk, fb)
                lk["%s %s" % (ch, k)] = {"beat_hz": fb, "if_gain_db": gi, "level_dbfs": level_dbfs(leak_ant, fb, gi, g_rx),
                                         "isolation_for_full_scale_db": tx - pfs_dbm(fb, gi, g_rx)}
        c["leakage"] = lk
        # returns
        rows = []
        for r in RANGES_M:
            fb = RM.beat_hz(r, b, t_ramp)
            gi = at(gk, fb) if fb <= 3.2e6 else None
            if gi is None:
                continue
            pr = RM.pr_dbm(tx, g_dbi, rcs, r, 0.0)
            pfs = pfs_dbm(fb, gi, g_rx)
            # largest cross-section that reaches full scale: pr scales 10 log10 sigma
            sig_fs = rcs * 10 ** ((pfs - pr) / 10)
            rows.append({"range_m": r, "beat_hz": fb, "if_gain_db": gi, "return_dbm": pr, "level_dbfs": pr - pfs,
                         "headroom_db": pfs - pr, "sigma_full_scale_m2": sig_fs, "sigma_full_scale_dbsm": dbw(sig_fs)})
        c["returns"] = rows
        out["cases"][case] = c

    # ---- consistency -----------------------------------------------------------------------------------------------------------
    flat = {}
    for k in ("typ", "lo", "hi", "lo_wt", "hi_wt"):
        edge, spread = spread_edge(grid, curves[k], if_min)
        m = (grid >= if_min) & (grid <= if_max)
        flat[k] = {"highest_f_within_2db_hz": edge, "spread_over_band_db": float(curves[k][m].max() - curves[k][m].min()),
                   "gain_at_if_min_db": at(k, if_min), "gain_at_if_max_db": at(k, if_max)}
    mm = (grid >= if_min) & (grid <= if_max)
    nyq_req = fs_req / 2
    fs_asbuilt = N.FS_ADC / N.DECIM
    corner_spread = {("%g" % f): at("hi", f) - at("lo", f) for f in (1e5, 1e6, if_max)}
    h = N.load_coe()
    ff = np.arange(1e3, 2e6, 1e3)
    hp = 10 * np.log10(N.fir_power(h, ff))
    pb = float(10 * np.log10(N.fir_power(h, np.arange(1e6, 20e6, 1e4))).mean())
    fir_corner = float(ff[int(np.argmax(hp > pb - 3))])
    c0 = RM.C
    out["consistency"] = {
        "flatness": flat, "flatness_limit_db": 2.0, "band_hz": [if_min, if_max],
        "corner_spread_db": corner_spread,
        "required_rate": {"fs_hz": fs_req, "nyquist_hz": nyq_req, "if_max_over_fs": if_max / fs_req,
                          "alias_limit_hz": fs_req - if_max, "if_max_below_nyquist": if_max < nyq_req},
        "stretch_rate": {"fs_hz": 8e6, "nyquist_hz": 4e6, "alias_limit_hz": 8e6 - if_str, "if_max_below_nyquist": if_str < 4e6},
        "as_built": {"fs_hz": fs_asbuilt, "nyquist_hz": fs_asbuilt / 2, "if_max_below_nyquist": if_max < fs_asbuilt / 2,
                     "alias_limit_hz": fs_asbuilt - if_max, "fir_highpass_3db_hz": fir_corner, "fir_highpass_above_if_min": fir_corner > if_min},
        "ramp": {"max_range_m_open": v["max_range_m"], "beat_at_max_range_hz": RM.beat_hz(v["max_range_m"], b, t_ramp),
                 "beat_over_if_max": RM.beat_hz(v["max_range_m"], b, t_ramp) > if_max,
                 "ramp_min_for_max_range_s": 2 * v["max_range_m"] * b / (c0 * if_max),
                 "ramp_min_for_max_range_stretch_s": 2 * v["max_range_m"] * b / (c0 * if_str),
                 "range_at_if_max_m": RM.range_of_beat(if_max, b, t_ramp)},
        "analog_cutoffs_hz": {"high_pass_3db": float(RM.corner_hz(grid, g_typ, 3, "low")), "low_pass_3db": float(RM.corner_hz(grid, g_typ, 3, "high"))},
    }
    # ---- the pins against their absolute maximum at three times full scale (sim/if_chain.json swing) --------------------------
    ic = json.loads((HERE / "sim" / "if_chain.json").read_text())
    sw, meta = ic["swing"], ic["swing_meta"]
    out["pins"] = {"v200_peak_fs_v_at_160khz": meta["v200_peak_fs_v"],
                   "over_fs_db_highest_gain_corner": sw["fs_hi"]["over_fs_db"],
                   "x3": {k: {"pin_max_v": sw[k]["pin_max_v"], "pin_min_v": sw[k]["pin_min_v"]} for k in ("x3_lo", "x3_hi")},
                   "abs_max_high_v": {"vdd_2v7": meta["abs_max_high_v"], "vdd_3v3a_min": meta["supply_3v3a_v"]["min"] + 0.3},
                   "abs_max_src": meta["abs_max_src"], "x3_over_fs_db": sw["x3_hi"]["over_fs_db"]}
    return out


def show(d):
    L = ["headroom at the ADC (0 dBFS = 1 V peak differential at the pins); inputs: " + ", ".join("%s=%g" % kv for kv in d["inputs"].items() if not isinstance(kv[1], list))]
    ig = d["if_gain_db"]
    L.append("IF gain re V200: peak %.2f dB typ at %.0f kHz (corner envelope up to %.2f dB)" % (ig["peak_typ_db"], ig["f_peak_hz"] / 1e3, ig["peak_hi_db"]))
    for case, c in d["cases"].items():
        L.append("")
        L.append("%s: rx gain to mixer output %.2f dB, TX %.2f dBm" % (case, c["rx_gain_to_mixer_output_db"], c["tx_dbm"]))
        L.append("  full scale at the antenna port (dBm): " + ", ".join("%s Hz %.1f" % (k, x) for k, x in c["p_full_scale_dbm"].items()))
        L.append("  leakage at the antenna port %.2f dBm" % c["leak_at_antenna_dbm"])
        for k, r in c["leakage"].items():
            L.append("    %-18s beat %9.0f Hz  IF gain %6.1f dB  level %7.1f dBFS  isolation for full scale %6.1f dB" % (
                k, r["beat_hz"], r["if_gain_db"], r["level_dbfs"], r["isolation_for_full_scale_db"]))
        L.append("  returns (sigma %g m^2): range  beat Hz  return dBm  level dBFS  headroom dB  sigma at full scale m^2" % d["inputs"]["rcs_m2"])
        for r in c["returns"]:
            L.append("    %7.0f m %10.0f %10.1f %10.1f %10.1f %14.3g" % (r["range_m"], r["beat_hz"], r["return_dbm"], r["level_dbfs"],
                                                                         r["headroom_db"], r["sigma_full_scale_m2"]))
    c = d["consistency"]
    L.append("")
    for k, f in c["flatness"].items():
        L.append("flatness %-3s: spread over %.0f kHz to %.0f MHz %.1f dB (limit %.0f); 2 dB window holds to %s kHz; gain %.1f at if_min, %.1f at if_max" % (
            k, c["band_hz"][0] / 1e3, c["band_hz"][1] / 1e6, f["spread_over_band_db"], c["flatness_limit_db"],
            ("%.0f" % (f["highest_f_within_2db_hz"] / 1e3)) if f["highest_f_within_2db_hz"] else "none", f["gain_at_if_min_db"], f["gain_at_if_max_db"]))
    L.append("corner spread (highest - lowest gain): " + ", ".join("%s Hz %.2f dB" % kv for kv in c["corner_spread_db"].items()))
    for k in ("required_rate", "stretch_rate", "as_built"):
        L.append("%s: %s" % (k, ", ".join("%s=%s" % kv for kv in c[k].items())))
    L.append("ramp: " + ", ".join("%s=%s" % kv for kv in c["ramp"].items()))
    L.append("pins: " + json.dumps(d["pins"]))
    return "\n".join(L)


def parse_set(items):
    over = {}
    for it in items:
        k, _, val = it.partition("=")
        if whatif.REFDES.match(k):
            if k not in M.netlist().comps:
                raise SystemExit("--set: %s is not a part of the netlist" % k)
            continue                         # a part value: applied to the netlist when it is read (tools/whatif.py)
        if k not in OVERRIDES:
            raise SystemExit("--set: unknown name %r (one of %s, or a refdes of the netlist)" % (k, ", ".join(OVERRIDES)))
        over[k] = float(val)
    return over


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="rebuild in memory and compare with sim/headroom.json; writes nothing")
    ap.add_argument("--show", action="store_true", help="print the tables of the committed file")
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="override for one run, nothing written: " + ", ".join(OVERRIDES))
    a = ap.parse_args(argv)
    if a.show:
        print(show(json.loads(OUT.read_text())))
        return 0
    over = parse_set(a.set)
    d = derive(over)
    if a.set:
        ifwhatif.keep("headroom.json", d)
        old, new = show(json.loads(OUT.read_text())).splitlines(), show(d).splitlines()
        print("what if %s (committed data untouched)" % ", ".join(a.set))
        print("\n".join(new))
        print("\nwhat changed against the committed result (committed line, then what-if line):")
        n = 0
        for x, y in zip(old, new):
            if x != y:
                n += 1
                print("  was  " + x + "\n  now  " + y)
        print("%d of %d lines change" % (n, len(new)))
        return 0
    text = json.dumps(d, indent=1) + "\n"
    if a.check:
        if json.loads(OUT.read_text()) != json.loads(text):
            print("stale: sim/headroom.json differs from what the inputs give now")
            return 1
        print("headroom: sim/headroom.json is current")
        return 0
    OUT.write_text(text)
    print(show(d))
    print("wrote %s" % OUT.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
