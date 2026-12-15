#!/usr/bin/env python3
"""rf-01 step 3: the RF level plan, re-runnable for any target set.

    ./run uv run python analysis/33_rf_chain/level_plan.py [--targets NAME] [--out DIR] [--print]

Reads the chain file (chain.yaml, 2-RX), stages.csv (step 2: every stage number
with its source) and a target set (analysis/targets/NAME.yaml via tools/targets.py), and writes

    levels.csv       one row per stage node: running power, gain, cumulative noise figure, margin to the
                     1 dB compression point and to the maximum input, for every scenario
    level_plan.json  the checks (each with an explicit pass / marginal / fail), the open decisions and the
                     headline numbers

to analysis/33_rf_chain/ for the default set, or to analysis/33_rf_chain/build/NAME/ (git-ignored) for
another set. Nothing here reads KiCad; every board fact comes from the chain files.

Conventions (the reviewer can check each against a hand calculation in tests/test_level_plan.py)
  - Levels are small-signal (linear) running power in dBm at 5.8 GHz. Upstream compression is not fed
    forward: once a margin is negative, every level after it is overstated and the row says so.
  - Margin to compression = input 1 dB point minus the input level, in dB. The input 1 dB point is
    OP1dB - gain + 1 (the output 1 dB point is 1 dB under the linear extension). Margin to the maximum
    input = absolute maximum (or rated or recommended maximum, as stages.csv says) minus the input level.
  - Status of a margin: fail below 0 dB, marginal below MARGIN_OK_DB (3 dB), pass otherwise. A check that
    has corners takes the worst corner and also reports the typical one.
  - Noise figure: Friis cascade; a matched passive at 290 K has NF = loss (stages.csv).
  - TX and LO corners (the datasheet spread, not a statistical claim): typ; low = VCO minimum power, PA
    minimum gain and P1dB; high = typical VCO, PA maximum gain, minimum P1dB; each at 25 C and at its temperature cases, and each
    again with the splitter bound (R5) on top (bound_*). Every check reports three cases (three_cases): typical, the worst without
    the local temperature, the worst with it; the worst takes the datasheet corner, the temperature and the splitter bound at once.
  - Mixer: the ADL5802 conversion gain and NF in the datasheet are measured through a balun (the same
    Johanson 5400BL15B050 as the 2-RX board's U26-U28) and a 4:1 IF transformer. The board has its own balun
    row, so the balun loss is added back to the mixer core (gain -3.0 + 0.73, NF 14.0 - 0.73): no double count.
  - IF stage: the mixer output is open collector. The datasheet figures are into 200 ohm differential; the
    board pulls each output up with 49.9 ohm and the amplifier input sits behind 1 k, so the IF voltage is
    scaled by the load ratio (derived, labelled so). The IF amplifier and ADC noise is referred to the mixer
    input and added as an excess noise factor (derived).
"""
from __future__ import annotations

import argparse
import cmath
import csv
import json
import math
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent.parent
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tools"))
import whatif  # noqa: E402

whatif.early(__doc__, extra=(("tx_power_dbm", "TX power target, dBm"), ("tx_rx_isolation_db", "isolation of the target set, dB"),
                             ("max_range_m", "range target, m")))
import targets as tgt  # noqa: E402  (tools/targets.py)

C_M_S = 299792458.0
K_B = 1.380649e-23
T0 = 290.0
F_RF = 5.8e9
MARGIN_OK_DB = 3.0
STAGES_CSV = HERE / "stages.csv"
FIR_COE = HERE / "data" / "fir_hpf_400khz_gain16.coe"
CHAINS = {"2rx": HERE / "chain.yaml"}
# The shelved 1-RX (goal rx1-shelved) is not analysed: run() writes no 1-RX result. Its chain file stays as data for the older
# capability brief (analysis/30_requirements/capability.py), which asks analyse_board for it by name.
SHELVED_CHAINS = {"1rx": HERE / "chain_1rx.yaml"}

# ---- numbers that stages.csv does not carry (each with its source) ----------------------------------------
# TX and LO corners: [VCO output dBm, PA gain dB, PA P1dB dBm]; None = the typical row of stages.csv.
CORNER_SRC = ("the minimum and maximum columns of stages.csv (rows vco and pa): adi-hmc431lp4-datasheet p1 Power Output min -1 dBm "
              "(typ +2 dBm, Vcc 3 V, 25 C); qorvo-qpa9501-datasheet p2 Electrical Specifications, 5800 MHz: Small Signal Gain "
              "min 29.5 / max 36 dB, P1dB min +29.5 dBm")


_TX = None


def tx_module():
    """analysis/33_rf_chain/tx.py, loaded once: the temperature curves of the VCO and the PA and the definition of the six TX cases are
    its (one source); this model judges the LO drive and the PLL input at the same cases."""
    global _TX
    if _TX is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("rfchain_tx_lp", HERE / "tx.py")
        _TX = importlib.util.module_from_spec(spec)
        sys.modules["rfchain_tx_lp"] = _TX
        spec.loader.exec_module(_TX)
    return _TX


_SPLIT_TOL = None


def split_tolerance_range() -> dict:
    """Both arms of the splitter at the resistor-tolerance corners, ports at 50 ohm (typical, lowest, highest), from splitter.py."""
    global _SPLIT_TOL
    if _SPLIT_TOL is None:
        sp = splitter_module()
        val, tol, _ = sp.read_board()
        typ = sp.typical(val["R9"], val["R11"], val["R12"])
        b = sp.bounds(val["R9"], val["R11"], val["R12"], tol, 0.0, 0.0, 0.0)
        _SPLIT_TOL = dict(tx=(typ["tx_db"], b["tx_min_db"], b["tx_max_db"]), pll=(typ["pll_db"], b["pll_min_db"], b["pll_max_db"]))
    return _SPLIT_TOL


# the six TX cases of tx.py by the name the level plan uses for the same corner
CORNER_OF_TX_CASE = {"typ": "typ", "min_25": "low", "max_25": "high", "tol_low": "low_hot", "temp_low": "low_local", "tol_high": "high_cold"}


def corners(rows: dict, ambient: dict | None = None) -> dict:
    """TX, LO and PLL corners: the same six cases as tx.py (no number typed here).

    typ        typical figures, 25 C
    low        every stage at its datasheet minimum gain (the pad at its maximum loss), VCO minimum power, PA minimum gain and P1dB,
               resistor tolerance of the splitter, 25 C (tx.py min_25)
    low_hot    the same at the hot ambient of the requirements, the VCO power and the PA gain moved by the sheets' temperature curves
    low_local  the same at the local temperature of the PA from ana-01 clamped at its rated maximum and at the end of the curves, 85 C
    high       every stage at its maximum gain, typical VCO power (the sheet gives no maximum), PA maximum gain, minimum P1dB, 25 C
    high_cold  the same at the cold ambient of the requirements
    `k` is 0 typical, 1 the minimum figures, 2 the maximum figures of the stage table; `temp_c` the temperature of the VCO and PA curves.
    A passive's figures are the stage table's at every temperature (their sheets give no curve; tx.json says so).
    `ambient` is {cold, hot} of the target set being run; without it the limits file's."""
    tx = tx_module()
    spec = tx.case_spec(rows, ambient or tx.RP.temperatures(rows))
    vco, pa, st = rows["vco"], rows["pa"], split_tolerance_range()
    out = {}
    for case, (k, t) in spec.items():
        name = CORNER_OF_TX_CASE[case]
        if k == 0:
            out[name] = dict(k=0, temp_c=t, vco=None, pa_gain=None, pa_p1db=None, split_tx=None, split_pll=None)
            continue
        v = num(vco["out_level_min_dbm"]) if k == 1 else num(vco["out_level_dbm"])
        out[name] = dict(k=k, temp_c=t, vco=v + tx.vco_delta(t), pa_gain=num(pa["gain_min_db" if k == 1 else "gain_max_db"]) + tx.pa_gain_delta(t),
                         pa_p1db=num(pa["op1db_min_dbm"]), split_tx=st["tx"][k], split_pll=st["pll"][k])
    return out


