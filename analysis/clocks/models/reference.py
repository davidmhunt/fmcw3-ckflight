"""CLK-08 and CLK-09: the 40 MHz reference's accuracy as a range-scale error, and the 12 MHz USB crystal Y1 at the FT2232H.

CLK-08.  Y2 (TG2520SMN 40.000000 MHz, TCXO) sets every clock on the board: U6 buffers it to the FPGA, the ADC and the ADF4158 REFIN, so one fractional
frequency error x applies to all of them. The sheet (p1) gives, as limits (no typical figure):
  after 2 reflows (includes the initial tolerance) +-1.5 ppm at 25 C, over -40 to +85 C +-0.5 ppm, load +-10 % +-0.1 ppm, Vcc +-5 % +-0.1 ppm,
  ageing +-0.5 ppm in the first year and +-3.5 ppm in 10 years (25 C).
The limits are added linearly (a bound: each term at its limit at once) and in root sum of squares (the likely spread if the terms are independent);
the sheet does not say which, so both are published and the bound is the verdict (A-ADD).

Range-scale error (A-SCALE, derived here, not quoted from a sheet).  The ADF4158 times its ramp from the PFD clock (steps of CLK1 x CLK2 / fPFD, each step a
fixed frequency increment of fPFD / 2^25 x DEV, ADF4158 sheet "Ramp" section), and the PFD is Y2 divided by an integer R, so the ramp slope S (Hz/s)
scales as fref^2, the ADC clock fs scales as fref, and a beat bin k of an N-point transform is at f_b = k fs / N. A range computed by the host as
R = c f_b / (2 S) from the nominal values then scales as fref / fref^2 = 1 / fref: a fractional frequency error x gives a range error of -x, the same
fraction at every range. This holds while the ramp is timed by the PFD clock and the ADC clock is Y2 (both true as built, `docs/firmware-asbuilt.md`).
The error is judged against the range resolution c / (2 B) of the planning chirp (REQ-01, B = 300 MHz = 0.5 m).

CLK-09.  Y1 (ABM10-167-12.000MHZ-T3) with C208 and C209 (15 pF, C0G, the part number's J is +-5 %) at U33 OSCI and OSCO (netlist, sheet /fpga/usb/).
Load capacitance CL = C208 C209 / (C208 + C209) + Cstray, with Cstray the board and pin capacitance seen across the crystal, which neither sheet
gives (A-STRAY); it is shown as the value needed to reach the crystal's 10 pF and as a table, not assumed. The pulling per femtofarad of motional
capacitance C1 follows from f = fs (1 + C1 / (2 (C0 + CL))), so a change CL1 -> CL2 moves f by C1 / 2 (1 / (C0 + CL2) - 1 / (C0 + CL1)), C0 = 7 pF max (sheet); C1 is not on the ABM10 sheet, so the pulling in ppm is
published per fF of C1, not as a number (A-C1). The drive level is bounded: P = ESR (2 pi f (C0 + CL) V_rms)^2 with ESR 250 ohm max at 12 MHz and V_rms
set by the swing at OSCI; the FT2232H sheet gives neither the swing nor the transconductance, so the swing that reaches the crystal's 100 uW
maximum is computed and the rest is flagged. The negative-resistance start-up condition is shown as the transconductance the oscillator must exceed,
gm_crit = 4 ESR (2 pi f)^2 (C0 + CL)^2 (the usual Pierce form for C1 = C2 = 2 CL; the safety factor on it is a design practice, not a sheet figure, so no
verdict is made on it).
Nothing here is imported from a sibling domain.
"""
from __future__ import annotations

import math
import pathlib
import sys
from typing import Any

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import analysis_kit as AK  # noqa: E402
from analysis._shared import netlist as NL  # noqa: E402

TG = "epson-tg2520smn-datasheet"
ABM = "abracon-abm10-datasheet"
FT = "ftdi-ft2232h-datasheet"
LTC = "adi-ltc2293-2292-2291-datasheet"
TABLE = AK.Constants()
c = TABLE.const

