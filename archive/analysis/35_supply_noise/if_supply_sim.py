"""ana-05 audit (survey): the supply rejection of the IF stage in LTspice with the vendor LT6232 model, a second method for the
IF-amplifier supply effect (the curve read by eye at +-5 dB in effects.py) and for the mixer pull-up rail (the nodal IF model).

    ./run --native python3 analysis/35_supply_noise/if_supply_sim.py --build     # build/ifs_cases.json, sim/ifsupply_*.cir/.asc
    ./run --sim-batch python3 -u analysis/35_supply_noise/if_supply_sim.py       # runs them, writes sim/if_supply.json
    ./run --native python3 analysis/35_supply_noise/if_supply_sim.py --check     # the committed circuits match the model

The circuit is channel A of analysis 34's IF model (if_model.elements: the mixer leg as a Thevenin source to 5VF with its
internal resistance, the pull-ups R54 / R53, the IF filter, the DC blocks, U45B / U45A with R28 / R30 and R26 / R29, the ADC
driver network and the LTC2292 input with its switch closed), the amplifiers the vendor model LT6231 (LTC2.lib, the dual of the
LT6232 family, as analysis 34 uses it). Two injections, one at a time, 1 V AC:
  va   on U45's supply 3V3A (VA): the amplifier's own supply rejection through its noise gain, with the real network;
  v5   on the pull-up rail 5VF (V5F): through the pull-ups and the mixer's internal resistance into the IF nodes.
Outputs at the ADC pins: each leg (pinp, pinn), their difference (what the converter digitises) and their mean (the common
mode the converter rejects). With nominal parts the two legs are identical, so the difference is only what the model's two
amplifiers and two networks make different. Two mismatch corners put the legs at opposite ends of their tolerance (the P leg's
pull-up, input and feedback resistors at +1 %, the N leg's at -1 %, and the reverse); the larger difference is the result with
part tolerances. The two amplifier models are identical: the difference of two real amplifiers' supply rejection is not in
the model (the LT6232 sheet gives a DC match only, p4). The survey therefore states three numbers per tone: the leg (one
amplifier's whole supply error at the pin), the difference with resistor mismatch (what the model can show), and the bound
2 x leg (two amplifiers of opposite sign, the old model's corner); survey.py picks which is typical and which is worst
(data/corners.yaml lt_psrr_split).
Corners: typical (25 C, 3V3A typical); low (70 C, 3V3A lowest of analysis 31's rail table). LTspice's .temp acts on the
vendor model.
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
IFA = ROOT / "analysis" / "34_if_adc"
sys.path.insert(0, str(IFA))
sys.path.insert(0, str(ROOT / "tools"))

CASES = HERE / "build" / "ifs_cases.json"
OUT = HERE / "sim" / "if_supply.json"
AC = ".ac dec 50 1k 100Meg"
TOL_GROUPS = ("pull", "rin", "rf")          # the resistors put at opposite ends of their tolerance in the mismatch corners


def _va_rows():
    rails = {(x["rail"], x["part"]): x for x in csv.DictReader(open(ROOT / "analysis" / "31_power" / "rail_voltage.csv"))}
    r = rails[("3V3A", "U45")]
    return {"typ": float(r["typ_v"]), "min": float(r["min_ambient_v"])}


def elements(M, vals, va, inject, mismatch=0, ch="a"):
    """Channel `ch` with a 1 V AC injection on `inject` ("va" or "v5"); `mismatch` +1 / -1 puts the P leg's TOL_GROUPS at the
    +/- end of their tolerance and the N leg's at the other (0: nominal)."""
    nl = M.netlist()
    el = M.elements(ch, vals=vals, va=va, ac=False)
    for e in el:
        if e["name"] == "VA" and inject == "va":
            e["value"] = e["value"] + " AC 1"
        if e["name"] == "V5F" and inject == "v5":
            e["value"] = e["value"] + " AC 1"
    if mismatch:
        m = M.CH[ch]
        for s, sgn in (("p", mismatch), ("n", -mismatch)):
            for g in TOL_GROUPS:
                ref = m[s][g]
                rel = M.tolerance(ref, nl)[0]
                for e in el:
                    if e["name"] == ref:
                        e["value"] = M.fmt(float(vals[ref]) * (1 + sgn * rel))
    return el


def draw(M, el, title, directives, ch="a"):
    import asc_draw as AD
    m = M.CH[ch]
    nl = M.netlist()
    refs = M.leg_refs(ch) + [m["p"]["amp"][:-1]]
    sheets = sorted({nl.comps[r]["sheet"] for r in refs if r in nl.comps})
    els = [dict(e, symbol=r"OpAmps\\LT6231") if e["kind"] == "X" else e for e in el]
    D = AD.Drawing(els, title=title, source="2-RX schematic, sheets " + ", ".join(sheets), refs=refs, directives=directives,
                   labels=("va", "v5", "pinp", "pinn"),
                   notes=["VA (3V3A, U45's supply) carries the 1 V AC injection; the mixer legs' sources VSP / VSN are 0.",
                          "Supply transfer: V(pinp), V(pinn), their difference and mean, per volt on 3V3A."])
    r = D.row("supplies: 5VF (pull-ups and the mixer legs), 3V3A (U45, the injection), the ADC's VCM output with its bypass")
    r.start("v5").shunt("V5F")
    r.start("va").shunt("VA")
    r.start("vcms").shunt("VCMS").series("RVCM").shunt(*m["vcm_caps"])
    for s in "pn":
        L, S = m[s], s.upper()
        r = D.row("%s leg: mixer output (Thevenin to 5VF), pull-up, IF filter, DC block, U45 section, ADC driver, LTC2292 input" %
                  ("positive" if s == "p" else "negative"))
        r.start("s" + s).shunt("VS" + S).series("RINT" + S).shunt(L["pull"], up=True).series(L["zin"]).series(L["l"])
        if s == "p":
            r.shunt(m["cdiff"])
        r.series(L["cdc"]).series(L["rin"])
        r.block("X" + L["amp"], inp="IN-", out="OUT", feedback=(L["rf"], L["cf"]))
        r.series(L["zout"]).series(L["rser"])
        r.shunt(L["cg"], m["cx"]) if s == "p" else r.shunt(L["cg"])
        r.series("RADC" + S).shunt("CPAR" + S).series("RSW" + S).shunt("CSMP" + S)
    return D.asc()