def bound_corners(rows: dict, ambient: dict | None = None) -> dict:
    """Every corner above except the typical with the splitter bound of ana-03 step 2 (finding R5) on top: the TX arm and the PLL
    arm of the splitter at their lowest (minimum corners) or highest (maximum corners) gain over the reflections of the unterminated
    ADF4158 input, the TX arm and the VCO (stages.csv rows split_tx and split_pll, written by splitter.py through build_stages.py).
    So each check's worst case takes every extreme at once: the datasheet corner, the temperature (ambient, or the local temperature
    clamped at the rated maximum) and the splitter bound. bound_low / bound_high are the 25 C ones; bound_low_hot, bound_low_local
    and bound_high_cold carry the temperature cases."""
    c = corners(rows, ambient)
    tx, pll = rows["split_tx"], rows["split_pll"]
    out = {}
    for name, corner in c.items():
        if corner["k"] == 0:
            continue
        lo = corner["k"] == 1
        out[f"bound_{name}"] = dict(corner, split_tx=num(tx["gain_min_db" if lo else "gain_max_db"]),
                                    split_pll=num(pll["gain_min_db" if lo else "gain_max_db"]))
    return out


def all_corners(rows: dict, ambient: dict | None = None) -> dict:
    return {**corners(rows, ambient), **bound_corners(rows, ambient)}


# the corners that are the three cases of the audit rule (typical; worst over tolerance, supply and the ambient range; worst with the local temperature)
CASE_CORNERS = ("typ", "low", "low_hot", "low_local", "high", "high_cold")
BOUND_CORNERS = tuple(f"bound_{c}" for c in CASE_CORNERS if c != "typ")


def is_local(name: str) -> bool:
    """A corner at the local temperature (clamped at the rated maximum) rather than at 25 C or an ambient of the requirements."""
    return name.endswith("_local")


def three_cases(margins: dict, values: dict) -> dict:
    """The three cases of the audit rule from per-corner margins (dB, negative outside) and levels: typical; the worst over tolerance,
    supply, the splitter bound and the ambient range (every corner but the local-temperature ones); the worst with the local temperature
    on top (every corner). Each names the corner that gives it."""
    def pick(names):
        n = min(names, key=lambda k: margins[k])
        return dict(corner=n, value_dbm=values[n], margin_db=margins[n], status=status(margins[n]))
    return dict(typical=pick(["typ"]), worst_ambient=pick([k for k in margins if not is_local(k)]), worst_local=pick(list(margins)))
LO_TYP_DBM = 0.0     # adi-adl5802-datasheet p3 Table 1 LO Interface: LO Power typ 0 dBm; the 5.5 GHz figures use it
# IF circuit values (netlist, sheets mixer and opamp_amp; tests check each against the schematic export)
IF_VALUES = {
    "r_pull": 49.9,    # R51-R54 pull-up of each mixer output to 5VF
    "l_leg": 2.2e-6,   # L12, L13 (L14, L15 on IF1) in series with each leg
    "c_diff": 2.2e-9,  # C13 (C36) across the two legs
    "c_dc": 10e-9,     # C9, C16 (C37, C38) series DC block in each leg
    "r_in": 1000.0,    # R26, R28 (R31, R38) amplifier input resistor
    "r_f": 10000.0,    # R29, R30 (R39, R40) feedback
    "c_f": 5e-12,      # C33, C34 (C39, C40) across the feedback resistor
}
# adi-lt6232-datasheet p3/p4: GBW 200 MHz typ, input noise voltage 1.1 nV/rtHz at 10 kHz, noise current 1 pA/rtHz
LT_GBW_HZ = 200e6
LT_EN = 1.1e-9
LT_IN = 1.0e-12
ADC_FS_HZ = 40e6          # firmware: ADC clock 40 MSPS (survey; fir_compiler_0.xci Sample_Frequency 40.0)
DECIMATION = 20           # fir_compiler_0.xci Decimation_Rate 20
FW_HPF_HZ = 400e3         # coefficient file fir_hpf_400khz_gain16.coe
FW_PLL = dict(ref_hz=40e6, r_counter=1, comment_limit_hz=32e6)   # helloworld.c: FREQ_REF 40 MHz, FREQ_PFD = FREQ_REF / 1
PFD_LIMIT_HZ = 32e6       # adi-adf4158-datasheet p4 Table 1 Phase Detector Frequency 32 MHz max; p25 (Reference doubler and divider)
# Assumptions the target set does not hold: stated in the report, change here or rerun with another set.
ASSUMED = {
    "rcs_m2": (1.0, "radar cross section of the target the range is quoted for (a person-sized target); not in the target set"),
    "snr_detect_db": (13.0, "SNR needed per range bin for detection; not in the target set"),
    "rcs_strong_m2": (100.0, "a large reflector (20 dBsm, a building face or a vehicle broadside); not in the target set"),
    "range_strong_m": (20.0, "range of the nearest strong target; not in the target set"),
    "leak_delay_s": (1e-9, "delay of the TX-to-RX leakage path (0.3 m); sets the leakage beat frequency"),
    "f_ref_hz": (700e3, "beat frequency at which sensitivity is referred (middle of the 0.4 to 1 MHz band between the firmware high-pass and the output Nyquist)"),
}


_SPLITTER = None


def splitter_module():
    """analysis/33_rf_chain/splitter.py (the splitter bound and the termination option), loaded once."""
    global _SPLITTER
    if _SPLITTER is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("rfchain_splitter_lp", HERE / "splitter.py")
        _SPLITTER = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_SPLITTER)
    return _SPLITTER


# ---- small helpers ------------------------------------------------------------------------------------------
def db(x: float) -> float:
    return 10 * math.log10(x)


def undb(x: float) -> float:
    return 10 ** (x / 10)


def num(v):
    return None if v in (None, "") else float(v)


def status(margin: float | None) -> str:
    if margin is None:
        return "n/a"
    return "fail" if margin < 0 else ("marginal" if margin < MARGIN_OK_DB else "pass")


def worst_status(*st: str) -> str:
    order = {"fail": 0, "unsettled": 1, "marginal": 2, "pass": 3, "n/a": 4}   # unsettled: a linear level past a stage's compression
    return min(st, key=lambda s: order[s])


# ---- radar equation and beat frequency ------------------------------------------------------------------------
def wavelength(f_hz: float = F_RF) -> float:
    return C_M_S / f_hz


def radar_pr_dbm(pt_dbm, gt_dbi, gr_dbi, rcs_m2, r_m, f_hz=F_RF, loss_db=0.0):
    """Received power at the antenna port: Pt Gt Gr lambda^2 sigma / ((4 pi)^3 R^4), in dBm."""
    return (pt_dbm + gt_dbi + gr_dbi + 20 * math.log10(wavelength(f_hz)) + db(rcs_m2)
            - 30 * math.log10(4 * math.pi) - 40 * math.log10(r_m) - loss_db)


