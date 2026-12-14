#!/usr/bin/env python3
"""ana-03 step 4 (finding R8): the receive path of the 2-RX board to the mixer output, gain and noise figure with both
sidebands of the front-end noise, the gain blocks on their 3.0 V rail, and the mixer with its outputs biased through 49.9 ohm.

What it computes, for the two receive chains (RX1 U11 U9 ... U29 RF2, RX2 U16 U13 ... U29 RF1) at 5.8 GHz:

  1. The front end from the antenna port to the mixer's RF pins: gain and noise figure, from the stage table (stages.csv) for
     the LNA, balun and DC blocks, and from the sheet's curves for the gain blocks U9 and U13 at their real supply (the 3.0 V
     rail behind a bead, against the 3.3 V of the sheet's tables) and temperature (`rxdata.py`).
  2. The mixer (U29) from the sheet's curves over temperature and VSET, the bias pin that R49 (2 k to 5VF) sets and the sheet
     does not give a voltage for: gain, noise figure and input 1 dB point as bounds, not as one number. The sheet gives them at
     LO 0 dBm; they hold for an LO within its -10 to +10 dBm range and are unspecified below it, where the analysis's worst-case
     LO lies (the handover's `lo_assumption` block states both).
  3. The noise figure to the mixer output with both sidebands. The ADL5802 is a real-IF mixer: the beat is the signal of one
     sideband and the noise of the other sideband folds onto it. The sheet's SSB noise figure counts a 290 K source in both
     sidebands, so a cascade F = F_fe + (F_ssb - 1) / G_fe takes the front end's noise at the image once, as if it were 290 K.
     The front end's noise at the image is F_fe times larger, so the cascade is F = 2 F_fe + (F_ssb - 2) / G_fe. Both are
     reported; the second is the receiver.
  4. The mixer outputs: the dc point with each leg pulled up through 49.9 ohm (R51 to R54) in parallel with the mixer's own 100 ohm
     load, against the 4.75 to 5.25 V the sheet asks for and the choke current it assumes; the power in the pull-ups; the
     Thevenin source the IF network sees (the pull-ups in parallel with the mixer's 255 ohm output resistance) and the
     open-circuit voltage per dBm at the antenna; the level at the mixer input at which the ADC clips against the mixer's
     compression point.

Three cases for every result (the audit rules): `typ` the sheets' typical figures; `tol` the worst over the sheets' minimum and
maximum, the supply tolerance and the requirements' ambient range (0 and 70 C: the parts with curves take them at those
temperatures); `temp` the same with the local temperature of the part on top, clamped at the part's rated maximum (85 C for
the mixer, and the gain blocks' data end at 85 C although their junction rating is 125 C). Each case has a `low` direction
(least gain, most noise: the sensitivity) and a `high` direction (most gain, least noise: the overload). A part with figures
at 25 C only (the LNA, the passives, the balun) has the same figures in all three cases, and the report says so.

Run (one evaluation, alone; prints its table):

    ./run --native uv run python analysis/33_rf_chain/rx_path.py [--show] [--check] [--verbose] [--set NAME=VALUE ...]

NAME is a refdes of the netlist (R51..R54 the pull-ups, R49 the VSET resistor), `ambient` or `ambient_cold` (limits.yaml),
`vset` (the mixer's VSET in volts: one value instead of the sheet's span of 2 to 5 V), `leg_ma` (the dc current of one mixer
output leg, default the sheet's 45 mA), `r_out` (the mixer's differential output resistance, ohm), `f_beat_khz` (the beat
frequency the ADC clip level is read at). The run prints what changed against the committed `rx_path.json`; `--check` compares
and never writes. Without --show or --check it writes `rx_path.json` and `rx_path.csv` (the handover to ana-04 and ana-06 is the
`handover` block of the json).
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

whatif.early(__doc__)
import limits  # noqa: E402

DATA = whatif.data_dir(HERE)                 # HERE, or the scratch folder of a `--set` run (tools/whatif.py)
JSON_OUT = DATA / "rx_path.json"
CSV_OUT = DATA / "rx_path.csv"
RAIL_CSV = ROOT / "analysis" / "31_power" / "rail_voltage.csv"
TEMP_AUDIT_CSV = ROOT / "analysis" / "31_power" / "temperature_audit.csv"
K_B = 1.380649e-23
T0 = 290.0
CASES = ("typ", "tol_low", "tol_high", "temp_low", "temp_high")
PATHS = {"rx_p1": dict(pref="p1", lna="U11", gain="U9", dc="C46 C42 C111/C112", sma="P1", mixer_ch="RF2 / OP2 (IF2)", adc="adc_a"),
         "rx_p2": dict(pref="p2", lna="U16", gain="U13", dc="C55 C52 C113/C114", sma="P2", mixer_ch="RF1 / OP1 (IF1)", adc="adc_b")}


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


RX = _load("rfchain_rxdata", HERE / "rxdata.py")
LP = _load("rfchain_level_plan_rx", HERE / "level_plan.py")
NET = _load("ana01_netlist_rx", ROOT / "analysis" / "31_power" / "netlist.py")


def db(x):
    return 10 * math.log10(x)


def undb(x):
    return 10 ** (x / 10)


def par(a, b):
    return a * b / (a + b)


# ---- the board, read from the netlist ---------------------------------------------------------------------------------
# What the model was written for; the build stops when the schematic differs (tests/test_rf_chain.py checks the same list).
EXPECTED_NETS = {
    ("R51", "2"): "/mixer/5VF", ("R52", "1"): "/mixer/5VF", ("R53", "2"): "/mixer/5VF", ("R54", "1"): "/mixer/5VF",
    ("R51", "1"): "/mixer/IF1+", ("R52", "2"): "/mixer/IF1-", ("R53", "1"): "/mixer/IF2-", ("R54", "2"): "/mixer/IF2+",
    ("U29", "3"): "/mixer/IF1+", ("U29", "4"): "/mixer/IF1-", ("U29", "16"): "/mixer/IF2+", ("U29", "15"): "/mixer/IF2-",
    ("U29", "6"): "/mixer/5VF", ("U29", "13"): "/mixer/5VF", ("U29", "24"): "/mixer/5VF",
    ("R49", "1"): "/mixer/5VF", ("R49", "2"): "Net-(U29-VSET)", ("U29", "12"): "Net-(U29-VSET)", ("R50", "1"): "Net-(U29-VSET)",
    ("FB13", "1"): "/5V", ("FB13", "2"): "/mixer/5VF",
    ("FB5", "1"): "/3V0", ("FB5", "2"): "Net-(U9-VCC)", ("FB7", "1"): "/3V0", ("FB7", "2"): "Net-(U13-VCC)",
    ("U9", "1"): "Net-(U9-VCC)", ("U13", "1"): "Net-(U13-VCC)",
}
EXPECTED_VALUES = {"R51": "49.9", "R52": "49.9", "R53": "49.9", "R54": "49.9", "R49": "2k", "R50": "DNP"}
EXPECTED_MPN = {"U29": "ADL5802ACPZ-R7", "U9": "TRF37A73IDSGR", "U13": "TRF37A73IDSGR", "R51": "0402WGF499JTCE"}


def check_netlist(nl) -> None:
    errs = []
    for (ref, pin), net in EXPECTED_NETS.items():
        got = nl.byref.get(ref, {}).get(pin)
        if got != net:
            errs.append(f"{ref} pin {pin}: net {got!r}, the model was written for {net!r}")
    for ref, val in EXPECTED_VALUES.items():
        if ref not in nl.comps or nl.comps[ref]["value"] != val:
            errs.append(f"{ref}: value {nl.comps.get(ref, {}).get('value')!r}, the model was written for {val!r}")
    for ref, mpn in EXPECTED_MPN.items():
        if nl.comps.get(ref, {}).get("mpn") != mpn:
            errs.append(f"{ref}: MPN {nl.comps.get(ref, {}).get('mpn')!r}, the model was written for {mpn!r}")
    if errs:
        raise SystemExit("rx_path: the schematic differs from what this model was written for:\n  " + "\n  ".join(errs))


def rail_rows() -> dict:
    """The pin voltage of the mixer (5VF) and of each gain block (VCC behind its bead) from ana-01's rail table."""
    out = {}
    for r in csv.DictReader(RAIL_CSV.open()):
        out[r["part"]] = r
    return out


