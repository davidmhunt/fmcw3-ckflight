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


def fall10_of_up(s: dict) -> dict:
    """The 10 % fall time of each FPGA rail that came up; None for a rail that never reached 90 % (its stored 'fall' is
    the removal instant itself, since it was already below 10 %, and is no fall)."""
    return {k: (s["t_fall10_ms"][k] if s["t_up90_ms"][k] is not None else None) for k in RAILS}


def all_up(s: dict) -> bool:
    return all(s["t_up90_ms"][k] is not None for k in RAILS)


def case_row(s: dict) -> dict:
    """One case judged. A rail that never reaches 90 % (3V3D when the final 1V8 stays below U51's release) is listed in
    `never_up` and counts as no order violation of its own (it is a finding of its own): the power-up order is counted
    over the cases where every rail came up (`all_up`), and the removal order only over the rails that came up."""
    up = {k: (s["t_up90_ms"][k] if s["t_up90_ms"][k] is not None else float("inf")) for k in RAILS}
    r = {"order_up": LIM.order_violations(up), "never_up": [k for k in RAILS if s["t_up90_ms"][k] is None],
         "order_off": order_off_violations(fall10_of_up(s)),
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


# The case set of powerup.py, options.py and port.py (2026-12-13 audit A6): every adjustable LD39200's divider corner is taken
# at the local-worst temperature (startup.HEADLINE_CASE), where R43 to R48 sit above their 155 C rating (clamped); the survey
# rows (survey.py) are judged on the local typical board. Every fact from those runs says so in its source.
CASE_SET = "case set local_worst: the dividers at the local-worst temperature, above their rating (startup.HEADLINE_CASE)"


def facts() -> dict:
    """{key: {value, unit, source}}: the numbers the verdicts state, from the stored runs (powerup, options, port), the
    analytic engine (timing.json) and the start-up inputs. figures.py and the writeup may quote only these."""
    sim = HERE / "sim"
    pu, tm = load(), json.loads((sim / "timing.json").read_text())
    inp = json.loads((sim / "startup_inputs.json").read_text())
    assert inp["headline_case"] in CASE_SET, inp["headline_case"]       # the label below names the runs' case set
    opt = json.loads((sim / "options.json").read_text())
    port = json.loads((sim / "port.json").read_text())
    F = {}

    def put(key, value, unit, source):
        F[key] = {"value": value, "unit": unit, "source": source}

    for fix in ("none", "chosen"):
        w = worst_case(_sets(pu), fix)
        src = "sim/powerup.json main, fix %s (%d cases; %s)" % (fix, w["cases"], CASE_SET)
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
                put("%s_fall10_%s_ms" % (key, k.lower()), fall10_of_up(s)[k], "ms", "sim/powerup.json " + sname +
                    ("" if s["t_up90_ms"][k] is not None else "; never up, so no fall (the stored time is the removal instant)"))
            put("%s_order_off_bad" % key, len(r["order_off"]), "pairs", "sim/powerup.json " + sname)
    u23 = inp["ldo_adj"]["U23"]
    put("u23_t90_typ_ms", u23["t90_s"]["typ"] * 1e3, "ms", "startup_inputs.json (hand, reference settled)")
    for c, d in u23["t90_by_case_s"].items():
        put("u23_t90_%s_fast_ms" % c, d["fast"] * 1e3, "ms", "startup.adj_corners, every sign combination, case " + c)
        put("u23_t90_%s_slow_ms" % c, d["slow"] * 1e3, "ms", "startup.adj_corners, every sign combination, case " + c)
    for e in ("fast", "slow"):          # the rated-temperature (local typical) board, the headline's by-hand time constants
        c = u23["by_case"]["local_typ"][e]
        put("u23_tau_local_typ_%s_ms" % e, c["r1"] * c["c"] * 1e3, "ms", "startup.adj_corners, case local_typ: R1 x CBYP")
    put("c97_max_nF", u23["cbyp"]["max_f"] * 1e9, "nF", "startup.cap_record: nominal + tolerance")
    put("c97_min_nF", u23["cbyp"]["min_f"] * 1e9, "nF", "startup.cap_record: bounded DC-bias loss")
    m = tm["u51_margin"]
    put("u51_release_max_v", m["release_max_v"], "V", m["source"])
    put("u50_release_max_v", tm["u50_release"]["release_max_v"], "V", tm["u50_release"]["source"])
    for c, x in m["cases"].items():
        put("u51_margin_%s_mv" % c, x["margin_mv"], "mV", "timing.u51_margin, with IADJ 100 nA")
        put("u51_margin_%s_no_iadj_mv" % c, x["margin_no_iadj_mv"], "mV", "timing.u51_margin, IADJ 0")
        put("v1v8_final_min_%s_v" % c, x["vf_min_v"], "V", "startup.adj_corners vf_min")
    # the typical board: nominal parts at 25 C, IADJ zero (startup.adj_corners typ), against the same release level
    put("v1v8_final_typ_v", u23["vf_typ_v"], "V", "startup_inputs.json ldo_adj U23 vf_typ_v (nominal parts, 25 C, IADJ 0)")
    put("u51_margin_typ_mv", (u23["vf_typ_v"] - m["release_max_v"]) * 1e3, "mV", "v1v8_final_typ_v less u51_release_max_v")
    r3 = tm["ramp_3v3d"]["cases"]
    put("ramp_3v3d_hand_typ_ms", r3["typ"]["ramp_ms"], "ms", "timing.ramp_3v3d: Figure 23 typical, ISC 3.5 A typical")
    put("ramp_3v3d_hand_max_pon_ms", r3["max_pon"]["ramp_ms"], "ms", "timing.ramp_3v3d: C max, power-on currents")
    # where U25's current limit binds: Figure 23's curve starts at its steepest (C x 3.3 V / tau), briefly above ISC less the load
    for c in ("typ", "max"):
        src = "timing.ramp_3v3d %s: Figure 23 typical, ISC typical (seqdata.LD_ISC, no minimum)" % c
        put("ramp_3v3d_%s_c_uf" % c, r3[c]["c_uF"], "uF", src + "; the 3V3D rail capacitance")
        put("ramp_3v3d_%s_icap_peak_a" % c, r3[c]["i_cap_peak_a"], "A", src + "; C x 3.3 V / tau, the curve's initial demand")
        put("ramp_3v3d_%s_tilim_ms" % c, r3[c]["t_ilim_binds_ms"], "ms", src + "; time the output lags the curve at the limit")
        put("ramp_3v3d_%s_noilim_ms" % c, r3[c]["ramp_no_ilim_ms"], "ms", src + "; the 1 % to 90 % ramp with no current limit")
    put("ramp_3v3d_iavail_a", r3["typ"]["i_avail_a"], "A", "timing.ramp_3v3d: ISC typical less the typical 3V3D load")
    put("ramp_3v3d_ilim_floor_lo_ms", r3["min"]["ilim_floor_ms"], "ms", "timing.ramp_3v3d: C min x 2.97 V / (ISC - load), an average-current floor")
    put("ramp_3v3d_ilim_floor_hi_ms", r3["max"]["ilim_floor_ms"], "ms", "timing.ramp_3v3d: C max x 2.97 V / (ISC - load), an average-current floor")
    w = tm["wall_off"]
    put("wall_t_uvlo_typ_ms", w["t_uvlo_typ_ms"], "ms", "timing.wall_off (adapter %g uF assumed)" % w["adapter_c_uF"])
    put("wall_p_in_w", w["p_in_w"], "W", "timing.wall_off")
    for rail, d in tm["agreement"].get("max_diff_ms", {}).items():
        put("agree_t90_%s_ms" % rail.lower(), d, "ms", "timing.agreement: analytic minus LTspice, main if0 none cases")
    for vn, sets in opt["sets"].items():
        wv = worst_case(sets, "none")
        for k in RAILS:
            put("opt_%s_ramp_%s_hi_ms" % (vn, k.lower()), wv["ramp_ms"][k]["max"], "ms", "sim/options.json %s (%s)" % (vn, CASE_SET))
            put("opt_%s_ramp_%s_lo_ms" % (vn, k.lower()), wv["ramp_ms"][k]["min"], "ms", "sim/options.json %s (%s)" % (vn, CASE_SET))
    put("port_checks_fail", sum(1 for c in port.get("checks", []) if not c["ok"]), "checks", "sim/port.json")
    put("powerup_checks_fail", sum(1 for c in pu.get("checks", []) if not c["ok"]), "checks", "sim/powerup.json")
    deck_facts(put, pu, port, opt, tm)
    return F


def _worst_tag(rows: dict, f, best=max):
    vals = [(f(t), t) for t in rows if f(t) is not None]
    return best(vals)[1] if vals else None


def deck_facts(put, pu: dict, port: dict, opt: dict, tm: dict) -> None:
    """The other numbers the report and deck quote (ana-02 audit, deck part): the limits and the assumptions as facts, the
    corner counts and the worst case of each result, the loads, the fix variants of port.py, the CLK steady state, the
    start-up anchor, the hand values of options.py, the items of uncovered.py. Every one is read from a stored run or from
    the module that defines it (limits.py, seqdata.py), never typed here."""
    sys.path.insert(0, str(HERE))
    import port as PT
    import powerup_sim as P
    import seqdata as D
    import uncovered as U
    sim = HERE / "sim"
    su = json.loads((sim / "startup.json").read_text())
    unc = json.loads((sim / "uncovered.json").read_text())
    main = _sets(pu)
    # ---- limits, with the type of each (limits.LIMIT_TYPE)
    L = LIM.LTC2292
    put("lim_ramp_lo_ms", LIM.RAIL_RAMP_MS["1V8"][0], "ms", "limits.RAIL_RAMP_MS: DS181 Table 7 p.9, " + LIM.LIMIT_TYPE["ramp_ms"])
    put("lim_ramp_hi_ms", LIM.RAIL_RAMP_MS["1V8"][1], "ms", "limits.RAIL_RAMP_MS: DS181 Table 7 p.9, " + LIM.LIMIT_TYPE["ramp_ms"])
    put("lim_vcco_vccaux_v", LIM.VCCO_MINUS_VCCAUX_V, "V", "limits: DS181 p.8, " + LIM.LIMIT_TYPE["vcco_minus_vccaux_v"])
    put("lim_vcco_vccaux_ms", TVCCO2VCCAUX_STRICT_MS, "ms", "limits: DS181 Table 7 p.9 at Tj 125 C, " + LIM.LIMIT_TYPE["tvcco2vccaux_ms"])
    put("lim_pin_over_v", L["abs_over_v"][0], "V", "limits.LTC2292: p.2, VDD + 0.3 V, " + LIM.LIMIT_TYPE["abs_over_v"])
    put("lim_clamp_latchup_ma", L["i_clamp_analog_a"][0] * 1e3, "mA", "limits.LTC2292: p.5 Note 3, " + LIM.LIMIT_TYPE["i_clamp_analog_a"])
    put("lim_clamp_proposed_ma", LIM.LOGIC_CLAMP_PROPOSED_A * 1e3, "mA", "limits: DS181 Table 2 IIN, a proposal with no LTC2292 source")
    put("lim_clk_pw_ns", L["clk_pw_min_ns"][0], "ns", "limits.LTC2292: p.5, " + LIM.LIMIT_TYPE["clk_pw_min_ns"])
    put("lim_adj_v", D.LD_VADJ_ABS[0], "V", "seqdata.LD_VADJ_ABS: LD39200 p.5 Table 3, absolute maximum")
    put("lim_bat_if_ma", _port_rows_const("BAT_IF_MA"), "mA",
        "port_rows.BAT_IF_MA: nexperia-bat54 p.2 Table 5, continuous forward current (a rating)")
    put("lim_u6_short_ma", _port_rows_const("PL_IOSD_MA"), "mA", "port_rows.PL_IOSD_MA: microchip-pl133 p.3, short-circuit current (not a load rating)")
    put("lim_tpor_ms", U.hand()["flash"]["tpor_min_ms"], "ms", "uncovered.hand: DS181 p.58 power-on reset, minimum")
    # ---- the supervisors and the regulators' datasheet figures
    for i, end in enumerate(("lo", "typ", "hi")):
        put("sup_td_%s_ms" % end, D.TPS38_TD_MS[i], "ms", "seqdata.TPS38_TD_MS: TPS3808 p.7 td, CT open")
    put("sup_vit_u50_v", D.TPS38_VIT["G09"], "V", "seqdata.TPS38_VIT: TPS3808G09 p.3")
    put("sup_vit_u51_v", D.TPS38_VIT["G18"], "V", "seqdata.TPS38_VIT: TPS3808G18 p.3")
    put("ld_isc_a", D.LD_ISC, "A", "seqdata.LD_ISC: LD39200 p.7, typical only")
    put("ld_fig23_t90_ms", su["fit_fig23"]["t90_us"] / 1e3, "ms", "startup.json fit_fig23: LD39200 Figure 23 p.13, typical only")
    put("u21_tss_typ_ms", su["tps"]["typ"]["tss_hand_ms"], "ms", "startup.json tps: TPS7A49 equation 1 p.12, typical only")
    # ---- assumptions (seqdata.assume and the model's fixed inputs)
    cir = (sim / "powerup_asbuilt.cir").read_text()
    import re
    m = re.search(r"^Vs \S+ 0 PWL\(0 0 (\S+)m (\S+)\)", cir, re.M)
    put("asm_v12_v", float(m.group(2)), "V", "sim/powerup_asbuilt.cir, the 12 V source: one level, not varied")
    put("asm_tr12_ms", D.TR12_MS, "ms", "seqdata.TR12_MS (assumed): " + D.ASSUMED["TR12_MS"])
    put("asm_adapter_uf", D.ADAPTER_C_UF, "uF", "seqdata.ADAPTER_C_UF (assumed): " + D.ASSUMED["ADAPTER_C_UF"])
    put("asm_t_off_ms", pu["t_off_ms"], "ms", "sim/powerup.json t_off_ms: the time the model removes 12 V (at once)")
    put("asm_iadj_na", D.LD_IADJ * 1e9, "nA", "seqdata.LD_IADJ: LD39200 p.6 typical, no maximum (taken as the spread)")
    put("asm_step_us", pu["cases"][next(iter(pu["cases"]))]["params"]["maxstep_us"], "us", "powerup.params maxstep_us")
    put("asm_n_diode_models", len(pu["adc_clamp"]), "models", "sim/powerup.json adc_clamp: assumed weak, typical, strong clamp diodes")
    for k in ("weak", "strong"):
        put("asm_adc_diode_%s_is" % k, pu["adc_clamp"][k]["Is"], "A", "sim/powerup.json adc_clamp (assumed)")
    put("asm_cap_bias_cap_pct", D.CAP_BIAS_RULE["cap"] * 100, "%", "seqdata.CAP_BIAS_RULE (assumed): the largest DC-bias loss of a part with no curve")
    # ---- counts of the corner set
    none = {t: s for t, s in main.items() if t.endswith("_none")}
    put("n_cases_main", len(none), "cases", "sim/powerup.json main, fix none")
    put("n_power_corners", len({re.sub(r"^sup\w*?_", "", t).split("_if")[0] for t in none}), "corners", "sim/powerup.json main tags")
    put("n_cases_sup", sum(1 for t in none if t.startswith("sup")), "cases", "sim/powerup.json main, supervisor ends")
    put("n_cases_iffs", sum(1 for t in none if "_iffs_" in t), "cases", "sim/powerup.json main, IF at full scale")
    put("n_cases_ti", sum(1 for t in none if "_ti_" in t), "cases", "sim/powerup.json main, U39 able to sink")
    for vn in PT.VARIANTS:
        put("n_cases_port_%s" % vn, len(port["sets"][vn]), "cases", "sim/port.json " + vn)
    put("n_cases_opt", len(opt["sets"]["base"]), "cases", "sim/options.json base")
    put("n_cases_extra", sum(len([t for t in pu["sets"][s] if t.endswith("_none")]) for s in pu["sets"] if s != "main"),
        "cases", "sim/powerup.json, the mixed, power-on, wall, lowest-1V8 and sweep sets (fix none)")
    put("n_cases_uncovered", sum(w["cases"] for w in unc["worst"].values()), "cases", "sim/uncovered.json")
    put("run_wall_s", pu["run"]["wall_s"], "s", "sim/powerup.json run: wall time of the last powerup.py run")
    # ---- the order at power-up, and the worst case of each result
    rows = {t: case_row(s) for t, s in none.items()}
    for fix in ("none", "chosen"):
        sub = {t: s for t, s in main.items() if t.endswith("_" + fix)}
        a = [s["t_up90_ms"]["1V8"] - s["t_up90_ms"]["1V0"] for s in sub.values()]
        b = [s["t_up90_ms"]["3V3D"] - s["t_up90_ms"]["1V8"] for s in sub.values() if s["t_up90_ms"]["3V3D"] is not None]
        put("gap_1v0_1v8_min_%s_ms" % fix, min(a), "ms", "sim/powerup.json main, fix %s: 90 %% of 1V8 minus 90 %% of 1V0" % fix)
        put("gap_1v8_3v3d_min_%s_ms" % fix, min(b), "ms", "sim/powerup.json main, fix %s: 90 %% of 3V3D minus 90 %% of 1V8" % fix)
        put("n_off_bad_%s" % fix, sum(1 for s in sub.values() if case_row(s)["order_off"]), "cases",
            "sim/powerup.json main, fix %s: a rail that came up falls out of the reverse order at removal" % fix)
        # the order counted only where it means something: the power-up order over the cases where every rail came up, each
        # removal pair over the cases where both of its rails came up (3V3D never comes up in the never_up cases)
        up_all = {t: s for t, s in sub.items() if all_up(s)}
        put("n_all_up_%s" % fix, len(up_all), "cases", "sim/powerup.json main, fix %s: every FPGA rail reached 90 %%" % fix)
        put("order_up_ok_%s" % fix, sum(1 for s in up_all.values() if not case_row(s)["order_up"]), "cases",
            "sim/powerup.json main, fix %s: 1V0, 1V8, 3V3D in order, over the cases where every rail came up" % fix)
        order = LIM.POWER_OFF_ORDER
        for i, a_ in enumerate(order):
            for b_ in order[i + 1:]:
                both = [s for s in sub.values() if s["t_up90_ms"][a_] is not None and s["t_up90_ms"][b_] is not None]
                put("n_both_up_%s_%s_%s" % (a_.lower(), b_.lower(), fix), len(both), "cases",
                    "sim/powerup.json main, fix %s: %s and %s both came up" % (fix, a_, b_))
                put("n_off_%s_after_%s_%s" % (a_.lower(), b_.lower(), fix),
                    sum(1 for s in both if any(x[:2] == (a_, b_) for x in case_row(s)["order_off"])), "cases",
                    "sim/powerup.json main, fix %s: %s still above 10 %% after %s has fallen to 10 %%, over the cases where both came up"
                    % (fix, a_, b_))
    W = {"ramp_1v8_hi": _worst_tag(rows, lambda t: rows[t]["ramp_ms"]["1V8"]),
         "ramp_1v8_lo": _worst_tag(rows, lambda t: rows[t]["ramp_ms"]["1V8"], min),
         "ramp_3v3d_lo": _worst_tag(rows, lambda t: rows[t]["ramp_ms"]["3V3D"], min),
         "ramp_1v0_hi": _worst_tag(rows, lambda t: rows[t]["ramp_ms"]["1V0"]),
         "gap_up": _worst_tag(none, lambda t: none[t]["t_up90_ms"]["1V8"] - none[t]["t_up90_ms"]["1V0"], min),
         "off_1v8": _worst_tag(rows, lambda t: max([x[2] for x in rows[t]["order_off"] if x[:2] == ("1V8", "1V0")] or [-1])),
         "vcco": _worst_tag(none, lambda t: none[t]["vcco_minus_vccaux_max_v"]),
         "pin_up": _worst_tag(none, lambda t: none[t]["up"]["ainpa"]["over_v"]),
         "pin_down": _worst_tag(none, lambda t: max(none[t]["down"][n]["over_v"] for n in ("ainpa", "clka", "oea"))),
         "adj": _worst_tag(none, lambda t: min(x["down"]["min_v"] for x in none[t]["adj"].values()), min),
         "never_up": next((t for t in none if rows[t]["never_up"]), None)}
    for k, t in W.items():
        put("worst_%s_case" % k, t, "", "sim/powerup.json main, fix none: the case at the worst end")
    # ---- loads of the rails and the power-on currents
    for rail, a in pu["loads_a"].items():
        put("load_%s_ma" % rail.lower(), a * 1e3, "mA", "sim/powerup.json loads_a (analysis/31_power currents, typical)")
    for rail, x in tm["poweron"]["extra_ma"].items():
        put("pon_extra_%s_ma" % rail.lower(), x, "mA", tm["poweron"]["source"])
    # ---- the fix variants (port.py), worst over each variant's cases
    for vn in PT.VARIANTS:
        s = PT.pin_summary(port["sets"], vn)
        for grp in ("analog", "clock", "control"):
            for ph in ("up", "down"):
                put("port_%s_%s_%s_margin_v" % (vn, grp, ph), s[grp][ph]["margin_v"], "V", "sim/port.json %s: inside VDD + 0.3 V" % vn)
                put("port_%s_%s_%s_i_ma" % (vn, grp, ph), s[grp][ph]["i_adc_ma"], "mA", "sim/port.json %s: clamp current into U8" % vn)
        for ph in ("up", "down"):
            put("port_%s_bat_%s_ma" % (vn, ph), s["bat_ma"][ph], "mA", "sim/port.json %s: BAT54C current" % vn)
        o = PT.order_summary(port["sets"], vn)
        for k, key in (("en_start", "3V3A_start_minus_3V0_vil_ms"), ("u50_start", "1V8_start_minus_3V0_vil_ms")):
            put("port_%s_%s_lo_ms" % (vn, k), o[key][0], "ms", "sim/port.json %s: %s" % (vn, key))
            put("port_%s_%s_hi_ms" % (vn, k), o[key][1], "ms", "sim/port.json %s: %s" % (vn, key))
    # the diode drop left at removal with the clamps, over the clamp-model sweeps (the model's uncertainty)
    for sname in ("sweep_bat_weak", "sweep_bat_strong", "sweep_clamp_weak", "sweep_clamp_strong"):
        sub = [s for t, s in pu["sets"].get(sname, {}).items() if t.endswith("_chosen")]
        for grp, pins in (("analog", ANALOG), ("clock", ("clka", "clkb", "mux"))):
            put("left_%s_%s_down_v" % (sname[6:], grp), max(s["down"][n]["over_v"] for s in sub for n in pins), "V",
                "sim/powerup.json %s, fix chosen: over VDD + 0.3 V at removal" % sname)
    # ---- the CLK steady state (port.py), by supply band
    for fx in ("before", "f3a", "f3a_bat"):
        band = PT.steady_by_band(port["steady"], fx)
        for bd in ("nom", "2pct", "5pct"):
            put("clk_%s_%s_margin_v" % (fx, bd), band[bd]["margin_v"], "V", "sim/port.json steady %s %s: CLK high inside VDD + 0.3 V" % (fx, bd))
        put("clk_%s_hi_min_v" % fx, band["5pct"]["hi_v_min"], "V", "sim/port.json steady %s, supplies +-5 %%" % fx)
        put("clk_%s_hi_max_v" % fx, band["5pct"]["hi_v_max"], "V", "sim/port.json steady %s, supplies +-5 %%" % fx)
        put("clk_%s_pw_min_ns" % fx, band["5pct"]["pw_min_ns"], "ns", "sim/port.json steady %s, supplies +-5 %%" % fx)
    f3a = pu["f3a"]
    put("f3a_r15_ohm", f3a["r15"], "ohm", "sim/powerup.json f3a (port.PARTS R15)")
    put("f3a_rsh_ohm", f3a["rsh"], "ohm", "sim/powerup.json f3a (port.PARTS R309)")
    put("clk_u6_ma", PT.u6_load_ma(3.3, f3a["r15"], f3a["rsh"]), "mA", "port.u6_load_ma at 3.3 V")
    put("clk_hand_v", 3.3 * f3a["rsh"] / (f3a["rsh"] + f3a["r15"] + P.RO_U6), "V", "divider by hand: 3.3 V x RSH / (RSH + R15 + RO of U6)")
    # ---- the start-up anchor (startup.py) and the hand values of each bypass network (options.py)
    put("fig24_model_ms", su["fig24"]["t90_ms"], "ms", "startup.json fig24: the model of Figure 24 to 90 %")
    put("fig24_figure_ms", su["fig24"]["t90_figure_ms"], "ms", "startup.json fig24: read from LD39200 Figure 24 p.13")
    put("fig24_hand_ms", su["fig24"]["t90_hand_ms"], "ms", "startup.json fig24: tau ln(...) by hand")
    put("fig24_rms_mv", su["fig24"]["rms_vs_figure_v"] * 1e3, "mV", "startup.json fig24: rms difference over the curve")
    put("fig23_model_ms", su["fig23"]["t90_ms"], "ms", "startup.json fig23: the model of Figure 23 to 90 %")
    put("opt_c_nf", opt["c_option_nf"], "nF", "sim/options.json c_option_nf")
    H = opt["hand"]
    for vn in ("base", "c97"):
        for reg in ("U22", "U23", "U24"):
            h = H[vn][reg]
            for c in ("fast", "typ", "slow"):
                src = "sim/options.json hand %s %s" % (vn, reg) + ("" if c == "typ" else " (%s)" % CASE_SET)
                put("hand_%s_%s_t90_%s_ms" % (vn, reg.lower(), c), h["t90_ms"][c], "ms", src)
                put("hand_%s_%s_c_%s_nf" % (vn, reg.lower(), c), h["c_nf"][c], "nF", src)
            for c in ("fast", "typ", "slow"):
                put("hand_%s_%s_tau_%s_ms" % (vn, reg.lower(), c), h["tau_ms"][c], "ms",
                    "sim/options.json hand %s %s" % (vn, reg) + ("" if c == "typ" else " (%s)" % CASE_SET))
            put("hand_%s_%s_rtop_ohm" % (vn, reg.lower()), h["r_top_ohm"], "ohm", "sim/options.json hand %s %s" % (vn, reg))
    # the same hand values of U23 on the local typical board, the case the survey row rail_1v8 is judged on (2026-12-13 audit
    # A6: the comparison of the row with the option on one board)
    for vn in ("base", "c97"):
        h = opt["hand_by_case"]["local_typ"][vn]["U23"]
        for c in ("fast", "slow"):
            put("hand_%s_u23_t90_%s_local_typ_ms" % (vn, c), h["t90_ms"][c], "ms",
                "sim/options.json hand_by_case local_typ %s U23 (case set local_typ: the dividers at their local typical "
                "temperature, inside their rating)" % vn)
    import math
    for vn in ("base", "c97"):
        h = H[vn]["U23"]
        put("noise_corner_%s_hz" % vn, 1 / (2 * math.pi * h["r_top_ohm"] * h["c_nf"]["typ"] * 1e-9), "Hz",
            "1 / (2 pi R45 C97) at the typical capacitance, sim/options.json hand %s" % vn)
    inp = json.loads((sim / "startup_inputs.json").read_text())
    cc = inp["ldo_adj"]["U23"]["corners"]["fast"]
    put("c97_min_for_lo_nf", LIM.RAIL_RAMP_MS["1V8"][0] * 1e-3 / (cc["r1"] * math.log((cc["vf"] - cc["vref"]) / (cc["vf"] - 0.9 * 1.8))) * 1e9,
        "nF", "the C97 at which the 1V8 rise to 90 % takes the 0.2 ms minimum at the fast corner: 0.2 ms / (R45 ln((Vf - VADJ) / (Vf - 1.62 V)))")
    for vn in opt["sets"]:
        put("opt_%s_t90_1v8_hi_ms" % vn, max(s["t_up90_ms"]["1V8"] for s in opt["sets"][vn].values()), "ms",
            "sim/options.json %s (%s)" % (vn, CASE_SET))
    # ---- the items of uncovered.py: by hand, and on the tree model (sim/uncovered.json)
    h = U.hand()
    put("usb_vth_lo_v", h["usb"]["vth_v"][0], "V", "uncovered.hand usb: " + h["usb"]["basis"])
    put("usb_vth_hi_v", h["usb"]["vth_v"][2], "V", "uncovered.hand usb")
    put("usb_rth_kohm", h["usb"]["rth_ohm"] / 1e3, "kohm", "uncovered.hand usb")
    put("usb_i_ma", h["usb"]["i_into_3v3d_max_ma"], "mA", "uncovered.hand usb: the most that could reach 3V3D")
    put("usb_load_lo_ma", h["usb"]["load_below_which_3v3d_passes_2v625_ma"][0], "mA", "uncovered.hand usb")
    put("usb_load_hi_ma", h["usb"]["load_below_which_3v3d_passes_2v625_ma"][2], "mA", "uncovered.hand usb")
    b = h["brownout"]
    for k in ("u50_vit_min_v", "vdrint_v", "u51_vit_min_v", "vdri_v", "tau_ms", "v_residual_v", "ramp_shorter_pct", "ramp_1v8_lo_after_ms"):
        put("bo_" + k, b[k], k.rsplit("_", 1)[-1], "uncovered.hand brownout")
    put("flash_ready_ms", h["flash"]["ready_after_3v3d_start_ms"], "ms", "uncovered.hand flash")
    put("flash_margin_ms", h["flash"]["margin_ms"], "ms", "uncovered.hand flash: against the 10 ms power-on reset")
    put("pa_en_v", h["pa_en"]["v_max"], "V", "uncovered.hand pa_en: 330 uA x R300")
    put("inrush_mj", h["inrush"]["int_q_dv_j"] * 1e3, "mJ", "uncovered.hand inrush: integral of Q dV to 12.6 V")
    for lab, a in h["inrush"]["i_peak_bound_a"].items():
        put("inrush_%s_a" % lab.replace(" uH", "uh").replace(".", "p"), a, "A", "uncovered.hand inrush: lossless bound at " + lab)
    put("inrush_con2_a", h["inrush"]["con2_a"], "A", "uncovered.hand inrush: CON2 continuous rating")
    for k in ("i_avg_a", "t_slew_us", "dip_bound_v", "c3v8_min_uf"):
        put("dip_" + k, h["dip3v8"][k], k.rsplit("_", 1)[-1], "uncovered.hand dip3v8")
    bt = h["bat54"]
    put("bat_fdm_mhz", bt["f_dm_mhz"], "MHz", "uncovered.hand bat54: the input pole without the diode")
    put("bat_fdm_with_mhz", bt["f_dm_with_mhz"], "MHz", "uncovered.hand bat54: with the diode")
    lk = {str(k): v for k, v in bt["leak_offset_mv"].items()}
    put("bat_leak85_mv", lk["85"], "mV", "uncovered.hand bat54: Fig. 2 typical")
    put("bat_leak125_mv", lk["125"], "mV", "uncovered.hand bat54: Fig. 2 typical")
    put("bat_clk_rc_ns", bt["clk_rc_ns"], "ns", "uncovered.hand bat54: the CLK edge with the divider and the diode")
    W = unc["worst"]
    put("ovdd_dn_max_v", max(w["ovdd_minus_vdd_down_max_v"] for w in W.values()), "V", "sim/uncovered.json worst")
    put("ovdd_dn_ms", max(w["ovdd_above_vdd_05_down_ms"] for w in W.values()), "ms", "sim/uncovered.json worst: above 0.5 V")
    put("vdd_up_max_v", max(w["vdd_minus_ovdd_up_max_v"] for w in W.values()), "V", "sim/uncovered.json worst")
    put("ovdd_steady_v", min(w["ovdd_minus_vdd_steady_v"] for w in W.values()), "V", "sim/uncovered.json worst")
    put("u39_back_v", 0.3 - max(w["v3v0_minus_v3v8_max_v"] for w in W.values()), "V", "sim/uncovered.json: 3V0 inside 3V8 + 0.3 V")
    put("tm_wall_uvlo_min_ms", tm["wall_off"]["t_uvlo_min_ms"], "ms", "timing.wall_off")
    # ---- the model of each part, as the deck's Method 3 states it (powerup_sim.py, seqdata.py)
    put("lmr_tss_lo_ms", D.LMR_TSS_MS[0], "ms", "seqdata.LMR_TSS_MS: LMR51420 p.5 soft start, minimum")
    put("lmr_tss_hi_ms", D.LMR_TSS_MS[2], "ms", "seqdata.LMR_TSS_MS: LMR51420 p.5 soft start, maximum")
    put("lmr_uvlo_lo_v", P.UVLO_RISE[0], "V", "powerup_sim.UVLO_RISE: LMR51420 p.5, the corners' rising input level")
    put("lmr_uvlo_hi_v", P.UVLO_RISE[1], "V", "powerup_sim.UVLO_RISE: LMR51420 p.5, the corners' rising input level")
    # the LD39200 start-up the tree uses: powerup.LD_T90_MS, Figure 23's typical, the same at every corner (the sheet publishes
    # no spread; the 1-RX corners powerup_sim.T90_LD_MS stay in that shared copy for the retired 1-RX record and are not used)
    ld = {c["params"]["ld_t90"] for c in pu["cases"].values()}
    assert len(ld) == 1, ld
    put("ld_t90_tree_ms", ld.pop(), "ms", "sim/powerup.json cases params ld_t90: powerup.LD_T90_MS, LD39200 Figure 23 p.13 typical, "
        "at every corner; no spread published")
    put("ld_en_lo_v", P.EN_VIL, "V", "powerup_sim.EN_VIL: LD39200 p.7 enable low maximum")
    put("ld_en_hi_v", P.EN_VIH, "V", "powerup_sim.EN_VIH: LD39200 p.7 enable high minimum")
    put("lp_ton_lo_us", P.TON_US[0], "us", "powerup_sim.TON_US: LP5907 turn-on corners")
    put("lp_ton_hi_us", P.TON_US[1], "us", "powerup_sim.TON_US")
    put("tps_ss_per_nf_ms", D.TPS_TSS_PER_NF_MS, "ms/nF", "seqdata.TPS_TSS_PER_NF_MS: TPS7A49 equation 1, typical")
    put("sup_vit_tol_pct", D.TPS38_VIT_TOL * 100, "%", "seqdata.TPS38_VIT_TOL: TPS3808 p.6")
    put("sup_hys_max_pct", D.TPS38_HYS[2] * 100, "%", "seqdata.TPS38_HYS: TPS3808 p.6, maximum")
    put("ro_u6_ohm", P.RO_U6, "ohm", "powerup_sim.RO_U6: a typical CMOS output (assumed)")
    # ---- the corner set, counted from the stored tags
    put("n_sup_ends", len({t.split("_")[0] for t in none if t.startswith("sup")}), "ends", "sim/powerup.json main tags")
    put("n_cases_if0", sum(1 for t in none if "_if0_" in t), "cases", "sim/powerup.json main, IF off")
    put("n_port_iffs", sum(1 for t in port["sets"]["none"] if "_iffs_" in t), "cases", "sim/port.json none, IF at full scale")
    put("n_port_if0", sum(1 for t in port["sets"]["none"] if "_if0_" in t), "cases", "sim/port.json none, IF off")
    put("n_port_sup", sum(1 for t in port["sets"]["en"] if t.startswith("sup")), "cases", "sim/port.json en, supervisor ends")
    # ---- margins, each the difference of two facts above (the sign: positive inside the limit)
    put("margin_ramp_1v8_none_ms", LIM.RAIL_RAMP_MS["1V8"][1] - max(r["ramp_ms"]["1V8"] for r in rows.values()), "ms",
        "50 ms minus the longest 1V8 ramp, as built (%s; survey row rail_1v8 is judged on the local typical board)" % CASE_SET)
    put("margin_ramp_1v8_c97_ms", LIM.RAIL_RAMP_MS["1V8"][1] - max(case_row(s)["ramp_ms"]["1V8"] for s in opt["sets"]["c97"].values()),
        "ms", "the limit minus the longest 1V8 ramp with C97 at the option value (%s)" % CASE_SET)
    put("margin_ramp_3v3d_none_ms", min(r["ramp_ms"]["3V3D"] for r in rows.values() if r["ramp_ms"]["3V3D"] is not None)
        - LIM.RAIL_RAMP_MS["3V3D"][0], "ms", "the shortest 3V3D ramp minus the 0.2 ms minimum, as built")
    put("margin_vcco_v", LIM.VCCO_MINUS_VCCAUX_V - max(s["vcco_minus_vccaux_max_v"] for s in none.values()), "V", "2.625 V minus the peak, as built")
    put("margin_adj_v", min(min(x["down"]["min_v"] for x in s["adj"].values()) for s in none.values()) - D.LD_VADJ_ABS[0], "V",
        "the lowest ADJ minus the -0.3 V absolute minimum, as built")
    m = tm["u51_margin"]["cases"]["local_typ"]       # the headline's case (the rated-temperature board; 2026-12-13 audit A2)
    put("u51_iadj_shift_mv", m["margin_no_iadj_mv"] - m["margin_mv"], "mV",
        "the U51 margin with the ADJ current zero minus with it (100 nA lowering 1V8, the headline), on the local typical "
        "board: the uncertainty of the headline, which already takes the 100 nA")


def _port_rows_const(name: str):
    """A constant of port_rows.py, read from its source line (importing it runs the netlist export)."""
    import re
    m = re.search(r"^.*\b%s\b[^=\n]*=\s*([^#\n]+)" % name, (HERE / "port_rows.py").read_text(), re.M)
    lhs = m.group(0).split("=")[0].replace(" ", "").split(",")
    rhs = [float(x) for x in m.group(1).split(",")]
    return dict(zip(lhs, rhs))[name]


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
