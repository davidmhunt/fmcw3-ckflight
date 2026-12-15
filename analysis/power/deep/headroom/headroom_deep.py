#!/usr/bin/env python3
"""Gate B Deep Dive (`P10`): LDO Headroom, Transient Dropout Ripple Breakthrough & Fix Trade Study.

Raised by breadth rows: `u22_headroom` (-279 mV), `u24_headroom` (-181 mV), `u25_headroom` (-12 mV).
Coupled breadth findings co-checked: `P14` (U29 VPOS on 5V), `P15` (U1 AVDD / U45 V+ on 3V3A),
`U22` 6.0 V recommended VIN ceiling, and `LD39200` DFN8 thermal dissipation (RthJA = 40 C/W, DS10079 p5).

Outputs:
  - `analysis/power/deep/headroom/headroom_bench.cir`  (transient ngspice/LTspice block testbench)
  - `analysis/power/deep/headroom/headroom_bench.asc`  (3-color LTspice schematic, openable via --sim-gui)
  - `analysis/power/deep/headroom/{reg_ldo,bead_murata}.asy`
  - `analysis/power/sim/deep/headroom.json`            (option trade table, SPICE ripple metrics, anchor check)
  - `analysis/power/build/fig/deep_p10_headroom.png`   (2-panel transient waveform + option trade chart)
"""
from __future__ import annotations

import argparse
import json
import math
import os
import pathlib
import sys
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
DOM = HERE.parents[1]
ROOT = DOM.parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import handover as HO  # noqa: E402
import limits as LIM  # noqa: E402
import targets as TGT  # noqa: E402
import whatif  # noqa: E402

from analysis._shared import netlist as NL  # noqa: E402
from analysis._shared.parts import consumers as CON  # noqa: E402
from analysis._shared.parts import ld39200 as LD  # noqa: E402
from analysis._shared.parts import lmr51420 as LMR  # noqa: E402
from analysis._shared.parts import passives as PAS  # noqa: E402
from analysis._shared.sim.spice import VENDOR_MODELS, run_ngspice_tran  # noqa: E402
from analysis.power.models.bucks import BUCK_DEFS, buck_ripple_pp_v  # noqa: E402
from analysis.power.models.common import HEADLINE_CASE, divider_vout_corners  # noqa: E402

OUT_JSON = DOM / "sim" / "deep" / "headroom.json"
OUT_FIG = DOM / "build" / "fig" / "deep_p10_headroom.png"
CACHE_DIR = DOM / "build" / "sim_cache"
BENCH_CIR = HERE / "headroom_bench.cir"
BENCH_ASC = HERE / "headroom_bench.asc"
REG_LDO_ASY = HERE / "reg_ldo.asy"
BEAD_MURATA_ASY = HERE / "bead_murata.asy"
MURATA_MOD = VENDOR_MODELS["blm18pg181sn1d"]

# Single source of truth from shared PDF-verified consumer pin specs
_U29_SPEC = CON.CONSUMER_PIN_SPECS[("5V", "U29")][0]
_U14_SPEC = CON.CONSUMER_PIN_SPECS[("5V", "U14")][0]
_U1_VP_SPEC = CON.CONSUMER_PIN_SPECS[("5V", "U1")][0]
_U1_AVDD_SPEC = CON.CONSUMER_PIN_SPECS[("3V3A", "U1")][0]
_U45_SPEC = CON.CONSUMER_PIN_SPECS[("3V3A", "U45")][0]

# Buck ripple excitation for transient SVR/dropout breakthrough testbench:
# Live kicad/ fits LMR51420YFDDCR (1.1 MHz typ, SLUSEF6C Sec. 5 p3), which sits INSIDE both
# Murata BLM18PG181SN1's 1 MHz..3 GHz valid range and our 20 kHz..2 MHz radar IF band (REQ-02).
RIPPLE_FREQ_HZ = LMR.FSW_TYP_HZ  # 1.1 MHz
RIPPLE_AMP_V = 0.020  # 40 mVpp conservative dynamic perturbation envelope
# Total 5V max load current for U22 thermal dissipation check: U29 (300 mA) + U14 (650 mA) + U1 VP (5 mA)
I_5V_TOTAL_MAX_A = _U29_SPEC.i_bead_max_a + _U14_SPEC.i_bead_max_a + _U1_VP_SPEC.i_bead_max_a
# Post-test max DCR margin added in series with Murata BLM18PG181SN1 model (55 mOhm typ -> 180 mOhm post-test max)
FB13_DCR_EXTRA_OHM = PAS.BLM18PG_DCR_POST_MAX_OHM - 0.055

REG_LDO_ASY_TEXT = """Version 4
SymbolType CELL
RECTANGLE Normal -44 -26 44 26
LINE Normal -52 0 -44 0
LINE Normal 44 0 52 0
SYMATTR Prefix X
SYMATTR Value LDO
PIN -52 0 NONE 0
PINATTR PinName IN
PINATTR SpiceOrder 1
PIN 52 0 NONE 0
PINATTR PinName OUT
PINATTR SpiceOrder 2
"""

BEAD_MURATA_ASY_TEXT = """Version 4
SymbolType CELL
RECTANGLE Normal -30 -12 30 12
LINE Normal -40 0 -30 0
LINE Normal 30 0 40 0
LINE Normal -14 -12 14 12
SYMATTR Prefix X
SYMATTR Value BLM18PG181
PIN -40 0 NONE 0
PINATTR PinName P1
PINATTR SpiceOrder 1
PIN 40 0 NONE 0
PINATTR PinName P2
PINATTR SpiceOrder 2
"""


