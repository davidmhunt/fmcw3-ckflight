"""ana-04 step 6: options for the IF stage, evaluated and not applied (analysis/34_if_adc).

    ./run --native python3 analysis/34_if_adc/options.py [--check] [--show]

Three options the directive names, each a set of part-value changes to the amplifier network of one channel, run through the
same nodal model as if_model.py (the second method of step 1) with its own noise solve, and compared with the as-built network
run the same way:

  impedance  the feedback network Rin and Rf scaled by k (Cf and the DC-block Cdc scaled by 1/k so the corners stay), k below 1
             lowers the thermal noise of the resistors and the amplifier's current noise (which is where the IF stage noise sits);
  gain       Rf scaled by g at fixed Rin (Cf by 1/g, the feedback pole stays): moves the gain, so the ADC's noise referred to the
             mixer output and the full-scale input at the antenna port;
  alias      the analog roll-off made steeper: Cf, the differential capacitor Cdiff or the filter inductor L scaled up. What it buys
             is read as the alias requirement on the decimator (decimator.py, with credit for the analog roll-off) at the required
             and the stretch rate; what it costs is the gain at if_max (the band edge) against the passband.

Nothing here is applied and nothing under kicad/ changes; each row is a candidate for the user (docs/findings.md I1, I3).

Noise model: thermal noise of the pull-up, Rin, Rf and the series resistor Rser (4 k T R, at the corner's temperature), the amplifier's
voltage noise e_n at its + input and current noise i_n at its - input (lt6232 p3: 1.1 nV/rtHz typical, 1.7 maximum at 10 kHz and
VS = 5 V; 1 pA/rtHz balanced, 2.4 pA unbalanced), each a leg of the pair (the differential half circuit: two uncorrelated legs).
The mixer's leg resistance is excluded (it is in the mixer's noise figure, as in noise.py) and the ADC is the step 2 figure referred
through the variant's gain. Validity: e_n and i_n are 10 kHz figures at 5 V, taken flat to 100 MHz (no 1/f, no 3.3 V figure on the
sheet); no run against LTspice for the variants (the unchanged network is compared with the LTspice noise of step 2 in the test).
Cases: typical; worst = mixer tol_high / tol_low as noise.py, the IF worst corner of step 1 (c3 or c4, the larger noise at V200), the
highest gain over every sign combination of the 11 tolerance groups at 0 and 70 C for the fold bands (found for each variant, not
reused), the lowest for the roll-off at if_max, e_n at the maximum and i_n at the unbalanced figure. The local temperature clamp of
step 1 holds (U45 is the C grade, 0 to 70 C, the ambient range): the worst case is also the case with the local temperature.
"""
from __future__ import annotations

import itertools
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))
import adc_numbers as AN  # noqa: E402
import decimator as D  # noqa: E402
import if_model as M  # noqa: E402
import limits as L  # noqa: E402
import noise as N  # noqa: E402
import targets as T  # noqa: E402

SIM = HERE / "sim"
OUT = SIM / "options.json"
K_B = N.K_B
EN_TYP, EN_MAX = 1.1e-9, 1.7e-9            # lt6232 p3: input noise voltage density, f = 10 kHz, VS = 5 V
IN_BAL, IN_UNBAL = 1.0e-12, 2.4e-12        # lt6232 p3: input noise current density, balanced / unbalanced source, RS = 10 k
FGRID = np.logspace(3, 8, 140)             # 1 kHz to 100 MHz
PROBES = {"100 kHz": 1e5, "1 MHz": 1e6, "if_max": None}
CORNER_T = (0.0, 70.0)

