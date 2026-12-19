"""The PA enable step on 5V6 and 5 V, and its level in the IF band (`brd-06` step 6: SNS-04).

Circuit (ngspice transient, `sim/tran.py`; `sim/pa_keying.cir` is the typical single-event deck). The worst corner starts 5V6 at its rated-bound minimum of power.yaml (5.290 V; the typical starts at nominal):
  - U19 (5V6) and U22 (5V) as the library's ZOUT: a parallel R and L from an ideal rail, RPK = peak deviation / load step and TAU = recovery to 20 % / ln 5 of the power hand-over's
    published step response (`regulators.zout_pair`; the worst corner uses the worst peak over the larger step, so the deck's peak is the published one);
  - the PA current as the load step on both rails (U22 passes it 1:1): 0 to the QPA9501 current in the hand-over's 0.4 us edge, A-PA of the power hand-over;
  - the 5V6 dip reaches 5V through U22's supply rejection at the 5V6 recovery corner (LD39200 Figure 17 curve, a gain; the model of U22 is not on file, P36) while U22 regulates; once 5V6 less
    U22's dropout (the sheet's 0.25 V maximum at 2 A, scaled to the total current of U22 at the step, base load plus the PA step, power.yaml regulator_inputs, through the origin: 0.125 ohm) is below the 5 V set point U22 is in dropout and its output follows its input, no
    rejection: the deck's source is min(set point + gain x dip, 5V6 - dropout) (N2; 5V's own tolerance, 4.70 to 5.32 V rated, is not combined with it);
  - FB13 (vendor model) and the capacitors of the 5VF net (derated, ESR and ESL of `paths.py`), the mixer's VPOS;
  - the mixer's IF pull-ups R51 and R52 (channel 1; R53 and R54 for channel 2) are 49.9 ohm from 5VF to each IF pin: ripple on 5VF reaches the IF pins in common mode; the differential part is
    the pull-up mismatch (UNI-ROYAL 0402WGF499JTCE: F = +-1 %), dV / v = Rp / (R + Rp)^2 dR (A-CM). Typical: one resistor 1 % off and Rp = half the mixer's 240 ohm differential
    output impedance; worst: 2 % and the Rp that makes the divider's slope largest (Rp = R, slope 1 / 4R), which needs no sheet value.
Two decks per corner: a single on step and off step with long holds (settling shown before and after), and 60 periods of the chirp-rate keying (the last eight stored; period-to-period
settling checked), whose lines at k times the repetition rate are the spectrum judged in the IF band through the `if_adc` gain and the decimator.
Settling criteria (checked in `analyse`): before the step the three nodes stay within 1 uV of the nominal; at the end of each hold they are within 1 % of the peak deviation of it;
in the periodic deck the last period differs from the one before by under 1 % of its peak to peak.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from analysis.supply_noise import inputs as IN
from analysis.supply_noise.models import caps as CP
from analysis.supply_noise.models import paths as PA
from analysis.supply_noise.models import regulators as RG

TSTEP = 50e-9
T_QUIET = 100e-6
T_HOLD = 600e-6
N_PER = 60
KEEP_PER = 8
GROUP = "U29:6,13,24"
R_PULL = 49.9               # R51 to R54, 0402WGF499JTCE: 49.9 ohm (499 x 0.1), F = +-1 %
TOL_PULL = 0.01
VDO_LD39200_A = 2.0         # the current the LD39200 sheet's dropout maximum is given at (ST DS10079 Tables 5 and 6: VDROP max 250 mV at IOUT = 2 A over -40 to 125 C)
SETTLE_PEAK_FRACTION = 0.01
QUIET_TOL_V = 1e-6
PROBES = ["n6", "n5", "n5vf"]
CORNER_KEY = {"typ": "typ", "worst": "worst"}


def f_max_hz() -> float:
    """The IF gain table of if_adc ends at 3 MHz (read from the hand-over): the keying lines are taken up to there."""
    return IN.if_gain_table_end_hz()


def start_v(rail: str, corner: str) -> float:
    """The rail voltage a corner starts from: nominal for typ; the minimum of the rated bound of power.yaml (5.290 V on 5V6; the ambient minimum is 5.370 V) for the worst corner."""
    return IN.rail_v(rail)["nom"] if corner == "typ" else IN.rail_v(rail, "rated_bound")["min"]


def vdo_ohm() -> float:
    """U22's dropout as an effective series resistance: the sheet's maximum dropout (0.25 V at 2 A, p6 and p7) over that current, 0.125 ohm. Fig. 9 and 10 (p11) are straight lines through the origin
    (85 mV at 1 A, 171 mV at 2 A, 125 C), so the dropout at the total current of the step (base load plus the PA step, `total_a`) is that current times 0.125 ohm, a bound (maximum of the table)."""
    from analysis._shared.parts import ld39200 as LD
    return float(LD.VDO_MAX_V) / VDO_LD39200_A


def base_a(ref: str, corner: str) -> float:
    """The load U22 carries before the PA step: its total input current of power.yaml (`regulator_inputs`, typical or maximum) less the step, which is part of that total (the PA is on 5V)."""
    tot = IN.regulator_input_a(ref)["typ_a" if corner == "typ" else "max_a"]
    s = IN.step(ref)
    return tot - (s["step_a"] if corner == "typ" else s["step_max_a"])


def total_a(ref: str, corner: str) -> float:
    """The total current at the step: base load plus the step (the regulator_inputs total)."""
    s = IN.step(ref)
    return base_a(ref, corner) + (s["step_a"] if corner == "typ" else s["step_max_a"])


def z_pair(ref: str, corner: str) -> dict[str, float]:
    s = IN.step(ref)
    step = s["step_a"] if corner == "typ" else s["step_max_a"]
    peak = s["peak_typ_v"] if corner == "typ" else s["peak_worst_v"]
    t20 = (s["t20_typ_us"] if corner == "typ" else s["t20_worst_us"]) * 1e-6
    tau = t20 / math.log(5.0)
    return {"rpk_ohm": peak / step, "tau_s": tau, "step_a": step, "peak_v": peak, "t20_s": t20, "edge_s": s["edge_s"]}


def svr_gain(corner: str) -> tuple[float, float]:
    """The 5V6 dip's share that reaches 5V: U22's supply rejection (LD39200 Figure 17) at U19's recovery corner frequency; typical flat past the last point, worst on the bound slope."""
    f_c = 1.0 / (2 * math.pi * z_pair("U19", corner)["tau_s"])
    mode = 0 if corner == "typ" else 2
    return 10 ** (-RG.rejection_db("ldo_ld39200", f_c, mode=mode) / 20), f_c


