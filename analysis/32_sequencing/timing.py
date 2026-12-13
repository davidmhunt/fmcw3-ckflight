"""ana-02 audit: the analytic pre-screen of the power-up order, printed before LTspice confirms it.

Every time of the sequence follows from a few equations, so they are worked here first, for any corner, in well under a
second, and LTspice (powerup.py) then confirms them on the whole tree; `agreement()` compares the two on every simulated case.

  12 V        rises linearly in tr12 (seqdata.TR12_MS, assumed 1 ms); every later time shifts by tr12 x UVLO / 12 V.
  bucks       U17 (1V0), U18 (3V8), U19 (5V6) start at the UVLO rising threshold and ramp their reference linearly over tSS
              (LMR51420 p.5): V(t) = VSET (t - t_uvlo) / tSS. The current limit (2.7 A minimum) charges the largest rail
              capacitance faster than the slowest soft start, so it never sets the ramp (checked here).
  U50, U51    TPS3808: RESET releases td after SENSE passes VIT + VHYS (p.3, p.6, p.7), plus the 20 us SENSE delay.
  LD39200     the reference rises as Figure 23 (p.13, delay td then tau), ADJ follows it, and the bypass capacitor CBYP from OUT
              to ADJ charges through R1:  CBYP dVc/dt + Vc / R1 = VADJ / R2 + IADJ,  VOUT = VADJ + Vc (integrated
              numerically here; with the reference settled it is startup.t_to_level, the closed form).
  U25         the fixed LD39200 (no CBYP): the reference of Figure 23, the output current limited to ISC (3.5 A typical, the only
              figure) less the load, into the rail capacitance.

The extra checks of the audit, each with its number, limit and source:
  u51_margin     the lowest final 1V8 (startup.adj_corners vf_min, every sign combination) against the highest U51 release
                 level VIT max x (1 + VHYS max) = 1.67 x 1.015 x 1.025 V: if it is below, 3V3D never comes up (A2).
  ramp_3v3d      the GND-to-90 % time of 3V3D (P23) from Figure 23 and the current limit, with the power-on currents (A3, A5).
  poweron        DS181 Table 6 power-on currents on 1V0, 1V8 and 3V3D: the extra charge time they cause (A5).
  wall_off       a 12 V that falls slowly when the adapter is unplugged (its bulk capacitance assumed, seqdata.ADAPTER_C_UF):
                 how long the bucks run in dropout (DMAX 98 %, p.6) before U18 stops at its falling UVLO (A6).
  adj_below_gnd  at turn-off CBYP holds VOUT - VADJ, so ADJ is pulled below ground as VOUT falls; the depth without a clamp
                 and the current an ESD clamp would carry (the -0.3 V absolute minimum of ADJ, LD39200 p.5) (A7).

    ./run --native python3 analysis/32_sequencing/timing.py            prints the pre-screen, writes sim/timing.json
    ./run --native python3 analysis/32_sequencing/timing.py --check    compares with the stored file
"""
from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import whatif  # noqa: E402

os.environ.setdefault("RX1_PU_WORK", "/tmp/ana02_sequencing_sim")
sys.path.insert(0, str(HERE))
import powerup_sim as P  # noqa: E402
import seqdata as D  # noqa: E402
import startup as S  # noqa: E402

DATA = whatif.data_dir(HERE)
OUT = DATA / "sim" / "timing.json"
VIT50, VIT51 = D.TPS38_VIT["G09"], D.TPS38_VIT["G18"]
TSR = D.TPS38_TSR_US * 1e-6
DT = 2e-6                                   # integration step, s


def vit_rel(vit, end):
    """(release level) of a TPS3808 at the end "lo" / "typ" / "hi" of its threshold and hysteresis (p.6)."""
    k = {"lo": -1, "typ": 0, "hi": 1}[end]
    return vit * (1 + k * D.TPS38_VIT_TOL) * (1 + D.TPS38_HYS[1 + k])


