"""ana-04 audit survey: the IF chain in LTspice at large signal, at the chirp boundary, and both channels with part tolerances.

    ./run --native python3 analysis/34_if_adc/large_signal.py --build     netlists (build/ls_cases.json) and the committed
                                                                          circuits sim/ls_*.cir with their sim/ls_*.asc
    ./run --sim-batch python3 -u analysis/34_if_adc/large_signal.py [--jobs N] [--cold]
                                                                          LTspice (cached by hash), writes sim/large_signal.json
    ./run --native python3 analysis/34_if_adc/large_signal.py --check     the committed circuits match the netlist now, and
                                                                          sim/large_signal.json is the cached results' (when cached)
    ./run --native python3 analysis/34_if_adc/large_signal.py             --build, then sim/large_signal.json from the cache only
                                                                          (the step run.py takes; a case not cached stops it)

The circuit is if_model.elements (channel A; channel B for the tolerance runs) with the LTspice model of the LT6232: its
symbol in LTspice's library (lib/sym/OpAmps/LT6232.asy) names the subcircuit LT6231 of LTC2.lib (one die, the same model), so
`XU45x ... LT6231` is the vendor's LT6232 model. Changes against the small-signal benches, each a model part:

  BSP, BSN   the mixer's Norton source as a behavioural voltage behind its leg resistance, clipped at the class-A bound of a
             leg: the AC current cannot exceed the leg's DC current, I_leg = 45 mA (adi-adl5802-datasheet p26, "at least 45 mA",
             rxdata.ADL_LEG_DC_MA), so each leg's EMF is limited to I_leg * R_int. An upper bound on what the mixer can deliver
             (its compression ahead of the IF port is lower and not on the sheet, finding I7).
  BCHP/BCHN, BCLP/BCLN  the converter's input protection, assumed: a 0.6 V knee and 10 ohm to VDD (the 3V0 rail U8 is on,
             from U39: analysis/31_power/rail_voltage.csv row "ADC 3V0,U39,U8") and to ground. The sheet gives the absolute
             maximum (-0.3 V to VDD + 0.3 V, p2) and a 100 mA latch-up immunity (Note 3) but no clamp model (finding P24).

Families (each case a netlist of build/ls_cases.json; the expected trace of each committed circuit is in README "Circuits"):
  overdrive  a tone at the passband peak, at +18 and +32 dBFS (small-signal level at the pins), 30 us then off, U45 on 3V3A at its
             highest (3.487 V), VCM at its highest, VDD at its lowest (2.94 V): the pin voltage against VDD + 0.3 V, the clamp
             current, the amplifier output against its rails, and the recovery after the tone stops.
  chirp      the TX leakage beat of the as-built chirp (docs/firmware-asbuilt.md: 100 us sawtooth ramp, 10 us gap with the PA off,
             samples taken over the whole ramp, none discarded) and of the target set's 1 ms ramp with the same gap: the beat
             restarts at each ramp at the phase that gives the largest step (cos = 1). Three runs per beat frequency: the real
             level (clipping), and two linear runs at 1 mV (the gated chirp, and the tone with ramp 3's phase running from t = 0):
             their difference in ramp 3 is the restart transient, scaled to the real level, and the samples (2 MSPS) in which it
             exceeds 1 LSB are the samples the restart costs.
  noise_lo   the noise run of the lowest-gain corner at 100 kHz (the audit: the worst noise figure took the highest-gain corner's
             IF noise, lower than the typical).
  match      both channels with every passive drawn at random inside its tolerance (uniform, independent, seed fixed, 25 C), AC:
             the gain and phase difference of the channels; the second method is a bound, the nodal model over every sign
             combination of the 11 tolerance groups with the legs tied (the spread relative to the typical).
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))

CASES = HERE / "build" / "ls_cases.json"
OUT = HERE / "sim" / "large_signal.json"
COMMITTED = ("ls_overdrive", "ls_chirp", "ls_match_b")
I_LEG_A = 0.045                 # rxdata.ADL_LEG_DC_MA (adi-adl5802-datasheet p26), checked in build()
CLAMP_KNEE_V, CLAMP_R_OHM = 0.6, 10.0      # assumed protection of the LTC2292 inputs (no model on the sheet, P24)
FS_DBFS_V = 1.0                 # 1 V peak differential at the pins is 0 dBFS (adc_numbers span_vpp / 2)
LSB_V = 2.0 / 4096
FS_OUT = 2e6                    # the as-built output rate: the restart transient is counted in these samples
N_MC = 30
SEED = 20261212
LEVELS_DBFS = (18.0, 32.0)
SAVE = ".save V(pinp) V(pinn) V(qp) V(qn) I(BCHP) I(BCHN) I(BCLP) I(BCLN)"


# ---------------------------------------------------------------------------------------------------- build (native)
def _clamps(m_pin, vdd_node="vadc"):
    k = CLAMP_R_OHM * 0.026 / CLAMP_R_OHM
    s = 0.026
    out = []
    for p in "pn":
        out.append(dict(name="BCH" + p.upper(), kind="B", nodes=("pin" + p, vdd_node),
                        value="I=%g*ln(1+exp((V(pin%s,%s)-%g)/%g))/%g" % (s, p, vdd_node, CLAMP_KNEE_V, s, CLAMP_R_OHM)))
        out.append(dict(name="BCL" + p.upper(), kind="B", nodes=("pin" + p, "0"),
                        value="I=-%g*ln(1+exp((-V(pin%s)-%g)/%g))/%g" % (s, p, CLAMP_KNEE_V, s, CLAMP_R_OHM)))
    del k
    return out


def circuit(M, AN, vals, wave, lim_v, va, vcm, vdd, ch="a", load="static"):
    """Elements of one channel with the behavioural source `wave` (an expression of the differential V200 in volts) and the clamps."""
    el = M.elements(ch, vals=vals, load=load, va=va, vcm=vcm, ac=False)
    k = (2 * vals["rint_leg"] + M.V200_LOAD_OHM) / M.V200_LOAD_OHM
    for e in el:
        if e["name"] in ("VSP", "VSN"):
            sgn = 0.5 if e["name"] == "VSP" else -0.5
            e.update(name="B" + e["name"][1:], kind="B",
                     value="V=limit(%s*(%s),%s,%s)" % (M.fmt(sgn * k), wave, M.fmt(-lim_v), M.fmt(lim_v)))
    el.append(dict(name="VADC", kind="V", nodes=("vadc", "0"), value=M.fmt(vdd)))
    el += _clamps(None)
    return el


def draw(M, el, title, directives, ch="a"):
    """The schematic of `el` with tools/asc_draw.py: the rows of if_model.asc_text, the behavioural source in place of the
    AC source and the clamps beside the pin capacitors."""
    import asc_draw as AD
    m = M.CH[ch]
    nl = M.netlist()
    refs = M.leg_refs(ch) + [m["p"]["amp"][:-1]]
    sheets = sorted({nl.comps[r]["sheet"] for r in refs if r in nl.comps})
    names = {e["name"] for e in el}
    els = [dict(e, symbol=r"OpAmps\\LT6231") if e["kind"] == "X" else e for e in el]
    D = AD.Drawing(els, title=title, source="2-RX schematic, sheets " + ", ".join(sheets), refs=refs, directives=directives,
                   labels=("pinp", "pinn", "qp", "qn"),
                   notes=["model parts: V5F, VA, VCMS, RVCM, VADC (the 3V0 rail of U8); BSP/BSN with RINTP/RINTN: the mixer's",
                          "Norton source, clipped at 45 mA per leg; BCH*/BCL*: assumed input clamps (0.6 V, 10 ohm) to VDD and GND;",
                          "RADC, CPAR, RSW, CSMP: the LTC2292 input network. Probe V(pinp)-V(pinn), V(qp), V(qn), I(BCHP)."])
    r = D.row("supplies: 5VF, 3V3A (U45), the 3V0 rail of U8 (clamp reference), the ADC's VCM output with its bypass")
    r.start("v5").shunt("V5F")
    r.start("va").shunt("VA")
    if "VADC" in names:
        r.start("vadc").shunt("VADC")
    r.start("vcms").shunt("VCMS").series("RVCM").shunt(*m["vcm_caps"])
    for s in "pn":
        L, S = m[s], s.upper()
        r = D.row("%s leg: mixer source -> %s, %s, %s -> %s -> %s -> %s with %s || %s -> %s, %s -> ADC pin with its clamps"
                  % ("positive" if s == "p" else "negative", L["pull"], L["zin"], L["l"], L["cdc"], L["rin"], L["amp"], L["rf"],
                     L["cf"], L["zout"], L["rser"]))
        src = ("BS" if "BS" + S in names else "VS") + S
        r.start("s" + s).shunt(src).series("RINT" + S).shunt(L["pull"], up=True).series(L["zin"]).series(L["l"])
        if s == "p":
            r.shunt(m["cdiff"])
        r.series(L["cdc"]).series(L["rin"]).block("X" + L["amp"], inp="IN-", out="OUT", feedback=(L["rf"], L["cf"]))
        r.series(L["zout"]).series(L["rser"])
        extra = [x for x in ("BCH" + S, "BCL" + S) if x in names]
        r.shunt(L["cg"], m["cx"], *extra) if s == "p" else r.shunt(L["cg"], *extra)
        r.series("RADC" + S).shunt("CPAR" + S)
        if "RSW" + S in names:
            r.series("RSW" + S).shunt("CSMP" + S)
    return D.asc()


def mc_values(M, ch, rng, nl):
    """Every passive of channel `ch` at an independent uniform draw inside its tolerance (25 C); the 0 ohm links and the
    bias capacitors nominal; the mixer leg typical (one die for both channels)."""
    out = {}
    for ref in M.leg_refs(ch):
        role = M.role_of(ch, ref)
        base = M.nominal(ref, nl)
        if role in ("zin", "zout"):
            out[ref] = M.R_ZERO if base == 0 else base
            continue
        if ref in M.CH[ch]["vcm_caps"]:
            out[ref] = base
            continue
        rel, ab, _tc = M.tolerance(ref, nl)
        u = rng.uniform(-1.0, 1.0)
        out[ref] = base * (1 + u * rel) + u * ab
    out["rint_leg"] = M.R_INT_LEG_TYP
    return out


def build():
    import csv
    import adc_numbers as AN
    import if_model as M
    import if_cases as IC
    import rf_inputs as RFI
    import targets as T
    assert abs(M.RX.ADL_LEG_DC_MA * 1e-3 - I_LEG_A) < 1e-12, "rxdata.ADL_LEG_DC_MA changed"
    nl = M.netlist()
    ts = T.load("default")
    p = T.params(ts)
    typ = M.values("a", None, 25.0, nl)
    lim = I_LEG_A * typ["rint_leg"]
    rails = {(r["rail"], r["part"]): r for r in csv.DictReader(open(ROOT / "analysis" / "31_power" / "rail_voltage.csv"))}
    va = {k: float(rails[("3V3A", "U45")][c]) for k, c in (("typ", "typ_v"), ("min", "min_ambient_v"), ("max", "max_ambient_v"))}
    vdd = {k: float(rails[("ADC 3V0", "U8")][c]) for k, c in (("typ", "typ_v"), ("min", "min_ambient_v"), ("max", "max_ambient_v"))}
    vcm_max = AN.v(AN.LTC2292, "vcm_max_v")
    cases = json.loads((HERE / "build" / "cases.json").read_text())
    f_sw = cases["meta"]["f_swing_hz"]
    a_fs = cases["meta"]["v200_peak_fs_v"]          # V200 peak that puts the pins at full scale at f_sw (typical corner)
    jobs, meta = {}, {"i_leg_a": I_LEG_A, "leg_emf_limit_v": lim, "va_v": va, "vdd_v": vdd, "vcm_max_v": vcm_max,
                      "vin_absmax_over_vdd_v": AN.v(AN.LTC2292, "vin_absmax_over_vdd_v"), "clamp": [CLAMP_KNEE_V, CLAMP_R_OHM],
                      "f_swing_hz": f_sw, "v200_peak_fs_v": a_fs, "lsb_v": LSB_V, "fs_out_hz": FS_OUT}
    # ---- overdrive bursts
    for lv in LEVELS_DBFS:
        amp = a_fs * 10 ** (lv / 20)
        wave = "if(time<30u,%s*sin(2*pi*%s*time),0)" % (M.fmt(amp), M.fmt(f_sw))
        el = circuit(M, AN, typ, wave, lim, va["max"], vcm_max, vdd["min"])
        key = "od_%g" % lv
        jobs[key] = M.netlist_text(el, [".temp 25", SAVE, ".tran 0 180u 0 10n"], "ana-04 audit: overdrive %+g dBFS" % lv,
                                   extra=[".options plotwinsize=0"])
        meta.setdefault("overdrive", {})[key] = {"level_dbfs": lv, "v200_peak_v": amp}
    # ---- chirp boundary: leakage at the mixer output (V200 peak) for the typical and the worst case at the placeholder isolation
    iso = float(p["tx_rx_isolation_db"]["value"])
    ho = RFI.handover()
    lev = {}
    for c in ("typ", "tol_high"):
        p_dbm = RFI.tx_dbm(c) - iso + RFI.row(c)["gain_to_mixer_output_db"]
        lev[c] = {"p_mixer_out_dbm": p_dbm, "v200_peak_v": math.sqrt(2 * 10 ** (p_dbm / 10) * 1e-3 * M.V200_LOAD_OHM)}
    chirps = {"as_built": {"ramp_s": 100e-6, "gap_s": 10e-6, "beats": ho["beat_hz"]["as_built"]},
              "target_set": {"ramp_s": float(p["chirp_duration_s"]["value"]), "gap_s": 10e-6, "beats": ho["beat_hz"]["target_set"]}}
    meta["chirp"] = {"isolation_db": iso, "levels": lev, "chirps": {}}
    for cn, c in chirps.items():
        tp = c["ramp_s"] + c["gap_s"]
        t3 = 2 * tp
        step = "20n" if cn == "as_built" else "50n"
        meta["chirp"]["chirps"][cn] = {"ramp_s": c["ramp_s"], "gap_s": c["gap_s"], "period_s": tp, "ramp3_start_s": t3, "beats": {}}
        for bk, fb in c["beats"].items():
            if cn == "target_set" and bk == "min":
                continue
            tm = "(time-%s*floor(time/%s))" % (M.fmt(tp), M.fmt(tp))
            gated = "if(%s<%s,cos(2*pi*%s*%s),0)" % (tm, M.fmt(c["ramp_s"]), M.fmt(fb), tm)
            cont = "cos(2*pi*%s*(time-%s))" % (M.fmt(fb), M.fmt(t3))
            tstop = 3 * tp
            for tag, wave, amp in (("real_worst", gated, lev["tol_high"]["v200_peak_v"]), ("real_typ", gated, lev["typ"]["v200_peak_v"]),
                                   ("lin_gated", gated, 1e-3), ("lin_cont", cont, 1e-3)):
                if tag == "real_typ" and not (cn == "as_built" and bk == "typ"):
                    continue
                el = circuit(M, AN, typ, "%s*%s" % (M.fmt(amp), wave), lim, va["typ"], AN.v(AN.LTC2292, "vcm_v"), vdd["typ"])
                key = "ch_%s_%s_%s" % (cn, bk, tag)
                jobs[key] = M.netlist_text(el, [".temp 25", SAVE, ".tran 0 %s 0 %s" % (M.fmt(tstop), step)],
                                           "ana-04 audit: chirp %s, beat %s (%g Hz), %s" % (cn, bk, fb, tag), extra=[".options plotwinsize=0"])
            meta["chirp"]["chirps"][cn]["beats"][bk] = fb
    # ---- the noise run of the lowest-gain corner at 100 kHz
    lo = next(k for k, v in cases["corners"].items() if "lo@100 kHz" in v["why"])
    jobs["noise_lo"] = cases["jobs"]["ac_" + lo].replace(IC.AC_LINE, IC.NOISE_LINE)
    jobs["noise_typ"] = cases["jobs"]["ac_typ"].replace(IC.AC_LINE, IC.NOISE_LINE)
    meta["noise_lo_corner"] = lo
    # ---- both channels with part tolerances
    rng = np.random.default_rng(SEED)
    f_probe = [1e5, 1e6, 2e6]
    for i in range(N_MC):
        va_, vb_ = mc_values(M, "a", rng, nl), mc_values(M, "b", rng, nl)
        jobs["mc_a_%02d" % i] = IC.ac_text("a", va_, 25.0, ".ac list %s" % " ".join(M.fmt(f) for f in f_probe))
        jobs["mc_b_%02d" % i] = IC.ac_text("b", vb_, 25.0, ".ac list %s" % " ".join(M.fmt(f) for f in f_probe))
        if i == 0:
            mb = vb_
    # the second method, a bound: the nodal model (one leg mirrored, so the legs are tied) over the 2**11 group sign
    # combinations at 25 C; the spread of the phase relative to the typical is the largest difference two channels can have
    # with tied legs (the draws above vary each leg alone, which the half-circuit model cannot)
    import itertools
    g0 = M.gain(typ, f_probe, "a")
    ph, gd = [], []
    for c in itertools.product((-1, 1), repeat=len(M.GROUPS)):
        g = M.gain(M.values("a", dict(zip(M.GROUPS, c)), 25.0, nl), f_probe, "a")
        ph.append(np.degrees(np.angle(g / g0)))
        gd.append(M.db(g) - M.db(g0))
    ph, gd = np.array(ph), np.array(gd)
    meta["match"] = {"n": N_MC, "seed": SEED, "f_hz": f_probe,
                     "stacked_phase_spread_deg": (ph.max(0) - ph.min(0)).tolist(),
                     "stacked_gain_spread_db": (gd.max(0) - gd.min(0)).tolist()}
    # ---- the committed circuits (one of each family)
    od_el = circuit(M, AN, typ, "if(time<30u,%s*sin(2*pi*%s*time),0)" % (M.fmt(a_fs * 10 ** (32 / 20)), M.fmt(f_sw)), lim, va["max"],
                    vcm_max, vdd["min"])
    tpa = chirps["as_built"]["ramp_s"] + chirps["as_built"]["gap_s"]
    tm = "(time-%s*floor(time/%s))" % (M.fmt(tpa), M.fmt(tpa))
    ch_el = circuit(M, AN, typ, "%s*if(%s<%s,cos(2*pi*%s*%s),0)" % (M.fmt(lev["tol_high"]["v200_peak_v"]), tm, M.fmt(100e-6),
                                                                   M.fmt(chirps["as_built"]["beats"]["typ"]), tm),
                    lim, va["typ"], AN.v(AN.LTC2292, "vcm_v"), vdd["typ"])
    mb_el = M.elements("b", vals=mb)
    d_od = [".temp 25", SAVE, ".tran 0 180u 0 10n"]
    d_ch = [".temp 25", SAVE, ".tran 0 %s 0 20n" % M.fmt(3 * tpa)]
    d_mb = [".temp 25", ".ac dec 50 1k 10Meg"]
    committed = {
        "ls_overdrive": (M.netlist_text(od_el, d_od, "ana-04 audit: overdrive +32 dBFS at the passband peak, channel A",
                                        extra=[".options plotwinsize=0"]),
                         draw(M, od_el, "ana-04 audit: IF chain overdrive, +32 dBFS burst, channel A", d_od)),
        "ls_chirp": (M.netlist_text(ch_el, d_ch, "ana-04 audit: as-built chirp leakage, worst case at 40 dB isolation, channel A",
                                    extra=[".options plotwinsize=0"]),
                     draw(M, ch_el, "ana-04 audit: as-built chirp (100 us ramp, 10 us gap), worst leakage, channel A", d_ch)),
        "ls_match_b": (M.netlist_text(mb_el, d_mb, "ana-04 audit: channel B AC bench, Monte Carlo draw 0", extra=[".options plotwinsize=0"]),
                       draw(M, mb_el, "ana-04 audit: IF chain channel B, Monte Carlo draw 0 (tolerance run)", d_mb, ch="b")),
    }
    return {"meta": meta, "jobs": jobs}, committed


# ---------------------------------------------------------------------------------------------------- run (sim image)
def _w(r, n):
    low = {k.lower(): k for k in r}
    return np.asarray(r[low[n.lower()]], float)


def post_overdrive(r, meta, k):
    t = np.asarray(r["t"], float)
    d = _w(r, "V(pinp)") - _w(r, "V(pinn)")
    pins = np.maximum(_w(r, "V(pinp)"), _w(r, "V(pinn)"))
    pmin = np.minimum(_w(r, "V(pinp)"), _w(r, "V(pinn)"))
    q = np.concatenate([_w(r, "V(qp)"), _w(r, "V(qn)")])
    ich = np.maximum(np.abs(_w(r, "I(BCHP)")), np.abs(_w(r, "I(BCHN)")))
    icl = np.maximum(np.abs(_w(r, "I(BCLP)")), np.abs(_w(r, "I(BCLN)")))
    after = t > 30e-6
    bad = after & (np.abs(d) > LSB_V)
    t_rec = float(t[bad].max() - 30e-6) if bad.any() else 0.0
    return {**meta["overdrive"][k], "diff_peak_v": float(np.abs(d).max()), "diff_peak_dbfs": float(20 * np.log10(np.abs(d).max() / FS_DBFS_V)),
            "pin_max_v": float(pins.max()), "pin_min_v": float(pmin.min()), "out_max_v": float(q.max()), "out_min_v": float(q.min()),
            "clamp_high_peak_ma": float(ich.max() * 1e3), "clamp_low_peak_ma": float(icl.max() * 1e3),
            "recovery_to_1lsb_us": t_rec * 1e6, "tail_at_150us_lsb": float(np.abs(d[t > 179e-6]).max() / LSB_V) if (t > 179e-6).any() else None}


def post_chirp(R, J, meta, jobs):
    out = {}
    for cn, c in meta["chirp"]["chirps"].items():
        t3, tr = c["ramp3_start_s"], c["ramp_s"]
        for bk, fb in c["beats"].items():
            base = "ch_%s_%s_" % (cn, bk)
            g = R[base + "lin_gated"]
            cc = R[base + "lin_cont"]
            tg = np.asarray(g["t"], float)
            dg = _w(g, "V(pinp)") - _w(g, "V(pinn)")
            dc = np.interp(tg, np.asarray(cc["t"], float), _w(cc, "V(pinp)") - _w(cc, "V(pinn)"))
            ts = t3 + np.arange(int(round(tr * FS_OUT))) / FS_OUT        # the output samples of ramp 3 (200 in 100 us at 2 MSPS)
            res_s = np.interp(ts, tg, dg - dc) / 1e-3                    # restart transient per volt of V200 peak
            lin_s = np.interp(ts, tg, dg) / 1e-3
            steady = np.interp(ts, tg, dc) / 1e-3
            row = {"beat_hz": fb, "steady_peak_per_v200": float(np.abs(steady).max()),
                   "restart_peak_per_v200": float(np.abs(res_s).max()), "linear_peak_per_v200": float(np.abs(lin_s).max())}
            for lv, tag in (("tol_high", "real_worst"), ("typ", "real_typ")):
                if base + tag not in R:
                    continue
                a = meta["chirp"]["levels"][lv]["v200_peak_v"]
                rr = R[base + tag]
                tt = np.asarray(rr["t"], float)
                d = _w(rr, "V(pinp)") - _w(rr, "V(pinn)")
                ds = np.interp(ts, tt, d)
                q = np.concatenate([_w(rr, "V(qp)")[tt > t3], _w(rr, "V(qn)")[tt > t3]])
                pins = np.maximum(_w(rr, "V(pinp)"), _w(rr, "V(pinn)"))[tt > t3]
                over = np.abs(res_s * a) > LSB_V
                clip = np.abs(ds) >= 0.999 * FS_DBFS_V
                row[lv] = {"v200_peak_v": a, "linear_peak_dbfs": float(20 * np.log10(max(np.abs(lin_s).max() * a, 1e-12))),
                           "restart_peak_dbfs": float(20 * np.log10(max(np.abs(res_s).max() * a, 1e-12))),
                           "steady_peak_dbfs": float(20 * np.log10(max(np.abs(steady).max() * a, 1e-12))),
                           "samples_restart_over_1lsb": int(over.sum()), "samples_per_ramp": int(len(ts)),
                           "restart_settle_us": float((ts[over].max() - t3) * 1e6) if over.any() else 0.0,
                           "samples_clipped": int(clip.sum()), "real_diff_peak_v": float(np.abs(ds).max()),
                           "real_pin_max_v": float(pins.max()), "real_out_max_v": float(q.max()), "real_out_min_v": float(q.min())}
            out["%s %s" % (cn, bk)] = row
    return out


STATS = ("ltspice_runs", "cache_hits")      # bookkeeping of a run, not results: left out of the --check comparison


def cache_only_runner(S, J):
    """The runner when LTspice is not here (natively, from run.py): every case must be in the cache (build/cache/sim), which
    the sim-batch run filled; a case that is not stops with the command that runs it."""
    Rn = S.make_runner()
    if S.PREFIX_BAKED.exists():
        return Rn, []
    return Rn, [k for k, txt in J.items() if not Rn.cached(txt)]


def run(jobs=3, cold=False, write=True, cases=None):
    import adc_input_sim as S
    cases = cases or json.loads(CASES.read_text())
    J, meta = cases["jobs"], cases["meta"]
    if cold and S.CACHE.exists():
        shutil.rmtree(S.CACHE)
    Rn, missing = cache_only_runner(S, J)
    if missing:
        print("large_signal: %d of %d cases are not in the LTspice cache (%s ...); run "
              "`./run --sim-batch python3 -u analysis/34_if_adc/large_signal.py`" % (len(missing), len(J), missing[0]))
        return None if not write else 1
    keys = list(J)
    Rn.run(J[keys[0]], None, timeout=900)
    outs = Rn.pmap(lambda k: Rn.run(J[k], None, timeout=1800), keys, jobs=jobs, label="large signal", est_s=20)
    R = dict(zip(keys, outs))
    res = {"source": "analysis/34_if_adc/large_signal.py", "meta": {k: v for k, v in meta.items() if k != "match"}}
    res["overdrive"] = {k: post_overdrive(R[k], meta, k) for k in meta["overdrive"]}
    res["chirp"] = post_chirp(R, J, meta, cases["jobs"])
    # noise: input-referred at V200 needs the gain; the ratio of the lowest-gain corner's output noise to the typical's at 100 kHz
    nz = {}
    for k in ("noise_lo", "noise_typ"):
        r = R[k]
        f = np.asarray(r["t"], float)
        on = np.abs(S.cplx(r, "V(onoise)"))
        nz[k] = {"f": [1e5, 1e6], "onoise_nv": [float(np.interp(x, f, on) * 1e9) for x in (1e5, 1e6)]}
    res["noise"] = {"corner": meta["noise_lo_corner"], **nz}
    mm = meta["match"]
    gd, pd = [], []
    for i in range(mm["n"]):
        ra, rb = R["mc_a_%02d" % i], R["mc_b_%02d" % i]
        ha = S.cplx(ra, "V(pinp)") - S.cplx(ra, "V(pinn)")
        hb = S.cplx(rb, "V(pinp)") - S.cplx(rb, "V(pinn)")
        gd.append((20 * np.log10(np.abs(ha) / np.abs(hb))).tolist())
        pd.append(np.degrees(np.angle(ha / hb)).tolist())
    gd, pd = np.array(gd), np.array(pd)
    res["match"] = {"n": mm["n"], "seed": mm["seed"], "f_hz": mm["f_hz"],
                    "gain_diff_db": {"max_abs": np.abs(gd).max(0).tolist(), "std": gd.std(0).tolist()},
                    "phase_diff_deg": {"max_abs": np.abs(pd).max(0).tolist(), "std": pd.std(0).tolist()},
                    "stacked_phase_spread_deg": mm["stacked_phase_spread_deg"], "stacked_gain_spread_db": mm["stacked_gain_spread_db"],
                    "bound_holds": bool(np.all(np.abs(pd).max(0) <= np.array(mm["stacked_phase_spread_deg"]) + 1e-9))}
    res["ltspice_runs"], res["cache_hits"] = Rn.stats["runs"], Rn.stats["hits"]
    if not write:
        return res
    OUT.write_text(json.dumps(res, indent=1))
    print("wrote sim/large_signal.json; %s" % Rn.summary())
    return 0


def same_result(a, b):
    return {k: v for k, v in a.items() if k not in STATS} == {k: v for k, v in b.items() if k not in STATS}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--build", action="store_true", help="native: write build/ls_cases.json and the committed circuits")
    ap.add_argument("--check", action="store_true", help="native: the committed circuits match what the netlist gives now, and "
                    "sim/large_signal.json is what the cached LTspice results give (when every case is cached)")
    ap.add_argument("--show", action="store_true", help="the committed results as a table; writes nothing")
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--cold", action="store_true")
    a = ap.parse_args(argv)
    if a.show:
        d = json.loads(OUT.read_text())
        for k, v in d["overdrive"].items():
            print("overdrive %-6s pin max %.3f V, clamp %.2f mA, recovery %.0f us" % (k, v["pin_max_v"], v["clamp_high_peak_ma"], v["recovery_to_1lsb_us"]))
        for k, v in d["chirp"].items():
            for lv in ("typ", "tol_high"):
                if lv in v:
                    print("chirp %-15s %-8s linear peak %+.1f dBFS, %d of %d samples over 1 LSB" % (
                        k, lv, v[lv]["linear_peak_dbfs"], v[lv]["samples_restart_over_1lsb"], v[lv]["samples_per_ramp"]))
        m = d["match"]
        print("match: phase difference at %s Hz max %s deg" % (m["f_hz"], ["%.1f" % x for x in m["phase_diff_deg"]["max_abs"]]))
        return 0
    import adc_input_sim as S
    if S.PREFIX_BAKED.exists() and not (a.build or a.check):
        return run(a.jobs, a.cold)           # the sim image (no kicad-cli): the netlists of the last --build, LTspice for what is new
    cases, committed = build()
    files = {"%s.%s" % (n, ext): txt for n, (cir, asc) in committed.items() for ext, txt in (("cir", cir), ("asc", asc))}
    if a.check:
        bad = [n for n, t in files.items() if not (HERE / "sim" / n).is_file() or (HERE / "sim" / n).read_text() != t]
        if bad:
            print("stale: " + ", ".join(bad))
            return 1
        res = run(write=False, cases=cases)
        if res is None:
            print("large_signal: the committed circuits match the model (sim/large_signal.json not compared: the LTspice cache "
                  "is incomplete)")
            return 0
        if not same_result(res, json.loads(OUT.read_text())):
            print("stale: sim/large_signal.json differs from what the cached LTspice results give")
            return 1
        print("large_signal: the committed circuits and sim/large_signal.json are current")
        return 0
    (HERE / "build").mkdir(exist_ok=True)
    CASES.write_text(json.dumps(cases))
    for n, t in files.items():
        (HERE / "sim" / n).write_text(t)
    print("wrote build/ls_cases.json (%d netlists) and %s" % (len(cases["jobs"]), ", ".join("sim/" + n for n in files)))
    if a.build:
        return 0
    return run(a.jobs, a.cold)               # natively: every case from the cache, or the sim-batch command to run


if __name__ == "__main__":
    sys.exit(main())