def build():
    import if_model as M
    va = _va_rows()
    nl = M.netlist()
    corners = {"typ": (25.0, va["typ"]), "low": (70.0, va["min"])}
    jobs, meta = {}, {}
    for k, (t, v) in corners.items():
        vals = M.values("a", None, t, nl)
        for inj in ("va", "v5"):
            for mis in (0, 1, -1):
                key = "%s_%s_%s" % (inj, k, {0: "nom", 1: "misp", -1: "misn"}[mis])
                el = elements(M, vals, v, inj, mis)
                jobs[key] = M.netlist_text(el, [".temp %g" % t, AC], "ana-05 audit: IF stage supply transfer, %s" % key)
                meta[key] = {"inject": inj, "corner": k, "temp_c": t, "va_v": v, "mismatch": mis}
    committed = {}
    d = [".temp 25", AC]
    for inj, what in (("va", "3V3A (U45's supply)"), ("v5", "5VF (the pull-up rail)")):
        el = elements(M, M.values("a", None, 25.0, nl), va["typ"], inj)
        committed["ifsupply_%s" % inj] = (
            M.netlist_text(el, d, "ana-05 audit: IF stage supply transfer from %s, typical, channel A" % what),
            draw(M, el, "ana-05 audit: IF stage, 1 V AC on %s, typical, channel A" % what, d))
    return {"jobs": jobs, "meta": meta}, committed


def make_runner():
    import analysis_kit
    import adc_input_sim as S
    return analysis_kit.SimRunner(HERE / "build" / "cache" / "ifs", "ifs-1", S.Backend())


def run():
    import adc_input_sim as S
    cases = json.loads(CASES.read_text())
    Rn = make_runner()
    res = {"source": "analysis/35_supply_noise/if_supply_sim.py (LTspice, vendor LT6231 model of LTC2.lib)", "runs": {}}
    for k, txt in cases["jobs"].items():
        r = Rn.run(txt, None, timeout=900)
        f = np.asarray(r["t"], float)
        p, n = S.cplx(r, "V(pinp)"), S.cplx(r, "V(pinn)")
        res["runs"][k] = {**cases["meta"][k], "f_hz": f.tolist(), "leg_p": np.abs(p).tolist(), "leg_n": np.abs(n).tolist(),
                          "diff": np.abs(p - n).tolist(), "cm": np.abs((p + n) / 2).tolist()}
    res["ltspice_runs"], res["cache_hits"] = Rn.stats["runs"], Rn.stats["hits"]
    OUT.write_text(json.dumps(res, indent=1))
    for k, v in res["runs"].items():
        f = np.asarray(v["f_hz"])
        i = int(np.argmin(np.abs(f - 1.1e6)))
        print("%-14s at %.3g Hz: leg %.3g, diff %.3g, cm %.3g V/V" % (k, f[i], max(v["leg_p"][i], v["leg_n"][i]), v["diff"][i], v["cm"][i]))
    return 0


def transfer(res, inject, corner, f_hz, what):
    """|V/V| at the pins per volt of the injection, interpolated in log frequency: what = leg | diff | cm; for diff the larger
    of the two mismatch corners (nominal parts give the model's own difference only)."""
    def at(run, key):
        f = np.asarray(run["f_hz"], float)
        y = np.asarray(run[key], float) if key != "leg" else np.maximum(run["leg_p"], run["leg_n"])
        return float(10 ** np.interp(np.log10(f_hz), np.log10(f), np.log10(np.maximum(y, 1e-300))))
    runs = res["runs"]
    if what == "diff":
        return max(at(runs["%s_%s_%s" % (inject, corner, m)], "diff") for m in ("misp", "misn"))
    return at(runs["%s_%s_nom" % (inject, corner)], what)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    if a.build or a.check:
        cases, committed = build()
        files = {"%s.%s" % (n, ext): t for n, (cir, asc) in committed.items() for ext, t in (("cir", cir), ("asc", asc))}
        if a.check:
            bad = [n for n, t in files.items() if not (HERE / "sim" / n).is_file() or (HERE / "sim" / n).read_text() != t]
            print("stale: " + ", ".join(bad) if bad else "if_supply_sim: the committed circuits match the model")
            return 1 if bad else 0
        (HERE / "build").mkdir(exist_ok=True)
        CASES.write_text(json.dumps(cases))
        for n, t in files.items():
            (HERE / "sim" / n).write_text(t)
        print("wrote build/ifs_cases.json and " + ", ".join("sim/" + n for n in files))
        return 0
    return run()


if __name__ == "__main__":
    sys.exit(main())