def pin_voltages(row: dict) -> dict:
    """Typical, lowest and highest voltage at the part's supply pin: the rail less the bead's drop at the largest load (ana-01,
    rail_voltage.csv: the worst case at the local temperature of the worst board)."""
    drop = float(row["bead_drop_mv"]) / 1000.0
    return dict(typ=float(row["typ_v"]) - drop, min=float(row["min_local_worst_v"]) - drop, max=float(row["max_local_worst_v"]),
                rec_min=float(row["rec_min_v"]), rec_max=float(row["rec_max_v"]), abs_max=float(row["abs_max_v"]),
                rail_typ=float(row["typ_v"]), bead_drop_mv=float(row["bead_drop_mv"]))


# ---- temperatures -----------------------------------------------------------------------------------------------------
def temperatures(rows: dict) -> dict:
    """Cold and hot ambient of the requirements; the hot temperature of each part clamped at its rated maximum (stage table
    column t_corner_max_c), and for the gain blocks at the end of the sheet's curves."""
    lims = limits.load()
    cold, hot = limits.value(lims, "ambient_cold_c"), limits.value(lims, "ambient_hot_c")
    mixer_hot = float(rows["mixer"]["t_corner_max_c"] or rows["mixer"]["t_rated_max_c"])
    trf_row = rows["p1_gain"]
    trf_hot = min(float(trf_row["t_corner_max_c"] or trf_row["t_rated_max_c"]), RX.TRF_T_MAX_DATA_C)
    return dict(cold=cold, hot=hot, mixer_hot_clamped=mixer_hot, trf_hot_clamped=trf_hot,
                mixer_local_max=float(rows["mixer"]["t_local_max_c"]), trf_local_max=float(trf_row["t_local_max_c"]),
                mixer_rated_max=float(rows["mixer"]["t_rated_max_c"]), trf_rated_max=float(trf_row["t_rated_max_c"]))


# ---- the front end ----------------------------------------------------------------------------------------------------
def fnum(x):
    return None if x in ("", None) else float(x)


def stage_figs(row: dict, direction: str) -> tuple[float, float]:
    """(gain dB, noise figure dB) of a table stage: the typical figures, or the minimum gain with the maximum noise figure
    (`low`) or the maximum gain with the minimum noise figure (`high`); a bound the table does not give is the typical."""
    g, nf = fnum(row["gain_db"]), fnum(row["nf_db"])
    if direction == "low":
        g = fnum(row["gain_min_db"]) if fnum(row["gain_min_db"]) is not None else g
        nf = fnum(row["nf_max_db"]) if fnum(row["nf_max_db"]) is not None else nf
    elif direction == "high":
        g = fnum(row["gain_max_db"]) if fnum(row["gain_max_db"]) is not None else g
        nf = fnum(row["nf_min_db"]) if fnum(row["nf_min_db"]) is not None else nf
    return g or 0.0, nf or 0.0


def case_parts(case: str) -> tuple[str, str]:
    """(`typ`|`tol`|`temp`, `low`|`high`|`typ`) of a case name."""
    if case == "typ":
        return "typ", "typ"
    kind, direction = case.split("_")
    return kind, direction


