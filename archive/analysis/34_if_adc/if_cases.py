"""ana-04 step 1: the LTspice cases of the IF chain, built natively from the netlist and the targets (the sim image has neither).

    ./run --native python3 analysis/34_if_adc/if_cases.py [--check]

Writes build/cases.json (every netlist text, keyed ac_*, noise_*, op_*, tran_*, and the metadata the post-processing needs) and the
committed circuit sim/if_chain.net and sim/if_chain.asc: the typical-corner AC bench of channel A, one set of elements written both
ways (tests/test_if_adc.py reads the schematic back and compares), and the settling bench sim/if_settle.cir with its drawing
sim/if_settle.asc (and the switch box settle_sw.asy beside it): the netlist of the worst settling case (tran_reset_r200, the
sampler resetting through an assumed 200 ohm switch), the same text adc_input_sim.py simulates. `--check` builds in memory and
compares with what is on disk.

The corners are found, not assumed: if_model.envelope solves the analytic model over every sign combination of the 11 tolerance
groups at both ends of the ambient range, and the combinations that give the lowest gain at the passband and the IF limits, and the
highest gain at any probe (the passband, the IF limits and the lower edge of every fold band), are the ones LTspice simulates.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))
import adc_numbers as AN  # noqa: E402
import if_model as M  # noqa: E402
import targets as T  # noqa: E402

FS = AN.LTC2292_FS_MAX_HZ[0]
TCLK = 1 / FS
SPAN = AN.v(AN.LTC2292, "span_vpp")
AC_LINE = ".ac dec 100 1k 100Meg"
NOISE_LINE = ".noise V(pinp,pinn) VSP dec 40 1k 100Meg"
OUT = HERE / "build" / "cases.json"
N_LOW = 4                      # the first four probes are the passband and the IF limits: the lowest gain matters there
AMBIENT_KEYS = ("ambient_min_c", "ambient_max_c")


def probes(ts):
    """Probe frequencies and the output rates: the passband, 1 MHz, the required and stretch IF limits, and the lower edge of every
    fold band k*fs_out - w of the three output rates (as built 40 MSPS / 20, required, stretch), up to 100 MHz. w is the IF limit of
    the case, or half the output rate where the output Nyquist is lower."""
    p = T.params(ts)
    if_max, if_str = p["if_max_hz"]["value"], p["if_max_stretch_hz"]["value"]
    as_built = FS / 20
    req = T.output_rate_hz(p["sample_rate_hz"]["value"])
    stretch = T.output_rate_hz(2.5 * if_str)
    fs_out = {"as built": (as_built, min(if_max, as_built / 2)), "required": (req, min(if_max, req / 2)),
              "stretch": (stretch, min(if_str, stretch / 2))}
    pts = {"100 kHz": 1e5, "1 MHz": 1e6, "if_max": if_max, "if_max_stretch": if_str}
    for tag, (fo, w) in fs_out.items():
        for k in range(1, int(100e6 // fo) + 1):
            if k * fo - w < 100e6:
                pts["%s fold %d lo" % (tag, k)] = k * fo - w
    return pts, fs_out


def ac_text(ch, vals, temp, directive=AC_LINE):
    el = M.elements(ch, vals=vals)
    return M.netlist_text(el, [".temp %g" % temp, directive], "ana-04 IF chain AC bench, channel %s" % ch.upper(),
                          extra=[".options plotwinsize=0"])


def tran_text(ch, vals, temp, amp_v200, f0, tstop, step, hold="keep", ron=M.RON, load="switched", va=3.333, vcm=1.5):
    """Transient: both legs driven by a sine of EMF peak amp_v200 * the Thevenin factor of the Norton source (V200 = differential)."""
    k = (2 * vals["rint_leg"] + M.V200_LOAD_OHM) / M.V200_LOAD_OHM
    src = lambda emf: "SINE(0 %s %g)" % (M.fmt(amp_v200 * k * (1 if emf > 0 else -1) / 2), f0)  # noqa: E731
    el = M.elements(ch, vals=vals, load="static" if load == "track" else "switched", ron=ron, va=va, vcm=vcm, source=src)
    extra = [".options plotwinsize=0"]
    if load == "switched":
        extra += ["Vtrk trk 0 PULSE(0 1 0 0.1n 0.1n %gn %gn)" % (TCLK / 2 * 1e9 - 0.1, TCLK * 1e9),
                  "Vhld hld 0 PULSE(1 0 0 0.1n 0.1n %gn %gn)" % (TCLK / 2 * 1e9 - 0.1, TCLK * 1e9),
                  ".model SWT SW(Ron=%g Roff=1G Vt=0.5 Vh=0)" % ron]
        for s in "pn":
            extra += ["SSW%s a%s h%s trk 0 SWT" % (s.upper(), s, s),
                      "CSMP%s h%s 0 %s" % (s.upper(), s, M.fmt(AN.v(AN.LTC2292, "csample_pf") * 1e-12))]
            if hold == "reset":
                extra.append("SRST%s h%s 0 hld 0 SWT" % (s.upper(), s))
    save = ".save V(pinp) V(pinn) V(qp) V(qn) V(vcm) " + ("V(hp) V(hn)" if load == "switched" else "V(bp) V(bn)")
    return M.netlist_text(el, [".temp %g" % temp, save, ".tran 0 %g 0 %s" % (tstop, step)], "ana-04 IF chain transient", extra=extra)


# ---- the settling bench: the switched sampling load drawn with wires (the audit's gap 10) --------------------------------------
SETTLE_CASE = "tran_reset_r200"
SW_SYMBOL = "settle_sw"
SW_ASY = """Version 4
SymbolType CELL
RECTANGLE Normal 0 0 128 64
WINDOW 0 64 -8 Bottom 2
WINDOW 3 64 72 Top 2
SYMATTR Prefix S
SYMATTR Value SWT
PIN 0 16 NONE 0
PINATTR PinName p
PINATTR SpiceOrder 1
PIN 128 16 NONE 0
PINATTR PinName n
PINATTR SpiceOrder 2
PIN 0 48 NONE 0
PINATTR PinName cp
PINATTR SpiceOrder 3
PIN 128 48 NONE 0
PINATTR PinName cn
PINATTR SpiceOrder 4
"""


def settle_asc(text, nl=None):
    """(asc text, {file: asy text}) of the settling netlist `text`: the AC bench's rows (supplies, then each leg from the mixer's
    Norton source to the ADC pin) with the LTC2292's switched sampling load after the pin: RADC, CPAR, the track switch SSW
    (a box, its control on the trk clock) into CSMP and the reset switch SRST to ground (control on hld); the two clocks on the
    supplies row."""
    import asc_draw as AD
    els = AD.elements_from_netlist(text)
    _, direc = AD.parse_netlist(text)
    direc = [d for d in direc if d.lower() != ".lib ltc2.lib"]   # LTspice adds it from the LT6231 symbol (as for if_chain.asc)
    for e in els:
        if e["kind"] == "X":
            e["symbol"] = r"OpAmps\\LT6231"
        elif e["kind"] == "S":
            e["symbol"] = SW_SYMBOL
    m = M.CH["a"]
    nl = nl or M.netlist()
    refs = M.leg_refs("a") + [m["p"]["amp"][:-1]]
    sheets = sorted({nl.comps[r]["sheet"] for r in refs if r in nl.comps})
    names = {e["name"] for e in els}
    D = AD.Drawing(els, title="ana-04 IF chain settling bench, channel A, typical corner: the sampler resets through 200 ohm",
                   source="2-RX schematic, sheets " + ", ".join(sheets), refs=refs, directives=direc,
                   labels=M.ASC_LABELS + ("hp", "hn"), symbols={SW_SYMBOL: SW_ASY},
                   notes=["model parts (not on the board): V5F, VA, VCMS, RVCM, VSP/VSN, RINTP/RINTN (the mixer's Norton source),",
                          "RADC, CPAR, SSW, CSMP, SRST (the LTC2292's switched sampling load: track on trk, reset on hld; the",
                          "switch resistance Ron of SWT is assumed, finding I6), Vtrk and Vhld (the 40 MHz clocks)",
                          "probe: V(hp)-V(hn), the held sample, against V(pinp)-V(pinn) (README, step 3)"])
    r = D.row("supplies and clocks: 5VF, 3V3A, the ADC's VCM output, the track and reset clocks")
    r.start("v5").shunt("V5F")
    r.start("va").shunt("VA")
    r.start("vcms").shunt("VCMS").series("RVCM").shunt(*m["vcm_caps"])
    r.start("trk").shunt("Vtrk")
    r.start("hld").shunt("Vhld")
    for s in "pn":
        L, S = m[s], s.upper()
        r = D.row("%s leg: mixer output -> %s -> %s -> %s with %s || %s -> %s -> ADC pin -> track switch -> sample capacitor, reset"
                  % ("positive" if s == "p" else "negative", L["l"], L["cdc"], L["amp"], L["rf"], L["cf"], L["rser"]))
        r.start("s" + s).shunt("VS" + S).series("RINT" + S).shunt(L["pull"], up=True).series(L["zin"]).series(L["l"])
        if s == "p":
            r.shunt(m["cdiff"])
        r.series(L["cdc"]).series(L["rin"]).block("X" + L["amp"], inp="IN-", out="OUT", feedback=(L["rf"], L["cf"]))
        r.series(L["zout"]).series(L["rser"])
        r.shunt(L["cg"], m["cx"]) if s == "p" else r.shunt(L["cg"])
        r.series("RADC" + S).shunt("CPAR" + S)
        r.block("SSW" + S, inp="p", out="n").shunt("CSMP" + S)
        if "SRST" + S in names:
            r.block("SRST" + S, inp="p", out="n")
    return D.asc(), D.symbol_files()


def build():
    ts = T.load("default")
    nl = M.netlist()
    M.check_netlist(nl)
    pts, fs_out = probes(ts)
    names = list(pts)
    f_probe = np.array([pts[n] for n in names])
    temps = tuple(float(T.value(ts, k)) for k in AMBIENT_KEYS)
    env = M.envelope(f_probe, "a", temps=temps, nl=nl)
    combos = {}
    for tag in ("lo_at", "hi_at"):
        for i, (Tc, c) in enumerate(env[tag]):
            if tag == "hi_at" or i < N_LOW:
                combos.setdefault((Tc, c), []).append("%s@%s" % (tag[:2], names[i]))
    typ = M.values("a", None, 25.0, nl)
    corner_list = [("typ", 25.0, None, typ, ["typical"])]
    for i, ((Tc, c), why) in enumerate(sorted(combos.items(), key=lambda kv: (kv[0][0], kv[0][1]))):
        sg = dict(zip(M.GROUPS, c))
        corner_list.append(("c%d" % i, Tc, sg, M.values("a", sg, Tc, nl), why))
    jobs, corners = {}, {}
    for tag, Tc, sg, vals, why in corner_list:
        jobs["ac_" + tag] = ac_text("a", vals, Tc)
        corners[tag] = {"T_c": Tc, "signs": sg, "why": why}
    jobs["ac_b"] = ac_text("b", M.values("b", None, 25.0, nl), 25.0)
    gains100k = [float(M.db(M.gain(v, 1e5, "a"))[0]) for _, _, _, v, _ in corner_list[1:]]
    hi = corner_list[1 + int(np.argmax(gains100k))]
    for tag, Tc, sg, vals, why in (corner_list[0], hi):
        jobs["noise_" + tag] = ac_text("a", vals, Tc, NOISE_LINE)
    jobs["noise_b"] = ac_text("b", M.values("b", None, 25.0, nl), 25.0, NOISE_LINE)
    for tag, vcm in (("vcm_min", "vcm_min_v"), ("vcm_typ", "vcm_v"), ("vcm_max", "vcm_max_v")):
        el = M.elements("a", vals=typ, ac=False, vcm=AN.v(AN.LTC2292, vcm))
        jobs["op_" + tag] = M.netlist_text(el, [".op"], "ana-04 IF chain operating point", extra=[".options plotwinsize=0"])
    # transients
    va = {}
    for row in csv.DictReader(open(ROOT / "analysis" / "31_power" / "rail_voltage.csv")):
        if row["rail"] == "3V3A" and row["part"] == "U45":
            va = {"typ": float(row["typ_v"]), "min": float(row["min_ambient_v"]), "max": float(row["max_ambient_v"])}
    gdb = lambda vals, f: float(M.db(M.gain(vals, f, "a"))[0])  # noqa: E731
    f_tone = 1e6
    fgrid = np.logspace(3, 7, 400)
    f_sw = float(fgrid[int(np.argmax(M.db(M.gain(typ, fgrid, "a"))))])      # the passband gain peak: the largest swing per volt in
    a_tone = (SPAN / 2) * 10 ** (-1 / 20) / 10 ** (gdb(typ, f_tone) / 20)    # V200 peak that puts the pins at -1 dBFS at 1 MHz
    a_fs = (SPAN / 2) / 10 ** (gdb(typ, f_sw) / 20)                          # V200 peak that puts the pins at full scale at f_sw
    jobs["tran_ref"] = tran_text("a", typ, 25.0, a_tone, f_tone, 6e-6, "0.05n", load="track", va=va["typ"])
    settle_cases = {"keep": ("keep", M.RON), "reset": ("reset", M.RON)}
    for r in AN.RON_SWEEP_OHM:
        settle_cases["reset_r%g" % r] = ("reset", r)
    for k, (hold, ron) in settle_cases.items():
        jobs["tran_" + k] = tran_text("a", typ, 25.0, a_tone, f_tone, 6e-6, "0.05n", hold=hold, ron=ron, va=va["typ"])
    jobs["tran_fs"] = tran_text("a", typ, 25.0, a_fs, f_sw, 40e-6, "2n", load="track", va=va["typ"])
    jobs["tran_fs_hi"] = tran_text("a", hi[3], hi[1], a_fs, f_sw, 40e-6, "2n", load="track", va=va["typ"])
    jobs["tran_x3_lo"] = tran_text("a", typ, 25.0, 3 * a_fs, f_sw, 40e-6, "2n", load="track", va=va["min"],
                                   vcm=AN.v(AN.LTC2292, "vcm_min_v"))
    jobs["tran_x3_hi"] = tran_text("a", typ, 25.0, 3 * a_fs, f_sw, 40e-6, "2n", load="track", va=va["max"],
                                   vcm=AN.v(AN.LTC2292, "vcm_max_v"))
    meta = {"probes": pts, "fs_out": {k: list(v) for k, v in fs_out.items()}, "f_tone_hz": f_tone, "f_swing_hz": f_sw,
            "v200_peak_tone_v": a_tone, "v200_peak_fs_v": a_fs, "supply_3v3a_v": va, "noise_corner": hi[0],
            "temps_c": list(temps), "settle_cases": {k: list(v) for k, v in settle_cases.items()},
            "swing_cases": ["fs", "fs_hi", "x3_lo", "x3_hi"], "ron_ohm": M.RON}
    bench = M.elements("a", vals=typ)
    committed = {"if_chain.net": M.netlist_text(bench, [AC_LINE], "ana-04 IF chain AC bench, channel A, typical corner",
                                                extra=[".options plotwinsize=0"]),
                 "if_chain.asc": M.asc_text(bench, [AC_LINE])}
    settle = jobs[SETTLE_CASE]
    sasc, ssym = settle_asc(settle, nl)
    committed["if_settle.cir"] = settle
    committed["if_settle.asc"] = sasc
    committed.update(ssym)
    return {"meta": meta, "corners": corners, "jobs": jobs}, committed


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="build in memory and compare with the files on disk; writes nothing")
    ap.add_argument("--show", action="store_true", help="print the corner list and the number of LTspice netlists; writes nothing")
    a = ap.parse_args(argv)
    cases, committed = build()
    if a.show:
        print("LTspice cases of the IF chain: %d netlists, %d AC corners" % (len(cases["jobs"]), len(cases["corners"])))
        print("%-6s %8s  %s" % ("corner", "T (C)", "why"))
        for k, c in cases["corners"].items():
            print("%-6s %8.1f  %s" % (k, c["T_c"], c["why"]))
        print("netlists: " + ", ".join(sorted(cases["jobs"])))
        return 0
    if a.check:
        bad = [n for n, t in committed.items() if (HERE / "sim" / n).read_text() != t]
        if bad:
            print("stale: %s differs from what the netlist gives now (rerun if_cases.py)" % ", ".join(bad))
            return 1
        print("if_cases: the committed bench netlist and schematic match the model")
        return 0
    (HERE / "build").mkdir(exist_ok=True)
    (HERE / "sim").mkdir(exist_ok=True)
    OUT.write_text(json.dumps(cases))
    for n, t in committed.items():
        (HERE / "sim" / n).write_text(t)
    print("wrote build/cases.json (%d netlists, %d AC corners), sim/%s"
          % (len(cases["jobs"]), len(cases["corners"]), ", sim/".join(committed)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
