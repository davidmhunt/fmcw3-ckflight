"""RFC-01 and RFC-03 (and the LO level of RFC-04): the TX path and the PLL arm as one S-parameter network (`brd-04` step 4).

    VCO U10 (source: its 50 ohm level, output return loss 6 dB at an unknown phase)
      -> star splitter R9, R11, R12 (3 x 16.9 ohm, a 3-port S matrix)
         arm 2 (TX): pad U12 (YAT-3A+, behavioural: attenuation and VSWR from its sheet, R24) -> DC block C300 -> line (layout) ->
                     PA U14 (its Touchstone file, gain moved to the case) -> line (layout) -> coupler Z1 (EM four-port, ports 3 and 4 terminated)
                     -> line -> SMA U15 (matched 50 ohm load)
         arm 3 (PLL): DC block C11 -> line (layout) -> U1 RFINA (impedance unpublished: R10; a reflection of unknown phase)

The wave solved at the splitter is exact (no "matched" shortcut): every arm's input reflection loads the splitter, so the PLL pin's
unknown reflection moves the TX power (R5). The unknown reflections are the VCO's, the two ports of the pad U12, U1 RFINA, and the
load Z1's coupled port sees (the pad U3 and, behind it, the mixer LO port). Each has a magnitude (typical, extreme) and a phase;
`gen_phase_search` searches the phases on the FINAL quantity (power at the SMA, at the pin, ...) for the minimum and the maximum.

Three kinds of number, kept apart (the directive's "typical spread" and "all-extremes corner"):
  nominal      datasheet typical values, every unknown reflection matched, typical vented case, 5.8 GHz
  typ spread   typical values and the typical reflection magnitudes (VCO RL 6 dB, pad VSWR 1.2) at every phase, typical vented case, band
  corner       sheet minima (maxima) of every stage together, extreme reflection magnitudes at their worst phase, hot (cold) corner, band

Thermal: tables are read at the local temperature clamped into the range the sheet characterises (`common.eval_t`); a part beyond it is
read at the edge and flagged (T9, P9). The vendor PA file is a 25 C measurement; its gain is moved by the datasheet's gain-against-
temperature curve (read from the graph, `PA_GAIN_T_DS`), so `gain_t` is a graph reading, not a vendor file.

The coupler Z1 comes from the EM cache (`sim/coupler_z1.py`, results in `sim/em/`). Without it every quantity that needs Z1 is None
and the rows say "EM run not cached"; the PA-output plane is still evaluated (Z1 replaced by nothing, the plane is before it).
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from analysis.rf_chain import inputs as IN
from analysis.rf_chain.models import common as C

VCO, PAD, PA, PAT, ADF = "adi-hmc431lp4-datasheet", "minicircuits-yat-3a-datasheet", "qorvo-qpa9501-datasheet", "pat1220-attenuator-datasheet", "adi-adf4158-datasheet"
PA_FILE = "datasheets/files/qorvo/qpa9501.s2p"
FILE_ATT_NOTE = "vendor file 2015 (25 C); datasheet typ 32 dB at 5.8 GHz"

# ---- datasheet values ----
VCO_P_TYP = C.Ds(2.0, VCO, 1, "Electrical Specifications: Power Output typ +2 dBm (Vcc 3 V, 25 C)")
VCO_P_MIN = C.Ds(-1.0, VCO, 1, "Electrical Specifications: Power Output min -1 dBm (no maximum is published, R17)")
VCO_RL = C.Ds(6.0, VCO, 1, "Electrical Specifications: Output Return Loss 6 dB (typ only)")
# source_kind: curve. HMC431LP4 PDF p2 (printed 11-85), 'Output Power vs. Tuning Voltage, Vcc=+3V', page rendered and read at Vtune 3 to 4 V (5.8 GHz is at
# about 3.8 V, the frequency graph above it): 25 C 2.5 dBm, 85 C 2.35 to 2.45 dBm, -40 C overlies the 25 C line. Delta re 25 C, +-0.2 dB.
VCO_P_T_DS = {-40.0: C.Ds(0.0, VCO, 2, "Output Power vs. Tuning Voltage, -40 C dotted line on the 25 C line at Vtune 3-4 V, delta re 25 C, +-0.2 dB", "curve"),
              25.0: C.Ds(0.0, VCO, 2, "Output Power vs. Tuning Voltage, 25 C solid line about +2.5 dBm (reference)", "curve"),
              85.0: C.Ds(-0.2, VCO, 2, "Output Power vs. Tuning Voltage, 85 C dashed line 0.1 to 0.2 dB below the 25 C line at Vtune 3-4 V, +-0.2 dB", "curve")}
VCO_P_T = {k: d.value for k, d in VCO_P_T_DS.items()}
VCO_T_RANGE = (-40.0, 85.0)                                          # p2 graph temperatures
PAD_ATT = {"typ": C.Ds(2.98, PAD, 2, "Electrical Specifications 5-15 GHz: attenuation typ 2.98 dB"), "gmin": C.Ds(3.5, PAD, 2, "attenuation max 3.5 dB (lowest gain)"),
           "gmax": C.Ds(2.5, PAD, 2, "attenuation min 2.5 dB (highest gain)")}
PAD_VSWR = {"typ": C.Ds(1.2, PAD, 2, "VSWR 5-15 GHz typ 1.20"), "max": C.Ds(1.7, PAD, 2, "VSWR 5-15 GHz max 1.7")}
PAD_T_RANGE = (-40.0, 85.0)                                           # Mini-Circuits rating (p1 operating temperature)
PA_GAIN_TYP, PA_GAIN_MIN, PA_GAIN_MAX = (C.Ds(32.0, PA, 2, "Small Signal Gain at 5800 MHz typ 32 dB"), C.Ds(29.5, PA, 2, "Small Signal Gain at 5800 MHz min 29.5 dB"),
                                         C.Ds(36.0, PA, 2, "Small Signal Gain at 5800 MHz max 36 dB"))
# source_kind: curve. QPA9501 PDF p5 'Wideband Gain vs. Frequency' (VCC 5.0 V, PA_EN 3.0 V), page rendered at 400 dpi, read at 5.8 GHz, +-0.2 dB; the curves stop at 85 C.
PA_GAIN_T_DS = {-40.0: C.Ds(33.9, PA, 5, "Wideband Gain vs. Frequency, -40 C (blue dotted) at 5.8 GHz, +-0.2 dB", "curve"),
                25.0: C.Ds(31.6, PA, 5, "Wideband Gain vs. Frequency, +25 C (black) at 5.8 GHz, +-0.2 dB", "curve"),
                85.0: C.Ds(29.1, PA, 5, "Wideband Gain vs. Frequency, +85 C (red dashed) at 5.8 GHz, +-0.2 dB", "curve")}
PA_GAIN_T = {k: d.value for k, d in PA_GAIN_T_DS.items()}
PA_T_RANGE = (-40.0, 85.0)
# P1dB is the compression point, not saturation: Psat is above it and not published (R17), so a PA output held at P1dB is an ESTIMATE of the high case, not a bound.
PA_P1DB = {"typ": C.Ds(33.0, PA, 2, "P1dB at 5800 MHz typ +33 dBm"), "min": C.Ds(29.5, PA, 2, "P1dB at 5800 MHz min +29.5 dBm")}
PA_TAMB_MAX = C.Ds(105.0, PA, 2, "Recommended Operating Conditions: TAMB max +105 C")
DCB_LOSS = {"typ": 0.1, "worst": 0.2}                                 # dB, ASSUMED (no S-parameter file for the 0402 C0G blocks; R24)
R_STAR = (16.9, 0.01)                                                 # ohm, tolerance (netlist R9, R11, R12; 1 % from the MPN code 0402WGF169JTCE)
PLL_IN = {"min": C.Ds(-10.0, ADF, 4, "Table 1 RF Input Frequency (RFIN) 0.5 to 6.1 GHz: -10 dBm minimum"), "max": C.Ds(0.0, ADF, 4, "Table 1: 0 dBm maximum")}
PAT_ATT = {"typ": C.Ds(6.0, PAT, 1, "PAT1220 6 dB"), "tol": C.Ds(0.3, PAT, 1, "attenuation tolerance +-0.3 dB")}
PAT_VSWR_MAX = C.Ds(1.3, PAT, 1, "VSWR < 1.3")
MIX_LO = {"min": C.Ds(-10.0, "adi-adl5802-datasheet", 3, "Table 1 LO Power -10 dBm min"), "max": C.Ds(10.0, "adi-adl5802-datasheet", 3, "Table 1 LO Power +10 dBm max"),
          "typ": C.Ds(0.0, "adi-adl5802-datasheet", 3, "Table 1 LO Power 0 dBm typ")}
# LO balun U26 (Johanson 5400BL15B0050001E, legacy 5400BL15B050): its loss is NOT subtracted. ADL5802 p4 footnote 16 (Power Conversion Gain, fRF = 5500 MHz column) says the figures
# include "RF and LO port transformers (5400BL15B050), and PCB loss", and the p3 Table 1 LO Power -10/0/+10 dBm is the level at the unbalanced input of that transformer, the
# board's own LO connection (the sheet gives no separate LO reference plane: stated assumption, brd-04 review round 1 A4b). The LO level is therefore compared at U26's input.
BALUN = "johanson-5400bl15b0050001e-datasheet"


REQ04_MIN_DBM = 24.4                                                 # spec/targets.yaml tx_power_dbm (REQ-04)


def gam_from_vswr(v: float) -> float:
    return (v - 1) / (v + 1)


# ---------------------------------------------------------------------------------------------------- the EM coupler
def z1_cache(mesh: str | None = None) -> dict | None:
    """{'S': {f_ghz: 4x4}, 'mesh': 'finest'|'fine'|'coarse', 'settled': ...} from the EM cache, or None (the row then says 'EM run not cached')."""
    try:
        from analysis.rf_chain.sim import coupler_z1 as Z
        res = Z.results()
    except Exception:       # openEMS image or board unreadable: treat as not cached
        return None
    if not res:
        return None
    mesh, r = (mesh, res[mesh]) if mesh else Z.best(res)
    S = Z.s_matrix(r)
    f = np.array(r["f_hz"]) / 1e9
    out = {g: np.array([[np.interp(g, f, S[:, i, j].real) + 1j * np.interp(g, f, S[:, i, j].imag) for j in range(4)] for i in range(4)]) for g in C.BAND_GHZ}
    return {"S": out, "mesh": mesh, "settled": Z.settled(res) if len(res) >= 2 else None, "module": Z}


_PA = {}


def pa_s2p() -> tuple[np.ndarray, np.ndarray]:
    if "f" not in _PA:
        _PA["f"], _PA["S"] = C.read_touchstone(PA_FILE)
    return _PA["f"], _PA["S"]


# ---------------------------------------------------------------------------------------------------- one network evaluation
def level_values(level: str, case: str) -> dict:
    """Stage values for a datasheet level ('typ' | 'min' = lowest gain | 'max' = highest gain) read at the case's local temperatures."""
    tv, tp, tu = (C.eval_t("U10", case, *VCO_T_RANGE), C.eval_t("U14", case, *PA_T_RANGE), C.eval_t("U12", case, *PAD_T_RANGE))
    vco = (VCO_P_MIN.value if level == "min" else VCO_P_TYP.value) + C.interp_t(VCO_P_T, tv["t_eval_c"])
    pa_t = C.interp_t(PA_GAIN_T, tp["t_eval_c"]) - PA_GAIN_T[25.0]
    pa_tol = {"typ": 0.0, "min": PA_GAIN_MIN.value - PA_GAIN_TYP.value, "max": PA_GAIN_MAX.value - PA_GAIN_TYP.value}[level]
    pad = {"typ": PAD_ATT["typ"].value, "min": PAD_ATT["gmin"].value, "max": PAD_ATT["gmax"].value}[level]
    r = R_STAR[0] * (1 + {"typ": 0.0, "min": 1.0, "max": -1.0}[level] * R_STAR[1])
    return {"level": level, "case": case, "vco_dbm": vco, "pa_dg_db": pa_t + pa_tol, "pa_p1db": PA_P1DB["min" if level == "min" else "typ"].value,
            "pad_db": pad, "dcb_db": DCB_LOSS["worst" if level == "min" else "typ"] if level != "max" else 0.0, "r_star": r,
            "temps": {"U10": tv, "U14": tp, "U12": tu}}


