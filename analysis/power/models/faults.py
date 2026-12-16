"""PWR-09: each regulator output overloaded or shorted, against its inductor, its beads and its source.

A regulator holds its current limit when its output is overloaded or shorted, so the stress is that limit:

- the three LMR51420 bucks: peak and valley limits together give the largest output current of Equation 8, IOUT(max) =
  (ILS + ISC) / 2 (p14); the inductor sees the high-side peak limit ISC; the 12 V input supplies the output power
  divided by an efficiency (A-ETA); a dead short makes the converter hold its valley limit at a duty set by the
  volt-second balance, and hiccup follows (p14);
- the seven linear regulators: the sheet's short-circuit or current limit (LP5907 ISC p5, TPS7A49 ILIM p6, LD39200 ISC
  p7), which passes through the beads between the rail and its loads and is drawn from the regulator's source on top
  of the other loads there.

What the source can give is its own overload range (min, typ, max) for a buck and the rating of CON2 and FB11 for the
12 V input; the demand is the PWR-02 load of the source rail, less the shorted regulator's own load, plus its limit
current. Temperatures of the shorted parts and the duration of the fault are `thermal`'s and PWR-03's; the sheets give
no figure for them here. Page numbers are 1-indexed PDF pages of `datasheets/files/`; `TABLE` registers every datasheet
constant added here so the test can compare it with the page text.
"""
from __future__ import annotations

import pathlib
import sys
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import analysis_kit as AK  # noqa: E402
from analysis._shared import netlist as NL  # noqa: E402
from analysis._shared.parts import passives as PAS  # noqa: E402
from . import bucks as BK  # noqa: E402
from . import dissipation as DIS  # noqa: E402
from . import loads as LD  # noqa: E402
from .common import RAIL_NETS  # noqa: E402

TABLE = AK.Constants()
c = TABLE.const

LMRS = "ti-lmr51420-datasheet"
LPS = "ti-lp5907-datasheet"
TPS = "ti-tps7a49-datasheet"
STS = "st-ld39200-datasheet"

ILS_MIN_A = c("lmr51420_ils_min_a", 1.7, LMRS, 6, "Sec. 7.5 EC ILS_V(OC) low-side valley current limit min", symbol="ILS_V(OC)")
ILS_TYP_A = c("lmr51420_ils_typ_a", 2.5, LMRS, 6, "Sec. 7.5 EC ILS_V(OC) low-side valley current limit typ", symbol="ILS_V(OC)")
ILS_MAX_A = c("lmr51420_ils_max_a", 3.4, LMRS, 6, "Sec. 7.5 EC ILS_V(OC) low-side valley current limit max", symbol="ILS_V(OC)")
RDS_HS_OHM = c("lmr51420_rds_hs_ohm", 0.12, LMRS, 5, "Sec. 7.5 EC RDSON(HS) high-side MOSFET on-resistance, TJ = 25 C (typical; no maximum)", symbol="RDSON(HS)")
RDS_LS_OHM = c("lmr51420_rds_ls_ohm", 0.07, LMRS, 5, "Sec. 7.5 EC RDSON(LS) low-side MOSFET on-resistance, TJ = 25 C (typical; no maximum)", symbol="RDSON(LS)")
T_HICCUP_MS = c("lmr51420_t_hiccup_ms", 135.0, LMRS, 14, "Sec. 8.3.6 hiccup off time 135 ms typical", symbol="tHICCUP")
T_HICCUP_S = T_HICCUP_MS / 1000.0
HICCUP_CYCLES = c("lmr51420_hiccup_cycles", 256.0, LMRS, 14, "Sec. 8.3.6 low-side limit for 256 consecutive cycles starts hiccup", symbol="consecutive cycles")
LP_ISC_MIN_A = c("lp5907_isc_min_a", 0.250, LPS, 5, "Sec. 5.5 ISC short-circuit current limit min 250 mA (typ 500 mA; no maximum)", symbol="ISC")
LP_ISC_TYP_A = c("lp5907_isc_typ_a", 0.500, LPS, 5, "Sec. 5.5 ISC short-circuit current limit typ 500 mA", symbol="ISC")
TPS_ILIM_MIN_A = c("tps7a49_ilim_min_a", 0.220, TPS, 6, "Sec. 6.5 ILIM current limit min 220 mA", symbol="ILIM")
TPS_ILIM_TYP_A = c("tps7a49_ilim_typ_a", 0.309, TPS, 6, "Sec. 6.5 ILIM current limit typ 309 mA", symbol="ILIM")
TPS_ILIM_MAX_A = c("tps7a49_ilim_max_a", 0.500, TPS, 6, "Sec. 6.5 ILIM current limit max 500 mA", symbol="ILIM")
LD_ISC_TYP_A = c("ld39200_isc_typ_a", 3.5, STS, 7, "Short-circuit current ISC, VOUT = 0 V, 3.5 A (no minimum or maximum)", symbol="ISC")