def corner(name="typ", **kw) -> dict:
    """One analytic corner. Keys: tss17, tss18 (ms), uvr (V), tr12 (ms), td50, td51 (ms), sup50, sup51 (lo / typ / hi), adj
    (startup corner per adjustable LD39200: typ / fast / slow / vf_min / vf_max), capk (min / typ / max), pon (power-on
    currents on), von (LD39200 EN threshold, V), vin12 (V)."""
    c = dict(name=name, tss17=D.LMR_TSS_MS[1], tss18=D.LMR_TSS_MS[1], uvr=D.LMR_UVLO_R[0], tr12=D.TR12_MS,
             td50=D.TPS38_TD_MS[1], td51=D.TPS38_TD_MS[1], sup50="typ", sup51="typ", adj="typ", capk="typ", pon=False,
             von=P.EN_VIL, vin12=12.0, case=S.HEADLINE_CASE)
    c.update(kw)
    return c


def corners_of_powerup() -> dict:
    """The corners of powerup.corners() in this module's terms (the same names)."""
    out = {}
    for nm, kw in P.power_cases():
        fast = nm.endswith("f")
        out[nm] = corner(nm, tss17=kw["tss17"], tss18=kw["tss18"], uvr=kw["uvr"], von=kw["von"],
                         adj="fast" if fast else "slow", capk="min" if fast else "max")
    return out


def loads_a(pon: bool) -> dict:
    import powerup as PU
    ld = PU.load_table()
    if pon:
        ld = dict(ld)
        ld["1V0"] += (D.FPGA_ICCINT_ON + D.FPGA_ICCBRAM_ON) * 1e-3
        ld["1V8"] += D.FPGA_ICCAUX_ON * 1e-3
        ld["3V3D"] += D.FPGA_ICCO_ON * D.FPGA_VCCO_BANKS * 1e-3
    return ld


def ldo_ramp(t0, cc: dict, vnom: float, vin: float, cout_f: float, iload: float, fit: dict, byp=True, t_end=0.25, isc=None):
    """Output of one LD39200 enabled at t0 (s): time axis and VOUT. cc = startup corner (r1, r2, vref, iadj, c). Without a
    bypass capacitor the output follows Figure 23 unless the current limit `isc` (default the sheet's typical ISC) binds."""
    n = int(t_end / DT)
    t = t0 + np.arange(n) * DT
    td, tau = fit["td_us"] * 1e-6, fit["tau_us"] * 1e-6
    x = np.clip(t - t0 - td, 0, None)
    ref = 1 - np.exp(-x / tau)
    v = np.zeros(n)
    if byp:
        vc = 0.0
        vadj = cc["vref"] * ref
        for i in range(1, n):
            vc += DT * ((vadj[i - 1] / cc["r2"] + cc["iadj"]) - vc / cc["r1"]) / cc["c"]
            v[i] = min(vadj[i] + vc, vin - D.LD_VDO["max"])
    else:
        isc = D.LD_ISC if isc is None else isc
        tgt = vnom * ref
        for i in range(1, n):
            dv = min(tgt[i] - v[i - 1], DT * max(isc - iload * v[i - 1] / vnom, 0.0) / cout_f)
            v[i] = v[i - 1] + max(dv, 0.0) if tgt[i] > v[i - 1] else tgt[i]
    return t, v


def cross(t, v, level):
    i = np.nonzero(v >= level)[0]
    if not len(i):
        return None
    k = int(i[0])
    if k == 0:
        return float(t[0])
    return float(t[k - 1] + (t[k] - t[k - 1]) * (level - v[k - 1]) / (v[k] - v[k - 1]))


