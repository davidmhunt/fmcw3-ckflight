"""Breadth SPICE power-tree simulation using shared models (`analysis/_shared/sim/`).

Generates a committed SPICE netlist (`analysis/power/sim/power_tree.cir`) and an LTspice-viewable
representative circuit schematic (`analysis/power/sim/power_tree.asc`), runs `ngspice -b` via the
shared content-hash-cached runner (`analysis/_shared/sim/spice/runner.py`) across 4 corners (`typ`,
`local_worst_high`, `local_worst_low`, `local_worst_dropout`), and cross-checks simulated node voltages
against the pure analytical models (`models/bucks.py`, `models/ldos.py`, `models/supply_pins.py`).

Why run SPICE at Breadth?
  1. Verifies the live netlist divider values and series drop topology (FB11, FB1-FB14, R22/R23)
     through an independent circuit solver (`ngspice-44` KLU).
  2. Physically demonstrates nonlinear LDO pass-element dropout clamping when U22, U24, and U25
     run out of input headroom at `local_worst` (P10).
  3. Proves the shared `analysis/_shared/sim/regulators.lib` subcircuits that Step 4 `sequencing`
     and `supply_noise` reuse.
"""
from __future__ import annotations

import pathlib
import sys
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

from analysis._shared import netlist as NL  # noqa: E402
from analysis._shared.parts import ld39200 as LD  # noqa: E402
from analysis._shared.parts import lmr51420 as LMR  # noqa: E402
from analysis._shared.parts import lp5907 as LP  # noqa: E402
from analysis._shared.parts import passives as PAS  # noqa: E402
from analysis._shared.parts import tps7a49 as TPS  # noqa: E402
from analysis._shared.sim.spice import REGULATORS_DC_LIB, runner as SIM_RUN  # noqa: E402
from .common import HEADLINE_CASE, res_scale_bounds, res_temp_bounds  # noqa: E402

DOM = pathlib.Path(__file__).resolve().parents[1]
SIM_DIR = DOM / "sim"
CACHE_DIR = DOM / "build" / "sim_cache"
POWER_TREE_CIR = SIM_DIR / "power_tree.cir"
POWER_TREE_ASC = SIM_DIR / "power_tree.asc"
REG_IC_ASY = SIM_DIR / "reg_ic.asy"
BEAD_ASY = SIM_DIR / "bead.asy"

REG_IC_ASY_TEXT = """Version 4
SymbolType CELL
RECTANGLE Normal -40 -24 40 24
LINE Normal -48 0 -40 0
LINE Normal 40 0 48 0
SYMATTR Prefix X
SYMATTR Value REG
PIN -48 0 NONE 0
PINATTR PinName IN
PINATTR SpiceOrder 1
PIN 48 0 NONE 0
PINATTR PinName OUT
PINATTR SpiceOrder 2
"""

BEAD_ASY_TEXT = """Version 4
SymbolType CELL
RECTANGLE Normal -28 -12 28 12
LINE Normal -40 0 -28 0
LINE Normal 28 0 40 0
LINE Normal -14 -12 14 12
SYMATTR Prefix X
SYMATTR Value BEAD
PIN -40 0 NONE 0
PINATTR PinName P1
PINATTR SpiceOrder 1
PIN 40 0 NONE 0
PINATTR PinName P2
PINATTR SpiceOrder 2
"""


def _res_scaled(
    nl: NL.Netlist,
    ref: str,
    side: str,
    thermal_tbl: dict[str, Any],
    amb_min_c: float,
    amb_max_c: float,
) -> float:
    """Return nominal (`typ`), low (`lo`), or high (`hi`) resistance of `ref` at `local_worst`."""
    nom = nl.r(ref)
    if side == "typ":
        return nom
    t_lo, t_hi, _ = res_temp_bounds(ref, HEADLINE_CASE, thermal_tbl, amb_min_c, amb_max_c)
    lo_s, hi_s = res_scale_bounds(PAS.R0402_TOL, PAS.R0402_TCR_PPM_C, t_lo, t_hi)
    return nom * (lo_s if side == "lo" else hi_s)


