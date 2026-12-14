#!/usr/bin/env python3
"""ana-03 step 6 (findings R9, R1, R16, R17): the TX output: power at the SMA with its uncertainty against the requirement, the harmonic
level at the SMA from the VCO and PA data and what a filter footprint would need, and the PA's pin 9 supply against both Qorvo
evaluation schematics.

What it computes (2-RX, 5.8 GHz):

  1. The power at the SMA in six cases, each the cascade VCO, splitter arm, pad U12, DC block C300, PA U14, coupler Z1 (the stage table's
     figures through overload.py's `tx_power` rules, one model of the chain): `typ` (typical figures, 25 C); `min_25` and `max_25` (every stage at its
     datasheet minimum or maximum, 25 C); `tol_low` (the minima at the hot ambient of the requirements, the PA's gain and the VCO's
     power moved by the sheets' temperature curves); `temp_low` (the same with the local temperature of the parts on top, clamped at the
     end of the curves, 85 C: the PA is rated to 105 C but its curves stop at 85 C); `tol_high` (the maxima at the cold ambient). The
     requirement (limits.yaml `tx_power_min_dbm`, REQ-04) is judged at the worst case. The uncertainty of the typical figure is the root
     sum of squares of the disagreements between the sources on file for each stage (the PA's table typical gain, its graph and its
     S-parameter file; the coupler's assumed loss and the openEMS through loss; the pad and the DC block), not a statistical figure: the
     sheet's minimum and maximum are bounds, and the range between them is not a distribution.
  2. Variants of the typical case, each a different source for one stage: the PA's S-parameter gain (the anchor that does not come from the
     table), the PA's graph reading, the openEMS coupler through loss (finding R6), the splitter bound of finding R5 at its low end.
  3. The harmonics at the SMA. What is published: the VCO's second and third harmonic (-15 and -30 dBc typical, no limits), the pad's
     attenuation to 15 GHz, the PA's gain curve to 7.8 GHz. What is not: the PA's gain at 11.6 and 17.4 GHz, the PA's own harmonic
     generation, the harmonic loss of the splitter, coupler and DC block. The VCO-sourced harmonic is therefore a ceiling (the PA's gain
     taken at the highest value its curve reaches at its last plotted point, and the passives lossless where unpublished); the limiting case (no roll-off, equal
     gain at the harmonic) returns the VCO's own dBc. The PA-generated part is marked unpublished (the sibling TQP5525 sheet gives -45 dBm/MHz,
     for a modulated signal and a different part).
  4. What a filter footprint needs: the rejection at 2 f0 and 3 f0 against candidate harmonic limits (what-if values, not requirements), the
     ideal Chebyshev order for it, the loss budget (each dB of passband loss is a dB off the TX power), and the place that spares the LO.
  5. The PA's pin 9 against both evaluation schematics, from the netlist: the pin-9 net, the pin 18/19 net, and the options.

Run (one evaluation, alone; prints its table):

    ./run --native uv run python analysis/33_rf_chain/tx.py [--show] [--check] [--verbose] [--set NAME=VALUE ...]

NAME is a refdes of the netlist (R9, R11, R12, ...), `tx_power_min_dbm` (the requirement), `ambient` and `ambient_cold`, `harmonic_limit_dbc` (the
headline limit of the filter rows), `filter_loss_db` (the passband loss of a filter inserted after Z1) and `pa_edge_gain_db` (the ceiling of the PA's
gain at the harmonics, default the curve's reading at 7.8 GHz plus its reading uncertainty). The run prints what changed against the committed
`tx.json`; `--check` compares and never writes. Without --show or --check it writes `tx.json` and `tx.csv`.
"""
from __future__ import annotations

import csv
import importlib.util
import io
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import whatif  # noqa: E402

whatif.early(__doc__, extra=(("harmonic_limit_dbc", "headline harmonic limit, dBc"), ("filter_loss_db", "passband loss of a filter after Z1, dB"),
                             ("pa_edge_gain_db", "ceiling of the PA gain at the harmonics, dB")))
import limits  # noqa: E402

DATA = whatif.data_dir(HERE)
JSON_OUT = DATA / "tx.json"
CSV_OUT = DATA / "tx.csv"
COUPLER_JSON = HERE / "coupler.json"
CASES = ("typ", "min_25", "tol_low", "temp_low", "max_25", "tol_high")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


OV = _load("rfchain_overload_tx", HERE / "overload.py")      # the TX power rules and the netlist reader of the other steps
TD = _load("rfchain_txdata", HERE / "txdata.py")
RP, LP, NET = OV.RP, OV.LP, OV.NET
fnum, db, undb = OV.fnum, LP.db, LP.undb