def front_end(rows: dict, pref: str, case: str, temps: dict, pins: dict, vset) -> list[dict]:
    """The stages from the antenna port to the mixer's RF pins in one case. The gain block takes the temperature and the supply
    of the case; the balun, the DC blocks and the LNA the table's bounds (figures at 25 C or over the unit spread)."""
    kind, direction = case_parts(case)
    out = []
    for key in ("lna", "dc1", "gain", "dc2", "balun", "dc3"):
        row = rows[f"{pref}_{key}"]
        if key == "gain" and kind != "typ":
            t = temps["hot"] if kind == "tol" else temps["trf_hot_clamped"]
            t_use = temps["cold"] if direction == "high" else t
            t_use = min(t_use, RX.TRF_T_MAX_DATA_C)
            if direction == "low":
                vcc = pins["min"]
                f = RX.trf_at(vcc, t_use, fnum(row["gain_db"]), fnum(row["nf_db"]), fnum(row["op1db_dbm"]))
                f["nf_db"] = max(f["nf_db"], RX.trf_at(3.3, t_use, fnum(row["gain_db"]), fnum(row["nf_db"]), fnum(row["op1db_dbm"]))["nf_db"])
            else:
                vcc = pins["max"]
                f = RX.trf_at(vcc, t_use, fnum(row["gain_db"]), fnum(row["nf_db"]), fnum(row["op1db_dbm"]))
            g, nf = f["gain_db"], f["nf_db"]
            out.append(dict(stage=f"{pref}_{key}", refdes=row["refdes"], gain_db=g, nf_db=nf, op1db_dbm=f["op1db_dbm"],
                            t_c=t_use, vcc=vcc, basis="sheet curves at the case's supply and temperature"))
            continue
        g, nf = stage_figs(row, "typ" if case == "typ" else direction)
        out.append(dict(stage=f"{pref}_{key}", refdes=row["refdes"], gain_db=g, nf_db=nf,
                        op1db_dbm=fnum(row["op1db_dbm"]), basis=row["values_at"] or "stage table"))
    return out


def friis(stages: list[dict]) -> tuple[float, float]:
    """(F, G) linear of a list of stages with gain_db and nf_db."""
    f, g = 1.0, 1.0
    for s in stages:
        f += (undb(s["nf_db"]) - 1) / g
        g *= undb(s["gain_db"])
    return f, g


# ---- the mixer --------------------------------------------------------------------------------------------------------
def mixer_case(rows: dict, case: str, temps: dict, vset) -> dict:
    """Conversion gain (through the test circuit and as the core), noise figure (SSB, through the RF balun and as the core) and
    input 1 dB point of the mixer in one case. `typ` is the sheet's Table 1; the bounds are the extremes of the sheet's figures
    over the radar band, the VSET span (or one VSET) and the case's temperatures (`rxdata.adl_bounds`)."""
    addback = LP.mixer_addback_db()
    kind, direction = case_parts(case)
    if kind == "typ":
        g, nf = RX.ADL_TABLE["gain_incl_db"], RX.ADL_TABLE["nf_ssb_db"]
        p_lo = p_hi = p_pub = RX.ADL_TABLE["ip1db_dbm"]
        basis = "Table 1 at 5500 MHz, VSET 4.8 V, 25 C"
    else:
        t_hot = temps["hot"] if kind == "tol" else temps["mixer_hot_clamped"]
        b = RX.adl_bounds(temps["cold"], t_hot, vset)
        if direction == "low":
            g, nf = b["gain_incl_min_db"], b["nf_max_db"]
        else:
            g, nf = b["gain_incl_max_db"], b["nf_min_db"]
        # the compression bounds are the extremes of the figures whatever the direction (the lowest point is at the lowest VSET,
        # the lowest noise figure too, the highest gain in between: the corners of a case are independent extremes of the sheet)
        p_lo, p_hi = b["ip1db_min_dbm"], b["ip1db_max_dbm"]
        p_pub = RX.adl_bounds(temps["cold"], t_hot, RX.P60_VSET)["ip1db_min_dbm"]      # published: Fig. 60 at VSET 5 V only
        basis = (f"Fig. 54, 55, 57, 60, 61 over 5.6 to 5.9 GHz, {temps['cold']:g} to {t_hot:g} C, VSET "
                 + (f"{vset:g} V" if vset is not None else f"{RX.ADL_VSET_SPAN_V[0]:g} to {RX.ADL_VSET_SPAN_V[1]:g} V"))
    return dict(gain_incl_db=g, gain_core_db=g + addback, nf_ssb_db=nf, nf_core_db=nf - addback, ip1db_min_dbm=p_lo, ip1db_max_dbm=p_hi,
                ip1db_published_min_dbm=p_pub, basis=basis)


# ---- noise figure with both sidebands ----------------------------------------------------------------------------------
def nf_both_sidebands(f_fe: float, g_fe: float, f_ssb_core: float) -> float:
    """F of the receiver at the mixer output with the front end's noise at both sidebands (linear). The sheet's SSB figure of
    the mixer counts a 290 K source in both sidebands: F_ssb = 2 + N_m / (G_m k T0 B), so the mixer's own noise is F_ssb - 2 and
    the front end's noise (F_fe G_fe k T0 B at each sideband, G_m times each) appears twice: F = 2 F_fe + (F_ssb - 2) / G_fe."""
    return 2 * f_fe + (f_ssb_core - 2) / g_fe


def nf_single_count(f_fe: float, g_fe: float, f_ssb_core: float) -> float:
    """The cascade formula as level_plan.py has it (Friis with the SSB figure of the mixer): the front end's noise once."""
    return f_fe + (f_ssb_core - 1) / g_fe


