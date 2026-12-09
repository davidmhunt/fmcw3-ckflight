"""ana-02 step 6: the 1-RX sequencing fixes sized for the 2-RX (LTC2292), simulated in the corner set, margins with and
without each. Evaluated and not applied: nothing under kicad/ changes; each fix is a row of the first change list
(ana-09), written to port_rows.csv with its evidence.

  F3a  the CLK divider: R15 68 ohm and a 680 ohm shunt from /ADC_CLK to GND at the pins (1-RX R15, R997)
  F4e  BAT54C clamps to 3V0 on every LTC2292 pin the FPGA or the IF amplifier can drive while 3V0 is down (1-RX D8, D9)
  EN   U24 EN and U23 EN fed from 3V0, each through a 10k (1-RX R993, R996): 3V3A, 1V8 and, through U23 PG and U51, 3V3D
       start only after 3V0 passes the LD39200 EN threshold

Method: the whole-tree LTspice transient of powerup.py (the board as built, the LTC2292 on U8, LP5907-3.0 on U39), over
the corner set of step 4: eight power corners with the IF amplifier off, four of them (the bucks at their ends with each
LDO corner) with it at full scale, each with U39 one-way (nosink) and with the TI model, 24 cases per variant, and for
the fixes that change the enable chain the supervisor ends (TPS3808 12 and 28 ms).
Variants: none (as built), each fix alone, each pair, all three. The margin of a fix is the pin margin of the variant
with it against the same variant without it ("with and without"). The CLK steady state is a second set: 40 MHz at the
supply tolerance (+-2 % datasheet band, +-5 % bound) and the resistors at tolerance and TCR over the part's local
temperature (analysis/31_power/local_temperature.csv).

Commands, from the repo root
    ./run --sim sh -c "xvfb-run -a python3 -u analysis/32_sequencing/port.py"        the runs -> sim/port.json
    ./run --native python3 analysis/32_sequencing/port.py --print                     the tables (no simulator)
    ./run --native python3 analysis/32_sequencing/port.py --rows                      write port_rows.csv
"""
from __future__ import annotations

import csv
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import powerup as PU  # noqa: E402
import powerup_sim as P  # noqa: E402
import startup as S  # noqa: E402
import verdicts as V  # noqa: E402

OUT = HERE / "sim" / "port.json"
ROWS = HERE / "port_rows.csv"
VARIANTS = ("none", "f3a", "f4e", "en", "en_f4e", "en_f3a", "chosen", "all")
SUP_VARIANTS = ("en", "all")                 # the fixes that move the enable chain get the supervisor ends too
TWO = ("u17f_u18f_ldof", "u17s_u18s_ldos")
IFFS_CORNERS = ("u17f_u18f_ldof", "u17f_u18f_ldos", "u17s_u18s_ldof", "u17s_u18s_ldos")
WITH_WITHOUT = {                              # fix -> (variant with it, the same without it)
    "F3a": ("all", "en_f4e"), "F4e": ("all", "en_f3a"), "EN": ("all", "chosen"),
}
ALONE = {"F3a": "f3a", "F4e": "f4e", "EN": "en"}
PIN_GROUPS = {"analog": ("ainpa", "ainna", "ainpb", "ainnb"), "clock": ("clka", "clkb", "mux"),
              "control": ("oea", "oeb", "shdna", "shdnb")}