def deck(corner: str, kind: str, group: dict, lossless: bool = False) -> str:
    """The text of one deck. kind 'event' (one on step, one off step) or 'periodic' (the chirp-rate keying). `lossless`: the capacitors of 5VF with no ESR (the low-damping twin of the worst corner)."""
    z6, z5 = z_pair("U19", corner), z_pair("U22", corner)
    v6, v5 = start_v("5V6", corner), IN.rail_v("5V")["nom"]
    k, f_c = svr_gain(corner)
    edge = z6["edge_s"]
    ch = IN.chirp()["main"]
    per = 1.0 / ch["repetition_hz"]
    esr = IN.v12_input_caps()["jack"]["esr_ohm"] if corner == "typ" else (PA.ESR_LOSSLESS if lossless else PA.ESR_WORST)
    esl = PA.esl_of("typ" if corner == "typ" else "bound") + (0.0 if corner == "typ" else PA.MOUNT_WORST_H)
    i = z6["step_a"]
    if kind == "event":
        t_on, t_off = T_QUIET, T_QUIET + T_HOLD
        src = f"PWL(0 0 {PA._eng(t_on)} 0 {PA._eng(t_on + edge)} {PA._eng(i)} {PA._eng(t_off)} {PA._eng(i)} {PA._eng(t_off + edge)} 0 {PA._eng(t_off + T_HOLD)} 0)"
        tstop = t_off + T_HOLD
    else:
        td = 20e-6
        src = f"PULSE(0 {PA._eng(i)} {PA._eng(td)} {PA._eng(edge)} {PA._eng(edge)} {PA._eng(ch['ramp_s'] - edge)} {PA._eng(per)})"
        tstop = td + N_PER * per
    L = [f"* supply_noise PA keying ({kind}, {corner}): U19 on 5V6 and U22 on 5V as ZOUT (RPK in parallel with L) of the published step response, the PA current as the load step, FB13 and the 5VF capacitors.",
         "* Generated by analysis/supply_noise/models/keying.py. The .op is the nominal rails with no load (the inductors are short at DC): no uic.",
         f".include {PA.LIB}", f".include {RG.BEAD_FILES['BLM18PG181SN1D']}",
         f"Vs6 s6 0 DC {v6:.9g}", f"Rz6 s6 n6 {PA._eng(z6['rpk_ohm'])}", f"Lz6 s6 n6 {PA._eng(z6['rpk_ohm'] * z6['tau_s'])}",
         f"* the PA current as a voltage (1 V = 1 A) so that U22's dropout follows it",
         f"Vcur cur 0 {src}", "Bpa6 n6 0 I = v(cur)",
         f"* U22 supply rejection at U19's recovery corner {f_c / 1e3:.1f} kHz: a gain of {k:.4g} on the 5V6 deviation; in dropout (5V6 less {vdo_ohm():.3f} ohm times the total load current, base {base_a("U22", corner):.4f} A plus the step, is below the set point) the output follows its input, no rejection",
         f"Bsvr s5 0 V = min({v5} + {PA._eng(k)} * (v(n6) - {v6:.9g}), v(n6) - {PA._eng(vdo_ohm())} * ({base_a("U22", corner):.6g} + v(cur)))", f"Rz5 s5 n5 {PA._eng(z5['rpk_ohm'])}", f"Lz5 s5 n5 {PA._eng(z5['rpk_ohm'] * z5['tau_s'])}", "Bpa5 n5 0 I = v(cur)",
         "XFB13 n5 n5vf BLM18PG181SN1"]
    net = group["net"]
    for cp in group["caps"][net]:
        c = PA.CP.part_capacitance(cp["mpn"], PA._farads(cp["value"]), group["volts"]["typ"] if corner == "typ" else group["volts"]["max"])["typ" if corner == "typ" else "min"]
        r = cp["ref"]
        L += [f"R{r} n5vf {r}a {PA._eng(esr)}", f"L{r} {r}a {r}b {PA._eng(esl)}", f"C{r} {r}b 0 {PA._eng(c)}"]
    L.append(f".tran {PA._eng(TSTEP)} {PA._eng(tstop)} 0 {PA._eng(TSTEP)}")
    return "\n".join(L)


