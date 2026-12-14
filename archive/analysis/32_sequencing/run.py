"""One command for the sequencing analysis: the whole set, the review set, or one case with what-if overrides.

    ./run --native python3 analysis/32_sequencing/startup.py --inputs        first, where kicad-cli is (the board facts)
    ./run --sim-batch python3 analysis/32_sequencing/run.py --full [--jobs N] [--cold]
    ./run --sim-batch python3 analysis/32_sequencing/run.py --review
    ./run --sim-batch python3 analysis/32_sequencing/run.py --case u17s_u18s_ldos --set tr12=10 --set U50.td=28 --set C97=100n
    ./run --native python3 analysis/32_sequencing/run.py --case u17s_u18s_ldos --show
    ./run --native python3 analysis/32_sequencing/run.py --check

--full      every simulation in order (startup.py's focused check, powerup.py, options.py, port.py), then timing.py, the
            verdicts and freshness.sha256.json; writes the committed sim/ files. Each case is cached by the hash of its netlist
            (simcache.py), so a case two scripts share is simulated once and a rerun simulates only what changed. --cold empties
            the cache first (to measure the cold time). About 15 minutes cold with 3 jobs.
--review    the two extreme corners, IF off, the board as built (about 15 s); the analytic pre-screen first; writes
            build/review/powerup.json, never sim/.
--case C    one case of the corner set (C = a power corner of powerup.corners(), e.g. u17f_u18f_ldof, or "typ"), the board as
            built, IF off, U39 nosink unless set otherwise; the analytic times first, then LTspice (under a minute). With --set it
            runs in build/whatif/<tag>/ and prints the committed case beside it; never writes sim/.
--show      with --case: print the stored case and the analytic times, no simulator.
--check     the committed data is current: `startup.py --inputs --check` (the board facts against the export), `timing.py
            --check`, the facts of sim/facts.json against the stored runs. Writes nothing.
--jobs N    parallel LTspice runs, default 3, never above 4.

What-if names for --case (`--set NAME=VALUE`, repeatable):
  tr12            the 12 V rise time, ms                     tss17, tss18, tss19   the buck soft-start times, ms
  uvr, uvf        the buck UVLO rising / falling, V          ton                   the LP5907 turn-on, us
  U50.td, U51.td  the supervisor delays, ms (separate)       U50.vit, U51.vit      their thresholds, V
  U50.hys, U51.hys  their hysteresis (fraction)              von                   the LD39200 EN threshold, V
  capk            rail capacitance corner min / typ / max    adjk                  divider corner typ / fast / slow / vf_min / vf_max
  if              the IF envelope, peak mixer V, or "fs"     u39                   nosink / ti
  fix             none / chosen / f3a / f4e / en / ...       pon                   1: DS181 Table 6 power-on currents
  adapter         the adapter's bulk capacitance, uF         t_off, tstop          the 12 V removal and the end of the run, ms
  REF             a part value (C97=100n, R45=47k, R15=68): the bypass capacitors and dividers of U22, U23, U24 move their
                  corners (every sign combination kept), a rail capacitor moves the rail's capacitance, any other part of the
                  model (R15, R308, R104, the IF network) goes into the netlist.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import whatif  # noqa: E402

CASE_NAMES = {"tr12": float, "tss17": float, "tss18": float, "tss19": float, "uvr": float, "uvf": float, "ton": float,
              "von": float, "capk": str, "adjk": str, "u39": str, "fix": str, "t_off": float, "tstop": float}
SUP_NAMES = {"U50.td": ("tps", "td_ms"), "U51.td": ("tps2", "td_ms"), "U50.vit": ("tps", "vit"), "U51.vit": ("tps2", "vit"),
             "U50.hys": ("tps", "hys"), "U51.hys": ("tps2", "hys")}


def _mods():
    sys.path.insert(0, str(HERE))
    os.environ.setdefault("RX1_PU_WORK", "/tmp/ana02_sequencing_sim")
    import powerup as PU
    import startup as S
    import timing as T
    return PU, S, T


def base_params(PU, corner: str) -> dict:
    """powerup.params of a corner as committed (no --set applied)."""
    cd = dict(PU.corners())
    if corner == "typ":
        kw = dict(corner="typ")
    elif corner in cd:
        kw = dict(cd[corner])
    else:
        raise SystemExit("run: no corner %r; one of typ, %s" % (corner, ", ".join(cd)))
    return PU.params(**kw)


def case_params(PU, corner: str) -> dict:
    """powerup.params of a corner with every --set case name applied."""
    p = base_params(PU, corner)
    for name, typ in CASE_NAMES.items():
        v = whatif.get(name)
        if v is not None:
            p[name] = typ(v)
    if name_set("tss18") and not name_set("tss19"):
        p["tss19"] = p["tss18"]
    for name, (grp, key) in SUP_NAMES.items():
        v = whatif.get(name)
        if v is not None:
            p[grp] = dict(p[grp], **{key: float(v)})
    v = whatif.get("if")
    if v is not None:
        p["if_amp"] = PU.amp_fs_v(PU.vals()) if v == "fs" else float(v)
    v = whatif.get("pon")
    if v is not None:
        p["pon"] = v not in ("0", "no", "false")
    v = whatif.get("adapter")
    if v is not None:
        p["c_adapter_uF"] = float(v)
    p["capk"] = whatif.get("capk") or p["capk"]
    return p


def name_set(n: str) -> bool:
    return n in whatif.sets()


def apply_part_sets(S, inp: dict) -> dict:
    """The start-up inputs with --set REF=VALUE applied to the parts startup.py derates: the bypass capacitor or a divider
    resistor of U22, U23, U24 (every corner keeps its signs, its t90 and final value are worked again) and the rail
    capacitors (the rail's min / typ / max move by the part's own records scaled to the new value)."""
    import powerup_board as B
    d = copy.deepcopy(inp)
    for reg, rec in d["ldo_adj"].items():
        top, bot, byp = S.LDO_ADJ[reg][:3]
        kc = kt = kb = 1.0
        if whatif.get(byp) is not None:
            kc = B.NLM.farads(whatif.get(byp)) / rec["cbyp"]["nominal_f"]
            for key in ("nominal_f", "bound_min_f", "typ_f", "max_f", "min_f"):
                rec["cbyp"][key] *= kc
        if whatif.get(top) is not None:
            kt = B.NLM.ohms(whatif.get(top)) / rec["top"]["ohm"]
        if whatif.get(bot) is not None:
            kb = B.NLM.ohms(whatif.get(bot)) / rec["bot"]["ohm"]
        if (kc, kt, kb) == (1.0, 1.0, 1.0):
            continue
        for ks in [rec["corners"]] + list(rec["by_case"].values()):
            for cc in ks.values():
                if isinstance(cc, dict) and "c" in cc:
                    cc["c"] *= kc
                    cc["r1"] *= kt
                    cc["r2"] *= kb
                    cc["vf"] = S.v_final(cc["vref"], cc["r1"], cc["r2"], cc["iadj"])
                    cc["t90_s"] = S.t_to_level(0.9 * rec["vnom_v"], cc["vref"], cc["vf"], cc["r1"] * cc["c"])
        rec["t90_s"] = {c: rec["corners"][c]["t90_s"] for c in ("fast", "typ", "slow")}
    for rail, rr in d["rails"].items():
        for c in rr["caps"]:
            v = whatif.get(c["ref"])
            if v is None:
                continue
            k = B.NLM.farads(v) / c["nominal_f"] - 1.0
            for key in ("min", "typ", "max"):
                rr["uF"][key] += k * c[key + "_f"] * 1e6
    return d


def analytic_of(T, S, p: dict, inp: dict) -> dict:
    c = T.corner("case", tss17=p["tss17"], tss18=p["tss18"], uvr=p["uvr"], tr12=p["tr12"], td50=p["tps"]["td_ms"],
                 td51=p["tps2"]["td_ms"], adj=p["adjk"], capk=p["capk"], pon=p["pon"], von=p["von"])
    # the supervisor levels of the case (the analytic model takes the end names; a set value is carried as is)
    a = T.sequence(c, inp)
    return a


def print_case(tag: str, s: dict, a: dict) -> None:
    f = lambda x: "never" if x is None else "%.2f" % x
    print("%-34s %8s %8s %8s %8s %8s %8s" % ("90 % time, ms", "1V0", "1V8", "3V3D", "3V3A", "U23 EN", "U25 EN"))
    print("%-34s %8s %8s %8s %8s %8s %8s" % ("analytic (timing.py)", f(a["t_up90_ms"]["1V0"]), f(a["t_up90_ms"]["1V8"]),
          f(a["t_up90_ms"]["3V3D"]), f(a["t_up90_ms"]["3V3A"]), f(a["t_u23_en_ms"]), f(a["t_u25_en_ms"])))
    if s:
        print("%-34s %8s %8s %8s %8s %8s %8s" % ("LTspice " + tag[:26], f(s["t_up90_ms"]["1V0"]), f(s["t_up90_ms"]["1V8"]),
              f(s["t_up90_ms"]["3V3D"]), f(s["t_up90_ms"]["3V3A"]), f(s["t_u23_en_ms"]), f(s["t_u25_en_ms"])))
        over = max(s[ph][n]["over_v"] for ph in ("up", "down") for n in s[ph] if n != "bat_ma")
        print("pins: worst over the LTC2292 limit %+.3f V; ADJ lowest %s V; 3V0 settles %.3f V; VCCO-VCCAUX above 2.625 V %.2f ms" % (
            over, {r: round(min(x["up"]["min_v"], x["down"]["min_v"]), 2) for r, x in s.get("adj", {}).items()},
            s["v_settled"]["3V0"], s["t_vcco_vccaux_above_ms"]))


def one_case(a) -> int:
    PU, S, T = _mods()
    import simcache
    t0 = time.time()
    nl, inp0, vcm_c, v = PU.build_inputs()
    inp = apply_part_sets(S, inp0)
    p = case_params(PU, a.case)
    loads, ia, fit = PU.load_table(nl), PU.avdd_ma(), PU.P.fit_ld39200()
    an = analytic_of(T, S, p, inp)
    # the committed case beside a what-if: its analytic row from the corner and the inputs without the overrides
    an0 = analytic_of(T, S, base_params(PU, a.case), inp0) if whatif.active() else an
    tag = "%s_%s_%s_%s" % (a.case, "iffs" if p["if_amp"] else "if0", p["u39"], p["fix"])
    committed = json.loads((HERE / "sim" / "powerup.json").read_text())["sets"].get("main", {}).get(tag)
    if a.show:
        whatif._unused_error("run.py --case")
        if whatif.active():
            print("what-if %s (analytic only; --show runs no simulator):" % ", ".join("%s=%s" % kv for kv in whatif.sets().items()))
            print_case(tag, None, an)
            print("committed %s:" % tag)
            print_case(tag, committed, an0)
        else:
            print_case(tag, committed, an)
        return 0
    text = PU.netlist(p, loads, fit, inp, ia, v, vcm_c)[0]
    whatif._unused_error("run.py --case")
    hit = simcache.cached(text, p["ton"]) is not None
    print("case %s: %s; analytic first, then LTspice%s" % (tag, ", ".join("%s=%s" % kv for kv in whatif.sets().items())
                                                          or "the board as built", " (cached)" if hit else ""), flush=True)
    print_case(tag, None, an)
    c = PU.case_result("case", p, loads, fit, inp, ia, v, vcm_c, save_traces=True)
    s = PU.summary(c)
    out = whatif.data_dir(HERE) / ("sim" if whatif.active() else "build") / "case.json"
    if not whatif.active():
        out = HERE / "build" / "case" / (tag + ".json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"tag": tag, "sets": whatif.sets(), "summary": s, "analytic": an, "traces": c.get("traces")},
                              default=float))
    print_case(tag, s, an)
    if committed and whatif.active():
        print("committed %s:" % tag)
        print_case(tag, committed, an0)
    print("%.1f s; %s; wrote %s" % (time.time() - t0, simcache.summary(), out))
    return 0


def run_step(cmd: list, label: str) -> float:
    t0 = time.time()
    r = subprocess.run([sys.executable, "-u"] + cmd, cwd=ROOT)
    dt = time.time() - t0
    print("== %s: exit %d, %.0f s" % (label, r.returncode, dt), flush=True)
    if r.returncode not in (0,):
        raise SystemExit("run: %s failed (exit %d)" % (label, r.returncode))
    return dt


def full(a) -> int:
    if a.cold:
        shutil.rmtree(HERE / "build" / "cache" / "sim", ignore_errors=True)
        print("cache emptied: a cold run")
    j = ["--jobs", str(max(1, min(4, a.jobs)))]
    t0 = time.time()
    times = {}
    seq = HERE.relative_to(ROOT)
    times["startup"] = run_step([str(seq / "startup.py")] + j, "startup.py (focused check)")
    times["powerup"] = run_step([str(seq / "powerup.py")] + j, "powerup.py")
    times["options"] = run_step([str(seq / "options.py")] + j, "options.py")
    times["port"] = run_step([str(seq / "port.py")] + j, "port.py")
    times["timing"] = run_step([str(seq / "timing.py")], "timing.py (analytic, against the runs)")
    times["facts"] = run_step([str(seq / "verdicts.py"), "--facts"], "verdicts.py --facts")
    total = time.time() - t0
    rec = HERE / "build" / "runtime.json"
    rec.parent.mkdir(parents=True, exist_ok=True)
    rec.write_text(json.dumps({"total_s": total, "steps_s": times, "cold": a.cold, "jobs": int(j[1])}, indent=1))
    try:
        import freshness
        print("%s written" % freshness.write_record(HERE).relative_to(ROOT))
    except ImportError:                  # the sim image has no PyYAML: the record is written natively
        print("freshness.sha256.json not written here (no PyYAML in the sim image): "
              "./run python3 tools/freshness.py write analysis/32_sequencing")
    print("run --full: %.0f s (%s)" % (total, ", ".join("%s %.0f s" % kv for kv in times.items())))
    return 0


def check() -> int:
    seq = HERE.relative_to(ROOT)
    bad = 0
    for cmd in ([str(seq / "startup.py"), "--inputs", "--check"], [str(seq / "timing.py"), "--check"],
                [str(seq / "verdicts.py"), "--facts", "--check"],
                [str(seq / "survey.py"), "--tables", "--check"]):
        r = subprocess.run([sys.executable] + cmd, cwd=ROOT, capture_output=True, text=True)
        print(("ok   " if r.returncode == 0 else "FAIL ") + " ".join(cmd) + ("" if r.returncode == 0 else "\n" + r.stdout[-1500:]))
        bad += r.returncode != 0
    return 1 if bad else 0


def main(argv=None) -> int:
    ap = whatif.parser(__doc__)
    ap.add_argument("--full", action="store_true", help="every simulation, the analytic engine and the facts -> sim/")
    ap.add_argument("--review", action="store_true", help="two extreme corners, IF off -> build/review/ (about 15 s)")
    ap.add_argument("--case", metavar="CORNER", help="one case (with --set: in build/whatif/<tag>/)")
    ap.add_argument("--jobs", type=int, default=3, help="parallel LTspice runs (default 3, at most 4)")
    ap.add_argument("--cold", action="store_true", help="with --full: empty the simulation cache first")
    a = ap.parse_args(argv)
    if a.case:
        return one_case(a)
    if a.check:
        return check()
    if a.review:
        run_step([str(HERE.relative_to(ROOT) / "powerup.py"), "--review", "--jobs", str(min(4, a.jobs))], "review")
        return 0
    if a.full:
        if whatif.active():
            raise SystemExit("run: --full writes the committed data; a what-if runs one --case")
        return full(a)
    ap.print_help()
    return 2


if __name__ == "__main__":
    whatif.early(__doc__)
    sys.exit(main())