# the parts of each fix for the 2-RX: refdes is the next free one on kicad/ (R309 onwards, D8 onwards), checked
# against the netlist by tests/test_sequencing.py; part numbers are the 1-RX parts, JLC stock from
# parts/out/availability/2026-12-08/lines.csv (the 1-RX lines, the same part numbers)
PARTS = {
    "R15": dict(change="value 33 -> 68 ohm", mpn="0402WGF680JTCE", lcsc="C25131", jlc="Extended", stock=136450),
    "R309": dict(change="new, 680 ohm 0402 from /ADC_CLK to GND at U8 pins 8, 9 (1-RX R997)", mpn="0402WGF6800TCE",
                 lcsc="C25130", jlc="Preferred", stock=414923),
    "R310": dict(change="new, 10k 0402 from /fpga/adc/3V0 to U24 EN (pin 6, split from /3V8; 1-RX R993)",
                 mpn="0402WGF1002TCE", lcsc="C25744", jlc="Basic", stock=25317810),
    "R308": dict(change="pin 1 moved from /3V8 to /fpga/adc/3V0 (the U23 EN pull-up, 1-RX R996); value stays 10k",
                 mpn="0402WGF1002TCE", lcsc="C25744", jlc="Basic", stock=25317810),
    "D8-D12": dict(change="five new BAT54C, cathodes (pin 3) on /fpga/adc/3V0 at the U8 AVDD decoupling",
                   mpn="BAT54C,215", lcsc="C37704", jlc="Preferred", stock=499490),
}
D_ANODES = {"D8": ("U8.1 AINA+", "U8.2 AINA-"), "D9": ("U8.16 AINB+", "U8.15 AINB-"),
            "D10": ("U8.8, U8.9 CLKA, CLKB (/ADC_CLK)", "U8.58 OEA (/fpga/ADC_OE1)"),
            "D11": ("U8.23 OEB (/fpga/ADC_OE2)", "U8.59 SHDNA (/fpga/ADC_SHDN1)"),
            "D12": ("U8.22 SHDNB (/fpga/ADC_SHDN2)", "spare half, no-connect")}
R_TCR, R_TOL_F = S.R_TCR, S.R_TOL["F"]


def r_span(ohm: float, t_ref: str):
    """(min, nominal, max) of a 1 % 0402 resistor over the local temperature of `t_ref` (TCR from 25 C, as startup.res_record)."""
    t_lo, t_hi = S.part_temps(t_ref)
    dt = max(abs(t_lo - 25.0), abs(t_hi - 25.0))
    return ohm * (1 - R_TOL_F) * (1 - R_TCR * dt), ohm, ohm * (1 + R_TOL_F) * (1 + R_TCR * dt)


# ---- runs ---------------------------------------------------------------------------------------------------------
def jobs_main(amp_fs: float, only=None):
    cd = dict(PU.corners())
    J = []
    for vn in only or VARIANTS:
        for nm, kw in PU.corners():
            for ifn, amp in (("if0", 0.0), ("iffs", amp_fs)):
                # the full-scale IF drive needs a 0.4 us step (slow runs): the two bucks at their ends with each LDO
                # corner, 4 corners x 2 U39 models. In step 4's 32 full-scale cases the pin result depends on the LDO
                # corner and the U39 model only (the buck corners give the same pin figures to 3 mV).
                if ifn == "iffs" and nm not in IFFS_CORNERS:
                    continue
                for mode in ("nosink", "ti"):
                    J.append((vn, "%s_%s_%s_%s" % (nm, ifn, mode, vn),
                              PU.params(**kw, if_amp=amp, maxstep_us=0.4 if amp else 5.0, u39=mode, fix=vn,
                                        timeout_s=600 if amp else 300)))      # a finished run takes 1 to 40 s; a stalled one is rerun
    supd = {"supE": (P.TPS_TD_MS[0], P.TPS_VIT[0], P.TPS_HYS[0]), "supL": (P.TPS_TD_MS[2], P.TPS_VIT[2], P.TPS_HYS[2])}
    for vn in (only or VARIANTS):
        if vn not in SUP_VARIANTS:
            continue
        for sn, (td_, vit_, hys_) in supd.items():
            for nm in TWO:
                for mode in ("nosink", "ti"):
                    kw_ = dict(cd[nm], tps=dict(vit=vit_, hys=hys_, td_ms=td_),
                               tps2=dict(vit=1.67 * vit_ / P.TPS_VIT[1], hys=hys_, td_ms=td_))
                    J.append((vn, "%s_%s_if0_%s_%s" % (sn, nm, mode, vn),
                              PU.params(**kw_, if_amp=0.0, maxstep_us=5.0, u39=mode, fix=vn, timeout_s=300)))
    return J


