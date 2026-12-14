"""ana-01 step 2: the bucks U17 (1V0), U18 (3V8), U19 (5V6) against the LMR51420 datasheet, over the required
12 V input range, the switching-frequency range and the component tolerances (2-RX).

Every part value comes from the netlist (netlist.py): the feedback dividers, the inductor, the output capacitors
of each rail, the variant of the buck from its MPN. Loads come from sim/loads.json (step 1). The limits are the
supply range and the ambient of analysis/targets/limits.yaml (REQ-06, REQ-05). The checks:

  P1 on-time      t_on = Vout / (VIN fsw)  against tON_MIN, and the input voltage at which frequency foldback
                  starts, VIN_MAX = Vout / (fsw tON_MIN) (ti-lmr51420 eq. 4 to 7, p13; tON_MIN 70 ns typical,
                  p5, with no minimum or maximum in the sheet).
  P2 ripple       dIL = Vout (VIN - Vout) / (VIN L fsw) (eq. 10, p18), K_IND = dIL / 2 A against the 20 to 60 %
                  the sheet asks (p18), L = 33 uH +-20 % (coilank-aps-series-datasheet p2, "M"), fsw 0.95 to
                  1.25 MHz (p5, over TJ -40 to 150 C).
  peak current    I_load + dIL / 2 against the inductor Isat (the current for a 40 % drop of L, p1 and p6; typical
                  only) and against the converter's peak current limit IHS_PK(OC) 2.7 / 3.5 / 5.1 A (p5); the
                  sheet says Isat must exceed the current limit (p18); I_OUT_MAX of eq. 8 (p14).
  output ripple   eq. 12 and 13 (p18): dIL / (8 fsw C) + dIL ESR, C = the output capacitors of the netlist net
                  derated for DC bias (the Samsung curve of dcbias_cl21a106.csv, read from the vendor sheet by
                  read_dcbias.py), tolerance (the MPN letter) and the X5R temperature class (+-15 %).
  stability       what the sheet lets one say (the validated L and C pairs of Tables 9-1 and 9-2, p16) and what
                  needs the loop model, which exists only as an encrypted PSpice file for the 500 kHz XF variant.

Temperature. Each check is at both ends of the ambient (limits.yaml ambient_cold_c, ambient_hot_c). The part's
local temperature (ambient plus board and self heating) is read from analysis/31_power/local_temperature.csv
(columns refdes, t_local_min_c, t_local_max_c, t_local_typ_max_c) when step 5 of ana-01 has written it; until then every
part is taken at the ambient and the output says so (`local_temperature: "ambient only"`). Three cases besides typical
(CASES, ana-12 step 2): the ambient alone, the local temperature of the typical board and that of the worst-case board; the
local temperature of a resistor is clamped at its rated maximum (R_T_MAX_C), so an electrical corner never uses a
temperature above the part's rating. A resistor takes its TCR (the
dividers, 100 ppm/C, dk-0402wgf6802tce p6) from 25 C; a ceramic capacitor takes the X5R class limit +-15 %
(samsung-cl21a106kaynnne-sheet, the specification sheet p1, "From -55 C to 85 C"); the LMR51420's fsw, Vfb and
current limits are given over its junction range -40 to 150 C (p5) so they already include temperature; the
inductance has no temperature or current curve on file (only the -40 % point at Isat), which the output flags.

Options for the register (each recomputes every check above): the inductor value (the APS0650 rows of p6 of the
inductor sheet), the 500 kHz variant (LMR51420XFDDCR, p3) for U17, U17 fed from 5V6 instead of 12 V.

Run: ./run python3 analysis/31_power/bucks.py [--check] [--show]   (writes sim/bucks.json)
"""
import csv
import itertools
import json
import math
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))
import whatif  # noqa: E402
import analysis_kit  # noqa: E402

whatif.early(__doc__)
import datasheet as DS  # noqa: E402
import limits as _limits  # noqa: E402
import loads as _loads  # noqa: E402
import netlist  # noqa: E402

DATA = whatif.data_dir(HERE)                 # HERE, or the scratch folder of a `--set` run (tools/whatif.py)
OUT = DATA / "sim" / "bucks.json"
LOADS = DATA / "sim" / "loads.json"
DCBIAS = HERE / "dcbias_cl21a106.csv"
LOCAL_T = DATA / "local_temperature.csv"
NL = netlist.read()
LIM = _limits.load()

LMR, IND = DS.LMR, DS.IND
BUCKS = {"1V0": "U17", "3V8": "U18", "5V6": "U19"}
OUT_NET = {"1V0": "/1V0", "3V8": "/3V8", "5V6": "/power/5V6"}
INDUCTOR_OF = {"1V0": "L5", "3V8": "L6", "5V6": "L7"}
DIVIDERS = _loads.DIVIDERS

VIN_MIN = _limits.value(LIM, "supply_min_v")                 # 11.4 V, REQ-06
VIN_MAX = _limits.value(LIM, "supply_max_v")                 # 12.6 V
VIN_TYP = 12.0
T_COLD = _limits.value(LIM, "ambient_cold_c")                # 0 C, REQ-05
T_HOT = _limits.value(LIM, "ambient_hot_c")                  # 70 C
T_HOT_GOAL = _limits.value(LIM, "ambient_hot_c", goal=True)  # 85 C goal

# ---- datasheet numbers: analysis/31_power/datasheet.py (one definition, sheet and page, shared with the tests) ----------
VFB, FSW = DS.LMR_VFB, DS.LMR_FSW
TON_MIN, TOFF_MIN = DS.LMR_TON_MIN, DS.LMR_TOFF_MIN
RDS_HS, RDS_LS = DS.LMR_RDS_HS, DS.LMR_RDS_LS
I_RATING, K_RANGE = DS.LMR_I_RATING, DS.LMR_K_RANGE
ILIM, ILS = DS.LMR_ILIM, DS.LMR_ILS
TABLE_9 = DS.LMR_TABLE_9
EXAMPLE_RIPPLE_FRAC = 0.005   # p17 Table 9-3 "Output voltage ripple 0.5 %": a design example, not a system limit