def radar_range_m(pt_dbm, gt_dbi, gr_dbi, rcs_m2, pr_dbm, f_hz=F_RF, loss_db=0.0):
    """Range at which the received power is pr_dbm (inverse of radar_pr_dbm)."""
    at_1m = radar_pr_dbm(pt_dbm, gt_dbi, gr_dbi, rcs_m2, 1.0, f_hz, loss_db)
    return 10 ** ((at_1m - pr_dbm) / 40)


def beat_hz(r_m, bandwidth_hz, chirp_s):
    """FMCW beat frequency 2 R B / (c T)."""
    return 2 * r_m * bandwidth_hz / (C_M_S * chirp_s)


def range_for_beat_m(f_hz, bandwidth_hz, chirp_s):
    return f_hz * C_M_S * chirp_s / (2 * bandwidth_hz)


def noise_floor_dbm(bandwidth_hz, nf_db):
    """kT0 B F in dBm (kT0 = -173.98 dBm/Hz)."""
    return db(K_B * T0 * 1000) + 10 * math.log10(bandwidth_hz) + nf_db


# ---- stage table ----------------------------------------------------------------------------------------------
class Stage:
    def __init__(self, sid, refdes, role, gain_db=None, nf_db=None, ip1db=None, max_in=None, basis="", note=""):
        self.sid, self.refdes, self.role = sid, refdes, role
        self.gain_db, self.nf_db, self.ip1db, self.max_in, self.basis, self.note = gain_db, nf_db, ip1db, max_in, basis, note

    def copy(self, **kw):
        s = Stage(self.sid, self.refdes, self.role, self.gain_db, self.nf_db, self.ip1db, self.max_in, self.basis, self.note)
        for k, v in kw.items():
            setattr(s, k, v)
        return s


def load_rows(board: str, path: Path = STAGES_CSV) -> dict:
    rows = {}
    for r in csv.DictReader(path.open()):
        if board in r["boards"].split(","):
            rows[r["stage_id"]] = r
    return rows


def stage_from_row(r: dict) -> Stage:
    gain, op1 = num(r["gain_db"]), num(r["op1db_dbm"])
    ip1 = None if (op1 is None or gain is None) else op1 - gain + 1
    return Stage(r["stage_id"], r["refdes"], r["role"], gain, num(r["nf_db"]), ip1, num(r["max_in_dbm"]),
                 r["data_basis"], r["note"])


def mixer_addback_db() -> float:
    """Loss of the balun inside the ADL5802 datasheet figures: the 2-RX board's U27 row (same Johanson part)."""
    return -num(load_rows("2rx")["p1_balun"]["gain_db"])


def build_stages(board: str, chain: dict, rows: dict, path: str, corner: dict | None = None) -> list[Stage]:
    """Stages of a chain path in order. For the LO path the coupler row is its coupled port. The mixer row is
    the core (balun added back). `corner` overrides the VCO power and the PA gain and P1dB."""
    corner = corner or {}
    out = []
    for sid in chain["paths"][path]:
        key = "coupler_cpl" if (sid == "coupler" and path == "lo") else sid
        if key == "vco":
            continue
        if key == "mixer" and path == "lo":
            continue                      # the LO ends at the mixer LO pins
        s = stage_from_row(rows[key])
        s.sid = sid
        k = corner.get("k", 0)
        if k and key != "mixer":              # every stage at its datasheet minimum (k=1) or maximum (k=2) gain where the table has one
            g_k = num(rows[key]["gain_min_db" if k == 1 else "gain_max_db"])
            if g_k is not None:
                s = s.copy(gain_db=g_k)
        if key == "split_tx" and corner.get("split_tx") is not None:
            s = s.copy(gain_db=corner["split_tx"])
        if key == "split_pll" and corner.get("split_pll") is not None:
            s = s.copy(gain_db=corner["split_pll"])
        if key == "mixer":
            add = mixer_addback_db()
            s = s.copy(gain_db=s.gain_db + add, nf_db=s.nf_db - add,
                       note="core: datasheet gain and NF with the test balun loss added back; input 1 dB point +13 dBm")
        if key == "pa":
            g = corner.get("pa_gain")
            p = corner.get("pa_p1db")
            op1 = num(rows["pa"]["op1db_dbm"])
            gain = s.gain_db if g is None else g
            s = s.copy(gain_db=gain, ip1db=(p if p is not None else op1) - gain + 1)
        out.append(s)
    return out


def vco_dbm(rows: dict, corner: dict | None = None) -> float:
    v = (corner or {}).get("vco")
    return num(rows["vco"]["out_level_dbm"]) if v is None else v


def cascade(stages: list[Stage], p_in_dbm: float, start_label="source") -> list[dict]:
    """Running power, cumulative gain, Friis noise figure, margins. Row i is the node after stage i."""
    p, g_cum_db, g_lin, f = p_in_dbm, 0.0, 1.0, 1.0
    out = []
    for s in stages:
        pin = p
        gain = s.gain_db or 0.0
        if s.nf_db is not None:
            f += (undb(s.nf_db) - 1) / g_lin
        g_lin *= undb(gain)
        g_cum_db += gain
        p = pin + gain
        m_c = None if s.ip1db is None else s.ip1db - pin
        m_m = None if s.max_in is None else s.max_in - pin
        out.append(dict(stage=s.sid, refdes=s.refdes, role=s.role, p_in_dbm=pin, gain_db=gain, p_out_dbm=p,
                        cum_gain_db=g_cum_db, cum_nf_db=db(f), ip1db_dbm=s.ip1db, margin_p1db_db=m_c,
                        max_in_dbm=s.max_in, margin_max_in_db=m_m, basis=s.basis,
                        data="" if s.gain_db is not None else "no gain figure (passes through at 0 dB)"))
    return out


def friis_nf_db(stages: list[tuple[float, float]]) -> float:
    """Cascade noise figure in dB of (gain_db, nf_db) stages: F = F1 + (F2-1)/G1 + (F3-1)/(G1 G2) + ..."""
    f, g = 1.0, 1.0
    for gain, nf in stages:
        f += (undb(nf) - 1) / g
        g *= undb(gain)
    return db(f)


def worst_margin(rows: list[dict]) -> dict:
    """Smallest margin (to compression or to the maximum input) in a cascade."""
    best = None
    for r in rows:
        for kind, key in (("compression", "margin_p1db_db"), ("maximum input", "margin_max_in_db")):
            m = r[key]
            if m is not None and (best is None or m < best["margin_db"]):
                best = dict(margin_db=m, stage=r["stage"], refdes=r["refdes"], kind=kind)
    return best


# ---- TX, LO, PLL ------------------------------------------------------------------------------------------------
def tx_plan(board, chain, rows, ambient=None):
    res = {}
    for name, corner in all_corners(rows, ambient).items():
        st = build_stages(board, chain, rows, "tx", corner)
        tab = cascade(st, vco_dbm(rows, corner))
        pa_out = next(r for r in tab if r["stage"] == "pa")["p_out_dbm"]
        res[name] = dict(table=tab, pa_out_dbm=pa_out, sma_dbm=tab[-1]["p_out_dbm"],
                         pa_in_dbm=next(r for r in tab if r["stage"] == "pa")["p_in_dbm"],
                         worst=worst_margin(tab))
    return res