def network(f_ghz: float, lv: dict, z1: dict | None):
    """Return a function g(vco, p12i, p12o, pll, g3, gs_ph) -> {vco_split, pll_pin, pa_out, sma, ...} (dBm; sma None without Z1).

    `gs_ph` is a unit-magnitude factor, or 0 for "not searched". With 0 the PA-output reflection is the file's S22 (phase and magnitude) cascaded with the
    layout lines: an ASSUMPTION that qpa9501.s2p is referenced at the PA's pins (its header shows an SOLT2 calibration on an E5071C with no de-embedding note, and
    the sheet does not give the reference plane; the phase slope suggests an eval-board SMA). With a unit factor the magnitude |S22| is kept and the phase is the
    searched one, which is the worst-case rule (the file's plane is not stated)."""
    fpa, Spa = pa_s2p()
    pa = C.at(fpa, Spa, f_ghz).copy()
    pa = np.array([[pa[0, 0], pa[0, 1]], [pa[1, 0] * 10 ** (lv["pa_dg_db"] / 20), pa[1, 1]]])
    S3 = C.star3(lv["r_star"])
    s_in, s_out, s_lna = C.seg_2port("Net-(U14-RFIN)"), C.seg_2port("Net-(U14-RFOUT)"), C.seg_2port("Net-(U15-Pad1)")
    dcb = C.atten(lv["dcb_db"])
    arm_b_pre = s_out
    pll = C.cascade(C.atten(lv["dcb_db"]), C.seg_2port("Net-(C11-Pad1)"), C.seg_2port("Net-(U1-RFINA)"))
    p1 = lv["pa_p1db"]

    def g(vco: complex, p12i: complex, p12o: complex, pll_g: complex, g3: complex, gs_ph: complex = 0j) -> dict:
        a_pre = C.cascade(C.atten(lv["pad_db"], p12i, p12o), dcb, s_in, pa)
        if z1 is not None:
            zr = C.reduce_4port(z1["S"][f_ghz], g3, 0j)           # port 4 into the 49.9 ohm R17 (matched)
            b = C.cascade(arm_b_pre, zr, s_lna)
        else:
            b = arm_b_pre
        g2in = a_pre[0, 0]
        # PLL arm terminated in the pin's reflection
        den = 1 - pll[1, 1] * pll_g
        g3in = pll[0, 0] + pll[0, 1] * pll[1, 0] * pll_g / den
        G = np.diag([vco, g2in, g3in])
        bs = math.sqrt(C.watts(lv["vco_dbm"]))
        x = np.linalg.solve(np.eye(3) - S3 @ G, S3[:, 0] * bs)      # b1, b2, b3
        a1 = bs + vco * x[0]
        p_split = abs(a1) ** 2 - abs(x[0]) ** 2
        a_pin = pll[1, 0] * x[2] / den
        # PA output plane: wave into the PA-output arm
        s22 = a_pre[1, 1] if gs_ph == 0 else abs(a_pre[1, 1]) * gs_ph / abs(gs_ph)      # PA-output reflection: the file's phase (assumed at the pins) or the searched one
        ajn = a_pre[1, 0] * x[1] / (1 - s22 * b[0, 0])
        p_pa = abs(ajn) ** 2 - abs(b[0, 0] * ajn) ** 2
        pre = C.cascade(C.atten(lv["pad_db"], p12i, p12o), dcb, s_in)             # PA input plane: power delivered into the PA's RF_IN (RFC-02 drive)
        ain = pre[1, 0] * x[1] / (1 - pre[1, 1] * pa[0, 0])
        p_in = abs(ain) ** 2 - abs(pa[0, 0] * ain) ** 2
        sma = None
        if z1 is not None:
            p_sma_w = abs(b[1, 0] * ajn) ** 2
            cap = C.watts(p1 + 0.0)
            if p_pa > cap:                                          # compression ESTIMATE: the output is held at the typical P1dB; Psat is above P1dB and unpublished (R17), so this is not a bound
                p_sma_w *= cap / p_pa
            sma = C.dbm(p_sma_w)
        # incident wave into Z1's port 1 (after the PA-output line), held at the P1dB cap like pa_out: what `sim/coupler_z1.lo_cases` takes as a1 (brd-04 review round 1 A5)
        inc_w = abs(s_out[1, 0] * ajn) ** 2 * min(1.0, C.watts(p1) / p_pa)
        # the same wave WITHOUT the 1/(1 - S22 Gload) re-reflection loop (the source wave into a reflectionless load, same P1dB scaling): `lo_cases` applies its own
        # loop with the four-port Z1 and the TX load, so feeding it `pa_inc` would count the PA's S22 twice (brd-04 review round 3)
        # Cap rule (round 4): the source wave is the power the PA delivers into a reflectionless load, so it cannot exceed the typical P1dB less the PA-output line,
        # whatever the searched S22 phase (scaling by P1/p_pa instead let the search pick the phase where the loop is weakest and the cap barely applies)
        src_w = min(abs(s_out[1, 0] * a_pre[1, 0] * x[1]) ** 2, C.watts(p1) * abs(s_out[1, 0]) ** 2)
        return {"vco_split": C.dbm(p_split), "pll_pin": C.dbm(abs(a_pin) ** 2), "pa_out": C.dbm(min(p_pa, C.watts(p1))), "sma": sma, "pa_out_uncapped": C.dbm(p_pa), "pa_in": C.dbm(p_in),
                "pa_inc": C.dbm(inc_w), "pa_src": C.dbm(src_w)}
    return g