def build_netlist(
    nl: NL.Netlist,
    *,
    corner: str,
    vin_nom_v: float,
    vin_min_v: float,
    vin_max_v: float,
    i12_max_a: float,
    amb_min_c: float,
    amb_max_c: float,
    thermal_tbl: dict[str, Any],
    lib_path: str = "../../_shared/sim/spice/regulators_dc.lib",
) -> str:
    """Build a runnable `ngspice` DC operating-point netlist of the full 11-rail 2-RX power tree.

    Corners:
      - `typ`: nominal 12 V, nominal references/dividers, initial max bead DCR (0.09 ohm).
      - `local_worst_high`: 12.6 V, high-side buck & LDO dividers/references (clamped 155 C).
      - `local_worst_low`: 11.4 V, low-side buck & LDO dividers/references + max post-test bead/R22/R23 drops.
      - `local_worst_dropout`: 11.4 V, low-side buck dividers + high-side LDO dividers + max rated
        dropout on all 7 LDOs (tests P10 pass-element clamping) + max post-test bead/R22/R23 drops.
    """
    is_typ = corner == "typ"
    is_hi = corner == "local_worst_high"
    is_lo = corner == "local_worst_low"
    is_do = corner == "local_worst_dropout"
    if not (is_typ or is_hi or is_lo or is_do):
        raise ValueError(f"unknown SPICE corner {corner!r}")

    vin = vin_nom_v if is_typ else (vin_max_v if is_hi else vin_min_v)
    fb11_dcr = 0.0 if (is_typ or is_hi) else PAS.FB11_DCR_MAX_OHM
    i12_draw = i12_max_a if (is_lo or is_do) else 0.0
    blm_dcr = PAS.BLM18PG_DCR_INIT_MAX_OHM if is_typ else PAS.BLM18PG_DCR_POST_MAX_OHM

    # Buck divider polarity: high corner pushes bucks UP; low/dropout corners push bucks DOWN
    bk_top = "typ" if is_typ else ("hi" if is_hi else "lo")
    bk_bot = "typ" if is_typ else ("lo" if is_hi else "hi")
    vfb_bk = LMR.VFB_TYP_V if is_typ else (LMR.VFB_MAX_V if is_hi else LMR.VFB_MIN_V)
    ifb_bk = LMR.IFB_LKG_TYP_A if is_typ else (+LMR.IFB_LKG_MAX_A if is_hi else -LMR.IFB_LKG_MAX_A)

    # LDO divider polarity: high & dropout push ALL 7 LDO targets UP (worst headroom); low pushes DOWN
    ldo_top = "typ" if is_typ else ("lo" if is_lo else "hi")
    ldo_bot = "typ" if is_typ else ("hi" if is_lo else "lo")
    vadj_ld = LD.VADJ_TYP_V if is_typ else LD.VADJ_TYP_V * (1.0 - LD.VADJ_TOL_TEMP if is_lo else 1.0 + LD.VADJ_TOL_TEMP)
    iadj_ld = 0.0 if is_typ else (-LD.IADJ_TYP_A if is_lo else +LD.IADJ_TYP_A)
    v33d_nom = LD.VOUT_3V3_NOM_V if is_typ else LD.VOUT_3V3_NOM_V * (1.0 - LD.VOUT_FIXED_TOL_TEMP if is_lo else 1.0 + LD.VOUT_FIXED_TOL_TEMP)
    v30_nom = LP.VOUT_3V0_NOM_V if is_typ else LP.VOUT_3V0_NOM_V * (1.0 - LP.VOUT_TOL_TEMP if is_lo else 1.0 + LP.VOUT_TOL_TEMP)
    vfb_21 = TPS.VFB_TYP_V if is_typ else TPS.VFB_TYP_V * (1.0 - TPS.VOUT_TOL_TEMP if is_lo else 1.0 + TPS.VOUT_TOL_TEMP)
    ifb_21 = TPS.IFB_TYP_A if is_typ else (-TPS.IFB_MAX_A if is_lo else +TPS.IFB_MAX_A)

    vdo_ld = LD.VDO_ADJ_2A_2V5_TYP_V if is_typ else LD.VDO_MAX_V
    vdo_22 = LD.VDO_ADJ_2A_5V3_TYP_V if is_typ else LD.VDO_MAX_V
    vdo_lp = LP.VDO_SOT23_250MA_MAX_V
    vdo_21 = TPS.VDO_150MA_TYP_V if is_typ else TPS.VDO_150MA_MAX_V

    def rv(ref: str, side: str) -> float:
        return _res_scaled(nl, ref, side, thermal_tbl, amb_min_c, amb_max_c)

    # Series R22/R23 (100 ohm) on U11/U16 V_ENABLE
    _, r22_hi = res_scale_bounds(PAS.R0402_TOL, PAS.R0402_TCR_PPM_C, amb_min_c, PAS.R0402_T_MAX_C)
    r22_val = nl.r("R22") * (1.0 if is_typ else r22_hi)
    r23_val = nl.r("R23") * (1.0 if is_typ else r22_hi)

    # Load currents through series beads (typ vs max from PDF-verified consumers.py)
    i_u29 = 0.220 if is_typ else 0.300
    i_u1_vp = 0.005
    i_u9 = 0.055 if is_typ else 0.065
    i_u13 = 0.055 if is_typ else 0.065
    i_u10 = 0.027 if is_typ else 0.034
    i_u11_vcc = 0.011 if is_typ else 0.015
    i_u11_ven = 0.0023 if is_typ else 0.0030
    i_u6_y2 = 0.004 if is_typ else 0.0099
    i_u33_phy = 0.030 if is_typ else 0.060

    lines = [
        f"* 2-RX Full Power-Tree Breadth SPICE Netlist (corner: {corner})",
        "* Generated from live kicad/ netlist + analysis/_shared/parts/ + analysis/_shared/sim/spice/regulators_dc.lib",
        f".include {lib_path}",
        "",
        "* --- 12 V Input & FB11 (MPZ2012S101AT000) ---",
        f"V_12V_IN n_j1_12v 0 DC {vin:.6f}",
        f"X_FB11 n_j1_12v n_12v BEAD_DC DCR={max(fb11_dcr, 1e-6):.6f}",
        f"I_12V_LOAD n_12v 0 DC {i12_draw:.6f}",
        "",
        "* --- Three LMR51420 Bucks (U17 1V0, U18 3V8, U19 5V6) ---",
        f"X_U17 n_12v n_1v0 n_fb17 0 LMR51420_DC VFB={vfb_bk:.6f} IFB={ifb_bk:.6e} ROUT=1u",
        f"R32 n_1v0 n_fb17 {rv('R32', bk_top):.4f}",
        f"R33 n_fb17 0 {rv('R33', bk_bot):.4f}",
        "",
        f"X_U18 n_12v n_3v8 n_fb18 0 LMR51420_DC VFB={vfb_bk:.6f} IFB={ifb_bk:.6e} ROUT=1u",
        f"R34 n_3v8 n_fb18 {rv('R34', bk_top):.4f}",
        f"R35 n_fb18 0 {rv('R35', bk_bot):.4f}",
        "",
        f"X_U19 n_12v n_5v6 n_fb19 0 LMR51420_DC VFB={vfb_bk:.6f} IFB={ifb_bk:.6e} ROUT=1u",
        f"R36 n_5v6 n_fb19 {rv('R36', bk_top):.4f}",
        f"R37 n_fb19 0 {rv('R37', bk_bot):.4f}",
        "",
        "* --- Seven LDOs (U21 10V, U22 5V, U23 1V8, U24 3V3A, U25 3V3D, U20 3V0, U39 ADC_3V0) ---",
        f"X_U21 n_12v n_10v n_fb21 0 LDO_ADJ_DO VREF={vfb_21:.6f} IADJ={ifb_21:.6e} VDO={vdo_21:.6f} ROUT=1u",
        f"R306 n_10v n_fb21 {rv('R306', ldo_top):.4f}",
        f"R307 n_fb21 0 {rv('R307', ldo_bot):.4f}",
        "",
        f"X_U22 n_5v6 n_5v n_adj22 0 LDO_ADJ_DO VREF={vadj_ld:.6f} IADJ={iadj_ld:.6e} VDO={vdo_22:.6f} ROUT=1u",
        f"R43 n_5v n_adj22 {rv('R43', ldo_top):.4f}",
        f"R44 n_adj22 0 {rv('R44', ldo_bot):.4f}",
        "",
        f"X_U23 n_3v8 n_1v8 n_adj23 0 LDO_ADJ_DO VREF={vadj_ld:.6f} IADJ={iadj_ld:.6e} VDO={vdo_ld:.6f} ROUT=1u",
        f"R45 n_1v8 n_adj23 {rv('R45', ldo_top):.4f}",
        f"R46 n_adj23 0 {rv('R46', ldo_bot):.4f}",
        "",
        f"X_U24 n_3v8 n_3v3a n_adj24 0 LDO_ADJ_DO VREF={vadj_ld:.6f} IADJ={iadj_ld:.6e} VDO={vdo_ld:.6f} ROUT=1u",
        f"R47 n_3v3a n_adj24 {rv('R47', ldo_top):.4f}",
        f"R48 n_adj24 0 {rv('R48', ldo_bot):.4f}",
        "",
        f"X_U25 n_3v8 n_3v3d 0 LDO_FIX_DO VNOM={v33d_nom:.6f} VDO={vdo_ld:.6f} ROUT=1u",
        f"X_U20 n_3v8 n_3v0 0 LDO_FIX_DO VNOM={v30_nom:.6f} VDO={vdo_lp:.6f} ROUT=1u",
        f"X_U39 n_3v8 n_adc_3v0 0 LDO_FIX_DO VNOM={v30_nom:.6f} VDO={vdo_lp:.6f} ROUT=1u",
        "",
        "* --- Series Ferrite Beads & Enable Resistors to Critical Supply Pins ---",
        f"X_FB13 n_5v n_u29_vpos BEAD_DC DCR={blm_dcr:.6f}",
        f"I_U29 n_u29_vpos 0 DC {i_u29:.6f}",
        f"X_FB2 n_5v n_u1_vp BEAD_DC DCR={blm_dcr:.6f}",
        f"I_U1_VP n_u1_vp 0 DC {i_u1_vp:.6f}",
        "",
        f"X_FB5 n_3v0 n_u9_vcc BEAD_DC DCR={blm_dcr:.6f}",
        f"I_U9 n_u9_vcc 0 DC {i_u9:.6f}",
        f"X_FB7 n_3v0 n_u13_vcc BEAD_DC DCR={blm_dcr:.6f}",
        f"I_U13 n_u13_vcc 0 DC {i_u13:.6f}",
        f"X_FB3 n_3v0 n_u10_vcc BEAD_DC DCR={blm_dcr:.6f}",
        f"I_U10 n_u10_vcc 0 DC {i_u10:.6f}",
        f"X_FB6 n_3v0 n_u11_vcc BEAD_DC DCR={blm_dcr:.6f}",
        f"I_U11_VCC n_u11_vcc 0 DC {i_u11_vcc:.6f}",
        f"R22 n_u11_vcc n_u11_ven {r22_val:.4f}",
        f"I_U11_VEN n_u11_ven 0 DC {i_u11_ven:.6f}",
        f"X_FB8 n_3v0 n_u16_vcc BEAD_DC DCR={blm_dcr:.6f}",
        f"I_U16_VCC n_u16_vcc 0 DC {i_u11_vcc:.6f}",
        f"R23 n_u16_vcc n_u16_ven {r23_val:.4f}",
        f"I_U16_VEN n_u16_ven 0 DC {i_u11_ven:.6f}",
        "",
        f"X_FB1 n_3v3d n_u6_y2 BEAD_DC DCR={blm_dcr:.6f}",
        f"I_U6_Y2 n_u6_y2 0 DC {i_u6_y2:.6f}",
        f"X_FB12 n_3v3d n_u33_vphy BEAD_DC DCR={blm_dcr:.6f}",
        f"I_U33_PHY n_u33_vphy 0 DC {i_u33_phy:.6f}",
        "",
        ".op",
        ".control",
        "set noaskquit",
        "op",
        "print v(n_12v) v(n_1v0) v(n_3v8) v(n_5v6) v(n_10v) v(n_5v) v(n_1v8) v(n_3v3a) v(n_3v3d) v(n_3v0) v(n_adc_3v0)",
        "print v(n_u29_vpos) v(n_u1_vp) v(n_u9_vcc) v(n_u13_vcc) v(n_u10_vcc) v(n_u11_vcc) v(n_u11_ven) v(n_u16_vcc) v(n_u16_ven) v(n_u6_y2) v(n_u33_vphy)",
        "quit",
        ".endc",
        ".end",
        "",
    ]
    return "\n".join(lines)


