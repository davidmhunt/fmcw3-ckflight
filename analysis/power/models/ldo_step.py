"""PWR-06 for the LDOs U20-U25 and U39: the output step of each regulator for its load step, the PA enable included.

None of the three LDO families publishes a loop model (ST gives no SPICE model of the LD39200; TI's LP5907 and TPS7A49
models are not on file as open netlists), so each LDO is a behavioural closed loop seen from its output:

    Y(s) = G (1 + WI / s) / (1 + s / WG)          (subcircuit LDO_PI_SS of analysis/_shared/sim/spice/regulators_ac.lib)

a proportional path G (A/V) that sets the first dip, an integral path WI that returns the output to its set point, and
a gate pole WG. G and WI are fitted to the sheet's own load transient for each family (the dip and the time back to
within a fifth of it); WG is set so that the loop keeps a stated phase margin with the least output capacitance the
sheet allows (assumption A-LDOPM, 45 deg typical, 30 to 60 deg). The board's output capacitance (output_caps) and load
then give the step. The same equations run in Python (`zout`, for the fit and the corner search) and in the SPICE deck
`sim/ldo_step_<ref>.cir` (the reported numbers); a test checks them against each other and against the hand estimate
dV = dI / G.

Figures read (1-indexed PDF pages of datasheets/files/):
  LD39200 Figure 27 p14 (CBYP 470 nF, VOUT 3.3 V, 10 mA to 2 A, COUT 10 uF): for U22, U23, U24, which have the bypass
          capacitor across the top divider resistor (C96, C97, C99)
  LD39200 Figure 26 p14 (no CBYP): for U25, the fixed 3.3 V part (no ADJ pin; assumed to behave as the adjustable part
          without CBYP)
  TPS7A49 Figure 23 p10 (VOUT 15 V, 1 to 120 mA, COUT 10 uF, CNR 10 nF): for U21
  LP5907  Sec. 5.5 p6 load transient: -40 mV for 1 to 250 mA in 10 us (COUT 1 uF): for U20, U39; the sheet gives no
          recovery time, so WI is assumed (A-LPWI)
Named assumptions: A-FIGC (the figure's output capacitor keeps 0.7 of its nominal value, 0.5 to 1.0), A-LDOPM, A-LPWI,
A-STEP (buck_loop.py: typical to maximum load in 1 us; U22 the PA enable, 0 to the QPA9501 current in 0.4 us).
Out of the model: a real LDO cannot sink current, so the overshoot when a load is released decays at the rate the
remaining load discharges the capacitor (TPS7A49 Figure 24); the model's overshoot is the same size as its dip and
recovers as fast. Beads between the regulator and the loads are not in the model (the step is at the regulator output).
"""
from __future__ import annotations

import math
import pathlib
import sys
from typing import Any

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import analysis_kit as AK  # noqa: E402
from analysis._shared import netlist as NL  # noqa: E402
from analysis._shared.sim.spice import runner as SIM_RUN  # noqa: E402
from . import buck_loop, ldos, output_caps  # noqa: E402

DOM = pathlib.Path(__file__).resolve().parents[1]
SIM_DIR = DOM / "sim"
CACHE_DIR = DOM / "build" / "sim_cache"

TABLE = AK.Constants()
c = TABLE.const
LDS = "st-ld39200-datasheet"
TPS = "ti-tps7a49-datasheet"
LPS = "ti-lp5907-datasheet"