# ---- the mixer outputs ------------------------------------------------------------------------------------------------
def thevenin(r_pull: float, r_out_diff: float) -> dict:
    """Source the IF network sees at the mixer pins: the differential output current source with the mixer's own output
    resistance `r_out_diff` (which contains its internal 2 x 100 ohm load to the supply) and the board's pull-ups 2 R in parallel.
    The datasheet's voltage gain is into a 200 ohm load in parallel with that output resistance (p4 footnote 4), so the
    open-circuit voltage behind R_th is the 200 ohm figure times R_th / (R_out || 200)."""
    r_pu = 2 * r_pull
    r_th = par(r_out_diff, r_pu)
    rho = r_th / par(r_out_diff, RX.ADL_TABLE["z_load_ohm"])
    rho_old = r_pu / RX.ADL_TABLE["z_load_ohm"]            # level_plan.emf_diff_rms: 2 R_pull / 200 (no mixer output resistance)
    return dict(r_th_diff_ohm=r_th, r_th_leg_ohm=r_th / 2, rho=rho, rho_db=20 * math.log10(rho), rho_old=rho_old,
                rho_old_db=20 * math.log10(rho_old), step_db=20 * math.log10(rho / rho_old))


def dc_point(v_5vf: float, i_leg_a: float, r_pull: float, r_int: float | None) -> dict:
    """Collector voltage of one output leg and the pull-up's share of the current: the leg current I flows through the
    pull-up R alone (`r_int` None: the mixer's own 100 ohm not counted) or through R in parallel with the internal 100 ohm to the
    same 5VF net, which carries I r_int / (r_int + R) of it through the pull-up."""
    if r_int is None:
        r_dc, i_ext = r_pull, i_leg_a
    else:
        r_dc, i_ext = par(r_pull, r_int), i_leg_a * r_int / (r_int + r_pull)
    return dict(v_out=v_5vf - i_leg_a * r_dc, drop_v=i_leg_a * r_dc, i_pullup_a=i_ext, p_pullup_w=i_ext ** 2 * r_pull, r_dc_ohm=r_dc)


def pullup_rating_w() -> float:
    """Power rating of R51 to R54 at 70 C from ana-01's temperature audit (0402 'WG', 62.5 mW)."""
    for r in csv.DictReader(TEMP_AUDIT_CSV.open()):
        if "R51" in r["line_refs"].split(";"):
            return float(r["p_rated_70c_w"])
    raise SystemExit("rx_path: R51 is not a line of analysis/31_power/temperature_audit.csv")


def vset_pin_model(r49: float, v_s: float, v_open: float) -> float:
    """VSET if the pin is the sheet's 675 ohm in series with an internal source that holds the open pin at `v_open`, and R49
    pulls it to the supply `v_s`: v = v_open + 675 (v_s - v) / R49. The sheet gives neither the open-pin voltage nor the source."""
    k = RX.ADL_VSET_PIN_OHM / r49
    return (v_open + k * v_s) / (1 + k)


# ---- ADC clip against the mixer's compression --------------------------------------------------------------------------
def adc_clip_level_dbm(g_core_db: float, rho: float, r_pull_leg: float, f_beat_hz: float, fs_vpp: float) -> float:
    """Level at the mixer's RF input (dBm) at which the differential peak at the ADC input reaches half the full scale: the
    IF power the datasheet circuit would deliver into 200 ohm, the open-circuit voltage behind the Thevenin source (`rho` times the
    200 ohm voltage) and level_plan's IF network (pull-up leg resistance `r_pull_leg`, filter, amplifier) to the ADC."""
    v = dict(LP.IF_VALUES, r_pull=r_pull_leg)
    h = abs(LP.if_response(f_beat_hz, v))
    v_pk = fs_vpp / 2
    emf_rms = v_pk / math.sqrt(2) / h
    v_test = emf_rms / rho
    p_if_dbm = db(v_test ** 2 / LP.R_TEST_OHM * 1e3)
    return p_if_dbm - g_core_db