def lo_plan(board, chain, rows, tx, ambient=None):
    """LO drive at the ADL5802 for each corner with the PA on, and the bound with the PA off."""
    lo_row = rows["mixer_lo"]
    lo_min, lo_max = num(lo_row["min_in_dbm"]), num(lo_row["max_in_dbm"])
    res = {"limits": dict(min_dbm=lo_min, max_dbm=lo_max, typ_dbm=LO_TYP_DBM), "on": {}}
    for name, corner in all_corners(rows, ambient).items():
        st = build_stages(board, chain, rows, "lo", corner)
        tab = cascade(st, vco_dbm(rows, corner))
        p_pins = tab[-1]["p_out_dbm"]
        p_balun_in = next(r for r in tab if r["stage"] == "balun_lo")["p_in_dbm"]
        margin = min(p_pins - lo_min, lo_max - p_pins)
        res["on"][name] = dict(table=tab, p_balun_in_dbm=p_balun_in, p_mixer_pins_dbm=p_pins,
                               margin_low_db=p_pins - lo_min, margin_high_db=lo_max - p_pins,
                               margin_db=margin, status=status(margin), worst=worst_margin(tab))
        # The cascade is linear. Where the PA is driven past its 1 dB input point the level after it is an overstatement: the PA's
        # saturated power (unpublished) caps it. A high end judged on such a linear figure is not "over the maximum" but unsettled;
        # the LO with the PA output at its 1 dB output point (minimum and typical) shows where the cap begins.
        pa_row = next(r for r in tab if r["stage"] == "pa")
        pa_m = pa_row["margin_p1db_db"]
        if pa_m is not None and pa_m < 0:
            drop = pa_row["p_out_dbm"] - p_pins
            op1 = (num(rows["pa"]["op1db_min_dbm"]), num(rows["pa"]["op1db_dbm"]))
            res["on"][name].update(
                pa_past_p1db_db=-pa_m, linear_overstated=True, drop_pa_out_to_pins_db=drop,
                p_mixer_pins_at_pa_op1db_dbm=[op1[0] - drop, op1[1] - drop],
                status_linear=status(margin),
                note=("linear level: the PA is past its 1 dB input point, so the real LO is lower, capped by the PA's saturated power "
                      "(unpublished); the PA's saturated power or a bench measurement settles the high end"))
            if lo_max - p_pins < MARGIN_OK_DB and lo_max - p_pins <= p_pins - lo_min:
                res["on"][name]["status"] = "unsettled"
    # PA off: the LO is the coupled port of the PA output. Bound: the PA passes the drive with 0 dB (a lossless
    # through path, the best case; the QPA9501 off-state isolation is not in the datasheet on file).
    st = build_stages(board, chain, rows, "lo")
    drive = next(r for r in res["on"]["typ"]["table"] if r["stage"] == "pa")["p_in_dbm"]
    pa_i = next(i for i, s in enumerate(st) if s.sid == "pa")
    st_off = [s.copy(gain_db=0.0, nf_db=None, ip1db=None, max_in=None) if i == pa_i else s for i, s in enumerate(st)]
    tab_off = cascade(st_off, vco_dbm(rows))
    p_off = tab_off[-1]["p_out_dbm"]
    res["off"] = dict(p_mixer_pins_dbm=p_off, drive_at_pa_dbm=drive, margin_low_db=p_off - lo_min,
                      status=status(p_off - lo_min), table=tab_off,
                      note=("upper bound: PA through gain taken as 0 dB; any real off-state isolation lowers the level further, "
                            "so the mixer has no usable LO without the PA enabled"))
    res["status"] = worst_status(*[v["status"] for v in res["on"].values()])
    res["status_typ"] = res["on"]["typ"]["status"]
    res["three_cases"] = three_cases({k: v["margin_db"] for k, v in res["on"].items()}, {k: v["p_mixer_pins_dbm"] for k, v in res["on"].items()})
    return res


def pll_plan(board, chain, rows, ambient=None):
    pll = rows["pll"]
    lo_min, hi = num(pll["min_in_dbm"]), num(pll["max_in_dbm"])
    out = {"limits": dict(min_dbm=lo_min, max_dbm=hi), "corners": {}}
    for name, corner in all_corners(rows, ambient).items():
        # the PA is not in the PLL path: the VCO power (with its temperature curve) and the passives of the path carry the corner
        st = [stage_from_row(rows[s]) for s in chain["paths"]["pll"] if s not in ("vco", "split_in", "pll")]
        k = corner.get("k", 0)
        if k:
            st = [s.copy(gain_db=num(rows[s.sid]["gain_min_db" if k == 1 else "gain_max_db"]) if num(rows[s.sid]["gain_min_db" if k == 1 else "gain_max_db"]) is not None else s.gain_db) for s in st]
        if corner.get("split_pll") is not None:
            st = [s.copy(gain_db=corner["split_pll"]) if s.sid == "split_pll" else s for s in st]
        tab = cascade(st, vco_dbm(rows, corner))
        p = tab[-1]["p_out_dbm"]
        m = min(p - lo_min, hi - p)
        out["corners"][name] = dict(table=tab, rfin_dbm=p, margin_low_db=p - lo_min, margin_high_db=hi - p,
                                    margin_db=m, status=status(m))
    out["status"] = worst_status(*[c["status"] for c in out["corners"].values()])
    out["status_typ"] = out["corners"]["typ"]["status"]
    out["three_cases"] = three_cases({k: v["margin_db"] for k, v in out["corners"].items()}, {k: v["rfin_dbm"] for k, v in out["corners"].items()})
    # the register's option (R5): a shunt termination at the pin. It matches the arm and so bounds the reflection, and it
    # lowers the voltage at a high-impedance pin by 20 log10((Rt / (Rt + 50)) / 1), against the datasheet's 50 ohm generator on the bare pin
    sp = splitter_module()
    pen = sp.termination_penalty_db(sp.TERM_OHM, None)
    opt = {}
    for name, c in out["corners"].items():
        p = c["rfin_dbm"] - pen
        m = min(p - lo_min, hi - p)
        opt[name] = dict(rfin_dbm=p, margin_low_db=p - lo_min, margin_db=m, status=status(m))
    out["termination_option"] = dict(r_term_ohm=sp.TERM_OHM, drive_penalty_db=pen,
                                     drive_penalty_bias_only_db=sp.termination_penalty_db(sp.TERM_OHM, sp.PIN_BIAS_OHM),
                                     corners=opt, status=worst_status(*[v["status"] for v in opt.values()]))
    return out


def pfd_check(ref_hz=FW_PLL["ref_hz"], r_counter=FW_PLL["r_counter"], limit_hz=PFD_LIMIT_HZ, f_rf=F_RF):
    """ADF4158 phase detector frequency against the datasheet limit, and what an R counter change costs."""
    pfd = ref_hz / r_counter
    r_min = math.ceil(ref_hz / limit_hz - 1e-12)
    n_old = f_rf / pfd
    res = dict(ref_hz=ref_hz, r_counter=r_counter, pfd_hz=pfd, limit_hz=limit_hz, exceeds=pfd > limit_hz,
               status="fail" if pfd > limit_hz else "pass", over_by_hz=pfd - limit_hz,
               code_comment_limit_hz=FW_PLL["comment_limit_hz"], n_now=n_old)
    if pfd > limit_hz:
        pfd_new = ref_hz / r_min
        n_new = f_rf / pfd_new
        icp = lambda idx: 0.3125e-3 * (idx + 1)           # adi-adf4158-datasheet p17 Figure 25 table: 0.31 mA ... 5 mA at 5.1 kohm
        res["option_r_counter"] = dict(
            r_counter=r_min, pfd_hz=pfd_new, n=n_new,
            inband_phase_noise_delta_db=10 * math.log10(pfd_new / pfd) + 20 * math.log10(n_new / n_old),
            loop_gain_ratio=n_old / n_new,
            icp_now_ma=icp(14) * 1e3, icp_max_ma=icp(15) * 1e3, icp_headroom_db=20 * math.log10(icp(15) / icp(14)),
            icp_needed_for_same_loop_gain_ma=icp(14) * 1e3 * n_new / n_old)
    return res


