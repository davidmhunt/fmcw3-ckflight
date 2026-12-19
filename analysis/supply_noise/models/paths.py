"""Buck tones to every sensitive supply pin and to the converter (`brd-06` step 3: SNS-01, SNS-05).

The ripple a buck puts on its output node is the harmonic current of its inductor triangle, taken by the output capacitors; this module writes the AC deck that carries 1 A of that
current through the regulators, beads and decoupling of every pin (ngspice, `sim/ripple_ac.py`; the transfer comes back in ohm), multiplies it by the harmonic currents, and turns the
tone at U45's and U8's supply pins into a level at the converter and at the antenna port.

Deck (one per source rail and corner):
  - the output bank of the buck: its derated capacitance and ESR from the power hand-over, with an ESL of the sheet-derived single-part ESL over the number of parts (ESR per part / bank ESR);
  - each regulator as the library's PSRR block at its output node: an ideal voltage source of rejection(f) x the voltage at its input. The curve is measured with the sheet's output
    capacitor, so the board's capacitors on that node add no credit; Zout is not in the deck (`sns01_zout_*` rows state the bound);
  - each bead as the vendor model, the 0.6 nH chokes as ideal inductors, R302 as 27 ohm (UNI-ROYAL 0402WGF270JTCE, +-1 %);
  - each capacitor of a pin's net as series ESR, ESL (+ mounting loop) and the corner's capacitance (`caps.py`).
No DC load enters (a load is a current sink, open to AC); a regulator's own input-side loading of its source node is ignored (A-NOLOAD).

Corners
  typ    typical capacitors, ESL from |Z| at 10 MHz, ESR 6.6 mohm, no mounting loop, flat extrapolation (MODE 0), typical ripple current, 1.10 MHz
  worst  minimum capacitors, ESL from the self-resonance, ESR 50 mohm (A-ESR), 0.5 nH mounting loop per capacitor (A-MOUNT), the bound slope (MODE 2), maximum ripple current,
         the switching frequency swept 0.95 to 1.25 MHz for the largest tone, both duty cycles of the hand-over
and each knob is also run alone (`knobs`) so the report says which one decides.

Tones: a_n = dI sin(n pi D) / (pi^2 n^2 D (1 - D)), the n-th harmonic of a triangle of peak-to-peak dI and duty D (buck outputs; `a_1 = 4 dI / pi^2` at D = 1/2).
"""
from __future__ import annotations

import math
import re
from typing import Any

import numpy as np

from analysis.supply_noise import inputs as IN
from analysis.supply_noise.models import caps as CP
from analysis.supply_noise.models import regulators as RG

LIB = "analysis/_shared/sim/spice/regulators_ripple.lib"
N_HARM = 8
GRID = "dec 400 2e5 1.6e7"
ESR_WORST = 0.050          # A-ESR: no sheet gives the ESR of the 0402 and 0603 parts; 50 mohm bounds the X7R 100 nF at its resonance
ESR_LOSSLESS = 1e-6        # A-ESR-LOW: the low-damping bound, a capacitor with no loss (1 uohm stands for 0 in the deck); the damping left is the bead model's own resistance
MOUNT_WORST_H = 0.5e-9     # A-MOUNT: pad and via loop per capacitor, none in typ; layout.yaml has no per-capacitor figure
CORNERS = {
    "typ": {"cap": "typ", "esl": "typ", "esr": "typ", "mount_h": 0.0, "mode": 0, "ripple": "typ"},
    "worst": {"cap": "min", "esl": "bound", "esr": "worst", "mount_h": MOUNT_WORST_H, "mode": 2, "ripple": "max"},
    "worst_lo": {"cap": "min", "esl": "bound", "esr": "lossless", "mount_h": MOUNT_WORST_H, "mode": 2, "ripple": "max"},      # the worst corner's low-damping twin (searched with it, N3)
}
SEARCHED = {"worst": ("worst", "worst_lo")}      # a corner name -> the decks whose transfer is searched for its worst (largest at each frequency): ESR 50 mohm (damped) and no ESR (low damping)
KNOBS = {"cap_min": {"cap": "min"}, "esl_bound": {"esl": "bound"}, "esr_worst": {"esr": "worst"}, "mount": {"mount_h": MOUNT_WORST_H}, "mode2": {"mode": 2}}
SOURCES = {          # source rail -> its buck and the regulators it feeds that carry a sensitive pin (regulator, output rail, library block)
    "3V8": {"buck": "U18", "regs": [("U20", "3V0", "PSRR_LP5907"), ("U39", "ADC_3V0", "PSRR_LP5907"), ("U24", "3V3A", "PSRR_LD39200"), ("U25", "3V3D", "PSRR_LD39200")]},
    "5V6": {"buck": "U19", "regs": [("U22", "5V", "PSRR_LD39200")]},
}
# the series path of each pin group, as pins.analyse reports it, decides the deck: the rail nodes below are the regulator outputs
RAIL_NODE = {"3V0": "n3v0", "ADC_3V0": "nadc3v0", "3V3A": "n3v3a", "3V3D": "n3v3d", "5V": "n5v", "10V": "n10v"}
MPN_SUBCKT = {"BLM18PG181SN1D": "BLM18PG181SN1", "BLM18KG221SN1D": "BLM18KG221SN1", "MPZ2012S101AT000": "MPZ2012S101AT000_p"}