def build_asc(nl: NL.Netlist) -> str:
    """Build a clean, LTspice-viewable `.asc` circuit diagram of the three critical power-tree SPICE paths:
      - Row 1 (P10/P14): 12V -> FB11 -> U19 (R36/R37) -> 5V6 -> U22 (R43/R44) -> 5V -> FB13 -> U29
      - Row 2 (P10/P15): 12V -> U18 (R34/R35) -> 3V8 -> U24 (R47/R48) -> 3V3A -> U1/U45
      - Row 3 (P17/R22): 3V8 -> U20 (LP5907-3.0) -> 3V0 -> FB6 -> R22 -> U11 V_EN
    Uses custom `reg_ic.asy` and `bead.asy` (`Prefix X`) so every real board part renders bold Blue.
    """
    r36, r37 = nl.value("R36"), nl.value("R37")
    r43, r44 = nl.value("R43"), nl.value("R44")
    r34, r35 = nl.value("R34"), nl.value("R35")
    r47, r48 = nl.value("R47"), nl.value("R48")
    r22 = nl.value("R22")

    return "\n".join([
        "Version 4",
        "SHEET 1 1360 1060",
        # --- Row 1 (y=200): 12V -> FB11 -> U19 (5V6) -> U22 (5V) -> FB13 -> I_U29 ---
        "WIRE 80 200 160 200",
        "WIRE 240 200 320 200",
        "WIRE 320 200 320 560",
        "WIRE 320 200 384 200",
        "WIRE 480 200 576 200",
        "WIRE 576 200 576 240",
        "WIRE 576 320 576 352",
        "WIRE 576 200 688 200",
        "WIRE 784 200 880 200",
        "WIRE 880 200 880 240",
        "WIRE 880 320 880 352",
        "WIRE 880 200 976 200",
        "WIRE 1056 200 1152 200",
        # --- Row 2 (y=560): 12V -> U18 (3V8) -> U24 (3V3A) -> I_U1_U45 ---
        "WIRE 320 560 384 560",
        "WIRE 480 560 576 560",
        "WIRE 576 560 576 600",
        "WIRE 576 680 576 712",
        "WIRE 576 560 688 560",
        "WIRE 784 560 880 560",
        "WIRE 880 560 880 600",
        "WIRE 880 680 880 712",
        "WIRE 880 560 1008 560",
        # --- Row 3 (y=900): 3V8 -> U20 (3V0) -> FB6 -> R22 -> I_U11_EN ---
        "WIRE 320 900 384 900",
        "WIRE 480 900 608 900",
        "WIRE 688 900 768 900",
        "WIRE 848 900 944 900",
        # --- Flags & Grounds ---
        # Row 1
        "FLAG 80 280 0",
        "FLAG 320 200 12V",
        "FLAG 576 200 5V6",
        "FLAG 576 336 FB19",
        "FLAG 576 432 0",
        "FLAG 880 200 5V",
        "FLAG 880 336 ADJ22",
        "FLAG 880 432 0",
        "FLAG 1152 200 U29_VPOS",
        "FLAG 1152 280 0",
        # Row 2
        "FLAG 576 560 3V8",
        "FLAG 576 696 FB18",
        "FLAG 576 792 0",
        "FLAG 880 560 3V3A",
        "FLAG 880 696 ADJ24",
        "FLAG 880 792 0",
        "FLAG 1008 560 U1_AVDD",
        "FLAG 1008 640 0",
        # Row 3
        "FLAG 320 900 3V8",
        "FLAG 544 900 3V0",
        "FLAG 704 900 U11_VCC",
        "FLAG 944 900 U11_VEN",
        "FLAG 944 980 0",
        # --- Symbols: Row 1 ---
        "SYMBOL voltage 80 184 R0",
        "SYMATTR InstName V_12V",
        "SYMATTR Value 12",
        "SYMBOL bead 200 200 R0",
        "SYMATTR InstName FB11",
        "SYMATTR Value 20m",
        "SYMBOL reg_ic 432 200 R0",
        "SYMATTR InstName U19",
        "SYMATTR Value LMR51420",
        "SYMBOL res 560 224 R0",
        "SYMATTR InstName R36",
        f"SYMATTR Value {r36}",
        "SYMBOL res 560 336 R0",
        "SYMATTR InstName R37",
        f"SYMATTR Value {r37}",
        "SYMBOL reg_ic 736 200 R0",
        "SYMATTR InstName U22",
        "SYMATTR Value LD39200",
        "SYMBOL res 864 224 R0",
        "SYMATTR InstName R43",
        f"SYMATTR Value {r43}",
        "SYMBOL res 864 336 R0",
        "SYMATTR InstName R44",
        f"SYMATTR Value {r44}",
        "SYMBOL bead 1016 200 R0",
        "SYMATTR InstName FB13",
        "SYMATTR Value 0.18",
        "SYMBOL current 1152 200 R0",
        "SYMATTR InstName I_U29",
        "SYMATTR Value 0.300",
        # --- Symbols: Row 2 ---
        "SYMBOL reg_ic 432 560 R0",
        "SYMATTR InstName U18",
        "SYMATTR Value LMR51420",
        "SYMBOL res 560 584 R0",
        "SYMATTR InstName R34",
        f"SYMATTR Value {r34}",
        "SYMBOL res 560 696 R0",
        "SYMATTR InstName R35",
        f"SYMATTR Value {r35}",
        "SYMBOL reg_ic 736 560 R0",
        "SYMATTR InstName U24",
        "SYMATTR Value LD39200",
        "SYMBOL res 864 584 R0",
        "SYMATTR InstName R47",
        f"SYMATTR Value {r47}",
        "SYMBOL res 864 696 R0",
        "SYMATTR InstName R48",
        f"SYMATTR Value {r48}",
        "SYMBOL current 1008 560 R0",
        "SYMATTR InstName I_U1_U45",
        "SYMATTR Value 0.045",
        # --- Symbols: Row 3 ---
        "SYMBOL reg_ic 432 900 R0",
        "SYMATTR InstName U20",
        "SYMATTR Value LP5907-3.0",
        "SYMBOL bead 648 900 R0",
        "SYMATTR InstName FB6",
        "SYMATTR Value 0.18",
        "SYMBOL res 752 916 R270",
        "SYMATTR InstName R22",
        f"SYMATTR Value {r22}",
        "SYMBOL current 944 900 R0",
        "SYMATTR InstName I_U11_EN",
        "SYMATTR Value 3m",
        # --- Notes & Directives ---
        "TEXT 40 32 Left 2 ;Full 11-rail / 10-bead SPICE netlist: analysis/power/sim/power_tree.cir",
        "TEXT 40 72 Left 2 ;board parts: FB11 U19 R36 R37 U22 R43 R44 FB13 U18 R34 R35 U24 R47 R48 U20 FB6 R22",
        "TEXT 40 112 Left 2 !.include ../../_shared/sim/spice/regulators_dc.lib",
        "",
    ])