def jobs(groups: list[dict]) -> list[dict]:
    g = next(x for x in groups if x["key"] == GROUP)
    out = []
    per = 1.0 / IN.chirp()["main"]["repetition_hz"]
    for corner in ("typ", "worst"):
        d = deck(corner, "event", g)
        out.append({"name": f"event/{corner}", "deck": d, "probes": PROBES, "t_from": 0.0, "keep_every": 4, "meta": "event", "corner": corner, "kind": "event"})
        d = deck(corner, "periodic", g)
        tstop = 20e-6 + N_PER * per
        out.append({"name": f"periodic/{corner}", "deck": d, "probes": PROBES, "t_from": tstop - KEEP_PER * per, "keep_every": 2, "meta": "periodic", "corner": corner, "kind": "periodic"})
    d = deck("worst", "periodic", g, lossless=True)          # the low-damping twin of the worst corner: the lines of 5VF are searched over both
    out.append({"name": "periodic/worst_lo", "deck": d, "probes": PROBES, "t_from": tstop - KEEP_PER * per, "keep_every": 2, "meta": "periodic", "corner": "worst", "kind": "periodic_lo"})
    return out


def cm_to_dm(corner: str) -> dict[str, float]:
    """Differential voltage at the IF pins per volt of ripple on 5VF, from the pull-up mismatch (A-CM)."""
    if corner == "typ":
        rp = IN.mixer_if_source()["source_impedance_ohm_differential"] / 2.0
        dr = TOL_PULL * R_PULL
    else:
        rp = R_PULL
        dr = 2 * TOL_PULL * R_PULL
    return {"ratio": rp / (R_PULL + rp) ** 2 * dr, "rp_ohm": rp, "dr_ohm": dr}