# ---- IF chain -----------------------------------------------------------------------------------------------------
def if_response(f_hz: float, v: dict = IF_VALUES, gbw: float = LT_GBW_HZ) -> complex:
    """Transfer from the Thevenin EMF of one mixer output (EMF = I_out * R_pull) to the amplifier output of
    the same leg (inverting sign dropped). The two legs are symmetric, so the differential transfer is the
    same. Half circuit: R_pull, L in series, 2 C_diff to the mid point, C_dc + R_in into the virtual ground,
    R_f || C_f feedback, finite gain A = GBW / (j f)."""
    s = 2j * math.pi * f_hz
    z_load = 1 / (s * v["c_dc"]) + v["r_in"]
    y_x = s * 2 * v["c_diff"] + 1 / z_load
    z_x = 1 / y_x
    v_x = z_x / (v["r_pull"] + s * v["l_leg"] + z_x)
    i_amp = v_x / z_load
    z_f = 1 / (1 / v["r_f"] + s * v["c_f"])
    ng = 1 + z_f / z_load
    a = gbw / (1j * f_hz)
    return z_f * i_amp / (1 + ng / a)


def if_gain_db(f_hz, v=IF_VALUES):
    return 20 * math.log10(abs(if_response(f_hz, v)))


def _corner(fn, f_start, f_stop, level_db, steps=4000):
    """First frequency between f_start and f_stop (log grid) at which fn crosses level_db; None if it never does."""
    prev_f, prev_v = f_start, fn(f_start)
    for k in range(1, steps + 1):
        f = f_start * (f_stop / f_start) ** (k / steps)
        val = fn(f)
        if (prev_v - level_db) * (val - level_db) <= 0:
            lo, hi = prev_f, f
            for _ in range(50):
                mid = math.sqrt(lo * hi)
                if (fn(lo) - level_db) * (fn(mid) - level_db) <= 0:
                    hi = mid
                else:
                    lo = mid
            return math.sqrt(lo * hi)
        prev_f, prev_v = f, val
    return None


def if_corners(v=IF_VALUES):
    """Passband gain (at 100 kHz) and the -3 dB corners of the analog IF chain."""
    ref = if_gain_db(100e3, v)
    return dict(passband_gain_db=ref,
                low_3db_hz=_corner(lambda f: if_gain_db(f, v), 100e3, 100.0, ref - 3.0103),
                high_3db_hz=_corner(lambda f: if_gain_db(f, v), 100e3, 100e6, ref - 3.0103))


def read_coe(path: Path = FIR_COE) -> list[float]:
    text = path.read_text()
    return [float(x) for x in re.search(r"CoefData\s*=\s*([^;]*);", text).group(1).split(",")]


def fir_gain(f_hz: float, taps: list[float], fs_hz: float = ADC_FS_HZ) -> float:
    return abs(sum(c * cmath.exp(-2j * math.pi * f_hz / fs_hz * n) for n, c in enumerate(taps)))


def fir_corner_hz(taps, fs_hz=ADC_FS_HZ):
    """-3 dB frequency of the high-pass FIR relative to its gain at 10 MHz."""
    ref = fir_gain(10e6, taps, fs_hz)
    return _corner(lambda f: 20 * math.log10(fir_gain(f, taps, fs_hz)), 50e3, 5e6, 20 * math.log10(ref) - 3.0103)


def fold_factors(f_ref_hz, taps, v=IF_VALUES, fs_hz=ADC_FS_HZ, decim=DECIMATION, step_hz=10e3):
    """Noise folding of the decimate-by-20 FIR (a high-pass with unity gain from 1 to 20 MHz: no anti-alias
    filtering of its own). Every strip of width fs/(2 decim) between 0 and fs/2 folds into the output band.
    analog: noise that passed the analog IF response (all RF-side noise and the IF amplifier);
    adc: white ADC noise. Both relative to the signal gain at f_ref; 1.0 would be an ideal decimation filter."""
    n_out = fs_hz / decim / 2           # output Nyquist, 1 MHz
    grid = [step_hz * (k + 0.5) for k in range(int(fs_hz / 2 / step_hz))]
    fir2 = [fir_gain(f, taps, fs_hz) ** 2 for f in grid]
    h2 = [abs(if_response(f, v)) ** 2 for f in grid]
    ref_fir2 = fir_gain(f_ref_hz, taps, fs_hz) ** 2
    ref_h2 = abs(if_response(f_ref_hz, v)) ** 2
    int_analog = sum(a * b for a, b in zip(fir2, h2)) * step_hz
    int_adc = sum(fir2) * step_hz
    return dict(analog=int_analog / (n_out * ref_fir2 * ref_h2), adc=int_adc / (n_out * ref_fir2),
                output_nyquist_hz=n_out)


def if_amp_noise_v(v=IF_VALUES, en=LT_EN, in_=LT_IN, t=T0) -> dict:
    """Differential noise density, referred to the Thevenin EMF of the mixer output, in V/rtHz (passband).
    Contributions per leg: pull-up, input resistor, feedback resistor, op amp voltage and current noise;
    two legs add in power (uncorrelated)."""
    r = v
    g_t = r["r_f"] / (r["r_in"] + r["r_pull"])           # EMF to output
    ng = 1 + r["r_f"] / (r["r_in"] + r["r_pull"])        # noise gain of the op amp
    k4t = 4 * K_B * t
    leg = {"pull_up": math.sqrt(k4t * r["r_pull"]), "r_in": math.sqrt(k4t * r["r_in"]),
           "r_f": math.sqrt(k4t * r["r_f"]) / g_t, "amp_en": en * ng / g_t, "amp_in": in_ * r["r_f"] / g_t}
    leg_total = math.sqrt(sum(x * x for x in leg.values()))
    return dict(per_leg=leg, total_diff=leg_total * math.sqrt(2), g_emf_to_out=g_t)


R_TEST_OHM = 200.0        # adi-adl5802-datasheet p4: IF load of the characterisation circuit, 200 ohm differential


def emf_diff_rms(p_if_dbm: float, v=IF_VALUES) -> float:
    """Thevenin EMF (differential, rms) of the mixer outputs into the board's pull-ups, from the IF power the
    datasheet circuit would deliver into 200 ohm: the open-collector current is the same, so the EMF scales
    with the load resistance ratio (2 R_pull / 200)."""
    v_test = math.sqrt(undb(p_if_dbm) * 1e-3 * R_TEST_OHM)
    return v_test * (2 * v["r_pull"]) / R_TEST_OHM


def excess_nf_factor(p_n_w_hz: float) -> float:
    return p_n_w_hz / (K_B * T0)


def if_noise_at_mixer_input(g_core_db: float, v=IF_VALUES) -> dict:
    """IF amplifier noise and ADC noise referred to the mixer RF input, as noise power density in W/Hz. The
    ADC noise is the SNR (at -0.5 dBFS, p5 of its datasheet) spread over the Nyquist band."""
    amp = if_amp_noise_v(v)
    k = undb(g_core_db) * R_TEST_OHM * ((2 * v["r_pull"]) / R_TEST_OHM) ** 2   # V_emf^2 per W at the mixer input
    return dict(amp_w_hz=amp["total_diff"] ** 2 / k, k_v2_per_w=k, g_emf_to_out=amp["g_emf_to_out"], amp=amp)