# Each family: the figure's step (A), its edge (s), its output capacitor (F), the dip (V) and the time from the step to
# within a fifth of the dip (s; None: not given), and the least output capacitance the sheet allows (F).
FIGS: dict[str, dict[str, Any]] = {
    "ld39200_byp": {
        "di": c("ld39200_fig27_di_a", 1.99, LDS, 14, "Figure 27: ILOAD 10 mA to 2 A, VIN 3.7 V, VOUT 3.3 V, CBYP 470 nF", source_kind="curve"),
        "edge": c("ld39200_fig27_edge_s", 2.5e-6, LDS, 14, "Figure 27: load current edge about 2.5 us (8 px at 40 us/div, 125 px/div)", source_kind="curve"),
        "cout": c("ld39200_fig_cout_f", 10e-6, LDS, 13, "Figures 21-27 conditions: COUT = 10 uF", source_kind="curve"),
        "dip": c("ld39200_fig27_dip_v", 0.053, LDS, 14, "Figure 27: dip 53 mV at the spike (50 mV/div, 115 px/div), read at 600 dpi", source_kind="curve"),
        "t20": c("ld39200_fig27_t20_s", 12e-6, LDS, 14, "Figure 27: back within a fifth of the dip about 12 us after the step", source_kind="curve"),
        "cmin": c("ld39200_cmin_f", 10e-6, LDS, 1, "Description: stable with ceramic capacitors on the output (10 uF)", source_kind="derived"),
        "fig": "LD39200 Figure 27 p14 (CBYP 470 nF)"},
    "ld39200_nobyp": {
        "di": c("ld39200_fig26_di_a", 1.99, LDS, 14, "Figure 26: ILOAD 10 mA to 2 A, no CBYP", source_kind="curve"),
        "edge": c("ld39200_fig26_edge_s", 2.5e-6, LDS, 14, "Figure 26: load current edge about 2.5 us", source_kind="curve"),
        "cout": 10e-6,
        "dip": c("ld39200_fig26_dip_v", 0.045, LDS, 14, "Figure 26: dip 45 mV at the spike (50 mV/div, 121 px/div)", source_kind="curve"),
        "t20": c("ld39200_fig26_t20_s", 115e-6, LDS, 14, "Figure 26: 20 mV left 45 us after the step, 8 mV after 122 us: a fifth (9 mV) at about 115 us", source_kind="curve"),
        "cmin": 10e-6, "fig": "LD39200 Figure 26 p14 (no CBYP)"},
    "tps7a49": {
        "di": c("tps7a49_fig23_di_a", 0.119, TPS, 10, "Figure 23: IOUT 1 mA to 120 mA, VOUT 15 V, VIN 18 V, COUT 10 uF, CNR/SS 10 nF", source_kind="curve"),
        "edge": c("tps7a49_fig23_edge_s", 1e-6, TPS, 10, "Figure 23: the current edge is under 1 px at 100 us/div (taken as 1 us)", source_kind="curve"),
        "cout": c("tps7a49_fig23_cout_f", 10e-6, TPS, 10, "Figure 23: COUT = 10 uF", source_kind="curve"),
        "dip": c("tps7a49_fig23_dip_v", 0.021, TPS, 10, "Figure 23: dip 21 mV at the trace centre (50 mV/div, 127.6 px/div), read at 600 dpi", source_kind="curve"),
        "t20": c("tps7a49_fig23_t20_s", 17e-6, TPS, 10, "Figure 23: back within a fifth of the dip about 17 us after the step", source_kind="curve"),
        "cmin": c("tps7a49_cmin_f", 2.2e-6, TPS, 5, "Sec. 6.3 COUT output capacitor min 2.2 uF", symbol="COUT"),
        "fig": "TPS7A49 Figure 23 p10"},
    "lp5907": {
        "di": c("lp5907_lt_di_a", 0.249, LPS, 6, "Sec. 5.5 load transient IOUT = 1 mA to 250 mA in 10 us: dVOUT -40 mV typ", source_kind="derived"),
        "edge": 10e-6,
        "cout": c("lp5907_lt_cout_f", 1e-6, LPS, 6, "Sec. 5.5 conditions: COUT = 1 uF", source_kind="derived"),
        "dip": c("lp5907_lt_dip_v", 0.040, LPS, 6, "Sec. 5.5 load transient dVOUT -40 mV typ", source_kind="derived"),
        "t20": None,
        "cmin": c("lp5907_cmin_f", 0.7e-6, LPS, 6, "Sec. 5.5 COUT output capacitance min 0.7 uF", source_kind="derived"),
        "fig": "LP5907 Sec. 5.5 p6 (no figure of the recovery)"},
}
FAMILY_OF = {"U20": "lp5907", "U39": "lp5907", "U21": "tps7a49", "U22": "ld39200_byp", "U23": "ld39200_byp",
             "U24": "ld39200_byp", "U25": "ld39200_nobyp"}