# ---- the board, read from the netlist -------------------------------------------------------------------------------------
EXPECTED_NETS = {
    ("U14", "9"): "Net-(C306-Pad2)", ("C306", "2"): "Net-(C306-Pad2)", ("C307", "2"): "Net-(C306-Pad2)",
    ("U14", "18"): "Net-(U14-VCC2)", ("U14", "19"): "Net-(U14-VCC2)", ("FB4", "2"): "Net-(U14-VCC2)", ("R302", "2"): "Net-(U14-VCC2)",
    ("R302", "1"): "Net-(U14-VCC1)", ("U14", "20"): "Net-(U14-VCC1)", ("FB4", "1"): "/5V",
    ("U14", "13"): "Net-(U14-RFOUT)", ("Z1", "1"): "Net-(U14-RFOUT)", ("Z1", "2"): "Net-(U15-Pad1)", ("U15", "1"): "Net-(U15-Pad1)",
}
PIN9_NODES = {("C306", "2"), ("C307", "2"), ("U14", "9")}      # the pin-9 net holds exactly these pins: no feed
EXPECTED_VALUES = {"C306": "10u", "C307": "220p", "R302": "27", "C300": "10p"}
EXPECTED_MPN = {"U14": "QPA9501TR13", "U10": "HMC431LP4E", "U12": "YAT-3A+"}


def check_netlist(nl) -> None:
    errs = []
    for (ref, pin), net in EXPECTED_NETS.items():
        got = nl.byref.get(ref, {}).get(pin)
        if got != net:
            errs.append(f"{ref} pin {pin}: net {got!r}, the model was written for {net!r}")
    got = set(nl.nets.get("Net-(C306-Pad2)", []))
    if got != PIN9_NODES:
        errs.append(f"net Net-(C306-Pad2): pins {sorted(got)}, the model was written for exactly {sorted(PIN9_NODES)}")
    for ref, val in EXPECTED_VALUES.items():
        if ref not in nl.comps or nl.comps[ref]["value"] != val:
            errs.append(f"{ref}: value {nl.comps.get(ref, {}).get('value')!r}, the model was written for {val!r}")
    for ref, mpn in EXPECTED_MPN.items():
        if nl.comps.get(ref, {}).get("mpn") != mpn:
            errs.append(f"{ref}: MPN {nl.comps.get(ref, {}).get('mpn')!r}, the model was written for {mpn!r}")
    if errs:
        raise SystemExit("tx: the schematic differs from what this model was written for:\n  " + "\n  ".join(errs))


# ---- the power at the SMA ---------------------------------------------------------------------------------------------------
def interp(table: dict, t: float) -> float:
    """Piecewise-linear reading of a three-point temperature table, the temperature clamped to the table's ends (no extrapolation)."""
    ts = sorted(table)
    t = min(max(t, ts[0]), ts[-1])
    for a, b in zip(ts, ts[1:]):
        if a <= t <= b:
            return table[a] + (table[b] - table[a]) * (t - a) / (b - a)
    return table[ts[-1]]


def pa_gain_delta(t: float) -> float:
    """The PA's gain at temperature t relative to 25 C (p5 curves), dB."""
    return interp(TD.PA_GAIN_T_DB, t) - TD.PA_GAIN_T_DB[25]


def vco_delta(t: float) -> float:
    return interp(TD.VCO_P_T_DELTA_DB, t)


