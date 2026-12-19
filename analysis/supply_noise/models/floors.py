"""The receive floor set by phase noise on the TX leakage, and by the regulators' own noise (`brd-06` step 7: SNS-07, SNS-08).

SNS-07. The formula of `spec/limits.yaml` `leakage_phase_noise_dbm_hz` (status open), applied at the condition it is defined for: a beat frequency f in the IF band, the leakage's own delay tau,

    S_leak(f) = P_tx - isolation + L(f) + 10 log10(4 sin^2(pi f tau))        [dBm/Hz]

with P_tx and the delay from `rf_chain` (typical: 20.8 dBm, 1 ns; worst: the high TX power, 10 ns), the isolation of the same hand-over (a placeholder: the user's antennas), L(f) the total phase noise of `clocks` at offset f
(dBc/Hz, 5.75 GHz typical; every stable band point of the as-built 40 MHz PFD case for the worst; the 20 MHz case separately), against the thermal floor of the `if_adc` board noise figure (dBm/Hz at the
antenna port, typical vented) at the same f. The margin is that floor less S_leak; the isolation at which S_leak equals the floor is 40 dB plus the negative of that margin.

SNS-08. A regulator's voltage noise density v_n(f) (V per root Hz, `sheets.py`: TPS7A4901 and LP5907 plots) at a sensitive pin is v_n times the voltage transfer of its rail to the pin (the stored decks
`noise/3V8/*`: bead and decoupling; U7's pin on 10V has no series element, transfer 1). Then:
  VCO       v_eq = v_n K_push / K_v on the tune line (pushing as in `modulation.py`), phase density |H(f)|^2 v_eq^2 (`clocks` tune-line transfer), L = S_phi / 2, then the SNS-07 formula
  tune line v_n of U21 through U7's supply rejection (TLV172 Figure 6, MODE of the corner) and the stage's noise gain, phase density as above
  gain stages the AM density (S v_n / 8.686)^2 per Hz on the leakage (no range correlation; both sidebands fall at f): P_leak + 10 log10 of it
and the row is the largest of S - floor over the IF band grid.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from analysis.supply_noise.models import regulators as RG
from analysis.supply_noise import inputs as IN
from analysis.supply_noise.models import modulation as MO
from analysis.supply_noise.models import paths as PA
from analysis.supply_noise.models import sheets as SH
from analysis.supply_noise.models import tune as TU


def grid_hz() -> list[float]:
    nf = IN.board_nf()
    lo, hi = nf["band_hz"]
    return [f for f in nf["frequency_hz"] if lo <= f <= hi]


def floor_dbm_hz(f_hz: float) -> float:
    """The thermal floor of the board noise figure at the antenna port (typical vented, as built), dBm/Hz, log-frequency interpolation."""
    nf = IN.board_nf()
    return float(np.interp(math.log(f_hz), np.log(nf["frequency_hz"]), nf["typ_dbm_hz"]))


def pn_dbc_hz(f_ghz: float, case: str, f_hz: float) -> float:
    p = IN.phase_noise(f_ghz, case)
    return float(np.interp(math.log(f_hz), np.log(p["offset_hz"]), p["total_dbc_hz"]))


def pm_points(case: str, corner: str) -> list[float]:
    """Band points of the phase-noise table of one PFD case that the loop is stable at (the typical corner takes 5.75 GHz)."""
    ok = [float(k.split("@")[0]) for k in IN.pll_points() if k.endswith("@" + case) and IN.pll(float(k.split("@")[0]), case)["stable"] and IN.phase_noise(float(k.split("@")[0]), case)]
    return [TU.PLL_MAIN_TYP] if corner == "typ" else ok


def leak_carrier_dbm(corner: str) -> float:
    return IN.tx_power()["typ_dbm" if corner == "typ" else "high_dbm"] - IN.leakage()["isolation_db"]


def range_corr_db(f_hz: float, corner: str) -> float:
    """10 log10(4 sin^2(pi f tau)) of the formula."""
    return 10 * math.log10(4 * math.sin(math.pi * f_hz * IN.leakage()["delay_s"][corner]) ** 2)


def leakage_noise(case: str, corner: str) -> dict[str, Any]:
    """SNS-07: S_leak over the IF band grid and the band points; the point with the least margin to the floor."""
    best, pts = None, []
    for fg in pm_points(case, corner):
        for f in grid_hz():
            f_b = IN.leakage()["beat_hz"][corner]
            s_at_f = leak_carrier_dbm(corner) + pn_dbc_hz(fg, case, f) + range_corr_db(f, corner)
            # the noise at the output frequency f comes from the offsets |f - f_b| and f + f_b of the LO phase noise (the leakage carrier is itself a beat at f_b): the larger of the two is kept
            f_off = max((max(abs(f - f_b), 1.0), f + f_b), key=lambda o: pn_dbc_hz(fg, case, o) + range_corr_db(o, corner))
            s = leak_carrier_dbm(corner) + pn_dbc_hz(fg, case, f_off) + range_corr_db(f_off, corner)
            fl = floor_dbm_hz(f)
            r = {"f_hz": f, "f_off_hz": f_off, "shift_db": s - s_at_f, "beat_hz": f_b, "band_ghz": fg, "l_dbc_hz": pn_dbc_hz(fg, case, f_off), "rc_db": range_corr_db(f_off, corner), "s_dbm_hz": s, "floor_dbm_hz": fl, "margin_db": fl - s, "iso_for_floor_db": IN.leakage()["isolation_db"] + (s - fl),
                 "p_leak_dbm": leak_carrier_dbm(corner), "tau_s": IN.leakage()["delay_s"][corner], "p_tx_dbm": IN.tx_power()["typ_dbm" if corner == "typ" else "high_dbm"]}
            pts.append(r)
            if best is None or r["margin_db"] < best["margin_db"]:
                best = r
    return {"top": best, "points": pts}


# ----------------------------------------------------------------------------------------------------------------------- SNS-08
def reg_noise_v(reg: str, f_hz: float, corner: str) -> tuple[float, bool]:
    """V per root Hz of U20 (LP5907) or U21 (TPS7A4901) at f and whether f lies past the end of the sheet's plot (typical holds the last value, worst the largest of the curve)."""
    if reg == "U20":
        return (SH.LP5907_NOISE_TYP if corner == "typ" else SH.LP5907_NOISE_MAX) * 1e-6, False
    past = f_hz > SH.TPS_NOISE[-1][0]
    return SH.noise_density_uv(SH.TPS_NOISE, f_hz, "last" if corner == "typ" else "max") * 1e-6, past