def gmags(kind: str) -> list[float]:
    """Magnitudes of (VCO, pad in, pad out, PLL pin, Z1 coupled port, PA output phase) for 'typ' (typical VSWR only, PA S22 as in the file), 'ext' (extremes,
    PA S22 phase searched), 'match'."""
    if kind == "match":
        return [0, 0, 0, 0, 0, 0]
    gv = 10 ** (-VCO_RL.value / 20)
    if kind == "typ":
        gp = gam_from_vswr(PAD_VSWR["typ"].value)
        return [gv, gp, gp, 0.0, 0.0, 0.0]
    gp = gam_from_vswr(PAD_VSWR["max"].value)
    a = 10 ** (-PAT_ATT["typ"].value / 20)
    g3 = gam_from_vswr(PAT_VSWR_MAX.value) + a * a                      # pad U3 input reflection plus the full reflection of the mixer LO port seen through it
    return [gv, gp, gp, 1.0, min(g3, 1.0), 1.0]


def evaluate(levels: str, case: str, kinds: str, want: str, f_list=C.BAND_GHZ, z1: dict | None = None, qty: str = "sma", n_grid: int = 5) -> dict:
    """Extreme (`want` = 'min' | 'max') of `qty` over the band and the reflection phases; the corner it occurs at."""
    lv = level_values(levels, case)
    mags = gmags(kinds)
    best = None
    for f in f_list:
        net = network(f, lv, z1)
        if not any(mags):
            v, ph = net(0j, 0j, 0j, 0j, 0j)[qty], [0.0] * 6
        else:
            v, ph = C.gen_phase_search(lambda *g: net(*g)[qty], mags, n_grid=n_grid, want=want)
        if best is None or (v < best[0] if want == "min" else v > best[0]):
            best = (v, f, ph)
    return {"value": best[0], "f_ghz": best[1], "phases_deg": best[2], "levels": levels, "case": case, "kinds": kinds, "temps": lv["temps"]}


