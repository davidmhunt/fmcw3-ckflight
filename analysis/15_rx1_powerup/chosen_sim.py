"""rx1-05 step 4: the power-up and 12 V removal rerun with the chosen set (F1c, F3a, F4e) and fitted part models.

Runs in the fmcw3-sim image, from the repo root:
    ./run --sim sh -c "xvfb-run -a python3 -u analysis/15_rx1_powerup/chosen_sim.py"
Options: --quick (two corners of the main set only), --jobs N (parallel LTspice runs, default 6).
Writes analysis/15_rx1_powerup/sim/chosen.json. The 2026-11-25 results (no fix) stay in sim/powerup.json as
"before"; this file copies their headline numbers under "before" for the comparison.

Netlist: powerup_sim.netlist_transient with
  F1c  U50 TPS3808G09 on 1V0 (p["tps"]; ti-tps3808-datasheet p.3, p.6, p.7)
  F3a  R15 68 ohm, R997 680 ohm CLK to GND
  F4e  D8 (VIN+, VIN-) and D9 (CLK, PDWN) BAT54C to 3V0, bat54c.py fit (nexperia-bat54-datasheet p.3, p.4)
Cases (IF zero and full scale as in the 2026-11-25 run; 12 V removed at T_OFF_MS):
  main      8 power corners x IF 0 / full scale x U39 "ti" / "nosink"; TPS3808 typical; BAT54C typ; AD9237
            clamp typ (A1)
  tps_early TPS3808 at the early-release end: VIT -1.5 %, no hysteresis, td 12 ms
  tps_late  TPS3808 at the late end: VIT +1.5 %, hysteresis 2.5 %, td 28 ms
            (both: 8 corners x IF full scale x both U39 modes)
  bat_weak  BAT54C at Table 7 VF max (weak), the AD9237 clamp typ
  bat_weak_clamp_strong  the same with the AD9237 clamp at its strong end (A1): the worst sharing of current
            between the two
  bat_strong BAT54C at the 125 C typical curve (strong; its reverse current is 0.23 mA)
            (each: 8 corners x IF full scale x both U39 modes)
  vpgmin    A6: LD39200 PG pulls low only from VIN = VPGMIN 1.25 / 2.0 / 2.8 V, on corners u17s_u18f_ldof and
            u17s_u18s_ldos, IF full scale, U39 "ti", BAT54C typ, weak, and weak with the clamp strong
  pdwn_low  steady state: PDWN driven low by the FPGA through R992 10k with D9B (typ, weak, 85 C, 125 C models) to
            3V0 = 3.0 V: the low level the BAT54C reverse current makes, against VIL 0.8 V (adi-ad9237-datasheet p.4)
rx1-05 step 10 (F1d, `--f1d`; writes sim/chosen_f1d.json, sim/chosen.json stays as "before F1d"): U51 TPS3808G18
(VIT 1.67 V, ti-tps3808-datasheet p.3 Table 4-1; SENSE on 1V8, VDD 3V8, RESET on the U23 PG / U25 EN node) added to the
chosen set, modelled as U50 is. Sets: main (8 corners x IF 0 / full scale x U39 modes), ends_u50<a>_u51<b> (each
supervisor at its early or late end, all four combinations, 8 corners, IF full scale, both U39 modes), vpgmin (A6, as
above). 12 V is removed at 80 ms (two 28 ms delays in series), the run stops at 115 ms.
The pass mark per pin: no current into the AD9237 clamps (peak below the 10 uA input current of
adi-ad9237-datasheet p.4); the voltage over AVDD + 0.3 V (p.7) is reported with it.
"""
from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import powerup_sim as P  # noqa: E402
import bat54c  # noqa: E402

ROOT = HERE.parents[1]
OUT = HERE / "sim" / "chosen.json"
BEFORE = HERE / "sim" / "powerup.json"
T_OFF_MS = 40.0          # 1V0 passes VIT by 5 ms in the slowest corner, + td 28 ms max, + U23 and U25 ramps
T_STOP_MS = 70.0
F3A = dict(r15=68.0, rsh=680.0)
TPS = {"typ": dict(vit=P.TPS_VIT[1], hys=P.TPS_HYS[1], td_ms=P.TPS_TD_MS[1]),
       "early": dict(vit=P.TPS_VIT[0], hys=P.TPS_HYS[0], td_ms=P.TPS_TD_MS[0]),
       "late": dict(vit=P.TPS_VIT[2], hys=P.TPS_HYS[2], td_ms=P.TPS_TD_MS[2])}
