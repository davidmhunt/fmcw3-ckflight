"""ana-01 audit, deep dive of the buck loop rows (coverage.yaml u17_loop, u18_loop, u19_loop; and caps_1v0, caps_3v8,
caps_5v6, whose load step follows the loop): the phase margin of U17, U18 and U19 with their 33 uH inductors (finding P18).

What it computes (nothing is applied to the board; the options are for the user to choose):
  1. Typical and worst phase margin of each buck from both loop models of the survey: the averaged peak-current-mode model
     (survey_circuits.buck_T, the model the LTspice circuits sv_buck_<ref>_loop run; LTspice agrees with it to under
     0.04 deg) and Ridley's simplified model (survey.ridley_pm). The worst is the least margin over the survey's grid
     (12 V +-5 %, 0.95 / 1.1 / 1.25 MHz, L +-20 %, COUT min / typ / max, slope ramp KS 0.5 / 0.75 / 1.0). The difference of
     the two models is the stated uncertainty of the row (model form).
  2. What moves it: one factor at a time from the typical case: the inductor across the sheet's range (Equation 11 of
     ti-lmr51420-datasheet p18 with KIND 0.2 to 0.6 of the 2 A rating) and against its +-20 % tolerance, the output
     capacitance (min / max of bucks.json), the slope ramp (KS, an assumption: the sheet does not give it).
  3. Options, evaluated in the model and NOT applied:
     a. the inductor the sheet's Equation 11 gives at KIND 0.3 (its own example's ratio), rounded to the nearest APS0650 row
        of the same footprint (datasheet.APS0650, coilank-aps-series-datasheet p6, with that row's DCR);
     b. a feed-forward capacitor CFF across the top divider resistor (a zero at 1 / (2 pi RFBT CFF), a pole at VOUT / VREF
        times it): the E6 value with the best typical margin. The LMR51420 sheet names no CFF for this part, so this is a
        model result only;
     c. both together.
     For each: the typical and worst margin by both models.

Validity: the averaged model's network is fitted to Figure 9-6 of the 500 kHz part and ASSUMED for the 1.1 MHz part (the
survey's corner table); the slope ramp is assumed. The margins are behavioural-model figures with the model-form
uncertainty beside them; a bench load step or Bode measurement of the first board settles them.

Run: ./run python3 analysis/31_power/buck_loop.py [--check | --show | --set NAME=VALUE ...]
     no flag writes sim/buck_loop.json and prints the tables; --show prints only; --check compares with the committed file;
     --set (repeatable) changes one input and prints each buck's phase margin, committed against new, writing nothing:
       L5=4.7u, L5..L7=4.7u, L6,L7=10u   an inductor by refdes (an APS0650 value also takes that row's DCR)
       cout.U17=150u, cout=150u          the typical derated output capacitance (min and max scaled with it)
       ks=1.0                            the slope ramp, fixed (the survey varies the assumed KS over 0.5 to 1.0)
"""
from __future__ import annotations

import json
import math
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "tools"))
import datasheet as DS  # noqa: E402
import survey as SV  # noqa: E402
import survey_circuits as S  # noqa: E402

OUT = HERE / "sim" / "buck_loop.json"
VREF = 0.6                           # ti-lmr51420-datasheet p5, VFB typical
IOUT_RATED = 2.0                     # ti-lmr51420-datasheet p1: 2 A (the IOUT of Equation 11, "maximum IOUT supported")
KIND_RANGE = (0.2, 0.3, 0.6)         # p18: KIND 20 % to 60 %; 0.3 the sheet's own example
VIN_MAX = 12.6                       # the requirement's 12 V +5 % (Equation 11 takes the maximum input)
E6 = [1.0, 1.5, 2.2, 3.3, 4.7, 6.8]
CFF_GRID = [m * 10 ** e for e in range(-12, -8) for m in E6]        # 1 pF to 6.8 nF