def analyse() -> dict[str, Any]:
    z1 = z1_cache()
    out: dict[str, Any] = {"em": None if z1 is None else {"mesh": z1["mesh"], "settled": z1["settled"]}, "quantities": {}, "temps": {}}
    for q in ("vco_split", "pll_pin", "pa_in", "pa_out", "pa_inc", "pa_src", "sma"):
        if q == "sma" and z1 is None:
            out["quantities"][q] = None
            continue
        z = z1
        nominal = evaluate("typ", "vented", "match", "min", f_list=(5.8,), z1=z, qty=q)
        d = {"nominal_vented_5p8": nominal["value"],
             "nominal_still_5p8": evaluate("typ", "still", "match", "min", f_list=(5.8,), z1=z, qty=q)["value"],
             "nominal_hot_5p8": evaluate("typ", "hot", "match", "min", f_list=(5.8,), z1=z, qty=q)["value"],
             "spread_min": evaluate("typ", "vented", "typ", "min", z1=z, qty=q),
             "spread_max": evaluate("typ", "vented", "typ", "max", z1=z, qty=q),
             "corner_min": evaluate("min", "hot", "ext", "min", z1=z, qty=q),
             "corner_max": evaluate("max", "cold", "ext", "max", z1=z, qty=q)}
        out["quantities"][q] = d
    for ref, rng in (("U10", VCO_T_RANGE), ("U14", PA_T_RANGE), ("U12", PAD_T_RANGE)):
        out["temps"][ref] = {c: C.eval_t(ref, c, *rng) for c in C.CASES}
    out["pa_tamb_max_c"] = PA_TAMB_MAX.value
    out["req04_min_dbm"] = REQ04_MIN_DBM
    out["lo"] = lo_level(z1, out["quantities"]["pa_inc"], out["quantities"]["pa_src"])
    out["mesh_envelope"] = mesh_envelope(z1, out)
    return out