def adc_noise_density(fs_vpp: float, snr_dbc: float, level_dbfs=-0.5, fs_hz=ADC_FS_HZ) -> float:
    """Differential rms noise density in V/rtHz at the ADC input from the SNR specification."""
    v_fs_rms = fs_vpp / 2 / math.sqrt(2)
    v_sig = v_fs_rms * 10 ** (level_dbfs / 20)
    return v_sig / 10 ** (snr_dbc / 20) / math.sqrt(fs_hz / 2)


# ---- receive chain ------------------------------------------------------------------------------------------------
def rx_scenario(stages, p_ant_dbm):
    tab = cascade(stages, p_ant_dbm)
    pre = [r for r in tab if r["stage"] != "mixer"]
    mix = next(r for r in tab if r["stage"] == "mixer")
    return dict(table=tab, p_mixer_in_dbm=mix["p_in_dbm"], p_if_dbm=mix["p_out_dbm"], worst=worst_margin(tab),
                g_pre_db=sum(r["gain_db"] for r in pre), nf_to_mixer_out_db=mix["cum_nf_db"])


def adc_peak_v(p_if_dbm: float, f_beat_hz: float, v=IF_VALUES) -> float:
    """Differential peak voltage at the ADC input for a tone of IF power p_if_dbm (as the datasheet circuit would
    deliver into 200 ohm) at f_beat_hz, through the analog IF response."""
    return emf_diff_rms(p_if_dbm, v) * abs(if_response(f_beat_hz, v)) * math.sqrt(2)


def analyse_board(board: str, ts: dict) -> dict:
    chain = yaml.safe_load({**CHAINS, **SHELVED_CHAINS}[board].read_text())
    rows = load_rows(board)
    P = tgt.params(ts)
    val = lambda k: P[k]["value"]  # noqa: E731
    bw, t_chirp = val("chirp_bandwidth_hz"), val("chirp_duration_s")
    g_ant = val("antenna_gain_dbi")
    iso = val("tx_rx_isolation_db")
    a = {k: v[0] for k, v in ASSUMED.items()}

    amb = dict(cold=val("ambient_min_c"), hot=val("ambient_max_c"))
    tx = tx_plan(board, chain, rows, amb)
    lo = lo_plan(board, chain, rows, tx, amb)
    pll = pll_plan(board, chain, rows, amb)
    p_tx = tx["typ"]["sma_dbm"]
    target_tx = val("tx_power_dbm")
    p_used = min(target_tx, p_tx)
    tx_res = dict({f"{k}_sma_dbm": tx[k]["sma_dbm"] for k in tx},
                  pa_in_dbm=tx["typ"]["pa_in_dbm"], pa_out_dbm=tx["typ"]["pa_out_dbm"],
                  target_dbm=target_tx, shortfall_db=target_tx - p_tx, used_dbm=p_used,
                  reaches_target=p_tx >= target_tx,
                  pa_margin_p1db_db={k: next(r for r in tx[k]["table"] if r["stage"] == "pa")["margin_p1db_db"] for k in tx},
                  status_pa=worst_status(*[status(next(r for r in tx[k]["table"] if r["stage"] == "pa")["margin_p1db_db"]) for k in tx]),
                  three_cases=three_cases({k: tx[k]["sma_dbm"] - target_tx for k in tx}, {k: tx[k]["sma_dbm"] for k in tx}))

    rx = {}
    addback = mixer_addback_db()
    core_gain = num(rows["mixer"]["gain_db"]) + addback
    coupling = if_noise_at_mixer_input(core_gain)
    adc_key = "adc_a" if "adc_a" in rows else "adc"
    adc = rows[adc_key]
    fs_vpp, snr = num(adc["fs_vpp"]), num(adc["snr_dbc"])
    e_adc = adc_noise_density(fs_vpp, snr)
    taps = read_coe()
    folds = fold_factors(a["f_ref_hz"], taps)
    adc_p_w_hz = (e_adc / coupling["g_emf_to_out"]) ** 2 / coupling["k_v2_per_w"]
    for path in [p for p in chain["paths"] if p.startswith("rx")]:
        st = build_stages(board, chain, rows, path)
        # the RF cascade ends at the mixer; the IF stages are handled by the IF model below
        st = st[:[s.sid for s in st].index("mixer") + 1]
        sens = rx_scenario(st, -60.0)           # level independent numbers: G, NF
        g_pre = undb(sens["g_pre_db"])
        f_rf_mix = undb(sens["nf_to_mixer_out_db"])
        df_amp = excess_nf_factor(coupling["amp_w_hz"])
        df_adc = excess_nf_factor(adc_p_w_hz)
        f_nofold = f_rf_mix + (df_amp + df_adc) / g_pre
        f_fold = folds["analog"] * (f_rf_mix + df_amp / g_pre) + folds["adc"] * df_adc / g_pre
        mixer_idx = next(i for i, r in enumerate(sens["table"]) if r["stage"] == "mixer")
        nf_to_mixer_in = sens["table"][mixer_idx - 1]["cum_nf_db"]
        nf = dict(to_mixer_input_db=nf_to_mixer_in, to_mixer_output_db=sens["nf_to_mixer_out_db"],
                  rf_gain_to_mixer_input_db=sens["g_pre_db"], with_if_amp_and_adc_db=db(f_nofold),
                  as_built_with_folding_db=db(f_fold), if_amp_excess_factor=df_amp, adc_excess_factor=df_adc)

        def sensitivity(nf_db):
            floor = noise_floor_dbm(1.0 / t_chirp, nf_db)
            s_min = floor + a["snr_detect_db"]
            r_max = radar_range_m(p_used, g_ant, g_ant, a["rcs_m2"], s_min)
            return dict(nf_db=nf_db, noise_floor_dbm=floor, min_signal_dbm=s_min, max_range_m=r_max)

        sens_out = dict(bin_hz=1.0 / t_chirp, snr_detect_db=a["snr_detect_db"], rcs_m2=a["rcs_m2"], tx_dbm=p_used,
                        ideal_filter=sensitivity(nf["with_if_amp_and_adc_db"]),
                        as_built=sensitivity(nf["as_built_with_folding_db"]),
                        rf_only=sensitivity(nf["to_mixer_output_db"]))
        for k in ("ideal_filter", "as_built", "rf_only"):
            r = sens_out[k]["max_range_m"]
            sens_out[k]["snr_at_target_range_db"] = (
                radar_pr_dbm(p_used, g_ant, g_ant, a["rcs_m2"], val("max_range_m")) - sens_out[k]["noise_floor_dbm"])
        # leakage (isolation) and the nearest strong target
        p_leak = p_used - iso
        leak = rx_scenario(st, p_leak)
        p_strong = radar_pr_dbm(p_used, g_ant, g_ant, a["rcs_strong_m2"], a["range_strong_m"])
        strong = rx_scenario(st, p_strong)
        f_leak = beat_hz(a["leak_delay_s"] * C_M_S / 2, bw, t_chirp)
        f_strong = beat_hz(a["range_strong_m"], bw, t_chirp)

        def pack(sc, p_ant, f_beat):
            w = sc["worst"]
            p_pk = adc_peak_v(sc["p_if_dbm"], f_beat)
            return dict(p_antenna_dbm=p_ant, p_mixer_in_dbm=sc["p_mixer_in_dbm"], p_if_dbm=sc["p_if_dbm"], worst=w,
                        status=status(w["margin_db"]), table=sc["table"], beat_hz=f_beat,
                        adc_peak_v=p_pk, adc_fs_peak_v=fs_vpp / 2, adc_margin_db=20 * math.log10(fs_vpp / 2 / p_pk),
                        adc_status=status(20 * math.log10(fs_vpp / 2 / p_pk)))

        leak_p, strong_p = pack(leak, p_leak, f_leak), pack(strong, p_strong, f_strong)
        # input level at which the first stage reaches 1 dB compression, and the range that gives it
        compress_dbm = {}
        for name, sc, p in (("leakage", leak, p_leak), ("strong", strong, p_strong)):
            comp = [r for r in sc["table"] if r["margin_p1db_db"] is not None]
            m = min(comp, key=lambda r: r["margin_p1db_db"])
            compress_dbm[name] = dict(stage=m["stage"], refdes=m["refdes"], antenna_dbm=p + m["margin_p1db_db"])
        p_comp = compress_dbm["strong"]["antenna_dbm"]
        # isolation for a MARGIN_OK_DB margin at the stage that limits compression
        comp_leak = min([r for r in leak["table"] if r["margin_p1db_db"] is not None], key=lambda r: r["margin_p1db_db"])
        iso_for_margin = iso + (MARGIN_OK_DB - comp_leak["margin_p1db_db"])
        rx[path] = dict(
            nf=nf, sensitivity=sens_out, leakage=leak_p, strong=strong_p,
            compression=dict(
                status=leak_p["status"], basis="TX leakage at the target set isolation",
                limiting=compress_dbm["leakage"], isolation_db=iso,
                isolation_for_3db_margin_db=iso_for_margin if comp_leak["margin_p1db_db"] < MARGIN_OK_DB else iso,
                strong_target=compress_dbm["strong"],
                strong_min_range_m=radar_range_m(p_used, g_ant, g_ant, a["rcs_strong_m2"], p_comp)),
            if_chain=dict(core_gain_db=core_gain, emf_scale=(2 * IF_VALUES["r_pull"]) / R_TEST_OHM))

    # IF beat frequency against the IF filter, the ADC and the firmware filter
    cor = if_corners()
    fir_hz = fir_corner_hz(taps)
    if_band = dict(
        analog=cor, fir_corner_3db_hz=fir_hz, fir_gain_db={f: 20 * math.log10(fir_gain(f, taps)) for f in (0.0, 1e5, 5e5, 1e6, 2e6, 1e7)},
        adc_clock_hz=ADC_FS_HZ, decimation=DECIMATION, output_rate_hz=ADC_FS_HZ / DECIMATION,
        output_nyquist_hz=ADC_FS_HZ / DECIMATION / 2, adc_nyquist_hz=ADC_FS_HZ / 2, folds=folds,
        target_sample_rate_hz=val("sample_rate_hz"), target_if_max_hz=val("if_max_hz"),
        fw_hpf_hz=FW_HPF_HZ, analog_gain_at_hz={f: if_gain_db(f) for f in (15e3, 100e3, 400e3, 1e6, 2e6, 3e6, 10e6)})
    rng = {}
    for label, f in (("target_max_range", beat_hz(val("max_range_m"), bw, t_chirp)),):
        rng[label] = dict(beat_hz=f, range_m=val("max_range_m"))
    rng["slope_hz_per_s"] = bw / t_chirp
    rng["range_at_output_nyquist_m"] = range_for_beat_m(if_band["output_nyquist_hz"], bw, t_chirp)
    rng["range_at_if_max_m"] = range_for_beat_m(val("if_max_hz"), bw, t_chirp)
    rng["range_at_analog_3db_m"] = range_for_beat_m(cor["high_3db_hz"], bw, t_chirp)
    rng["range_at_fw_hpf_m"] = range_for_beat_m(FW_HPF_HZ, bw, t_chirp)
    rng["range_at_fir_3db_m"] = range_for_beat_m(fir_hz, bw, t_chirp)
    rng["range_at_adc_nyquist_m"] = range_for_beat_m(ADC_FS_HZ / 2, bw, t_chirp)
    rng["status"] = "fail" if rng["target_max_range"]["beat_hz"] > if_band["output_nyquist_hz"] else "pass"
    return dict(board=board, tx=tx_res, lo={k: v for k, v in lo.items()}, pll=pll, pll_pfd=pfd_check(), rx=rx, if_band=if_band,
                beat=rng, _tx_tables=tx)