A_ETA = ("A-ETA: the converter's efficiency at its overload limit is the conduction-only efficiency (both switches at the duty and the inductor's DCR "
         "max, no switching loss; an upper bound) less the 3 points PWR-02 takes off the sheet's plots; the sheet's efficiency plots end at 2 A")
A_SHORT = ("A-SHORT: a dead short (0 ohm, output at the inductor's DCR); the converter holds its valley limit, the on-resistances are the sheet's 25 C "
           "typical values (no maximum, no temperature curve) and the switching losses are not counted")
A_ISCMAX = ("A-ISCMAX: the LP5907 and LD39200 sheets give a typical short-circuit current and no maximum; the typical value is the stress used "
            "for the worst case, and the real part may exceed it")


def buck_limits() -> dict[str, float]:
    """Equation 8 of the sheet for the three corners: IOUT(max) = (ILS + ISC) / 2."""
    return {"min": (ILS_MIN_A + BK.IHS_PK_MIN_A) / 2.0, "typ": (ILS_TYP_A + BK.IHS_PK_TYP_A) / 2.0, "max": (ILS_MAX_A + BK.IHS_PK_MAX_A) / 2.0}


def buck_short(vin_v: float, i_valley_a: float) -> dict[str, float]:
    """A dead short on a buck: duty from the volt-second balance Vin D = I (D Rhs + (1 - D) Rls + DCR) at the valley limit, and the average input current D I."""
    r_hs, r_ls, dcr = RDS_HS_OHM, RDS_LS_OHM, LD.L57_DCR_OHM
    duty = i_valley_a * (r_ls + dcr) / (vin_v - i_valley_a * (r_hs - r_ls))
    return {"duty": duty, "i_in_a": duty * i_valley_a}


def conduction_eta(vout_v: float, i_a: float, vin_v: float) -> float:
    """Efficiency from the conduction loss alone (the two switches at the duty and the inductor's DCR max) at output current i_a."""
    duty = vout_v / vin_v
    r = duty * RDS_HS_OHM + (1 - duty) * RDS_LS_OHM + LD.L57_DCR_OHM
    return vout_v * i_a / (vout_v * i_a + i_a ** 2 * r)


def ldo_limits(family: str) -> dict[str, Any]:
    """The short-circuit or current limit of a linear regulator family: min, typ, max (None where the sheet gives none)."""
    if family == "lp5907":
        return {"min": LP_ISC_MIN_A, "typ": LP_ISC_TYP_A, "max": None, "sheet": LPS, "page": 5, "name": "ISC"}
    if family == "tps7a49":
        return {"min": TPS_ILIM_MIN_A, "typ": TPS_ILIM_TYP_A, "max": TPS_ILIM_MAX_A, "sheet": TPS, "page": 6, "name": "ILIM"}
    if family == "ld39200":
        return {"min": None, "typ": LD_ISC_TYP_A, "max": None, "sheet": STS, "page": 7, "name": "ISC"}
    raise KeyError(family)


