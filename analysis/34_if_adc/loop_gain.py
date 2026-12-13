"""ana-04 audit, stage 2 (fix-list item 11): the loop gain and phase margin of U45 (LT6232, the vendor model LTC2.lib LT6231)
with its real feedback network (R28/R30 with C34 on the positive leg of channel A) and the ADC driver load (R42, R97, C163,
C164 across the pins, the LTC2292's input network with its switch closed), in LTspice.

    ./run --native python3 analysis/34_if_adc/loop_gain.py --build      # build/lg_cases.json and sim/lg_loop.cir/.asc
    ./run --sim-batch python3 -u analysis/34_if_adc/loop_gain.py         # runs them, writes sim/loop_gain.json
    ./run --native python3 analysis/34_if_adc/loop_gain.py --check       # the committed circuit matches the model, and
                                                                         # sim/loop_gain.json the cached results (when cached)
    ./run --native python3 analysis/34_if_adc/loop_gain.py               # --build, then sim/loop_gain.json from the cache only

Method: the loop is broken at U45B's inverting input, a high-impedance point, by an L-C break (not Middlebrook's injection,
which keeps the loop closed and measures with a series source in it): the network node xp reaches the amplifier input xi
through LBRK (1 MH: closed at DC, so the bias is the circuit's own; open above a few hertz), and VT drives xi through CINJ
(1 F, a short circuit at AC). Above a few hertz the loop is open: the test voltage drives the amplifier input and the return
is read at xp, which the open inductor leaves unloaded; that is the return ratio L = -V(xp)/V(xi), exact here because the
amplifier input it would load is high impedance. The crossover is |L| = 1, the phase margin 180 deg + the
phase of L there, the gain margin -|L| in dB where the phase of L reaches -180 deg. The negative leg stays closed (the two legs
couple through C163/C164's cross capacitor). Corners: typical at 25 C; "low" (feedback capacitors, load capacitors high,
feedback resistor low, input resistor high, 3V3A lowest, 70 C) and "high" (the opposite, 3V3A highest, 0 C). The vendor
model's temperature behaviour is LTspice's .temp on the model.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))

CASES = HERE / "build" / "lg_cases.json"
OUT = HERE / "sim" / "loop_gain.json"
AC = ".ac dec 100 10 300Meg"
PM_RULE_DEG = 45.0              # common design guidance, not a limit of the sheet


def elements(M, vals, va, ch="a"):
    el = M.elements(ch, vals=vals, va=va, ac=False)
    L = M.CH[ch]["p"]
    for e in el:
        if e["name"] == "X" + L["amp"]:
            e["nodes"] = ("vcm", "xi", "qp", "va", "0")
    el.append(dict(name="LBRK", kind="L", nodes=("xp", "xi"), value="1Meg"))
    el.append(dict(name="CINJ", kind="C", nodes=("vt", "xi"), value="1"))
    el.append(dict(name="VT", kind="V", nodes=("vt", "0"), value="AC 1"))
    return el


def draw(M, el, title, directives, ch="a"):
    import asc_draw as AD
    m = M.CH[ch]
    nl = M.netlist()
    refs = M.leg_refs(ch) + [m["p"]["amp"][:-1]]
    sheets = sorted({nl.comps[r]["sheet"] for r in refs if r in nl.comps})
    els = [dict(e, symbol=r"OpAmps\\LT6231") if e["kind"] == "X" else e for e in el]
    D = AD.Drawing(els, title=title, source="2-RX schematic, sheets " + ", ".join(sheets), refs=refs, directives=directives,
                   labels=("xp", "xi", "qp", "pinp", "pinn"),
                   notes=["loop broken at U45B's IN-: LBRK (1 MH) closes it at DC, VT drives IN- through CINJ (1 F).",
                          "Loop gain L = -V(xp)/V(xi); phase margin 180 + phase(L) at |L| = 1."])
    r = D.row("supplies: 5VF, 3V3A (U45), the ADC's VCM output with its bypass")
    r.start("v5").shunt("V5F")
    r.start("va").shunt("VA")
    r.start("vcms").shunt("VCMS").series("RVCM").shunt(*m["vcm_caps"])
    r = D.row("the injection: VT through CINJ into U45B's IN-")
    r.start("vt").shunt("VT").series("CINJ")
    for s in "pn":
        L, S = m[s], s.upper()
        r = D.row("%s leg" % ("positive (loop broken)" if s == "p" else "negative"))
        r.start("s" + s).shunt("VS" + S).series("RINT" + S).shunt(L["pull"], up=True).series(L["zin"]).series(L["l"])
        if s == "p":
            r.shunt(m["cdiff"])
        r.series(L["cdc"]).series(L["rin"])
        if s == "p":
            r.series("LBRK").block("X" + L["amp"], inp="IN-", out="OUT")
        else:
            r.block("X" + L["amp"], inp="IN-", out="OUT", feedback=(L["rf"], L["cf"]))
        r.series(L["zout"]).series(L["rser"])
        r.shunt(L["cg"], m["cx"]) if s == "p" else r.shunt(L["cg"])
        r.series("RADC" + S).shunt("CPAR" + S).series("RSW" + S).shunt("CSMP" + S)
    r = D.row("positive leg feedback network (between xp and qp)")
    r.start("xp").series(m["p"]["rf"])
    r = D.row("")
    r.start("xp").series(m["p"]["cf"])
    return D.asc()


def build():
    import if_model as M
    rails = {(x["rail"], x["part"]): x for x in csv.DictReader(open(ROOT / "analysis" / "31_power" / "rail_voltage.csv"))}
    va = {k: float(rails[("3V3A", "U45")][c]) for k, c in (("typ", "typ_v"), ("min", "min_ambient_v"), ("max", "max_ambient_v"))}
    nl = M.netlist()
    lo = {"cf": 1, "cg": 1, "cx": 1, "rf": -1, "rin": 1}
    corners = {"typ": (None, 25.0, va["typ"]), "low": (lo, 70.0, va["min"]), "high": ({k: -v for k, v in lo.items()}, 0.0, va["max"])}
    jobs, meta = {}, {}
    for k, (sg, t, v) in corners.items():
        vals = M.values("a", sg, t, nl)
        el = elements(M, vals, v)
        jobs[k] = M.netlist_text(el, [".temp %g" % t, AC], "ana-04 audit: U45B loop gain, corner %s" % k)
        meta[k] = {"signs": sg, "temp_c": t, "va_v": v}
    el = elements(M, M.values("a", None, 25.0, nl), va["typ"])
    d = [".temp 25", AC]
    committed = {"lg_loop": (M.netlist_text(el, d, "ana-04 audit: U45B loop gain, typical, channel A"),
                             draw(M, el, "ana-04 audit: U45B loop gain (broken at IN-), typical, channel A", d))}
    return {"jobs": jobs, "meta": meta}, committed


def margins(f, L):
    mag = 20 * np.log10(np.abs(L))
    ph = np.degrees(np.unwrap(np.angle(L)))
    i = int(np.argmax(mag < 0))                       # first crossing below 0 dB
    fc = float(10 ** np.interp(0, [mag[i], mag[i - 1]], [np.log10(f[i]), np.log10(f[i - 1])]))
    pc = float(np.interp(np.log10(fc), np.log10(f), ph))
    j = np.nonzero(ph <= -180)[0]
    gm = float(-np.interp(np.log10(f[j[0]]), np.log10(f), mag)) if len(j) else None
    return {"crossover_hz": fc, "phase_margin_deg": 180 + pc, "gain_margin_db": gm, "dc_loop_gain_db": float(mag[0])}


STATS = ("ltspice_runs", "cache_hits")      # bookkeeping of a run, not results: left out of the --check comparison


def run(write=True, cases=None):
    import adc_input_sim as S
    cases = cases or json.loads(CASES.read_text())
    Rn = S.make_runner()
    if not S.PREFIX_BAKED.exists():
        missing = [k for k, txt in cases["jobs"].items() if not Rn.cached(txt)]
        if missing:
            print("loop_gain: %s not in the LTspice cache; run `./run --sim-batch python3 -u analysis/34_if_adc/loop_gain.py`"
                  % ", ".join(missing))
            return None if not write else 1
    res = {"source": "analysis/34_if_adc/loop_gain.py", "rule_deg": PM_RULE_DEG, "corners": {}}
    for k, txt in cases["jobs"].items():
        r = Rn.run(txt, None, timeout=900)
        f = np.asarray(r["t"], float)
        L = -S.cplx(r, "V(xp)") / S.cplx(r, "V(xi)")
        res["corners"][k] = {**cases["meta"][k], **margins(f, L)}
    res["worst_phase_margin_deg"] = min(c["phase_margin_deg"] for c in res["corners"].values())
    res["ltspice_runs"], res["cache_hits"] = Rn.stats["runs"], Rn.stats["hits"]
    if not write:
        return res
    OUT.write_text(json.dumps(res, indent=1))
    for k, c in res["corners"].items():
        print("%-5s crossover %.3g Hz, phase margin %.1f deg, gain margin %s dB" % (k, c["crossover_hz"], c["phase_margin_deg"],
              "%.1f" % c["gain_margin_db"] if c["gain_margin_db"] is not None else "-"))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--show", action="store_true", help="the committed results as a table; writes nothing")
    a = ap.parse_args(argv)
    if a.show:
        for k, c in json.loads(OUT.read_text())["corners"].items():
            print("%-5s crossover %.3g Hz, phase margin %.1f deg, gain margin %s dB" % (k, c["crossover_hz"], c["phase_margin_deg"],
                  "%.1f" % c["gain_margin_db"] if c["gain_margin_db"] is not None else "-"))
        return 0
    import adc_input_sim as S
    if S.PREFIX_BAKED.exists() and not (a.build or a.check):
        return run()                         # the sim image (no kicad-cli): the netlists of the last --build
    cases, committed = build()
    files = {"%s.%s" % (n, ext): t for n, (cir, asc) in committed.items() for ext, t in (("cir", cir), ("asc", asc))}
    if a.check:
        bad = [n for n, t in files.items() if not (HERE / "sim" / n).is_file() or (HERE / "sim" / n).read_text() != t]
        if bad:
            print("stale: " + ", ".join(bad))
            return 1
        res = run(write=False, cases=cases)
        if res is None:
            print("loop_gain: the committed circuit matches the model (sim/loop_gain.json not compared: the LTspice cache is incomplete)")
            return 0
        old = json.loads(OUT.read_text())
        if {k: v for k, v in res.items() if k not in STATS} != {k: v for k, v in old.items() if k not in STATS}:
            print("stale: sim/loop_gain.json differs from what the cached LTspice results give")
            return 1
        print("loop_gain: the committed circuit and sim/loop_gain.json are current")
        return 0
    (HERE / "build").mkdir(exist_ok=True)
    CASES.write_text(json.dumps(cases))
    for n, t in files.items():
        (HERE / "sim" / n).write_text(t)
    print("wrote build/lg_cases.json and " + ", ".join("sim/" + n for n in files))
    if a.build:
        return 0
    return run()                             # natively: every case from the cache, or the sim-batch command to run


if __name__ == "__main__":
    sys.exit(main())