# ------------------------------------------------------------------------------------------------ the sheets
# The ABM10 sheet's rows for C0 and Drive Level are rotated in the PDF: the extractor reads them mirrored ('ecnaticapac tnuhS', '001 01'), so the C0 symbol is the mirrored
# text and the drive maximum is read by eye from the page (`derived` exempts it from the automatic match only).
Y2_F_HZ = c("tg2520smn_fo_hz", 40e6, TG, 1, "Output Frequency fo 40 MHz", symbol="Output Frequency")
Y2_REFLOW_PPM = c("tg2520smn_ftol_reflow_ppm_r", 1.5, TG, 1, "Frequency tolerance after 2 reflows -1.5 to +1.5 x10^-6", symbol="Frequency tolerance")
Y2_TC_PPM = c("tg2520smn_ftc_ppm_r", 0.5, TG, 1, "Frequency / temperature characteristics -0.5 to +0.5 x10^-6, -40 to +85 C", symbol="Frequency / temperature")
Y2_LOAD_PPM = c("tg2520smn_fload_ppm", 0.1, TG, 1, "Frequency / load coefficient -0.1 to +0.1 x10^-6, Load +-10 %", symbol="Frequency / load")
Y2_VCC_PPM = c("tg2520smn_fvcc_ppm", 0.1, TG, 1, "Frequency / voltage coefficient -0.1 to +0.1 x10^-6, Vcc +-5 %", symbol="Frequency / voltage")
Y2_AGE1_PPM = c("tg2520smn_age1_ppm", 0.5, TG, 1, "Frequency aging +-0.5 x10^-6, T_use = +25 C first year", symbol="Frequency aging")
Y2_AGE10_PPM = c("tg2520smn_age10_ppm", 3.5, TG, 1, "Frequency aging +-3.5 x10^-6, T_use = +25 C 10 years", symbol="Frequency aging")
ADC_FS_MAX_HZ = c("ltc2292_fs_max_r_hz", 40e6, LTC, 5, "fs Sampling Frequency, LTC2292 1 to 40 MHz (Note 9)", symbol="Sampling Frequency")

Y1_TOL25_PPM = c("abm10_tol25_ppm", 20.0, ABM, 1, "Frequency Tolerance @+25C +-20 ppm (standard; see options)", symbol="Frequency Tolerance")
Y1_STAB_PPM = c("abm10_stab_ppm", 30.0, ABM, 1, "Frequency Stability over the Operating Temperature +-30 ppm (ref. to +25 C; see options)", symbol="Frequency Stability")
Y1_AGE_PPM = c("abm10_age_ppm", 5.0, ABM, 1, "Aging @25 C +-5 ppm first year", symbol="Aging")
Y1_C0_F = c("abm10_c0_f", 7e-12, ABM, 1, "Shunt capacitance (C0) 7 pF max", symbol="ecnaticapac tnuhS")
Y1_STRAY_TYP_F = 3e-12     # A-STRAY: an assumed typical stray, range 2 to 5 pF; no sheet gives it
Y1_CL_F = c("abm10_cl_f", 10e-12, ABM, 1, "Load capacitance (CL) 10 pF standard (see options if other than STD)", symbol="Load capacita")
Y1_DRIVE_MAX_W = c("abm10_drive_max_w", 100e-6, ABM, 1, "Drive Level 10 uW typ, 100 uW max", source_kind="derived", symbol="Drive Level")
Y1_ESR_12_OHM = c("abm10_esr_12mhz_ohm", 250.0, ABM, 1, "Table 1 standard ESR 12.000 - 15.999 MHz: 250 ohm max", symbol="ESR")
Y1_TOP_MIN_C = c("abm10_top_min_c", -10.0, ABM, 1, "Operating Temperature -10 to +60 C (STD option; see options)", symbol="Operating Temperature")
Y1_TOP_MAX_C = c("abm10_top_max_c", 60.0, ABM, 1, "Operating Temperature -10 to +60 C (STD option; see options)", symbol="Operating Temperature")
FT_FIN_PPM = c("ft2232h_osc_tol_ppm", 30.0, FT, 54, "Table 6.1 OSCI input: FIn Input Frequency 12 MHz, +/- 30ppm", symbol="Input Frequency")
FT_FIN_HZ = c("ft2232h_osc_f_hz", 12e6, FT, 54, "Table 6.1 OSCI input: FIn Input Frequency 12 MHz", symbol="Input Frequency")
FT_EX_CAP_F = c("ft2232h_example_cap_f", 27e-12, FT, 54, "Figure 6.5: 27 pF example loading capacitors, to be chosen from the crystal maker's recommendation", symbol="27pF")