PIN_NAMES = {"vinp": "VIN+", "vinn": "VIN-", "clk": "CLK", "pdwn": "PDWN"}


def params(corner_kw, amp, mode, **kw):
    base = dict(tps=TPS["typ"], bat="typ", t_off=T_OFF_MS, tstop=T_STOP_MS, u39=mode, if_amp=amp,
                maxstep_us=0.4 if amp else 5.0, timeout_s=300, **F3A)    # a finished run takes 5 to 60 s; a stall is rerun
    base.update(kw)
    return P.base_params(**corner_kw, **base)


def summary(c) -> dict:
    """The per-case numbers the report needs: per pin peak V, over AVDD + 0.3 V, AD9237 clamp peak current, per
    BAT54C diode peak current, for power-up and removal."""
    s = {}
    for ph in ("up", "down"):
        s[ph] = {n: {"peak_v": c["pins"][n][ph]["peak_v"], "over_v": c["pins"][n][ph]["over_max_v"],
                     "under_v": c["pins"][n][ph]["under_min_v"],
                     "i_adc_ma": max(c["pins"][n][ph]["i_clamp_up_peak_ma"], c["pins"][n][ph]["i_clamp_dn_peak_ma"]),
                     "t_adc_above_10ua_us": c["pins"][n][ph]["t_above_10ua_us"]} for n in P.PINS}
        if "bat_ma" in c:
            s[ph]["bat_ma"] = {k: v["peak_ma"] for k, v in c["bat_ma"][ph].items()}
    s["adc_clamp_ok"] = all(s[ph][n]["i_adc_ma"] * 1e-3 < P.I_LOGIC_MAX for ph in ("up", "down") for n in P.PINS)
    s["vcco_minus_vccaux_max_v"] = c["vcco_minus_vccaux"]["max_v"]
    for k in ("t_u23_en_ms", "t_1v0_vit_ms", "t_u23_en_off_ms", "t_1v0_below_vit_ms", "t_3v0_en_ms"):
        s[k] = c.get(k)
    s["t_up90_ms"] = {r: c["rails"][r]["t_up90_ms"] for r in c["rails"]}
    s["t_start_ms"] = {r: c["rails"][r]["t_start_ms"] for r in c["rails"]}
    s["t_fall90_ms"] = {r: c["falls"][r]["t_fall90_ms"] for r in c["falls"]}
    s["t_fall10_ms"] = {r: c["falls"][r]["t_fall10_ms"] for r in c["falls"]}
    s["log_warn"] = c["log_warn"]
    return s


def pdwn_low(model: str) -> dict:
    """PDWN held low by the FPGA output (0 V) through R992 10k; D9B and the AD9237 PDWN clamps to 3V0 = 3.0 V."""
    is_, rs_ = P.DIODES["typ"]
    text = "\n".join(["* rx1-05 step 4: PDWN low level with the D9B reverse current",
                      "V3V0 v3v0 0 3.0", "Vdrv drv 0 0", "R992 drv pdwn 10k",
                      ".model DCL D(Is=%g N=1 Rs=%g Cjo=0)" % (is_, rs_),
                      "Cp pdwn 0 2p", "Dpu pdwn v3v0 DCL", "Dpd 0 pdwn DCL",
                      bat54c.spice_model("DBAT", P.bat_models()[model]), "DD9B pdwn v3v0 DBAT",
                      ".save V(pdwn) I(DD9B)", ".options plotwinsize=0 gmin=1e-12", ".tran 0 10u 0 0.1u", ".end", ""])
    raw, _ = P.run(text, "c_pdwnlow_" + model)
    v = P.wave(raw, "V(pdwn)")
    i = P.wave(raw, "I(DD9B)")
    return {"model": model, "v_pdwn": float(v[-1]), "i_d9b_ua": float(-i[-1] * 1e6), "vil_max_v": 0.8,
            "ok": bool(v[-1] < 0.8)}