# --set overrides (what-if; never written): {"l": {ref: H}, "cout": {ref: F}, "ks": value}
OVR: dict = {"l": {}, "cout": {}, "ks": None}
L_OF = {b["l"]: ref for ref, b in S.BUCKS.items()}           # L5 -> U17, L6 -> U18, L7 -> U19


def comp():
    return json.loads((HERE / "sim" / "survey_fit.json").read_text())["buck"]["comp"]


def base_case(ref):
    """The survey's typical case of a buck (survey_circuits.buck_board_cases): 12 V, 1.1 MHz, 33 uH, COUT typ, KS 0.75
    (or the --set values)."""
    typ, _, _ = S.buck_board_cases(ref, comp())
    p = dict(typ["p"])
    if ref in OVR["cout"]:
        p["cout"] = caps(ref)["typ"]
    if OVR["ks"] is not None:
        p["ks"] = OVR["ks"]
    return p


def l_fit(ref):
    """The inductor of a buck: the board's 33 uH, or its --set value."""
    return OVR["l"].get(ref, 33e-6)


def ks_values():
    return (OVR["ks"],) if OVR["ks"] is not None else S.ASSUMED_LMR["ks"]


def caps(ref):
    """Derated output capacitance (bucks.json); a --set value replaces the typical and scales the minimum and maximum with it."""
    o = S._load("bucks.json")["rails"][S.BUCKS[ref]["rail"]]["output_ripple"]
    c = {"min": o["c_min_uF"] * 1e-6, "typ": o["c_typ_uF"] * 1e-6, "max": o["c_max_uF"] * 1e-6}
    if ref in OVR["cout"]:
        k = OVR["cout"][ref] / c["typ"]
        c = {key: v * k for key, v in c.items()}
    return c


def parse_sets(items):
    """--set NAME=VALUE: `L5=4.7u` (or `L5..L7=4.7u`, `L5,L6=...`: an inductor by refdes), `cout.U17=150u` (or `cout=150u`
    for all three: the typical derated output capacitance), `ks=1.0` (the slope ramp, fixed instead of 0.5 to 1.0)."""
    sys.path.insert(0, str(HERE.parents[1] / "tools"))
    import asc_draw  # noqa: PLC0415  (spice_float: 4.7u, 150u)
    for it in items:
        if "=" not in it:
            raise SystemExit(f"buck_loop: --set {it!r}: NAME=VALUE")
        name, val = it.split("=", 1)
        v = asc_draw.spice_float(val)
        if v is None:
            raise SystemExit(f"buck_loop: --set {it!r}: {val!r} is not a number")
        if name == "ks":
            OVR["ks"] = v
            continue
        if name == "cout" or name.startswith("cout."):
            refs = list(S.BUCKS) if name == "cout" else [name.split(".", 1)[1]]
            for r in refs:
                if r not in S.BUCKS:
                    raise SystemExit(f"buck_loop: --set {it!r}: {r} is not one of {list(S.BUCKS)}")
                OVR["cout"][r] = v
            continue
        m = re.fullmatch(r"L(\d+)\.\.L(\d+)", name)
        names = [f"L{i}" for i in range(int(m.group(1)), int(m.group(2)) + 1)] if m else name.split(",")
        for n in names:
            if n not in L_OF:
                raise SystemExit(f"buck_loop: --set {it!r}: {n} is not a buck inductor ({', '.join(L_OF)}), and the names are "
                                 f"L5..L7, cout[.U17], ks")
            OVR["l"][L_OF[n]] = v


def t_cff(p, cmp, f, cff):
    """Loop gain with a feed-forward capacitor across RFBT: the divider becomes RFBB / (RFBT || 1/sCFF + RFBB)."""
    t = S.buck_T(p, cmp, f)
    if not cff:
        return t
    s = 2j * math.pi * f
    zt = 1.0 / (1.0 / p["rfbt"] + s * cff)
    beta0 = p["rfbb"] / (p["rfbt"] + p["rfbb"])
    return t * (p["rfbb"] / (zt + p["rfbb"])) / beta0