def _window(t: np.ndarray, v: np.ndarray, a: float, b: float) -> np.ndarray:
    return v[(t >= a) & (t <= b)]


def event_settling(res: dict, corner: str) -> dict[str, Any]:
    """The single event: nominal start, the peak and recovery against the published step response, and settling before the step, at the end of the hold and after the release."""
    t = np.array(res["t_s"])
    out: dict[str, Any] = {}
    z = {"n6": z_pair("U19", corner), "n5": z_pair("U22", corner)}
    nom = {"n6": start_v("5V6", corner), "n5": IN.rail_v("5V")["nom"]}
    edge = z["n6"]["edge_s"]
    on, off = T_QUIET, T_QUIET + T_HOLD
    ok = True
    for p in ("n6", "n5"):
        v = np.array(res["v"][p]) - nom[p]
        pre = float(np.max(np.abs(_window(t, v, 0.0, on))))
        sag = _window(t, v, on, off)
        peak = float(np.min(sag))
        t_peak = float(t[(t >= on) & (t <= off)][int(np.argmin(sag))])
        tail_on = float(np.max(np.abs(_window(t, v, off - 10e-6, off))))
        rel = _window(t, v, off, off + T_HOLD)
        over = float(np.max(rel))
        tail_off = float(np.max(np.abs(_window(t, v, off + T_HOLD - 10e-6, off + T_HOLD))))
        # recovery to within 20 % of the peak after the on edge
        idx = np.where((t > t_peak) & (np.abs(v) <= 0.2 * abs(peak)))[0]
        t20 = float(t[idx[0]] - t_peak) if len(idx) else float("nan")
        crit = pre <= QUIET_TOL_V and tail_on <= SETTLE_PEAK_FRACTION * abs(peak) and tail_off <= SETTLE_PEAK_FRACTION * abs(peak)
        ok = ok and crit
        out[p] = {"pre_dev_v": pre, "peak_v": peak, "published_peak_v": -z[p]["peak_v"], "t20_s": t20, "published_t20_s": z[p]["t20_s"], "tail_on_v": tail_on, "release_over_v": over, "tail_off_v": tail_off,
                  "settled": bool(crit), "v_min": float(nom[p] + peak)}
    out["settled"] = bool(ok)
    out["edge_s"] = edge
    return out