# ---- resistors, inductor, capacitors -------------------------------------------------------------------------------
R_TCR = DS.R_TCR
TOL_LETTER = {"F": 0.01, "J": 0.05, "G": 0.02, "D": 0.005}        # 0402WGF...: 7th code F = +-1 % (p1 2.3)
L_TOL, L_AT_ISAT, APS0650 = DS.IND_TOL, DS.IND_L_AT_ISAT, DS.APS0650
X5R_TCC, X5R_MAX_C = DS.X5R_TCC, DS.X5R_MAX_C
ESR_BOUND = 0.010            # ohm per capacitor at about 1 MHz: the sheet's ESR plot reads 3 to 5 mohm; 10 mohm is a bound
CAP_TOL_LETTER = DS.CAP_TOL_LETTER
BIAS_CURVE_MPN = "CL21A106KAYNNNE"                      # the only capacitor with a DC-bias curve on file

# what the model depends on, from the netlist: checked when this builds (tests/test_power.py repeats it)
EXPECTED_CAPS = {
    "1V0": {"C181": "100u", "C183": "4.7u", "C184": "47u", "C186": "4.7u", "C187": "470n", "C189": "470n",
            "C191": "470n", "C250": "470n", "C76": "10u", "C78": "10u"},
    "3V8": {"C248": "10u", "C77": "10u", "C80": "10u", "C81": "10u", "C85": "10u", "C87": "10u", "C88": "10u",
            "C94": "10u"},
    "5V6": {"C79": "10u", "C82": "10u", "C83": "10u", "C84": "10u", "C86": "10u"},
}
EXPECTED_MPN = {"U17": "LMR51420YFDDCR", "U18": "LMR51420YFDDCR", "U19": "LMR51420YFDDCR",
                "C76": "CL21A106KAYNNNE", "C77": "CL21A106KAYNNNE", "C79": "CL21A106KAYNNNE"}


def check_expected(nl=NL):
    bad = []
    for rail, caps in EXPECTED_CAPS.items():
        have = {r: nl.comps[r]["value"] for r, _ in nl.nets[OUT_NET[rail]] if r[0] == "C"}
        if have != caps:
            bad.append(f"{rail}: output capacitors {sorted(have.items())} differ from the model's {sorted(caps.items())}")
    for ref, mpn in EXPECTED_MPN.items():
        if nl.comps.get(ref, {}).get("mpn") != mpn:
            bad.append(f"{ref}: MPN {nl.comps.get(ref, {}).get('mpn')!r}, model expects {mpn!r}")
    for rail, (top, bot) in DIVIDERS.items():
        for r in (top, bot):
            if not nl.comps[r]["mpn"].startswith("0402WGF"):
                bad.append(f"{r}: MPN {nl.comps[r]['mpn']!r} is not a 0402WGF +-1 % part")
            elif nl.comps[r]["mpn"][6] != "F":
                bad.append(f"{r}: MPN {nl.comps[r]['mpn']!r} is not a 1 % (F) part")
    for rail, ind in INDUCTOR_OF.items():
        if nl.byref[ind]["2"] != OUT_NET[rail]:
            bad.append(f"{ind} pin 2 is on {nl.byref[ind]['2']!r}, model expects {OUT_NET[rail]!r}")
    return bad


# ---- temperature ---------------------------------------------------------------------------------------------------
# The three temperature cases of every electrical check (the goal's audit rule, ana-12 step 2), besides the typical value:
#   ambient      the part at the ambient range alone (0 and 70 C): worst over tolerance, supply and ambient
#   local_typ    the local temperature of the typical board (typical powers, all GND fills; t_local_typ_max_c)
#   local_worst  the local temperature of the worst-case board (maximum powers, L2 and L5 planes only; t_local_max_c),
#                CLAMPED at the part's rated maximum: a part hotter than its rating is a thermal finding of this analysis
#                (temperature_audit.py), not an electrical corner. This is the headline case: the worst of the three.
CASES = ("ambient", "local_typ", "local_worst")
CASE_TEXT = {"typ": "typical", "ambient": "worst over tolerance, supply and ambient",
             "local_typ": "worst, at the typical board's local temperature",
             "local_worst": "worst, at the worst-case board's local temperature (clamped at the rated maximum)"}
R_T_MAX_C = DS.R_T_MAX_C     # dk-0402wgf6802tce p5 Table 7: operating range -55 to +155 C (the series of every divider resistor)
R_T_MAX_SRC = ["dk-0402wgf6802tce", 5, "operating temperature range -55 to +155 C (Table 7); same figure in "
                                       "temperature_audit.R_RANGE"]


def _local_table():
    if not LOCAL_T.exists():
        return None
    with LOCAL_T.open() as f:
        return {r["refdes"]: (float(r["t_local_min_c"]), float(r["t_local_max_c"]), float(r["t_local_typ_max_c"]))
                for r in csv.DictReader(f)}


LOCAL = _local_table()
LOCAL_NOTE = ("local_temperature.csv, clamped at the rated maximum of each resistor" if LOCAL else
              "ambient only: analysis/31_power/local_temperature.csv does not exist yet (ana-01 step 5); the part "
              "temperature is the ambient, so every temperature-dependent figure here is optimistic by the board "
              "and self heating")


def _plate_table():
    if not LOCAL_T.exists():
        return None
    with LOCAL_T.open() as f:
        return {r["refdes"]: float(r["t_plate_worst_max_c"]) for r in csv.DictReader(f)}


PLATE = _plate_table()


def plate_hot(ref):
    """Worst-case temperature of the board under a part, C: its surroundings without its own junction rise (the figure a
    junction temperature adds its own dissipation to); the hot ambient when local_temperature.csv does not exist."""
    if PLATE and ref in PLATE:
        return PLATE[ref]
    return T_HOT


def rated_max_c(ref):
    """Rated maximum temperature of a part whose temperature enters an electrical corner (the divider resistors), else None."""
    return R_T_MAX_C if re.fullmatch(r"R\d+", ref) else None