def ridley_cff(p, cmp, cff):
    """Ridley's simplified model with the same divider change (survey.ridley_pm with beta(s))."""
    if not cff:
        return SV.ridley_pm(p, cmp)
    import cmath  # noqa: PLC0415
    ts, d = 1 / p["fsw"], p["vo"] / p["vin"]
    mc = 1 + p["ks"] * p["se_ref"] / ((p["vin"] - p["vo"]) / p["l"])
    r, c = p["rload"], p["cout"]
    wp = 1 / (c * r) + ts / (p["l"] * c) * (mc * (1 - d) - 0.5)
    wn, q = math.pi / ts, 1 / (math.pi * (mc * (1 - d) - 0.5))
    k = (r / cmp["ri"]) / (1 + r * ts / p["l"] * (mc * (1 - d) - 0.5))

    def t(f):
        s = 2j * math.pi * f
        zt = 1.0 / (1.0 / p["rfbt"] + s * cff)
        beta = p["rfbb"] / (zt + p["rfbb"])
        zc = 1 / (1 / cmp["ro"] + 1 / (cmp["rc"] + 1 / (s * cmp["cc"])) + s * cmp["cp"])
        return cmp["gm"] * beta * zc * k * (1 + s * c * p["esr"]) / (1 + s / wp) / (1 + s / (wn * q) + (s / wn) ** 2)

    f = 10.0
    while f < 5e6:
        if abs(t(f)) < 1:
            ph = math.degrees(cmath.phase(t(f)))
            return 180 + ph if ph <= 0 else ph - 180
        f *= 1.01
    return None


def pm_avg(p, cmp, cff=0.0):
    fc, pm, _ = S.margins(lambda f: t_cff(p, cmp, f, cff))
    return fc, pm


def with_l(p, l_h):
    """The case with another inductor: its value and, for an APS0650 row, that row's DCR (the switch resistance kept)."""
    q = dict(p, l=l_h)
    row = DS.APS0650.get(round(l_h * 1e6, 1)) if isinstance(DS.APS0650, dict) else None
    if row:
        q["dcr"] = row[1] + (DS.LMR_RDS_HS + DS.LMR_RDS_LS) / 2
    return q


def grid(ref, l_nom, cmp, cff=0.0):
    """Every corner of the survey's grid around an inductor value: the least margin of each model and its corner."""
    p0 = with_l(base_case(ref), l_nom)
    cs = caps(ref)
    fs = DS.LMR_FSW["Y"]
    worst_a = worst_r = None
    for vin in (11.4, 12.0, 12.6):
        for fsw in (fs["min"], fs["typ"], fs["max"]):
            for lm in (0.8, 1.0, 1.2):
                for ck, c in cs.items():
                    for ks in ks_values():
                        p = dict(p0, vin=vin, fsw=fsw, l=l_nom * lm, cout=c, ks=ks, ckey=ck)
                        _, pm = pm_avg(p, cmp, cff)
                        pr = ridley_cff(p, cmp, cff)
                        corner = dict(vin=vin, fsw_mhz=fsw / 1e6, l_uh=round(l_nom * lm * 1e6, 3), cout=ck, ks=ks)
                        if pm is not None and (worst_a is None or pm < worst_a[0]):
                            worst_a = (pm, corner)
                        if pr is not None and (worst_r is None or pr < worst_r[0]):
                            worst_r = (pr, corner)
    return worst_a, worst_r


def l_eq11(vo, kind, fsw=None):
    fsw = fsw or DS.LMR_FSW["Y"]["typ"]
    return (VIN_MAX - vo) / (IOUT_RATED * kind) * vo / (VIN_MAX * fsw)


def nearest_aps(l_h):
    vals = sorted(DS.APS0650)
    return min(vals, key=lambda v: abs(math.log(v * 1e-6 / l_h))) * 1e-6