def sequence(c: dict, inp=None, fit=None) -> dict:
    """The times (ms) of one corner: rails' 1 % and 90 % points, the enables, the ramps DS181 judges, the order."""
    inp = inp or S.load_inputs()
    fit = fit or P.fit_ld39200()
    ld = loads_a(c["pon"])
    caps = S.rail_caps_uF(inp, c["capk"])
    t_uv = c["tr12"] * 1e-3 * c["uvr"] / c["vin12"]
    nom = S.NOM
    buck = lambda rail, tss, lvl: t_uv + tss * 1e-3 * lvl / nom[rail]
    r = {"t_uvlo_ms": t_uv * 1e3, "t_up01_ms": {}, "t_up90_ms": {}}
    for rail, tss in (("1V0", c["tss17"]), ("3V8", c["tss18"]), ("5V6", c["tss18"])):
        r["t_up01_ms"][rail] = buck(rail, tss, 0.01 * nom[rail]) * 1e3
        r["t_up90_ms"][rail] = buck(rail, tss, 0.9 * nom[rail]) * 1e3
    # current limit check: the slowest a buck can charge its largest capacitance
    r["buck_ilim_ramp_ms"] = {rl: caps[rl] * 1e-6 * nom[rl] / (D.LMR_ILIM["min"] - ld[rl]) * 1e3 for rl in ("1V0", "3V8", "5V6")}
    # U50 releases U23
    t50 = buck("1V0", c["tss17"], vit_rel(VIT50, c["sup50"])) + TSR + c["td50"] * 1e-3
    t_en23 = max(t50, buck("3V8", c["tss18"], c["von"]))
    r["t_u23_en_ms"] = t_en23 * 1e3
    rec = inp["ldo_adj"]["U23"]
    cc = rec["corners"][c["adj"]] if c["adj"] in rec["corners"] else rec["by_case"][c["case"]][c["adj"]]
    t, v = ldo_ramp(t_en23, cc, 1.8, nom["3V8"], caps["1V8"] * 1e-6, ld["1V8"], fit)
    r["t_up01_ms"]["1V8"] = (cross(t, v, 0.018) or math.nan) * 1e3
    r["t_up90_ms"]["1V8"] = (cross(t, v, 1.62) or math.nan) * 1e3
    rel51 = vit_rel(VIT51, c["sup51"])
    t51 = cross(t, v, rel51)
    r["v1v8_final_v"] = float(v[-1])
    r["u51_release_v"] = rel51
    if t51 is None:
        r["t_u25_en_ms"] = None
        r["t_up01_ms"]["3V3D"] = r["t_up90_ms"]["3V3D"] = None
    else:
        t_en25 = t51 + TSR + c["td51"] * 1e-3
        r["t_u25_en_ms"] = t_en25 * 1e3
        t3, v3 = ldo_ramp(t_en25, None, 3.3, nom["3V8"], caps["3V3D"] * 1e-6, ld["3V3D"], fit, byp=False, t_end=0.004)
        r["t_up01_ms"]["3V3D"] = cross(t3, v3, 0.033) * 1e3
        r["t_up90_ms"]["3V3D"] = cross(t3, v3, 2.97) * 1e3
    for reg, rail, rin, tss in (("U24", "3V3A", "3V8", c["tss18"]), ("U22", "5V", "5V6", c["tss18"])):
        rc = inp["ldo_adj"][reg]
        cc2 = rc["corners"][c["adj"]] if c["adj"] in rc["corners"] else rc["by_case"][c["case"]][c["adj"]]
        t_en = buck(rin, tss, max(c["von"], 1.25))
        t2, v2 = ldo_ramp(t_en, cc2, nom[rail], nom[rin], caps[rail] * 1e-6, ld[rail], fit, t_end=0.12)
        r["t_up01_ms"][rail] = cross(t2, v2, 0.01 * nom[rail]) * 1e3
        r["t_up90_ms"][rail] = (cross(t2, v2, 0.9 * nom[rail]) or math.nan) * 1e3
    r["ramp_ms"] = {rl: (r["t_up90_ms"][rl] - r["t_up01_ms"][rl]) if r["t_up90_ms"].get(rl) is not None else None
                    for rl in ("1V0", "1V8", "3V3D", "3V3A", "5V")}
    up = r["t_up90_ms"]
    r["order_ok"] = bool(up["3V3D"] is not None and up["1V0"] < up["1V8"] < up["3V3D"])
    r["corner"] = {k: v for k, v in c.items()}
    return r