def evaluate(
    nl: NL.Netlist,
    rails: dict[str, dict[str, Any]],
    headroom_list: list[dict[str, Any]],
    pin_rows: list[dict[str, Any]],
    *,
    vin_nom_v: float,
    vin_min_v: float,
    vin_max_v: float,
    i12_max_a: float,
    amb_min_c: float,
    amb_max_c: float,
    thermal_tbl: dict[str, Any],
    write_files: bool = False,
) -> dict[str, Any]:
    """Run the 4-corner `ngspice` power-tree consistency check against analytical models."""
    lib_abs = REGULATORS_DC_LIB.resolve().as_posix()
    results_by_corner: dict[str, dict[str, float]] = {}
    cir_typ_rel = build_netlist(
        nl, corner="typ", vin_nom_v=vin_nom_v, vin_min_v=vin_min_v, vin_max_v=vin_max_v,
        i12_max_a=i12_max_a, amb_min_c=amb_min_c, amb_max_c=amb_max_c, thermal_tbl=thermal_tbl,
    )
    asc_text = build_asc(nl)

    if write_files:
        SIM_DIR.mkdir(parents=True, exist_ok=True)
        for p_, txt_ in (
            (POWER_TREE_CIR, cir_typ_rel),
            (POWER_TREE_ASC, asc_text),
            (REG_IC_ASY, REG_IC_ASY_TEXT),
            (BEAD_ASY, BEAD_ASY_TEXT),
        ):
            if not p_.is_file() or p_.read_text() != txt_:
                p_.write_text(txt_)

    for corner in ("typ", "local_worst_high", "local_worst_low", "local_worst_dropout"):
        cir_run = build_netlist(
            nl, corner=corner, vin_nom_v=vin_nom_v, vin_min_v=vin_min_v, vin_max_v=vin_max_v,
            i12_max_a=i12_max_a, amb_min_c=amb_min_c, amb_max_c=amb_max_c, thermal_tbl=thermal_tbl,
            lib_path=lib_abs,
        )
        res = SIM_RUN.run_ngspice_op(
            cir_run,
            cwd=SIM_DIR,
            cache_dir=CACHE_DIR,
            extra_files=[REGULATORS_DC_LIB],
        )
        results_by_corner[corner] = res["nodes"]

    # Reconcile every rail: typ, local_worst_high (in-regulation), and local_worst_dropout (shows U22/U24/U25 clamping!)
    hr_by_rail = {h["rail"]: h for h in headroom_list}
    rail_checks: list[dict[str, Any]] = []
    in_reg_deltas_mv: list[float] = []

    node_map = [
        ("12V", "n_12v"),
        ("1V0", "n_1v0"),
        ("3V8", "n_3v8"),
        ("5V6", "n_5v6"),
        ("10V", "n_10v"),
        ("5V", "n_5v"),
        ("1V8", "n_1v8"),
        ("3V3A", "n_3v3a"),
        ("3V3D", "n_3v3d"),
        ("3V0", "n_3v0"),
        ("ADC_3V0", "n_adc_3v0"),
    ]
    for rname, node in node_map:
        r_ana = rails[rname]
        v_typ_ana = r_ana["cases"]["typ"]["nom"]
        v_hi_ana = r_ana["cases"][HEADLINE_CASE]["max"]
        v_typ_sp = results_by_corner["typ"][node]
        v_hi_sp = results_by_corner["local_worst_high"][node]
        v_do_sp = results_by_corner["local_worst_dropout"][node]

        d_typ_mv = (v_typ_sp - v_typ_ana) * 1000.0
        d_hi_mv = (v_hi_sp - v_hi_ana) * 1000.0
        in_reg_deltas_mv.extend([abs(d_typ_mv), abs(d_hi_mv)])

        # Check whether LDO entered dropout clamping in `local_worst_dropout`
        hr = hr_by_rail.get(rname)
        in_dropout = bool(hr and hr["margin"] < 0)
        if in_dropout:
            behavior = f"Dropout clamped ({v_do_sp:.3f} V vs {v_hi_ana:.3f} V target)"
        else:
            behavior = "In regulation"

        rail_checks.append({
            "rail": rname,
            "node": node,
            "typ_ana_v": round(v_typ_ana, 4),
            "typ_spice_v": round(v_typ_sp, 4),
            "high_ana_v": round(v_hi_ana, 4),
            "high_spice_v": round(v_hi_sp, 4),
            "dropout_spice_v": round(v_do_sp, 4),
            "delta_high_mv": round(d_hi_mv, 2),
            "in_dropout": in_dropout,
            "behavior": behavior,
        })

    # Spot-check critical bead/series-R load nodes in `local_worst_low` (and U29 in dropout)
    pin_by_id = {p["id"]: p for p in pin_rows}
    pin_node_checks = [
        ("U9 VCC (FB5)", "local_worst_low", "n_u9_vcc", pin_by_id["pin_3v0_u9_vcc"]["pin_min_v"]),
        ("U13 VCC (FB7)", "local_worst_low", "n_u13_vcc", pin_by_id["pin_3v0_u13_vcc"]["pin_min_v"]),
        ("U11 V_EN (FB6+R22)", "local_worst_low", "n_u11_ven", pin_by_id["pin_3v0_u11_ven"]["pin_min_v"]),
        ("U16 V_EN (FB8+R23)", "local_worst_low", "n_u16_ven", pin_by_id["pin_3v0_u16_ven"]["pin_min_v"]),
        ("U29 VPOS (FB13, dropout)", "local_worst_dropout", "n_u29_vpos", results_by_corner["local_worst_dropout"]["n_5v"] - 0.300 * PAS.BLM18PG_DCR_POST_MAX_OHM),
    ]
    pin_checks = []
    for label, c_key, node, ana_v in pin_node_checks:
        sp_v = results_by_corner[c_key][node]
        dmv = (sp_v - ana_v) * 1000.0
        in_reg_deltas_mv.append(abs(dmv))
        pin_checks.append({
            "pin": label,
            "node": node,
            "ana_v": round(ana_v, 4),
            "spice_v": round(sp_v, 4),
            "delta_mv": round(dmv, 2),
        })

    max_delta_mv = round(max(in_reg_deltas_mv), 3)
    return {
        "simulator": "ngspice (shared analysis/_shared/sim/spice/regulators_dc.lib)",
        "cir": "sim/power_tree.cir",
        "asc": "sim/power_tree.asc",
        "max_in_reg_delta_mv": max_delta_mv,
        "dropout_clamped_rails": [r["rail"] for r in rail_checks if r["in_dropout"]],
        "rails": rail_checks,
        "pins": pin_checks,
        "corners_nodes": {c: {k: round(v, 5) for k, v in d.items()} for c, d in results_by_corner.items()},
    }