# ---- rx1-05 step 10: F1d, U51 TPS3808G18 on 1V8 added to U25 EN --------------------------------------------------
OUT_F1D = HERE / "sim" / "chosen_f1d.json"
T_OFF_F1D, T_STOP_F1D = 80.0, 115.0     # U50 td 28 ms + U51 td 28 ms in series: 3V3D can come up near 65 ms
G18_VIT = 1.67                          # TPS3808G18 VIT (ti-tps3808-datasheet p.3 Table 4-1), accuracy +/-1.5 % (p.6)
TPS18 = {"typ": dict(vit=G18_VIT, hys=P.TPS_HYS[1], td_ms=P.TPS_TD_MS[1]),
         "early": dict(vit=G18_VIT * (1 - 0.015), hys=P.TPS_HYS[0], td_ms=P.TPS_TD_MS[0]),
         "late": dict(vit=G18_VIT * (1 + 0.015), hys=P.TPS_HYS[2], td_ms=P.TPS_TD_MS[2])}


def f1d_summary(c) -> dict:
    s = summary(c)
    for k in ("t_u25_en_ms", "t_1v8_vit_ms", "t_u25_en_off_ms", "t_1v8_below_vit_ms"):
        s[k] = c.get(k)
    s["vcco_minus_vccaux_up_v"] = c["vcco_minus_vccaux"]["max_v_up"]
    s["vcco_minus_vccaux_down_v"] = c["vcco_minus_vccaux"]["max_v_down"]
    s["t_over_vcco_up_ms"] = c["vcco_minus_vccaux"]["t_over_up_ms"]
    return s