# ---- the audit's extra checks --------------------------------------------------------------------------------------------
def u51_margin(inp=None) -> dict:
    """Lowest final 1V8 over every sign combination, per temperature case, with and without IADJ, against the highest U51
    release level (VIT max x (1 + VHYS max)); and the release time it gives at the slow corner of each case."""
    inp = inp or S.load_inputs()
    rec = inp["ldo_adj"]["U23"]
    rel = vit_rel(VIT51, "hi")
    out = {"release_max_v": rel, "source": "ti-tps3808-datasheet p.3 (VIT 1.67 V), p.6 (+-1.5 %, VHYS 2.5 % max)", "cases": {}}
    for case, k in rec["by_case"].items():
        vmin = k["vf_min"]
        no_iadj = vmin["vf"] - vmin["iadj"] * vmin["r1"]
        out["cases"][case] = {"vf_min_v": vmin["vf"], "vf_min_no_iadj_v": no_iadj, "margin_mv": (vmin["vf"] - rel) * 1e3,
                              "margin_no_iadj_mv": (no_iadj - rel) * 1e3, "signs": vmin["signs"], "board": vmin["board"],
                              "t1_c": vmin["t1_c"], "t2_c": vmin["t2_c"],
                              "comes_up": bool(vmin["vf"] > rel), "comes_up_no_iadj": bool(no_iadj > rel)}
    return out


def u50_release() -> dict:
    """The highest U50 (TPS3808G09) release level, VIT max x (1 + VHYS max) = 0.84 V x 1.015 x 1.025 (ti-tps3808-datasheet
    p.3, p.6: VIT +-1.5 %, VHYS 2.5 % maximum for the fixed versions), worked as for U51 (2026-12-13 audit A3: the limit was
    typed as 0.84 x 1.015 x 1.015)."""
    return {"release_max_v": vit_rel(VIT50, "hi"), "vit_v": VIT50, "vit_tol": D.TPS38_VIT_TOL, "hys_max": D.TPS38_HYS[2],
            "source": "ti-tps3808-datasheet p.3 (VIT 0.84 V), p.6 (+-1.5 %, VHYS 2.5 % max)"}


def ramp_3v3d(inp=None, fit=None) -> dict:
    """P23: the GND-to-90 % time of 3V3D (DS181 Table 7, 0.2 ms minimum) at each rail capacitance, with and without the
    power-on currents. Figure 23 is typical (no spread on the sheet) and ISC is typical (3.5 A, no minimum)."""
    inp = inp or S.load_inputs()
    fit = fit or P.fit_ld39200()
    out = {"limit_ms": [0.2, 50.0], "limit_source": "amd-ds181-artix7-datasheet p.9 Table 7", "cases": {}}
    for capk in ("min", "typ", "max"):
        for pon in (False, True):
            ld = loads_a(pon)
            cf = S.rail_caps_uF(inp, capk)["3V3D"] * 1e-6
            t, v = ldo_ramp(0.0, None, 3.3, 3.81, cf, ld["3V3D"], fit, byp=False, t_end=0.004)
            t01, t90 = cross(t, v, 0.033), cross(t, v, 2.97)
            # the same ramp with no current limit, and where the limit binds: Figure 23's curve starts at its steepest, so the
            # charging current C x 3.3 V / tau briefly exceeds ISC minus the load; the output lags the curve for that time only
            tn, vn = ldo_ramp(0.0, None, 3.3, 3.81, cf, ld["3V3D"], fit, byp=False, t_end=0.004, isc=float("inf"))
            tgt = 3.3 * (1 - np.exp(-np.clip(tn - fit["td_us"] * 1e-6, 0, None) / (fit["tau_us"] * 1e-6)))
            lag = v < tgt - 1e-4
            out["cases"]["%s%s" % (capk, "_pon" if pon else "")] = {
                "c_uF": cf * 1e6, "load_a": ld["3V3D"], "t01_ms": t01 * 1e3, "t90_ms": t90 * 1e3,
                "ramp_ms": (t90 - t01) * 1e3, "ilim_floor_ms": cf * 2.97 / (D.LD_ISC - ld["3V3D"]) * 1e3,
                "i_cap_peak_a": cf * 3.3 / (fit["tau_us"] * 1e-6), "i_avail_a": D.LD_ISC - ld["3V3D"],
                "t_ilim_binds_ms": float(lag.sum()) * DT * 1e3,
                "ramp_no_ilim_ms": (cross(tn, vn, 2.97) - cross(tn, vn, 0.033)) * 1e3}
    return out