C_LIGHT = 299792458.0
CAP_TOL = 0.05          # 0402CG150J500NT: the J in the part number is +-5 % (A-CTOL)

ASSUMPTIONS = [
    {"id": "A-ADD", "what": "Y2's terms are limits, not typical figures: they are added linearly as a bound (reflow, temperature, load, supply, ageing) and as a root sum of "
     "squares as the likely spread; the sheet does not say which applies and gives no typical value, so typical is taken as 0 ppm", "why": "p1 gives min and max only"},
    {"id": "A-LOAD", "what": "the sheet's load term holds for 10 kohm // 10 pF +-10 % (p1); U6's FIN input impedance is not on its sheet, so the board's real load is not "
     "compared with it and the +-0.1 ppm is used as given", "why": "no FIN impedance figure"},
    {"id": "A-SCALE", "what": "range error = -(fractional reference error), derived from the ramp being timed by the PFD clock (slope ~ fref^2) and the ADC clock being "
     "Y2 (fs ~ fref), with the host processing at the nominal values; true as built, not true if the ADC clock or the ramp timer came from another source",
     "why": "the ADF4158 ramp equations and docs/firmware-asbuilt.md; no sheet quotes this result"},
    {"id": "A-STRAY", "what": "the stray capacitance across Y1 (pads, traces, OSCI and OSCO pin capacitance) is on neither sheet (searched: the FT2232H sheet gives only the 27 pF "
     "example capacitors, Figure 6.5 p54, and the ABM10 sheet only CL) and is not read from the layout here. The typical row assumes %g pF, the middle of the usual 2 to 5 pF "
     "for a short 0402 crystal route plus a QFP pin: an assumption, not a sourced value. The worst-corner row takes none (the rating does not rely on it). "
     "Whether the typical case reaches the crystal's 10 pF depends on this value: CL is 9.5 to 12.5 pF over 2 to 5 pF" % (Y1_STRAY_TYP_F * 1e12), "why": "no figure to read"},
    {"id": "A-C1", "what": "the crystal's motional capacitance C1 is not on the ABM10 sheet, so the frequency pulling by a load-capacitance error is published per fF of C1, "
     "not as ppm", "why": "no figure to read"},
    {"id": "A-OPT167", "what": "the '-167' in ABM10-167-12.000MHZ-T3 is not decoded by the ABM10 sheet's options table (which lists tolerance codes 1, 7, 3 and 4, temperature "
     "codes and a CL in pF); the sheet's STD column (+-20 ppm, +-30 ppm, -10 to +60 C, 10 pF, ESR 250 ohm max at 12 MHz) is used and the option is flagged for the user to "
     "check against the JLC C1985295 listing", "why": "unknown ordering option"},
    {"id": "A-CTOL", "what": "C208 and C209 tolerance +-5 % is read from the J in the part number 0402CG150J500NT (C0G dielectric, so no temperature or bias term is added); "
     "the capacitor's own sheet is not on file", "why": "MPN decode"},
    {"id": "A-OSC", "what": "the FT2232H's oscillator transconductance, swing at OSCI and pin capacitance are not on its sheet (Figure 6.5 and Table 6.1 only), so start-up margin "
     "and drive level are not computed, only the values they would have to meet", "why": "no figure to read"},
]


def _chirp_bw_hz() -> float:
    return float(yaml.safe_load((ROOT / "spec" / "chirp.yaml").read_text())["chirps"]["planning"]["bandwidth_mhz"]["value"]) * 1e6