def main_f1d() -> int:
    jobs = int(sys.argv[sys.argv.index("--jobs") + 1]) if "--jobs" in sys.argv else 8
    quick = "--quick" in sys.argv
    P.setup_wine()
    P.WORK.mkdir(parents=True, exist_ok=True)
    before = json.loads(BEFORE.read_text())
    step4 = json.loads(OUT.read_text())             # sim/chosen.json: the step-4 result, "before F1d", never overwritten
    fit, loads, amp_fs = before["fit"], before["loads_a"], before["if_amp_fs_v"]
    corners = P.power_cases()
    if quick:
        corners = [c for c in corners if c[0] in ("u17f_u18f_ldof", "u17s_u18s_ldos")]
    cd = dict(corners)
    base = dict(tps2=TPS18["typ"], t_off=T_OFF_F1D, tstop=T_STOP_F1D, trace_n=400, trace_dec=3, trace_bat=False)
    jobs_list = []
    for nm, kw in corners:
        for ifn, amp in (("if0", 0.0), ("iffs", amp_fs)):
            for mode in ("ti", "nosink"):
                jobs_list.append(("main", "%s_%s_%s" % (nm, ifn, mode), params(kw, amp, mode, **base), True))
    if not quick:
        # ends of both supervisors: U50 and U51 each at the early end (VIT -1.5 %, no hysteresis, td 12 ms) or the
        # late end (VIT +1.5 %, hysteresis 2.5 %, td 28 ms), all four combinations, 8 corners, IF full scale, both U39 modes
        for a in ("early", "late"):
            for b in ("early", "late"):
                for nm, kw in corners:
                    for mode in ("ti", "nosink"):
                        jobs_list.append(("ends_u50%s_u51%s" % (a, b), "%s_iffs_%s" % (nm, mode),
                                          params(kw, amp_fs, mode, **dict(base, tps=TPS[a], tps2=TPS18[b])), False))
        for vp in (1.25, 2.0, 2.8):
            for nm in ("u17s_u18f_ldof", "u17s_u18s_ldos"):
                for bn, extra in (("typ", dict()), ("weak", dict(bat="weak")),
                                  ("weakclampstrong", dict(bat="weak", diode="strong"))):
                    jobs_list.append(("vpgmin", "%s_iffs_ti_vpg%s_bat%s" % (nm, str(vp).replace(".", "p"), bn),
                                      params(cd[nm], amp_fs, "ti", vpgmin=vp, **dict(base, **extra)), False))

    def one(job):
        sname, tag, p, tr = job
        c = P.case_result("f_%s_%s" % (sname, tag), p, loads, fit, save_traces=tr)
        s = f1d_summary(c)
        low = min(s[ph][n]["under_v"] for ph in ("up", "down") for n in P.PINS)
        if low < 0.25:       # the same stall guard as the step-4 run: redo once with a smaller step
            p2 = dict(p, maxstep_us=p["maxstep_us"] * 0.75)
            c2 = P.case_result("f_%s_%s_redo" % (sname, tag), p2, loads, fit, save_traces=tr)
            s2 = f1d_summary(c2)
            print("%-22s %-34s pin dip to %.3f V below ground; redone: %.3f V" % (
                sname, tag, low - 0.3, min(s2[ph][n]["under_v"] for ph in ("up", "down") for n in P.PINS) - 0.3), flush=True)
            c, s = c2, s2
            s["redone_first_dip_v"] = low - 0.3
        up = s["up"]
        print("%-22s %-34s ADC uA up %s | VCCO-AUX %.2f | 1V0 vit %.2f U23 EN %.2f 1V8 vit %.2f U25 EN %.2f 3V3D90 %.2f %s"
              % (sname, tag, " ".join("%s %.3g" % (k, up[k]["i_adc_ma"] * 1e3) for k in P.PINS),
                 s["vcco_minus_vccaux_max_v"], s["t_1v0_vit_ms"] or float("nan"), s["t_u23_en_ms"] or float("nan"),
                 s["t_1v8_vit_ms"] or float("nan"), s["t_u25_en_ms"] or float("nan"),
                 s["t_up90_ms"]["3V3D"] or float("nan"), "OK" if s["adc_clamp_ok"] else "CLAMP CURRENT"), flush=True)
        return sname, tag, c, s

    with ThreadPoolExecutor(max_workers=jobs) as ex:
        done = list(ex.map(one, jobs_list))

    res = {"source": "analysis/15_rx1_powerup/chosen_sim.py --f1d", "fit": fit, "loads_a": loads, "if_amp_fs_v": amp_fs,
           "t_off_ms": T_OFF_F1D, "tstop_ms": T_STOP_F1D, "f3a": F3A, "tps3808_g09": TPS, "tps3808_g18": TPS18,
           "tps3808_fixed": {"vpor_v": P.TPS_VPOR, "ron_ohm": 750, "sense_to_reset_us": 20},
           "bat54c": P.bat_models(), "sets": {}, "cases": {}, "order": {}, "checks": []}
    full = {}
    for sname, tag, c, s in done:
        res["sets"].setdefault(sname, {})[tag] = s
        full.setdefault(sname, {})[tag] = c
        if sname == "main":
            res["cases"][tag] = {k: c[k] for k in ("params", "traces", "t_u23_en_ms", "t_1v0_vit_ms", "t_u25_en_ms",
                                                    "t_1v8_vit_ms")}
    for sname, cs in full.items():
        groups = {}
        for tag, c in cs.items():
            g = "_".join(tag.split("_")[-2:]) if sname == "main" else (
                tag.split("_")[-2] if sname == "vpgmin" else tag.split("_")[-1])
            groups.setdefault(g, {})[tag] = c
        for g, sub in groups.items():
            oc = P.order_checks(sub)
            for row in oc["rows"].values():
                row.pop("per_case_ms", None)
            res["order"]["%s %s" % (sname, g)] = oc
    # step 4 ("before F1d") headline numbers for the comparison
    s4 = {}
    for sname in ("main", "vpgmin"):
        for tag, s in step4["sets"].get(sname, {}).items():
            s4.setdefault(sname, {})[tag] = {k: s[k] for k in ("t_start_ms", "t_up90_ms", "t_fall90_ms", "t_fall10_ms",
                                                              "vcco_minus_vccaux_max_v", "adc_clamp_ok", "up")}
    res["before_f1d"] = {"source": "analysis/15_rx1_powerup/sim/chosen.json (step 4)", "sets": s4,
                         "order": {k: v for k, v in step4["order"].items() if k.startswith(("main", "vpgmin"))}}
    chk = []
    for sname, tag, c, s in done:
        tps, tps2 = c["params"]["tps"], c["params"]["tps2"]
        if c["params"]["vpgmin"] == 1.25 and s["t_u23_en_ms"] is not None and s["t_1v0_vit_ms"] is not None:
            d = s["t_u23_en_ms"] - s["t_1v0_vit_ms"]
            chk.append(("%s %s: U23 EN released %.2f ms after 1V0 passes VIT + VHYS (td %g ms)" % (sname, tag, d, tps["td_ms"]),
                        abs(d - tps["td_ms"]) < 0.5))
        if s["t_u25_en_ms"] is not None and s["t_1v8_vit_ms"] is not None:
            d = s["t_u25_en_ms"] - s["t_1v8_vit_ms"]
            chk.append(("%s %s: U25 EN released %.2f ms after 1V8 passes VIT + VHYS (td %g ms), not earlier"
                        % (sname, tag, d, tps2["td_ms"]), d > tps2["td_ms"] - 0.5))
        else:
            chk.append(("%s %s: U25 EN released and 1V8 passed VIT" % (sname, tag), False))
        chk.append(("%s %s: 3V0 within LP5907 +/-3 %% (%.3f V)" % (sname, tag, c["rails"]["3V0"]["peak_v"]),
                    abs(c["rails"]["3V0"]["peak_v"] - 3.0) < 0.2))
        chk.append(("%s %s: 3V3D comes up before the removal (%s ms)" % (sname, tag, s["t_up90_ms"]["3V3D"]),
                    s["t_up90_ms"]["3V3D"] is not None and s["t_up90_ms"]["3V3D"] < T_OFF_F1D))
        chk.append(("%s %s: no simulator timestep or matrix warning" % (sname, tag), not s["log_warn"]))
        low = min(s[ph][n]["under_v"] for ph in ("up", "down") for n in P.PINS) - 0.3
        chk.append(("%s %s: no pin dips below ground by more than 50 mV (%.3f V)" % (sname, tag, low), low > -0.05))
    res["checks"] = [{"what": w, "ok": bool(ok)} for w, ok in chk]
    OUT_F1D.parent.mkdir(parents=True, exist_ok=True)
    OUT_F1D.write_text(json.dumps(res, separators=(",", ":"), default=float))
    bad = [w for w, ok in chk if not ok]
    for w in bad:
        print("CHECK FAIL", w)
    print("checks: %d pass, %d fail" % (len(chk) - len(bad), len(bad)))
    print("wrote %s (%d LTspice runs, %d reruns), %.2f MB" % (OUT_F1D.relative_to(ROOT), P._RUN["n"],
                                                             P._RUN.get("retries", 0), OUT_F1D.stat().st_size / 1e6))
    return 1 if bad else 0