def evaluate(ref, l_h, cmp, cff=0.0):
    p = with_l(base_case(ref), l_h)
    fc, pm = pm_avg(p, cmp, cff)
    pr = ridley_cff(p, cmp, cff)
    wa, wr = grid(ref, l_h, cmp, cff)
    return dict(l_uh=round(l_h * 1e6, 3), cff_pf=round(cff * 1e12, 3), fc_typ_hz=fc, pm_typ_avg=pm, pm_typ_ridley=pr,
                pm_worst_avg=wa[0], worst_corner_avg=wa[1], pm_worst_ridley=wr[0], worst_corner_ridley=wr[1])


CFF_TARGET_DEG = 60.0     # the smallest E6 CFF whose typical margin reaches this; above it the step is overdamped and a larger
                          # CFF passes more output ripple to FB (a choice of this deep dive, not a sheet figure)


def best_cff(ref, l_h, cmp):
    """The smallest E6 value whose typical margin (averaged model) reaches CFF_TARGET_DEG, else the value with the best one."""
    p = with_l(base_case(ref), l_h)
    best = None
    for c in CFF_GRID:
        _, pm = pm_avg(p, cmp, c)
        if pm is not None and pm >= CFF_TARGET_DEG:
            return c
        if pm is not None and (best is None or pm > best[1]):
            best = (c, pm)
    return best[0]


def build():
    cmp = comp()
    out = {"source": "analysis/31_power/buck_loop.py (ana-01 audit, deep dive of u17_loop, u18_loop, u19_loop)",
           "rule_deg": SV.PM_RULE_DEG, "kind_range": list(KIND_RANGE), "iout_rated_a": IOUT_RATED, "vin_max_v": VIN_MAX,
           "bucks": {}}
    for ref, b in S.BUCKS.items():
        p = base_case(ref)
        vo = p["vo"]
        fitted = evaluate(ref, l_fit(ref), cmp)
        fitted["unc_typ_deg"] = fitted["pm_typ_ridley"] - fitted["pm_typ_avg"]
        fitted["unc_worst_deg"] = fitted["pm_worst_ridley"] - fitted["pm_worst_avg"]
        # what moves it: one factor at a time from the typical case (averaged model; Ridley beside it)
        moves = []
        for name, q in ([("L %s uH (KIND %g, Equation 11)" % (S.g(round(l_eq11(vo, k) * 1e6, 2)), k), with_l(p, l_eq11(vo, k)))
                         for k in KIND_RANGE]
                        + [("L 26.4 uH (33 uH -20 %)", dict(p, l=26.4e-6)), ("L 39.6 uH (33 uH +20 %)", dict(p, l=39.6e-6))]
                        + [("COUT %s (%.0f uF)" % (k, c * 1e6), dict(p, cout=c)) for k, c in caps(ref).items() if k != "typ"]
                        + [("KS %g (slope ramp, assumed)" % ks, dict(p, ks=ks)) for ks in (0.5, 1.0)]):
            fc, pm = pm_avg(q, cmp)
            moves.append(dict(what=name, fc_hz=fc, pm_avg=pm, pm_ridley=SV.ridley_pm(q, cmp)))
        l_opt = nearest_aps(l_eq11(vo, 0.3))
        c_opt = best_cff(ref, 33e-6, cmp)
        c_both = best_cff(ref, l_opt, cmp)
        options = {
            "inductor": dict(evaluate(ref, l_opt, cmp), what="L%s %g uH (APS0650, Equation 11 at KIND 0.3 gives %.2f uH)"
                             % (b["l"][1:], l_opt * 1e6, l_eq11(vo, 0.3) * 1e6), l_eq11_uh=l_eq11(vo, 0.3) * 1e6),
            "cff": dict(evaluate(ref, 33e-6, cmp, c_opt), what="CFF %s pF across %s (33 uH kept)" % (S.g(c_opt * 1e12), b["rt"])),
            "both": dict(evaluate(ref, l_opt, cmp, c_both), what="%g uH and CFF %s pF" % (l_opt * 1e6, S.g(c_both * 1e12))),
        }
        out["bucks"][ref] = dict(rail=b["rail"], vout_v=vo, cout_uf={k: v * 1e6 for k, v in caps(ref).items()},
                                 l_eq11_uh={str(k): l_eq11(vo, k) * 1e6 for k in KIND_RANGE},
                                 fitted=fitted, moves=moves, options=options)
    return out