def poweron(inp=None) -> dict:
    """DS181 Table 6 (p.8): the extra current each FPGA supply needs during power-on, and what it costs in ramp time."""
    inp = inp or S.load_inputs()
    base, pon = loads_a(False), loads_a(True)
    out = {"source": "amd-ds181-artix7-datasheet p.8 Table 6 (XC7A100T); VCCO banks: amd-ug475 p.38",
           "extra_ma": {"1V0": (D.FPGA_ICCINT_ON + D.FPGA_ICCBRAM_ON), "1V8": D.FPGA_ICCAUX_ON,
                        "3V3D": D.FPGA_ICCO_ON * D.FPGA_VCCO_BANKS}, "rails": {}}
    for rail, isrc in (("1V0", D.LMR_ILIM["min"]),("1V8", D.LD_ISC), ("3V3D", D.LD_ISC)):
        out["rails"][rail] = {"load_a": base[rail], "load_pon_a": pon[rail], "source_limit_a": isrc,
                              "headroom_a": isrc - pon[rail]}
    return out


def wall_off(inp=None) -> dict:
    """A 12 V that decays when the adapter is unplugged: its bulk capacitance (assumed) and the board's discharge at constant
    power. The bucks follow DMAX x VIN in dropout; U18 (3V8) stops at its falling UVLO (3.35 V min, 3.58 V typ, p.5)."""
    inp = inp or S.load_inputs()
    ld = loads_a(False)
    nom = S.NOM
    eff = 0.9
    # each buck carries its own rail's load and the regulators it feeds (an LDO draws its output current from its input)
    i_buck = {"1V0": ld["1V0"], "3V8": ld["3V8"] + sum(ld[r] for r in ("1V8", "3V3D", "3V3A", "3V0", "3V0RF")),
              "5V6": ld["5V6"] + ld["5V"]}
    p_out = sum(i_buck[r] * nom[r] for r in i_buck)
    p_in = p_out / eff + ld["12V"] * 12.0 + ld["10V"] * 12.0
    c = (D.ADAPTER_C_UF + inp["rails"]["12V"]["uF"]["typ"]) * 1e-6
    t_v = lambda v: c * (12.0 ** 2 - v ** 2) / (2 * p_in)
    v_drop_3v8 = nom["3V8"] / D.LMR_DMAX                  # 12 V at which U18 leaves regulation
    out = {"adapter_c_uF": D.ADAPTER_C_UF, "assumed": D.ASSUMED["ADAPTER_C_UF"], "p_in_w": p_in,
           "t_3v8_dropout_ms": t_v(v_drop_3v8) * 1e3, "t_uvlo_typ_ms": t_v(D.LMR_UVLO_F[1]) * 1e3,
           "t_uvlo_min_ms": t_v(D.LMR_UVLO_F[0]) * 1e3,
           "v3v8_at_uvlo_min_v": D.LMR_DMAX * D.LMR_UVLO_F[0],
           "v1v8_at_uvlo_min_v": min(1.8, D.LMR_DMAX * D.LMR_UVLO_F[0] - D.LD_VDO["max"]),
           "note": "while 12 V falls from 3.88 V to the UVLO, 3V8 follows 0.98 x VIN, so 1V8 (U23, dropout 0.25 V max) and 3V3D "
                   "(U25) fall with it before the bucks stop: the order at turn-off is set by the dropouts, not by the supervisors"}
    return out