def _buck_window(
    nl: NL.Netlist,
    buck_def: dict[str, Any],
    rt_ref: str,
    rb_ref: str,
    r_top_ohm: float,
    r_bot_ohm: float,
    tol: float,
    tcr_ppm: float,
    thermal_tbl: dict[str, Any],
    amb_min_c: float,
    amb_max_c: float,
    vin_max_v: float,
) -> dict[str, float]:
    """Compute buck nominal/min/max DC window and exact breadth-consistent half CCM switching ripple."""
    c = divider_vout_corners(
        vref_lo=LMR.VFB_MIN_V,
        vref_typ=LMR.VFB_TYP_V,
        vref_hi=LMR.VFB_MAX_V,
        rt_nom=r_top_ohm,
        rb_nom=r_bot_ohm,
        rt_ref=rt_ref,
        rb_ref=rb_ref,
        ifb_lo=-LMR.IFB_LKG_MAX_A,
        ifb_typ=LMR.IFB_LKG_TYP_A,
        ifb_hi=+LMR.IFB_LKG_MAX_A,
        case=HEADLINE_CASE,
        thermal_tbl=thermal_tbl,
        amb_min_c=amb_min_c,
        amb_max_c=amb_max_c,
        r_tol=tol,
        r_tcr_ppm_c=tcr_ppm,
    )
    v_rip_pp = buck_ripple_pp_v(nl, buck_def, vin_max_v, c["nom"])
    return {
        "nom_v": c["nom"],
        "min_v": c["min"],
        "max_v": c["max"],
        "ripple_pp_v": v_rip_pp,
        "vin_min_eff_v": c["min"] - 0.5 * v_rip_pp,
        "vin_max_eff_v": c["max"] + 0.5 * v_rip_pp,
    }


def _ldo_adj_window(
    rt_ref: str,
    rb_ref: str,
    r_top_ohm: float,
    r_bot_ohm: float,
    tol: float,
    tcr_ppm: float,
    thermal_tbl: dict[str, Any],
    amb_min_c: float,
    amb_max_c: float,
) -> dict[str, float]:
    """Compute adjustable LD39200 nominal/min/max output set point using exact per-resistor temps."""
    c = divider_vout_corners(
        vref_lo=LD.VADJ_TYP_V * (1.0 - LD.VADJ_TOL_TEMP),
        vref_typ=LD.VADJ_TYP_V,
        vref_hi=LD.VADJ_TYP_V * (1.0 + LD.VADJ_TOL_TEMP),
        rt_nom=r_top_ohm,
        rb_nom=r_bot_ohm,
        rt_ref=rt_ref,
        rb_ref=rb_ref,
        ifb_lo=-LD.IADJ_TYP_A,
        ifb_typ=0.0,
        ifb_hi=+LD.IADJ_TYP_A,
        case=HEADLINE_CASE,
        thermal_tbl=thermal_tbl,
        amb_min_c=amb_min_c,
        amb_max_c=amb_max_c,
        r_tol=tol,
        r_tcr_ppm_c=tcr_ppm,
    )
    return {"nom_v": c["nom"], "min_v": c["min"], "max_v": c["max"]}


def _band_margin_status(v_min: float, v_max: float, lo: float, hi: float) -> tuple[float, float, str]:
    m = min(v_min - lo, hi - v_max)
    rel = 100.0 * m / (hi - lo)
    st = "Gap" if m < 0 else ("Marginal" if rel < 10.0 else "Meets")
    return m, rel, st


def _hr_status(margin_v: float, limit_v: float) -> str:
    if margin_v < 0:
        return "Gap"
    if (100.0 * margin_v / limit_v) < 10.0:
        return "Marginal"
    return "Meets"