# the options: name -> (kind, parameter, {role: factor})
OPTIONS = {
    "as built": ("base", 1.0, {}),
    "impedance k=0.5": ("impedance", 0.5, {"rin": 0.5, "rf": 0.5, "cf": 2.0, "cdc": 2.0}),
    "impedance k=0.25": ("impedance", 0.25, {"rin": 0.25, "rf": 0.25, "cf": 4.0, "cdc": 4.0}),
    "impedance k=0.1": ("impedance", 0.1, {"rin": 0.1, "rf": 0.1, "cf": 10.0, "cdc": 10.0}),
    "impedance k=2": ("impedance", 2.0, {"rin": 2.0, "rf": 2.0, "cf": 0.5, "cdc": 0.5}),
    "gain Rf x0.5": ("gain", 0.5, {"rf": 0.5, "cf": 2.0}),
    "gain Rf x0.7": ("gain", 0.7, {"rf": 0.7, "cf": 1 / 0.7}),
    "gain Rf x1.4": ("gain", 1.4, {"rf": 1.4, "cf": 1 / 1.4}),
    "gain Rf x2": ("gain", 2.0, {"rf": 2.0, "cf": 0.5}),
    "alias Cf x2": ("alias", 2.0, {"cf": 2.0}),
    "alias Cf x4": ("alias", 4.0, {"cf": 4.0}),
    "alias Cdiff x2": ("alias", 2.0, {"cdiff": 2.0}),
    "alias Cdiff x4": ("alias", 4.0, {"cdiff": 4.0}),
    "alias L x2": ("alias", 2.0, {"l": 2.0}),
}


def scaled(vals: dict, factors: dict, nl) -> dict:
    """Part values with the role factors applied to channel a's refs (cdiff is the differential capacitor of the channel)."""
    out = dict(vals)
    ch = M.CH["a"]
    for role, k in factors.items():
        refs = [ch["cdiff"]] if role == "cdiff" else [ch[s][role] for s in "pn"]
        for r in refs:
            if r in out:
                out[r] = out[r] * k
    return out


def if_noise_v200(vals, f, t_c, en, in_, ch="a"):
    """The IF stage's noise density referred to V200, V/rtHz differential (adjoint nodal solve of the half circuit; two uncorrelated
    legs, so the power is twice a half circuit's)."""
    Y, idx, _ = M.system(vals, f, ch)
    m = M.CH[ch]["p"]
    n = Y.shape[1]
    e = np.zeros((len(f), n), complex)
    e[:, idx["pin"]] = 1.0
    z = np.linalg.solve(np.transpose(Y, (0, 2, 1)), e[..., None])[..., 0]       # transfer from a current into node i to V(pin)
    tk = 4 * K_B * (t_c + 273.15)
    p = np.zeros(len(f))

    def tr(a, b):
        return (z[:, idx[a]] if a else 0) - (z[:, idx[b]] if b else 0)
    for ref, (a, b) in ((m["pull"], ("m", None)), (m["rin"], ("c", "x")), (m["rf"], ("x", "o")), (m["rser"], ("t", "pin"))):
        p += np.abs(tr(a, b)) ** 2 * tk / vals[ref]
    s = 2j * np.pi * f
    a0, wp = M.amp_poles()
    p += np.abs(z[:, idx["o"]] * a0 / (1 + s / wp)) ** 2 * en ** 2         # e_n in series with the + input
    p += np.abs(z[:, idx["x"]]) ** 2 * in_ ** 2                           # i_n into the - input
    g = M.gain(vals, f, ch)
    return np.sqrt(2 * p) / np.abs(g)


def corner_vals(nl, signs, t_c, factors):
    return scaled(M.values("a", signs, t_c, nl), factors, nl)


def envelope(nl, factors, f):
    """Lowest and highest |gain| (dB) over every sign combination of the 11 groups at both temperature ends, for the variant."""
    lo = np.full(len(f), np.inf)
    hi = np.full(len(f), -np.inf)
    for t in CORNER_T:
        for c in itertools.product((-1, 1), repeat=len(M.GROUPS)):
            g = M.db(M.gain(corner_vals(nl, dict(zip(M.GROUPS, c)), t, factors), f))
            lo = np.minimum(lo, g)
            hi = np.maximum(hi, g)
    return lo, hi


def sample_density(f_grid, mixer_v200_nv, g_lin_fn, if_pins_fn, adc_v):
    def s_mix(ff):
        return (mixer_v200_nv * 1e-9 * g_lin_fn(ff)) ** 2

    def s_if(ff):
        return if_pins_fn(ff) ** 2
    return N.sample_fold(f_grid, s_mix) + N.sample_fold(f_grid, s_if) + adc_v ** 2


def interp_log(f_src, y_src, f):
    return np.interp(np.log10(f), np.log10(f_src), y_src)