def part_temps(ref, case="local_worst", clamp=True):
    """(cold, hot) temperature of a part, C, for one case (CASES): the ambient range alone, or the local temperature of
    step 5 (typical or worst-case board) clamped at the part's rated maximum (`clamp=False` returns it unclamped, for the
    thermal findings); the ambient range when local_temperature.csv does not exist."""
    assert case in CASES, case
    if case == "ambient" or not (LOCAL and ref in LOCAL):
        return (T_COLD, T_HOT)
    cold, hot_worst, hot_typ = LOCAL[ref]
    hot = hot_worst if case == "local_worst" else hot_typ
    if clamp:
        hot = analysis_kit.clamp_temperature(hot, rated_max_c(ref))
    return (cold, hot)


# ---- capacitor derating --------------------------------------------------------------------------------------------
def _bias_table():
    with DCBIAS.open() as f:
        rows = [(float(r["dc_volts"]), float(r["delta_c_percent"])) for r in csv.DictReader(f)]
    return rows


BIAS = _bias_table()


def bias_change(volts):
    """Change of capacitance of the CL21A106KAYNNN at a DC voltage, fraction (negative), read from the vendor curve."""
    if volts <= BIAS[0][0]:
        return BIAS[0][1] / 100
    for (v0, c0), (v1, c1) in zip(BIAS, BIAS[1:]):
        if v0 <= volts <= v1:
            return (c0 + (c1 - c0) * (volts - v0) / (v1 - v0)) / 100
    return BIAS[-1][1] / 100


def cap_tol(ref):
    m = re.match(r"CL\d\d[A-C]\d\d\d([KMJ])", NL.comps[ref]["mpn"])
    return CAP_TOL_LETTER[m.group(1)]


# ana-01 audit (stage 2): a capacitor with no DC-bias curve on file is no longer left out of the minimum (it counted zero,
# which the goal rule forbids). It takes the bounded loss analysis 32 already uses (seqdata.CAP_BIAS_RULE): at most twice
# what the one curve on file loses at the same fraction of the rated voltage, never more than 80 %; its typical value
# stays the nominal (no loss known). The rated voltage is the Samsung part number's code (8th character after the
# tolerance letter: the vendor's ordering code, the same rating as each part's DigiKey page); C0G parts lose nothing.
SAMSUNG_V_CODE = {"R": 4.0, "Q": 6.3, "P": 10.0, "O": 16.0, "A": 25.0, "L": 35.0, "B": 50.0, "C": 100.0}
BIAS_RULE = dict(scale=2.0, cap=0.80, rated_ref_v=25.0)     # = analysis/32_sequencing/seqdata.CAP_BIAS_RULE (assumed)


def cap_class(ref):
    """('X5R' | 'X7R' | 'C0G', rated V) of a capacitor from its part number."""
    mpn = NL.comps[ref]["mpn"]
    m = re.match(r"CL\d\d([ABC])\d\d\d[KMJ]([A-Z])", mpn)
    if m:
        return {"A": "X5R", "B": "X7R", "C": "C0G"}[m.group(1)], SAMSUNG_V_CODE[m.group(2)]
    if re.match(r"\d{4}CG", mpn) or re.match(r"GRM\d{3}5C", mpn):
        return "C0G", 50.0
    raise ValueError(f"{ref} {mpn}: class and rating not decoded")


def keep_min(ref, volts):
    """Fraction of nominal a capacitor keeps at a DC voltage, at the low end: the curve when it has one, else the bounded
    rule (never zero, at most an 80 % loss); C0G keeps all of it."""
    if NL.comps[ref]["mpn"] == BIAS_CURVE_MPN:
        return 1 + bias_change(volts)
    cls, vr = cap_class(ref)
    if cls == "C0G":
        return 1.0
    loss = -bias_change(volts * BIAS_RULE["rated_ref_v"] / vr)
    return 1 - min(BIAS_RULE["cap"], BIAS_RULE["scale"] * loss)


def output_capacitance(rail, v_dc):
    """Capacitance on the output net of a rail, uF: `min` (every part derated: the curve, or the bounded rule of keep_min;
    worst tolerance and X5R class), `typ` (curve parts at bias, the others at nominal), `max` (nominal plus tolerance, no
    derating) and the list of capacitors."""
    caps, cmin, ctyp, cmax = [], 0.0, 0.0, 0.0
    for ref, _ in sorted(NL.nets[OUT_NET[rail]], key=lambda x: (len(x[0]), x[0])):
        if ref[0] != "C":
            continue
        c = netlist.farads(NL.comps[ref]["value"]) * 1e6
        tol = cap_tol(ref)
        has_curve = NL.comps[ref]["mpn"] == BIAS_CURVE_MPN
        bias = bias_change(v_dc) if has_curve else None
        caps.append(dict(ref=ref, value_uF=c, mpn=NL.comps[ref]["mpn"], tol=tol, bias_at_vout=bias,
                         counted_in_min=True, keep_min=keep_min(ref, v_dc)))
        cmax += c * (1 + tol)
        cmin += c * keep_min(ref, v_dc) * (1 - tol) * (1 - X5R_TCC)
        ctyp += c * (1 + bias) if has_curve else c
    return dict(min=cmin, typ=ctyp, max=cmax, caps=caps)


# ---- the output voltage --------------------------------------------------------------------------------------------
def divider_pair(rail):
    top, bot = DIVIDERS[rail]
    tol = TOL_LETTER[NL.comps[top]["mpn"][6]]          # 0402WGF...: the 7th character is the tolerance code
    assert tol == TOL_LETTER[NL.comps[bot]["mpn"][6]]
    return top, bot, NL.r(top), NL.r(bot), tol