def steady_jobs(v: dict):
    """CLK at 40 MHz: the supply pairs of step 1 x the resistor corners of R15 and the shunt, before and with F3a, and
    with F4e added (the clamp on the CLK node)."""
    r15 = r_span(v["R15"], "R15")                 # the existing 33 ohm part: its own span
    n15 = r_span(68.0, "R15")
    nsh = r_span(680.0, "R15")                    # the shunt sits 1 mm from R15: the same local temperature
    out = {}
    # resistor corners: "hi" = the highest CLK level (series low, shunt high), "lo" = the lowest (series high, shunt low)
    out["before"] = {"nom": dict(r15=r15[1], rsh=0.0), "hi": dict(r15=r15[0], rsh=0.0), "lo": dict(r15=r15[2], rsh=0.0)}
    for fx in ("f3a", "f3a_bat"):
        out[fx] = {"nom": dict(r15=n15[1], rsh=nsh[1]), "hi": dict(r15=n15[0], rsh=nsh[2]), "lo": dict(r15=n15[2], rsh=nsh[0])}
    out["bat"] = {"nom": dict(r15=r15[1], rsh=0.0), "hi": dict(r15=r15[0], rsh=0.0), "lo": dict(r15=r15[2], rsh=0.0)}
    return out


def run_steady(v: dict, jobs: int):
    sup = {pn: (3.3 * (1 + a), 3.0 * (1 + b_)) for pn, a, b_ in PU.TOL_PAIRS}
    spans = steady_jobs(v)
    J = []
    for fx, rc in spans.items():
        for rn, rr in rc.items():
            key = "%s_%s" % (fx, rn)
            PU.CLK_FIXES[key] = dict(r15=rr["r15"], rsh=rr["rsh"], bat=PU.CLK_FIXES[fx]["bat"])
            for pn in sup:
                J.append((fx, rn, key, pn))

    def one(j):
        fx, rn, key, pn = j
        v3d, v3v0 = sup[pn]
        raw, _ = P.run(PU.clk_netlist(v3d, v3v0, key, v), "a02port_clk_%s_%s" % (key, pn), timeout=240)
        r = PU.clk_measure(raw, v3v0, PU.CLK_FIXES[key]["bat"])
        r.update(fix=fx, rcorner=rn, supply=pn, v3v3d=v3d, v3v0=v3v0, r15=PU.CLK_FIXES[key]["r15"],
                 rsh=PU.CLK_FIXES[key]["rsh"])
        return r

    with ThreadPoolExecutor(max_workers=jobs) as ex:
        return list(ex.map(one, J))


def run_all(jobs: int = 10, only=None) -> int:
    P.setup_wine()
    P.WORK.mkdir(parents=True, exist_ok=True)
    nl, inp, vcm_c, v = PU.build_inputs()
    loads, ia, fit = PU.load_table(nl), PU.avdd_ma(), P.fit_ld39200()
    amp_fs = PU.amp_fs_v(v)
    J = jobs_main(amp_fs, only)

    cache = HERE.parents[1] / "runs" / "ana-02" / "port_cache"          # untracked: lets an interrupted run resume
    cache.mkdir(parents=True, exist_ok=True)

    def one(job):
        vn, tag, p = job
        cf = cache / (tag + ".json")
        if cf.exists():
            return vn, tag, json.loads(cf.read_text())
        c = PU.case_result("a02_port_%s" % tag, p, loads, fit, inp, ia, v, vcm_c)
        s = PU.summary(c)
        cf.write_text(json.dumps(s, separators=(",", ":"), default=float))
        w = lambda ph: max(s[ph][n]["over_v"] for n in c["pins"])
        print("%-7s %-44s over V up %+.3f down %+.3f | 3V3A t90 %s 3V0 t90 %s" % (
            vn, tag, w("up"), w("down"), s["t_up90_ms"]["3V3A"], s["t_up90_ms"]["3V0"]), flush=True)
        return vn, tag, s

    with ThreadPoolExecutor(max_workers=jobs) as ex:
        done = list(ex.map(one, J))
    old = json.loads(OUT.read_text()) if (only and OUT.exists()) else {}
    sets = old.get("sets", {})
    for vn, tag, s in done:
        sets.setdefault(vn, {})[tag] = s
    steady = old.get("steady") if only else None
    if steady is None:
        steady = run_steady(v, jobs)
    res = {"source": "analysis/32_sequencing/port.py", "variants": list(VARIANTS), "sets": sets, "steady": steady,
           "t_off_ms": PU.T_OFF_MS, "if_amp_fs_v": amp_fs, "r_spans_ohm": {
               "R15_33": r_span(v["R15"], "R15"), "R15_68": r_span(68.0, "R15"), "R309_680": r_span(680.0, "R15")}}
    res["checks"] = checks(res)
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(res, separators=(",", ":"), default=float))
    bad = [c for c in res["checks"] if not c["ok"]]
    for c in bad:
        print("CHECK FAIL", c["what"])
    print("checks: %d pass, %d fail" % (len(res["checks"]) - len(bad), len(bad)))
    print("wrote", OUT, "(%d LTspice runs)" % P._RUN["n"])
    return 1 if bad else 0