FIGC = (0.5, 0.7, 1.0)              # A-FIGC
PM_CMIN = (30.0, 45.0, 60.0)        # A-LDOPM
LP_WI = 2 * math.pi * 10e3          # A-LPWI (rad/s): a 16 us time constant
ASSUMPTIONS = [
    {"id": "A-FIGC", "what": "the output capacitor of each sheet's load-transient figure keeps 0.7 of its nominal value (0.5 to 1.0)", "why": "the sheets do not name the part or its bias"},
    {"id": "A-LDOPM", "what": "each LDO keeps 45 deg of phase margin (30 to 60) with the least output capacitance its sheet allows", "why": "no LDO sheet gives a loop gain or a phase margin"},
    {"id": "A-LPWI", "what": "LP5907 integral path 2 pi 10 kHz (a 16 us recovery time constant)", "why": "the sheet gives the dip but not the recovery"},
    {"id": "A-FIX", "what": "U25 (LD39200PU33R, fixed 3.3 V) behaves as the adjustable part without CBYP (Figure 26)", "why": "the sheet shows no load transient of the fixed part"},
]


def zout(p: dict[str, float], s):
    y = p["g"] * (1.0 + p["wi"] / s) / (1.0 + s / p["wg"])
    return 1.0 / (y + 1.0 / (p["esr"] + 1.0 / (s * p["c"])) + 1.0 / p["rload"])


def step_response(p: dict[str, float], di: float, edge: float, *, dt: float = 5e-9, n: int = 2 ** 17) -> tuple[np.ndarray, np.ndarray]:
    f = np.fft.rfftfreq(n, dt)
    s = 2j * np.pi * np.where(f > 0, f, 1e-3)
    ramp = np.where(f > 0, (1.0 - np.exp(-s * edge)) / (s * edge), 1.0)
    h = np.fft.irfft(zout(p, s) * ramp, n) / dt
    return np.arange(n) * dt, -np.cumsum(h) * dt * di


def _metrics(t, v, edge):
    i = int(np.argmin(v))
    dev = float(v[i])
    fin = float(v[-1])
    after = np.where(np.abs(v[i:] - fin) < 0.2 * abs(dev - fin))[0]
    return {"dip_v": -dev, "t_peak_s": float(t[i]) - edge / 2,
            "t20_s": (float(t[i + after[0]]) if len(after) else float(t[-1])) - edge / 2}


def fit_family(fam: str, figc: float, pm_cmin: float) -> dict[str, Any]:
    """G and WI fitted to the family's figure; WG from the phase margin at the least capacitance (output-pole loop:
    crossover G / Cmin, margin 90 deg - atan(wc / WG))."""
    fg = FIGS[fam]
    cfig = fg["cout"] * figc
    cmin = fg["cmin"] * figc
    k = 1.0 / math.tan(math.radians(90.0 - pm_cmin))

    def case(g, wi):
        return {"g": g, "wi": wi, "wg": g / cmin * k, "c": cfig, "esr": output_caps.ESR_100K_OHM, "rload": 1e6}

    window = max(20.0 * (fg["t20"] or 0.0), 20.0 * fg["edge"], 200e-6)
    n_fit = 2 ** 14

    def cost(g, wi):
        p = case(g, wi)
        t, v = step_response(p, fg["di"], fg["edge"], dt=window / n_fit, n=n_fit)
        m = _metrics(t, v, fg["edge"])
        e = ((m["dip_v"] - fg["dip"]) / (0.1 * fg["dip"])) ** 2
        if fg["t20"]:
            e += ((m["t20_s"] - fg["t20"]) / (0.2 * fg["t20"])) ** 2
        return e, m

    g0 = fg["di"] / fg["dip"]
    wis = [LP_WI] if fg["t20"] is None else list(np.geomspace(0.3 / fg["t20"], 10.0 / fg["t20"], 11))
    best = None
    for g in g0 * np.geomspace(0.3, 3.0, 13):
        for wi in wis:
            e, m = cost(g, wi)
            if best is None or e < best[0]:
                best = (e, g, wi, m)
    for span in (1.3, 1.08):
        _, g1, wi1, _ = best
        for g in g1 * np.geomspace(1 / span, span, 7):
            for wi in ([wi1] if fg["t20"] is None else wi1 * np.geomspace(1 / span, span, 7)):
                e, m = cost(g, wi)
                if e < best[0]:
                    best = (e, g, wi, m)
    e, g, wi, m = best
    p = case(g, wi)
    return {"family": fam, "figc": figc, "pm_cmin": pm_cmin, "g": float(g), "wi": float(wi), "wg_over_c": p["wg"] * cmin / k,
            "k": k, "cmin_eff_f": cmin, "cost": e, "model_dip_v": m["dip_v"], "model_t20_s": m["t20_s"]}