def adj_below_gnd(inp=None, fall=None) -> dict:
    """At turn-off the output falls at dV/dt = I / C (rail load over rail capacitance, the regulator off); CBYP pulls ADJ down by
    the same step less what R1 and R2 discharge. Without a clamp: the minimum of VADJ (integrated); with a clamp at about
    -0.6 V the peak current is CBYP x dV/dt. `fall` gives the measured fall rate per regulator (V/ms) when LTspice has it."""
    inp = inp or S.load_inputs()
    ld = loads_a(False)
    out = {"limit_v": D.LD_VADJ_ABS[0], "limit_source": "st-ld39200-datasheet p.5 Table 3 (VADJ -0.3 to 2 V)",
           "clamp_current_rating": None, "regs": {}}
    for reg, rec in inp["ldo_adj"].items():
        rail = rec["rail"]
        cc = rec["corners"]["typ"]
        cout = inp["rails"][rail]["uF"]["typ"] * 1e-6
        rate = (fall or {}).get(reg) or ld[rail] / cout * 1e-3          # V/ms
        vf = rec["vnom_v"]
        tfall = vf / rate * 1e-3
        n = 4000
        dt = 3 * tfall / n
        vc, vmin = vf - cc["vref"], 0.0
        for i in range(n):
            vout = max(vf - rate * 1e3 * i * dt, 0.0)
            # node ADJ: CBYP charge vc, R1 from out, R2 to GND; vadj = vout - vc
            vadj = vout - vc
            i_r1 = (vout - vadj) / cc["r1"]
            i_r2 = vadj / cc["r2"]
            # the capacitor current equals what leaves ADJ through R2 minus what comes in through R1
            # KCL at ADJ: CBYP dVc/dt + Vc / R1 = VADJ / R2 (the regulator off, IADJ neglected)
            vc += dt * (i_r2 - i_r1) / cc["c"]
            vmin = min(vmin, vadj)
        out["regs"][reg] = {"rail": rail, "cbyp_nF": cc["c"] * 1e9, "fall_v_per_ms": rate, "vadj_min_noclamp_v": vmin,
                            "i_clamp_peak_ma": cc["c"] * rate * 1e3 * 1e3, "below_limit": bool(vmin < D.LD_VADJ_ABS[0])}
    return out


def agreement(pu=None) -> dict:
    """Analytic against LTspice on every main-set case of sim/powerup.json: the largest difference of t90 per rail, ms."""
    p = DATA / "sim" / "powerup.json"
    if pu is None:
        if not p.exists():
            return {}
        pu = json.loads(p.read_text())
    inp, fit = S.load_inputs(), P.fit_ld39200()
    cs = corners_of_powerup()
    worst = {}
    rows = []
    for tag, s in pu["sets"].get("main", {}).items():
        nm = tag.split("_if")[0]
        if nm not in cs or not tag.endswith("_none") or "_if0_" not in tag:
            continue
        a = sequence(cs[nm], inp, fit)
        for rail in ("1V0", "1V8", "3V3D", "3V3A"):
            x, y = a["t_up90_ms"].get(rail), s["t_up90_ms"].get(rail)
            if x is None or y is None:
                continue
            d = x - y
            rows.append((tag, rail, x, y))
            if abs(d) > abs(worst.get(rail, 0.0)):
                worst[rail] = d
    return {"max_diff_ms": worst, "n_cases": len({r[0] for r in rows}),
            "rows": [dict(tag=t, rail=r, analytic_ms=x, ltspice_ms=y) for t, r, x, y in rows]}


def compute() -> dict:
    inp, fit = S.load_inputs(), P.fit_ld39200()
    cs = corners_of_powerup()
    res = {"source": "analysis/32_sequencing/timing.py", "corners": {nm: sequence(c, inp, fit) for nm, c in cs.items()}}
    ext = {"latest": corner("latest", tss17=D.LMR_TSS_MS[2], tss18=D.LMR_TSS_MS[2], uvr=D.LMR_UVLO_R[1], tr12=D.TR12_MS,
                            td50=D.TPS38_TD_MS[2], td51=D.TPS38_TD_MS[2], sup50="hi", sup51="hi", adj="slow", capk="max",
                            von=P.EN_VIH, pon=True),
           "earliest": corner("earliest", tss17=D.LMR_TSS_MS[0], tss18=D.LMR_TSS_MS[0], td50=D.TPS38_TD_MS[0],
                              td51=D.TPS38_TD_MS[0], sup50="lo", sup51="lo", adj="fast", capk="min"),
           "vf_min": corner("vf_min", adj="vf_min", sup51="hi", td51=D.TPS38_TD_MS[2])}
    res["extremes"] = {k: sequence(c, inp, fit) for k, c in ext.items()}
    res["u51_margin"] = u51_margin(inp)
    res["u50_release"] = u50_release()
    res["ramp_3v3d"] = ramp_3v3d(inp, fit)
    res["poweron"] = poweron(inp)
    res["wall_off"] = wall_off(inp)
    res["adj_below_gnd"] = adj_below_gnd(inp)
    res["u23_t90_by_case_ms"] = {c: {e: v * 1e3 for e, v in d.items()} for c, d in inp["ldo_adj"]["U23"]["t90_by_case_s"].items()}
    res["u23_typ_t90_ms"] = inp["ldo_adj"]["U23"]["t90_s"]["typ"] * 1e3
    res["agreement"] = agreement()
    return res