def cascade(rows: dict, k: int, split: float, t_c: float, *, filter_loss_db: float = 0.0, coupler_db=None, pa_gain_db=None, vco_dbm=None) -> dict:
    """The TX cascade for stage index k (0 typical, 1 lowest, 2 highest figures of the stage table) at the local temperature t_c.
    Optional overrides replace one stage's value (the variants)."""
    vco = rows["vco"]
    p0 = fnum(vco["out_level_min_dbm"]) if k == 1 else fnum(vco["out_level_dbm"])
    p0 = (p0 if vco_dbm is None else vco_dbm) + vco_delta(t_c)
    pa = rows["pa"]
    g_pa = (OV.srange(pa)[k] if pa_gain_db is None else pa_gain_db) + pa_gain_delta(t_c)
    g_pad = OV.srange(rows["pad_tx"])[k]
    g_dc = OV.srange(rows["dcblock_pa"])[k]
    g_cpl = (OV.srange(rows["coupler"])[k] if coupler_db is None else coupler_db) - filter_loss_db
    pa_in = p0 + split + g_pad + g_dc
    pa_out = pa_in + g_pa
    sma = pa_out + g_cpl
    p1db = fnum(pa["op1db_dbm"]) if k == 0 else fnum(pa["op1db_min_dbm"])
    # past the PA's 1 dB input point (output 1 dB point - gain + 1, as level_plan.py and overload.py take it): the cascade is linear, so
    # the level after the PA is then an overstatement, capped by the PA's saturated power (unpublished)
    past = pa_in - (p1db - g_pa + 1)
    out = dict(vco_dbm=p0, split_db=split, pad_db=g_pad, dcblock_db=g_dc, pa_gain_db=g_pa, coupler_db=g_cpl, pa_in_dbm=pa_in, pa_out_dbm=pa_out,
               sma_dbm=sma, sma_w=undb(sma) * 1e-3, t_c=t_c, pa_p1db_dbm=p1db, pa_margin_p1db_out_db=p1db - pa_out,
               pa_compressed=p1db - pa_out < 0,         # the linear output at or above the PA's (minimum) 1 dB output point
               pa_past_p1db_db=past, linear_overstated=past > 0,
               pa_margin_abs_in_db=fnum(pa["max_in_dbm"]) - pa_in)
    if past > 0:     # the TX with the PA output at its 1 dB output point (minimum, typical): where the cap begins
        out["sma_at_pa_op1db_dbm"] = [fnum(pa["op1db_min_dbm"]) + g_cpl, fnum(pa["op1db_dbm"]) + g_cpl]
    return out


def case_spec(rows: dict, temps: dict) -> dict:
    """The six cases as (stage index, temperature): 0 typical, 1 lowest, 2 highest figures of the stage table. The local temperature of
    the PA is clamped at its rated maximum and at the end of the sheets' curves. level_plan.py judges the LO drive and the PLL input at
    these same cases (one definition)."""
    t_loc = min(float(rows["pa"]["t_corner_max_c"] or rows["pa"]["t_rated_max_c"]), TD.PA_T_DATA_MAX_C)
    return dict(typ=(0, 25.0), min_25=(1, 25.0), tol_low=(1, temps["hot"]), temp_low=(1, t_loc), max_25=(2, 25.0), tol_high=(2, temps["cold"]))


def tx_cases(rows: dict, split: tuple, temps: dict, floss: float) -> dict:
    spec = case_spec(rows, temps)
    return {name: cascade(rows, k, split[k], t, filter_loss_db=floss) for name, (k, t) in spec.items()}


def bound_cases(rows: dict, temps: dict, floss: float) -> dict:
    """The five non-typical cases again with the splitter bound of finding R5 on top (the TX arm at its lowest gain over the reflections
    of the unterminated ADF4158 input for the minimum cases, its highest for the maximum cases: stages.csv row split_tx), so the worst case
    takes the datasheet corner, the temperature and the splitter bound at once. The maximum ones put the PA past its 1 dB input point:
    their level is a linear overstatement, not a prediction (the requirement is a minimum, so they do not set the verdict)."""
    s = rows["split_tx"]
    return {f"bound_{name}": cascade(rows, k, fnum(s["gain_min_db" if k == 1 else "gain_max_db"]), t, filter_loss_db=floss)
            for name, (k, t) in case_spec(rows, temps).items() if k}


def three_cases(judged: dict, local=("temp_low", "bound_temp_low")) -> dict:
    """The audit rule's three cases from the judged margins: typical; the worst over tolerance, supply, the splitter bound and the ambient
    range; the worst with the local temperature (clamped at the rated maximum) on top."""
    def pick(names):
        n = min(names, key=lambda c: judged[c]["margin_db"])
        return dict(case=n, **judged[n])
    return dict(typical=pick(["typ"]), worst_ambient=pick([c for c in judged if c not in local]), worst_local=pick(list(judged)))


def typical_uncertainty(rows: dict, z1_loss_db: float) -> dict:
    """The disagreement of the sources on file for each stage's typical figure, half the spread each, added in quadrature."""
    pa = rows["pa"]
    pa_vals = [fnum(pa["gain_db"]), TD.PA_GAIN_T_DB[25], fnum(pa["sparam_s21_db"])]
    parts = dict(
        pa_gain=(max(pa_vals) - min(pa_vals)) / 2,
        coupler=abs(abs(fnum(rows["coupler"]["gain_db"])) - z1_loss_db) / 2,
        pad=abs(fnum(rows["pad_tx"]["gain_db"]) - (-fnum(rows["pad_tx"]["nf_db"]))) / 2 + 0.035,
        dcblock=abs(fnum(rows["dcblock_pa"]["gain_min_db"]) - fnum(rows["dcblock_pa"]["gain_max_db"])) / 2,
        splitter=0.04)
    return dict(parts_db=parts, rss_db=math.sqrt(sum(v * v for v in parts.values())))