def checks(res: dict) -> list:
    out = []
    for vn, sets in res["sets"].items():
        for tag, s in sets.items():
            out.append({"what": "%s %s: 3V0 settles, 3V3D up before the removal, no simulator warning" % (vn, tag),
                        "ok": bool(abs(s["v_settled"]["3V0"] - 3.0) < 0.06 and s["t_up90_ms"]["3V3D"] is not None
                                   and s["t_up90_ms"]["3V3D"] < PU.T_OFF_MS and not s["log_warn"])})
    for r in res["steady"]:
        out.append({"what": "CLK %s %s %s: pulse widths add to the period" % (r["fix"], r["rcorner"], r["supply"]),
                    "ok": bool(abs(r["pw_high_ns"] + r["pw_low_ns"] - 25.0) < 0.1)})
    return out


# ---- verdicts -----------------------------------------------------------------------------------------------------
def main_cases(sets: dict, vn: str, sup: bool = False) -> dict:
    """The cases of variant vn: the corner set (power corners x IF drive x U39 model, 24 cases), or with sup=True the
    supervisor-end cases (supE / supL, the fixes that move the enable chain only)."""
    return {t: s for t, s in sets[vn].items() if t.startswith("sup") == sup}


def pin_summary(sets: dict, vn: str) -> dict:
    """Worst over the cases of variant vn, per pin group and phase: over_v (positive is over VDD + 0.3 V), time over,
    LTC2292 clamp current, BAT54C peak current."""
    cases = main_cases(sets, vn)
    out = {}
    for g, pins in PIN_GROUPS.items():
        e = {}
        for ph in ("up", "down"):
            e[ph] = {"over_v": max(s[ph][n]["over_v"] for s in cases.values() for n in pins),
                     "t_over_us": max(s[ph][n]["t_over_us"] for s in cases.values() for n in pins),
                     "i_adc_ma": max(s[ph][n]["i_adc_ma"] for s in cases.values() for n in pins),
                     "under_v": min(s[ph][n]["under_v"] for s in cases.values() for n in pins)}
            e[ph]["margin_v"] = -e[ph]["over_v"]
        out[g] = e
    out["bat_ma"] = {ph: max([max(s[ph]["bat_ma"].values()) for s in cases.values() if s[ph]["bat_ma"]] or [0.0])
                     for ph in ("up", "down")}
    return out


def order_summary(sets: dict, vn: str, sup: bool = False) -> dict:
    cases = main_cases(sets, vn, sup)
    o = {"cases": len(cases), "order_up_bad": sorted(t for t, s in cases.items() if V.LIM.order_violations(
        {k: s["t_up90_ms"][k] for k in V.RAILS}))}
    for k in ("3V0", "3V3A", "1V8", "3V3D"):
        t = [s["t_up90_ms"][k] for s in cases.values()]
        o["t90_" + k] = (min(t), max(t))
    # 3V3A starts (10 %) against 3V0 at 90 %: positive = 3V3A starts after 3V0 is up
    d = [s["t_start_ms"]["3V3A"] - s["t_up90_ms"]["3V0"] for s in cases.values()]
    o["3V3A_start_minus_3V0_up90_ms"] = (min(d), max(d))
    d = [s["t_start_ms"]["1V8"] - s["t_up90_ms"]["3V0"] for s in cases.values()]
    o["1V8_start_minus_3V0_up90_ms"] = (min(d), max(d))
    d = [s["t_start_ms"]["3V3D"] - s["t_up90_ms"]["3V0"] for s in cases.values()]
    o["3V3D_start_minus_3V0_up90_ms"] = (min(d), max(d))
    # start (10 % of the rail) against the moment 3V0 reaches the EN low level of the LD39200 (0.5 V, the earliest the sheet
    # allows a start) and the high level (1.2 V, a start is certain)
    for k in ("3V3A", "1V8", "3V3D"):
        for lab, key in (("vil", "t_3v0_vil_ms"), ("vih", "t_3v0_en_ms")):
            d_ = [s["t_start_ms"][k] - s[key] for s in cases.values() if s.get(key) is not None]
            o["%s_start_minus_3V0_%s_ms" % (k, lab)] = (min(d_), max(d_)) if d_ else None
    for k in V.RAILS:
        r = [V.ramp_ms(s, k) for s in cases.values()]
        o["ramp_" + k] = (min(r), max(r))
    o["t_u50_ms"] = (min(s["t_u23_en_ms"] - s["t_1v0_vit_ms"] for s in cases.values()),
                     max(s["t_u23_en_ms"] - s["t_1v0_vit_ms"] for s in cases.values()))
    o["vcco_minus_vccaux_max_v"] = max(s["vcco_minus_vccaux_max_v"] for s in cases.values())
    o["vcco_vccaux_above_ms"] = max(s["t_vcco_vccaux_above_ms"] for s in cases.values())
    o["off_bad"] = len([1 for s in cases.values() if V.order_off_violations(s["t_fall10_ms"])])
    return o