def evaluate(name, factors, ctx):
    nl, p = ctx["nl"], ctx["p"]
    f_grid, hp = ctx["f_grid"], ctx["hp"]
    probes = {"100 kHz": 1e5, "1 MHz": 1e6, "if_max": p["if_max"]}
    fp = np.array(list(probes.values()))
    f_all = np.concatenate([FGRID, fp])
    order = np.argsort(f_all)
    f_s = f_all[order]
    inv = np.argsort(order)
    typ = corner_vals(nl, None, 25.0, factors)
    g_typ_c = M.gain(typ, f_s)
    g_typ_db = M.db(g_typ_c)
    en_u = if_noise_v200(typ, f_s, 25.0, EN_TYP, IN_BAL)
    # worst: noise at the two corners of step 1 (c3: highest gain, c4: lowest gain), larger V200-referred noise
    cs = ctx["corners"]
    enw = []
    for k in ("c3", "c4"):
        v = corner_vals(nl, cs[k]["signs"], cs[k]["T_c"], factors)
        enw.append(if_noise_v200(v, f_s, cs[k]["T_c"], EN_MAX, IN_UNBAL))
    pw = {k: M.db(M.gain(corner_vals(nl, cs[k]["signs"], cs[k]["T_c"], factors), f_s)) for k in ("c3", "c4")}
    enw_v = np.maximum(*enw)
    lo_db, hi_db = envelope(nl, factors, f_s)
    mix = ctx["mixers"]
    adc_pins = {w: AN.adc_noise(N.FS_ADC)[w]["density_nv_rthz"] * 1e-9 for w in ("typ", "min")}
    res = {"factors": factors, "parts": ctx["parts_changed"](factors)}

    def at(arr, key):
        return float(arr[np.nonzero(f_s == probes[key])[0][0]])
    # ---- gain and roll-off
    res["gain_db"] = {"typ": {k: at(g_typ_db, k) for k in probes}, "lowest": {k: at(lo_db, k) for k in probes},
                      "highest": {k: at(hi_db, k) for k in probes}}
    res["rolloff_if_max_vs_100k_db"] = {"typ": res["gain_db"]["typ"]["if_max"] - res["gain_db"]["typ"]["100 kHz"],
                                        "lowest": res["gain_db"]["lowest"]["if_max"] - res["gain_db"]["lowest"]["100 kHz"]}
    # peak gain of the typical curve in the band (for the full-scale shift at the antenna port)
    band = (f_s >= 2e4) & (f_s <= p["if_max"])
    res["peak_gain_typ_db"] = float(g_typ_db[band].max())
    res["peak_gain_highest_db"] = float(hi_db[band].max())
    # ---- noise at V200 and the noise figure at the probes (the form of noise.py: both-sideband count)
    nf = {}
    for case, (m_case, nf_case_m, e_if, adc_k, gain_arr) in {
            "typical": ("typ", "typ", en_u, "typ", g_typ_db), "worst": ("tol_high", "tol_low", enw_v, "min", lo_db)}.items():
        mx = mix[nf_case_m]
        row = {}
        for pn in probes:
            v_m = mx["v200_nv"]
            v_if = at(e_if, pn) * 1e9
            v_adc = adc_pins[adc_k] * 1e9 / 10 ** (at(gain_arr, pn) / 20)
            ex = (v_if ** 2 + v_adc ** 2) / v_m ** 2
            row[pn] = {"mixer_v200_nv": v_m, "if_v200_nv": v_if, "adc_v200_nv": v_adc, "nf_both_db": 10 * math.log10(mx["f_both"] * (1 + ex)),
                       "if_adc_added_db": 10 * math.log10(1 + ex)}
        nf[case] = row
    res["noise"] = nf
    # ---- the floor at the required rate (band-limited decimator) and the alias requirement with credit
    fs_req, w, if_min = p["fs_req"], p["if_max"], p["if_min"]
    fs_str, w_str = 8e6, p["if_str"]
    dens = {}
    gtyp_lin = lambda ff: 10 ** (interp_log(f_s, g_typ_db, ff) / 20)  # noqa: E731
    ghi_lin = lambda ff: 10 ** (interp_log(f_s, hi_db, ff) / 20)  # noqa: E731
    dens["typical"] = sample_density(f_grid, mix["typ"]["v200_nv"], gtyp_lin,
                                     lambda ff: interp_log(f_s, en_u * 10 ** (g_typ_db / 20), ff), adc_pins["typ"])
    pins_w = np.maximum(enw[0] * 10 ** (pw["c3"] / 20), enw[1] * 10 ** (pw["c4"] / 20))
    dens["worst"] = sample_density(f_grid, mix["tol_high"]["v200_nv"], ghi_lin, lambda ff: interp_log(f_s, pins_w, ff), adc_pins["min"])
    fl, cred = {}, {}
    for case, s in dens.items():
        f_o, bl, _ = N.to_output(s, f_grid, hp, fs_req, w, "bandlimited")
        b = (f_o >= if_min) & (f_o <= w)
        fl[case] = float(N.dbfs(np.sum(bl[b]) * N.DF))
        cred[case] = {}
        for rn, (fo, ww) in {"required": (fs_req, w), "stretch": (fs_str, w_str)}.items():
            r = D.requirement(s, f_grid, fo, ww, if_min, ctx["allow"], int(round(N.FS_ADC / fo)))
            cred[case][rn] = {"flat_no_credit_db": r["flat_no_credit_db"], "flat_with_credit_db": r["flat_with_credit_db"]}
    res["floor_integrated_dbfs_bandlimited_required"] = fl
    res["alias_requirement"] = cred
    # fold band maxima (required rate: k fs - w to k fs + w, k = 1)
    fb = (f_s >= fs_req - w) & (f_s <= fs_req + w)
    res["required_fold_band_gain_db"] = {"highest": float(hi_db[fb].max()), "typ": float(g_typ_db[fb].max()),
                                         "re_typ_peak_db": float(hi_db[fb].max() - res["peak_gain_typ_db"])}
    # ---- the amplifier's output current at a full-scale pin swing (1 V peak per leg ... differential 1 V peak at the pins)
    rf = typ[M.CH["a"]["p"]["rf"]]
    rin = typ[M.CH["a"]["p"]["rin"]]
    res["amp_load_ohm_per_leg"] = float(rf + rin)
    res["amp_output_current_ma_at_full_scale"] = float(1e3 * 0.5 / (rf + rin))   # 0.5 V peak per leg at the pins (1 V differential), into the feedback path
    return res