def variants(rows: dict, split: tuple, z1_loss_db: float, floss: float) -> dict:
    s = rows["split_tx"]
    out = {"table": cascade(rows, 0, split[0], 25.0, filter_loss_db=floss)}
    out["pa_s2p_gain"] = cascade(rows, 0, split[0], 25.0, filter_loss_db=floss, pa_gain_db=fnum(rows["pa"]["sparam_s21_db"]))
    out["pa_graph_gain"] = cascade(rows, 0, split[0], 25.0, filter_loss_db=floss, pa_gain_db=TD.PA_GAIN_T_DB[25])
    out["z1_openems"] = cascade(rows, 0, split[0], 25.0, filter_loss_db=floss, coupler_db=-z1_loss_db)
    out["splitter_bound_low"] = cascade(rows, 0, fnum(s["gain_min_db"]), 25.0, filter_loss_db=floss)
    out["splitter_bound_high"] = dict(cascade(rows, 0, fnum(s["gain_max_db"]), 25.0, filter_loss_db=floss),
                                      note="the PA input is past its 1 dB point and its saturated power is unpublished: the level is not a prediction")
    return out


def z1_through_loss() -> float:
    """The highest through loss at 5.8 GHz over the openEMS cases (coupler.json, with the line loss)."""
    c = json.loads(COUPLER_JSON.read_text())["cases"]
    return max(v["spots"]["5.80"]["through_loss_db"] for v in c.values())


# ---- the harmonics ---------------------------------------------------------------------------------------------------------------
def harmonics(rows: dict, p_fund_dbm: float, split_db: float, pa_edge_ceiling_db: float, order: int) -> dict:
    """The VCO-sourced harmonic of order `order` at the SMA: a ceiling under the stated assumptions, and the limiting case (the harmonic passes
    as the fundamental does) whose answer is the VCO's own dBc. Only what is published enters; each unpublished figure is named."""
    vco_typ = fnum(rows["vco"]["out_level_dbm"])
    vco_h = vco_typ + TD.VCO_HARMONIC_DBC[order]
    f_lo, f_hi = order * TD.BAND_GHZ[0], order * TD.BAND_GHZ[-1]
    pad_pub = TD.PAD_SPEC_RANGE_GHZ[0] <= f_lo and f_hi <= TD.PAD_SPEC_RANGE_GHZ[1]
    pad_db = -TD.PAD_SPEC_MIN_DB if pad_pub else 0.0           # least loss the sheet allows; beyond 15 GHz nothing: 0 dB is the loosest bound
    dc_db = 0.0                                                 # lossless: the capacitor's loss at the harmonic is unpublished
    cpl_db = fnum(rows["coupler"]["gain_max_db"])               # the lossless coupler's through loss (-0.14 dB): the harmonic's loss is not simulated
    ceiling = vco_h + split_db + pad_db + dc_db + pa_edge_ceiling_db + cpl_db
    # the limiting case: in-band typical stages for the harmonic too (same passive loss, same PA gain): equal to the fundamental's dBc
    flat = vco_h + split_db + OV.srange(rows["pad_tx"])[0] + OV.srange(rows["dcblock_pa"])[0] + OV.srange(rows["pa"])[0] + OV.srange(rows["coupler"])[0]
    fund = vco_typ + split_db + OV.srange(rows["pad_tx"])[0] + OV.srange(rows["dcblock_pa"])[0] + OV.srange(rows["pa"])[0] + OV.srange(rows["coupler"])[0]
    return dict(order=order, freq_ghz=[f_lo, order * TD.BAND_GHZ[1], f_hi], vco_harmonic_dbm=vco_h, vco_harmonic_dbc=TD.VCO_HARMONIC_DBC[order],
                split_db=split_db, pad_db=pad_db, pad_published=pad_pub, dcblock_db=dc_db, pa_gain_ceiling_db=pa_edge_ceiling_db, coupler_db=cpl_db,
                ceiling_dbm=ceiling, ceiling_dbc=ceiling - p_fund_dbm, no_rolloff_dbm=flat, no_rolloff_dbc=flat - fund,
                unpublished=["the PA's gain at %.1f to %.1f GHz (the sheet's curve ends at %.1f GHz)" % (f_lo, f_hi, TD.PA_GAIN_EDGE_GHZ),
                             "the PA's own harmonic generation (QPA9501 rev. J has no harmonic row)",
                             "the splitter's, DC block's and coupler's loss at the harmonic (no data above the band)"
                             + ("" if pad_pub else "; the pad's attenuation above 15 GHz")])