def _targets() -> dict[str, float]:
    t = yaml.safe_load((ROOT / "spec" / "targets.yaml").read_text())
    return dict(amb_min=float(t["design"]["ambient_min_c"]["value"]), amb_max=float(t["design"]["ambient_max_c"]["value"]),
                goal_min=float(t["design"]["ambient_goal_min_c"]["value"]), goal_max=float(t["design"]["ambient_goal_max_c"]["value"]),
                max_range_m=float(t["performance"]["max_range_m"]["value"]), bw_hz=float(t["design"]["chirp_bandwidth_hz"]["value"]))


def netlist_facts() -> dict[str, Any]:
    """Y1, C208, C209 and their nets at U33 (asserted)."""
    nl = NL.read()
    assert nl.net("Y1", "1") == nl.net("U33", "2") == nl.net("C208", "1"), "Y1 pin 1 -- U33 OSCI -- C208"
    assert nl.net("Y1", "3") == nl.net("U33", "3") == nl.net("C209", "1"), "Y1 pin 3 -- U33 OSCO -- C209"
    assert nl.net("C208", "2") == "GND" and nl.net("C209", "2") == "GND"
    return dict(c208=NL.farads(nl.comps["C208"]["value"]), c209=NL.farads(nl.comps["C209"]["value"]), y1_mpn=nl.comps["Y1"]["mpn"], y1_lcsc=nl.comps["Y1"]["lcsc"],
                c_mpn=nl.comps["C208"]["mpn"], u33_mpn=nl.comps["U33"]["mpn"])


# ------------------------------------------------------------------------------------------------ the arithmetic
def y2_budget() -> dict[str, dict[str, float]]:
    """Fractional frequency error limits (ppm) of Y2 at the start of life, after 1 year and after 10 years: linear bound and root sum of squares."""
    base = [Y2_REFLOW_PPM, Y2_TC_PPM, Y2_LOAD_PPM, Y2_VCC_PPM]
    out = {}
    for tag, age in (("start", 0.0), ("year1", Y2_AGE1_PPM), ("year10", Y2_AGE10_PPM)):
        terms = base + ([age] if age else [])
        out[tag] = dict(linear_ppm=sum(terms), rss_ppm=math.sqrt(sum(t * t for t in terms)), terms=terms)
    return out


def range_error_m(ppm: float, range_m: float) -> float:
    """Range error for a fractional reference error `ppm` (A-SCALE: -x at every range, magnitude only)."""
    return range_m * ppm * 1e-6


def load_cap_f(c1: float, c2: float, stray: float = 0.0) -> float:
    return c1 * c2 / (c1 + c2) + stray


def stray_for_cl(c1: float, c2: float, cl: float) -> float:
    return cl - c1 * c2 / (c1 + c2)


def pulling_ppm_per_fF(c0: float, cl_from: float, cl_to: float) -> float:
    """df/f for 1 fF of motional capacitance when the load goes from `cl_from` to `cl_to` (both in F): (C1 / 2)(1/(C0+CL_to) - 1/(C0+CL_from)), C1 = 1 fF, in ppm.
    A smaller load raises the frequency (positive)."""
    return 1e-15 / 2 * (1 / (c0 + cl_to) - 1 / (c0 + cl_from)) * 1e6


def drive_w(esr: float, f: float, c0: float, cl: float, v_rms: float) -> float:
    """Drive level P = ESR I^2 with I = 2 pi f (C0 + CL) V_rms."""
    i = 2 * math.pi * f * (c0 + cl) * v_rms
    return esr * i * i


def swing_for_drive_vpp(esr: float, f: float, c0: float, cl: float, p_w: float) -> float:
    """Peak-to-peak swing across the crystal at which the drive level is `p_w` (sine: Vpp = 2 sqrt 2 V_rms)."""
    i = math.sqrt(p_w / esr)
    return 2 * math.sqrt(2) * i / (2 * math.pi * f * (c0 + cl))


def gm_crit_s(esr: float, f: float, c0: float, cl: float) -> float:
    return 4 * esr * (2 * math.pi * f) ** 2 * (c0 + cl) ** 2


def _row(case: str, key: str, name: str, value: Any, unit: str, limit: str, page: int | None, status: str, note: str, **extra) -> dict:
    return dict(case=case, id=key, field=name, value=value, unit=unit, limit=limit, page=page, status=status, note=note, **extra)


