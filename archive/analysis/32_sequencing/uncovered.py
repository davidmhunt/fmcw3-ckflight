"""ana-02 audit: the items the first pass did not cover, each worked by hand here or run on the tree model, with its source.

Hand items (no simulator; `hand()`, printed by default, and checked again in tests/test_sequencing.py):
  usb       USB plugged with 12 V absent: R82 4.7k from J1 VBUS to U33 BCBUS7 with R83 10k to GND. U33 (FT2232H) is powered from
            3V3D only; its CBUS pins are 5 V tolerant (ftdi-ft2232h p.47-48) and state no clamp to VCCIO, so a back-power path
            into 3V3D is not shown by the sheet. The bound if one exists: VBUS / R82 into 3V3D, and the 3V3D load below which
            3V3D would pass 2.625 V with VCCAUX at 0 (DS181 p.8; unbounded time).
  brownout  a dip of 1V0 or a fast power cycle: U50 trips at VIT (TPS3808G09 0.84 V +-1.5 %) before VCCINT falls to its data
            retention level VDRINT 0.75 V (DS181 Table 2), so a dip deep enough to lose the configuration first restarts the
            chain; U50 holds U23 off for td >= 12 ms, during which C97 discharges through R45 || R46 (OUT held at 0 V by the
            load: assumed). The residual shortens the next 1V8 ramp by a bounded amount.
  flash     the configuration flash (U40 W25Q128JV) on 3V3D against the FPGA's power-on reset TPOR (DS181 p.58): the flash is
            ready tVSL after VCC reaches its minimum, long before TPOR ends.
  pa_en     PA_EN (U30.T2) with PUDC_B low (R70 fitted, R69 not): the pull-up of the pad at most IRPU 330 uA into R300 1k.
  inrush    the 12 V plug-in current: a lossless bound sqrt(2 integral(Q dV) / L) from the charge tables of the input node
            (analysis/31_power/sim/hotplug_input.cir), at each assumed cable inductance of ana-12 step 5.
  dip3v8    the 3V8 dip when U25 starts 3V3D: a step to the average charge current against the slew of L6 (33 uH) at the lowest
            input, on the smallest 3V8 capacitance (a bound: the buck's control loop is not modelled).
  bat54     side effects of the BAT54C (F4e): the input pole with its capacitance, the offset its hot leakage gives through the
            49.9 ohm series resistors, and the CLK edge through the 68 / 680 ohm divider (F3a).
Run items (`--runs`, sim image, the tree model of powerup.py; cached per netlist by simcache):
  OVDD (3V3D) above VDD (3V0) of the LTC2292 at 12 V removal and VDD above OVDD at power-up, and 3V0 against U39's input 3V8
  (LP5907 VOUT absolute maximum VIN + 0.3 V, the BAT54C back-power path), over the 8 power corners x IF off / full scale x U39
  nosink / ti x fix none / chosen / all (96 cases) -> sim/uncovered.json.

    ./run --native python3 analysis/32_sequencing/uncovered.py                         the hand items
    ./run --sim-batch python3 -u analysis/32_sequencing/uncovered.py --runs [--jobs N]  the run items -> sim/uncovered.json
"""
from __future__ import annotations

import json
import math
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = HERE / "sim" / "uncovered.json"
HOTPLUG = ROOT / "analysis" / "31_power" / "sim" / "hotplug_input.cir"