# ---- the whole evaluation ---------------------------------------------------------------------------------------------
def build() -> dict:
    nl = NET.read()
    check_netlist(nl)
    rows = LP.load_rows("2rx")
    temps = temperatures(rows)
    rails = rail_rows()
    pin_m, pin_g = pin_voltages(rails["U29"]), pin_voltages(rails["U9"])
    pin_g13 = pin_voltages(rails["U13"])
    vset_s = whatif.get("vset")
    vset = None if vset_s is None else float(vset_s)
    leg_ma = whatif.number("leg_ma", RX.ADL_LEG_DC_MA)
    r_out = whatif.number("r_out", RX.ADL_R_OUT_DIFF_OHM)
    f_beat = whatif.number("f_beat_khz", LP.ASSUMED["f_ref_hz"][0] / 1e3) * 1e3
    pulls = [nl.r(r) for r in ("R51", "R52", "R53", "R54")]
    if len(set(pulls)) != 1:
        raise SystemExit(f"rx_path: R51 to R54 differ ({pulls}); the IF legs are taken as equal")
    r_pull = pulls[0]
    r49 = nl.r("R49")
    addback = LP.mixer_addback_db()
    th = thevenin(r_pull, r_out)

    mixers = {c: mixer_case(rows, c, temps, vset) for c in CASES}
    paths = {}
    for path, meta in PATHS.items():
        pref = meta["pref"]
        res = {}
        for case in CASES:
            fe = front_end(rows, pref, case, temps, pin_g if pref == "p1" else pin_g13, vset)
            f_fe, g_fe = friis(fe)
            m = mixers[case]
            f_core = undb(m["nf_core_db"])
            f_both = nf_both_sidebands(f_fe, g_fe, f_core)
            f_one = nf_single_count(f_fe, g_fe, f_core)
            g_pre_db = db(g_fe)
            p_if_per_mw = undb(g_pre_db + m["gain_core_db"]) * 1e-3          # W into the 200 ohm reference for 1 mW at the antenna
            emf_dbv = db(p_if_per_mw * LP.R_TEST_OHM) + th["rho_db"]            # open-circuit differential rms, dBV for 0 dBm at the antenna
            kt_f = K_B * T0 * f_both
            v_n2 = kt_f * undb(g_pre_db + m["gain_core_db"]) * LP.R_TEST_OHM * th["rho"] ** 2   # V^2/Hz, open circuit, differential
            res[case] = dict(
                stages=[{k: (round(v, 4) if isinstance(v, float) else v) for k, v in s.items()} for s in fe],
                g_pre_db=g_pre_db, nf_fe_db=db(f_fe), nf_fe_to_mixer_pins_db=db(f_fe),
                g_core_db=m["gain_core_db"], nf_core_ssb_db=m["nf_core_db"], ip1db_mixer_min_dbm=m["ip1db_min_dbm"],
                ip1db_mixer_max_dbm=m["ip1db_max_dbm"], ip1db_mixer_published_min_dbm=m["ip1db_published_min_dbm"],
                nf_single_count_db=db(f_one), nf_both_sidebands_db=db(f_both), both_minus_single_db=db(f_both) - db(f_one),
                gain_to_mixer_output_db=g_pre_db + m["gain_core_db"],
                emf_dbv_per_dbm_in=emf_dbv, v_noise_oc_nv_rthz=math.sqrt(v_n2) * 1e9,
                mixer_basis=m["basis"])
        paths[path] = res

    # the gain blocks on their rail: the sheet's curves, at the pin's lowest and highest voltage
    g_row = rows["p1_gain"]
    typ = (fnum(g_row["gain_db"]), fnum(g_row["nf_db"]), fnum(g_row["op1db_dbm"]))
    gb = {}
    for ref, pn in (("U9", pin_g), ("U13", pin_g13)):
        at33 = RX.trf_at(3.3, 25, *typ)
        at_pin = {k: RX.trf_at(pn[k], 25, *typ) for k in ("min", "typ", "max")}
        gb[ref] = dict(
            pin_v=dict(typ=pn["typ"], min=pn["min"], max=pn["max"]), rail_v=pn["rail_typ"], rec_min_v=pn["rec_min"], rec_max_v=pn["rec_max"],
            abs_max_v=pn["abs_max"], margin_low_mv=(pn["min"] - pn["rec_min"]) * 1000, bead_drop_mv=pn["bead_drop_mv"],
            at_3v3_25c=at33, at_pin_25c=at_pin,
            delta_at_min_pin=dict(gain_db=at_pin["min"]["gain_db"] - at33["gain_db"], nf_db=at_pin["min"]["nf_db"] - at33["nf_db"],
                                  op1db_db=at_pin["min"]["op1db_dbm"] - at33["op1db_dbm"], icc_ma=at_pin["min"]["icc_ma"] - at33["icc_ma"]),
            below_sheet_range=pn["min"] < pn["rec_min"], extrapolated_below_v=RX.TRF_SUPPLY_V[0],
            curves_at_5p8ghz=dict(vcc=sorted(RX.TRF_D_GAIN_DB), d_gain_db=[RX.TRF_D_GAIN_DB[v] for v in sorted(RX.TRF_D_GAIN_DB)],
                                  d_nf_db=[RX.TRF_D_NF_DB[v] for v in sorted(RX.TRF_D_NF_DB)],
                                  d_op1db_db=[RX.TRF_D_OP1DB_DBM[v] for v in sorted(RX.TRF_D_OP1DB_DBM)],
                                  icc_ma=[RX.TRF_ICC_MA[v] for v in sorted(RX.TRF_ICC_MA)]))

    # the mixer supply pin and the output bias
    i_leg = leg_ma / 1000.0
    rating = pullup_rating_w()
    dc = dict(
        pin_5vf_v=dict(typ=pin_m["typ"], min=pin_m["min"], max=pin_m["max"]), bias_range_v=list(RX.ADL_BIAS_V),
        r_pull_ohm=r_pull, r_int_leg_ohm=RX.ADL_R_INT_LEG_OHM, leg_current_ma=leg_ma, leg_current_source="adi-adl5802-datasheet p26 IF Port: chokes must carry at least 45 mA",
        rating_70c_w=rating, i_for_rating_a=math.sqrt(rating / r_pull),
        cases={},
        vset_pin_model=dict(r49_ohm=r49, v_s=pin_m["typ"], v_open_assumed_v=2.0, vset_v=vset_pin_model(r49, pin_m["typ"], 2.0),
                            note="indicative only: the sheet gives neither the open-pin voltage nor the internal source (p24), so VSET is bounded by the plotted span 2 to 5 V, not by this"))
    for name, v5 in (("typ", pin_m["typ"]), ("min", pin_m["min"]), ("max", pin_m["max"])):
        for share, r_int in (("shared", RX.ADL_R_INT_LEG_OHM), ("alone", None)):
            p = dc_point(v5, i_leg, r_pull, r_int)
            p.update(v_5vf=v5, below_bias_min_v=RX.ADL_BIAS_V[0] - p["v_out"], over_rating=p["p_pullup_w"] > rating,
                     i_leg_for_bias_min_a=max(0.0, (v5 - RX.ADL_BIAS_V[0]) / p["r_dc_ohm"]) if p["r_dc_ohm"] else 0.0)
            dc["cases"][f"{name}_{share}"] = p
    # the ADC clip level against the mixer's compression, with the level model's IF scaling and with the Thevenin source
    adc = rows["adc_a"]
    fs = fnum(adc["fs_vpp"])
    g_typ = mixers["typ"]["gain_core_db"]
    clip_old = adc_clip_level_dbm(g_typ, th["rho_old"], r_pull, f_beat, fs)
    clip_new = adc_clip_level_dbm(g_typ, th["rho"], th["r_th_leg_ohm"], f_beat, fs)
    clip_hi_gain = adc_clip_level_dbm(mixers["tol_high"]["gain_core_db"], th["rho"], th["r_th_leg_ohm"], f_beat, fs)
    clip = dict(
        f_beat_hz=f_beat, fs_vpp=fs, adc_note="full scale of the stage table's ADC row (the AD9238 stand-in; the LTC2292 is ana-04's)",
        level_model_clip_dbm=clip_old, thevenin_clip_dbm=clip_new, thevenin_high_gain_clip_dbm=clip_hi_gain,
        ip1db_typ_dbm=mixers["typ"]["ip1db_min_dbm"], ip1db_published_min_dbm=mixers["temp_low"]["ip1db_published_min_dbm"],
        ip1db_derived_min_dbm=mixers["temp_low"]["ip1db_min_dbm"],
        margin_level_model_db=mixers["typ"]["ip1db_min_dbm"] - clip_old, margin_thevenin_db=mixers["typ"]["ip1db_min_dbm"] - clip_new,
        margin_worst_published_db=mixers["temp_low"]["ip1db_published_min_dbm"] - clip_hi_gain,
        margin_worst_derived_db=mixers["temp_low"]["ip1db_min_dbm"] - clip_hi_gain)

    cross = dict(
        vcg_core_gain_db=RX.vcg_core_gain_db(), core_gain_typ_db=g_typ, core_gain_max_db=mixers["tol_high"]["gain_core_db"],
        note="the voltage conversion gain (p4 footnote 4) with every test-circuit loss removed gives the highest core gain the sheet supports")
    return dict(
        inputs=dict(ambient_cold_c=temps["cold"], ambient_hot_c=temps["hot"], t_hot_mixer_clamped_c=temps["mixer_hot_clamped"],
                    t_hot_gain_block_clamped_c=temps["trf_hot_clamped"], mixer_local_max_c=temps["mixer_local_max"],
                    gain_block_local_max_c=temps["trf_local_max"], mixer_rated_max_c=temps["mixer_rated_max"],
                    gain_block_rated_max_c=temps["trf_rated_max"], vset_v=vset, vset_span_v=list(RX.ADL_VSET_SPAN_V),
                    mixer_balun_addback_db=addback, r_out_diff_ohm=r_out, r_pull_ohm=r_pull, f_beat_hz=f_beat,
                    cases="typ: sheet typical; tol: min/max, supply, ambient range; temp: local temperature clamped at the rated maximum; "
                          "low: least gain, most noise; high: most gain, least noise",
                    figures_at_25c_only="LNA (U11, U16), DC blocks, balun: the same figures in all cases (stage table)"),
        paths=paths, gain_blocks=gb, mixer_bounds={c: mixers[c] for c in CASES}, thevenin=th, dc=dc, clip=clip, cross_check=cross,
        handover=handover(paths, mixers, th, temps))