def chebyshev_order(rej_db: float, f_stop_ghz: float, f_edge_ghz: float, ripple_db: float) -> int | None:
    """The order of an ideal Chebyshev low-pass of passband edge f_edge and ripple `ripple_db` that gives `rej_db` at f_stop (closed form)."""
    if rej_db <= 0:
        return None
    eps2 = 10 ** (ripple_db / 10) - 1
    n = math.acosh(math.sqrt((10 ** (rej_db / 10) - 1) / eps2)) / math.acosh(f_stop_ghz / f_edge_ghz)
    return max(1, math.ceil(n - 1e-9))


def filter_needs(harm: dict, limit_dbc: float) -> dict:
    out = {}
    f_edge = TD.BAND_GHZ[-1] * TD.FILTER_EDGE_MARGIN
    for k, h in harm.items():
        rej = max(0.0, h["ceiling_dbc"] - limit_dbc)
        out[k] = dict(limit_dbc=limit_dbc, rejection_db=rej, stop_ghz=h["freq_ghz"][0], edge_ghz=f_edge,
                      order=chebyshev_order(rej, h["freq_ghz"][0], f_edge, TD.FILTER_RIPPLE_DB))
    return out


# ---- the PA's pin 9 -----------------------------------------------------------------------------------------------------------------
def pin9(nl) -> dict:
    p9 = sorted(f"{r}.{p}" for r, p in nl.nets["Net-(C306-Pad2)"])
    p18 = sorted(f"{r}.{p}" for r, p in nl.nets["Net-(U14-VCC2)"])
    fed = bool(set(nl.nets["Net-(C306-Pad2)"]) - PIN9_NODES)      # a feed would add a pin (a ferrite, a resistor, a track to the supply net)
    return dict(
        board=dict(pin9_net="Net-(C306-Pad2)", pin9_members=p9, pin18_19_net="Net-(U14-VCC2)", pin18_19_members=p18, supply_net="/5V behind FB4 (U14 pins 18 and 19)",
                   pin9_fed=fed, c307_other_pad_net=nl.byref["C307"]["1"], r305_value=nl.comps.get("R305", {}).get("value"),
                   r303_value=nl.comps.get("R303", {}).get("value"), r302_value=nl.comps["R302"]["value"]),
        evaluation=TD.EVAL, internal_tie_published=TD.PA_INTERNAL_TIE_PUBLISHED, pin_function=TD.PA_PINS,
        verdict="confirmed: pin 9's net holds the chip pin, C306 (10 uF) and C307 (220 pF) and no feed; both evaluation schematics wire pin 9 to the VCC3 node "
                "that pin 18 uses; no sheet says the package joins pins 9 and 18, so the effect on gain and power cannot be given from the sheets",
        options=[
            dict(id="tie_layout", what="tie pin 9's net to the pin 18/19 net (a track, or a net tie in the schematic)", cost="one short track (the pin-9 and C306 pad sit on the "
                 "opposite edge from pin 18); a schematic net change, so a user decision; removes the question", changes="schematic and layout"),
            dict(id="bench_bodge", what="bridge C306 pad 2 to a pad of the pin 18/19 net (C303 pad 2) with a wire on the first board and compare the TX power and the PA current",
                 cost="minutes, no board change; settles whether the open pin costs power", changes="none"),
            dict(id="leave", what="leave as inherited (the TQP5525 board worked this way)", cost="none; the open pin's effect stays unmeasured", changes="none")])