def vout_corners(rail, case="local_worst"):
    """Output voltage min / typ / max, V: Vfb from p5, the divider resistors +-1 % with the TCR from 25 C at both
    ends of the divider's temperature (the worst of the two ends is used), at the temperatures of one case (CASES)."""
    top, bot, rt, rb, tol = divider_pair(rail)
    out = dict(typ=VFB["typ"] * (1 + rt / rb))
    for which, vfb, s in (("min", VFB["min"], -1), ("max", VFB["max"], +1)):
        vals = []
        for ref_t in (part_temps(top, case), part_temps(bot, case)):
            for t in ref_t:
                dt = t - 25.0
                vals.append(vfb * (1 + (rt * (1 + s * tol) * (1 + s * R_TCR * abs(dt)))
                                   / (rb * (1 - s * tol) * (1 - s * R_TCR * abs(dt)))))
        out[which] = min(vals) if which == "min" else max(vals)
    return out


def divider_temps(rail, case):
    """The temperatures the divider of a rail is evaluated at in a case: per resistor the local temperature before the clamp
    (`raw_c`, cold and hot), the rated maximum and what is used (`used_c`)."""
    top, bot = DIVIDERS[rail]
    return {r: dict(raw_c=part_temps(r, case, clamp=False), used_c=part_temps(r, case), rated_max_c=rated_max_c(r))
            for r in (top, bot)}


# ---- the checks ----------------------------------------------------------------------------------------------------
def ripple_pp(v_out, vin, l_uh, f):
    """ti-lmr51420 eq. 10, A p-p."""
    return v_out * (vin - v_out) / (vin * l_uh * 1e-6 * f)


def duty_loaded(v_out, vin, i_a, dcr):
    """Duty with the conduction drops at the load: (Vout + I (RDS_LS + DCR)) / (VIN - I (RDS_HS - RDS_LS)); the RDS(on)
    are the 25 C figures, so a hot part has more drop and a longer on-time."""
    return (v_out + i_a * (RDS_LS + dcr)) / (vin - i_a * (RDS_HS - RDS_LS))


def rail_loads(rail):
    d = json.load(LOADS.open())["rails"][rail]
    return dict(typ=d["dc_typ_with_floor_a"], max=d["dc_max_with_floor_a"],
                known_typ=d["dc_typ_a"], known_max=d["dc_max_a"], complete=d["complete"])