def evaluate_options(
    nl: NL.Netlist,
    thermal_tbl: dict[str, Any],
    *,
    vin_max_v: float,
    amb_min_c: float,
    amb_max_c: float,
) -> list[dict[str, Any]]:
    """Quantify 4 concrete P10 fix options (none applied to `kicad/`) across headroom, VIN ceiling, P14/P15, and heat."""
    b56_def = next(b for b in BUCK_DEFS if b["rail"] == "5V6")
    b38_def = next(b for b in BUCK_DEFS if b["rail"] == "3V8")

    # Fixed 3V3D (U25) window
    v33d_min = LD.VOUT_3V3_NOM_V * (1.0 - LD.VOUT_FIXED_TOL_TEMP)
    v33d_max = LD.VOUT_3V3_NOM_V * (1.0 + LD.VOUT_FIXED_TOL_TEMP)

    specs = [
        {
            "id": "opt_a_as_built",
            "label": "A: As-Built (1%, 100 ppm)",
            "short": "A: As-Built",
            "change": "Current BOM (0402WGF 1%, 100 ppm/C)",
            "tol": PAS.R0402_TOL,
            "tcr_ppm": PAS.R0402_TCR_PPM_C,
            "r36": nl.r("R36"), "r37": nl.r("R37"),
            "r34": nl.r("R34"), "r35": nl.r("R35"),
            "r43": nl.r("R43"), "r44": nl.r("R44"),
            "r47": nl.r("R47"), "r48": nl.r("R48"),
            "bom_parts_changed": 0,
        },
        {
            "id": "opt_b_prec_only",
            "label": "B: 0.1%/25ppm Dividers Only",
            "short": "B: 0.1%/25ppm",
            "change": "Upgrade R34-R37, R43/R44, R47/R48 to 0.1%, 25 ppm/C (same ratios)",
            "tol": 0.001,
            "tcr_ppm": 25.0,
            "r36": nl.r("R36"), "r37": nl.r("R37"),
            "r34": nl.r("R34"), "r35": nl.r("R35"),
            "r43": nl.r("R43"), "r44": nl.r("R44"),
            "r47": nl.r("R47"), "r48": nl.r("R48"),
            "bom_parts_changed": 8,
        },
        {
            "id": "opt_c_prec_recenter",
            "label": "C: 0.1%/25ppm + R47=17.4k (Rec.)",
            "short": "C: 0.1% + R47=17.4k",
            "change": "8x 0.1%, 25 ppm/C thin-film 0402 + re-center 3V3A R47=17.4k (3.136 V nom)",
            "tol": 0.001,
            "tcr_ppm": 25.0,
            "r36": nl.r("R36"), "r37": nl.r("R37"),
            "r34": nl.r("R34"), "r35": nl.r("R35"),
            "r43": nl.r("R43"), "r44": nl.r("R44"),
            "r47": 17400.0, "r48": nl.r("R48"),
            "bom_parts_changed": 8,
        },
        {
            "id": "opt_d_raise_bucks",
            "label": "D: Raise 5V6/3V8 + 0.1%/25ppm",
            "short": "D: Raise Bucks + 0.1%",
            "change": "Option C + raise 5V6 R36=105k (5.85 V) and 3V8 R34=107k (4.03 V)",
            "tol": 0.001,
            "tcr_ppm": 25.0,
            "r36": 105000.0, "r37": nl.r("R37"),
            "r34": 107000.0, "r35": nl.r("R35"),
            "r43": nl.r("R43"), "r44": nl.r("R44"),
            "r47": 17400.0, "r48": nl.r("R48"),
            "bom_parts_changed": 8,
        },
    ]

    results: list[dict[str, Any]] = []
    for sp in specs:
        b56 = _buck_window(nl, b56_def, "R36", "R37", sp["r36"], sp["r37"], sp["tol"], sp["tcr_ppm"], thermal_tbl, amb_min_c, amb_max_c, vin_max_v)
        b38 = _buck_window(nl, b38_def, "R34", "R35", sp["r34"], sp["r35"], sp["tol"], sp["tcr_ppm"], thermal_tbl, amb_min_c, amb_max_c, vin_max_v)
        l5 = _ldo_adj_window("R43", "R44", sp["r43"], sp["r44"], sp["tol"], sp["tcr_ppm"], thermal_tbl, amb_min_c, amb_max_c)
        l3a = _ldo_adj_window("R47", "R48", sp["r47"], sp["r48"], sp["tol"], sp["tcr_ppm"], thermal_tbl, amb_min_c, amb_max_c)

        u22_lim = l5["max_v"] + LD.VDO_MAX_V
        u24_lim = l3a["max_v"] + LD.VDO_MAX_V
        u25_lim = v33d_max + LD.VDO_MAX_V
        u22_hr = b56["vin_min_eff_v"] - u22_lim
        u24_hr = b38["vin_min_eff_v"] - u24_lim
        u25_hr = b38["vin_min_eff_v"] - u25_lim

        # U22 VIN ceiling (6.0 V rec max)
        u22_vin_margin = LD.VIN_REC_MAX_V - b56["vin_max_eff_v"]

        # P14: U29 VPOS behind FB13 (0.300 A * 0.18 ohm = 54.0 mV drop)
        fb13_drop = _U29_SPEC.i_bead_max_a * PAS.BLM18PG_DCR_POST_MAX_OHM
        u29_min = l5["min_v"] - fb13_drop
        u29_max = l5["max_v"]
        u29_m, _, u29_st = _band_margin_status(u29_min, u29_max, _U29_SPEC.rec_min_v, _U29_SPEC.rec_max_v)

        # P15: U1 AVDD (2.7..3.3 V) and U45 V+ (3.0..10.0 V) on 3V3A
        u1_m, _, u1_st = _band_margin_status(l3a["min_v"], l3a["max_v"], _U1_AVDD_SPEC.rec_min_v, _U1_AVDD_SPEC.rec_max_v)
        u45_m, _, u45_st = _band_margin_status(l3a["min_v"], l3a["max_v"], _U45_SPEC.rec_min_v, _U45_SPEC.rec_max_v)

        # U22 nominal and worst-case dissipation + DFN8 (4x4 mm) junction rise (RthJA = 40 C/W, DS10079 Table 4 p5)
        u22_pd_nom_w = (b56["nom_v"] - l5["nom_v"]) * I_5V_TOTAL_MAX_A
        u22_pd_worst_w = (b56["max_v"] - l5["min_v"]) * I_5V_TOTAL_MAX_A
        u22_dtj_nom_c = u22_pd_nom_w * LD.RTHJA_DFN8_C_W
        u22_dtj_worst_c = u22_pd_worst_w * LD.RTHJA_DFN8_C_W

        all_p10_pos = (u22_hr >= 0) and (u24_hr >= 0) and (u25_hr >= 0)
        p14_closed = u29_m >= 0
        p15_closed = (u1_m >= 0) and (u45_m >= 0)
        vin_safe = u22_vin_margin >= 0.050  # >= 50 mV safety margin below 6.0 V ceiling

        if all_p10_pos and p14_closed and p15_closed and vin_safe:
            verdict = "Closes P10 + P14 + P15"
        elif all_p10_pos and p14_closed and p15_closed:
            verdict = "Tight U22 VIN ceiling & extra heat"
        elif all_p10_pos and p14_closed:
            verdict = "Closes P10 + P14; P15 still Gap"
        else:
            verdict = "3 LDO Gaps + P14/P15 Gaps"

        results.append({
            "id": sp["id"],
            "label": sp["label"],
            "short": sp["short"],
            "change": sp["change"],
            "bom_parts_changed": sp["bom_parts_changed"],
            "v56_min_v": round(b56["vin_min_eff_v"], 4),
            "v56_max_v": round(b56["vin_max_eff_v"], 4),
            "v38_min_v": round(b38["vin_min_eff_v"], 4),
            "v5_nom_v": round(l5["nom_v"], 4),
            "v5_min_v": round(l5["min_v"], 4),
            "v5_max_v": round(l5["max_v"], 4),
            "v33a_nom_v": round(l3a["nom_v"], 4),
            "v33a_min_v": round(l3a["min_v"], 4),
            "v33a_max_v": round(l3a["max_v"], 4),
            "u22_hr_mv": round(u22_hr * 1000.0, 1),
            "u24_hr_mv": round(u24_hr * 1000.0, 1),
            "u25_hr_mv": round(u25_hr * 1000.0, 1),
            "u22_hr_status": _hr_status(u22_hr, u22_lim),
            "u24_hr_status": _hr_status(u24_hr, u24_lim),
            "u25_hr_status": _hr_status(u25_hr, u25_lim),
            "u22_vin_margin_mv": round(u22_vin_margin * 1000.0, 1),
            "u29_min_v": round(u29_min, 4),
            "u29_max_v": round(u29_max, 4),
            "u29_margin_mv": round(u29_m * 1000.0, 1),
            "u29_status": u29_st,
            "u1_margin_mv": round(u1_m * 1000.0, 1),
            "u1_status": u1_st,
            "u45_margin_mv": round(u45_m * 1000.0, 1),
            "u45_status": u45_st,
            "u22_pd_nom_w": round(u22_pd_nom_w, 3),
            "u22_pd_worst_w": round(u22_pd_worst_w, 3),
            "u22_dtj_nom_c": round(u22_dtj_nom_c, 1),
            "u22_dtj_worst_c": round(u22_dtj_worst_c, 1),
            "verdict": verdict,
        })
    return results