def derive():
    ts = T.load("default")
    pr = T.params(ts)
    nl = M.netlist()
    M.check_netlist(nl)
    raw = json.loads((SIM / "if_sim.json").read_text())
    lims = L.load("default")
    del lims
    p = {"if_max": pr["if_max_hz"]["value"], "if_str": pr["if_max_stretch_hz"]["value"], "if_min": pr["if_min_hz"]["value"],
         "fs_req": pr["sample_rate_hz"]["value"]}
    f_grid = np.arange(N.DF, N.FS_ADC / 2 + N.DF / 2, N.DF)
    hp = N.fir_power(N.load_coe(), f_grid)

    def parts_changed(factors):
        ch = M.CH["a"]
        out = {}
        for role, k in factors.items():
            ref = ch["cdiff"] if role == "cdiff" else ch["p"][role]
            out[role] = {"ref_pos_leg": ref, "from": M.nominal(ref, nl), "to": M.nominal(ref, nl) * k, "all_refs": (
                [ch["cdiff"]] if role == "cdiff" else [ch[s][role] for s in "pn"] + [M.CH["b"][s][role] for s in "pn"])}
        return out
    ctx = {"nl": nl, "p": p, "f_grid": f_grid, "hp": hp, "corners": raw["corners"], "mixers": {c: N.mixer_v200(c) for c in N.MIXER_CASES},
           "allow": L.NF_ALLOWANCE_DB, "parts_changed": parts_changed}
    out = {"source": "analysis/34_if_adc/options.py", "reference": "V200; analytic nodal model with its own noise solve (second method of step 1)",
           "lt6232": {"en_typ": EN_TYP, "en_max": EN_MAX, "in_balanced": IN_BAL, "in_unbalanced": IN_UNBAL, "sheet": "adi-lt6232-datasheet p3"},
           "options": {}}
    for name, (kind, par, fac) in OPTIONS.items():
        r = evaluate(name, fac, ctx)
        r["kind"], r["parameter"] = kind, par
        out["options"][name] = r
    base = out["options"]["as built"]
    for name, r in out["options"].items():
        r["delta_vs_as_built"] = {
            "gain_100k_typ_db": r["gain_db"]["typ"]["100 kHz"] - base["gain_db"]["typ"]["100 kHz"],
            "gain_if_max_typ_db": r["gain_db"]["typ"]["if_max"] - base["gain_db"]["typ"]["if_max"],
            "nf_100k_typ_db": r["noise"]["typical"]["100 kHz"]["nf_both_db"] - base["noise"]["typical"]["100 kHz"]["nf_both_db"],
            "nf_100k_worst_db": r["noise"]["worst"]["100 kHz"]["nf_both_db"] - base["noise"]["worst"]["100 kHz"]["nf_both_db"],
            "nf_if_max_worst_db": r["noise"]["worst"]["if_max"]["nf_both_db"] - base["noise"]["worst"]["if_max"]["nf_both_db"],
            "floor_typ_db": r["floor_integrated_dbfs_bandlimited_required"]["typical"] - base["floor_integrated_dbfs_bandlimited_required"]["typical"],
            "floor_worst_db": r["floor_integrated_dbfs_bandlimited_required"]["worst"] - base["floor_integrated_dbfs_bandlimited_required"]["worst"],
            "alias_flat_with_credit_worst_required_db": r["alias_requirement"]["worst"]["required"]["flat_with_credit_db"]
            - base["alias_requirement"]["worst"]["required"]["flat_with_credit_db"],
            "full_scale_at_antenna_port_shift_db": -(r["peak_gain_highest_db"] - base["peak_gain_highest_db"]),
        }
    out["validity"] = ("e_n and i_n are the sheet's 10 kHz, 5 V figures held flat to 100 MHz (the 3.3 V figure is not on the sheet); the legs of a "
                       "group move together in the corner search (as step 1); no LTspice run of any variant; nothing here is applied. The impedance "
                       "option holds the pull-up, the L-C filter and the series resistor (set by the mixer and the ADC); the part values to buy "
                       "are in 'parts'.")
    return out