# ------------------------------------------------------------------------------------------------ rows
def analyse() -> dict[str, Any]:
    nf = netlist_facts()
    tg = _targets()
    bud = y2_budget()
    out: dict[str, Any] = dict(assumptions=ASSUMPTIONS, netlist=nf, targets=tg, y2=dict(budget=bud), y1={}, rows=[])
    rows = out["rows"]

    # ---------------------------------------------------------------- CLK-08
    case = "ref@y2"
    res_m = C_LIGHT / (2 * tg["bw_hz"])
    out["y2"]["resolution_m"] = res_m
    for tag, label in (("start", "after reflow, at 25 C, with temperature, load and supply"), ("year1", "after the first year"), ("year10", "after 10 years")):
        b = bud[tag]
        f_hi = Y2_F_HZ * (1 + b["linear_ppm"] * 1e-6)
        rows.append(_row(case, f"y2_ppm_{tag}", f"Y2 frequency error limit, {label}", round(b["linear_ppm"], 2), "ppm",
                         "no requirement on the reference; judged as a range-scale error against the range resolution (next rows)", 1, "pass",
                         f"linear bound {b['linear_ppm']:.2f} ppm = " + " + ".join(f"{t:g}" for t in b["terms"]) + f" (reflow, temperature, load, supply"
                         + (", ageing" if tag != "start" else "") + f"); root sum of squares {b['rss_ppm']:.2f} ppm (A-ADD). {Y2_F_HZ * b['linear_ppm'] * 1e-6:.0f} Hz "
                         f"at 40 MHz, so {f_hi / 1e6:.6f} MHz at the top. Typical 0 ppm: the sheet gives limits only",
                         typ=0.0, worst=round(b["linear_ppm"], 2), corner="every term at its limit, same sign", margin=None, rss_ppm=round(b["rss_ppm"], 2)))
    b10 = bud["year10"]
    for rng_label, rng in (("planning maximum range", tg["max_range_m"]), ("2 km, the use case behind the IF limits", 2000.0)):
        e = range_error_m(b10["linear_ppm"], rng)
        rows.append(_row(case, f"range_scale_{int(rng)}", f"Range-scale error at {rng:g} m ({rng_label}), 10 years", round(e * 1e3, 2), "mm",
                         f"less than one range resolution cell c / 2B = {res_m:.3f} m (REQ-01, B = {tg['bw_hz'] / 1e6:g} MHz); no separate requirement", None,
                         "pass" if e < res_m else "fail",
                         f"{b10['linear_ppm']:.2f} ppm x {rng:g} m = {e * 1e3:.2f} mm ({e / res_m * 100:.2f} % of a {res_m:.2f} m cell); a bias of the same fraction at every range; the sign is the reverse of the frequency error (A-SCALE). One cell of error would need "
                         f"{res_m / (b10['linear_ppm'] * 1e-6) / 1e3:.0f} km. The planning range {tg['max_range_m']:g} m is an open placeholder in targets.yaml",
                         typ=0.0, worst=round(e * 1e3, 2), corner="10-year linear bound", margin=round(res_m - e, 4), limit_kind="max"))
    f_top = Y2_F_HZ * (1 + b10["linear_ppm"] * 1e-6)
    rows.append(_row(case, "y2_vs_adc_fs", "Y2's highest frequency at 10 years against the ADC's 40 MHz sampling limit", round(f_top / 1e6, 6), "MHz",
                     f"<= {ADC_FS_MAX_HZ / 1e6:g} MHz (LTC2292 p5, fs max)", 5, "flag",
                     f"nominal is the limit itself; the bound is {f_top - ADC_FS_MAX_HZ:.0f} Hz ({b10['linear_ppm']:.1f} ppm) above it at the end of life and "
                     f"{Y2_F_HZ * bud['start']['linear_ppm'] * 1e-6:.0f} Hz at the start. The sheet states no margin above fs max; half the cases (a negative error) sit below it. "
                     "A frequency from a TCXO cannot be centred under a limit it nominally equals", typ=Y2_F_HZ / 1e6, worst=round(f_top / 1e6, 6),
                     corner="+5.7 ppm, 10 years", margin=ADC_FS_MAX_HZ - f_top, limit_kind="max"))
    # the PFD-based figures: the same fraction
    out["y2"]["scale_note"] = "every clock, the PFD and the ramp slope scale with Y2: slope ~ fref^2, fs ~ fref, range ~ 1/fref (A-SCALE)"
    carr = 5.9e9 * b10["linear_ppm"] * 1e-6
    rows.append(_row(case, "rf_offset", "Carrier frequency offset at the top of the planning sweep, 10 years", round(carr / 1e3, 1), "kHz",
                     "no requirement; the carrier is Y2's multiple, so it moves by the same fraction (5.9 GHz x ppm)", None, "pass",
                     f"{carr / 1e3:.1f} kHz at 5.90 GHz, {5.6e9 * b10['linear_ppm'] * 1e-6 / 1e3:.1f} kHz at 5.60 GHz, small against the 300 MHz sweep; the ISM band edges (5.725, 5.875 GHz) "
                     "see the same shift", typ=0.0, worst=round(carr / 1e3, 1), corner="10-year linear bound", margin=None))

    # ---------------------------------------------------------------- CLK-09
    case = "ref@y1"
    c1, c2 = nf["c208"], nf["c209"]
    cl0 = load_cap_f(c1, c2)
    need = stray_for_cl(c1, c2, Y1_CL_F)
    cl_lo = load_cap_f(c1 * (1 - CAP_TOL), c2 * (1 - CAP_TOL))
    cl_hi = load_cap_f(c1 * (1 + CAP_TOL), c2 * (1 + CAP_TOL))
    out["y1"].update(cl0=cl0, stray_needed=need, cl_lo=cl_lo, cl_hi=cl_hi, table={s * 1e12: load_cap_f(c1, c2, s) for s in (0.0, 1e-12, 2e-12, 3e-12, 4e-12, 5e-12)})
    rows.append(_row(case, "load_cap", "Y1 load capacitance from C208 and C209, against the crystal's CL", round(cl0 * 1e12, 2), "pF",
                     f"CL = {Y1_CL_F * 1e12:g} pF (ABM10 p1, STD; the '-167' option is not decoded, A-OPT167)", 1, "flag",
                     f"series of {c1 * 1e12:g} pF and {c2 * 1e12:g} pF is {cl0 * 1e12:.2f} pF ({cl_lo * 1e12:.2f} to {cl_hi * 1e12:.2f} pF at +-{CAP_TOL * 100:g} %, A-CTOL); the crystal "
                     f"needs {Y1_CL_F * 1e12:g} pF, so the board has to supply {need * 1e12:.2f} pF of stray capacitance across the crystal (pads, traces, OSCI and OSCO pins), which "
                     f"neither sheet gives (A-STRAY: the typical value assumes {Y1_STRAY_TYP_F * 1e12:g} pF, range 2 to 5 pF, and the rating at the worst corner, which takes none, does not depend on it; the typical rating does). CL is {cl0 * 1e12:.1f} / {(cl0 + 1e-12) * 1e12:.1f} / {(cl0 + 3e-12) * 1e12:.1f} / {(cl0 + 5e-12) * 1e12:.1f} pF at 0 / 1 / 3 / 5 pF of stray. "
                     f"FT2232H's example (Figure 6.5, p54) uses {FT_EX_CAP_F * 1e12:g} pF capacitors, ~{load_cap_f(FT_EX_CAP_F, FT_EX_CAP_F) * 1e12:.1f} pF in series, for a crystal with a higher CL",
                     typ=round((cl0 + Y1_STRAY_TYP_F) * 1e12, 2), worst=round(cl_lo * 1e12, 2), corner=f"C208 and C209 at -5 %, no stray (the typical value assumes {Y1_STRAY_TYP_F * 1e12:g} pF of stray, A-STRAY)", margin=round((cl_lo - Y1_CL_F) * 1e12, 2), limit_kind="min",
                     stray_needed_pf=round(need * 1e12, 2)))
    # pulling per fF of C1 for the load error
    pull_lo = pulling_ppm_per_fF(Y1_C0_F, Y1_CL_F, cl0)                 # CL falls from 10 pF to 7.5 pF
    pull_hi = pulling_ppm_per_fF(Y1_C0_F, Y1_CL_F, cl0 + 5e-12)         # 5 pF of stray: CL = 12.5 pF, 2.5 pF above the crystal's
    out["y1"]["pull_per_fF_ppm"] = dict(no_stray=pull_lo, stray_5pf=pull_hi)
    rows.append(_row(case, "pull", "Y1 frequency pull if the load differs from 10 pF, per fF of motional capacitance", round(pull_lo, 2), "ppm per fF of C1",
                     "no limit; the ABM10 sheet gives no motional capacitance C1 (A-C1), so the pull in ppm is not stated", 1, "flag",
                     f"df/f = (C1 / 2)(1/(C0 + CL_board) - 1/(C0 + CL_crystal)) with C0 = {Y1_C0_F * 1e12:g} pF max: {pull_lo:+.2f} ppm per fF of C1 with no stray (CL = {cl0 * 1e12:.1f} pF, "
                     f"{(Y1_CL_F - cl0) * 1e12:.1f} pF below the crystal's, so the frequency is high); {pull_hi:+.2f} ppm per fF with 2.5 pF of stray beyond what is needed (frequency low). "
                     "Multiply by C1 (a few fF for a 12 MHz fundamental crystal is typical, not on the sheet) to get the offset; against the FT2232H's 30 ppm that is the budget the "
                     "tolerance row spends first", typ=round(pull_lo, 2), worst=round(pull_lo, 2), corner="no stray capacitance", margin=None))
    # tolerance
    lin = Y1_TOL25_PPM + Y1_STAB_PPM + Y1_AGE_PPM
    rss = math.sqrt(Y1_TOL25_PPM ** 2 + Y1_STAB_PPM ** 2 + Y1_AGE_PPM ** 2)
    out["y1"].update(tol_linear_ppm=lin, tol_rss_ppm=rss)
    rows.append(_row(case, "tolerance", "Y1 frequency tolerance against the FT2232H's OSCI input", round(lin, 1), "ppm",
                     f"+-{FT_FIN_PPM:g} ppm on FIn = 12 MHz (FT2232H Table 6.1 p54; Figure 6.5 text: 12 MHz +-0.003 %)", 54, "fail" if lin > FT_FIN_PPM else "pass",
                     f"the sheet's STD limits sum to +-{lin:.0f} ppm ({Y1_TOL25_PPM:g} at 25 C, {Y1_STAB_PPM:g} over -10 to +60 C, {Y1_AGE_PPM:g} in the first year; root sum of squares {rss:.0f} ppm), "
                     f"which is {lin / FT_FIN_PPM:.1f} x the FT2232H's +-{FT_FIN_PPM:g} ppm, before the load-capacitance pull. The 30 ppm is the FT2232H's own sheet figure; the "
                     "USB 2.0 tolerance is not on file here. These are the crystal's limits, not a measurement: a part inside +-15 ppm at room temperature would sit inside; "
                     "the '-167' option may be tighter (A-OPT167)", typ=0.0, worst=round(lin, 1), corner="each term at its limit, same sign",
                     margin=FT_FIN_PPM - lin, limit_kind="max", rss_ppm=round(rss, 1)))
    # operating temperature
    rows.append(_row(case, "temp_range", "Y1 operating temperature range against the board's required ambient", Y1_TOP_MAX_C, "C",
                     f"-10 to +60 C (ABM10 p1, STD); the board requires {tg['amb_min']:g} to {tg['amb_max']:g} C ambient (REQ-05), goal {tg['goal_min']:g} to {tg['goal_max']:g} C", 1,
                     "flag" if tg["amb_max"] > Y1_TOP_MAX_C else "pass",
                     f"the STD sheet column stops {tg['amb_max'] - Y1_TOP_MAX_C:g} K below the required ambient maximum {tg['amb_max']:g} C and {tg['goal_max'] - Y1_TOP_MAX_C:g} K below the goal {tg['goal_max']:g} C "
                     f"(the board runs above ambient; this is the crystal's rating at its own temperature, which is not read here); the lower end {Y1_TOP_MIN_C:g} C covers the required "
                     f"{tg['amb_min']:g} C and misses the {tg['goal_min']:g} C goal. The options table lists wider ranges, and '-167' is not decoded (A-OPT167)",
                     typ=tg["amb_max"], worst=tg["amb_max"], corner="REQ-05 ambient maximum", margin=Y1_TOP_MAX_C - tg["amb_max"], limit_kind="max"))
    # drive level
    cl_nom = Y1_CL_F
    vpp_100 = swing_for_drive_vpp(Y1_ESR_12_OHM, FT_FIN_HZ, Y1_C0_F, cl_nom, Y1_DRIVE_MAX_W)
    p_3v3 = drive_w(Y1_ESR_12_OHM, FT_FIN_HZ, Y1_C0_F, cl_nom, 3.3 / (2 * math.sqrt(2)))
    p_typ = drive_w(Y1_ESR_12_OHM, FT_FIN_HZ, Y1_C0_F, cl_nom, 1.0 / (2 * math.sqrt(2)))
    out["y1"].update(swing_100uw_vpp=vpp_100, p_at_3v3_w=p_3v3, p_at_1v_w=p_typ)
    rows.append(_row(case, "drive", "Y1 drive level: the swing at which it reaches the crystal's maximum", round(vpp_100, 2), "Vpp",
                     f"<= {Y1_DRIVE_MAX_W * 1e6:g} uW (ABM10 p1); the FT2232H's swing is not on its sheet (A-OSC)", 1, "flag",
                     f"P = ESR (2 pi f (C0 + CL) Vrms)^2 with ESR {Y1_ESR_12_OHM:g} ohm max, C0 {Y1_C0_F * 1e12:g} pF max, CL {cl_nom * 1e12:g} pF: 100 uW is reached at {vpp_100:.2f} Vpp across the crystal. "
                     f"A full 3.3 V swing would give {p_3v3 * 1e6:.0f} uW, a 1 Vpp swing {p_typ * 1e6:.0f} uW. The bound uses the maximum ESR and C0, so it is the pessimistic end; "
                     "whether the oscillator's swing is above or below it is not on the sheet", typ=round(Y1_DRIVE_MAX_W * 1e6 / 10, 1), worst=round(p_3v3 * 1e6, 0),
                     corner="ESR and C0 at maximum, 3.3 Vpp swing", margin=None, p_3v3_uw=round(p_3v3 * 1e6, 0), p_1v_uw=round(p_typ * 1e6, 0)))
    # start-up
    gm = gm_crit_s(Y1_ESR_12_OHM, FT_FIN_HZ, Y1_C0_F, cl_nom)
    out["y1"]["gm_crit_s"] = gm
    rows.append(_row(case, "startup", "Y1 start-up: the transconductance the oscillator must exceed", round(gm * 1e3, 2), "mS",
                     "no figure: the FT2232H sheet does not give the oscillator's transconductance (A-OSC)", 54, "flag",
                     f"gm_crit = 4 ESR (2 pi f)^2 (C0 + CL)^2 = {gm * 1e3:.2f} mS at ESR {Y1_ESR_12_OHM:g} ohm max (12 MHz, ABM10 Table 1), C0 {Y1_C0_F * 1e12:g} pF, CL {cl_nom * 1e12:g} pF; the FT2232H's gm has to "
                     "be several times that for a reliable start; neither the factor nor the oscillator's gm is on a sheet, so no pass or fail is made. FTDI shows the same crystal "
                     "circuit with 27 pF capacitors (Figure 6.5); the board's 15 pF are lighter, which lowers gm_crit", typ=round(gm * 1e3, 2), worst=round(gm * 1e3, 2),
                     corner="ESR and C0 at maximum", margin=None))
    out["y1"]["clocks"] = dict(y1_hz=FT_FIN_HZ)
    return out


if __name__ == "__main__":
    res = analyse()
    for r in res["rows"]:
        print(f"{r['status']:5s} {r['case']:8s} {r['id']:18s} {r['value']} {r['unit']}  {r['note'][:200]}")