def show(r: dict) -> None:
    print("analytic pre-screen (timing.py): 90 % times, ms; ramp = 1 % to 90 % (DS181 Table 7, 0.2 to 50 ms)")
    print("%-18s %7s %7s %7s %7s %8s %8s %6s %6s" % ("corner", "1V0", "1V8", "3V3D", "3V3A", "U23 EN", "U25 EN",
                                                   "r1V8", "r3V3D"))
    rows = list(r["corners"].items()) + list(r["extremes"].items())
    f = lambda x: "  never" if x is None else "%7.2f" % x
    for nm, a in rows:
        u = a["t_up90_ms"]
        print("%-18s %s %s %s %s %s %s %6s %6s" % (nm, f(u["1V0"]), f(u["1V8"]), f(u["3V3D"]), f(u["3V3A"]),
              f(a["t_u23_en_ms"]), f(a["t_u25_en_ms"]), "%.1f" % a["ramp_ms"]["1V8"],
              "-" if a["ramp_ms"]["3V3D"] is None else "%.3f" % a["ramp_ms"]["3V3D"]))
    m = r["u51_margin"]
    print("U51 release max %.4f V; lowest final 1V8 per case (with IADJ / without):" % m["release_max_v"])
    for c, x in m["cases"].items():
        print("  %-12s %.4f V (%+.1f mV) / %.4f V (%+.1f mV)  3V3D comes up: %s / %s" % (
            c, x["vf_min_v"], x["margin_mv"], x["vf_min_no_iadj_v"], x["margin_no_iadj_mv"], x["comes_up"], x["comes_up_no_iadj"]))
    print("U23 t90 (reference settled) typ %.1f ms; by case fast/slow:" % r["u23_typ_t90_ms"],
          {c: (round(d["fast"], 1), round(d["slow"], 1)) for c, d in r["u23_t90_by_case_ms"].items()})
    print("3V3D ramp (P23):", {k: round(v["ramp_ms"], 3) for k, v in r["ramp_3v3d"]["cases"].items()})
    w = r["wall_off"]
    print("wall-off (adapter %.0f uF assumed, %.1f W): 3V8 in dropout at %.1f ms, U18 UVLO at %.1f (typ) to %.1f ms (min)" % (
        w["adapter_c_uF"], w["p_in_w"], w["t_3v8_dropout_ms"], w["t_uvlo_typ_ms"], w["t_uvlo_min_ms"]))
    for reg, x in r["adj_below_gnd"]["regs"].items():
        print("ADJ %s: VOUT falls %.2f V/ms; ADJ to %.2f V without a clamp (limit -0.3 V); clamp current %.2f mA" % (
            reg, x["fall_v_per_ms"], x["vadj_min_noclamp_v"], x["i_clamp_peak_ma"]))
    if r["agreement"]:
        print("against LTspice (%d cases): largest t90 difference, ms:" % r["agreement"]["n_cases"],
              {k: round(v, 3) for k, v in r["agreement"]["max_diff_ms"].items()})


def main(argv=None) -> int:
    ap = whatif.parser(__doc__)
    a = ap.parse_args(argv)
    r = compute()
    show(r)
    if a.check:
        old = json.loads(OUT.read_text()) if OUT.exists() else None
        same = old is not None and json.dumps(old, sort_keys=True, default=float) == json.dumps(
            json.loads(json.dumps(r, default=float)), sort_keys=True, default=float)
        print("timing.json %s" % ("up to date" if same else "differs from the stored file"))
        return 0 if same else 1
    if not a.show:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(r, separators=(",", ":"), default=float))
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    whatif.early(__doc__)
    sys.exit(main())