def _pick(rows: list[dict]) -> dict:
    return min(rows, key=lambda r: r["margin_db"])


def supply_noise(groups: list[dict], noise_res: dict[str, dict], corner: str) -> dict[str, Any]:
    """SNS-08: the four mechanisms over the IF band grid. `noise_res[corner]` is the stored voltage-transfer deck result."""
    res = noise_res[corner]
    g = {x["key"]: x for x in groups}
    mode = 0 if corner == "typ" else 2
    kv5 = MO.kv_at_vtune(SH.PUSH_VTUNE_V)
    out: dict[str, list[dict]] = {"vco": [], "tune": [], "gain_blocks": [], "lnas": []}
    sens_gb = MO.gain_sens("U9", corner)["db_per_v"]
    sens_lna = MO.gain_sens("U11", corner)["db_per_v"]
    for fg in pm_points("main", corner):
        kv = IN.pll(fg, "main")["kv_hz_per_v"]
        push = SH.PUSH_HZ_PER_V if corner == "typ" else SH.PUSH_HZ_PER_V * max(1.0, kv / kv5)
        for f in grid_hz():
            fl = floor_dbm_hz(f)
            h = TU.h_rad_per_v(fg, "main", f)
            rc = range_corr_db(f, corner)
            p = leak_carrier_dbm(corner)
            vn20, _ = reg_noise_v("U20", f, corner)
            t_vco = PA.zt_at(res, PA.probe_of(g["U10:20"]), f)
            v_eq = vn20 * t_vco * push / kv
            for key, v_noise in (("vco", v_eq),):
                s_phi = (v_noise * h) ** 2
                s = p + 10 * math.log10(s_phi / 2) + rc
                out[key].append({"f_hz": f, "band_ghz": fg, "v_pin_v": vn20 * t_vco, "v_eq_v": v_noise, "s_dbm_hz": s, "floor_dbm_hz": fl, "margin_db": fl - s})
            vn21, past = reg_noise_v("U21", f, corner)
            out["tune"].append({"f_hz": f, "band_ghz": fg, "past_curve": past, "v_pin_v": vn21})
            for key, (grp, sens) in (("gain_blocks", ("U9:1", sens_gb)), ("lnas", ("U11:6", sens_lna))):
                v_pin = vn20 * PA.zt_at(res, PA.probe_of(g[grp]), f)
                s_a = (sens * v_pin / SH.DB_PER_NEPER) ** 2
                s = p + 10 * math.log10(s_a)
                out[key].append({"f_hz": f, "band_ghz": fg, "v_pin_v": v_pin, "s_dbm_hz": s, "floor_dbm_hz": fl, "margin_db": fl - s, "sens_db_per_v": sens})
    return {"rows": out, "mode": mode}


def tune_line(rows: list[dict], gain: float, corner: str) -> dict[str, Any]:
    """The tune-line mechanism of `supply_noise` completed with U7's rejection and the stage's gain (kept apart because the gain comes from the netlist's R5 and R6)."""
    mode = 0 if corner == "typ" else 2
    out = []
    for r in rows:
        rej = RG.rejection_db("u7_tlv172", r["f_hz"], mode=mode)
        v_tune = r["v_pin_v"] * 10 ** (-rej / 20) * gain
        h = TU.h_rad_per_v(r["band_ghz"], "main", r["f_hz"])
        s = leak_carrier_dbm(corner) + 10 * math.log10((v_tune * h) ** 2 / 2) + range_corr_db(r["f_hz"], corner)
        fl = floor_dbm_hz(r["f_hz"])
        out.append({**r, "rej_u7_db": rej, "v_tune_v": v_tune, "s_dbm_hz": s, "floor_dbm_hz": fl, "margin_db": fl - s})
    return {"rows": out}


def analyse(groups: list[dict], gain: float) -> dict[str, Any]:
    from analysis.supply_noise.sim import ripple_ac as RA
    out: dict[str, Any] = {"missing": [], "leak": {}, "supply": {}}
    for case in ("main", "special"):
        for corner in ("typ", "worst"):
            out["leak"][f"{case}/{corner}"] = leakage_noise(case, corner)
    try:
        noise_res = {c: MO.transfer(c, groups) for c in ("typ", "worst")}
    except FileNotFoundError as e:
        out["missing"].append(str(e))
        return out
    for corner in ("typ", "worst"):
        sn = supply_noise(groups, noise_res, corner)
        sn["rows"]["tune"] = tune_line(sn["rows"]["tune"], gain, corner)["rows"]
        out["supply"][corner] = {k: {"top": _pick(v), "n": len(v), "n_past": sum(1 for r in v if r.get("past_curve"))} for k, v in sn["rows"].items()}
    out["gain"] = gain
    return out