def evaluate(nl: NL.Netlist, rails: dict[str, dict[str, Any]], loadres: dict[str, Any], buck_ops: dict[str, dict[str, Any]], *,
             vin_min_v: float, vin_nom_v: float, vin_max_v: float) -> dict[str, Any]:
    reg = {ri["ref"]: ri for ri in loadres["reg_inputs"]}
    lim = buck_limits()
    fb11_a = PAS.FB11_I_RATED_85C_A
    out: dict[str, Any] = {"buck_limit": lim, "bucks": {}, "ldos": {}, "beads": {}}

    # ---- bucks
    for b in BK.BUCK_DEFS:
        rail, ref = b["rail"], b["ref"]
        op = buck_ops[rail]
        v_nom, v_hi = rails[rail]["cases"]["typ"]["nom"], rails[rail]["cases"]["rated_bound"]["max"]
        eta_t = conduction_eta(v_nom, lim["typ"], vin_nom_v) - LD.EFF_READ_UNCERTAINTY
        eta_w = conduction_eta(v_hi, lim["max"], vin_min_v) - LD.EFF_READ_UNCERTAINTY
        i_typ_in = v_nom * lim["typ"] / (vin_nom_v * eta_t)
        i_max_in = v_hi * lim["max"] / (vin_min_v * eta_w)
        sh_t, sh_w = buck_short(vin_nom_v, ILS_TYP_A), buck_short(vin_max_v, ILS_MAX_A)
        out["bucks"][rail] = {
            "ref": ref, "inductor": b["inductor"], "rail": rail, "v_nom": v_nom, "v_hi": v_hi,
            "peak_typ_a": BK.IHS_PK_TYP_A, "peak_max_a": BK.IHS_PK_MAX_A, "peak_min_a": BK.IHS_PK_MIN_A, "isat_a": BK.ISAT_A, "irms_a": BK.IRMS_A,
            "iout_min_a": lim["min"], "iout_typ_a": lim["typ"], "iout_max_a": lim["max"],
            "i_in_typ_a": i_typ_in, "i_in_max_a": i_max_in, "i_in_limit_a": fb11_a,
            "eta_typ": eta_t, "eta_worst": eta_w,
            "short_typ": sh_t, "short_worst": sh_w,
            "hiccup_off_s": T_HICCUP_S, "hiccup_cycles": HICCUP_CYCLES,
            "rated_out_a": BK.IOUT_RATED_A, "load_max_a": loadres["rails"][rail]["max_a"],
        }

    # ---- linear regulators
    def demand(rail_src: str, ri: dict[str, Any], isc: float, key: str) -> float:
        """Source-rail current with the shorted regulator's own load replaced by its limit current."""
        tot = loadres["rails"][rail_src][key]
        own = ri["typ_a"] if key == "typ_a" else ri["max_a"]
        return tot - own + isc

    for ref in ("U20", "U21", "U22", "U23", "U24", "U25", "U39"):
        ri = reg[ref]
        lm = ldo_limits(ri["family"])
        typ = lm["typ"]
        worst = lm["max"] if lm["max"] is not None else lm["typ"]
        src = ri["rail_in"]
        if src == "12V":
            s_ref, s_name = "12V input", "12V"
            s_lim = {"min": fb11_a, "typ": fb11_a, "max": fb11_a}
            s_what = "FB11 rated current (the CON2 contact rating is 5 A)"
        else:
            s_ref = next(b["ref"] for b in BK.BUCK_DEFS if b["rail"] == src)
            s_what = f"{s_ref} guaranteed overload output current, Equation 8 at the minimum limits"
            s_lim = lim
        out["ldos"][ref] = {
            "ref": ref, "rail": ri["rail_out"], "rail_in": src, "family": ri["family"], "limit": lm, "isc_typ_a": typ, "isc_worst_a": worst,
            "isc_max_given": lm["max"] is not None,
            "source": s_ref, "source_rail": s_name if src == "12V" else src, "source_limit": s_lim, "source_what": s_what,
            "demand_typ_a": demand(src, ri, typ, "typ_a"), "demand_worst_a": demand(src, ri, worst, "max_a"),
            "own_max_a": ri["out_max_a"],
        }

    # ---- beads between each regulator's rail and its loads: the short current passes through one of them
    by_rail: dict[str, list[dict[str, Any]]] = {}
    for fb in DIS.BEAD_LOADS:
        net = nl.byref[fb]["1"]
        rail = next((r for r, n in RAIL_NETS.items() if n == net), None)
        by_rail.setdefault(rail, []).append({"ref": fb, "rated_a": PAS.BLM18PG_I_RATED_85C_A, "assumed": fb == "FB4"})
    for l in out["ldos"].values():
        beads = by_rail.get(l["rail"])
        if beads and l["rail"] not in out["beads"]:
            out["beads"][l["rail"]] = {"rail": l["rail"], "reg": l["ref"], "beads": beads, "rated_a": min(x["rated_a"] for x in beads),
                                       "isc_typ_a": l["isc_typ_a"], "isc_worst_a": l["isc_worst_a"], "isc_max_given": l["isc_max_given"]}
    return out