# ---- inputs, each with its source -----------------------------------------------------------------------------------------
USB_VBUS_V = (4.75, 5.00, 5.25)        # USB 2.0 VBUS range: ASSUMED (the USB specification is not on file)
R82, R83 = 4.7e3, 10e3                 # netlist: R82 /fpga/usb/USB_5V to Net-(U33-BCBUS7), R83 BCBUS7 to GND
VCCO_MINUS_VCCAUX_V = 2.625            # amd-ds181-artix7-datasheet p.8
VDRINT_V, VDRI_V = 0.75, 1.5           # amd-ds181-artix7-datasheet Table 2 p.3: data retention VCCINT, VCCAUX
U50_VIT_V = (0.84 * 0.985, 0.84 * 1.015)   # ti-tps3808-datasheet p.3 (G09 0.84 V), p.6 (+-1.5 %)
U51_VIT_V = (1.67 * 0.985, 1.67 * 1.015)   # the same, G18 1.67 V
TD_MIN_MS = 12.0                       # ti-tps3808-datasheet p.7, CT open: 12 to 28 ms
R45, R46 = 49.9e3, 18.7e3              # netlist: U23 divider
TPOR_MIN_MS = 10.0                     # amd-ds181-artix7-datasheet p.58: TPOR 10 to 50 ms (50 ms ramp), 10 to 35 ms
FLASH_TVSL_MS = 0.020                  # winbond-w25q128jv p.62: VCC (min) to /CS low, 20 us minimum
FLASH_VCC_MIN_V = 2.7                  # winbond-w25q128jv: VCC 2.7 to 3.6 V
IRPU_MAX_A = 330e-6                    # amd-ds181-artix7-datasheet p.3: pull-up 90 to 330 uA at VIN 0, VCCO 3.3 V
R300 = 1e3                             # netlist: R300 1k /PA_EN to GND
CABLE_L_H = (0.5e-6, 1.0e-6, 2.0e-6)   # ana-12 step 5 assumed cable inductances (analysis/31_power/sim/hotplug_ltspice.json)
CABLE_R_OHM = (0.03, 0.1, 0.2, 0.4)    # the same file: assumed cable and contact resistances (the current is under Vin / R too)
VIN_PLUG_V = 12.6                      # the adapter at its high end, as ana-12
CON2_A = 5.0                           # parts/final_parts.csv: CON2 PJ-102AH 5 A continuous; no pulse rating on file
L6_H = 33e-6                           # netlist: L6 33u (U18 SW to /3V8)
VIN_MIN_V, V3V8 = 11.4, 3.8            # 12 V low end of the corner set; the 3V8 rail
BAT_CD_F = 10e-12                      # nexperia-bat54-datasheet p.3: Cd 10 pF max at VR 1 V
BAT_IR_HOT_A = {25: 0.3e-6, 85: 20e-6, 125: 200e-6}   # nexperia-bat54-datasheet Fig. 2, typical IR near VR 1.5 V (read off)
R_AIN, C_AIN_SHUNT, C_AIN_DIFF = 49.9, 100e-12, 100e-12   # netlist: R97/R99 49.9, C163/C165 100 pF to GND, C164 100 pF diff
ADC_C_IN = 4e-12                       # adi-ltc2293-2292-2291-datasheet: analog input 4 pF (limits.LTC2292 c_ain_f)
ADC_LSB_V = 2.0 / 4096                 # 2 V p-p differential, 12 bits
R15_NEW, R309_NEW, CLK_C_IN = 68.0, 680.0, 3e-12       # F3a; LTC2292 logic input 3 pF
CLK_PW_MIN_NS = 5.0                    # adi-ltc2293-2292-2291-datasheet: CLK high time 5 ns minimum (duty stabilizer on)


def facts() -> dict:
    d = json.loads((HERE / "sim" / "facts.json").read_text())
    d = d.get("facts", d)
    return {k: (v["value"] if isinstance(v, dict) else v) for k, v in d.items()}


def q_tables(path: Path = HOTPLUG):
    """(name, [(v, q)...]) of each charge-table capacitor, and the sum of the linear ones (F), from the ana-01 netlist."""
    tabs, lin = [], 0.0
    for ln in path.read_text().splitlines():
        m = re.match(r"^(C\w+)\s+node\s+0\s+Q=table\(x,([^)]*)\)", ln)
        if m:
            xs = [float(x) for x in m.group(2).split(",")]
            tabs.append((m.group(1), list(zip(xs[0::2], xs[1::2]))))
            continue
        m = re.match(r"^(C\w+)\s+node\s+0\s+([0-9.eE+-]+)\s*$", ln)
        if m:
            lin += float(m.group(2))
    return tabs, lin


def int_q_dv(pts, v_end: float) -> float:
    """Integral of Q(v) dv from 0 to v_end, Q piecewise linear (exact trapezoids), J."""
    tot = 0.0
    for (v0, q0), (v1, q1) in zip(pts, pts[1:]):
        if v0 >= v_end:
            break
        hi = min(v1, v_end)
        qh = q0 + (q1 - q0) * (hi - v0) / (v1 - v0)
        tot += 0.5 * (q0 + qh) * (hi - v0)
    return tot


