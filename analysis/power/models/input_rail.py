"""The 12 V board input: CON2 (PJ-102AH), C64 at the jack, FB11 (MPZ2012S101AT000) and the capacitors of `/power/12V`.

`evaluate()` (PWR-01) gives the `/power/12V` voltage corners with FB11's worst DC drop.

`evaluate_input()` (PWR-07, brd-01 step 7) screens the input:

1. Steady range. The rail at 11.4 V in with the PWR-02 maximum 12 V current through the jack contact and FB11, against the
   least recommended minimum input of a part on the rail; the rail at 12.6 V in with no load, against the least rated voltage
   of a part on it or at the jack.
2. Hot plug and plug-in current (decks sim/hotplug_typ.cir, hotplug_cmin.cir, hotplug_cmax.cir). The adapter is a step to
   the input voltage behind the cable's inductance and resistance into C64; FB11 is TDK's SPICE model; C60-C62, C70, C71
   and C89 sit on the rail. Each ceramic is a charge-state element: its charge q is integrated on a 1 F node and its voltage
   is v(q), the inverse of q(v) = integral of C(v) dv, where C(v) is the part's DC-bias curve (models/output_caps.py), so
   the loss of capacitance with voltage is in the energy balance (a plain capacitor at its 12 V value underestimates the
   peak, one at its 0 V value as well, in the other direction for the current). Three capacitance corners: typical,
   least (tolerance, 70 C, the A-CBIAS loss) for the voltage, most (tolerance) for the current. The cable is not on file:
   it is swept over L 0.5 / 1 / 2 uH and R 0.03 / 0.1 / 0.4 ohm (A-CABLE); the typical case is the central cable at 12.0 V.
   The rail's worst case also takes FB11 as its DC resistance alone (the bead saturates at tens of amperes, A-BEAD).
3. Reversed supply. The adapter's polarity reversed puts minus the input on every pin of the rail (no series diode, no
   P-FET, no fuse in the netlist), against the -0.3 V absolute minimum of the bucks and of U21; the LED D3 (with R25) sees
   the reversed input against its 5 V reverse rating.
4. Ripple current in the input capacitors (deck sim/ripple_12v.cir). Each buck draws its output current during its on-time
   (Iout, duty Vout / Vin, inductor ripple left out: it adds Iripple^2 / 12, under 0.3 % of the RMS here) from the rail;
   the capacitors (at their 12 V derated value, ESR A-CESR) share the AC part, FB11, C64 and the cable carry the DC.
   Typical: typical loads at 12.0 V, the three clocks a third of a period apart; worst: maximum loads at 11.4 V, the
   clocks in phase (they are free-running and pass through phase). The share between capacitors depends on the copper
   between them, which is not modelled (no board geometry in this step): the worst case is therefore the whole AC
   current of the three converters in one capacitor. The self-heating is read from Samsung's "Temperature Rise by
   Ripple Current" curve (I^2 law fitted to it), against the room between the X5R upper temperature, 85 C, and the 70 C
   board ambient (the local temperature is brd-02's).
5. A buck's high-side switch failed short (P20): the input passes to the buck's rail, against the least absolute maximum
   of a supply pin on it (PWR-01 pin rows).

Named assumptions (published in the result): A-CABLE, A-PLUG, A-BEAD, A-RIPPLE; A-CBIAS and A-CESR of models/output_caps.py.
Page numbers are 1-indexed PDF pages of datasheets/files/.
"""
from __future__ import annotations

import math
import pathlib
import re
import sys
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import analysis_kit as AK  # noqa: E402
from analysis._shared import netlist as NL  # noqa: E402
from analysis._shared.parts import lmr51420 as LMR  # noqa: E402
from analysis._shared.parts import passives as PAS  # noqa: E402
from analysis._shared.parts import tps7a49 as TPS  # noqa: E402
from analysis._shared.sim.spice import runner as SIM_RUN  # noqa: E402
from . import output_caps  # noqa: E402
from .common import RAIL_NETS  # noqa: E402

DOM = pathlib.Path(__file__).resolve().parents[1]
SIM_DIR = DOM / "sim"
CACHE_DIR = DOM / "build" / "sim_cache"
BEAD_MOD = ROOT / "datasheets" / "files" / "tdk" / "mpz2012s101at000_p.mod"
BEAD_MOD_REL = "../../../datasheets/files/tdk/mpz2012s101at000_p.mod"
BEAD_SUBCKT = "MPZ2012S101AT000_p"