def fit_sets(fam: str) -> list[dict[str, Any]]:
    sets = [("typ", 0.7, 45.0), ("figc0.5", 0.5, 45.0), ("figc1.0", 1.0, 45.0), ("pm30", 0.7, 30.0), ("pm60", 0.7, 60.0)]
    out = []
    for name, fc, pm in sets:
        r = fit_family(fam, fc, pm)
        r["name"] = name
        out.append(r)
    return out


def board_case(f: dict[str, Any], caps: dict[str, Any], ckey: str, load: float) -> dict[str, float]:
    return {"g": f["g"], "wi": f["wi"], "wg": f["g"] / f["cmin_eff_f"] * f["k"], "c": caps[f"{ckey}_f"], "esr": caps["esr_ohm"],
            "rload": 1.0 / max(load, 1e-4) * 1.0}


def margin_deg(p: dict[str, float]) -> float:
    """Phase margin of the output-pole loop Y(s) Zc(s) (the integral path ignored)."""
    wc = p["g"] / p["c"]
    return 90.0 - math.degrees(math.atan(wc / p["wg"]))


def deck(ref: str, rail: str, cases: dict[str, tuple[dict[str, float], float, float]], lib: str) -> str:
    lines = [f"* {ref} ({rail}) LDO load step, behavioural closed loop LDO_PI_SS: typical (t) and worst (w)",
             "* generated by analysis/power/models/ldo_step.py; node voltages are deviations from the operating point",
             f".include {lib}"]
    t0 = 10e-6
    tend = 0.0
    for tag, (p, di, edge) in cases.items():
        lines += [f"X{tag} y_{tag} 0 LDO_PI_SS G={p['g']:.6g} WI={p['wi']:.6g} WG={p['wg']:.6g}",
                  f"C{tag} y_{tag} e_{tag} {p['c']:.6g}", f"Re{tag} e_{tag} 0 {p['esr']:.6g}", f"Rl{tag} y_{tag} 0 {p['rload']:.6g}",
                  f"Is{tag} y_{tag} 0 PULSE(0 {di:.6g} {t0:.6g} {edge:.6g} {edge:.6g} 1 2)"]
        tend = max(tend, t0 + 10.0 / p["wi"] + 20 * edge)
    lines += [".control", "set noaskquit", f"tran 2n {tend:.6g}"]
    for tag in cases:
        lines += [f"meas tran dip{tag} min v(y_{tag}) from={t0:.6g} to={tend:.6g}"]
    lines += [".endc", ".end", ""]
    return "\n".join(lines)