def evaluate(rail, l_nom_uh=None, variant="Y", vin=(VIN_MIN, VIN_TYP, VIN_MAX), extra_load_a=None, row=None,
             case="local_worst"):
    """Every check of the step for one buck at one set of choices. `vin` is the (min, typ, max) input voltage,
    `extra_load_a` an added (typ, max) load on the rail (U17 fed from 5V6 loads U19), `row` the inductor row, `case`
    the temperature case of the dividers (CASES; the worst columns are those of that case, the typical ones do not move)."""
    l_nom = l_nom_uh if l_nom_uh is not None else _loads.L_NOM_UH
    ind = row if row is not None else APS0650[l_nom]
    _, dcr, irms, isat = ind
    f = FSW[variant]
    vo = vout_corners(rail, case)
    v_lo, v_typ, v_hi = vin
    loads = rail_loads(rail)
    i_typ = loads["typ"] + (extra_load_a[0] if extra_load_a else 0.0)
    i_max = loads["max"] + (extra_load_a[1] if extra_load_a else 0.0)
    res = dict(rail=rail, l_nom_uh=l_nom, variant=variant, fsw_hz=dict(min=f["min"], typ=f["typ"], max=f["max"]),
               vin_v=dict(min=v_lo, typ=v_typ, max=v_hi), vout_v=vo, load_a=dict(typ=i_typ, max=i_max), case=case,
               divider_temps_c=divider_temps(rail, case))

    # --- P1: duty, on-time, foldback
    ton = lambda v, vi, fs: v / (vi * fs)
    t_typ = ton(vo["typ"], v_typ, f["typ"])
    t_worst = ton(vo["min"], v_hi, f["max"])
    grid = {f"VIN {vi:g} V, fsw {fs / 1e6:g} MHz": ton(vo["typ"], vi, fs)
            for vi in (v_lo, v_typ, v_hi) for fs in (f["min"], f["typ"], f["max"])}
    vin_fold = {k: vo["typ"] / (f[k] * TON_MIN) for k in ("min", "typ", "max")}
    vin_fold_worst = vo["min"] / (f["max"] * TON_MIN)
    f_fold_hi = vo["typ"] / (v_hi * TON_MIN)       # the frequency the loop settles at above the foldback voltage
    d_typ = vo["typ"] / v_typ
    d_load = duty_loaded(vo["typ"], v_typ, i_typ, dcr)
    voff_min = {k: vo["max"] / (1 - f[k] * TOFF_MIN) for k in ("min", "typ", "max")}     # eq. 7, p13
    res["on_time"] = dict(
        duty_typ=d_typ, duty_at_typ_load=d_load,
        t_on_typ_s=t_typ, t_on_worst_s=t_worst, t_on_min_s=TON_MIN, t_on_grid_s=grid,
        ratio_typ=t_typ / TON_MIN, ratio_worst=t_worst / TON_MIN,
        ok_typ=t_typ >= TON_MIN, ok_worst=t_worst >= TON_MIN,
        vin_foldback_v=vin_fold, vin_foldback_worst_v=vin_fold_worst,
        foldback_in_range_typ=vin_fold["typ"] < v_hi, foldback_in_range_worst=vin_fold_worst < v_hi,
        foldback_in_range_at_fsw_max=vin_fold["max"] < v_hi,
        foldback_hz_at_vin_max_fsw_typ=min(f["typ"], f_fold_hi),
        t_on_min_that_just_folds_worst_s=t_worst,    # a unit whose tON_MIN is above this folds back at the corner
        vin_min_no_foldback_off_time_v=voff_min, off_time_ok=voff_min["max"] < v_lo,
        note="tON_MIN has a typical value only (p5); no minimum or maximum is given, so a unit above 70 ns folds back "
             "at a lower input voltage than the typical column says. RDS(on) at 25 C only.")

    # --- P2: ripple current
    corners = []
    for vi, fs, lt, v in itertools.product((v_lo, v_typ, v_hi), (f["min"], f["typ"], f["max"]),
                                           (1 - L_TOL, 1.0, 1 + L_TOL), (vo["min"], vo["typ"], vo["max"])):
        corners.append(ripple_pp(v, vi, l_nom * lt, fs))
    r_typ = ripple_pp(vo["typ"], v_typ, l_nom, f["typ"])
    r_max, r_min = max(corners), min(corners)
    r_sat = ripple_pp(vo["max"], v_hi, l_nom * (1 - L_TOL) * L_AT_ISAT, f["min"])
    kk = lambda r: r / I_RATING
    res["ripple"] = dict(
        pp_typ_a=r_typ, pp_max_a=r_max, pp_min_a=r_min, k_typ=kk(r_typ), k_max=kk(r_max), k_min=kk(r_min),
        k_range=K_RANGE, typ_in_range=K_RANGE[0] <= kk(r_typ) <= K_RANGE[1],
        all_in_range=kk(r_min) >= K_RANGE[0] and kk(r_max) <= K_RANGE[1],
        above_range=kk(r_max) > K_RANGE[1], below_range=kk(r_max) < K_RANGE[0],
        any_below_range=kk(r_min) < K_RANGE[0],
        pp_at_isat_bound_a=r_sat,
        l_min_for_k_uh={f"{k:g}": (v_hi - vo["typ"]) / (I_RATING * k) * vo["typ"] / (v_hi * f["typ"]) * 1e6
                        for k in (0.2, 0.3, 0.6)},                     # eq. 11 at VIN max, typical Vout, fsw
        note="L +-20 % and the sheet's only current point (-40 % at Isat) bound the inductance; the sheet has no "
             "L against current or temperature curve, so the 'at Isat' figure is a bound for any load below Isat.")

    # --- peak current, saturation, current limit
    pk_typ = i_typ + r_typ / 2
    pk_max = i_max + r_max / 2
    irms_max = math.sqrt(i_max ** 2 + r_max ** 2 / 12)
    iout_max = {k: (ILS[k] + ILIM[k]) / 2 for k in ("min", "typ", "max")}
    res["peak"] = dict(
        peak_typ_a=pk_typ, peak_max_a=pk_max, isat_a=isat, isat_is_typ_only=True, irms_rating_a=irms, dcr_ohm=dcr,
        peak_over_isat=pk_max / isat, margin_to_isat_a=isat - pk_max,
        ilim_a=ILIM, margin_to_ilim_min_a=ILIM["min"] - pk_max, normal_peak_below_ilim_min=pk_max < ILIM["min"],
        irms_a=irms_max, irms_ratio=irms_max / irms, copper_loss_max_w=i_max ** 2 * dcr,
        iout_max_eq8_a=iout_max, load_below_iout_max_min=i_max < iout_max["min"],
        isat_above_ilim={k: isat > v for k, v in ILIM.items()},
        ilim_over_isat={k: v / isat for k, v in ILIM.items()},
        fault_saturates_at_ilim_typ=ILIM["typ"] > isat, fault_saturates_at_ilim_max=ILIM["max"] > isat,
        note="Isat is a typical figure with no tolerance (coilank p1, p6) at 25 C; the converter's closed-loop "
             "current limit may differ from the open-loop test value (ti-lmr51420 p6 note 3).")

    # --- output ripple
    c = output_capacitance(rail, vo["typ"])
    n_curve = sum(1 for x in c["caps"] if x["mpn"] == BIAS_CURVE_MPN)
    esr = ESR_BOUND / max(n_curve, 1)
    dv = lambda r, fs, cap: r / (8 * fs * cap * 1e-6)
    dv_c_max = dv(r_max, f["min"], c["min"]) if c["min"] > 0 else None
    dv_worst = dv_c_max + r_max * esr
    dv_typ = dv(r_typ, f["typ"], c["typ"]) + r_typ * esr
    res["output_ripple"] = dict(
        c_min_uF=c["min"], c_typ_uF=c["typ"], c_max_uF=c["max"], caps=c["caps"], n_curve_caps=n_curve,
        esr_ohm=esr, dv_c_worst_v=dv_c_max, dv_esr_worst_v=r_max * esr, dv_worst_v=dv_worst, dv_typ_v=dv_typ,
        dv_worst_pct_of_vout=100 * dv_worst / vo["typ"], dv_typ_pct_of_vout=100 * dv_typ / vo["typ"],
        example_target_pct=100 * EXAMPLE_RIPPLE_FRAC,
        bias_change_at_vout=bias_change(vo["typ"]),
        note="C min counts only capacitors with a DC-bias curve on file (the 10 uF 0805 parts), at the curve value, "
             "-10 % tolerance and the X5R -15 % class limit; the sum of the two ripple terms is an upper bound "
             "(they are not in phase, p18). The 0.5 % is the sheet's design example (Table 9-3), not a limit of "
             "this board; ripple at the loads is ana-05.")
    # temperature of the capacitors against the X5R range
    t_hi = max(part_temps(x["ref"])[1] for x in c["caps"])
    res["output_ripple"]["cap_t_hot_c"] = t_hi
    res["output_ripple"]["x5r_margin_k"] = X5R_MAX_C - t_hi

    # --- loop stability: what the sheet allows
    tab = TABLE_9[variant]
    row_v = 3.3 if vo["typ"] < 4.15 else 5.0
    l_t, c_t = tab[row_v]
    c_lo, c_hi = c["min"], c["max"]
    f0 = lambda l, cc: 1 / (2 * math.pi * math.sqrt(l * 1e-6 * cc * 1e-6))
    res["stability"] = dict(
        table_row_vout=row_v, table_l_uh=l_t, table_c_uf=c_t,
        l_ratio=l_nom / l_t, l_ratio_lo=l_nom * (1 - L_TOL) / l_t, l_ratio_hi=l_nom * (1 + L_TOL) / l_t,
        c_ratio_min=(c_lo / c_t) if c_lo else None, c_ratio_typ=c["typ"] / c_t, c_ratio_max=c_hi / c_t,
        f0_fitted_hz=dict(min=f0(l_nom * (1 + L_TOL), c_hi), max=f0(l_nom * (1 - L_TOL), c_lo) if c_lo else None),
        f0_table_hz=f0(l_t, c_t),
        fsw_over_f0_typ=f["typ"] / f0(l_nom, c["typ"]),
        load_pole_hz=dict(max_load_min_c=i_max / (2 * math.pi * vo["typ"] * c["max"] * 1e-6),
                          max_load_max_c=(i_max / (2 * math.pi * vo["typ"] * c_lo * 1e-6)) if c_lo else None),
        l_in_validated_set=any(abs(l_nom - tab[v][0]) / tab[v][0] < 0.35 for v in tab),
        demonstrated=False,
        k_ind_typ=kk(r_typ))
    return res