TABLE = AK.Constants()
c = TABLE.const
CUI = "cui-pj-102ah-datasheet"
SAM = "samsung-cl21a106kaynnne-sheet"
KENTO = "kento-kt-0603-led-datasheet"

# ---- the sheets ---------------------------------------------------------------------------------------------------
CON2_V_RATED = c("pj102ah_rated_v", 24.0, CUI, 1, "rated input voltage 24 Vdc", symbol="rated input voltage")
CON2_I_RATED = c("pj102ah_rated_a", 5.0, CUI, 1, "rated input current 5.0 A (continuous; no pulse rating is given)", symbol="rated input current")
CON2_R_CONTACT = c("pj102ah_contact_ohm", 0.050, CUI, 1, "contact resistance between terminal and mating plug 50 mohm max", symbol="contact resistance")
LMR_VIN_ABS_MIN = c("lmr51420_vin_abs_min_v", -0.3, "ti-lmr51420-datasheet", 4, "Sec. 7.1 Absolute Maximum Ratings: VIN min -0.3 V", symbol="VIN")
TPS_VIN_ABS_MIN = c("tps7a49_vin_abs_min_v", -0.3, "ti-tps7a49-datasheet", 5, "Sec. 6.1 Absolute Maximum Ratings: IN pin to GND min -0.3 V", symbol="IN pin to GND")
LED_VR_MAX = c("kt0603r_vr_max_v", 5.0, KENTO, 3, "Absolute Maximum Ratings: Backward Voltage VR 5 V", symbol="Backward Voltage")
X5R_T_MAX_C = c("cl21a106_x5r_tmax_c", 85.0, SAM, 1, "TCC X5R (EIA class: -55 to +85 C); the sheet's TCC curves end at 85 C", source_kind="derived")
# "Temperature Rise by Ripple Current" (sheet p1), read at 500 dpi from the plot (log axis, the curve centre; +-3 % of I, +-5 % of dT):
# (I Arms, dT C). Both curves follow dT = k I^2 to within 4 %; k is fitted per curve below.
RIPPLE_DT_800K = c("cl21a106_ripple_dt_800k", ((2.19, 4.9), (3.0, 9.4), (4.0, 16.2), (4.37, 19.7)), SAM, 1,
                   "Temperature Rise by Ripple Current, 800 kHz curve, digitised", source_kind="curve")
RIPPLE_DT_400K = c("cl21a106_ripple_dt_400k", ((2.12, 5.0), (3.0, 10.2), (4.13, 20.0)), SAM, 1,
                   "Temperature Rise by Ripple Current, 400 kHz curve, digitised", source_kind="curve")

# ---- the named assumptions ----------------------------------------------------------------------------------------
CABLE_L_H = (0.5e-6, 1.0e-6, 2.0e-6)          # A-CABLE
CABLE_R_OHM = (0.03, 0.1, 0.4)
CABLE_CENTRAL = (1.0e-6, 0.1)
PLUG_EDGE_S = 100e-9                            # A-PLUG
T_HOTPLUG_S = 200e-6
RAIL_CAPS = ("C60", "C61", "C62", "C70", "C71", "C89")
JACK_CAP = "C64"
ASSUMPTIONS = [
    {"id": "A-CABLE", "what": "adapter lead and jack contact: L 0.5 / 1 / 2 uH and R 0.03 / 0.1 / 0.4 ohm, swept (central 1 uH, 0.1 ohm)",
     "why": "no adapter is named and its lead is not measured (P22); 0.5 to 1 uH per metre of a two-wire lead, 1 to 2 m, and 0.03 ohm "
            "(short heavy lead and the 50 mohm-max jack contact at its best) to 0.4 ohm (2 m of 26 AWG pair) cover the usual leads"},
    {"id": "A-PLUG", "what": "the adapter is an ideal step to the input voltage with a 100 ns edge (its own output capacitance holds it; no bounce)",
     "why": "the adapter's output impedance is not known; a stiff source gives the largest ring"},
    {"id": "A-BEAD", "what": "FB11 as TDK's precision SPICE model (25 C, 0 A bias, small signal); the rail's worst case also with FB11 as 20 mohm alone",
     "why": "at tens of amperes the ferrite saturates and its impedance falls towards its DC resistance; the model does not show it"},
    {"id": "A-RIPPLE", "what": "the capacitor's self-heating from the sheet's 800 kHz curve (typical) and 400 kHz curve (worst), dT = k I^2",
     "why": "the sheet has no 1.1 MHz curve; from 400 to 800 kHz the heating falls, so 800 kHz is the nearer and 400 kHz the higher; "
            "the pulse current's harmonics above 1.1 MHz meet a higher ESR, which the curves do not show"},
]