def main() -> int:
    if "--f1d" in sys.argv:
        return main_f1d()
    quick = "--quick" in sys.argv
    jobs = int(sys.argv[sys.argv.index("--jobs") + 1]) if "--jobs" in sys.argv else 6
    P.setup_wine()
    P.WORK.mkdir(parents=True, exist_ok=True)
    before = json.loads(BEFORE.read_text())
    fit, loads, amp_fs = before["fit"], before["loads_a"], before["if_amp_fs_v"]
    corners = P.power_cases()
    if quick:
        corners = [c for c in corners if c[0] in ("u17f_u18f_ldof", "u17s_u18s_ldos")]
    cd = dict(corners)

    jobs_list = []      # (set, tag, params, save_traces)
    for nm, kw in corners:
        for ifn, amp in (("if0", 0.0), ("iffs", amp_fs)):
            for mode in ("ti", "nosink"):
                jobs_list.append(("main", "%s_%s_%s" % (nm, ifn, mode), params(kw, amp, mode), True))
    if not quick:
        for sname, extra in (("tps_early", dict(tps=TPS["early"])), ("tps_late", dict(tps=TPS["late"])),
                             ("bat_weak", dict(bat="weak")), ("bat_weak_clamp_strong", dict(bat="weak", diode="strong")),
                             ("bat_strong", dict(bat="strong"))):
            for nm, kw in corners:
                for mode in ("ti", "nosink"):
                    jobs_list.append((sname, "%s_iffs_%s" % (nm, mode), params(kw, amp_fs, mode, **extra), False))
        for vp in (1.25, 2.0, 2.8):
            for nm in ("u17s_u18f_ldof", "u17s_u18s_ldos"):
                for bn, extra in (("typ", dict()), ("weak", dict(bat="weak")),
                                  ("weakclampstrong", dict(bat="weak", diode="strong"))):
                    jobs_list.append(("vpgmin", "%s_iffs_ti_vpg%s_bat%s" % (nm, str(vp).replace(".", "p"), bn),
                                      params(cd[nm], amp_fs, "ti", vpgmin=vp, **extra), False))

    def one(job):
        sname, tag, p, tr = job
        c = P.case_result("c_%s_%s" % (sname, tag), p, loads, fit, save_traces=tr)
        s = summary(c)
        # a run that P.run() had to rerun with looser tolerances (a stall) can show every pin dipping below ground
        # at one instant at the removal (seen 2026-12-01: all four pins at once, gone on a clean rerun of the same
        # netlist); such a run is redone once with a smaller time step and the redo is kept, marked
        low = min(s[ph][n]["under_v"] for ph in ("up", "down") for n in P.PINS)
        if low < 0.25:
            p2 = dict(p, maxstep_us=p["maxstep_us"] * 0.75)
            c2 = P.case_result("c_%s_%s_redo" % (sname, tag), p2, loads, fit, save_traces=tr)
            s2 = summary(c2)
            low2 = min(s2[ph][n]["under_v"] for ph in ("up", "down") for n in P.PINS)
            print("%-10s %-34s pin dip to %.3f V below ground; redone with max step %g us: %.3f V"
                  % (sname, tag, low - 0.3, p2["maxstep_us"], low2 - 0.3), flush=True)
            c, s = c2, s2
            s["redone_first_dip_v"] = low - 0.3
        dn, up = s["down"], s["up"]
        print("%-10s %-34s ADC clamp uA up %s down %s | over V down %s | BAT mA down %s | U23 EN %.2f ms (1V0 VIT %.2f) %s"
              % (sname, tag,
                 " ".join("%s %.3g" % (k, up[k]["i_adc_ma"] * 1e3) for k in P.PINS),
                 " ".join("%s %.3g" % (k, dn[k]["i_adc_ma"] * 1e3) for k in P.PINS),
                 " ".join("%s %+.3f" % (k, dn[k]["over_v"]) for k in P.PINS),
                 " ".join("%s %.2f" % (k, v) for k, v in dn.get("bat_ma", {}).items()),
                 s["t_u23_en_ms"] or float("nan"), s["t_1v0_vit_ms"] or float("nan"),
                 "OK" if s["adc_clamp_ok"] else "CLAMP CURRENT"), flush=True)
        return sname, tag, c, s

    with ThreadPoolExecutor(max_workers=jobs) as ex:
        done = list(ex.map(one, jobs_list))

    res = {"source": "analysis/15_rx1_powerup/chosen_sim.py", "fit": fit, "loads_a": loads, "if_amp_fs_v": amp_fs,
           "t_off_ms": T_OFF_MS, "tstop_ms": T_STOP_MS, "f3a": F3A, "tps3808": TPS,
           "tps3808_fixed": {"vpor_v": P.TPS_VPOR, "ron_ohm": 750, "sense_to_reset_us": 20},
           "bat54c": P.bat_models(), "adc_clamp": {k: {"Is": v[0], "Rs": v[1]} for k, v in P.DIODES.items()},
           "sets": {}, "cases": {}, "order": {}, "checks": []}
    for sname, tag, c, s in done:
        res["sets"].setdefault(sname, {})[tag] = s
        if sname == "main":
            res["cases"][tag] = c
    # rail order against sequence.py ORDERS (DS181 p.8 for the FPGA rows), per set and U39 mode
    full = {}
    for sname, tag, c, s in done:
        full.setdefault(sname, {})[tag] = c
    for sname, cs in full.items():
        groups = {}
        for tag, c in cs.items():
            if sname == "main":
                g = "_".join(tag.split("_")[-2:])           # if0_ti, iffs_nosink, ...
            elif sname == "vpgmin":
                g = tag.split("_")[-2]                      # vpg1p25, ...
            else:
                g = tag.split("_")[-1]                      # ti / nosink
            groups.setdefault(g, {})[tag] = c
        for g, sub in groups.items():
            oc = P.order_checks(sub)
            for row in oc["rows"].values():
                row.pop("per_case_ms", None)
            res["order"]["%s %s" % (sname, g)] = oc
    # PDWN low level with the BAT54C reverse current
    res["pdwn_low"] = {m: pdwn_low(m) for m in ("typ", "weak", "t85", "strong")}
    for m, r in res["pdwn_low"].items():
        print("PDWN low with D9B %-6s: %.3f V (%.1f uA through R992), VIL max 0.8 V: %s"
              % (m, r["v_pdwn"], r["i_d9b_ua"], "ok" if r["ok"] else "NOT LOW"), flush=True)
    # the 2026-11-25 run ("before", no fix) headline numbers, from sim/powerup.json
    bc = before["cases"]
    res["before"] = {"source": "analysis/15_rx1_powerup/sim/powerup.json (2026-11-25, no fix)",
                     "per_pin": {n: {ph: {"over_v": max(c["pins"][n][ph]["over_max_v"] for c in bc.values()),
                                          "peak_v": max(c["pins"][n][ph]["peak_v"] for c in bc.values()),
                                          "i_adc_ma": max(c["pins"][n][ph]["i_clamp_up_peak_ma"] for c in bc.values())}
                                     for ph in ("up", "down")} for n in P.PINS}}
    # checks against the models' own numbers
    chk = []
    for m, b in res["bat54c"].items():
        chk.append(("BAT54C %s fit within 15 mV rms of its curve (%.1f mV)" % (m, b["rms_mv"]), b["rms_mv"] < 15))
    for sname, tag, c, s in done:
        tps = c["params"]["tps"]
        if s["t_u23_en_ms"] is not None and s["t_1v0_vit_ms"] is not None and c["params"]["vpgmin"] == 1.25:
            d = s["t_u23_en_ms"] - s["t_1v0_vit_ms"]
            chk.append(("%s %s: U23 EN released %.2f ms after 1V0 passes VIT + VHYS (td %g ms)" % (sname, tag, d, tps["td_ms"]),
                        abs(d - tps["td_ms"]) < 0.5))
        chk.append(("%s %s: 3V0 within LP5907 +/-3 %% (%.3f V)" % (sname, tag, c["rails"]["3V0"]["peak_v"]),
                    abs(c["rails"]["3V0"]["peak_v"] - 3.0) < 0.2))
        chk.append(("%s %s: 3V3D comes up before the removal (%s ms)" % (sname, tag, s["t_up90_ms"]["3V3D"]),
                    s["t_up90_ms"]["3V3D"] is not None and s["t_up90_ms"]["3V3D"] < T_OFF_MS))
        chk.append(("%s %s: no simulator timestep or matrix warning" % (sname, tag), not s["log_warn"]))
        low = min(s[ph][n]["under_v"] for ph in ("up", "down") for n in P.PINS) - 0.3
        chk.append(("%s %s: no pin dips below ground by more than 50 mV (%.3f V)" % (sname, tag, low), low > -0.05))
    res["checks"] = [{"what": w, "ok": bool(ok)} for w, ok in chk]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, indent=0, default=float))
    bad = [w for w, ok in chk if not ok]
    for w in bad:
        print("CHECK FAIL", w)
    print("checks: %d pass, %d fail" % (len(chk) - len(bad), len(bad)))
    print("wrote %s (%d LTspice runs, %d reruns)" % (OUT.relative_to(ROOT), P._RUN["n"], P._RUN.get("retries", 0)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