STABILITY_STATEMENTS = [
    (LMR, 10, "8.3.1: the loop is internally compensated, 'providing stable operation when using a variety of output "
              "capacitors'; fixed-frequency peak current mode."),
    (LMR, 18, "9.2.2.5: 'designed to be used with a wide variety of LC filters'; COUT 'directly affects ... loop "
              "stability'; no minimum or maximum COUT, no ESR window, no phase margin or crossover is stated."),
    (LMR, 16, "Tables 9-1 and 9-2: validated pairs only, 1.1 MHz: 3.3 uH / 2 x 10 uF at 3.3 V, 4.7 uH / 2 x 10 uF at "
              "5 V, 8.2 uH / 2 x 10 uF at 12 V; 500 kHz: 8.2, 10, 22 uH with 2 x 22 uF. Nothing for 1.0 V and nothing "
              "above 8.2 uH at 1.1 MHz."),
    (LMR, 18, "9.2.2.4: 'With peak current mode control, ensure there is an adequate amount of inductor ripple "
              "current. A larger inductor ripple current improves the comparator signal-to-noise ratio'; KIND 20 to "
              "60 %. The sheet gives no figure for how low the ripple may go."),
]
CANNOT_SHOW = [
    "The loop gain, crossover frequency and phase and gain margin with 33 uH and the fitted capacitors: the "
    "compensation (the error-amplifier RC and CC of the block diagram, p10) and the slope compensation ramp are "
    "not published.",
    "Whether the internal slope compensation, sized for the validated 3.3 to 8.2 uH, over-damps or destabilises the "
    "current loop when the inductor current slope is 4 to 10 times smaller (K_IND 1 to 6 %).",
    "The effect of the derated capacitance (about 20 to 60 % of nominal at 3.8 V and 5.6 V) and its spread on the "
    "crossover.",
    "Light-load FPWM behaviour of the Y variant at the ripple of 26 to 100 mA: the comparator signal to noise the "
    "sheet warns about (p18) cannot be quantified.",
    "The model that would show it is the TI LMR51420XF PSpice model (SLUM825, TI-encrypted, 500 kHz variant): it "
    "does not model the 1.1 MHz Y variant that is fitted, and an encrypted model cannot be inspected for its "
    "compensation values. The bench check is a load-step and a Bode (gain-phase) measurement on the first board.",
]


def case_summary(r):
    """The figures of one evaluation that move with the temperature case: the worst-column result of each check."""
    o, rp, pk, ov = r["on_time"], r["ripple"], r["peak"], r["output_ripple"]
    return dict(vout_min_v=r["vout_v"]["min"], vout_max_v=r["vout_v"]["max"], t_on_worst_s=o["t_on_worst_s"],
                vin_foldback_worst_v=o["vin_foldback_worst_v"], k_max=rp["k_max"], k_min=rp["k_min"],
                peak_max_a=pk["peak_max_a"], dv_worst_v=ov["dv_worst_v"])


def by_case(rail, l_nom, variant):
    """Typical and the three temperature cases of one buck (CASE_TEXT)."""
    typ = evaluate(rail, l_nom, variant, case="ambient")
    out = {"typ": dict(vout_v=typ["vout_v"]["typ"], t_on_typ_s=typ["on_time"]["t_on_typ_s"], k_typ=typ["ripple"]["k_typ"],
                       peak_typ_a=typ["peak"]["peak_typ_a"], dv_typ_v=typ["output_ripple"]["dv_typ_v"])}
    for c in CASES:
        out[c] = case_summary(evaluate(rail, l_nom, variant, case=c))
    return out