def mesh_envelope(z1: dict | None, base: dict) -> dict | None:
    """The SMA power (typical, lowest case, highest case) and the LO level (typical, low case at the worst TX-load phase, high case at the worst phase)
    on every cached mesh, and their envelope. The EM result is not shown settled, so the worst case reads the whole envelope, not only the finest mesh."""
    if z1 is None:
        return None
    meshes = {}
    for m in z1["module"].results():
        zm = z1 if m == z1["mesh"] else z1_cache(m)
        if zm is None:
            continue
        if m == z1["mesh"]:
            sma, lo = base["quantities"]["sma"], base["lo"]
        else:
            sma = {"nominal_vented_5p8": evaluate("typ", "vented", "match", "min", f_list=(5.8,), z1=zm, qty="sma")["value"],
                   "corner_min": evaluate("min", "hot", "ext", "min", z1=zm, qty="sma"), "corner_max": evaluate("max", "cold", "ext", "max", z1=zm, qty="sma")}
            lo = lo_level(zm, base["quantities"]["pa_inc"], base["quantities"]["pa_src"])
        meshes[m] = {"sma_typ_dbm": sma["nominal_vented_5p8"], "sma_low_dbm": sma["corner_min"]["value"], "sma_high_dbm": sma["corner_max"]["value"],
                     "lo_typ_dbm": lo["typ"]["matched"]["lo_dbm"], "lo_low_dbm": lo["low"]["lo_dbm_lo"], "lo_high_dbm": lo["high"]["lo_dbm_hi"],
                     "lo_low_vswr_dbm": lo["low"]["vswr"]["lo_dbm_min"], "lo_high_vswr_dbm": lo["high"]["vswr"]["lo_dbm_max"],
                     "lo_low_open_dbm": lo["low"]["open"]["lo_dbm_min"], "lo_high_open_dbm": lo["high"]["open"]["lo_dbm_max"],
                     "lo_low_fixed_a1_dbm": lo["low"]["lo_dbm_lo_fixed_a1"], "lo_high_fixed_a1_dbm": lo["high"]["lo_dbm_hi_fixed_a1"]}
    keys = {"sma_typ_dbm": min, "sma_low_dbm": min, "sma_high_dbm": max, "lo_typ_dbm": min, "lo_low_dbm": min, "lo_high_dbm": max}
    env = {k: [min(v[k] for v in meshes.values()), max(v[k] for v in meshes.values())] for k in keys}
    return {"meshes": meshes, "range": env, "worst": {k: f(v[k] for v in meshes.values()) for k, f in keys.items()}}