def evaluate(
    nl: NL.Netlist,
    *,
    vin_nom_v: float,
    vin_min_v: float,
    vin_max_v: float,
    i12_max_a: float,
) -> dict[str, Any]:
    """Evaluate `/power/12V` voltage corners including `FB11` worst-case DC drop."""
    fb11_drop_max = i12_max_a * PAS.FB11_DCR_MAX_OHM
    wc_case = {
        "nom": round(vin_nom_v, 6),
        "min": round(vin_min_v - fb11_drop_max, 6),
        "max": round(vin_max_v, 6),
    }
    return {
        "rail": "12V",
        "net": RAIL_NETS["12V"],
        "source": "FB11",
        "mpn": nl.comps["FB11"]["mpn"],
        "topology": "input_bead",
        "placeholder": False,
        "ripple_pp_v": 0.0,
        "cases": {
            "typ": {"nom": round(vin_nom_v, 6), "min": round(vin_nom_v, 6), "max": round(vin_nom_v, 6)},
            "ambient": dict(wc_case),
            "rated_bound": dict(wc_case),
        },
        "fb11_drop_max_v": round(fb11_drop_max, 6),
        "validity_range": f"REQ-06 {vin_min_v:.1f}..{vin_max_v:.1f} V at J1; FB11 drop uses {i12_max_a:.3f} A max placeholder (P12)",
    }


# ------------------------------------------------------------------------------------------------- the input network
def check_network(nl: NL.Netlist) -> dict[str, str]:
    """The input network this model is written for, read from the netlist; raises if the board differs."""
    jack = nl.byref["CON2"]["1"]
    rail = RAIL_NETS["12V"]
    fb = nl.byref["FB11"]
    if set(fb.values()) != {jack, rail}:
        raise RuntimeError(f"FB11 is not between the jack net {jack} and {rail}: {fb}")
    caps_j = sorted(r for r, _p in nl.nets[jack] if re.fullmatch(r"C\d+", r) and nl.value(r).upper() != "DNP")
    caps_r = sorted(r for r, _p in nl.nets[rail] if re.fullmatch(r"C\d+", r) and nl.value(r).upper() != "DNP")
    if caps_j != [JACK_CAP] or caps_r != sorted(RAIL_CAPS):
        raise RuntimeError(f"input capacitors differ from the model: jack {caps_j}, rail {caps_r}")
    for ref in (JACK_CAP, *RAIL_CAPS):
        if set(nl.byref[ref].values()) - {jack, rail} != {"GND"}:
            raise RuntimeError(f"{ref} is not a capacitor to ground")
    others = sorted({r for r, _p in nl.nets[rail]} - set(RAIL_CAPS) - {"FB11"})
    return {"jack": jack, "rail": rail, "others": ",".join(others)}


def cap_curve(nl: NL.Netlist, ref: str, corner: str, v: float) -> float:
    """Capacitance (F) of `ref` at DC bias v for corner typ / min / max (models/output_caps.py rules)."""
    return output_caps.part_capacitance(nl.comps[ref]["mpn"], NL.farads(nl.value(ref)), abs(v))[corner]