def show(d):
    L_ = []
    L_.append("%-18s %6s %6s %7s | %-24s %-24s | %-18s %-18s %-8s %s" % (
        "option", "g100k", "gMax", "rolloff", "NF 100k typ/worst (dB)", "NF if_max typ/worst", "floor typ/worst", "alias flat+credit", "FS shift", "fold band re peak"))
    for n, r in d["options"].items():
        L_.append("%-18s %6.2f %6.2f %7.2f | %5.2f / %5.2f (%+.2f/%+.2f) | %5.2f / %5.2f | %6.1f / %6.1f | %5.1f / %5.1f | %+.2f | %.1f" % (
            n, r["gain_db"]["typ"]["100 kHz"], r["gain_db"]["typ"]["if_max"], r["rolloff_if_max_vs_100k_db"]["typ"],
            r["noise"]["typical"]["100 kHz"]["nf_both_db"], r["noise"]["worst"]["100 kHz"]["nf_both_db"],
            r["delta_vs_as_built"]["nf_100k_typ_db"], r["delta_vs_as_built"]["nf_100k_worst_db"],
            r["noise"]["typical"]["if_max"]["nf_both_db"], r["noise"]["worst"]["if_max"]["nf_both_db"],
            r["floor_integrated_dbfs_bandlimited_required"]["typical"], r["floor_integrated_dbfs_bandlimited_required"]["worst"],
            r["alias_requirement"]["typical"]["required"]["flat_with_credit_db"], r["alias_requirement"]["worst"]["required"]["flat_with_credit_db"],
            r["delta_vs_as_built"]["full_scale_at_antenna_port_shift_db"], r["required_fold_band_gain_db"]["re_typ_peak_db"]))
    return "\n".join(L_)


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="rebuild in memory and compare with sim/options.json; writes nothing")
    ap.add_argument("--show", action="store_true", help="print the table of the committed file")
    a = ap.parse_args(argv)
    if a.show:
        print(show(json.loads(OUT.read_text())))
        return 0
    d = derive()
    text = json.dumps(d, indent=1) + "\n"
    if a.check:
        if json.loads(OUT.read_text()) != json.loads(text):
            print("stale: sim/options.json differs from what the inputs give now")
            return 1
        print("options: sim/options.json is current")
        return 0
    OUT.write_text(text)
    print(show(d))
    print("wrote %s" % OUT.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