def hand() -> dict:
    F = facts()
    out = {}
    # USB with 12 V absent
    rth = R82 * R83 / (R82 + R83)
    vth = [v * R83 / (R82 + R83) for v in USB_VBUS_V]
    out["usb"] = {"rth_ohm": rth, "vth_v": vth, "i_into_3v3d_max_ma": max(USB_VBUS_V) / R82 * 1e3,
                  "load_below_which_3v3d_passes_2v625_ma": [(v - VCCO_MINUS_VCCAUX_V) / rth * 1e3 for v in vth],
                  "basis": "VBUS 4.75 to 5.25 V assumed; FT2232H CBUS 5 V tolerant, no clamp to VCCIO stated (p.47-48)"}
    # brown-out and fast cycling
    inp = json.loads((HERE / "sim" / "startup_inputs.json").read_text())
    u23 = inp["ldo_adj"]["U23"]
    c97_max = u23["cbyp"]["max_f"]
    vc_max = max(c["vf"] - c["vref"] for c in u23["corners"].values() if isinstance(c, dict) and "vf" in c)
    tau = c97_max * (R45 * R46 / (R45 + R46))
    v_res = vc_max * math.exp(-TD_MIN_MS * 1e-3 / tau)
    typ = u23["corners"]["typ"]
    vf, vref, vnom = typ["vf"], typ["vref"], u23["vnom_v"]
    full = math.log((vf - vref) / (vf - 0.9 * vnom))
    short = math.log((vf - vref - v_res) / (vf - 0.9 * vnom))
    out["brownout"] = {"u50_vit_min_v": U50_VIT_V[0], "vdrint_v": VDRINT_V, "u50_above_vdrint_v": U50_VIT_V[0] - VDRINT_V,
                       "u51_vit_min_v": U51_VIT_V[0], "vdri_v": VDRI_V, "u51_above_vdri_v": U51_VIT_V[0] - VDRI_V,
                       "c97_max_nf": c97_max * 1e9, "vc97_max_v": vc_max, "tau_ms": tau * 1e3, "td_min_ms": TD_MIN_MS,
                       "v_residual_v": v_res, "ramp_shorter_pct": (1 - short / full) * 100,
                       "ramp_1v8_lo_after_ms": F["ramp_1v8_none_lo_ms"] * short / full}
    # flash against TPOR
    ready = F["ramp_3v3d_none_hi_ms"] + FLASH_TVSL_MS
    out["flash"] = {"ready_after_3v3d_start_ms": ready, "tpor_min_ms": TPOR_MIN_MS, "margin_ms": TPOR_MIN_MS - ready}
    # PA_EN with the pad pull-up
    out["pa_en"] = {"v_max": IRPU_MAX_A * R300}
    # inrush lossless bound
    tabs, lin = q_tables()
    e = sum(int_q_dv(p, VIN_PLUG_V) for _, p in tabs) + 0.5 * lin * VIN_PLUG_V ** 2
    out["inrush"] = {"n_tables": len(tabs), "c_linear_f": lin, "int_q_dv_j": e,
                     "i_peak_bound_a": {"%.1f uH" % (L * 1e6): math.sqrt(2 * e / L) for L in CABLE_L_H},
                     "i_peak_resistive_bound_a": {"%.2f ohm" % r: VIN_PLUG_V / r for r in CABLE_R_OHM}, "con2_a": CON2_A}
    # 3V8 dip at the start of U25 (3V3D)
    c3d_max = max(r["c_uF"] for r in json.loads((HERE / "sim" / "timing.json").read_text())["ramp_3v3d"]["cases"].values()) * 1e-6
    t3 = json.loads((HERE / "sim" / "timing.json").read_text())["ramp_3v3d"]["cases"]["max"]
    i_avg = c3d_max * (2.97 - 0.033) / (t3["ramp_ms"] * 1e-3) + t3["load_a"]
    slew = (VIN_MIN_V - V3V8) / L6_H
    t_r = i_avg / slew
    c3v8_min = min(rr["uF"]["min"] for k, rr in inp["rails"].items() if k == "3V8") * 1e-6
    out["dip3v8"] = {"i_avg_a": i_avg, "slew_a_per_us": slew * 1e-6, "t_slew_us": t_r * 1e6, "q_deficit_uc": 0.5 * i_avg * t_r * 1e6,
                     "c3v8_min_uf": c3v8_min * 1e6, "dip_bound_v": 0.5 * i_avg * t_r / c3v8_min}
    # BAT54C side effects
    c_tot = C_AIN_SHUNT + ADC_C_IN
    f_dm = lambda add: 1 / (2 * math.pi * (2 * R_AIN) * (C_AIN_DIFF + (c_tot + add) / 2))
    f_cm = lambda add: 1 / (2 * math.pi * R_AIN * (c_tot + add))
    out["bat54"] = {"f_dm_mhz": f_dm(0) / 1e6, "f_dm_with_mhz": f_dm(BAT_CD_F) / 1e6, "f_cm_mhz": f_cm(0) / 1e6,
                    "f_cm_with_mhz": f_cm(BAT_CD_F) / 1e6,
                    "leak_offset_mv": {t: i * R_AIN * 1e3 for t, i in BAT_IR_HOT_A.items()}, "lsb_mv": ADC_LSB_V * 1e3,
                    "clk_rc_ns": (R15_NEW * R309_NEW / (R15_NEW + R309_NEW)) * (CLK_C_IN + BAT_CD_F) * 1e9,
                    "clk_pw_min_ns": CLK_PW_MIN_NS}
    return out