def handover(paths: dict, mixers: dict, th: dict, temps: dict) -> dict:
    """The data ana-04 and ana-06 read: gain and noise figure to the mixer output, the noise at the mixer output, the Thevenin
    source, the mixer's compression point. The leakage level and delay of step 5 are the `handover` block of overload.json."""
    out = {}
    for path, res in paths.items():
        out[path] = {c: dict(g_pre_db=r["g_pre_db"], g_core_db=r["g_core_db"], gain_to_mixer_output_db=r["gain_to_mixer_output_db"],
                             nf_to_mixer_output_db=r["nf_both_sidebands_db"], nf_single_count_db=r["nf_single_count_db"],
                             v_noise_oc_nv_rthz=r["v_noise_oc_nv_rthz"], emf_dbv_per_dbm_in=r["emf_dbv_per_dbm_in"],
                             ip1db_mixer_min_dbm=r["ip1db_mixer_min_dbm"], ip1db_mixer_max_dbm=r["ip1db_mixer_max_dbm"],
                             ip1db_mixer_published_min_dbm=r["ip1db_mixer_published_min_dbm"]) for c, r in res.items()}
    out["source"] = dict(r_th_diff_ohm=th["r_th_diff_ohm"], rho=th["rho"],
                         note="differential Thevenin source at the mixer pins: EMF = open-circuit voltage, series resistance r_th_diff_ohm (the pull-ups in parallel "
                              "with the mixer's output resistance); the level model's IF scaling uses rho_old (2 R_pull / 200) and R_pull per leg")
    out["lo_assumption"] = lo_assumption()
    return out


def lo_assumption() -> dict:
    """The LO level the mixer's gain, noise figure and compression figures assume, the mixer's LO range, and the LO range this
    analysis finds (level_plan.json, written by level_plan.py before this model runs). The datasheet gives the conversion gain and
    noise figure at LO 0 dBm only; under the -10 dBm minimum they are unspecified, and no figure is invented for it."""
    path = HERE / "level_plan.json"
    if (DATA / "level_plan.json").exists():            # a what-if's own level plan, when its scratch copy has the three cases
        lo_s = json.loads((DATA / "level_plan.json").read_text()).get("boards", {}).get("2rx", {}).get("lo", {})
        if "three_cases" in lo_s and "on" in lo_s:
            path = DATA / "level_plan.json"
    lo = json.loads(path.read_text())["boards"]["2rx"]["lo"]
    on, lim, tc = lo["on"], lo["limits"], lo["three_cases"]
    no_bound = {k: v["p_mixer_pins_dbm"] for k, v in on.items() if not k.startswith("bound_")}
    worst_nb = min(no_bound, key=no_bound.get)
    return dict(
        lo_dbm_assumed=lim["typ_dbm"],                        # level_plan.LO_TYP_DBM: the LO of the Table 1 figures
        mixer_lo_range_dbm=[lim["min_dbm"], lim["max_dbm"]],
        analysis_lo_typ_dbm=on["typ"]["p_mixer_pins_dbm"],
        analysis_lo_worst_dbm=tc["worst_local"]["value_dbm"], analysis_lo_worst_corner=tc["worst_local"]["corner"],
        analysis_lo_worst_no_bound_dbm=no_bound[worst_nb], analysis_lo_worst_no_bound_corner=worst_nb,
        source=f"adi-adl5802-datasheet p3 Table 1 LO Interface (LO -10 to +10 dBm, typ 0 dBm) and p4 Table 1 (the 5500 MHz figures at LO 0 dBm); "
               f"the analysis's LO from {path.relative_to(ROOT)}",
        note="the receive gain, noise figure and mixer compression of this handover are the ADL5802's Table 1 figures at LO 0 dBm: they hold for an "
             "LO within the mixer's -10 to +10 dBm range and are unspecified at the analysis's worst-case LO, which is under the -10 dBm minimum even "
             "without the splitter bound (the LO Gap, finding R6); no figure outside the datasheet is used")