def input_capacitance(nl: NL.Netlist, *, vin_min_v: float, vin_nom_v: float, vin_max_v: float) -> dict[str, Any]:
    """Derated capacitance and ESR of the 12 V input capacitors (published as `input_capacitance`).

    Typical: each part at the nominal input, its DC-bias value. Minimum: the part's minimum (tolerance, temperature, bias
    loss) at the highest input (most bias). Maximum: the part's maximum at the lowest input (least bias). The rule of each
    corner is `output_caps.part_capacitance`. The rail group is the capacitors on /power/12V behind FB11 (they see the
    buck input pulses), the jack group is C64 ahead of FB11. ESR is the single CL21A106 value at 100 kHz (A-CESR) over
    the number of parts of 1 uF or more, with no spread, so min, typ and max ESR are equal."""
    def group(refs: tuple[str, ...]) -> dict[str, Any]:
        tot = {"min_f": 0.0, "typ_f": 0.0, "max_f": 0.0, "nom_f": 0.0}
        n_bulk = 0
        parts = []
        for ref in refs:
            cn = NL.farads(nl.value(ref))
            mn, ty, mx = (cap_curve(nl, ref, k, v) for k, v in (("min", vin_max_v), ("typ", vin_nom_v), ("max", vin_min_v)))
            tot["min_f"] += mn
            tot["typ_f"] += ty
            tot["max_f"] += mx
            tot["nom_f"] += cn
            n_bulk += cn >= 1e-6
            parts.append({"ref": ref, "nominal_uf": round(cn * 1e6, 4), "min_uf": round(mn * 1e6, 4), "typ_uf": round(ty * 1e6, 4),
                          "max_uf": round(mx * 1e6, 4)})
        return {**tot, "esr_ohm": output_caps.ESR_100K_OHM / max(n_bulk, 1), "n_bulk": n_bulk, "parts": parts}

    return {"rail": group(RAIL_CAPS), "jack": group((JACK_CAP,)),
            "bias_v": {"min": vin_max_v, "typ": vin_nom_v, "max": vin_min_v}}


V_GRID = [0.25 * i for i in range(0, 241)]       # 0 to 60 V


def charge_table(nl: NL.Netlist, ref: str, corner: str) -> list[tuple[float, float]]:
    """(q, v) points of q(v) = integral of C(v) dv, trapezoid on a 0.25 V grid, odd about zero."""
    pts = [(0.0, 0.0)]
    q = 0.0
    for v0, v1 in zip(V_GRID, V_GRID[1:]):
        q += 0.5 * (cap_curve(nl, ref, corner, v0) + cap_curve(nl, ref, corner, v1)) * (v1 - v0)
        pts.append((q, v1))
    neg = [(-qq, -vv) for qq, vv in reversed(pts[1:])]
    return neg + pts


def _g(x: float) -> str:
    return f"{x:.6g}"


def _qcap_subckt(name: str, table: list[tuple[float, float]], esr: float) -> list[str]:
    """A charge-state capacitor: the current into pin p charges a 1 uF node q (so V(q) is the charge in uC); the pin
    voltage is v(q) through the table. ESR in series."""
    pairs = [f"{_g(q * 1e6)},{_g(v)}" for q, v in table]
    lines = [f".subckt {name} p", f"Resr p c {_g(esr)}", "Vs c x 0", "Fq 0 q Vs 1", "Cq q 0 1u"]
    body = "Ex x 0 vol='pwl(V(q), " + ", ".join(pairs) + ")'"
    # ngspice continuation lines of at most about 100 characters
    chunks, cur = [], ""
    for tok in body.split(" "):
        if len(cur) + len(tok) > 100 and cur:
            chunks.append(cur)
            cur = "+ " + tok
        else:
            cur = f"{cur} {tok}" if cur else tok
    chunks.append(cur)
    return lines + chunks + [".ends"]


