"""ana-02 step 4: the runs of powerup.py judged against the limits of limits.py, worst case over the corner set.

Reads sim/powerup.json (written by powerup.py) and states, for the board as built ("none") and with the fixes of
step 6 ("chosen", evaluated and not applied):
  rail order       1V0, 1V8, 3V3D reaching 90 % in the order of DS181 p.8 (power-off in reverse, at 10 %)
  ramp time        each of the three FPGA rails, from 1 % to 90 % of its set voltage, against DS181 Table 7 (0.2 to 50 ms)
  supervisor       release time of U50 (1V0 above its threshold to U23 enabled) and of U51 (1V8 to U25 enabled), the
                   delay the part adds; the datasheet delay range is in powerup.params (tps td_ms)
  VCCO - VCCAUX    time above 2.625 V per power cycle, against TVCCO2VCCAUX (the strictest listed figure, 125 C)
  LTC2292 pins     peak voltage over VDD + 0.3 V (an absolute maximum, p.2: the verdict), the time over it, and the clamp
                   current, reported and not judged: no pin has a continuous clamp-current rating. The analog current is
                   printed beside the 100 mA of Note 3 (p.5), which is a latch-up test figure, for scale only (`i_ok`
                   means under that figure, not inside a rating); the logic pins (CLK, MUX, OE, SHDN) have no figure at
                   all (limits.LOGIC_CLAMP_STATUS = open). The current's size rests on assumed internal diodes (A1).
  control pins     OEA, OEB, SHDNA, SHDNB (driven by the FPGA through its pull-ups or its outputs) while 3V0 is down

    ./run --native python3 analysis/32_sequencing/verdicts.py      prints the tables
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("seq32_limits_v", HERE / "limits.py")
LIM = importlib.util.module_from_spec(_spec)
sys.modules["seq32_limits_v"] = LIM
_spec.loader.exec_module(LIM)

RAILS = LIM.POWER_ON_ORDER                    # ("1V0", "1V8", "3V3D")
CTL = ("oea", "oeb", "shdna", "shdnb")
ANALOG = ("ainpa", "ainna", "ainpb", "ainnb")
TVCCO2VCCAUX_STRICT_MS = min(ms for _, ms in LIM.TVCCO2VCCAUX_MS)


def ramp_ms(s: dict, rail: str):
    """Ramp time of a rail: from 1 % to 90 % of its set voltage (the sheet says GND to 90 %; the first 1 % of an
    exponential or soft-start rise is below the simulator's noise floor)."""
    a, b = s["t_up01_ms"][rail], s["t_up90_ms"][rail]
    return None if a is None or b is None else b - a


def order_off_violations(t_fall10: dict) -> list:
    """Power-off: the reverse of the power-on order, so 3V3D must be down (10 %) before 1V8, and 1V8 before 1V0."""
    out = []
    order = LIM.POWER_OFF_ORDER
    for i, a in enumerate(order):
        for b in order[i + 1:]:
            if t_fall10[a] is not None and t_fall10[b] is not None and t_fall10[a] > t_fall10[b]:
                out.append((a, b, t_fall10[a] - t_fall10[b]))
    return out


def _minus(a, b):
    return None if a is None or b is None else a - b


def case_row(s: dict) -> dict:
    """One case judged. A rail that never reaches 90 % (3V3D when the final 1V8 stays below U51's release) is listed in
    `never_up` and counts as no order violation of its own (it is a finding of its own)."""
    up = {k: (s["t_up90_ms"][k] if s["t_up90_ms"][k] is not None else float("inf")) for k in RAILS}
    r = {"order_up": LIM.order_violations(up), "never_up": [k for k in RAILS if s["t_up90_ms"][k] is None],
         "order_off": order_off_violations({k: s["t_fall10_ms"][k] for k in RAILS}),
         "ramp_ms": {k: ramp_ms(s, k) for k in RAILS},
         "t_u50_ms": _minus(s["t_u23_en_ms"], s["t_1v0_vit_ms"]), "t_u51_ms": _minus(s["t_u25_en_ms"], s["t_1v8_vit_ms"]),
         "vcco_vccaux_above_ms": s.get("t_vcco_vccaux_above_ms"),
         "vcco_minus_vccaux_max_v": s["vcco_minus_vccaux_max_v"]}
    for ph in ("up", "down"):
        r[ph] = {n: s[ph][n] for n in s[ph] if n != "bat_ma"}
    return r


def worst_case(sets: dict, fix: str) -> dict:
    """Worst over every 'main' case of the fix set (corners, IF drive, U39 model)."""
    rows = {t: case_row(s) for t, s in sets.items() if t.endswith("_" + fix)}
    w = {"cases": len(rows), "order_up_bad": sorted(t for t, r in rows.items() if r["order_up"]),
         "order_off_bad": sorted(t for t, r in rows.items() if r["order_off"]), "ramp_ms": {}, "pins": {}}
    for k in RAILS:
        v = [r["ramp_ms"][k] for r in rows.values() if r["ramp_ms"][k] is not None]
        w["ramp_ms"][k] = {"min": min(v), "max": max(v), "ok": all(LIM.ramp_ok(k, x) for x in v)}
    for key in ("t_u50_ms", "t_u51_ms"):
        v = [r[key] for r in rows.values() if r[key] is not None]
        w[key] = {"min": min(v), "max": max(v)}
    w["never_up"] = sorted(t for t, r in rows.items() if r["never_up"])
    v = [r["vcco_vccaux_above_ms"] for r in rows.values() if r["vcco_vccaux_above_ms"] is not None]
    w["vcco_vccaux_above_ms"] = {"max": max(v) if v else None, "limit_ms": TVCCO2VCCAUX_STRICT_MS,
                                 "ok": (max(v) <= TVCCO2VCCAUX_STRICT_MS) if v else None}
    w["vcco_minus_vccaux_max_v"] = max(r["vcco_minus_vccaux_max_v"] for r in rows.values())
    pins = rows[next(iter(rows))]["up"].keys()
    for n in pins:
        kind = "analog" if n in ANALOG else ("control" if n in CTL else "clock")
        lim = LIM.clamp_limit_a(kind)
        e = {"kind": kind}
        for ph in ("up", "down"):
            e[ph] = {"peak_v": max(r[ph][n]["peak_v"] for r in rows.values()),
                     "over_v": max(r[ph][n]["over_v"] for r in rows.values()),
                     "under_v": min(r[ph][n]["under_v"] for r in rows.values()),
                     "i_ma": max(r[ph][n]["i_adc_ma"] for r in rows.values()),
                     "t_over_us": max(r[ph][n]["t_over_us"] for r in rows.values())}
        e["i_limit_ma"] = None if lim is None else lim * 1e3
        e["i_ok"] = None if lim is None else bool(max(e["up"]["i_ma"], e["down"]["i_ma"]) * 1e-3 <= lim)
        e["v_ok"] = bool(max(e["up"]["over_v"], e["down"]["over_v"]) <= 0.0)
        w["pins"][n] = e
    return w


def load(path: Path = HERE / "sim" / "powerup.json") -> dict:
    return json.loads(Path(path).read_text())


def report(d: dict) -> str:
    out = []
    for fix in ("none", "chosen"):
        w = worst_case(d["sets"]["main"], fix)
        out.append("== fix set %s: %d cases (power corners x IF drive x U39 model)" % (fix, w["cases"]))
        rows = {t: case_row(s) for t, s in d["sets"]["main"].items() if t.endswith("_" + fix)}
        out.append("rail order up   violations: %s" % (w["order_up_bad"] or "none"))
        pairs = {}
        for r in rows.values():
            for a, b, dt in r["order_off"]:
                pairs[(a, b)] = max(pairs.get((a, b), 0.0), dt)
        out.append("rail order off  out of order in %d of %d cases, worst by pair (ms): %s" % (
            len(w["order_off_bad"]), w["cases"], {"%s after %s" % k: round(x, 2) for k, x in pairs.items()} or "none"))
        for k in RAILS:
            v = [s["t_up90_ms"][k] for t, s in d["sets"]["main"].items() if t.endswith("_" + fix) and s["t_up90_ms"][k] is not None]
            out.append("90 %% of %s at %.1f to %.1f ms" % (k, min(v), max(v)))
        out.append("3V3D never comes up in: %s" % (w["never_up"] or "none"))
        for k, e in w["ramp_ms"].items():
            out.append("ramp %-5s %7.2f to %7.2f ms  window %.1f to %.0f  %s" % (
                k, e["min"], e["max"], *LIM.RAIL_RAMP_MS[k], "ok" if e["ok"] else "OUT OF WINDOW"))
        if fix == "none":
            for t, r in sorted(rows.items()):
                if "_if0_nosink_" in t:
                    out.append("  %-40s ramp 1V0 %6.2f 1V8 %6.2f 3V3D %s ms" % (
                        t, r["ramp_ms"]["1V0"], r["ramp_ms"]["1V8"],
                        "never" if r["ramp_ms"]["3V3D"] is None else "%6.2f" % r["ramp_ms"]["3V3D"]))
        out.append("U50 release %.1f to %.1f ms, U51 release %.1f to %.1f ms" % (
            w["t_u50_ms"]["min"], w["t_u50_ms"]["max"], w["t_u51_ms"]["min"], w["t_u51_ms"]["max"]))
        e = w["vcco_vccaux_above_ms"]
        out.append("VCCO-VCCAUX above %.3f V: max %s ms against %.0f ms (max difference %.3f V)" % (
            LIM.VCCO_MINUS_VCCAUX_V, e["max"], e["limit_ms"], w["vcco_minus_vccaux_max_v"]))
        for n, p in w["pins"].items():
            out.append("%-6s %-7s up: over %+.3f V %8.1f us %9.3g mA | down: over %+.3f V %8.1f us %9.3g mA | current figure %s -> %s" % (
                n, p["kind"], p["up"]["over_v"], p["up"]["t_over_us"], p["up"]["i_ma"], p["down"]["over_v"],
                p["down"]["t_over_us"], p["down"]["i_ma"],
                "none on file" if p["i_limit_ma"] is None else "%g mA latch-up test" % p["i_limit_ma"],
                "not judged" if p["i_ok"] is None else ("under the latch-up figure, not judged" if p["i_ok"] else "OVER the latch-up figure")))
    return "\n".join(out)


# ---- facts: every verdict number, with its unit and where it comes from (sim/facts.json) ---------------------------------
FACTS = HERE / "sim" / "facts.json"


def _sets(d, name="main"):
    return d["sets"].get(name, {})


def facts() -> dict:
    """{key: {value, unit, source}}: the numbers the verdicts state, from the stored runs (powerup, options, port), the
    analytic engine (timing.json) and the start-up inputs. figures.py and the writeup may quote only these."""
    sim = HERE / "sim"
    pu, tm = load(), json.loads((sim / "timing.json").read_text())
    inp = json.loads((sim / "startup_inputs.json").read_text())
    opt = json.loads((sim / "options.json").read_text())
    port = json.loads((sim / "port.json").read_text())
    F = {}

    def put(key, value, unit, source):
        F[key] = {"value": value, "unit": unit, "source": source}

    for fix in ("none", "chosen"):
        w = worst_case(_sets(pu), fix)
        src = "sim/powerup.json main, fix %s (%d cases)" % (fix, w["cases"])
        for k in RAILS:
            put("ramp_%s_%s_lo_ms" % (k.lower(), fix), w["ramp_ms"][k]["min"], "ms", src)
            put("ramp_%s_%s_hi_ms" % (k.lower(), fix), w["ramp_ms"][k]["max"], "ms", src)
            put("ramp_%s_%s_ok" % (k.lower(), fix), w["ramp_ms"][k]["ok"], "", src + "; DS181 Table 7 0.2 to 50 ms")
            v = [s["t_up90_ms"][k] for t, s in _sets(pu).items() if t.endswith("_" + fix) and s["t_up90_ms"][k] is not None]
            put("t90_%s_%s_lo_ms" % (k.lower(), fix), min(v), "ms", src)
            put("t90_%s_%s_hi_ms" % (k.lower(), fix), max(v), "ms", src)
        put("ramp_1v8_%s_over_pct" % fix, (w["ramp_ms"]["1V8"]["max"] / 50.0 - 1) * 100, "%", src + "; against 50 ms")
        put("order_up_bad_%s" % fix, len(w["order_up_bad"]), "cases", src)
        put("never_up_%s" % fix, len(w["never_up"]), "cases", src)
        put("u50_release_%s_lo_ms" % fix, w["t_u50_ms"]["min"], "ms", src)
        put("u50_release_%s_hi_ms" % fix, w["t_u50_ms"]["max"], "ms", src)
        put("u51_release_%s_lo_ms" % fix, w["t_u51_ms"]["min"], "ms", src)
        put("u51_release_%s_hi_ms" % fix, w["t_u51_ms"]["max"], "ms", src)
        put("vcco_vccaux_above_%s_ms" % fix, w["vcco_vccaux_above_ms"]["max"], "ms", src)
        put("vcco_minus_vccaux_max_%s_v" % fix, w["vcco_minus_vccaux_max_v"], "V", src)
        pairs = {}
        for t, s in _sets(pu).items():
            if t.endswith("_" + fix):
                for a, b, dt in case_row(s)["order_off"]:
                    pairs[(a, b)] = max(pairs.get((a, b), 0.0), dt)
        for (a, b), dt in pairs.items():
            put("off_%s_after_%s_%s_ms" % (a.lower(), b.lower(), fix), dt, "ms", src)
        for n, p in w["pins"].items():
            for ph in ("up", "down"):
                put("pin_%s_%s_over_%s_v" % (n, ph, fix), p[ph]["over_v"], "V", src + "; LTC2292 VDD + 0.3 V")
                put("pin_%s_%s_i_%s_ma" % (n, ph, fix), p[ph]["i_ma"], "mA", src)
                put("pin_%s_%s_tover_%s_us" % (n, ph, fix), p[ph]["t_over_us"], "us", src)
    adj = {}
    for t, s in _sets(pu).items():
        for reg, x in s.get("adj", {}).items():
            e = adj.setdefault(reg, {"min_v": 0.0, "i_ma": 0.0, "t_us": 0.0})
            for ph in ("up", "down"):
                e["min_v"] = min(e["min_v"], x[ph]["min_v"])
                e["i_ma"] = max(e["i_ma"], x[ph]["i_clamp_peak_ma"])
                e["t_us"] = max(e["t_us"], x[ph]["t_below_us"])
    for reg, e in adj.items():
        src = "sim/powerup.json main, every case; ESD diode assumed (startup.LD39ADJ); limit -0.3 V st-ld39200-datasheet p.5"
        put("adj_%s_min_v" % reg.lower(), e["min_v"], "V", src)
        put("adj_%s_clamp_ma" % reg.lower(), e["i_ma"], "mA", src)
        put("adj_%s_below_us" % reg.lower(), e["t_us"], "us", src)
    for sname in ("x_mixC", "x_pon", "x_wall", "x_vfmin"):
        for t, s in _sets(pu, sname).items():
            if not t.endswith("_none"):
                continue
            key = "%s_%s" % (sname[2:].lower(), t.replace("_if0_nosink_none", ""))
            r = case_row(s)
            for k in RAILS:
                put("%s_t90_%s_ms" % (key, k.lower()), s["t_up90_ms"][k], "ms", "sim/powerup.json " + sname)
                put("%s_ramp_%s_ms" % (key, k.lower()), r["ramp_ms"][k], "ms", "sim/powerup.json " + sname)
                put("%s_fall10_%s_ms" % (key, k.lower()), s["t_fall10_ms"][k], "ms", "sim/powerup.json " + sname)
            put("%s_order_off_bad" % key, len(r["order_off"]), "pairs", "sim/powerup.json " + sname)
    u23 = inp["ldo_adj"]["U23"]
    put("u23_t90_typ_ms", u23["t90_s"]["typ"] * 1e3, "ms", "startup_inputs.json (hand, reference settled)")
    for c, d in u23["t90_by_case_s"].items():
        put("u23_t90_%s_fast_ms" % c, d["fast"] * 1e3, "ms", "startup.adj_corners, every sign combination, case " + c)
        put("u23_t90_%s_slow_ms" % c, d["slow"] * 1e3, "ms", "startup.adj_corners, every sign combination, case " + c)
    put("c97_max_nF", u23["cbyp"]["max_f"] * 1e9, "nF", "startup.cap_record: nominal + tolerance")
    put("c97_min_nF", u23["cbyp"]["min_f"] * 1e9, "nF", "startup.cap_record: bounded DC-bias loss")
    m = tm["u51_margin"]
    put("u51_release_max_v", m["release_max_v"], "V", m["source"])
    for c, x in m["cases"].items():
        put("u51_margin_%s_mv" % c, x["margin_mv"], "mV", "timing.u51_margin, with IADJ 100 nA")
        put("u51_margin_%s_no_iadj_mv" % c, x["margin_no_iadj_mv"], "mV", "timing.u51_margin, IADJ 0")
        put("v1v8_final_min_%s_v" % c, x["vf_min_v"], "V", "startup.adj_corners vf_min")
    r3 = tm["ramp_3v3d"]["cases"]
    put("ramp_3v3d_hand_typ_ms", r3["typ"]["ramp_ms"], "ms", "timing.ramp_3v3d: Figure 23 typical, ISC 3.5 A typical")
    put("ramp_3v3d_hand_max_pon_ms", r3["max_pon"]["ramp_ms"], "ms", "timing.ramp_3v3d: C max, power-on currents")
    w = tm["wall_off"]
    put("wall_t_uvlo_typ_ms", w["t_uvlo_typ_ms"], "ms", "timing.wall_off (adapter %g uF assumed)" % w["adapter_c_uF"])
    put("wall_p_in_w", w["p_in_w"], "W", "timing.wall_off")
    for rail, d in tm["agreement"].get("max_diff_ms", {}).items():
        put("agree_t90_%s_ms" % rail.lower(), d, "ms", "timing.agreement: analytic minus LTspice, main if0 none cases")
    for vn, sets in opt["sets"].items():
        wv = worst_case(sets, "none")
        for k in RAILS:
            put("opt_%s_ramp_%s_hi_ms" % (vn, k.lower()), wv["ramp_ms"][k]["max"], "ms", "sim/options.json " + vn)
            put("opt_%s_ramp_%s_lo_ms" % (vn, k.lower()), wv["ramp_ms"][k]["min"], "ms", "sim/options.json " + vn)
    put("port_checks_fail", sum(1 for c in port.get("checks", []) if not c["ok"]), "checks", "sim/port.json")
    put("powerup_checks_fail", sum(1 for c in pu.get("checks", []) if not c["ok"]), "checks", "sim/powerup.json")
    return F


def facts_main(check: bool) -> int:
    new = json.dumps(facts(), indent=1, sort_keys=True, default=float) + "\n"
    if check:
        same = FACTS.exists() and FACTS.read_text() == new
        print("sim/facts.json %s" % ("up to date" if same else "differs from the stored runs"))
        return 0 if same else 1
    FACTS.write_text(new)
    print("wrote %s (%d facts)" % (FACTS, len(json.loads(new))))
    return 0


if __name__ == "__main__":
    if "--facts" in sys.argv:
        sys.exit(facts_main("--check" in sys.argv))
    print(report(load()))