# ---- output ---------------------------------------------------------------------------------------------------------
LEVEL_COLUMNS = ["board", "scenario", "stage_id", "refdes", "role", "p_in_dbm", "gain_db", "p_out_dbm", "cum_gain_db",
                 "cum_nf_db", "ip1db_dbm", "margin_p1db_db", "status_p1db", "max_in_dbm", "margin_max_in_db",
                 "status_max_in", "data_basis", "note"]


def _r(x, n=2):
    return "" if x is None else round(x, n)


def level_rows(res: dict) -> list[dict]:
    out = []

    def add(board, scen, tab):
        for r in tab:
            out.append(dict(board=board, scenario=scen, stage_id=r["stage"], refdes=r["refdes"], role=r["role"],
                            p_in_dbm=_r(r["p_in_dbm"]), gain_db=_r(r["gain_db"]), p_out_dbm=_r(r["p_out_dbm"]),
                            cum_gain_db=_r(r["cum_gain_db"]), cum_nf_db=_r(r["cum_nf_db"]), ip1db_dbm=_r(r["ip1db_dbm"]),
                            margin_p1db_db=_r(r["margin_p1db_db"]), status_p1db=status(r["margin_p1db_db"]),
                            max_in_dbm=_r(r["max_in_dbm"]), margin_max_in_db=_r(r["margin_max_in_db"]),
                            status_max_in=status(r["margin_max_in_db"]), data_basis=r["basis"], note=r["data"]))
    for board, res_b in res.items():
        for c, d in res_b["_tx_tables"].items():
            add(board, f"tx_{c}", d["table"])
        for c, d in res_b["lo"]["on"].items():
            add(board, f"lo_pa_on_{c}", d["table"])
        add(board, "lo_pa_off_bound", res_b["lo"]["off"]["table"])
        for c, d in res_b["pll"]["corners"].items():
            add(board, f"pll_{c}", d["table"])
        for path, d in res_b["rx"].items():
            add(board, f"{path}_leakage", d["leakage"]["table"])
            add(board, f"{path}_strong_target", d["strong"]["table"])
    return out


def _clean(o):
    """JSON-ready copy without the per-stage tables (they are in levels.csv); floats rounded."""
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items() if k not in ("table", "_tx_tables")}
    if isinstance(o, (list, tuple)):
        return [_clean(x) for x in o]
    if isinstance(o, float):
        return round(o, 4)
    return o


def run(target_name="default", out_dir: Path | None = None, write=True):
    ts = tgt.load(target_name)
    res = {b: analyse_board(b, ts) for b in CHAINS}
    out_dir = out_dir or (HERE if target_name == "default" else HERE / "build" / target_name)
    summary = dict(target_set=ts["name"], description=tgt.describe(ts), targets={k: v["value"] for k, v in tgt.params(ts).items()},
                   assumed={k: dict(value=v[0], why=v[1]) for k, v in ASSUMED.items()},
                   margin_ok_db=MARGIN_OK_DB, mixer_balun_addback_db=mixer_addback_db(),
                   ambient_c=dict(min=tgt.params(ts)["ambient_min_c"]["value"], max=tgt.params(ts)["ambient_max_c"]["value"],
                                  note="the requirements' ambient; stages.csv holds the rated range and ana-01's local temperature per stage"),
                   boards={b: _clean(r) for b, r in res.items()})
    if write:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "levels.csv").write_text(levels_text(res))
        (out_dir / "level_plan.json").write_text(summary_text(summary))
    return res, summary