def source_gamma(f_ghz: float, lv: dict) -> float:
    """|reflection| looking back from Z1's port 1 into the PA output and its line (the Thevenin source reflection of the LO path), the PA chain as in `network` with the
    pad and VCO ports matched: |S22| of the cascade (pad, DC block, PA input line, PA from the file) followed by the PA-output line. The magnitude only: its phase is the
    searched one in the worst case (see `network`)."""
    fpa, Spa = pa_s2p()
    pa = C.at(fpa, Spa, f_ghz).copy()
    pa = np.array([[pa[0, 0], pa[0, 1]], [pa[1, 0] * 10 ** (lv["pa_dg_db"] / 20), pa[1, 1]]])
    a_pre = C.cascade(C.atten(lv["pad_db"], 0j, 0j), C.atten(lv["dcb_db"]), C.seg_2port("Net-(U14-RFIN)"), pa)
    return float(abs(C.cascade(a_pre, C.seg_2port("Net-(U14-RFOUT)"))[1, 1]))


def lo_level(z1: dict | None, pa_inc: dict, pa_src: dict) -> dict | None:
    """LO level at U26's unbalanced input (= the mixer's LO reference, see BALUN note) from the EM coupler (RFC-04, R18): matched TX port, VSWR 2 at any phase, open.
    Two source models, both from the cascade:
      - `pa_inc` (typical / lowest / highest case): the INCIDENT wave into Z1 port 1 with the PA's S22 loop already in it (1/(1 - S22 Gin) with the file's S22 phase,
        ASSUMED referenced at the PA's pins, and the layout line), a1 held fixed over the TX-load phases: the known-phase basis, used for the typical value and as
        one of the worst-case sets (keys `*_fixed_a1`);
      - `pa_src` (the same wave without that loop): `lo_cases` applies the loop itself, with Z1's four-port input reflection under each TX load and the source
        reflection `source_gamma` at ANY phase (the file's reference plane is not stated), so the S22 is counted once. Keys `pa_s22`.
    The pad U3 is 6 dB, +0.3 dB in the lowest case and -0.3 dB in the highest (PAT1220 tolerance, susumu p1). `lo_dbm_lo`/`lo_dbm_hi` of a case are the lowest/highest
    of all those sets. None without the cache."""
    if z1 is None:
        return None
    Z = z1["module"]
    line_db = C.seg("/LO")["loss_db"] + C.seg("Net-(U3-Pad2)")["loss_db"]       # up to U26's unbalanced input; Net-(U26-OUTP) (0.042 dB) is after the balun, downstream of the plane (round 2)
    tol = PAT_ATT["tol"].value
    out = {}
    for name, pi, ps, pad, lvl, case in (("typ", pa_inc["nominal_vented_5p8"], pa_src["nominal_vented_5p8"], PAT_ATT["typ"].value, "typ", "vented"),
                                         ("low", pa_inc["corner_min"]["value"], pa_src["corner_min"]["value"], PAT_ATT["typ"].value + tol, "min", "hot"),
                                         ("high", pa_inc["corner_max"]["value"], pa_src["corner_max"]["value"], PAT_ATT["typ"].value - tol, "max", "cold")):
        res = Z.results()[z1["mesh"]]
        gs = source_gamma(5.8, level_values(lvl, case))
        r = Z.lo_cases(res, pi, f_ghz=5.8, pad_db=pad, line_db=line_db, balun_il_db=0.0)                        # known-phase basis: a1 = pa_inc held
        w = Z.lo_cases(res, ps, f_ghz=5.8, pad_db=pad, line_db=line_db, balun_il_db=0.0, gamma_src=gs)["pa_s22"]       # source phase searched, loop applied once
        r["pa_s22"] = {"gamma_src": gs, "p_src_dbm": ps, **w}
        r["lo_dbm_lo_fixed_a1"] = min(r["matched"]["lo_dbm"], r["open"]["lo_dbm_min"], r["vswr"]["lo_dbm_min"])
        r["lo_dbm_hi_fixed_a1"] = max(r["matched"]["lo_dbm"], r["open"]["lo_dbm_max"], r["vswr"]["lo_dbm_max"])
        r["lo_dbm_lo"] = min(r["lo_dbm_lo_fixed_a1"], w["matched"]["lo_dbm_min"], w["open"]["lo_dbm_min"], w["vswr"]["lo_dbm_min"])
        r["lo_dbm_hi"] = max(r["lo_dbm_hi_fixed_a1"], w["matched"]["lo_dbm_max"], w["open"]["lo_dbm_max"], w["vswr"]["lo_dbm_max"])
        out[name] = r
    out["mesh"] = z1["mesh"]
    out["lo_range_dbm"] = (MIX_LO["min"].value, MIX_LO["max"].value)
    out["pad_tol_db"] = tol
    return out
