"""ana-02 step 4: the runs of powerup.py judged against the limits of limits.py, worst case over the corner set.

Reads sim/powerup.json (written by powerup.py) and states, for the board as built ("none") and with the fixes of
step 6 ("chosen", evaluated and not applied):
  rail order       1V0, 1V8, 3V3D reaching 90 % in the order of DS181 p.8 (power-off in reverse, at 10 %)
  ramp time        each of the three FPGA rails, from 1 % to 90 % of its set voltage, against DS181 Table 7 (0.2 to 50 ms)
  supervisor       release time of U50 (1V0 above its threshold to U23 enabled) and of U51 (1V8 to U25 enabled), the
                   delay the part adds; the datasheet delay range is in powerup.params (tps td_ms)
  VCCO - VCCAUX    time above 2.625 V per power cycle, against TVCCO2VCCAUX (the strictest listed figure, 125 C)
  LTC2292 pins     peak voltage over VDD + 0.3 V, the time over it, and the clamp current: against 100 mA on the
                   analog inputs (Note 3, p.5); the logic pins (CLK, MUX, OE, SHDN) have no stated clamp current
                   (limits.LOGIC_CLAMP_STATUS = open), so their current is reported and not judged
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


def case_row(s: dict) -> dict:
    r = {"order_up": LIM.order_violations({k: s["t_up90_ms"][k] for k in RAILS}),
         "order_off": order_off_violations({k: s["t_fall10_ms"][k] for k in RAILS}),
         "ramp_ms": {k: ramp_ms(s, k) for k in RAILS},
         "t_u50_ms": s["t_u23_en_ms"] - s["t_1v0_vit_ms"], "t_u51_ms": s["t_u25_en_ms"] - s["t_1v8_vit_ms"],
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
        v = [r[key] for r in rows.values()]
        w[key] = {"min": min(v), "max": max(v)}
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
            lo = min(s["t_up90_ms"][k] for t, s in d["sets"]["main"].items() if t.endswith("_" + fix))
            hi = max(s["t_up90_ms"][k] for t, s in d["sets"]["main"].items() if t.endswith("_" + fix))
            out.append("90 %% of %s at %.1f to %.1f ms" % (k, lo, hi))
        for k, e in w["ramp_ms"].items():
            out.append("ramp %-5s %7.2f to %7.2f ms  window %.1f to %.0f  %s" % (
                k, e["min"], e["max"], *LIM.RAIL_RAMP_MS[k], "ok" if e["ok"] else "OUT OF WINDOW"))
        if fix == "none":
            for t, r in sorted(rows.items()):
                if "_if0_nosink_" in t:
                    out.append("  %-40s ramp 1V0 %6.2f 1V8 %6.2f 3V3D %6.2f ms" % (
                        t, r["ramp_ms"]["1V0"], r["ramp_ms"]["1V8"], r["ramp_ms"]["3V3D"]))
        out.append("U50 release %.1f to %.1f ms, U51 release %.1f to %.1f ms" % (
            w["t_u50_ms"]["min"], w["t_u50_ms"]["max"], w["t_u51_ms"]["min"], w["t_u51_ms"]["max"]))
        e = w["vcco_vccaux_above_ms"]
        out.append("VCCO-VCCAUX above %.3f V: max %s ms against %.0f ms (max difference %.3f V)" % (
            LIM.VCCO_MINUS_VCCAUX_V, e["max"], e["limit_ms"], w["vcco_minus_vccaux_max_v"]))
        for n, p in w["pins"].items():
            out.append("%-6s %-7s up: over %+.3f V %8.1f us %9.3g mA | down: over %+.3f V %8.1f us %9.3g mA | clamp limit %s -> %s" % (
                n, p["kind"], p["up"]["over_v"], p["up"]["t_over_us"], p["up"]["i_ma"], p["down"]["over_v"],
                p["down"]["t_over_us"], p["down"]["i_ma"],
                "open" if p["i_limit_ma"] is None else "%g mA" % p["i_limit_ma"],
                "not judged" if p["i_ok"] is None else ("ok" if p["i_ok"] else "OVER")))
    return "\n".join(out)


if __name__ == "__main__":
    print(report(load()))