# ---- output ----------------------------------------------------------------------------------------------------------
def _round(o, n=4):
    if isinstance(o, dict):
        return {k: _round(v, n) for k, v in o.items()}
    if isinstance(o, list):
        return [_round(v, n) for v in o]
    if isinstance(o, float):
        return round(o, n)
    return o


CSV_COLUMNS = ["path", "case", "g_pre_db", "nf_fe_db", "g_core_db", "nf_core_ssb_db", "nf_single_count_db", "nf_both_sidebands_db",
               "gain_to_mixer_output_db", "emf_dbv_per_dbm_in", "v_noise_oc_nv_rthz", "ip1db_mixer_min_dbm", "ip1db_mixer_max_dbm",
               "ip1db_mixer_published_min_dbm"]


def csv_text(d: dict) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=CSV_COLUMNS, lineterminator="\n")
    w.writeheader()
    for path, res in d["paths"].items():
        for case, r in res.items():
            w.writerow({"path": path, "case": case, **{k: round(r[k], 3) for k in CSV_COLUMNS[2:]}})
    return buf.getvalue()


def headlines(snap: dict) -> list:
    """The numbers the table shows: (label, value, unit). Rounded to the uncertainty of the figures behind them (a graph
    read to 0.2 dB, an extrapolation, a bound of the sheet): 0.1 dB, 1 mV, 1 mW."""
    p1 = snap["paths"]["rx_p1"]
    r1 = lambda x: round(x, 1) + 0.0  # noqa: E731   (+ 0.0: no "-0.0")
    rows = []
    for c in CASES:
        r = p1[c]
        rows.append((f"RX1 front end gain to the mixer pins, {c}", r1(r["g_pre_db"]), "dB"))
    for c in CASES:
        r = p1[c]
        rows.append((f"RX1 noise figure to the mixer output, both sidebands, {c}", r1(r["nf_both_sidebands_db"]), "dB"))
    rows.append(("RX1 noise figure to the mixer output, front-end noise counted once (level model), typ", r1(p1["typ"]["nf_single_count_db"]), "dB"))
    rows.append(("RX1 both sidebands less once, typ", r1(p1["typ"]["both_minus_single_db"]), "dB"))
    for c in CASES:
        rows.append((f"mixer conversion gain, core, {c}", r1(p1[c]["g_core_db"]), "dB"))
    rows.append(("mixer voltage-gain cross-check, core (datasheet VCG less 10 log 4)", r1(snap["cross_check"]["vcg_core_gain_db"]), "dB"))
    rows.append(("mixer input 1 dB point, typ", r1(p1["typ"]["ip1db_mixer_min_dbm"]), "dBm"))
    rows.append(("mixer input 1 dB point, published low (VSET 5 V, hot)", r1(p1["temp_low"]["ip1db_mixer_published_min_dbm"]), "dBm"))
    rows.append(("mixer input 1 dB point, derived low (VSET 2 V, hot)", r1(p1["temp_low"]["ip1db_mixer_min_dbm"]), "dBm"))
    rows.append(("mixer input 1 dB point, high", r1(p1["temp_high"]["ip1db_mixer_max_dbm"]), "dBm"))
    rows.append(("mixer noise figure through the balun, lowest (VSET 2 V, cold)", r1(snap["mixer_bounds"]["temp_high"]["nf_ssb_db"]), "dB"))
    rows.append(("mixer noise figure through the balun, highest (VSET 5 V)", r1(snap["mixer_bounds"]["temp_low"]["nf_ssb_db"]), "dB"))
    rows.append(("open-circuit voltage per dBm at the antenna, typ", r1(p1["typ"]["emf_dbv_per_dbm_in"]), "dBV"))
    rows.append(("mixer output noise, open circuit, typ", r1(p1["typ"]["v_noise_oc_nv_rthz"]), "nV/rtHz"))
    th = snap["thevenin"]
    rows.append(("IF source resistance, differential", r1(th["r_th_diff_ohm"]), "ohm"))
    rows.append(("IF voltage against the level model's scaling", r1(th["step_db"]), "dB"))
    dc = snap["dc"]
    for k in ("typ_shared", "typ_alone", "min_alone"):
        c = dc["cases"][k]
        rows.append((f"mixer output dc, {k.replace('_', ', ')}, {dc['leg_current_ma']:g} mA per leg", round(c["v_out"], 2), "V"))
    rows.append(("pull-up power, leg current alone / shared", f"{dc['cases']['typ_alone']['p_pullup_w'] * 1e3:.0f} / {dc['cases']['typ_shared']['p_pullup_w'] * 1e3:.0f}", "mW"))
    rows.append(("pull-up rating at 70 C", round(dc["rating_70c_w"] * 1e3, 1), "mW"))
    rows.append(("pull-up current that reaches the rating", round(dc["i_for_rating_a"] * 1e3, 0), "mA"))
    cl = snap["clip"]
    rows.append(("ADC clip level at the mixer input, Thevenin source", r1(cl["thevenin_clip_dbm"]), "dBm"))
    rows.append(("ADC clip below the mixer 1 dB point, typ", r1(cl["margin_thevenin_db"]), "dB"))
    rows.append(("ADC clip below the mixer 1 dB point, level model scaling", r1(cl["margin_level_model_db"]), "dB"))
    rows.append(("ADC clip below the mixer 1 dB point, worst (published 1 dB point)", r1(cl["margin_worst_published_db"]), "dB"))
    rows.append(("ADC clip below the mixer 1 dB point, worst (derived 1 dB point)", r1(cl["margin_worst_derived_db"]), "dB"))
    for ref in ("U9", "U13"):
        g = snap["gain_blocks"][ref]
        rows.append((f"{ref} supply at the pin, lowest", round(g["pin_v"]["min"], 3), "V"))
        rows.append((f"{ref} gain change at the lowest pin voltage", round(g["delta_at_min_pin"]["gain_db"], 2), "dB"))
        rows.append((f"{ref} output 1 dB point change at the lowest pin voltage", round(g["delta_at_min_pin"]["op1db_db"], 1), "dB"))
    return rows