def steady_summary(steady: list, fx: str, pairs=("nom", "hi2", "lo2", "hi5", "lo5")) -> dict:
    rows = [r for r in steady if r["fix"] == fx and r["supply"] in pairs]
    return {"over_v_max": max(r["over_v"] for r in rows), "pw_min_ns": min(r["pw_min_ns"] for r in rows),
            "hi_v_min": min(r["hi_v"] for r in rows), "hi_v_max": max(r["hi_v"] for r in rows),
            "lo_v_max": max(r["lo_v"] for r in rows), "vih_ok": all(r["vih_ok"] for r in rows),
            "vil_ok": all(r["vil_ok"] for r in rows), "pw_ok": all(r["pw_ok"] for r in rows),
            "adc_clamp_peak_ua": max(r["adc_clamp_peak_ua"] for r in rows),
            "bat_peak_ma": max([r.get("bat_peak_ma", 0.0) for r in rows])}


def steady_by_band(steady: list, fx: str) -> dict:
    """Margin (V, positive inside VDD + 0.3 V) at the +-2 % datasheet band and the +-5 % bound, resistors at their ends."""
    out = {}
    for band, pairs in (("nom", ("nom",)), ("2pct", ("nom", "hi2", "lo2")), ("5pct", ("nom", "hi2", "lo2", "hi5", "lo5"))):
        s = steady_summary(steady, fx, pairs)
        out[band] = dict(margin_v=-s["over_v_max"], pw_min_ns=s["pw_min_ns"], hi_v_max=s["hi_v_max"],
                         hi_v_min=s["hi_v_min"], lo_v_max=s["lo_v_max"], vih_ok=s["vih_ok"], vil_ok=s["vil_ok"],
                         pw_ok=s["pw_ok"])
    return out


def u6_load_ma(v3d: float, r15: float, rsh: float, ro: float = P.RO_U6) -> float:
    """Current the clock buffer U6 drives into the divider when high, mA."""
    return v3d / (ro + r15 + rsh) * 1e3 if rsh else 0.0


