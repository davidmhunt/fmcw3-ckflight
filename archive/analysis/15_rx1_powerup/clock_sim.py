"""rx1-05 step 5: the CLK pin in steady state with the chosen set, at 20, 30 and 40 MSPS (LTspice).

Runs in the fmcw3-sim image, from the repo root:
    ./run --sim sh -c "xvfb-run -a python3 -u analysis/15_rx1_powerup/clock_sim.py"
Options: --quick (40 MSPS, nominal and +/-5 % only), --jobs N (parallel LTspice runs, default 6).
Writes analysis/15_rx1_powerup/sim/clock.json; clock_jitter.py reads it (the slew at the receiver threshold) and
does the jitter arithmetic without the simulator.

Circuit (kicad-1rx with the rx1-02 and rx1-05 changes): U6 output (3V3D swing, source resistance RO 20 ohm, the
PL133-37 sheet p.2) -> R15 -> CLK node (R997 to GND, AD9237 CLK pin 2 pF + its clamp diodes to 3V0 and ground,
adi-ad9237-datasheet p.4 and p.10 Figure 7, and D9A of the BAT54C to 3V0). The sources:
  rate        20, 30, 40 MSPS (the AD9237BCP-40 is rated 1 to 40 MSPS, p.5 Table 4)
  supplies    (3V3D, 3V0) nominal, and 3V3D high with 3V0 low (the worst for the high level) and the opposite, each at
              +/-2 % (LD39200 and LP5907 accuracy, TOL_LD, TOL_LP) and +/-5 %
  duty        U6 output 45 / 50 / 55 % (microchip-pl133-37-datasheet p.3, 50 % input duty)
  edge        U6 output 10-90 % time 2 ns typ, 3 ns max at 15 pF (p.3), 1 ns as the fast end assumed in the
              2026-11-25 run; the source edge is the ideal 10-90 % ramp of that time behind RO
  fix         f3a_bat (R15 68 ohm, R997 680 ohm, BAT54C D9A), f3a (no BAT54C), before (R15 33 ohm, nothing)
  BAT54C      typ, weak (Table 7 VF max), strong (125 C curve) models of bat54c.py
Measured over the last 5 periods: high and low level at the pin, the pin against 3V0 + 0.3 V (p.7), the 10-90 %
rise and fall, pulse widths and duty at the receiver threshold 1.4 V (the middle of VIL max 0.8 V and VIH min
2.0 V, p.4 Table 2: the sheet gives no threshold), the slew at that crossing, the mean and peak current into D9A and
into the AD9237 clamps (against the 10 uA input current of p.4).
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
OUT = HERE / "sim" / "clock.json"
RATES_MSPS = (20, 30, 40)
V_THR = 1.4                      # middle of VIL max 0.8 V and VIH min 2.0 V (adi-ad9237-datasheet p.4 Table 2)
VIH_MIN, VIL_MAX = 2.0, 0.8
TMIN_PW_NS = 8.8                 # AD9237BCP-40 CLK pulse width high and low, min (p.5 Table 4)
TPER_MIN_NS = 25.0               # CLK period min (p.5)
TOL_PAIRS = (("nom", 0.0, 0.0), ("hi2", 0.02, -0.02), ("lo2", -0.02, 0.02), ("hi5", 0.05, -0.05), ("lo5", -0.05, 0.05))
V3D_NOM, V3V0_NOM = 3.3, 3.0
FIXES = {"f3a_bat": dict(r15=68.0, rsh=680.0, bat=True), "f3a": dict(r15=68.0, rsh=680.0, bat=False),
         "before": dict(r15=33.0, rsh=0.0, bat=False)}
NPER_RUN, NPER_MEAS = 12, 5


def netlist(rate: int, v3d: float, v3v0: float, duty: float, edge_ns: float, fix: str, bat: str = "typ") -> str:
    f = FIXES[fix]
    per = 1e3 / rate                                   # ns
    tr = edge_ns / 0.8                                 # 0-100 % ramp time giving the 10-90 % time
    pw = duty * per - tr                               # high time at the 50 % level = pw + tr
    is_, rs_ = P.DIODES["typ"]
    L = ["* rx1-05 step 5 CLK steady state %s %d MSPS 3V3D %g 3V0 %g duty %g edge %g" % (fix, rate, v3d, v3v0, duty, edge_ns),
         "V3V0 v3v0 0 %g" % v3v0, "Ravdd v3v0 0 %g" % (v3v0 / P.IAVDD_RUN),
         "V3D v3d 0 %g" % v3d,
         "Vpls pls 0 PULSE(0 1 0 %gn %gn %gn %gn)" % (tr, tr, pw, per),
         "Bclks clks 0 V=V(v3d)*V(pls)",
         "Rou clks u6o %g" % P.RO_U6, "R15 u6o clk %g" % f["r15"]]
    if f["rsh"]:
        L.append("R997 clk 0 %g" % f["rsh"])
    L += ["Cclk clk 0 %gp" % (P.C_LOGIC * 1e12),
          ".model DCL D(Is=%g N=1 Rs=%g Cjo=0)" % (is_, rs_),
          "Dclku clk v3v0 DCL", "Dclkd 0 clk DCL"]
    save = "V(clk) I(Dclku) I(Dclkd)"
    if f["bat"]:
        L += [bat54c.spice_model("DBAT", P.bat_models()[bat]), "DD9A clk v3v0 DBAT"]
        save += " I(DD9A)"
    L += [".save " + save, ".options plotwinsize=0 gmin=1e-12 method=gear",
          ".tran 0 %gn 0 0.02n" % (NPER_RUN * per), ".end", ""]
    return "\n".join(L)


def crossings(t, y, thr, rising):
    s = (y[:-1] < thr) & (y[1:] >= thr) if rising else (y[:-1] > thr) & (y[1:] <= thr)
    idx = np.nonzero(s)[0]
    return t[idx] + (t[idx + 1] - t[idx]) * (thr - y[idx]) / (y[idx + 1] - y[idx])


def measure(raw, rate: int, v3v0: float, has_bat: bool) -> dict:
    t = P.time_axis(raw)
    v = P.wave(raw, "V(clk)")
    per = 1.0 / (rate * 1e6)
    t0 = t[-1] - NPER_MEAS * per
    m = t >= t0
    tt, vv = t[m], v[m]
    hi, lo = float(vv.max()), float(vv.min())
    sw = hi - lo
    r = crossings(tt, vv, V_THR, True)
    f = crossings(tt, vv, V_THR, False)
    # high pulses: rising crossing to the next falling; low pulses: falling to the next rising
    wh = [float(f[f > a][0] - a) for a in r if (f > a).any()]
    wl = [float(r[r > a][0] - a) for a in f if (r > a).any()]
    wh_ns = float(np.mean(wh)) * 1e9 if wh else float("nan")
    wl_ns = float(np.mean(wl)) * 1e9 if wl else float("nan")
    # 10-90 % and slew at the threshold, rising and falling, first full edge in the window
    lv = lambda p: lo + p * sw
    tr10, tr90 = crossings(tt, vv, lv(0.1), True), crossings(tt, vv, lv(0.9), True)
    tf90, tf10 = crossings(tt, vv, lv(0.9), False), crossings(tt, vv, lv(0.1), False)
    rise = float((tr90[tr90 > tr10[0]][0] - tr10[0]) * 1e9)
    fall = float((tf10[tf10 > tf90[0]][0] - tf90[0]) * 1e9)
    d = 0.1
    sr = (crossings(tt, vv, V_THR + d, True), crossings(tt, vv, V_THR - d, True))
    sf = (crossings(tt, vv, V_THR - d, False), crossings(tt, vv, V_THR + d, False))
    slew_r = 2 * d / float((sr[0][sr[0] > sr[1][0]][0] - sr[1][0]) * 1e9)        # V/ns
    slew_f = 2 * d / float((sf[0][sf[0] > sf[1][0]][0] - sf[1][0]) * 1e9)
    i_adc = np.maximum(P.wave(raw, "I(Dclku)")[m], P.wave(raw, "I(Dclkd)")[m])
    out = {"hi_v": hi, "lo_v": lo, "swing_v": sw, "limit_v": v3v0 + P.ABS_OVER, "over_v": hi - (v3v0 + P.ABS_OVER),
           "under_v": lo - (-P.ABS_OVER), "rise_ns": rise, "fall_ns": fall,
           "pw_high_ns": wh_ns, "pw_low_ns": wl_ns, "duty": wh_ns / (wh_ns + wl_ns), "period_ns": per * 1e9,
           "slew_rise_v_per_ns": slew_r, "slew_fall_v_per_ns": slew_f,
           "adc_clamp_peak_ua": float(i_adc.max() * 1e6),
           "adc_clamp_mean_ua": float(np.trapezoid(np.maximum(P.wave(raw, "I(Dclku)")[m], 0), tt) / (tt[-1] - tt[0]) * 1e6),
           "vih_ok": bool(hi >= VIH_MIN), "vil_ok": bool(lo <= VIL_MAX)}
    if has_bat:
        ib = P.wave(raw, "I(DD9A)")[m]
        out.update(bat_mean_ua=float(np.trapezoid(ib, tt) / (tt[-1] - tt[0]) * 1e6), bat_peak_ma=float(ib.max() * 1e3),
                   bat_min_ua=float(ib.min() * 1e6))
    out["pw_min_ns"] = min(wh_ns, wl_ns)
    out["pw_ok"] = bool(out["pw_min_ns"] >= TMIN_PW_NS)
    return out


def main() -> int:
    quick = "--quick" in sys.argv
    jobs = int(sys.argv[sys.argv.index("--jobs") + 1]) if "--jobs" in sys.argv else 6
    P.setup_wine()
    P.WORK.mkdir(parents=True, exist_ok=True)
    pairs = [p for p in TOL_PAIRS if not quick or p[0] in ("nom", "hi5", "lo5")]
    rates = (40,) if quick else RATES_MSPS
    J = []          # (set, rate, pair, duty, edge, fix, bat)
    for rate in rates:
        for pn, a, b in pairs:
            for fix in FIXES:
                J.append(("main", rate, pn, 0.5, 2.0, fix, "typ"))
            if quick:
                continue
            for duty in (0.45, 0.55):
                J.append(("duty", rate, pn, duty, 2.0, "f3a_bat", "typ"))
            for edge in (1.0, 3.0):
                for fix in ("f3a_bat", "f3a"):
                    J.append(("edge", rate, pn, 0.5, edge, fix, "typ"))
            for bm in ("weak", "strong"):
                J.append(("bat_" + bm, rate, pn, 0.5, 2.0, "f3a_bat", bm))
    sup = {pn: (V3D_NOM * (1 + a), V3V0_NOM * (1 + b)) for pn, a, b in TOL_PAIRS}

    def one(j):
        sname, rate, pn, duty, edge, fix, bm = j
        v3d, v3v0 = sup[pn]
        tag = "clk_%s_%d_%s_d%d_e%d_%s_%s" % (sname, rate, pn, round(duty * 100), round(edge * 10), fix, bm)
        raw, log = P.run(netlist(rate, v3d, v3v0, duty, edge, fix, bm), tag, timeout=240)
        r = measure(raw, rate, v3v0, FIXES[fix]["bat"])
        r.update(set=sname, rate_msps=rate, supply=pn, v3v3d=v3d, v3v0=v3v0, duty_in=duty, edge_in_ns=edge, fix=fix,
                 bat_model=bm if FIXES[fix]["bat"] else None)
        print("%-9s %2d MSPS %-4s %-7s duty %.2f edge %.0f: hi %.3f V (%+.3f over 3V0+0.3) lo %.3f rise %.2f fall %.2f ns "
              "pw %.2f/%.2f duty %.3f clamp %.3g uA%s" % (
                  sname, rate, pn, fix, duty, edge, r["hi_v"], r["over_v"], r["lo_v"], r["rise_ns"], r["fall_ns"],
                  r["pw_high_ns"], r["pw_low_ns"], r["duty"], r["adc_clamp_peak_ua"],
                  (" D9A mean %.3g uA" % r["bat_mean_ua"]) if "bat_mean_ua" in r else ""), flush=True)
        return r

    with ThreadPoolExecutor(max_workers=jobs) as ex:
        rows = list(ex.map(one, J))
    res = {"source": "analysis/15_rx1_powerup/clock_sim.py", "v_thr": V_THR, "pw_min_ns": TMIN_PW_NS,
           "per_min_ns": TPER_MIN_NS, "vih_min": VIH_MIN, "vil_max": VIL_MAX, "ro_ohm": P.RO_U6,
           "fixes": FIXES, "supplies": {k: {"v3v3d": v[0], "v3v0": v[1]} for k, v in sup.items()},
           "bat54c": P.bat_models(), "rows": rows}
    # checks against hand calculations: the divider R997/(R15+RO+R997) sets the high level when no diode conducts
    chk = []
    for r in rows:
        if r["set"] != "main" or r["fix"] != "f3a" or r["supply"] != "nom" or r["rate_msps"] != 20:
            continue
        div = 680.0 / (680.0 + 68.0 + P.RO_U6) * V3D_NOM
        chk.append(("f3a divider high level %.3f V against %.3f V by hand" % (r["hi_v"], div), abs(r["hi_v"] - div) < 0.02))
    for r in rows:
        chk.append(("%s %s %d %s: pulse widths and period add to the period (%.2f ns)" % (r["set"], r["fix"], r["rate_msps"], r["supply"],
                                                                                     r["pw_high_ns"] + r["pw_low_ns"]),
                    abs(r["pw_high_ns"] + r["pw_low_ns"] - r["period_ns"]) < 0.05))
    res["checks"] = [{"what": w, "ok": bool(ok)} for w, ok in chk]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, indent=0, default=float))
    bad = [w for w, ok in chk if not ok]
    for w in bad:
        print("CHECK FAIL", w)
    print("checks: %d pass, %d fail" % (len(chk) - len(bad), len(bad)))
    print("wrote %s (%d LTspice runs)" % (OUT.relative_to(ROOT), P._RUN["n"]))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