def check(d: dict) -> None:
    """The model's own checks (--check): ordering of the cases, the both-sideband formula against a direct noise count, the dc
    point against Ohm's law, and the figures against the cross-checks the sheets give."""
    for path, res in d["paths"].items():
        t = res["typ"]
        assert res["tol_low"]["nf_both_sidebands_db"] >= t["nf_both_sidebands_db"] >= res["tol_high"]["nf_both_sidebands_db"] - 1e-9, path
        assert res["temp_low"]["nf_both_sidebands_db"] >= res["tol_low"]["nf_both_sidebands_db"] - 1e-9, path
        assert res["tol_high"]["g_pre_db"] >= t["g_pre_db"] >= res["tol_low"]["g_pre_db"], path
        for c, r in res.items():
            assert r["nf_both_sidebands_db"] > r["nf_single_count_db"], (path, c)
            # the front end's noise appears twice at the mixer: F_both - F_single = F_fe - 1 / G_fe (linear)
            g_fe = undb(r["g_pre_db"])
            lhs = undb(r["nf_both_sidebands_db"]) - undb(r["nf_single_count_db"])
            assert abs(lhs - (undb(r["nf_fe_db"]) - 1 / g_fe)) < 1e-6 * max(1.0, abs(lhs)), (path, c)
    cr = d["cross_check"]
    assert cr["core_gain_max_db"] >= cr["core_gain_typ_db"], "the typical core gain must be below the highest the sheet supports"
    assert abs(cr["core_gain_max_db"] - cr["vcg_core_gain_db"]) < 1.0, \
        "the sheet's two figures for the highest core gain (Fig. 54/55 and the voltage conversion gain) differ by 1 dB or more"
    for k, c in d["dc"]["cases"].items():
        assert c["v_out"] < d["dc"]["pin_5vf_v"]["max"] + 1e-9, k
    th = d["thevenin"]
    assert th["r_th_diff_ohm"] < 2 * d["dc"]["r_pull_ohm"], "the Thevenin resistance must be below the pull-ups alone"


def show(d: dict) -> None:
    print("\nreceive path, per chain and case (dB; NF with both sidebands):")
    print(f"{'chain':7s} {'case':9s} {'G pre':>7s} {'NF fe':>7s} {'G core':>7s} {'NFcore':>7s} {'NF once':>8s} {'NF both':>8s} {'IP1dB min':>10s} {'max':>6s}")
    for path, res in d["paths"].items():
        for c, r in res.items():
            print(f"{path:7s} {c:9s} {r['g_pre_db']:7.2f} {r['nf_fe_db']:7.2f} {r['g_core_db']:7.2f} {r['nf_core_ssb_db']:7.2f} "
                  f"{r['nf_single_count_db']:8.2f} {r['nf_both_sidebands_db']:8.2f} {r['ip1db_mixer_min_dbm']:10.2f} {r['ip1db_mixer_max_dbm']:6.2f}")
    print("\ngain blocks on the 3.0 V rail (25 C): supply at the pin, change from the 3.3 V figures")
    for ref, g in d["gain_blocks"].items():
        dl = g["delta_at_min_pin"]
        print(f"  {ref}: pin {g['pin_v']['min']:.3f} to {g['pin_v']['max']:.3f} V (sheet {g['rec_min_v']:g} to {g['rec_max_v']:g} V); at the lowest pin "
              f"gain {dl['gain_db']:+.2f} dB, NF {dl['nf_db']:+.2f} dB, OP1dB {dl['op1db_db']:+.2f} dB, Icc {dl['icc_ma']:+.1f} mA (extrapolated below 3.0 V)")


def build_files(d: dict) -> dict:
    return {JSON_OUT: whatif.dumps(_round(d)), CSV_OUT: csv_text(_round(d))}


def main(argv=None) -> int:
    a = whatif.parser(__doc__, extra=(("vset", "the mixer's VSET in volts"), ("leg_ma", "mixer output leg current, mA"),
                                     ("r_out", "mixer output resistance, ohm"), ("f_beat_khz", "beat frequency of the ADC clip level, kHz"))
                      ).parse_args(argv)
    return whatif.run(a, name="rx_path", here=HERE, build=build, check=check, headlines=headlines, files=build_files, show=show)


if __name__ == "__main__":
    sys.exit(main())