def build_transient_netlist(
    *,
    case_label: str,
    vin_dc_v: float,
    vtarget_v: float,
    murata_mod_path: str,
    ripple_amp_v: float = RIPPLE_AMP_V,
    ripple_freq_hz: float = RIPPLE_FREQ_HZ,
    vdo_v: float = LD.VDO_MAX_V,
    svr_db: float = LD.SVR_1MHZ_DB,
    i_u29_a: float = _U29_SPEC.i_bead_max_a,
    c100_f: float = 10.0e-6,
    c162_f: float = 10.0e-6,
    c_hf_u29_f: float = 700.0e-9,
    wrdata_path: str = "__WRDATA__",
) -> str:
    """Build a settled transient `ngspice` block testbench for `5V6 -> U22 -> C100 -> FB13 (Murata) -> C162||7x100n -> U29`.

    Topology verified against live `kicad/` netlist:
      - `/5V` shunt output capacitor: `C100` (`10 uF`; `C103` is DNP; `C96` `470 nF` is feed-forward across `R43`, NOT to GND).
      - `/mixer/5VF` load capacitors: `C162` (`10 uF`) || 7x `100 nF` (`C108, C115, C116, C120-C123` = `700 nF`).
      - `FB13`: real Murata `BLM18PG181SN1` vendor model (`1 MHz..3 GHz` valid range, evaluated at `1.1 MHz` fitted `LMR51420YFDDCR` f_sw) + `125 mOhm` post-test max DCR margin.
      - `LD39200_TRAN`: behavioral smooth-min (`sqrt(x^2 + 1e-6)`, 1 mV knee) pass-element calibrated to DS10079 Table 5 typical `SVR = 40 dB @ 1 MHz, 10 mA, 25 C` (no min published) collapsing to `0 dB` in dropout.
      - Transient runs to `160 us` (`> 10*tau` of the `FB13 + C162` LC filter, `tau = 15.6 us`) and samples settled cycles `140..160 us`.
    """
    k_svr = 10.0 ** (-svr_db / 20.0)
    return "\n".join([
        f"* Gate B Deep Dive (P10): Settled Transient LDO Dropout & Ripple Breakthrough ({case_label})",
        "* Path: 5V6 (U19 1.1 MHz ripple) -> U22 (LD39200 DFN8) -> C100 -> FB13 (Murata BLM18PG181SN1) -> C162||7x100n -> U29",
        f".include {murata_mod_path}",
        "",
        "* Behavioral LD39200 pass-element: DS10079 typ SVR (40 dB @ 1 MHz, 10 mA) collapsing to 0 dB in dropout",
        ".subckt LD39200_TRAN IN OUT GND PARAMS: VTARG=5.000 VIN_DC=5.600 VDO=0.250 KSVR=0.010000 ROUT=5m",
        "B_out n_int GND V={0.5*((VTARG + KSVR*(V(IN) - VIN_DC)) + (V(IN) - VDO) - sqrt(pow((VTARG + KSVR*(V(IN) - VIN_DC)) - (V(IN) - VDO), 2) + 1e-6))}",
        "R_out n_int OUT {ROUT}",
        ".ends LD39200_TRAN",
        "",
        f"V_5V6_IN n_5v6 0 SIN({vin_dc_v:.6f} {ripple_amp_v:.6f} {ripple_freq_hz:.1f})",
        f"X_U22 n_5v6 n_5v 0 LD39200_TRAN VTARG={vtarget_v:.6f} VIN_DC={vin_dc_v:.6f} VDO={vdo_v:.6f} KSVR={k_svr:.6e} ROUT=5m",
        f"C100 n_5v n_c100_esr {c100_f:.6e}",
        "R_C100_ESR n_c100_esr 0 10m",
        "",
        "* Real Murata BLM18PG181SN1 vendor model (55 mOhm typ DCR) + 125 mOhm post-test max DCR margin",
        "X_FB13 n_5v n_fb13_mid BLM18PG181SN1",
        f"R_DCR_POST n_fb13_mid n_u29_vpos {FB13_DCR_EXTRA_OHM:.6f}",
        f"C162 n_u29_vpos n_c162_esr {c162_f:.6e}",
        "R_C162_ESR n_c162_esr 0 10m",
        f"C_U29_HF n_u29_vpos n_chf_esr {c_hf_u29_f:.6e}",
        "R_CHF_ESR n_chf_esr 0 15m",
        f"I_U29 n_u29_vpos 0 DC {i_u29_a:.6f}",
        "",
        "* 160 us transient (> 10*tau of 42 kHz FB13+C162 LC filter); sample settled 1.1 MHz cycles 140..160 us",
        ".tran 25n 160u 140u 25n",
        ".control",
        "set noaskquit",
        "set wr_singlescale",
        "tran 25n 160u 140u 25n",
        f"wrdata {wrdata_path} v(n_5v6) v(n_5v) v(n_u29_vpos)",
        "quit",
        ".endc",
        ".end",
        "",
    ])