def build():
    bad = check_expected()
    assert not bad, bad
    m = json.load(LOADS.open())
    var = {u: re.match(r"LMR51420([XY])", NL.comps[u]["mpn"]).group(1) for u in BUCKS.values()}
    assert set(var.values()) == {"Y"}, var
    l_nom = _loads.L_NOM_UH
    assert l_nom in APS0650, f"{l_nom:g} uH is not a row of the APS0650 table (p6); loads.py stops the build first"
    out = {"source": "analysis/31_power/bucks.py; loads from sim/loads.json (step 1); netlist from kicad/",
           "vin_v": dict(min=VIN_MIN, typ=VIN_TYP, max=VIN_MAX),
           "ambient_c": dict(cold=T_COLD, hot=T_HOT, hot_goal=T_HOT_GOAL), "local_temperature": LOCAL_NOTE,
           "variant_of": var, "mpn": {u: NL.comps[u]["mpn"] for u in BUCKS.values()},
           "lmr": dict(ton_min_s=TON_MIN, toff_min_s=TOFF_MIN, vfb=VFB, ilim=ILIM, ils=ILS, fsw=FSW,
                       k_range=K_RANGE, rating_a=I_RATING),
           "inductor": dict(part=APS0650[l_nom][0], manifest_id=IND, pages="p1 (Isat, Irms, temperature), p2 (tolerance), "
                            "p6 (table)", tol=L_TOL, rows={str(k): v for k, v in APS0650.items()}),
           "stability_statements": STABILITY_STATEMENTS, "cannot_show": CANNOT_SHOW,
           "dcbias": dict(source="samsung-cl21a106kaynnne-sheet (one-page characteristics sheet), DC-bias plot read "
                                 "by read_dcbias.py, reading error about +-2 % of nominal",
                          csv="analysis/31_power/dcbias_cl21a106.csv"),
           "rails": {}, "options": {}}
    out["corners"] = dict(
        cases=CASE_TEXT, headline_case="local_worst", rated_max_c=R_T_MAX_C, rated_max_src=R_T_MAX_SRC,
        rule="A local temperature used for an electrical corner is clamped at the part's rated maximum (the goal's audit "
             "rule): a divider resistor above its 155 C is a thermal finding (temperature_audit.py), not a corner.")
    for rail in BUCKS:
        out["rails"][rail] = evaluate(rail, l_nom, var[BUCKS[rail]])
        out["rails"][rail]["by_case"] = by_case(rail, l_nom, var[BUCKS[rail]])

    # --- options, each recomputed for every check
    opts = {}
    for rail in BUCKS:
        opts[rail] = {"inductor": {f"{l:g} uH": evaluate(rail, l, "Y") for l in APS0650}}
    # 500 kHz variant of U17, with the fitted inductor and with the other values
    opts["1V0"]["variant_500khz"] = {f"{l:g} uH": evaluate("1V0", l, "X") for l in APS0650}
    # U17 fed from 5V6: the input is the 5V6 rail at its own tolerance, and it loads U19
    v56 = vout_corners("5V6")
    ld = rail_loads("1V0")
    eff_typ, eff_max = _loads.eff("1V0", "typ", ld["typ"]), _loads.eff("1V0", "max", ld["max"])
    v10 = vout_corners("1V0")["typ"]
    extra = (v10 * ld["typ"] / (v56["typ"] * eff_typ), v10 * ld["max"] / (v56["typ"] * eff_max))
    feed = {"vin_v": dict(min=v56["min"], typ=v56["typ"], max=v56["max"]),
            "u17": {f"{l:g} uH": evaluate("1V0", l, "Y", vin=(v56["min"], v56["typ"], v56["max"])) for l in APS0650},
            "u17_500khz": {f"{l:g} uH": evaluate("1V0", l, "X", vin=(v56["min"], v56["typ"], v56["max"]))
                           for l in APS0650},
            "u19_with_extra_load": {f"{l:g} uH": evaluate("5V6", l, "Y", extra_load_a=extra) for l in (33.0,)},
            "added_load_on_5v6_a": dict(typ=extra[0], max=extra[1]),
            "added_load_note": "U17 output power over (VIN x efficiency); the efficiency is the 1V0 estimate of loads.py "
                               "(read at VIN 12 V, no curve for a 5.6 V input), so the added current is an estimate",
            "en_pin": dict(
                net="/power/12V", pin="5", rule="ti-lmr51420 p12 (section 8.3.3 note): the EN voltage must not be greater "
                "than VIN + 0.3 V; U17 pin 5 (EN) is on the 12 V net with VIN today, so moving VIN to 5V6 needs EN "
                "moved too (to 5V6 or to a divider), else EN is 6.4 V above VIN, past the absolute maximum (p4: EN "
                "VIN + 0.3 V)",
                en_net_today=NL.byref["U17"]["5"], vin_net_today=NL.byref["U17"]["3"]),
            "sequence_note": "U17 would start after U19 (its 4 ms soft start, 3.2 to 5.4 ms, p5) and only when 5V6 is above "
                             "the VIN UVLO (3.89 V typ, 4.5 V max rising, p5); the 1V0 power-up order is ana-02's."}
    opts["1V0"]["fed_from_5v6"] = feed
    out["options"] = opts
    out["summary"] = summary(out)
    return out


def summary(d):
    s = {}
    for rail, r in d["rails"].items():
        o = r["on_time"]
        s[rail] = dict(
            vout_v=round(r["vout_v"]["typ"], 3),
            t_on_typ_ns=round(o["t_on_typ_s"] * 1e9, 1), t_on_worst_ns=round(o["t_on_worst_s"] * 1e9, 1),
            vin_foldback_typ_v=round(o["vin_foldback_v"]["typ"], 2),
            vin_foldback_fsw_max_v=round(o["vin_foldback_v"]["max"], 2),
            vin_foldback_worst_v=round(o["vin_foldback_worst_v"], 2),
            on_time_ok_worst=o["ok_worst"],
            k_typ=round(r["ripple"]["k_typ"], 3), k_max=round(r["ripple"]["k_max"], 3),
            k_min=round(r["ripple"]["k_min"], 3), k_in_range=r["ripple"]["all_in_range"],
            peak_max_a=round(r["peak"]["peak_max_a"], 3), isat_a=r["peak"]["isat_a"],
            peak_below_ilim_min=r["peak"]["normal_peak_below_ilim_min"],
            fault_saturates_at_ilim_typ=r["peak"]["fault_saturates_at_ilim_typ"],
            fault_saturates_at_ilim_max=r["peak"]["fault_saturates_at_ilim_max"],
            dv_worst_mv=round(r["output_ripple"]["dv_worst_v"] * 1e3, 2),
            c_min_uF=round(r["output_ripple"]["c_min_uF"], 1), c_typ_uF=round(r["output_ripple"]["c_typ_uF"], 1),
            stability_demonstrated=r["stability"]["demonstrated"])
    return s


def check(d):
    assert not check_expected()
    for rail, r in d["rails"].items():
        o, rp, pk, ov = r["on_time"], r["ripple"], r["peak"], r["output_ripple"]
        assert o["t_on_worst_s"] <= o["t_on_typ_s"], rail
        assert o["vin_foldback_worst_v"] <= o["vin_foldback_v"]["max"] <= o["vin_foldback_v"]["typ"] <= \
            o["vin_foldback_v"]["min"], rail
        assert rp["pp_min_a"] <= rp["pp_typ_a"] <= rp["pp_max_a"], rail
        assert pk["peak_max_a"] >= pk["peak_typ_a"] >= r["load_a"]["typ"], rail
        assert ov["c_min_uF"] <= ov["c_typ_uF"] <= ov["c_max_uF"], rail
        assert ov["dv_worst_v"] >= ov["dv_typ_v"] > 0, rail
        assert r["vout_v"]["min"] < r["vout_v"]["typ"] < r["vout_v"]["max"], rail
        bc = r["by_case"]       # the spread widens from the ambient alone to the clamped local temperature
        assert bc["ambient"]["vout_max_v"] <= bc["local_typ"]["vout_max_v"] <= bc["local_worst"]["vout_max_v"], rail
        assert bc["ambient"]["vout_min_v"] >= bc["local_typ"]["vout_min_v"] >= bc["local_worst"]["vout_min_v"], rail
        for x in r["divider_temps_c"].values():           # no electrical corner above the part's rating
            assert x["used_c"][1] <= x["rated_max_c"], rail
    # an option set exists for every rail and covers the whole APS0650 list
    for rail, o in d["options"].items():
        assert set(o["inductor"]) == {f"{l:g} uH" for l in APS0650}, rail
    return True