def evaluate(nl: NL.Netlist, rails: dict[str, dict[str, Any]], loadres: dict[str, Any], *, write_files: bool = False) -> dict[str, Any]:
    fams = {fam: fit_sets(fam) for fam in FIGS}
    pa = next(r for r in loadres["rows"] if r["id"] == "u14_vcc")
    lib_abs = buck_loop.AC_LIB.resolve().as_posix()
    out: dict[str, Any] = {"fits": {k: v for k, v in fams.items()}, "assumptions": ASSUMPTIONS, "ldos": {}}
    files: dict[pathlib.Path, str] = {}
    for ld in ldos.LDO_DEFS:
        ref, rail = ld["ref"], ld["rail"]
        fam = FAMILY_OF[ref]
        vo = rails[rail]["cases"]["typ"]["nom"]
        caps = output_caps.rail_capacitance(nl, ld["vout_net"], vo)
        lr = loadres["rails"][rail]
        step = {"typ_a": lr["max_a"] - lr["typ_a"], "max_a": lr["max_a"] - lr["typ_a"], "edge_s": buck_loop.LOAD_EDGE_S,
                "what": "typical to maximum load of the rail (PWR-02)"}
        if rail == "5V" and pa["typ_a"] > step["typ_a"]:
            step = {"typ_a": pa["typ_a"], "max_a": pa["max_a"], "edge_s": buck_loop.PA_EDGE_S,
                    "what": "PA enable: 0 to the QPA9501 current (A-PA of PWR-02)"}
        fits = fams[fam]
        p_t = board_case(fits[0], caps, "typ", lr["typ_a"])
        t, v = step_response(p_t, step["typ_a"], step["edge_s"])
        m_t = _metrics(t, v, step["edge_s"])
        worst = None
        for f in fits:
            for ck in ("min", "typ", "max"):
                p = board_case(f, caps, ck, lr["typ_a"])
                t, v = step_response(p, step["max_a"], step["edge_s"])
                m = _metrics(t, v, step["edge_s"])
                if worst is None or m["dip_v"] > worst[0]["dip_v"]:
                    worst = (m, p, f["name"], ck)
        m_w, p_w, fname, ck = worst
        cases = {"t": (p_t, step["typ_a"], step["edge_s"]), "w": (p_w, step["max_a"], step["edge_s"])}
        u = ref.lower()
        files[SIM_DIR / f"ldo_step_{u}.cir"] = deck(ref, rail, cases, buck_loop.AC_LIB_REL)
        r = SIM_RUN.run_ngspice_op(deck(ref, rail, cases, lib_abs), cwd=SIM_DIR, cache_dir=CACHE_DIR,
                                   extra_files=[buck_loop.AC_LIB], timeout=120.0)["nodes"]
        out["ldos"][rail] = {
            "ref": ref, "rail": rail, "family": fam, "figure": FIGS[fam]["fig"], "vo": vo,
            "caps": {k: caps[k] for k in ("min_f", "typ_f", "max_f", "esr_ohm", "n_bulk")}, "cap_parts": caps["parts"],
            "i_typ_a": lr["typ_a"], "i_max_a": lr["max_a"], "step": step,
            "g_typ": fits[0]["g"], "wi_typ": fits[0]["wi"],
            "pm_typ_deg": margin_deg(p_t), "pm_worst_deg": margin_deg(p_w),
            "typ_v": -r["dipt"], "worst_v": -r["dipw"], "py_typ_v": m_t["dip_v"], "py_worst_v": m_w["dip_v"],
            "t20_typ_us": m_t["t20_s"] * 1e6, "t20_worst_us": m_w["t20_s"] * 1e6,
            "corner_typ": f"fit typ (A-FIGC 0.7, A-LDOPM 45 deg), COUT typ ({p_t['c'] * 1e6:.2f} uF), step {step['typ_a']:.3f} A in {step['edge_s'] * 1e6:.1f} us",
            "corner_worst": f"fit {fname}, COUT {ck} ({p_w['c'] * 1e6:.2f} uF), step {step['max_a']:.3f} A in {step['edge_s'] * 1e6:.1f} us",
        }
    if write_files:
        SIM_DIR.mkdir(parents=True, exist_ok=True)
        for pth, txt in files.items():
            if not pth.is_file() or pth.read_text() != txt:
                pth.write_text(txt)
    out["decks"] = sorted(str(p_.relative_to(DOM)) for p_ in files)
    return out