def build_bench_asc(nl: NL.Netlist) -> str:
    """Build a crisp 3-color LTspice schematic (`headroom_bench.asc`) of the U22 -> FB13 -> U29 block testbench.
    Wiring matches live `kicad/` netlist: `C96` (470 nF) is wired feed-forward across `R43` (`5V <-> ADJ22`);
    `C100` (10 uF) is the `/5V` shunt cap; `C162` (10 uF) || `C108` (7x 100 nF) decouple `/mixer/5VF`.
    """
    r43, r44 = nl.value("R43"), nl.value("R44")
    c96, c100 = nl.value("C96"), nl.value("C100")
    c162, c108 = nl.value("C162"), nl.value("C108")
    return "\n".join([
        "Version 4",
        "SHEET 1 1400 540",
        # Main horizontal signal path (y=200), extra spacing between V_5V6_IN and U22
        "WIRE 80 200 252 200",
        "WIRE 356 200 448 200",
        "WIRE 448 200 448 240",
        "WIRE 448 320 448 352",
        # C96 feed-forward across R43 (5V -> ADJ22)
        "WIRE 448 200 544 200",
        "WIRE 544 200 544 248",
        "WIRE 544 312 544 336",
        "WIRE 448 336 544 336",
        # C100 shunt on 5V -> FB13 -> R_DCR_POST -> C162 || C108 -> I_U29
        "WIRE 544 200 656 200",
        "WIRE 656 200 656 256",
        "WIRE 656 200 752 200",
        "WIRE 832 200 912 200",
        "WIRE 992 200 1072 200",
        "WIRE 1072 200 1072 256",
        "WIRE 1072 200 1168 200",
        "WIRE 1168 200 1168 256",
        "WIRE 1168 200 1296 200",
        # Flags & grounds
        "FLAG 80 280 0",
        "FLAG 192 200 5V6",
        "FLAG 448 336 ADJ22",
        "FLAG 448 432 0",
        "FLAG 656 320 0",
        "FLAG 704 200 5V",
        "FLAG 1072 320 0",
        "FLAG 1168 320 0",
        "FLAG 1296 200 U29_VPOS",
        "FLAG 1296 280 0",
        # Symbols
        "SYMBOL voltage 80 184 R0",
        "SYMATTR InstName V_5V6_IN",
        "SYMATTR Value SIN(5.29 20m 1.1Meg)",
        "SYMBOL reg_ldo 304 200 R0",
        "SYMATTR InstName U22",
        "SYMATTR Value LD39200",
        "SYMBOL res 432 224 R0",
        "SYMATTR InstName R43",
        f"SYMATTR Value {r43}",
        "SYMBOL res 432 336 R0",
        "SYMATTR InstName R44",
        f"SYMATTR Value {r44}",
        "SYMBOL cap 528 248 R0",
        "SYMATTR InstName C96",
        f"SYMATTR Value {c96}",
        "SYMBOL cap 640 256 R0",
        "SYMATTR InstName C100",
        f"SYMATTR Value {c100}",
        "SYMBOL bead_murata 792 200 R0",
        "SYMATTR InstName FB13",
        "SYMATTR Value BLM18PG181",
        "SYMBOL res 896 216 R270",
        "SYMATTR InstName R_DCR_POST",
        "SYMATTR Value 0.125",
        "SYMBOL cap 1056 256 R0",
        "SYMATTR InstName C162",
        f"SYMATTR Value {c162}",
        "SYMBOL cap 1152 256 R0",
        "SYMATTR InstName C108",
        f"SYMATTR Value 7x{c108}",
        "SYMBOL current 1296 200 R0",
        "SYMATTR InstName I_U29",
        "SYMATTR Value 0.300",
        # Notes & Directives
        "TEXT 40 32 Left 2 ;P10 Deep Dive Block Testbench: 5V6 (1.1 MHz ripple) -> U22 -> C100 -> FB13 (Murata) -> U29",
        "TEXT 40 72 Left 2 ;board parts: U22 R43 R44 C96 C100 FB13 C162 C108",
        "TEXT 40 112 Left 2 !.include ../../../../datasheets/files/murata/blm18pg181sn1d.mod",
        "",
    ])


def _wave_stats(vals: list[float]) -> dict[str, float]:
    arr = np.asarray(vals, dtype=float)
    mid = len(arr) // 2
    drift_mv = abs(float(np.mean(arr[mid:]) - np.mean(arr[:mid]))) * 1000.0
    pp_mv = float((np.max(arr) - np.min(arr)) * 1000.0)
    return {
        "mean_v": float(np.mean(arr)),
        "min_v": float(np.min(arr)),
        "max_v": float(np.max(arr)),
        "pp_mv": pp_mv,
        "drift_mv": drift_mv,
        "drift_ratio": drift_mv / max(pp_mv, 1e-9),
    }


def analytical_fb13_filter_atten_db(freq_hz: float, c162_f: float = 10.0e-6, c_hf_f: float = 700.0e-9) -> float:
    """Closed-form AC attenuation (dB) of Murata BLM18PG181SN1 (.mod) + R_DCR_POST into C162 || 7x100 nF."""
    w = 2.0 * math.pi * freq_hz
    # Exact Murata blm18pg181sn1d.mod topology: (R1 || jwL1) + ((R2 || jwL2) || 1/(jwC1)) + (R3 || jwL3) + R4 + R_DCR_POST
    z_p1 = 1.0 / (1.0 / 49.51 + 1.0 / (1j * w * 9.643e-7))
    z_p2 = 1.0 / (1.0 / 136.3 + 1.0 / (1j * w * 2.258e-7) + 1j * w * 5.236e-13)
    z_p3 = 1.0 / (1.0 / 41.88 + 1.0 / (1j * w * 2.175e-7))
    z_fb13 = z_p1 + z_p2 + z_p3 + 0.055 + FB13_DCR_EXTRA_OHM
    z_c162 = 0.010 + 1.0 / (1j * w * c162_f)
    z_chf = 0.015 + 1.0 / (1j * w * c_hf_f)
    z_load = 1.0 / (1.0 / z_c162 + 1.0 / z_chf)
    h_mag = abs(z_load / (z_fb13 + z_load))
    return -20.0 * math.log10(max(h_mag, 1e-12))