# ---- the whole evaluation ----------------------------------------------------------------------------------------------------------------
def build() -> dict:
    nl = NET.read()
    check_netlist(nl)
    rows = LP.load_rows("2rx")
    lims = limits.load()
    req = limits.value(lims, "tx_power_min_dbm")
    temps = RP.temperatures(rows)
    floss = whatif.number("filter_loss_db", 0.0)
    limit_h = whatif.number("harmonic_limit_dbc", -40.0)
    split = OV.split_range()
    z1 = z1_through_loss()
    cases = tx_cases(rows, split, temps, floss)
    unc = typical_uncertainty(rows, z1)
    var = variants(rows, split, z1, floss)
    pa_edge = max(TD.PA_GAIN_EDGE_DB.values()) + TD.PA_GAIN_EDGE_READ_DB
    pa_edge = whatif.number("pa_edge_gain_db", pa_edge)
    p_fund = cases["typ"]["sma_dbm"]
    harm = {f"h{n}": harmonics(rows, p_fund, split[0], pa_edge, n) for n in (2, 3)}
    bcases = bound_cases(rows, temps, floss)
    def verdict(v):
        """pass / fail against the minimum requirement (REQ-04 is a minimum only). Past its 1 dB input point the PA still delivers at
        least its 1 dB output power, so a compressed case is judged on the port level at the PA's minimum 1 dB point (the exact level
        stays unsettled; the LO maximum and the leakage keep their own "unsettled")."""
        if v["linear_overstated"]:
            return "pass" if v["sma_at_pa_op1db_dbm"][0] >= req else "fail"
        return "pass" if v["sma_dbm"] >= req else "fail"

    def label(v):
        if not v["linear_overstated"]:
            return ""
        return f"PA compressed: at least {v['sma_at_pa_op1db_dbm'][0]:.1f} dBm, exact level unsettled"
    judged = {c: dict(sma_dbm=v["sma_dbm"], margin_db=v["sma_dbm"] - req, status=verdict(v), linear_overstated=v["linear_overstated"],
                      **({"pa_past_p1db_db": v["pa_past_p1db_db"], "sma_at_pa_op1db_dbm": v["sma_at_pa_op1db_dbm"], "label": label(v),
                          "margin_at_pa_op1db_db": v["sma_at_pa_op1db_dbm"][0] - req} if v["linear_overstated"] else {}))
              for c, v in {**cases, **bcases}.items()}
    three = three_cases(judged)
    needs = {f"{lim:g}": filter_needs(harm, lim) for lim in sorted({*TD.LIMITS_DBC, limit_h})}
    anchor = dict(source="the PA's S-parameter file (qorvo-qpa9501-sparams, 30.94 dB at 5.8 GHz; bias not stated), not the table", typ_sma_dbm=var["pa_s2p_gain"]["sma_dbm"],
                  minus_table_db=var["pa_s2p_gain"]["sma_dbm"] - cases["typ"]["sma_dbm"],
                  limiting_case="every stage lossless and the PA at its small-signal minimum would give the PA's own bound; no measured TX power exists (the survey has none)")
    return dict(
        inputs=dict(requirement_dbm=req, requirement_source="analysis/targets/limits.yaml tx_power_min_dbm (REQ-04, the user, 2026-12-08)", ambient_cold_c=temps["cold"],
                    ambient_hot_c=temps["hot"], pa_local_clamped_c=cases["temp_low"]["t_c"], pa_curve_range_c=[TD.PA_T_DATA_MIN_C, TD.PA_T_DATA_MAX_C],
                    filter_loss_db=floss, harmonic_limit_dbc=limit_h, pa_edge_gain_ceiling_db=pa_edge,
                    split_tx_db=dict(typ=split[0], low=split[1], high=split[2]), z1_through_loss_db=z1,
                    cases="typ: stage-table typicals at 25 C; min_25 / max_25: every stage at its datasheet minimum / maximum at 25 C; tol_low: minima at the hot ambient, "
                          "the PA gain and VCO power moved by the sheets' curves; temp_low: the same at the local temperature clamped at 85 C (the end of the curves); "
                          "tol_high: maxima at the cold ambient; bound_*: the same five with the splitter bound of R5 on top (TX arm at its lowest gain "
                          "for the minima, its highest for the maxima); three_cases: typical, the worst without and with the local temperature, "
                          "every extreme at once",
                    temperature_basis=f"{TD.PA_GAIN_T_SRC}; {TD.VCO_P_T_SRC}; linear between the -40, 25 and 85 C readings; the 70 C and 0 C ambients are interpolated",
                    figures_at_25c_only="pad, DC block, coupler and splitter: their sheets give no temperature curve (the stage table's figures apply at every temperature)"),
        cases=cases, bound_cases=bcases, judged=judged, three_cases=three, uncertainty=unc, variants=var, anchor=anchor, harmonics=harm, filter=dict(needs=needs, loss_budget_db=judged["typ"]["margin_db"],
        loss_note="each dB of passband loss is a dB off the TX power; the typical margin to the requirement is the loss budget at 25 C and the worst cases have none",
        location="between Z1 pad 2 and U15 pad 1 (net Net-(U15-Pad1) holds only those two pins): the coupled port, and so the LO drive, is ahead of it and does not change",
        order_basis=f"ideal Chebyshev, {TD.FILTER_RIPPLE_DB} dB ripple, cutoff {TD.FILTER_EDGE_MARGIN} x 5.9 GHz; lumped parts at 6 GHz and above are limited by their self-resonance, so a "
                    "distributed (printed) filter or a ceramic part is the practical form: a user choice",
        sibling=dict(dbm_per_mhz=TD.TQP_HARMONIC_DBM_MHZ, source=TD.TQP_HARMONIC_SRC)),
        pin9=pin9(nl), requirement_status=three["worst_local"]["status"])


# ---- output -------------------------------------------------------------------------------------------------------------------------------
def _round(o, n=4):
    if isinstance(o, dict):
        return {k: _round(v, n) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_round(v, n) for v in o]
    if isinstance(o, float):
        return round(o, n) if math.isfinite(o) else str(o)
    return o