def periodic_lines(res: dict, corner: str) -> dict[str, Any]:
    """The 5VF ripple of the periodic keying as lines at k times the repetition rate, and the check that the last period repeats the one before."""
    ch = IN.chirp()["main"]
    per = 1.0 / ch["repetition_hz"]
    t = np.array(res["t_s"])
    v5f = np.array(res["v"]["n5vf"])
    t1 = t[-1]
    n = 4096
    grid = np.linspace(t1 - per, t1, n, endpoint=False)
    grid_prev = grid - per
    cur = np.interp(grid, t, v5f)
    prev = np.interp(grid_prev, t, v5f)
    pp = float(cur.max() - cur.min())
    diff = float(np.max(np.abs(cur - prev)))
    spec = np.fft.rfft(cur) / n * 2
    lines = []
    for k in range(1, n // 2):
        f = k * ch["repetition_hz"]
        if f > f_max_hz():
            break
        lines.append({"k": k, "f_hz": f, "v_v": float(abs(spec[k]))})
    return {"lines": lines, "pp_v": pp, "period_diff_v": diff, "settled": bool(diff <= SETTLE_PEAK_FRACTION * pp), "mean_v": float(cur.mean())}


def if_level(lines: list[dict], corner: str) -> dict[str, Any]:
    """Each line as a differential voltage at the IF pins, through the IF gain and the decimator to the antenna port, against the bin floor at its folded frequency. A line that folds below the
    lower band edge (20 kHz) is counted, not judged."""
    f_lo = IN.board_nf()["band_hz"][0]
    conv = cm_to_dm(corner)
    best, n_out = None, 0
    judged = []
    for ln in lines:
        fold = PA.fold_hz(ln["f_hz"], IN.decimator()["output_hz"])
        if fold < f_lo:
            n_out += 1
            continue
        lv = PA.converter_level(ln["v_v"] * conv["ratio"], ln["f_hz"], path="mixer", corner=corner)
        r = {**lv, "k": ln["k"], "v_5vf_v": ln["v_v"], "v_diff_v": ln["v_v"] * conv["ratio"], "floor_dbm": PA.bin_floor_dbm(lv["f_fold_hz"], "typ")}
        r["margin_db"] = r["floor_dbm"] - r["p_ant_dbm"]
        judged.append(r)
        if best is None or r["margin_db"] < best["margin_db"]:
            best = r
    return {"top": best, "lines": judged, "n_out_of_band": n_out, "conv": conv}


def analyse(groups: list[dict]) -> dict[str, Any]:
    from analysis.supply_noise.sim import tran as TR
    out: dict[str, Any] = {"missing": [], "cases": {}}
    try:
        res = {(j["corner"], j["kind"]): TR.load(j) for j in jobs(groups) if j["kind"] != "periodic_lo"}
        res[("worst", "periodic_lo")] = next(TR.load(j) for j in jobs(groups) if j["kind"] == "periodic_lo")
    except FileNotFoundError as e:
        out["missing"].append(str(e))
        return out
    for corner in ("typ", "worst"):
        ev = event_settling(res[(corner, "event")], corner)
        pl = periodic_lines(res[(corner, "periodic")], corner)
        lines, damping = pl["lines"], None
        if corner == "worst":                      # search the damping on the final quantity: each line is the larger of the damped (ESR 50 mohm) and the low-damping (no ESR) deck
            lo = periodic_lines(res[("worst", "periodic_lo")], corner)
            damping = {"esr50_peak_v": max(x["v_v"] for x in lines), "lossless_peak_v": max(x["v_v"] for x in lo["lines"]), "lossless_settled": lo["settled"], "lossless_pp_v": lo["pp_v"]}
            lines = [{**a, "v_v": max(a["v_v"], b["v_v"])} for a, b in zip(lines, lo["lines"])]
        k, f_c = svr_gain(corner)
        z6, z5 = z_pair("U19", corner), z_pair("U22", corner)
        v6min, v5set = start_v("5V6", corner) + ev["n6"]["peak_v"], IN.rail_v("5V")["nom"]
        dropout = {"start_5v6_v": start_v("5V6", corner), "v6_min_v": v6min, "i_total_a": total_a("U22", corner), "vdo_v": vdo_ohm() * total_a("U22", corner), "headroom_v": v6min - vdo_ohm() * total_a("U22", corner) - v5set, "in_dropout": v6min - vdo_ohm() * total_a("U22", corner) < v5set}
        out["cases"][corner] = {"event": ev, "periodic": {k_: v for k_, v in pl.items() if k_ != "lines"}, "level": if_level(lines, corner), "svr_gain": k, "svr_corner_hz": f_c,
                                "z6": z6, "z5": z5, "dropout": dropout, "damping": damping}
    return out