def hotplug_deck(nl: NL.Netlist, corner: str, vin: float, cables: list[tuple[float, float]], bead_path: str,
                 *, dcr_variant: bool) -> tuple[str, list[str]]:
    """One deck with one independent circuit per cable (index k); with dcr_variant, each cable also with FB11 as its DCR."""
    subs: dict[str, list[str]] = {}
    tag_of: dict[str, str] = {}
    for ref in (JACK_CAP, *RAIL_CAPS):
        name = f"QC_{nl.comps[ref]['mpn']}_{corner}"          # one table per part number and corner
        if name not in subs:
            esr = output_caps.ESR_100K_OHM if NL.farads(nl.value(ref)) >= 1e-6 else 0.0
            subs[name] = _qcap_subckt(name, charge_table(nl, ref, corner), esr)
        tag_of[ref] = name
    out = [f"* 12 V hot plug, capacitance corner '{corner}', adapter step to {vin:g} V; one circuit per cable (k)",
           "* generated by analysis/power/models/input_rail.py. Vk the adapter (A-PLUG), Lk Rk the lead and jack contact (A-CABLE),",
           f"* {JACK_CAP} at the jack (CON2 pin 1), FB11 TDK precision model, {', '.join(RAIL_CAPS)} on /power/12V;",
           "* each capacitor a charge table of its DC-bias curve (models/output_caps.py, corner as named)",
           f".include {bead_path}"]
    for s in subs.values():
        out += s
    meas = []
    variants = [("", False)] + ([("d", True)] if dcr_variant else [])
    k = 0
    for (lc, rc) in cables:
        for vt, dcr in variants:
            n = f"{k}{vt}"
            out += [f"* circuit {n}: L {lc * 1e6:g} uH, R {rc:g} ohm" + (", FB11 as 20 mohm" if dcr else ""),
                    f"V{n} s{n} 0 PULSE(0 {_g(vin)} 1u {_g(PLUG_EDGE_S)} {_g(PLUG_EDGE_S)} 1 2)",
                    f"L{n} s{n} a{n} {_g(lc)}", f"R{n} a{n} j{n} {_g(rc)}",
                    f"X{JACK_CAP}_{n} j{n} {tag_of[JACK_CAP]}", f"Vfb{n} j{n} b{n} 0"]
            out.append(f"RFB11_{n} b{n} r{n} {_g(PAS.FB11_DCR_MAX_OHM)}" if dcr else f"XFB11_{n} b{n} r{n} {BEAD_SUBCKT}")
            out += [f"X{ref}_{n} r{n} {tag_of[ref]}" for ref in RAIL_CAPS]
            meas += [f"meas tran vj{n} max v(j{n})", f"meas tran vr{n} max v(r{n})", f"meas tran ic{n} max i(L{n})",
                     f"meas tran if{n} max i(Vfb{n})"]
        k += 1
    out += [".options reltol=1e-4 abstol=1e-9", ".control", "set noaskquit", f"tran 5n {_g(T_HOTPLUG_S)} 0 20n", *meas, ".endc", ".end"]
    return "\n".join(out) + "\n", [f"{k}" for k in range(len(cables))]


def _run(deck: str) -> dict[str, float]:
    return SIM_RUN.run_ngspice_op(deck, cwd=SIM_DIR, cache_dir=CACHE_DIR, extra_files=[BEAD_MOD], timeout=240.0)["nodes"]


# ------------------------------------------------------------------------------------------------------- ripple
def buck_pulses(buck_ops: dict[str, dict[str, Any]], vin: float, load: str) -> list[dict[str, Any]]:
    """Input current pulse of each buck: amplitude Iout during the on-time D T, D = Vout / Vin."""
    out = []
    for rail, o in buck_ops.items():
        i = o["i_out_typ_a"] if load == "typ" else o["i_out_max_a"]
        vo = o["vout_nom_v"] if load == "typ" else o["vout_max_v"]
        d = vo / vin
        out.append({"rail": rail, "ref": o["ref"], "i_a": i, "duty": d, "vout_v": vo, "ac_rms_a": i * math.sqrt(d * (1 - d))})
    return out