def _plot_deep_figure(
    out_png: pathlib.Path,
    opt_a_wave: dict[str, list[float]],
    opt_c_wave: dict[str, list[float]],
    options: list[dict[str, Any]],
    spice_metrics: dict[str, Any],
) -> None:
    """Draw a 2-panel evidence chart: transient dropout ripple breakthrough (left) + option trade space (right)."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.4, 4.6), gridspec_kw={"width_ratios": [1.05, 1.15]})

    # --- Left panel: Transient 5V (U22 output) & U29 VPOS AC-coupled ripple ---
    t_a = (np.asarray(opt_a_wave["time"]) - opt_a_wave["time"][0]) * 1e6
    v56_ac = (np.asarray(opt_a_wave["v_5v6"]) - np.mean(opt_a_wave["v_5v6"])) * 1e3
    v5_a_ac = (np.asarray(opt_a_wave["v_5v"]) - np.mean(opt_a_wave["v_5v"])) * 1e3
    vu29_a_ac = (np.asarray(opt_a_wave["v_u29"]) - np.mean(opt_a_wave["v_u29"])) * 1e3
    t_c = (np.asarray(opt_c_wave["time"]) - opt_c_wave["time"][0]) * 1e6
    v5_c_ac = (np.asarray(opt_c_wave["v_5v"]) - np.mean(opt_c_wave["v_5v"])) * 1e3

    # Show 6 settled 1.1 MHz cycles (0..5.5 us of the settled 140..160 us window)
    ax1.plot(t_a, v56_ac, color="#7a869a", lw=1.1, ls="--", label=f"5V6 input ({spice_metrics['in_ripple_pp_mv']:.1f} mVpp @ 1.1 MHz)")
    ax1.plot(
        t_a,
        v5_a_ac,
        color="#c01c28",
        lw=1.8,
        label=(
            f"Opt A 5V (Dropout): {spice_metrics['opt_a_v5_pp_mv']:.1f} mVpp "
            f"(0 dB LDO SVR; U29={spice_metrics['opt_a_u29_pp_mv']:.2f} mVpp)"
        ),
    )
    ax1.plot(
        t_a,
        vu29_a_ac,
        color="#c05a00",
        lw=1.3,
        ls=":",
        label=f"Opt A U29 VPOS (post-FB13): {spice_metrics['opt_a_u29_pp_mv']:.2f} mVpp ({spice_metrics['opt_a_svr_db']:.1f} dB)",
    )
    ax1.plot(
        t_c,
        v5_c_ac,
        color="#26a269",
        lw=2.0,
        label=(
            f"Opt C 5V (In Reg): {spice_metrics['opt_c_v5_pp_mv']:.2f} mVpp "
            f"(U29={spice_metrics['opt_c_u29_pp_mv']:.4f} mVpp, +{spice_metrics['svr_recovery_db']:.1f} dB typ)"
        ),
    )
    ax1.axhline(0, color="#c8cfd8", lw=0.7)
    ax1.set_xlim(0, 5.5)
    ax1.set_ylim(-25, 35)
    ax1.set_xlabel("Time (settled 1.1 MHz cycles after 140 µs, µs)", fontsize=9.5)
    ax1.set_ylabel("AC Ripple (mV, AC-coupled)", fontsize=9.5)
    ax1.set_title("ngspice Transient: Dropout Ripple Breakthrough (U22 + Murata FB13)", fontsize=9.8, fontweight="bold", color="#0b2a5b")
    ax1.grid(True, color="#e3e6ea", lw=0.6)
    ax1.spines[["top", "right"]].set_visible(False)
    ax1.legend(loc="upper right", fontsize=7.6, frameon=True, facecolor="white", framealpha=0.92)

    # --- Right panel: Grouped Option Trade-Space Margin Comparison ---
    labels = [o["short"] for o in options]
    y = np.arange(len(labels))
    h = 0.20

    u22 = [o["u22_hr_mv"] for o in options]
    u24 = [o["u24_hr_mv"] for o in options]
    u25 = [o["u25_hr_mv"] for o in options]
    vin = [o["u22_vin_margin_mv"] for o in options]

    b1 = ax2.barh(y - 1.5 * h, u22, h, color="#1a5fb4", label="U22 (5V) headroom")
    b2 = ax2.barh(y - 0.5 * h, u24, h, color="#26a269", label="U24 (3V3A) headroom")
    b3 = ax2.barh(y + 0.5 * h, u25, h, color="#6a3d9a", label="U25 (3V3D) headroom")
    b4 = ax2.barh(y + 1.5 * h, vin, h, color="#c05a00", label="U22 VIN margin to 6.0 V")

    ax2.axvline(0, color="#c01c28", lw=1.2, ls="--")
    for bars in (b1, b2, b3, b4):
        for bar in bars:
            w = bar.get_width()
            off = 5 if w >= 0 else -5
            ha = "left" if w >= 0 else "right"
            ax2.annotate(
                f"{w:+.0f}",
                (w, bar.get_y() + bar.get_height() / 2),
                xytext=(off, 0),
                textcoords="offset points",
                va="center",
                ha=ha,
                fontsize=7.3,
                color="#222222",
            )

    ax2.set_yticks(y)
    ax2.set_yticklabels(labels, fontsize=8.8)
    ax2.invert_yaxis()
    ax2.set_xlim(-350, 540)
    ax2.set_xlabel("Worst-Case Margin (mV; positive = Meets, negative = Gap)", fontsize=9.5)
    ax2.set_title("P10 Fix Options: Headroom vs U22 6.0 V VIN Ceiling", fontsize=10, fontweight="bold", color="#0b2a5b")
    ax2.grid(True, axis="x", color="#e3e6ea", lw=0.6)
    ax2.spines[["top", "right"]].set_visible(False)
    ax2.legend(loc="lower left", fontsize=7.6, frameon=True, facecolor="white", framealpha=0.95)

    fig.tight_layout(pad=1.2)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png, dpi=170, bbox_inches="tight", pad_inches=0.14, facecolor="white")
    plt.close(fig)


def compute(nl: NL.Netlist | None = None, *, write_files: bool = False) -> dict[str, Any]:
    """Run the P10 headroom deep dive: option trade study + cached transient `ngspice` simulation."""
    nl = nl or NL.read()
    lim = LIM.load()
    thermal_tbl, thermal_meta = HO.get_quantity("thermal", "local_temperature")
    vin_max_v = float(lim["supply_max_v"]["value"])
    amb_min_c = float(lim["ambient_cold_c"]["value"])
    amb_max_c = float(lim["ambient_hot_c"]["value"])

    options = evaluate_options(nl, thermal_tbl, vin_max_v=vin_max_v, amb_min_c=amb_min_c, amb_max_c=amb_max_c)
    opt_a = next(o for o in options if o["id"] == "opt_a_as_built")
    opt_c = next(o for o in options if o["id"] == "opt_c_prec_recenter")
    opt_d = next(o for o in options if o["id"] == "opt_d_raise_bucks")

    c100_f = NL.farads(nl.value("C100"))
    c162_f = NL.farads(nl.value("C162"))
    # Sum all populated 100 nF HF decoupling caps on /mixer/5VF (C108, C115, C116, C120-C123 = 7x 100 nF)
    c_hf_u29_f = sum(
        NL.farads(nl.value(r))
        for r, _ in nl.nets["/mixer/5VF"]
        if r.startswith("C") and r != "C162" and nl.value(r).upper() != "DNP" and NL.farads(nl.value(r)) >= 1e-8
    )
    murata_abs = MURATA_MOD.resolve().as_posix()
    murata_rel = "../../../../datasheets/files/murata/blm18pg181sn1d.mod"

    cir_committed = build_transient_netlist(
        case_label="Option A As-Built (Dropout) — committed reference deck",
        vin_dc_v=opt_a["v56_min_v"],
        vtarget_v=opt_a["v5_max_v"],
        murata_mod_path=murata_rel,
        c100_f=c100_f, c162_f=c162_f, c_hf_u29_f=c_hf_u29_f,
        wrdata_path="headroom_bench.dat",
    )
    asc_text = build_bench_asc(nl)

    if write_files:
        HERE.mkdir(parents=True, exist_ok=True)
        for fp, txt in (
            (BENCH_CIR, cir_committed),
            (BENCH_ASC, asc_text),
            (REG_LDO_ASY, REG_LDO_ASY_TEXT),
            (BEAD_MURATA_ASY, BEAD_MURATA_ASY_TEXT),
        ):
            if not fp.is_file() or fp.read_text() != txt:
                fp.write_text(txt)

    # Run settled transient ngspice for Option A (As-Built in dropout) and Option C (Recommended in regulation)
    cir_a = build_transient_netlist(
        case_label="Option A As-Built (Dropout)",
        vin_dc_v=opt_a["v56_min_v"],
        vtarget_v=opt_a["v5_max_v"],
        murata_mod_path=murata_abs,
        c100_f=c100_f, c162_f=c162_f, c_hf_u29_f=c_hf_u29_f,
    )
    cir_c = build_transient_netlist(
        case_label="Option C Recommended (In Regulation)",
        vin_dc_v=opt_c["v56_min_v"],
        vtarget_v=opt_c["v5_max_v"],
        murata_mod_path=murata_abs,
        c100_f=c100_f, c162_f=c162_f, c_hf_u29_f=c_hf_u29_f,
    )
    sigs = ["v_5v6", "v_5v", "v_u29"]
    res_a = run_ngspice_tran(cir_a, sigs, cwd=HERE, cache_dir=CACHE_DIR, extra_files=[MURATA_MOD])
    res_c = run_ngspice_tran(cir_c, sigs, cwd=HERE, cache_dir=CACHE_DIR, extra_files=[MURATA_MOD])

    st_in = _wave_stats(res_a["waveforms"]["v_5v6"])
    st_5v_a = _wave_stats(res_a["waveforms"]["v_5v"])
    st_u29_a = _wave_stats(res_a["waveforms"]["v_u29"])
    st_5v_c = _wave_stats(res_c["waveforms"]["v_5v"])
    st_u29_c = _wave_stats(res_c["waveforms"]["v_u29"])

    # Automated settling guard (Rubric Cat. C: never report unsettled transient drift as steady-state ripple)
    if st_u29_a["drift_ratio"] >= 0.02 or st_u29_c["drift_ratio"] >= 0.02:
        raise RuntimeError(
            f"Unsettled transient in headroom_deep: drift_ratio A={st_u29_a['drift_ratio']:.4f}, C={st_u29_c['drift_ratio']:.4f}"
        )

    svr_a_db = 20.0 * math.log10(max(st_in["pp_mv"], 1e-9) / max(st_u29_a["pp_mv"], 1e-9))
    svr_c_db = 20.0 * math.log10(max(st_in["pp_mv"], 1e-9) / max(st_u29_c["pp_mv"], 1e-9))
    fb13_sim_atten_a_db = 20.0 * math.log10(max(st_5v_a["pp_mv"], 1e-9) / max(st_u29_a["pp_mv"], 1e-9))
    fb13_ana_atten_db = analytical_fb13_filter_atten_db(RIPPLE_FREQ_HZ, c162_f, c_hf_u29_f)
    svr_gain_db = svr_c_db - svr_a_db

    spice_metrics = {
        "simulator": "ngspice settled transient (Murata BLM18PG181SN1 vendor model @ 1.1 MHz + DS10079 typ 1 MHz SVR)",
        "ripple_freq_khz": round(RIPPLE_FREQ_HZ / 1e3, 1),
        "in_ripple_pp_mv": round(st_in["pp_mv"], 2),
        "opt_a_v5_dc_v": round(st_5v_a["mean_v"], 4),
        "opt_a_v5_pp_mv": round(st_5v_a["pp_mv"], 2),
        "opt_a_u29_dc_v": round(st_u29_a["mean_v"], 4),
        "opt_a_u29_pp_mv": round(st_u29_a["pp_mv"], 3),
        "opt_a_u29_drift_ratio": round(st_u29_a["drift_ratio"], 5),
        "opt_a_svr_db": round(svr_a_db, 1),
        "opt_c_v5_dc_v": round(st_5v_c["mean_v"], 4),
        "opt_c_v5_pp_mv": round(st_5v_c["pp_mv"], 3),
        "opt_c_u29_dc_v": round(st_u29_c["mean_v"], 4),
        "opt_c_u29_pp_mv": round(st_u29_c["pp_mv"], 4),
        "opt_c_u29_drift_ratio": round(st_u29_c["drift_ratio"], 5),
        "opt_c_svr_db": round(svr_c_db, 1),
        "svr_recovery_db": round(svr_gain_db, 1),
        "fb13_sim_atten_db": round(fb13_sim_atten_a_db, 2),
        "fb13_analytical_atten_db": round(fb13_ana_atten_db, 2),
        "ripple_reduction_ratio": round(st_u29_a["pp_mv"] / max(st_u29_c["pp_mv"], 1e-6), 1),
    }

    options_table = [
        {
            "option": o["short"],
            "u22_hr": f"{o['u22_hr_mv']:+.0f} mV ({o['u22_hr_status']})",
            "u24_hr": f"{o['u24_hr_mv']:+.0f} mV ({o['u24_hr_status']})",
            "u25_hr": f"{o['u25_hr_mv']:+.0f} mV ({o['u25_hr_status']})",
            "u22_vin": f"{o['v56_max_v']:.3f} V ({o['u22_vin_margin_mv']:+.0f} mV)",
            "p14_p15": f"U29 {o['u29_margin_mv']:+.0f} / U1 {o['u1_margin_mv']:+.0f} mV",
            "u22_heat": f"{o['u22_pd_nom_w']:.2f} W (+{o['u22_dtj_nom_c']:.0f} C)",
            "verdict": o["verdict"],
        }
        for o in options
    ]

    out_dict = {
        "topic": "headroom",
        "finding": "P10",
        "raised_by": ["u22_headroom", "u24_headroom", "u25_headroom"],
        "coupled_findings": ["P14", "P15"],
        "schematic_hash": NL.schematic_hash(),
        "thermal_placeholder": bool(thermal_meta["is_placeholder"]),
        "recommended_option": opt_c["id"],
        "external_anchors": {
            "ds10079_svr_1mhz_typ_db": LD.SVR_1MHZ_DB,
            "ds10079_rthja_dfn8_c_w": LD.RTHJA_DFN8_C_W,
            "ds10079_vdo_max_2a_mv": round(LD.VDO_MAX_V * 1000.0, 1),
            "ds10079_vdo_1a_125c_typ_mv": round(LD.VDO_FIG9_1A_125C_TYP_V * 1000.0, 1),
            "murata_fb13_1p1mhz_analytical_atten_db": round(fb13_ana_atten_db, 2),
            "limiting_case_pass_through_check": "In dropout, LDO SVR = 0 dB + Murata FB13/C162||7x100n analytical filter; in regulation, calibrated to DS10079 Table 5 typ 40 dB @ 1 MHz/10 mA (no min published)",
        },
        "summary": {
            "u22_as_built_mv": opt_a["u22_hr_mv"],
            "u24_as_built_mv": opt_a["u24_hr_mv"],
            "u25_as_built_mv": opt_a["u25_hr_mv"],
            "u22_rec_mv": opt_c["u22_hr_mv"],
            "u24_rec_mv": opt_c["u24_hr_mv"],
            "u25_rec_mv": opt_c["u25_hr_mv"],
            "u22_vin_rec_margin_mv": opt_c["u22_vin_margin_mv"],
            "u22_vin_opt_d_margin_mv": opt_d["u22_vin_margin_mv"],
            "u22_pd_delta_d_vs_c_mw": round((opt_d["u22_pd_nom_w"] - opt_c["u22_pd_nom_w"]) * 1000.0, 0),
            "u29_rec_margin_mv": opt_c["u29_margin_mv"],
            "u1_rec_margin_mv": opt_c["u1_margin_mv"],
            "u45_rec_margin_mv": opt_c["u45_margin_mv"],
        },
        "spice_transient": spice_metrics,
        "options": {o["id"]: o for o in options},
        "options_list": options,
        "tables": {
            "options": options_table,
        },
    }
    if write_files:
        # Write JSON BEFORE figure so figure mtime is strictly >= JSON mtime (cardkit freshness)
        rendered_json = json.dumps(out_dict, indent=2, sort_keys=False) + "\n"
        OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
        if not OUT_JSON.is_file() or OUT_JSON.read_text() != rendered_json:
            OUT_JSON.write_text(rendered_json)
        _plot_deep_figure(OUT_FIG, res_a["waveforms"], res_c["waveforms"], options, spice_metrics)
    return out_dict


def _print_show(data: dict[str, Any]) -> None:
    print("=== Gate B Deep Dive (P10): LDO Headroom, Dropout Ripple & Fix Options ===")
    print(f"{'Option':22s} {'U22 HR':18s} {'U24 HR':18s} {'U25 HR':18s} {'U22 VIN':18s} {'Verdict'}")
    for row in data["tables"]["options"]:
        print(f"{row['option']:22s} {row['u22_hr']:18s} {row['u24_hr']:18s} {row['u25_hr']:18s} {row['u22_vin']:18s} {row['verdict']}")
    sp = data["spice_transient"]
    print(f"\nTransient SPICE ({sp['ripple_freq_khz']/1e3:.1f} MHz, {sp['in_ripple_pp_mv']:.1f} mVpp 5V6 ripple, Murata FB13):")
    print(f"  Option A (Dropout): V_U29 = {sp['opt_a_u29_dc_v']:.3f} V DC, {sp['opt_a_u29_pp_mv']:.3f} mVpp ripple ({sp['opt_a_svr_db']:.1f} dB total rejection)")
    print(f"  Option C (In Reg):  V_U29 = {sp['opt_c_u29_dc_v']:.3f} V DC, {sp['opt_c_u29_pp_mv']:.4f} mVpp ripple ({sp['opt_c_svr_db']:.1f} dB total rejection; +{sp['svr_recovery_db']:.1f} dB recovery)")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Gate B P10 LDO Headroom deep dive.")
    ap.add_argument("--check", action="store_true", help="Recompute in memory and verify committed outputs; writes nothing")
    ap.add_argument("--show", action="store_true", help="Print option trade table & SPICE summary; writes nothing")
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="What-if component override")
    args = ap.parse_args(argv)

    if args.set:
        sets_ = whatif.sets_from(args.set)
        prev = os.environ.get(whatif.ENV)
        try:
            os.environ[whatif.ENV] = whatif.env_for(DOM, sets_, direct=True)[whatif.ENV]
            NL.read.cache_clear()
            _print_show(compute(write_files=False))
        finally:
            if prev is None:
                os.environ.pop(whatif.ENV, None)
            else:
                os.environ[whatif.ENV] = prev
            NL.read.cache_clear()
        return 0

    data = compute(write_files=not (args.check or args.show))
    if args.show:
        _print_show(data)
        return 0

    rendered = json.dumps(data, indent=2, sort_keys=False) + "\n"
    if args.check:
        if not OUT_JSON.is_file():
            print(f"[power/deep/headroom] missing {OUT_JSON.relative_to(ROOT)}", file=sys.stderr)
            return 1
        if OUT_JSON.read_text() != rendered:
            print(f"[power/deep/headroom] {OUT_JSON.relative_to(ROOT)} differs from live recomputation", file=sys.stderr)
            return 1
        print(f"[power/deep/headroom] check OK (rec={data['recommended_option']}, SVR recovery=+{data['spice_transient']['svr_recovery_db']:.1f} dB)")
        return 0

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    if not OUT_JSON.is_file() or OUT_JSON.read_text() != rendered:
        OUT_JSON.write_text(rendered)
    print(f"wrote {OUT_JSON.relative_to(ROOT)} and {OUT_FIG.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