CSV_COLUMNS = ["case", "t_c", "vco_dbm", "split_db", "pad_db", "dcblock_db", "pa_gain_db", "coupler_db", "pa_in_dbm", "pa_out_dbm", "sma_dbm",
               "margin_to_requirement_db", "pa_margin_p1db_out_db", "pa_past_p1db_db", "linear_overstated", "status"]


def csv_text(d: dict) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=CSV_COLUMNS, lineterminator="\n")
    w.writeheader()
    for c, v in {**d["cases"], **d["bound_cases"]}.items():
        row = dict(v, case=c, margin_to_requirement_db=d["judged"][c]["margin_db"], status=d["judged"][c]["status"])
        w.writerow({k: (round(row[k], 2) if isinstance(row[k], float) else row[k]) for k in CSV_COLUMNS})
    return buf.getvalue()


def build_files(d: dict) -> dict:
    return {JSON_OUT: whatif.dumps(_round(d)), CSV_OUT: csv_text(_round(d))}


def headlines(snap: dict) -> list:
    """(label, value, unit). Powers to 0.1 dB with the typical figure's uncertainty beside it; margins and harmonic levels to 0.5 dB or 1 dB
    (the uncertainty of the readings behind them)."""
    r1 = lambda x: round(x, 1) + 0.0   # noqa: E731
    r5 = lambda x: round(x * 2) / 2 + 0.0   # noqa: E731
    r0 = lambda x: round(x) + 0.0   # noqa: E731
    rows = [("TX power requirement", snap["inputs"]["requirement_dbm"], "dBm")]
    for c in CASES:
        rows.append((f"TX power at the SMA, {c}", r1(snap["cases"][c]["sma_dbm"]), "dBm"))
    rows.append(("TX power at the SMA, typical, uncertainty of the typical figure", round(snap["uncertainty"]["rss_db"], 1), "dB"))
    for c in CASES:
        rows.append((f"margin to the requirement, {c}", r5(snap["judged"][c]["margin_db"]), "dB"))
    for c in snap["bound_cases"]:
        b = snap["bound_cases"][c]
        rows.append((f"TX power at the SMA, {c.replace('_', ' ')} (splitter bound on top{', linear: PA past its 1 dB point' if b['linear_overstated'] else ''})",
                     r1(b["sma_dbm"]), "dBm"))
        if b["linear_overstated"]:
            rows.append((f"  {c.replace('_', ' ')}: PA past its 1 dB input point; TX with the PA at its 1 dB output point (min / typ)",
                         f"{r1(b['pa_past_p1db_db'])}; {r1(b['sma_at_pa_op1db_dbm'][0])} / {r1(b['sma_at_pa_op1db_dbm'][1])}", "dB; dBm"))
    for k, v in snap["three_cases"].items():
        rows.append((f"margin to the requirement, {k.replace('_', ' ')} ({v['case'].replace('_', ' ')})", r5(v["margin_db"]), "dB"))
    rows.append(("worst case with the local temperature judged", snap["requirement_status"], ""))
    rows.append(("PA gain change at the hot ambient, from the sheet's curve", r1(pa_gain_delta(snap["inputs"]["ambient_hot_c"])), "dB"))
    rows.append(("PA gain change at 85 C, from the sheet's curve", r1(pa_gain_delta(snap["inputs"]["pa_local_clamped_c"])), "dB"))
    for k, v in snap["variants"].items():
        rows.append((f"TX power typical, variant {k.replace('_', ' ')}", r1(v["sma_dbm"]), "dBm"))
    rows.append(("PA output margin to its minimum 1 dB point, max_25", r1(snap["cases"]["max_25"]["pa_margin_p1db_out_db"]), "dB"))
    for k, h in snap["harmonics"].items():
        rows.append((f"VCO {h['order']}nd/rd harmonic at the VCO output (published)".replace("2nd/rd", "2nd").replace("3nd/rd", "3rd"), h["vco_harmonic_dbc"], "dBc"))
        rows.append((f"{h['order']}x harmonic at the SMA, VCO-sourced ceiling", r1(h["ceiling_dbm"]), "dBm"))
        rows.append((f"{h['order']}x harmonic at the SMA, VCO-sourced ceiling, relative to the typical fundamental", r0(h["ceiling_dbc"]), "dBc"))
        rows.append((f"{h['order']}x harmonic, limiting case with no roll-off", r0(h["no_rolloff_dbc"]), "dBc"))
    lim = f"{snap['inputs']['harmonic_limit_dbc']:g}"
    for k, n in snap["filter"]["needs"][lim].items():
        rows.append((f"filter rejection at {k[1]}x for a {lim} dBc limit (VCO source only)", r0(n["rejection_db"]), "dB"))
    rows.append(("harmonic output of the PA itself", "unpublished", ""))
    p = snap["pin9"]
    rows.append(("pin 9 fed on the board", p["board"]["pin9_fed"], ""))
    rows.append(("pin 9 fed in the QPA9501 evaluation schematic", p["evaluation"]["QPA9501PCB401"]["pin9_fed"], ""))
    rows.append(("pin 9 fed in the TQP5525 evaluation schematic", p["evaluation"]["TQP5525PCK401"]["pin9_fed"], ""))
    return rows