def ripple_deck(nl: NL.Netlist, cases: dict[str, dict[str, Any]], bead_path: str, fsw: float) -> str:
    """Linear AC deck: the bucks as periodic current pulses on /power/12V, each capacitor at its 12 V derated value with its ESR."""
    T = 1.0 / fsw
    lc, rc = CABLE_CENTRAL
    out = [f"* ripple current of the 12 V input capacitors: three LMR51420 input pulses at {fsw / 1e6:g} MHz on /power/12V",
           "* generated by analysis/power/models/input_rail.py. Each Bxx draws Iout during D T (D = Vout / Vin) after 2 us of its average",
           "* (so the lead and FB11 start at their DC current); each capacitor its typical value at the bias (models/output_caps.py) and ESR",
           f".include {bead_path}"]
    meas = []
    t0 = 2e-6
    t_stop = t0 + 120 * T
    w0, w1 = t_stop - 40 * T, t_stop
    for tag, cs in cases.items():
        vin = cs["vin_v"]
        out += [f"* case {tag}: {vin:g} V, phases " + ", ".join(f"{p['ref']} {p['phase']:.3f} T" for p in cs["pulses"]),
                f"V{tag} s{tag} 0 {_g(vin)}", f"L{tag} s{tag} a{tag} {_g(lc)}", f"R{tag} a{tag} j{tag} {_g(rc)}",
                f"C{JACK_CAP}{tag} j{tag} m{JACK_CAP}{tag} {_g(cap_curve(nl, JACK_CAP, 'typ', vin))}",
                f"R{JACK_CAP}{tag} m{JACK_CAP}{tag} 0 {_g(output_caps.ESR_100K_OHM)}",
                f"XFB11{tag} j{tag} r{tag} {BEAD_SUBCKT}"]
        for ref in RAIL_CAPS:
            cv = cap_curve(nl, ref, "typ", vin)
            out += [f"Vs{ref}{tag} r{tag} n{ref}{tag} 0", f"C{ref}{tag} n{ref}{tag} m{ref}{tag} {_g(cv)}",
                    f"R{ref}{tag} m{ref}{tag} 0 {_g(output_caps.ESR_100K_OHM)}"]
            meas.append(f"meas tran rms{ref.lower()}{tag} RMS i(Vs{ref}{tag}) from={_g(w0)} to={_g(w1)}")
        out.append(f"Vbk{tag} r{tag} q{tag} 0")
        for p in cs["pulses"]:
            ph = p["phase"] * T
            x = f"(time-{_g(t0 + ph)})/{_g(T)}"
            avg = p["i_a"] * p["duty"]
            out.append(f"B{p['ref']}{tag} q{tag} 0 I = time < {_g(t0 + ph)} ? {_g(avg)} : "
                       f"(({x} - floor({x})) < {_g(p['duty'])} ? {_g(p['i_a'])} : 0)")
        meas += [f"meas tran rmsbk{tag} RMS i(Vbk{tag}) from={_g(w0)} to={_g(w1)}",
                 f"meas tran avgbk{tag} AVG i(Vbk{tag}) from={_g(w0)} to={_g(w1)}",
                 f"meas tran rmsfb{tag} RMS i(L{tag}) from={_g(w0)} to={_g(w1)}",
                 f"meas tran avgfb{tag} AVG i(L{tag}) from={_g(w0)} to={_g(w1)}"]
    out += [".control", "set noaskquit", f"tran 1n {_g(t_stop)} 0 2n", *meas, ".endc", ".end"]
    return "\n".join(out) + "\n"


def dt_k(curve: tuple[tuple[float, float], ...]) -> float:
    """Least-squares k of dT = k I^2 through the digitised points."""
    return sum(dt * i * i for i, dt in curve) / sum(i ** 4 for i, _dt in curve)


