"""Ripple as AM and FM, clock-supply ripple as jitter and reference spurs, digital load noise on 3V3D (`brd-06` step 5: SNS-03, SNS-06).

Input: the tones at each sensitive pin that `paths.py` found (harmonic n, peak volts, frequency; one per harmonic at each corner). Each tone is carried through the part's sensitivity
(`sheets.py`: from the sheet where it gives one, else a stated bound) to a relative sideband, and from there to the leakage spur at the antenna port the way `tune.py` does it:

  FM of the VCO (pushing)  v_eq = v K_push / K_v on the tune line, beta = v_eq |H(f)| (the PLL tune-line transfer of `clocks`, loop-shaped), sideband beta / 2 on the TX (J1 / J0), and
                           beta |sin(pi f tau)| on the leakage (range correlation)
  AM of a gain stage       m = S v / 8.686 (S dB per volt, v peak), sideband m / 2; the leakage carries it directly (no range correlation: the envelope is not the LO's)
  reference (Y2, U6)       phase deviation of the 40 MHz reference, carried to the VCO by the closed-loop transfer of `clocks` (reference to output, in dB, includes N), then as FM above
  ADC clock (U6)           timing shift dt = S_t v of the sample clock: an IF tone at f_in gets phase deviation 2 pi f_in dt, sideband beta / 2 relative to that tone, at f_in +- f

The leakage carries the spur at f_b +- f (f_b the leakage beat of `rf_chain`), each folded by the decimator rule and judged against the bin floor at the folded frequency, as SNS-02 does.
Typical: typical tones, the sheet's typical sensitivity, 5.75 GHz. Worst: the worst-corner tones, the sheet's bound (or the stated proportional / edge-timing bound), every stable band point
of the 40 MHz PFD case, 3 m path and the high TX power.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from analysis.supply_noise import inputs as IN
from analysis.supply_noise.models import paths as PA
from analysis.supply_noise.models import regulators as RG
from analysis.supply_noise.models import sheets as SH
from analysis.supply_noise.models import tune as TU

NOISE_GRID = "dec 100 5e3 5e6"

def load_f_max_hz() -> float:
    """The IF gain table of if_adc ends at 3 MHz (read from the hand-over): the load-noise lines are taken up to there."""
    return IN.if_gain_table_end_hz()


def sideband_dbc(beta: float) -> float:
    """One sideband of a small phase or amplitude deviation of peak `beta` (rad or fractional amplitude): J1 / J0 = beta / 2."""
    return 20 * math.log10(beta / 2)


def am_depth(db_per_v: float, v_peak: float) -> float:
    """Peak fractional amplitude change of a stage whose gain moves `db_per_v` dB per volt, for a supply tone of peak `v_peak`."""
    return db_per_v * v_peak / SH.DB_PER_NEPER


def closed_db(f_ghz: float, f_hz: float) -> float:
    """Reference to output phase transfer of the PLL (clocks closed_mag_db, includes N), dB at an offset (log-log interpolation)."""
    t = IN.pll(f_ghz, "main")
    return float(np.interp(math.log(f_hz), np.log(t["offset_hz"]), t["closed_db"]))


def pll_points(corner: str) -> list[float]:
    return [TU.PLL_MAIN_TYP] if corner == "typ" else TU.pll_points("main")[0]


def leak_path(dbc_leak: float, f_hz: float, corner: str) -> dict[str, Any] | None:
    """A sideband of relative level `dbc_leak` at offset `f_hz` from the leakage beat: the spur at f_b + f and |f - f_b|, folded, judged at the antenna port (None when both fold below 20 kHz)."""
    lk = IN.leakage()
    f_b = lk["beat_hz"][corner]
    p_leak = IN.tx_power()["typ_dbm" if corner == "typ" else "high_dbm"] - lk["isolation_db"]
    f_lo = IN.board_nf()["band_hz"][0]
    best = None
    for f_sp in (f_hz + f_b, abs(f_hz - f_b)):
        fold = PA.fold_hz(f_sp, IN.decimator()["output_hz"])
        if fold < f_lo:
            continue
        p = p_leak + dbc_leak + PA.gain_shift_db(f_sp, fold, corner)
        floor = PA.bin_floor_dbm(fold, "typ")
        r = {"f_spur_hz": f_sp, "f_fold_hz": fold, "p_ant_dbm": p, "floor_dbm": floor, "margin_db": floor - p, "p_leak_dbm": p_leak, "beat_hz": f_b, "if_table_exceeded": PA.if_table_exceeded(f_sp, fold)}
        if best is None or r["margin_db"] < best["margin_db"]:
            best = r
    return best


def evaluate(tones: list[dict], fn_of_point, points: list, corner: str) -> dict[str, Any]:
    """Every tone through `fn_of_point(point)(tone) -> {'tx_dbc', 'leak_dbc'}`; per tone the band point with the least margin; the worst tone and the largest TX sideband."""
    out = []
    for t in tones:
        best = None
        for pt in points:
            d = fn_of_point(pt)(t)
            sp = leak_path(d["leak_dbc"], t["f_hz"], corner)
            r = {"n": t["n"], "f_hz": t["f_hz"], "v_v": t["v"], "point": pt, "tx_dbc": d["tx_dbc"], "leak_dbc": d["leak_dbc"], "spur": sp}
            key = (sp["margin_db"] if sp else 1e9, -(d["tx_dbc"] if d["tx_dbc"] is not None else -1e9))
            if best is None or key < best[0]:
                best = (key, r)
        out.append(best[1])
    judged = [r for r in out if r["spur"]]
    tx = [r for r in out if r["tx_dbc"] is not None]
    return {"tones": out, "worst": min(judged, key=lambda r: r["spur"]["margin_db"]) if judged else None, "tx_worst": max(tx, key=lambda r: r["tx_dbc"]) if tx else None,
            "n_not_judged": len(out) - len(judged)}


def pin_tones(ripple: dict, key: str, corner: str) -> list[dict]:
    return ripple["groups"][key][corner]["tones"]


# ----------------------------------------------------------------------------------------------------------------------- SNS-03
def kv_at_vtune(vtune_v: float) -> float:
    t = IN.vco_tuning()
    return float(np.interp(vtune_v, t["vtune_25c_v"], t["kv_25c_hz_per_v"]))


def vco_fm(ripple: dict, corner: str) -> dict[str, Any]:
    """FM of the VCO from the ripple at U10's VCC. Typical: the sheet's 12 MHz/V at the 5.75 GHz tuning gain. Bound: pushing taken proportional to the tuning gain (it is given at Vtune = 5 V only), so
    the equivalent tune-line voltage is v x 12 MHz/V / Kv(5 V) at every band point (A-PUSH)."""
    tau = IN.leakage()["delay_s"][corner]
    kv5 = kv_at_vtune(SH.PUSH_VTUNE_V)

    def fn_of(fg):
        kv = IN.pll(fg, "main")["kv_hz_per_v"]
        push = SH.PUSH_HZ_PER_V if corner == "typ" else SH.PUSH_HZ_PER_V * max(1.0, kv / kv5)

        def fn(t):
            beta = t["v"] * push / kv * TU.h_rad_per_v(fg, "main", t["f_hz"])
            return {"tx_dbc": sideband_dbc(beta), "leak_dbc": TU.leakage_spur(beta, t["f_hz"], tau)}
        return fn
    r = evaluate(pin_tones(ripple, "U10:20", corner), fn_of, pll_points(corner), corner)
    r["push_hz_per_v"] = SH.PUSH_HZ_PER_V
    r["kv5_hz_per_v"] = kv5
    return r


def gain_sens(part: str, corner: str) -> dict[str, Any]:
    """dB per volt of the stage gain at its supply pin and the way it was found."""
    v = {"U14": IN.rail_v("5V")["nom"], "U9": IN.rail_v("3V0")["nom"], "U13": IN.rail_v("3V0")["nom"], "U11": IN.rail_v("3V0")["nom"], "U16": IN.rail_v("3V0")["nom"], "U29": IN.rail_v("5V")["nom"], "U29V": IN.rail_v("5V")["nom"], "U29T": IN.rail_v("5V")["nom"]}[part]
    if part in ("U9", "U13"):
        s = SH.trf37a73_db_per_v(5800.0)
        return {"db_per_v": s[corner], "kind": "sheet", "page": s["page"], "figure": s["figure"], "v_rail": v}
    if part == "U29":
        s = SH.adl5802_db_per_v()
        return {"db_per_v": s[corner], "kind": "sheet", "page": s["page"], "figure": s["figure"], "v_rail": v}
    if part in ("U29V", "U29T"):                  # VSET (R49 off 5VF, round 2 G3) alone, and VPOS and VSET together: the two swings of one 5VF ripple, added (coherent, the bound)
        s = SH.adl5802_vset_db_per_v()
        if part == "U29T":
            s0 = SH.adl5802_db_per_v()
            s = {**s, "typ": s["typ"] + s0["typ"], "worst": s["worst"] + s0["worst"]}
        return {"db_per_v": s[corner], "kind": "sheet", "page": s["page"], "figure": s["figure"], "v_rail": v}
    return {"db_per_v": SH.proportional_db_per_v(v), "kind": "bound", "page": None, "figure": "no gain against supply in the sheet: gain proportional to the supply (8.686 / V dB per volt)", "v_rail": v}


def am_stage(ripple: dict, groups: list[str], part: str, corner: str) -> dict[str, Any]:
    """AM of one stage (or of the stages of one part, their gain swings added) from the tones at its supply pin groups."""
    s = gain_sens(part, corner)
    base = pin_tones(ripple, groups[0], corner)
    tones = []
    for i, t in enumerate(base):
        swing = sum(gain_sens(part, corner)["db_per_v"] * pin_tones(ripple, g, corner)[i]["v"] for g in groups)       # dB peak, the stages' swings added (coherent: the bound)
        tones.append({"n": t["n"], "f_hz": t["f_hz"], "v": swing})

    def fn_of(_):
        def fn(t):
            m = t["v"] / SH.DB_PER_NEPER
            return {"tx_dbc": sideband_dbc(m), "leak_dbc": sideband_dbc(m)}
        return fn
    r = evaluate(tones, fn_of, [None], corner)
    r["sens"] = s
    return r


# ----------------------------------------------------------------------------------------------------------------------- SNS-06
def clock_effects(tones: list[dict], corner: str) -> dict[str, Any]:
    """Tones at the Y2 and U6 supply pin (the same net, behind FB1) as: FM of the TCXO (the sheet's static coefficient; bound = the larger of that and the edge-timing bound), timing shift of U6's
    edge to the PLL reference input, and timing shift of U6's edge to the ADC clock (edge-timing bound: the sheet gives the rise time only)."""
    vdd = IN.rail_v("3V3D")["nom"]
    tau = IN.leakage()["delay_s"][corner]
    f_y2, f_pll, f_adc = IN.clock_hz("y2"), IN.clock_hz("u6_clk1"), IN.clock_hz("u6_clk2")
    rise = SH.PL133_RISE_TYP_S if corner == "typ" else SH.PL133_RISE_MAX_S
    s_t = SH.edge_timing_s_per_v(rise, vdd)
    coef = SH.tcxo_coeff_per_v(vdd)
    f_b = IN.leakage()["beat_hz"][corner]

    def chain(beta_ref_fn):
        def fn_of(fg):
            def fn(t):
                beta = beta_ref_fn(t) * 10 ** (closed_db(fg, t["f_hz"]) / 20)
                return {"tx_dbc": sideband_dbc(beta), "leak_dbc": TU.leakage_spur(beta, t["f_hz"], tau)}
            return fn
        return fn_of

    def y2_beta(t):
        static = f_y2 * coef * t["v"] / t["f_hz"]
        return static if corner == "typ" else max(static, 2 * math.pi * f_y2 * s_t * t["v"])
    pts = pll_points(corner)
    out = {"y2_fm": evaluate(tones, chain(y2_beta), pts, corner),
           "u6_ref": evaluate(tones, chain(lambda t: 2 * math.pi * f_pll * s_t * t["v"]), pts, corner)}

    def adc_fn(_):
        def fn(t):
            beta = 2 * math.pi * f_b * s_t * t["v"]
            return {"tx_dbc": None, "leak_dbc": sideband_dbc(beta)}
        return fn
    out["u6_adc"] = evaluate(tones, adc_fn, [None], corner)
    f_edge = IN.if_band_hz()[1]          # the upper edge of the IF band of if_adc: the largest IF tone the timing shift acts on
    out["u6_adc"]["f_edge_hz"] = f_edge
    out["u6_adc"]["dbc_at_edge"] = max(sideband_dbc(2 * math.pi * f_edge * s_t * t["v"]) for t in tones)
    out["edge_s_per_v"] = s_t
    out["tcxo_per_v"] = coef
    return out


# ----------------------------------------------------------------------------------------------------------------------- 3V3D load noise
def noise_deck(source: str, corner: str, groups: list[dict]) -> tuple[str, list[str]]:
    """The deck of `paths.deck` turned round: the regulator outputs of `source` are AC voltage sources of 1 V (the noise or the load-step ripple a regulator puts on its rail), no current
    injection and no PSRR block; the volts at each pin net are then the ratio of the pin's ripple to its rail's."""
    d, probes = PA.deck(source, PA.CORNERS[corner], groups)
    keep = [ln for ln in d.splitlines() if not (ln.startswith(("Iin", "Rb0", "Lb0", "Cb0", ".ac")) or (ln.startswith("X") and "PSRR_" in ln))]
    keep.insert(1, "* regulator outputs driven by 1 V AC sources: voltage transfer from each rail to each pin net")
    for _, rail, _ in PA.SOURCES[source]["regs"]:
        keep.append(f"Vn_{rail} {PA.RAIL_NODE[rail]} 0 DC 0 AC 1")
    keep.append(f".ac {NOISE_GRID}")
    return "\n".join(keep), probes


def jobs(groups: list[dict]) -> list[dict]:
    out = []
    for corner in ("typ", "worst", "worst_lo"):
        d, p = noise_deck("3V8", corner, groups)
        out.append({"name": f"noise/3V8/{corner}", "deck": d, "probes": p})
    return out


def transfer(corner: str, groups: list[dict]) -> Any:
    """The stored voltage-transfer deck of a corner; the worst corner is the list of its damped and low-damping decks (`paths.SEARCHED`), searched at each frequency by `paths.zt_at`."""
    from analysis.supply_noise.sim import ripple_ac as RA
    return [RA.load(noise_deck("3V8", c, groups)[0]) for c in PA.SEARCHED[corner]] if corner in PA.SEARCHED else RA.load(noise_deck("3V8", corner, groups)[0])


def load_tones(corner: str, groups: list[dict], res: dict[str, Any]) -> dict[str, Any]:
    """The 3V3D rail ripple at the lines of a rectangular FPGA current pulse train and its path to the Y2 and U6 supply pin.

    A-FPGA (an assumption, not a sheet or hand-over figure): the FPGA load swings by the step the power hand-over publishes for U25 (typical to maximum load, 0.484 A), once per chirp (the
    ADC data is written during the ramp), with U25's published 1 us edge, as a pulse of the ramp's duty at the chirp repetition rate. The rail voltage is the line current times
    U25's output impedance (RPK in parallel with L, from the step response; flat above the loop corner, no capacitor credit past it)."""
    s = IN.step("U25")
    z = RG.zout_pair(s, corner)
    ch = IN.chirp()["main"]
    prf, duty = ch["repetition_hz"], ch["ramp_s"] * ch["repetition_hz"]
    g = next(g for g in groups if g["key"] == "Y2:4")
    tones = []
    k = 1
    while k * prf <= load_f_max_hz():
        f = k * prf
        i_k = 2 * s["step_a"] * abs(math.sin(k * math.pi * duty)) / (k * math.pi) * abs(np.sinc(f * s["edge_s"]))
        w = 2 * math.pi * f * z["tau_s"]
        v_rail = i_k * z["rpk_ohm"] * w / math.sqrt(1 + w * w)
        t_pin = PA.zt_at(res, PA.probe_of(g), f)
        tones.append({"n": k, "f_hz": f, "v": v_rail * t_pin, "v_rail": v_rail, "i_a": i_k, "transfer": t_pin})
        k += 1
    return {"tones": tones, "step_a": s["step_a"], "edge_s": s["edge_s"], "prf_hz": prf, "duty": duty, "rpk_ohm": z["rpk_ohm"], "tau_s": z["tau_s"]}
