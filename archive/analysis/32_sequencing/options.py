"""ana-02 step 5: the option of a 100 nF bypass capacitor on C97 (U23, 1V8), and on C96 (U22, 5V) and C99 (U24, 3V3A).

Evaluated and not applied: nothing under kicad/ changes. The option is a value change of the capacitor from OUT to ADJ
of the adjustable LD39200. Its part number is the user's choice; the evaluation takes the same family as the fitted
part (Samsung CL05, X5R, 10 V, 0402, tolerance K, so CL05A104KP5NNNC for 100 nF), with the same limits on what is
on file: no DC-bias curve for it, so its minimum takes the bounded loss of seqdata.CAP_BIAS_RULE and its maximum the
nominal plus tolerance, as startup.py does for the 470 nF part (ana-02 audit: no "no bypass" corner any more).

Variants, each over the eight power corners of powerup.corners(), IF amplifier off (and the IF envelope for base and
all3 at the two extreme corners; U39 nosink, board as built apart from the capacitor):
  base       C96, C97, C99 at 470 nF (as built): the same netlists as powerup.py's, so the cache shares them
  c97        C97 only at 100 nF
  c96        C96 only
  c99        C99 only
  all3       all three at 100 nF
The whole-tree run answers: rail order, ramp time of 1V0, 1V8, 3V3D against DS181 Table 7, supervisor releases,
VCCO - VCCAUX, and the LTC2292 pins. The hand time constants (tau = R1 x CBYP, t90) are written beside them.

Commands, from the repo root
    ./run --sim-batch python3 -u analysis/32_sequencing/options.py [--jobs N]           the runs -> sim/options.json
    ./run --native python3 analysis/32_sequencing/options.py --print                    the tables (no simulator)
--jobs N: parallel LTspice runs, default 3, at most 4.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import powerup as PU  # noqa: E402
import simcache  # noqa: E402
import powerup_sim as P  # noqa: E402
import startup as S  # noqa: E402
import verdicts as V  # noqa: E402

OUT = HERE / "sim" / "options.json"
C_OPTION_F = 100e-9
VARIANTS = {"base": (), "c97": ("U23",), "c96": ("U22",), "c99": ("U24",), "all3": ("U22", "U23", "U24")}
TWO = ("u17f_u18f_ldof", "u17s_u18s_ldos")
REG_OF ={"C96": "U22", "C97": "U23", "C99": "U24"}


def variant_inputs(inp: dict, changed: tuple) -> dict:
    """The start-up inputs with the bypass capacitor of each regulator in `changed` at 100 nF (the same part family in
    0402, so its records scale with the nominal value: tolerance, class and the bounded DC-bias loss are fractions of it);
    every corner of startup.adj_corners keeps its signs and takes the scaled capacitor, and its t90 is worked again."""
    d = copy.deepcopy(inp)
    for reg, rec in d["ldo_adj"].items():
        cb = rec["cbyp"]
        k = C_OPTION_F / cb["nominal_f"] if reg in changed else 1.0
        for key in ("nominal_f", "bound_min_f", "typ_f", "max_f", "min_f"):
            cb[key] *= k
        for ks in [rec["corners"]] + list(rec["by_case"].values()):
            for cc in ks.values():
                if isinstance(cc, dict) and "c" in cc:
                    cc["c"] *= k
                    cc["t90_s"] = S.t_to_level(0.9 * rec["vnom_v"], cc["vref"], cc["vf"], cc["r1"] * cc["c"])
        rec["c_f"] = {c: rec["corners"][c]["c"] for c in ("fast", "typ", "slow")}
        rec["tau_s"] = {c: rec["corners"][c]["r1"] * rec["corners"][c]["c"] for c in ("fast", "typ", "slow")}
        rec["t90_s"] = {c: rec["corners"][c]["t90_s"] for c in ("fast", "typ", "slow")}
    return d


def hand_table(inp: dict, case: str | None = None) -> dict:
    """Per regulator and variant: tau and t90 (ms) at fast (bound), typ, slow, by hand (startup.py equations); at the runs'
    case set (startup.HEADLINE_CASE, local worst) or, with `case`, at another temperature case of startup.CASES."""
    if case is not None:
        inp = copy.deepcopy(inp)
        for rec in inp["ldo_adj"].values():
            rec["corners"] = copy.deepcopy(rec["by_case"][case])       # a copy: variant_inputs scales both
    out = {}
    for name, changed in VARIANTS.items():
        d = variant_inputs(inp, changed)
        out[name] = {reg: {"c_nf": {c: rec["c_f"][c] * 1e9 for c in ("fast", "typ", "slow")},
                           "tau_ms": {c: rec["tau_s"][c] * 1e3 for c in ("fast", "typ", "slow")},
                           "t90_ms": {c: rec["t90_s"][c] * 1e3 for c in ("fast", "typ", "slow")},
                           "rail": rec["rail"], "r_top_ohm": rec["top"]["ohm"]}
                     for reg, rec in d["ldo_adj"].items()}
    return out


def run_all(jobs: int = 3) -> dict:
    nl, inp, vcm_c, v = PU.build_inputs()
    loads, ia, fit = PU.load_table(nl), PU.avdd_ma(), P.fit_ld39200()
    amp_fs = PU.amp_fs_v(v)
    J = []
    for vn, changed in VARIANTS.items():
        vi = variant_inputs(inp, changed)
        for nm, kw in PU.corners():
            for ifn, amp in (("if0", 0.0), ("iffs", amp_fs)):
                # the IF envelope: the two extreme corners, base and all3
                if ifn == "iffs" and (vn not in ("base", "all3") or nm not in TWO):
                    continue
                p = PU.params(**kw, if_amp=amp, u39="nosink", fix="none")
                J.append((vn, "%s_%s_%s_none" % (nm, ifn, "nosink"), p, vi))

    def one(job):
        vn, tag, p, vi = job
        c = PU.case_result("a02_opt_%s_%s" % (vn, tag), p, loads, fit, vi, ia, v, vcm_c)
        s = PU.summary(c)
        print("%-6s %-36s 1V8 90%% at %6.2f ms  ramp %6.2f" % (vn, tag, s["t_up90_ms"]["1V8"] or -1,
                                                              V.ramp_ms(s, "1V8") or -1), flush=True)
        return vn, tag, s

    done = simcache.pmap(one, J, jobs, label="options", est_s=PU.EST_CASE_S)
    # the case set (2026-12-13 audit A6): the runs and `hand` take each divider corner at startup.HEADLINE_CASE (the local-worst
    # board, the dividers above their rating), as powerup.py does; the survey row rail_1v8 is judged on the local typical board,
    # so the hand values are also given per temperature case (hand_by_case) for a comparison on one board
    res = {"source": "analysis/32_sequencing/options.py", "c_option_nf": C_OPTION_F * 1e9, "variants": {k: list(x) for k, x in VARIANTS.items()},
           "case_set": S.HEADLINE_CASE, "hand": hand_table(inp), "hand_by_case": {c: hand_table(inp, c) for c in S.CASES}, "sets": {}}
    for vn, tag, s in done:
        res["sets"].setdefault(vn, {})[tag] = s
    res["checks"] = checks(res)
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(res, separators=(",", ":"), default=float))
    bad = [c for c in res["checks"] if not c["ok"]]
    for c in bad:
        print("CHECK FAIL", c["what"])
    print("checks: %d pass, %d fail" % (len(res["checks"]) - len(bad), len(bad)))
    print("wrote", OUT)
    return 1 if bad else 0


def checks(res: dict) -> list:
    """Each variant: every case settles, no simulator warning, 3V3D up before the removal; the simulated 90 % time of
    each changed rail is within 10 % + 1 ms of the hand t90 (the reference ramp and the load add to it)."""
    out = []
    for vn, sets in res["sets"].items():
        for tag, s in sets.items():
            out.append({"what": "%s %s: 3V3D up before the removal, 3V0 settles, no warning" % (vn, tag),
                        "ok": bool(s["t_up90_ms"]["3V3D"] is not None and s["t_up90_ms"]["3V3D"] < PU.T_OFF_MS
                                   and abs(s["v_settled"]["3V0"] - 3.0) < 0.06 and not s["log_warn"])})
    for vn, changed in VARIANTS.items():
        for reg in changed:
            rail = S.LDO_ADJ[reg][3]
            for tag, s in res["sets"][vn].items():
                corner = "fast" if tag.startswith("u17f_u18f_ldof") else ("slow" if tag.startswith("u17s_u18s_ldos") else None)
                if corner is None or "_if0_" not in tag:
                    continue
                hand = res["hand"][vn][reg]["t90_ms"][corner]
                # U22 and U24 start while their input (5V6, 3V8) is still in its soft start: with a small bypass capacitor
                # the output follows VIN - VDO, so the ramp is the input's, from VIN = 1.25 V (the model's minimum input) to
                # 0.9 VOUT + VDO, over the buck's soft start (tSS 3.2 ms fast, 5.4 ms slow)
                vin_rail = S.LDO_ADJ[reg][4]
                tss = PU.P.TSS_MS[0 if corner == "fast" else 1]
                vnom = S.NOM[rail]
                t_in = tss * (0.9 * vnom + PU.P.VDO - 1.25) / S.NOM[vin_rail] if reg != "U23" else 0.0
                want = max(hand, t_in)
                r = V.ramp_ms({"t_up01_ms": s["t_up01_ms"], "t_up90_ms": s["t_up90_ms"]}, rail) if rail in s["t_up90_ms"] else None
                if r is not None:
                    out.append({"what": "%s %s %s: simulated ramp %.2f ms against the larger of hand t90 %.2f ms and the input's "
                                        "soft start %.2f ms" % (vn, reg, corner, r, hand, t_in),
                                "ok": bool(abs(r - want) <= 0.1 * want + 1.0)})
    return out


def report(d: dict) -> str:
    out = ["bypass capacitor option: C96 / C97 / C99 from 470 nF to %g nF (bounded minimum, physical maximum)" % d["c_option_nf"]]
    out.append("hand: tau = R1 x CBYP and t90 (ms), fast / typ / slow")
    for vn in VARIANTS:
        for reg, h in d["hand"][vn].items():
            if reg in VARIANTS[vn] or vn == "base":
                out.append("  %-5s %s (%s, R1 %.0f ohm): C %s nF  tau %s ms  t90 %s ms" % (
                    vn, reg, h["rail"], h["r_top_ohm"], " / ".join("%.0f" % h["c_nf"][c] for c in ("fast", "typ", "slow")),
                    " / ".join("%.2f" % h["tau_ms"][c] for c in ("fast", "typ", "slow")),
                    " / ".join("%.2f" % h["t90_ms"][c] for c in ("fast", "typ", "slow"))))
    for vn, sets in d["sets"].items():
        w = V.worst_case(sets, "none")
        out.append("== %s: %d cases" % (vn, w["cases"]))
        out.append("  order up violations: %s; order off out of order in %d of %d" % (
            w["order_up_bad"] or "none", len(w["order_off_bad"]), w["cases"]))
        for k, e in w["ramp_ms"].items():
            lo, hi = V.LIM.RAIL_RAMP_MS[k]
            out.append("  ramp %-5s %6.2f to %6.2f ms  window %.1f to %.0f  %s" % (
                k, e["min"], e["max"], lo, hi, "ok" if e["ok"] else "OUT OF WINDOW"))
        for k in V.RAILS:
            t = [s["t_up90_ms"][k] for s in sets.values()]
            out.append("  90 %% of %s at %.1f to %.1f ms" % (k, min(t), max(t)))
        out.append("  U50 release %.1f to %.1f ms, U51 %.1f to %.1f ms; VCCO-VCCAUX above 2.625 V: %s ms (max %.3f V)" % (
            w["t_u50_ms"]["min"], w["t_u50_ms"]["max"], w["t_u51_ms"]["min"], w["t_u51_ms"]["max"],
            w["vcco_vccaux_above_ms"]["max"], w["vcco_minus_vccaux_max_v"]))
        a = w["pins"]["ainpa"]
        c = w["pins"]["clka"]
        o = w["pins"]["oea"]
        out.append("  pins: analog over %.3f V up / %.3f V down, %.1f / %.1f mA; CLK over %.3f V down %.1f mA; OE over %.3f V down" % (
            a["up"]["over_v"], a["down"]["over_v"], a["up"]["i_ma"], a["down"]["i_ma"],
            c["down"]["over_v"], c["down"]["i_ma"], o["down"]["over_v"]))
    return "\n".join(out)


def main() -> int:
    if "--print" in sys.argv:
        print(report(json.loads(OUT.read_text())))
        return 0
    jobs = int(sys.argv[sys.argv.index("--jobs") + 1]) if "--jobs" in sys.argv else 3
    return run_all(min(simcache.MAX_JOBS, jobs))


if __name__ == "__main__":
    sys.exit(main())