# ------------------------------------------------------------------------------------------------------ evaluate
def evaluate_input(nl: NL.Netlist, loadres: dict[str, Any], buck_ops: dict[str, dict[str, Any]], pin_rows: list[dict[str, Any]], *,
                   vin_min_v: float, vin_nom_v: float, vin_max_v: float, amb_max_c: float, write_files: bool = False) -> dict[str, Any]:
    """PWR-07: steady range, hot plug, plug-in current, reversed supply, input-capacitor ripple; P20 high-side fault."""
    netw = check_network(nl)
    bead_abs = BEAD_MOD.resolve().as_posix()
    files: dict[pathlib.Path, str] = {}
    out: dict[str, Any] = {"network": netw, "assumptions": ASSUMPTIONS}
    out["capacitance"] = input_capacitance(nl, vin_min_v=vin_min_v, vin_nom_v=vin_nom_v, vin_max_v=vin_max_v)

    # (1) steady range
    i_typ, i_max = loadres["rails"]["12V"]["typ_a"], loadres["rails"]["12V"]["max_a"]
    r_path = CON2_R_CONTACT + PAS.FB11_DCR_MAX_OHM
    rec_min = max(LMR.VIN_REC_MIN_V, TPS.VIN_REC_MIN_V)
    rated = {"CON2 (PJ-102AH rated input voltage, p1)": CON2_V_RATED,
             "C60-C62, C64, C70, C71 (CL21A106KAYNNNE 25 V)": output_caps.CAP_PARTS["CL21A106KAYNNNE"]["v"],
             "C89 (CL10A105KB8NNNC 50 V)": output_caps.CAP_PARTS["CL10A105KB8NNNC"]["v"],
             "U21 (TPS7A49 IN recommended maximum, p5)": TPS.VIN_REC_MAX_V,
             "U17-U19 (LMR51420 VIN recommended maximum, p4)": LMR.VIN_REC_MAX_V}
    least_name = min(rated, key=rated.get)
    out["steady"] = {"i_typ_a": i_typ, "i_max_a": i_max, "r_path_ohm": r_path,
                     "v_min_typ_v": vin_nom_v - i_typ * r_path, "v_min_worst_v": vin_min_v - i_max * r_path, "rec_min_v": rec_min,
                     "v_max_typ_v": vin_nom_v, "v_max_worst_v": vin_max_v, "rated": rated, "least_rated": least_name,
                     "least_rated_v": rated[least_name]}

    # (2) hot plug, three capacitance corners over the cable grid
    cables = [(lc, rc) for lc in CABLE_L_H for rc in CABLE_R_OHM]
    hp: dict[str, Any] = {"cables": [{"l_uh": lc * 1e6, "r_ohm": rc} for lc, rc in cables], "corners": {}}
    for corner, vin, dcr in (("typ", vin_nom_v, False), ("min", vin_max_v, True), ("max", vin_max_v, False)):
        name = {"typ": "hotplug_typ", "min": "hotplug_cmin", "max": "hotplug_cmax"}[corner]
        files[SIM_DIR / f"{name}.cir"] = hotplug_deck(nl, corner, vin, cables, BEAD_MOD_REL, dcr_variant=dcr)[0]
        r = _run(hotplug_deck(nl, corner, vin, cables, bead_abs, dcr_variant=dcr)[0])
        res = []
        for k, (lc, rc) in enumerate(cables):
            row = {"l_uh": lc * 1e6, "r_ohm": rc, "jack_v": r[f"vj{k}"], "rail_v": r[f"vr{k}"], "cable_a": r[f"ic{k}"], "fb11_a": r[f"if{k}"]}
            if dcr:
                row.update({"rail_dcr_v": r[f"vr{k}d"], "jack_dcr_v": r[f"vj{k}d"], "cable_dcr_a": r[f"ic{k}d"]})
            res.append(row)
        hp["corners"][corner] = {"vin_v": vin, "deck": f"sim/{name}.cir", "results": res}
    typ_c = next(x for x in hp["corners"]["typ"]["results"] if (x["l_uh"], x["r_ohm"]) == (CABLE_CENTRAL[0] * 1e6, CABLE_CENTRAL[1]))

    def _cab(x: dict[str, Any]) -> str:
        return f"L {x['l_uh']:g} uH, R {x['r_ohm']:g} ohm"

    cmin = hp["corners"]["min"]["results"]
    cmax = hp["corners"]["max"]["results"]
    jw = max(cmin, key=lambda x: x["jack_v"])
    rw_b = max(cmin, key=lambda x: x["rail_v"])
    rw_d = max(cmin, key=lambda x: x["rail_dcr_v"])
    cw = max(cmax, key=lambda x: x["cable_a"])
    fw = max(cmax, key=lambda x: x["fb11_a"])
    jl = min(cmin, key=lambda x: x["jack_v"])
    over24 = [x for x in cmin if x["jack_v"] > CON2_V_RATED]
    hp["summary"] = {
        "jack_typ_v": typ_c["jack_v"], "jack_worst_v": jw["jack_v"], "jack_worst_cable": _cab(jw), "jack_least_v": jl["jack_v"], "jack_least_cable": _cab(jl),
        "rail_typ_v": typ_c["rail_v"], "rail_worst_v": max(rw_b["rail_v"], rw_d["rail_dcr_v"]),
        "rail_worst_bead_v": rw_b["rail_v"], "rail_worst_bead_cable": _cab(rw_b),
        "rail_worst_dcr_v": rw_d["rail_dcr_v"], "rail_worst_dcr_cable": _cab(rw_d),
        "rail_worst_is_dcr": rw_d["rail_dcr_v"] > rw_b["rail_v"],
        "cable_typ_a": typ_c["cable_a"], "cable_worst_a": cw["cable_a"], "cable_worst_cable": _cab(cw),
        "fb11_typ_a": typ_c["fb11_a"], "fb11_worst_a": fw["fb11_a"], "fb11_worst_cable": _cab(fw),
        "n_over_jack_rating": len(over24), "n_cables": len(cmin),
        "jack_limit_v": CON2_V_RATED, "rail_limit_v": min(output_caps.CAP_PARTS["CL21A106KAYNNNE"]["v"], output_caps.CAP_PARTS["CL10A105KB8NNNC"]["v"],
                                                           TPS.VIN_ABS_MAX_V, LMR.VIN_ABS_MAX_V),
        "con2_limit_a": CON2_I_RATED, "fb11_limit_a": PAS.FB11_I_RATED_85C_A,
    }
    out["hotplug"] = hp

    # (3) reversed supply
    out["reverse"] = {"typ_v": -vin_nom_v, "worst_v": -vin_max_v, "abs_min_v": max(LMR_VIN_ABS_MIN, TPS_VIN_ABS_MIN),
                      "parts": ["U17", "U18", "U19", "U21"], "led": "D3", "led_r": "R25", "led_vr_max_v": LED_VR_MAX,
                      "led_rev_typ_v": vin_nom_v, "led_rev_worst_v": vin_max_v}

    # (4) ripple current in the input capacitors
    fsw = LMR.FSW_TYP_HZ
    cases = {"t": {"vin_v": vin_nom_v, "pulses": buck_pulses(buck_ops, vin_nom_v, "typ")},
             "w": {"vin_v": vin_min_v, "pulses": buck_pulses(buck_ops, vin_min_v, "max")}}
    for i, p in enumerate(cases["t"]["pulses"]):
        p["phase"] = i / 3.0
    for p in cases["w"]["pulses"]:
        p["phase"] = 0.0
    files[SIM_DIR / "ripple_12v.cir"] = ripple_deck(nl, cases, BEAD_MOD_REL, fsw)
    r = _run(ripple_deck(nl, cases, bead_abs, fsw))
    k_typ, k_worst = dt_k(RIPPLE_DT_800K), dt_k(RIPPLE_DT_400K)
    rip: dict[str, Any] = {"fsw_hz": fsw, "k_typ": k_typ, "k_worst": k_worst, "cases": {}}
    for tag, cs in cases.items():
        caps = {ref: r[f"rms{ref.lower()}{tag}"] for ref in RAIL_CAPS}
        tot_ac = math.sqrt(max(r[f"rmsbk{tag}"] ** 2 - r[f"avgbk{tag}"] ** 2, 0.0))
        up_ac = math.sqrt(max(r[f"rmsfb{tag}"] ** 2 - r[f"avgfb{tag}"] ** 2, 0.0))
        big = max(caps, key=caps.get)
        rip["cases"][tag] = {"vin_v": cs["vin_v"], "pulses": cs["pulses"], "caps_rms_a": caps, "total_ac_rms_a": tot_ac, "avg_a": r[f"avgbk{tag}"],
                             "upstream_ac_rms_a": up_ac, "largest_cap": big, "largest_cap_rms_a": caps[big]}
    t, w = rip["cases"]["t"], rip["cases"]["w"]
    rip["typ_dt_c"] = k_typ * t["largest_cap_rms_a"] ** 2
    rip["worst_dt_c"] = k_worst * w["total_ac_rms_a"] ** 2
    rip["worst_shared_dt_c"] = k_worst * w["largest_cap_rms_a"] ** 2
    rip["limit_dt_c"] = X5R_T_MAX_C - amb_max_c
    rip["amb_max_c"] = amb_max_c
    out["ripple"] = rip

    # (5) high-side switch failed short (P20)
    faults = {}
    for rail, o in buck_ops.items():
        pins = [p for p in pin_rows if p["rail"] == rail and p.get("abs_max_v") is not None]
        least = min(pins, key=lambda p: p["abs_max_v"])
        faults[rail] = {"ref": o["ref"], "rail": rail, "typ_v": vin_nom_v, "worst_v": vin_max_v, "limit_v": least["abs_max_v"],
                        "least_pin": least["id"], "least_ref": least["ref"], "least_sheet": least.get("sheet"), "least_page": least.get("abs_page"),
                        "n_pins": len(pins), "pins_over": sorted(p["id"] for p in pins if p["abs_max_v"] < vin_max_v)}
    out["hs_fault"] = faults

    if write_files:
        SIM_DIR.mkdir(parents=True, exist_ok=True)
        for pth, txt in files.items():
            if not pth.is_file() or pth.read_text() != txt:
                pth.write_text(txt)
    out["decks"] = sorted(str(p_.relative_to(DOM)) for p_ in files)
    return out