def show(d):
    print(f"VIN {d['vin_v']}, ambient {d['ambient_c']}; temperature: {d['local_temperature'][:60]}")
    for rail, r in d["rails"].items():
        o, rp, pk, ov, st = r["on_time"], r["ripple"], r["peak"], r["output_ripple"], r["stability"]
        print(f"{rail} {BUCKS[rail]} Vout {r['vout_v']['min']:.3f}/{r['vout_v']['typ']:.3f}/{r['vout_v']['max']:.3f} V"
              f"  fsw {r['fsw_hz']['min'] / 1e6:g}-{r['fsw_hz']['max'] / 1e6:g} MHz  load typ/max "
              f"{r['load_a']['typ']:.3f}/{r['load_a']['max']:.3f} A")
        bc = r["by_case"]
        print("   Vout: typ {:.3f} V; worst over tolerance, supply, ambient {:.3f}-{:.3f}; at the typical board {:.3f}-{:.3f}; "
              "at the worst board, clamped at {:g} C, {:.3f}-{:.3f}".format(
                  bc["typ"]["vout_v"], bc["ambient"]["vout_min_v"], bc["ambient"]["vout_max_v"],
                  bc["local_typ"]["vout_min_v"], bc["local_typ"]["vout_max_v"], R_T_MAX_C,
                  bc["local_worst"]["vout_min_v"], bc["local_worst"]["vout_max_v"]))
        print(f"   t_on typ {o['t_on_typ_s'] * 1e9:.1f} ns, worst {o['t_on_worst_s'] * 1e9:.1f} ns vs {TON_MIN * 1e9:.0f}"
              f" ns; foldback above VIN {o['vin_foldback_v']['typ']:.2f} V (fsw typ), "
              f"{o['vin_foldback_v']['max']:.2f} V (fsw max), {o['vin_foldback_worst_v']:.2f} V (worst); "
              f"in range at worst: {o['foldback_in_range_worst']}")
        print(f"   ripple typ {rp['pp_typ_a'] * 1e3:.0f} mA (K {rp['k_typ']:.3f}), range {rp['pp_min_a'] * 1e3:.0f}-"
              f"{rp['pp_max_a'] * 1e3:.0f} mA (K {rp['k_min']:.3f}-{rp['k_max']:.3f}) vs {K_RANGE}; all in range "
              f"{rp['all_in_range']}")
        print(f"   peak max {pk['peak_max_a']:.3f} A vs Isat {pk['isat_a']} A, ILIM min {ILIM['min']} A; ILIM typ/max "
              f"over Isat {pk['ilim_over_isat']['typ']:.2f}/{pk['ilim_over_isat']['max']:.2f}; irms ratio "
              f"{pk['irms_ratio']:.2f}")
        print(f"   C min/typ/max {ov['c_min_uF']:.1f}/{ov['c_typ_uF']:.1f}/{ov['c_max_uF']:.1f} uF (bias "
              f"{ov['bias_change_at_vout'] * 100:.0f} %); output ripple worst {ov['dv_worst_v'] * 1e3:.2f} mV "
              f"({ov['dv_worst_pct_of_vout']:.2f} %), typ {ov['dv_typ_v'] * 1e3:.2f} mV; L ratio to the sheet's pair "
              f"{st['l_ratio']:.1f}x, C {st['c_ratio_min'] if st['c_ratio_min'] is None else round(st['c_ratio_min'], 1)}"
              f"-{st['c_ratio_max']:.1f}x")
    f = d["options"]["1V0"]["fed_from_5v6"]
    print("U17 from 5V6: VIN", {k: round(v, 2) for k, v in f["vin_v"].items()}, "added load on 5V6",
          {k: round(v, 3) for k, v in f["added_load_on_5v6_a"].items()})


def headlines(d):
    out = []
    for rail, s in d["summary"].items():
        bc = d["rails"][rail]["by_case"]
        out += [(f"{rail}: output, typical", s["vout_v"], "V"),
                (f"{rail}: output low, worst board", bc["local_worst"]["vout_min_v"], "V"),
                (f"{rail}: output high, worst board", bc["local_worst"]["vout_max_v"], "V"),
                (f"{rail}: on-time at worst", s["t_on_worst_ns"], "ns"), (f"{rail}: on-time within the part", s["on_time_ok_worst"], ""),
                (f"{rail}: ripple ratio K, typical", s["k_typ"], ""), (f"{rail}: ripple ratio K, max", s["k_max"], ""),
                (f"{rail}: K inside 0.2 to 0.6", s["k_in_range"], ""),
                (f"{rail}: peak current, maximum", s["peak_max_a"], "A"), (f"{rail}: inductor Isat", s["isat_a"], "A"),
                (f"{rail}: output ripple, worst", s["dv_worst_mv"], "mV"), (f"{rail}: output capacitance, minimum", s["c_min_uF"], "uF")]
    return out


def main(argv=None):
    a = whatif.parser(__doc__).parse_args(argv)
    return whatif.run(a, name="bucks", here=HERE, build=build, check=check, headlines=headlines,
                      files=lambda d: {OUT: whatif.dumps(d)}, show=show)


if __name__ == "__main__":
    sys.exit(main())