def report(d: dict) -> str:
    out = []
    S_ = d["sets"]
    for vn in VARIANTS:
        if vn not in S_:
            continue
        ps, os_ = pin_summary(S_, vn), order_summary(S_, vn)
        out.append("== %s: %d cases" % (vn, os_["cases"]))
        for g in PIN_GROUPS:
            e = ps[g]
            out.append("  %-8s up: over %+.3f V %7.1f us %.3g mA | down: over %+.3f V %7.1f us %.3g mA" % (
                g, e["up"]["over_v"], e["up"]["t_over_us"], e["up"]["i_adc_ma"], e["down"]["over_v"],
                e["down"]["t_over_us"], e["down"]["i_adc_ma"]))
        out.append("  BAT54C peak up %.3g mA down %.3g mA" % (ps["bat_ma"]["up"], ps["bat_ma"]["down"]))
        out.append("  order up violations %s; 90 %% 3V0 %.1f-%.1f 3V3A %.1f-%.1f 1V8 %.1f-%.1f 3V3D %.1f-%.1f ms" % (
            os_["order_up_bad"] or "none", *os_["t90_3V0"], *os_["t90_3V3A"], *os_["t90_1V8"], *os_["t90_3V3D"]))
        out.append("  start minus 3V0 90 %%: 3V3A %.2f to %.2f, 1V8 %.2f to %.2f, 3V3D %.2f to %.2f ms" % (
            *os_["3V3A_start_minus_3V0_up90_ms"], *os_["1V8_start_minus_3V0_up90_ms"], *os_["3V3D_start_minus_3V0_up90_ms"]))
        out.append("  start minus 3V0 at 0.5 V (EN low level): 3V3A %.2f to %.2f, 1V8 %.2f to %.2f ms; at 1.2 V (EN high): 3V3A %.2f to %.2f, 1V8 %.2f to %.2f ms" % (
            *os_["3V3A_start_minus_3V0_vil_ms"], *os_["1V8_start_minus_3V0_vil_ms"],
            *os_["3V3A_start_minus_3V0_vih_ms"], *os_["1V8_start_minus_3V0_vih_ms"]))
        out.append("  ramps 1V0 %.2f-%.2f 1V8 %.2f-%.2f 3V3D %.2f-%.2f ms; U50 %.1f-%.1f ms; VCCO-VCCAUX max %.3f V, above %.2f ms" % (
            *os_["ramp_1V0"], *os_["ramp_1V8"], *os_["ramp_3V3D"], *os_["t_u50_ms"], os_["vcco_minus_vccaux_max_v"],
            os_["vcco_vccaux_above_ms"]))
    for vn in SUP_VARIANTS:
        if vn in S_ and main_cases(S_, vn, True):
            os_ = order_summary(S_, vn, True)
            out.append("== %s, supervisor ends (%d cases): U50 release %.1f to %.1f ms; 90 %% of 1V8 %.1f-%.1f, 3V3D %.1f-%.1f ms; "
                       "order up violations %s; VCCO-VCCAUX max %.3f V, above %.2f ms" % (
                           vn, os_["cases"], *os_["t_u50_ms"], *os_["t90_1V8"], *os_["t90_3V3D"],
                           os_["order_up_bad"] or "none", os_["vcco_minus_vccaux_max_v"], os_["vcco_vccaux_above_ms"]))
    for fx in ("before", "f3a", "f3a_bat", "bat"):
        b = steady_by_band(d["steady"], fx)
        out.append("CLK steady %-8s margin nominal %+.3f, 2 %% band %+.3f, 5 %% bound %+.3f V; high %.3f to %.3f V, low max %.3f V; "
                   "pulse width min %.2f ns (limit %.1f)" % (
                       fx, b["nom"]["margin_v"], b["2pct"]["margin_v"], b["5pct"]["margin_v"], b["5pct"]["hi_v_min"],
                       b["5pct"]["hi_v_max"], b["5pct"]["lo_v_max"], b["5pct"]["pw_min_ns"], PU.CLK_PW_MIN_NS))
    return "\n".join(out)


def netlist_only() -> int:
    """The circuit of the variant with all three fixes, as the SPICE netlist the simulator reads, to sim/port_all_case.cir
    (the variant `chosen` is sim/powerup_case.cir; the .asc of step 7 describes both)."""
    nl, inp, vcm_c, v = PU.build_inputs()
    loads, ia, fit = PU.load_table(nl), PU.avdd_ma(), P.fit_ld39200()
    p = PU.params(if_amp=PU.amp_fs_v(v), fix="all")
    text, pins, bat = PU.netlist(p, loads, fit, inp, ia, v, vcm_c)
    f = HERE / "sim" / "port_all_case.cir"
    f.write_text(text)
    print("wrote %s: %d lines, %d BAT54C" % (f, len(text.splitlines()), len(bat)))
    return 0


def main() -> int:
    if "--netlist-only" in sys.argv:
        return netlist_only()
    if "--print" in sys.argv:
        print(report(json.loads(OUT.read_text())))
        return 0
    if "--rows" in sys.argv:
        import port_rows
        return port_rows.write()
    jobs = int(sys.argv[sys.argv.index("--jobs") + 1]) if "--jobs" in sys.argv else 10
    only = sys.argv[sys.argv.index("--only") + 1].split(",") if "--only" in sys.argv else None
    return run_all(jobs, only)


if __name__ == "__main__":
    sys.exit(main())