def _eng(x: float) -> str:
    return f"{x:.6g}"


def node(net: str) -> str:
    return "n" + re.sub(r"[^A-Za-z0-9]", "_", net).lower()


def esl_of(kind: str) -> float:
    return CP.ESL_TYP_H if kind == "typ" else CP.ESL_BOUND_H


def _farads(text: str) -> float:
    m = re.match(r"^\s*([0-9.]+)\s*([pnumkKMG]?)", text)
    return float(m.group(1)) * {"p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "": 1.0}[m.group(2)]


def probe_of(g: dict) -> str:
    """The deck node of a pin group: the regulator's output node when the pin sits on it."""
    return RAIL_NODE[g["rail"]] if g["net"] == g["rail_net"] else node(g["net"])


def _net_node(net: str, g: dict) -> str:
    return RAIL_NODE[g["rail"]] if net == g["rail_net"] else node(net)


def groups_of(source: str, groups: list[dict]) -> list[dict]:
    rails = {r for _, r, _ in SOURCES[source]["regs"]}
    return [g for g in groups if g["rail"] in rails]


def deck(source: str, corner: dict[str, Any], groups: list[dict], fb4: str = "BLM18PG181SN1D") -> tuple[str, list[str]]:
    """The text of one AC deck for a source rail and corner, and its probe nodes. `fb4` names the bead model of FB4 (the netlist value or the MPN)."""
    src = SOURCES[source]
    sn = f"n{source.lower()}"
    oc = IN.output_caps(src["buck"])
    esr_part = IN.v12_input_caps()["jack"]["esr_ohm"]
    n_par = max(1.0, esr_part / oc["esr_ohm"])
    c_bank = oc["typ_f"] if corner["cap"] == "typ" else oc["min_f"]
    esr = {"typ": esr_part, "worst": ESR_WORST, "lossless": ESR_LOSSLESS}[corner["esr"]]
    esl = esl_of(corner["esl"]) + corner["mount_h"]
    L = [f"* supply_noise ripple transfer: 1 A of harmonic current into the {source} node; the volts at each pin net are ohm. Generated by analysis/supply_noise/models/paths.py",
         f"* corner: {corner}; FB4 = {fb4}", f".include {LIB}", f".include {RG.BEAD_FILES['BLM18PG181SN1D']}", f".include {RG.BEAD_FILES['BLM18KG221SN1D']}",
         f"Iin 0 {sn} DC 0 AC 1",
         f"* output bank of {src['buck']}: {oc['typ_f'] * 1e6:.1f} uF typ, {oc['min_f'] * 1e6:.1f} uF min; ESR {oc['esr_ohm'] * 1e3:.3f} mohm as a bank of {n_par:.0f} parts",
         f"Rb0 {sn} nb1 {_eng(oc['esr_ohm'] if corner['esr'] == 'typ' else esr / n_par)}", f"Lb0 nb1 nb2 {_eng(esl / n_par)}", f"Cb0 nb2 0 {_eng(c_bank)}"]
    for reg, rail, sub in src["regs"]:
        L.append(f"X{reg} {sn} {RAIL_NODE[rail]} 0 {sub} MODE={corner['mode']}")
    done: set[str] = set()
    probes: list[str] = []
    for g in groups_of(source, groups):
        nets = g["path_nets"]                       # pin net first, then toward the rail: series[i] joins nets[i] (pin side) and nets[i+1] (rail side)
        for i, ref in enumerate(g["series"]):
            if ref in done:
                continue
            done.add(ref)
            pin_side, rail_side = _net_node(nets[i], g), _net_node(nets[i + 1], g)
            if ref.startswith("FB"):
                mpn = fb4 if ref == "FB4" else RG.BEAD_OF[ref]
                L.append(f"X{ref} {rail_side} {pin_side} {MPN_SUBCKT[mpn]}")
            elif ref in ("L2", "L4"):
                L.append(f"L{ref} {rail_side} {pin_side} 0.6n")
            else:
                L.append(f"R{ref} {rail_side} {pin_side} 27")
        for net in nets:
            if net == g["rail_net"]:
                continue
            for cp in g["caps"][net]:
                if cp["ref"] in done:
                    continue
                done.add(cp["ref"])
                v = g["volts"]["typ"] if corner["cap"] == "typ" else g["volts"]["max"]
                cn = CP.part_capacitance(cp["mpn"], _farads(cp["value"]), v)[corner["cap"]]
                r = cp["ref"]
                L += [f"R{r} {_net_node(net, g)} {r}a {_eng(esr)}", f"L{r} {r}a {r}b {_eng(esl)}", f"C{r} {r}b 0 {_eng(cn)}"]
        probes.append(probe_of(g))
    L.append(f".ac {GRID}")
    return "\n".join(L), sorted(set(probes))


def jobs(groups: list[dict]) -> list[dict]:
    """Every deck the analysis needs: each source at the typ and worst corners and with each knob alone; the 5V6 decks twice, once per bead model of FB4."""
    out = []
    knob = {"typ": CORNERS["typ"], "worst": CORNERS["worst"], "worst_lo": CORNERS["worst_lo"], **{k: {**CORNERS["typ"], **v} for k, v in KNOBS.items()}}
    for source in SOURCES:
        for name, c in knob.items():
            for fb4 in (RG.FB4_PARTS if source == "5V6" else ("BLM18PG181SN1D",)):
                d, p = deck(source, c, groups, fb4)
                out.append({"name": f"{source}/{name}" + (f"/{fb4}" if source == "5V6" else ""), "source": source, "corner": name, "fb4": fb4, "deck": d, "probes": p})
    return out


def triangle_harmonic(n: int, di_pp: float, duty: float) -> float:
    """Peak amplitude (A) of the n-th harmonic of an inductor-current triangle of peak-to-peak `di_pp` and duty `duty`."""
    return di_pp * abs(math.sin(n * math.pi * duty)) / (math.pi ** 2 * n ** 2 * duty * (1 - duty))


# ----------------------------------------------------------------------------------------------------------------------- post-processing
def transfer(source: str, corner: str, fb4: str, groups: list[dict]) -> dict[str, Any]:
    """The stored AC result of one deck (`sim/ripple_ac.py --run` writes it): {'f_hz': [...], 'mag': {probe: [ohm...]}}."""
    from analysis.supply_noise.sim import ripple_ac as RA
    knob = {"typ": CORNERS["typ"], "worst": CORNERS["worst"], "worst_lo": CORNERS["worst_lo"], **{k: {**CORNERS["typ"], **v} for k, v in KNOBS.items()}}
    d, _ = deck(source, knob[corner], groups, fb4)
    return RA.load(d)


def zt_at(res: dict[str, Any] | list[dict[str, Any]], probe: str, f_hz: float) -> float:
    """|V| per ampere (ohm) at a probe, log-log interpolated on the deck's grid; held at the ends of the grid (the deck spans 0.2 to 16 MHz). A list of results is the decks of one
    searched corner (`SEARCHED`): the largest transfer at this frequency."""
    if isinstance(res, list):
        return max(zt_at(r, probe, f_hz) for r in res)
    f = np.array(res["f_hz"])
    m = np.array(res["mag"][probe])
    return float(np.exp(np.interp(math.log(f_hz), np.log(f), np.log(np.maximum(m, 1e-30)))))


def duties(buck: dict[str, Any]) -> dict[str, float]:
    """Duty cycle of a buck from the hand-over's on-time at the typical switching frequency (typical and worst case)."""
    f = IN.fsw_hz()["typ"]
    return {"typ": buck["t_on_typ_s"] * f, "worst": buck["t_on_worst_s"] * f}


def candidates(res: dict[str, Any], probe: str, buck: dict[str, Any], *, ripple: str, fsw_hz: list[float], duty_list: list[float], n_max: int = N_HARM) -> list[dict[str, float]]:
    """Every tone (harmonic n, switching frequency, duty) at `probe`: volt peak, the harmonic current and the transfer that make it."""
    di = buck["ripple_a"][ripple]
    out = []
    for n in range(1, n_max + 1):
        for d in duty_list:
            a = triangle_harmonic(n, di, d)
            for fs in fsw_hz:
                z = zt_at(res, probe, n * fs)
                out.append({"n": n, "v": a * z, "f_hz": n * fs, "duty": d, "z_ohm": z, "i_a": a})
    return out


def tones(res: dict[str, Any], probe: str, buck: dict[str, Any], **kw) -> list[dict[str, float]]:
    """For each harmonic n the largest tone (volt peak) at `probe` over the switching frequencies and duties given, with the frequency and duty that make it."""
    best: dict[int, dict[str, float]] = {}
    for c in candidates(res, probe, buck, **kw):
        if c["n"] not in best or c["v"] > best[c["n"]]["v"]:
            best[c["n"]] = c
    return [best[n] for n in sorted(best)]


FSW_GRID = [0.95e6 + i * 0.005e6 for i in range(61)]


def settings(corner: str, buck: dict[str, Any]) -> dict[str, Any]:
    d = duties(buck)
    if corner == "typ":
        return {"ripple": "typ", "fsw_hz": [IN.fsw_hz()["typ"]], "duty_list": [d["typ"]]}
    return {"ripple": "max", "fsw_hz": FSW_GRID, "duty_list": [d["typ"], d["worst"]]}


def analyse(groups: list[dict]) -> dict[str, Any]:
    """Per pin group: the tones at the pin in the typical and worst corner, the corner knobs alone, and FB4 with each bead model (the larger tone is kept)."""
    out: dict[str, Any] = {"groups": {}, "missing": []}
    for source, src in SOURCES.items():
        buck = IN.buck(src["buck"])
        res: dict[tuple[str, str], Any] = {}
        try:
            for corner in ("typ", "worst", "worst_lo", *KNOBS):
                for fb4 in (RG.FB4_PARTS if source == "5V6" else ("BLM18PG181SN1D",)):
                    res[(corner, fb4)] = transfer(source, corner, fb4, groups)
            for fb4 in (RG.FB4_PARTS if source == "5V6" else ("BLM18PG181SN1D",)):          # the worst corner is the larger transfer of its damped and low-damping decks
                res[("worst_s", fb4)] = [res[("worst", fb4)], res[("worst_lo", fb4)]]
        except FileNotFoundError as e:
            out["missing"].append(f"{source}: {e}")
            continue
        for g in groups_of(source, groups):
            probe = probe_of(g)
            ent: dict[str, Any] = {"source": source, "buck": src["buck"], "probe": probe}
            for corner in ("typ", "worst"):
                best = None
                for fb4 in (RG.FB4_PARTS if source == "5V6" else ("BLM18PG181SN1D",)):
                    t = tones(res[("worst_s" if corner == "worst" else corner, fb4)], probe, buck, **settings(corner, buck))
                    top = max(t, key=lambda r: r["v"])
                    if best is None or top["v"] > best["top"]["v"]:
                        best = {"tones": t, "top": top, "fb4": fb4}
                ent[corner] = best
            ent["knobs"] = {}
            for k in KNOBS:
                fb4 = ent["typ"]["fb4"]
                t = tones(res[(k, fb4)], probe, buck, **settings("typ", buck))
                ent["knobs"][k] = max(t, key=lambda r: r["v"])["v"]
            ent["sweep_hz"] = [FSW_GRID[0], FSW_GRID[-1]]
            ent["cand"] = {c: candidates(res[("worst_s" if c == "worst" else c, ent["typ"]["fb4"] if c == "typ" else ent["worst"]["fb4"])], probe, buck, **settings(c, buck)) for c in ("typ", "worst")}
            fw = ent["worst"]["fb4"]
            ent["damping"] = {k: max(t_["v"] for t_ in tones(res[(k, fw)], probe, buck, **settings("worst", buck))) for k in ("worst", "worst_lo")}
            out["groups"][g["key"]] = ent
    return out


# ----------------------------------------------------------------------------------------------------------------------- SNS-05: the tone at the converter
def fold_hz(f_hz: float, fs_out_hz: float) -> float:
    """Where a tone at f_hz lands after the decimator: |f - round(f / fs_out) fs_out| (if_adc.yaml decimator_response, the rule of the as-built core)."""
    return abs(f_hz - round(f_hz / fs_out_hz) * fs_out_hz)


def dbm_peak(v_peak: float, r_ohm: float | None = None) -> float:
    """dBm of a peak voltage into the sheet load the IF gain refers to (`inputs.if_gain_reference_ohm`, read from if_adc)."""
    r = IN.if_gain_reference_ohm() if r_ohm is None else r_ohm
    return 10 * math.log10(v_peak ** 2 / (2 * r) * 1e3)


def _interp_db(freqs: list[float], vals: list[float], f: float) -> tuple[float, bool]:
    """Linear in log f, held at the ends; the flag says f is outside the table."""
    out = f < freqs[0] or f > freqs[-1]
    return float(np.interp(math.log(max(f, 1e-9)), np.log(freqs), vals)), out


def if_gain_cases(corner: str) -> list[tuple[str, str]]:
    """The physical IF gains of a corner: one (channel, table column) pair is one gain applied at every frequency of a path (typ: each channel's typical; worst: each channel's lowest and highest)."""
    keys = ("typ_db",) if corner == "typ" else ("lowest_db", "highest_db")
    return [(c, k) for c in IN.CHANNELS for k in keys]


def converter_level(tone_v: float, f_tone: float, *, path: str, corner: str) -> dict[str, float]:
    """Level of one supply tone at the converter and at the antenna port.

    path 'u45': the tone on U45's V+ referred to its input by the LT6232 supply rejection of the corner (MODE of the corner), then through the IF gain at the tone's frequency
                (the signal gain stands for the noise gain of the op amp stage: A-NG, flagged). path 'u8': no supply rejection is published for the LTC2292 (0 dB credit, bound).
    path 'mixer': the tone is a differential voltage at the mixer's IF pins, through the IF gain of if_adc (its reference: the mixer's differential output into the sheet load).
    The antenna-referred level is the input power at the folded frequency that gives the same output: the converter level through the decimator at the tone's frequency, less the
    decimator, IF and front-end gain at the folded frequency. One IF gain is one physical gain of one channel: the same (channel, column) makes the tone and refers it, with that channel's
    front end (typ: the typical column, vented; worst: the lowest and the highest column of each channel, hot front end), and the case with the largest antenna-referred level is kept
    (a search on the final quantity, not on the gain at each end)."""
    dec = IN.decimator()
    fs_out = dec["output_hz"]
    f_fold = fold_hz(f_tone, fs_out)
    case = "vented" if corner == "typ" else "worst_hot"
    d_tone, d_out = _interp_db(dec["frequency_hz"], dec["gain_db"], f_tone)[0], _interp_db(dec["frequency_hz"], dec["gain_db"], f_fold)[0]
    if path == "u45":
        rej = RG.rejection_db("u45_lt6232", f_tone, mode=CORNERS[corner]["mode"])
        v_eq = tone_v * 10 ** (-rej / 20)
    else:
        rej, v_eq = 0.0, tone_v
    fs = IN.converter()["peak_v_differential"]
    best = None
    for ch, key in if_gain_cases(corner):
        g = IN.if_gain(ch)
        g_make, beyond = _interp_db(g["frequency_hz"], g[key], f_tone)
        g_ref = _interp_db(g["frequency_hz"], g[key], f_fold)[0]
        fe = IN.front_end(ch, case)["gain_db"]
        v_conv = v_eq * 10 ** (g_make / 20) if path in ("u45", "mixer") else v_eq
        p_conv = dbm_peak(v_conv)
        p_ant = p_conv + d_tone - d_out - g_ref - fe
        r = {"f_tone_hz": f_tone, "f_fold_hz": f_fold, "rejection_db": rej, "v_eq_v": v_eq, "v_conv_v": v_conv, "dbfs": 20 * math.log10(v_conv / fs), "p_conv_dbm": p_conv,
             "dec_tone_db": d_tone, "dec_fold_db": d_out, "if_make_db": g_make, "if_ref_db": g_ref, "fe_db": fe, "p_ant_dbm": p_ant, "if_table_exceeded": beyond, "if_channel": ch, "if_column": key}
        if best is None or p_ant > best["p_ant_dbm"]:
            best = r
    return best


def gain_shift_db(f_spur_hz: float, f_fold_hz: float, corner: str) -> float:
    """What a spur at the IF frequency f_spur gains on the way to the samples, relative to a beat at the folded frequency: IF gain and decimator gain at the spur less the same at the fold.
    One IF gain is one physical gain (a channel and a table column, the same at both frequencies); the case with the largest shift is kept (typ: each channel's typical column; worst: the
    lowest and the highest column of each channel)."""
    dec = IN.decimator()
    best = -1e9
    for ch, key in if_gain_cases(corner):
        g = IN.if_gain(ch)
        best = max(best, _interp_db(g["frequency_hz"], g[key], f_spur_hz)[0] - _interp_db(g["frequency_hz"], g[key], f_fold_hz)[0])
    return best + _interp_db(dec["frequency_hz"], dec["gain_db"], f_spur_hz)[0] - _interp_db(dec["frequency_hz"], dec["gain_db"], f_fold_hz)[0]


def if_table_exceeded(f_spur_hz: float, f_fold_hz: float) -> bool:
    """True when the spur's frequency or its fold is outside the IF gain table of if_adc (1 kHz to 3 MHz): `gain_shift_db` then holds the table's end value (round 2 G4); the gain of the amplifier
    chain falls at the table's end (typical 14.1 dB at 1 MHz to 0.7 dB at 3 MHz), so the hold gives more gain than the part has: an overestimate of the spur, not a bound proven from the sheet."""
    g = IN.if_gain("RX1")["frequency_hz"]
    return not (g[0] <= f_spur_hz <= g[-1] and g[0] <= f_fold_hz <= g[-1])


def bin_floor_dbm(f_fold_hz: float, corner: str = "typ", ch: str = "RX1") -> float:
    """The reference: the board floor at the antenna port (if_adc board_noise_figure, as built) in one beat bin of the as-built ramp, 10 log10(1/T) with T the ramp time."""
    nf = IN.board_nf(ch)
    key = "typ_dbm_hz" if corner == "typ" else "worst_dbm_hz"
    v, _ = _interp_db(nf["frequency_hz"], nf[key], f_fold_hz)
    return v + 10 * math.log10(1.0 / IN.chirp()["main"]["ramp_s"])


CONVERTER_GROUPS = {"U45:4": "u45", "U8:7,10,18,63": "u8", "U8:32,49": "u8"}


def converter_analysis(a: dict[str, Any]) -> dict[str, Any]:
    """For each converter-side supply pin group: every tone (harmonic, switching frequency, duty) that folds into the IF band, its level at the converter and at the antenna, and the one
    with the least margin to the bin floor. A tone that folds below the lower IF band edge (20 kHz, the decimator's DC notch region) is outside the band and is counted, not judged."""
    f_lo = IN.board_nf()["band_hz"][0]
    out: dict[str, Any] = {}
    for key, path in CONVERTER_GROUPS.items():
        ent = a["groups"].get(key)
        if ent is None:
            continue
        res: dict[str, Any] = {"path": path, "f_lo_hz": f_lo}
        for corner in ("typ", "worst"):
            lev, out_of_band = [], 0
            for t in ent["cand"][corner]:
                fold = fold_hz(t["f_hz"], IN.decimator()["output_hz"])
                if fold < f_lo:
                    out_of_band += 1
                    continue
                r = {**converter_level(t["v"], t["f_hz"], path=path, corner=corner), "n": t["n"], "duty": t["duty"], "v_pin_v": t["v"]}
                r["floor_dbm"] = bin_floor_dbm(r["f_fold_hz"], "typ")
                r["margin_db"] = r["floor_dbm"] - r["p_ant_dbm"]
                lev.append(r)
            top = min(lev, key=lambda r: r["margin_db"])
            by_n = [min((r for r in lev if r["n"] == n), key=lambda r: r["margin_db"]) for n in sorted({r["n"] for r in lev})]          # the tone of each harmonic with its least margin (published per tone)
            res[corner] = {"top": top, "out_of_band": out_of_band, "n_in_band": len(lev), "by_n": by_n}
        out[key] = res
    return out


# ----------------------------------------------------------------------------------------------------------------------- the bead and capacitor resonances below the vendor model's range (N3)
BEAD_RANGE_HZ = (1e6, 3e9)          # the vendor .mod files state 1 MHz to 3 GHz, 0 A bias, 25 C (datasheets/files/murata/*.mod header)
BEAD_LOW_F_HZ = 1e5                 # the frequency the bead's low-frequency inductance is read at (the model's R in parallel with L: it is an inductor below 1 MHz)
RESONANCES = {"Y2:4": ("Y2 and U6 on Net-(U6-VDD)", 0, "FB1", "BLM18PG181SN1D"), "U11:6": ("U11 on Net-(C49-Pad1)", 1, "FB6", "BLM18PG181SN1D"), "U29:6,13,24": ("mixer on 5VF", 0, "FB13", "BLM18PG181SN1D")}


def resonance(group: dict) -> dict[str, Any]:
    """The series resonance of a pin group's bead with the capacitors of its own net, 1 / (2 pi sqrt(L C)), with L the bead model's inductance at 100 kHz and C the derated capacitance (typ and min):
    the frequency at which the vendor model (valid 1 MHz to 3 GHz) is used below its range."""
    label, i, bead_ref, mpn = RESONANCES[group["key"]]
    net = group["path_nets"][i]
    z = RG.bead_z(mpn, BEAD_LOW_F_HZ)
    l_h = z.imag / (2 * math.pi * BEAD_LOW_F_HZ)
    out: dict[str, Any] = {"label": label, "bead": bead_ref, "net": net, "l_uh": l_h * 1e6, "caps": [c["ref"] for c in group["caps"][net]]}
    for corner in ("typ", "min"):
        v = group["volts"]["typ"] if corner == "typ" else group["volts"]["max"]
        c = sum(CP.part_capacitance(cp["mpn"], _farads(cp["value"]), v)[corner] for cp in group["caps"][net])
        out[f"c_{corner}_uf"] = c * 1e6
        out[f"f0_{corner}_hz"] = 1.0 / (2 * math.pi * math.sqrt(l_h * c))
    return out