# ---- run items ------------------------------------------------------------------------------------------------------------
def metrics(t, v3v0, v3v3d, v3v8, t_off_s: float) -> dict:
    import numpy as np
    dt = np.diff(t, prepend=t[0])
    up, dn = t < t_off_s, t >= t_off_s
    d = v3v3d - v3v0
    return {"ovdd_minus_vdd_down_max_v": float(d[dn].max()), "ovdd_above_vdd_05_down_ms": float(dt[dn][d[dn] > 0.5].sum() * 1e3),
            "ovdd_above_vdd_03_down_ms": float(dt[dn][d[dn] > 0.3].sum() * 1e3),
            "vdd_minus_ovdd_up_max_v": float((-d[up]).max()),
            "ovdd_minus_vdd_steady_v": float(np.interp(t_off_s - 1e-3, t, d)),
            "v3v0_minus_v3v8_max_v": float((v3v0 - v3v8).max())}


def runs(jobs: int = 3) -> int:
    sys.path.insert(0, str(HERE))
    os.environ.setdefault("RX1_PU_WORK", "/tmp/ana02_sequencing_sim")
    import numpy as np
    import powerup as PU
    import simcache
    nl, inp, vcm_c, v = PU.build_inputs()
    loads, ia, fit = PU.load_table(nl), PU.avdd_ma(), PU.P.fit_ld39200()
    amp_fs = PU.amp_fs_v(v)
    J = [("%s_%s_%s_%s" % (nm, ifn, mode, fx), PU.params(**kw, if_amp=amp, u39=mode, fix=fx))
         for nm, kw in PU.corners() for ifn, amp in (("if0", 0.0), ("iffs", amp_fs))
         for mode in ("nosink", "ti") for fx in ("none", "chosen", "all")]

    def one(job):
        tag, p = job
        text = PU.netlist(p, loads, fit, inp, ia, v, vcm_c)[0]
        sim = simcache.run(text, None, ton_us=p["ton"], timeout=p["timeout_s"])
        low = {k.lower(): np.asarray(x, dtype=float) for k, x in sim.items() if k not in ("log_warn", "meas")}
        m = metrics(np.abs(low["t"]), low["v(v3v0)"], low["v(v3v3d)"], low["v(v3v8)"], p["t_off"] * 1e-3)
        print("%-36s OVDD-VDD down %.3f V (%.2f ms > 0.5 V) | 3V0-3V8 %+.3f V" % (
            tag, m["ovdd_minus_vdd_down_max_v"], m["ovdd_above_vdd_05_down_ms"], m["v3v0_minus_v3v8_max_v"]), flush=True)
        return tag, m

    done = dict(simcache.pmap(one, J, max(1, min(simcache.MAX_JOBS, jobs))))
    worst = {}
    for fx in ("none", "chosen", "all"):
        rows = [m for t, m in done.items() if t.endswith("_" + fx)]
        worst[fx] = {"cases": len(rows), **{k: (min if k == "ovdd_minus_vdd_steady_v" else max)(r[k] for r in rows) for k in rows[0]}}
    OUT.write_text(json.dumps({"source": "analysis/32_sequencing/uncovered.py --runs (powerup.py tree model, simcache)",
                               "lp5907_vout_abs_max": "VIN + 0.3 V (ti-lp5907-datasheet p.4, note 2)",
                               "ltc2292_abs_max_header": "OVDD = VDD (Notes 1, 2), adi-ltc2293-2292-2291-datasheet p.2",
                               "worst": worst, "cases": done}, indent=1, sort_keys=True) + "\n")
    print("wrote %s: %d cases; %s" % (OUT.relative_to(ROOT), len(done), simcache.summary()))
    return 0


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--runs" in argv:
        jobs = int(argv[argv.index("--jobs") + 1]) if "--jobs" in argv else 3
        return runs(jobs)
    print(json.dumps(hand(), indent=1, default=float))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