def _r(x):
    if isinstance(x, float):
        return round(x, 4)
    if isinstance(x, dict):
        return {k: _r(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_r(v) for v in x]
    return x


def table(d):
    lines = []
    for ref, b in d["bucks"].items():
        f = b["fitted"]
        lines.append("%s %s, 33 uH: typical %.0f deg (averaged) / %.0f deg (Ridley) at %.1f kHz; worst %.0f / %.0f deg; "
                     "model-form uncertainty %.0f deg (typical)" % (ref, b["rail"], f["pm_typ_avg"], f["pm_typ_ridley"],
                                                                    f["fc_typ_hz"] / 1e3, f["pm_worst_avg"], f["pm_worst_ridley"],
                                                                    f["unc_typ_deg"]))
        for m in b["moves"]:
            lines.append("    moves: %-40s %6.1f deg (Ridley %5.1f) at %.1f kHz" % (m["what"], m["pm_avg"], m["pm_ridley"], m["fc_hz"] / 1e3))
        for k, o in b["options"].items():
            lines.append("    option %-9s %-52s typical %5.1f / %5.1f deg, worst %6.1f / %6.1f deg" % (
                k, o["what"], o["pm_typ_avg"], o["pm_typ_ridley"], o["pm_worst_avg"], o["pm_worst_ridley"]))
    return "\n".join(lines)


def whatif_table(old, new):
    """The phase margin of each buck, committed against the --set run (typical and worst, both models)."""
    lines = []
    for ref in new["bucks"]:
        a, b = old["bucks"][ref]["fitted"], new["bucks"][ref]["fitted"]
        lines.append("%s %s: L %g -> %g uH; typical %.1f -> %.1f deg (averaged), %.1f -> %.1f deg (Ridley); worst %.1f -> %.1f "
                     "(averaged), %.1f -> %.1f (Ridley); crossover %.1f -> %.1f kHz" % (
                         ref, new["bucks"][ref]["rail"], a["l_uh"], b["l_uh"], a["pm_typ_avg"], b["pm_typ_avg"], a["pm_typ_ridley"],
                         b["pm_typ_ridley"], a["pm_worst_avg"], b["pm_worst_avg"], a["pm_worst_ridley"], b["pm_worst_ridley"],
                         a["fc_typ_hz"] / 1e3, b["fc_typ_hz"] / 1e3))
    return "\n".join(lines)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if "--help" in argv or "-h" in argv:
        print(__doc__)
        return 0
    sets = [argv[i + 1] for i, a in enumerate(argv) if a == "--set" and i + 1 < len(argv)] + \
        [a.split("=", 1)[1] for a in argv if a.startswith("--set=")]
    if sets:
        parse_sets(sets)
        new = _r(build())
        print("what if " + ", ".join(sets) + " (buck_loop.py; sim/buck_loop.json untouched)")
        print(whatif_table(json.loads(OUT.read_text()), new))
        return 0
    d = _r(build())
    text = json.dumps(d, indent=1) + "\n"
    if "--check" in argv:
        old = OUT.read_text() if OUT.exists() else ""
        if old != text:
            print("buck_loop: sim/buck_loop.json differs from the model (rerun without --check)")
            return 1
        print("buck_loop: sim/buck_loop.json matches")
        return 0
    print(table(d))
    if "--show" not in argv:
        OUT.write_text(text)
        print("wrote", OUT.relative_to(HERE.parents[1]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