def check(d: dict) -> None:
    c = d["cases"]
    assert c["min_25"]["sma_dbm"] <= c["typ"]["sma_dbm"] <= c["max_25"]["sma_dbm"]
    assert c["temp_low"]["sma_dbm"] <= c["tol_low"]["sma_dbm"] + 1e-9 <= c["min_25"]["sma_dbm"] + 1e-9
    assert c["tol_high"]["sma_dbm"] >= c["max_25"]["sma_dbm"] - 1e-9
    for k, v in {**c, **d["bound_cases"]}.items():
        assert abs(v["sma_dbm"] - (v["vco_dbm"] + v["split_db"] + v["pad_db"] + v["dcblock_db"] + v["pa_gain_db"] + v["coupler_db"])) < 1e-9, k
    b = d["bound_cases"]
    assert b["bound_temp_low"]["sma_dbm"] <= c["temp_low"]["sma_dbm"] and b["bound_tol_high"]["sma_dbm"] >= c["tol_high"]["sma_dbm"]
    assert d["three_cases"]["worst_local"]["margin_db"] <= d["three_cases"]["worst_ambient"]["margin_db"] + 1e-9
    for k, j in d["judged"].items():      # a linear level past the PA's 1 dB point passes only on its 1 dB-point floor, and says so
        assert not (j["linear_overstated"] and j["status"] == "pass" and not j.get("label", "").startswith("PA compressed")), k
    for h in d["harmonics"].values():
        assert abs(h["no_rolloff_dbc"] - h["vco_harmonic_dbc"]) < 1e-9, "the limiting case must return the VCO's own dBc"
    assert not d["pin9"]["board"]["pin9_fed"]


def show(d: dict) -> None:
    print("\nTX power at the SMA (dBm):")
    for c, v in d["cases"].items():
        j = d["judged"][c]
        print(f"  {c:9s} T {v['t_c']:5.1f} C  VCO {v['vco_dbm']:6.2f} split {v['split_db']:6.2f} pad {v['pad_db']:5.2f} dc {v['dcblock_db']:5.2f} PA {v['pa_gain_db']:5.2f} "
              f"coupler {v['coupler_db']:5.2f} -> PA in {v['pa_in_dbm']:6.2f}, out {v['pa_out_dbm']:6.2f}, SMA {v['sma_dbm']:6.2f}  margin {j['margin_db']:+.2f} ({j['status']})")
    print(f"  typical figure uncertainty {d['uncertainty']['rss_db']:.2f} dB from {d['uncertainty']['parts_db']}")
    print("\nharmonics at the SMA (VCO-sourced ceiling):")
    for h in d["harmonics"].values():
        print(f"  {h['order']}x ({h['freq_ghz'][0]:.1f}-{h['freq_ghz'][2]:.1f} GHz): VCO {h['vco_harmonic_dbm']:.1f} dBm, ceiling {h['ceiling_dbm']:.1f} dBm = {h['ceiling_dbc']:.1f} dBc; "
              f"limiting case {h['no_rolloff_dbc']:.1f} dBc; unpublished: {'; '.join(h['unpublished'])}")
    print("\nfilter rejection needed (dB) and ideal Chebyshev order, by limit (dBc):")
    for lim, n in d["filter"]["needs"].items():
        print("  " + lim + ": " + "; ".join(f"{k} {v['rejection_db']:.1f} dB (order {v['order']})" for k, v in n.items()))
    print("\npin 9: " + d["pin9"]["verdict"])


def main(argv=None) -> int:
    a = whatif.parser(__doc__, extra=(("harmonic_limit_dbc", "headline harmonic limit, dBc"), ("filter_loss_db", "passband loss of a filter after Z1, dB"),
                                     ("pa_edge_gain_db", "ceiling of the PA gain at the harmonics, dB"))).parse_args(argv)
    return whatif.run(a, name="tx", here=HERE, build=build, check=check, headlines=headlines, files=build_files, show=show)


if __name__ == "__main__":
    sys.exit(main())