def levels_text(res: dict) -> str:
    import io
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=LEVEL_COLUMNS, lineterminator="\n")
    w.writeheader()
    w.writerows(level_rows(res))
    return buf.getvalue()


def summary_text(summary: dict) -> str:
    return json.dumps(summary, indent=1, sort_keys=True) + "\n"


def format_summary(summary: dict) -> str:
    L = [f"level plan, {summary['description']}"]
    for b, r in summary["boards"].items():
        tx, lo, pll, pfd, beat = r["tx"], r["lo"], r["pll"], r["pll_pfd"], r["beat"]
        L.append(f"[{b}] TX at SMA typ {tx['typ_sma_dbm']:.2f} dBm (low {tx['low_sma_dbm']:.2f}, high {tx['high_sma_dbm']:.2f}); "
                 f"target {tx['target_dbm']:g}, shortfall {tx['shortfall_db']:.2f} dB; PA margin to P1dB {tx['pa_margin_p1db_db']}")
        L.append(f"[{b}] LO at the ADL5802 pins PA on: " + ", ".join(f"{k} {v['p_mixer_pins_dbm']:.2f} dBm ({v['status']})"
                                                                   for k, v in lo["on"].items())
                 + f"; PA off bound {lo['off']['p_mixer_pins_dbm']:.2f} dBm ({lo['off']['status']}); overall {lo['status']}")
        L.append(f"[{b}] ADF4158 RFIN: " + ", ".join(f"{k} {v['rfin_dbm']:.2f} dBm ({v['status']})" for k, v in pll["corners"].items()))
        L.append(f"[{b}] PFD {pfd['pfd_hz'] / 1e6:g} MHz vs limit {pfd['limit_hz'] / 1e6:g} MHz: {pfd['status']}")
        for p, d in r["rx"].items():
            c = d["compression"]
            s = d["sensitivity"]
            L.append(f"[{b}] {p}: compression {c['status']} (leak {d['leakage']['p_antenna_dbm']:.2f} dBm, limit "
                     f"{c['limiting']['refdes']} margin {d['leakage']['worst']['margin_db']:.2f} dB); NF to mixer in "
                     f"{d['nf']['to_mixer_input_db']:.2f} dB, with IF and ADC {d['nf']['with_if_amp_and_adc_db']:.2f} dB, "
                     f"as built {d['nf']['as_built_with_folding_db']:.2f} dB; min signal {s['as_built']['min_signal_dbm']:.1f} dBm, "
                     f"max range {s['as_built']['max_range_m']:.0f} m (ideal filter {s['ideal_filter']['max_range_m']:.0f} m)")
        L.append(f"[{b}] beat at the target range {beat['target_max_range']['beat_hz'] / 1e6:g} MHz, output Nyquist "
                 f"{r['if_band']['output_nyquist_hz'] / 1e6:g} MHz: {beat['status']}")
    return "\n".join(L)


def headlines(snap: dict) -> list:
    """The numbers the table of the standard command line shows (2-RX), from level_plan.json."""
    b = snap["boards"]["2rx"]
    tx, lo, pll, pfd = b["tx"], b["lo"], b["pll"], b["pll_pfd"]
    rows = [("TX power at the SMA, typical", round(tx["typ_sma_dbm"], 2), "dBm"),
            ("TX power at the SMA, low corner", round(tx["low_sma_dbm"], 2), "dBm"),
            ("TX power at the SMA, high corner", round(tx["high_sma_dbm"], 2), "dBm"),
            ("PA margin to its 1 dB point, typical", round(tx["pa_margin_p1db_db"]["typ"], 2), "dB"),
            ("PA margin to its 1 dB point, high corner", round(tx["pa_margin_p1db_db"]["high"], 2), "dB")]
    for k in (*CASE_CORNERS, *BOUND_CORNERS):
        rows.append((f"LO at the mixer pins, PA on, {k.replace('_', ' ')}", round(lo["on"][k]["p_mixer_pins_dbm"], 2), "dBm"))
    rows += [("LO at the mixer pins, PA off, upper bound", round(lo["off"]["p_mixer_pins_dbm"], 2), "dBm"),
             ("LO drive, judged at the worst case", lo["status"], "")]
    for k in (*CASE_CORNERS, *BOUND_CORNERS):
        rows.append((f"ADF4158 RFIN level, {k.replace('_', ' ')}", round(pll["corners"][k]["rfin_dbm"], 2), "dBm"))
    for name, d in (("TX at the SMA (level model)", tx), ("LO at the mixer pins", lo), ("ADF4158 RFIN", pll)):
        for case, c in d["three_cases"].items():
            rows.append((f"{name}, {case.replace('_', ' ')} ({c['corner'].replace('_', ' ')}), margin", round(c["margin_db"], 2), "dB"))
    rows += [("ADF4158 RFIN, judged at the worst case", pll["status"], ""),
             ("ADF4158 phase detector, as built", round(pfd["pfd_hz"] / 1e6, 1), "MHz"),
             ("ADF4158 phase detector, limit", round(pfd["limit_hz"] / 1e6, 1), "MHz")]
    return rows


def check(d) -> None:
    """The model's own checks: the corner order of TX and LO, and the running power continuous along every path."""
    res, summary = d
    for board, r in summary["boards"].items():
        tx, lo = r["tx"], r["lo"]
        assert tx["low_sma_dbm"] <= tx["typ_sma_dbm"] <= tx["high_sma_dbm"], board
        assert lo["on"]["low"]["p_mixer_pins_dbm"] <= lo["on"]["typ"]["p_mixer_pins_dbm"] <= lo["on"]["high"]["p_mixer_pins_dbm"], board
    rows = level_rows(res)
    by = {}
    for r in rows:
        by.setdefault((r["board"], r["scenario"]), []).append(r)
    for k, seq in by.items():
        for a, b in zip(seq, seq[1:]):
            if a["p_out_dbm"] != "" and b["p_in_dbm"] != "":
                assert abs(a["p_out_dbm"] - b["p_in_dbm"]) < 0.011, (k, a["stage_id"], b["stage_id"])


def main(argv=None) -> int:
    ap = whatif.parser(__doc__, extra=(("tx_power_dbm", "TX power target, dBm"), ("tx_rx_isolation_db", "isolation of the target set, dB"),
                                       ("max_range_m", "range target, m")))
    ap.add_argument("--targets", default="default", help="target set (analysis/targets/NAME.yaml); another set writes to build/NAME/")
    ap.add_argument("--out", type=Path, default=None, help="output folder (default: this folder, or build/NAME for another set)")
    ap.add_argument("--print", action="store_true", help="print the long summary only; write nothing (as --show)")
    a = ap.parse_args(argv)
    if a.print:
        a.show = True
    out_dir = whatif.data_dir(HERE) if a.targets == "default" and not a.out else (a.out or HERE / "build" / a.targets)
    out_dir = Path(out_dir)
    try:
        res, summary = run(a.targets, write=False)
    except tgt.TargetError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    if a.print:
        print(format_summary(summary))
        return 0
    return whatif.run(a, name="level_plan", here=HERE, build=lambda: (res, summary), check=check, headlines=headlines,
                      files=lambda d: {out_dir / "level_plan.json": summary_text(d[1]), out_dir / "levels.csv": levels_text(d[0])},
                      show=lambda d: print(format_summary(d[1])))


if __name__ == "__main__":
    sys.exit(main())
