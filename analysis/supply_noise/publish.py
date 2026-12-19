#!/usr/bin/env python3
"""Publish `analysis/_shared/handover/supply_noise.yaml`, the one file `analysis/supply_noise/` owns (PLAN.md Rule 2, Appendix A; `brd-06` step 8).

Every number is read from the models' own output (`survey.analyses()`) or from the committed `sim/survey.json` rows, never typed. Quantities:
  pin_ripple          the ripple at each sensitive supply pin and on the 10 V tune rail (uV, the strongest tone of the typical and the worst corner)
  tone_spurs          for each mechanism and rail: the tone's frequency, the spur it makes on the TX (dBc, where it goes through the TX) and in the decimated output
                      (dBm at the antenna port, after the IF gain and the decimator's fold), typical and bound, against the bin floor; clock-supply folding included
  receive_floor       the noise the phase noise on the TX leakage and the regulators add to the receive floor (dBm/Hz at the antenna port) against the thermal floor, with the isolation that equals it

Consumers: `spurs` (brd-10: "the spur each supply tone makes"; a level not listed here is "not published" there), `system`.
A tone that folds below 20 kHz is not judged (not a spur in the IF band) and is listed as `not_judged` with its count.
"""
from __future__ import annotations

import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import handover as HO  # noqa: E402

from analysis.supply_noise import survey  # noqa: E402

PRODUCER = "analysis/supply_noise/publish.py"
SURVEY_JSON = HERE / "sim" / "survey.json"


def _band_text() -> str:
    from analysis.supply_noise.models import tune as TU
    ok, bad = TU.pll_points("main")
    return (f"stable band points {min(ok):.2f} to {max(ok):.2f} GHz of the 40 MHz PFD case ({', '.join(f'{x:.2f}' for x in sorted(ok))}; "
            f"{', '.join(f'{x:.2f}' for x in sorted(bad)) or 'none'} GHz is linearly unstable in clocks and not evaluated)")


VALID_PINS = ("ripple of the buck tones (switching frequency 0.95 to 1.25 MHz, harmonics to the 8th, both duty cycles) at the pins of the as-built netlist: capacitors typical and minimum (tolerance, DC bias, 70 C), ESL typical and from the "
              "self-resonance, ESR 6.6 mohm typical and, in the worst corner, searched over 50 mohm and no ESR (the 12 V ladder: 50 mohm), a 0.5 nH pad and via loop per capacitor in the worst; each regulator is its datasheet's supply-rejection curve (held flat past the "
              "last point typical, falling on the bound slope worst) with no output impedance in the pin decks; the rails behind them are ideal sources; the 12 V pour inductance of layout.yaml (low, typical, high) is swept in the "
              "12 V ladder only (the u7 and tune_line entries); the vendor bead models (valid 1 MHz to 3 GHz) are used below that range at the low-frequency resonances of the clock, LNA and mixer supplies")
VALID_FLOOR_PREFIX = "beat frequency 20 kHz to 1 MHz of the board noise figure's grid, "


def _r(x, n: int = 2):
    return None if x is None else round(float(x), n)


def _rows() -> dict:
    return json.loads(SURVEY_JSON.read_text())["rows"]


def pin_ripple(rows: dict) -> dict:
    out = {}
    for k, r in rows.items():
        if k.startswith("sns01_v_"):
            out[k[len("sns01_v_"):]] = {"typ_uv": _r(r["typ"], 3), "worst_uv": _r(r["worst"], 3), "description": r["corner"]}
    tune = rows["sns02_v_tune"]
    out["tune_line"] = {"typ_uv": _r(tune["typ"], 3), "worst_uv": _r(tune["worst"], 3), "description": tune["corner"]}
    return {"unit": "uV", "pins": out, "note": "u7 is the 10 V tune rail at U7's supply pin; tune_line is the voltage on the VCO tune line after U7 and the stage"}


def _tone(n, f_hz, fold, tx_dbc, p_dbm, **extra) -> dict:
    return {"harmonic": n, "f_tone_hz": _r(f_hz, 0), "f_fold_hz": _r(fold, 0), "tx_dbc": _r(tx_dbc, 2), "p_decimated_dbm": _r(p_dbm, 2), **extra}


def _eval_tones(e: dict | None) -> list[dict]:
    """Every tone of a `modulation.evaluate` result (one per harmonic, at its worst band point): its frequency, harmonic, TX sideband and the level in the decimated output (None where it folds below 20 kHz)."""
    if not e:
        return []
    out = []
    for r in e["tones"]:
        sp = r["spur"]
        out.append(_tone(r["n"], r["f_hz"], sp["f_fold_hz"] if sp else None, r["tx_dbc"], sp["p_ant_dbm"] if sp else None, judged=bool(sp), v_pin_uv=_r(r["v_v"] * 1e6, 4), band_ghz=r["point"]))
    return out


def _eff(e: dict | None) -> dict:
    """The tone that judges a mechanism and the one with the highest TX sideband, from a `modulation.evaluate` result."""
    if not e:
        return {"f_tone_hz": None, "f_fold_hz": None, "p_decimated_dbm": None, "tx_dbc": None, "tx_f_hz": None, "n_not_judged": None}
    w, t = e.get("worst"), e.get("tx_worst")
    return {"f_tone_hz": _r(w["f_hz"], 0) if w else None, "f_fold_hz": _r(w["spur"]["f_fold_hz"], 0) if w else None, "p_decimated_dbm": _r(w["spur"]["p_ant_dbm"], 2) if w else None,
            "tx_dbc": _r(t["tx_dbc"], 2) if t else None, "tx_f_hz": _r(t["f_hz"], 0) if t else None, "n_not_judged": e.get("n_not_judged")}


def _rail(a: dict, key: str) -> str:
    """The rail label of a pin group from the netlist walk: the regulator rail, the series elements to the pin, and the pin."""
    g = next(x for x in a["pins"]["groups"] if x["key"] == key)
    return f"{g['rail']} ({g['rail_net']}) {'via ' + ', '.join(g['series']) + ' ' if g['series'] else ''}at {g['part']} pin{'s' if len(g['pins']) > 1 else ''} {','.join(g['pins'])}"


def _entry(rows: dict, rid: str, typ: dict, worst: dict, mech: str, rail: str, tx_path: bool, tones: dict | None = None) -> dict:
    r = rows[rid]
    e = {"mechanism": mech, "rail": rail, "through_tx": tx_path, "typ": typ, "worst": worst, "row": rid, "row_typ_dbm": _r(r["typ"], 2), "row_worst_dbm": _r(r["worst"], 2),
         "bin_floor_dbm": _r(r["limit"], 2), "status": r["status"], "finding": r["finding"] or None, "placeholder": bool(r["placeholder"]), "flagged": bool(r["needs_depth"])}
    if tones is not None:
        e["tones"] = tones
    return e


def tone_spurs(a: dict, rows: dict) -> dict:
    out: dict = {}
    mod = a["mod"]
    # buck tone on the tune line: VCO spur on the TX and the leakage beat in the receiver (SNS-02)
    ct, cw = a["tune"]["cases"]["typ"]["main"], a["tune"]["cases"]["worst"]["main"]
    t = lambda c: {"f_tone_hz": _r(c["f_hz"], 0), "f_fold_hz": _r(c["f_fold_hz"], 0), "p_decimated_dbm": _r(c["p_ant_dbm"], 2), "tx_dbc": _r(c["sideband_tx_dbc"], 2), "tx_f_hz": _r(c["f_hz"], 0), "n_not_judged": None}  # noqa: E731
    tl = lambda c: [_tone(e["n"], e["f_hz"], e["f_fold_hz"], e["sideband_tx_dbc"], e["p_ant_dbm"], judged=True, band_ghz=e["band_ghz"], v12_mv=_r(e["v"] * 1e3, 4), if_gain_held=bool(e["if_table_exceeded"])) for e in a["tune"]["cases"][c]["main_by_n"]]  # noqa: E731
    out["tune_line_buck"] = _entry(rows, "sns02_leak_spur", t(ct), t(cw), "buck tone through U21, U7 and the tune line as a VCO spur", "12 V ladder (/power/12V) through U21 to the 10 V tune rail (/10V) and U7's output", True,
                                   {"typ": tl("typ"), "worst": tl("worst")})
    out["tune_line_buck"]["worst_is_a_bound"] = "the worst tone is on U7's curve extrapolated falling 20 dB per decade past its end at 961 kHz; the verdict rests on the typical"
    # the 20 MHz PFD special case (not the board as built; brd-10 step 1 takes the 40 MHz PFD with the 20 MHz case as the special case): the same tones per tone, from the special-case loop transfer
    cts, cws = a["tune"]["cases"]["typ"]["special"], a["tune"]["cases"]["worst"]["special"]
    tls = lambda c: [_tone(e["n"], e["f_hz"], e["f_fold_hz"], e["sideband_tx_dbc"], e["p_ant_dbm"], judged=True, band_ghz=e["band_ghz"], v12_mv=_r(e["v"] * 1e3, 4), if_gain_held=bool(e["if_table_exceeded"]))  # noqa: E731
                     for e in a["tune"]["cases"][c]["special_by_n"]]
    out["tune_line_buck_20mhz"] = _entry(rows, "sns02_leak_spur_20mhz", t(cts), t(cws), "buck tone through U21, U7 and the tune line as a VCO spur, 20 MHz PFD special case (not the board as built)",
                                         "12 V ladder (/power/12V) through U21 to the 10 V tune rail (/10V) and U7's output", True, {"typ": tls("typ"), "worst": tls("worst")})
    out["tune_line_buck_20mhz"]["worst_is_a_bound"] = "the worst tone is on U7's curve extrapolated falling 20 dB per decade past its end at 961 kHz, and holds the if_adc IF gain at its 3 MHz table end for a spur at 10 MHz"
    out["tune_line_buck"]["worst_if_gain_held"] = "the worst spur (10 MHz, folds to 80 kHz) holds the if_adc IF gain at its 3 MHz table end (validity 1 kHz to 3 MHz): an overestimate, the chain's gain falls there"
    for key, rid, mech, gk in (("vco_pushing", "sns03_vco_fm", "VCO pushing (HMC431)", "U10:20"), ):
        out[key] = _entry(rows, rid, _eff(mod["vco"]["typ"]), _eff(mod["vco"]["worst"]), mech, _rail(a, gk), True, {"typ": _eval_tones(mod["vco"]["typ"]), "worst": _eval_tones(mod["vco"]["worst"])})
    for key, rid, part, mech, gk, tx in (("pa_am", "sns03_pa_am", "U14", "PA gain against VCC", "U14:18,19", True), ("mixer_am", "sns03_mixer_am", "U29", "mixer gain against VCC", "U29:6,13,24", False),
                                         ("gain_blocks_am", "sns03_gain_am", "U9", "TRF37A73 gain against VCC (U9; U13 is the same part and rail)", "U9:1", True),
                                         ("lna_am", "sns03_lna_am", "U11", "LNA gain against VCC (U11; U16 is the same part and rail)", "U11:6", False)):
        out[key] = _entry(rows, rid, _eff(mod["am"][part]["typ"]), _eff(mod["am"][part]["worst"]), mech, _rail(a, gk), tx, {"typ": _eval_tones(mod["am"][part]["typ"]), "worst": _eval_tones(mod["am"][part]["worst"])})
    out["pa_am"]["rail"] += "; VCC1 (pin 20) behind R302 on the same 5V rail: " + _rail(a, "U14:20")
    for key, rid, name, mech, gk, tx in (("y2_ref_fm", "sns06_y2_ref", "y2_fm", "Y2 supply ripple as frequency modulation of the 40 MHz reference, reference spur on the TX", "Y2:4", True),
                                         ("u6_ref_fm", "sns06_u6_ref", "u6_ref", "U6 supply ripple as jitter on the PLL reference (CLK1)", "U6:5", True),
                                         ("u6_adc_jitter", "sns06_u6_adc", "u6_adc", "U6 supply ripple as jitter on the ADC clock (CLK2), aliased by the decimator", "U6:5", False)):
        out[key] = _entry(rows, rid, _eff(mod["clock"]["typ"][name]), _eff(mod["clock"]["worst"][name]), mech, _rail(a, gk), tx,
                          {"typ": _eval_tones(mod["clock"]["typ"][name]), "worst": _eval_tones(mod["clock"]["worst"][name])})
    for key, rid, name, mech, gk, tx in (("load_y2", "sns06_load_y2", "y2_fm", "FPGA current edge on 3V3D (assumed) onto Y2's reference", "Y2:4", True), ("load_u6", "sns06_load_u6", "u6_ref", "FPGA current edge on 3V3D (assumed) onto U6's reference", "U6:5", True)):
        out[key] = _entry(rows, rid, _eff(mod["load"]["typ"]["effects"][name]), _eff(mod["load"]["worst"]["effects"][name]), mech, _rail(a, gk) + ", lines at the chirp repetition rate", tx,
                          {"typ": _eval_tones(mod["load"]["typ"]["effects"][name]), "worst": _eval_tones(mod["load"]["worst"]["effects"][name])})
    # converter and decimator rails (SNS-05): a tone at the converter pins, no TX
    for rid, key in (("sns05_u45", "U45:4"), ("sns05_u8_vdd", "U8:7,10,18,63"), ("sns05_u8_ovdd", "U8:32,49")):
        c = a["converter"][key]
        f = lambda s: {"f_tone_hz": _r(c[s]["top"]["f_tone_hz"], 0), "f_fold_hz": _r(c[s]["top"]["f_fold_hz"], 0), "p_decimated_dbm": _r(rows[rid]["typ" if s == "typ" else "worst"], 2), "tx_dbc": None, "tx_f_hz": None, "n_not_judged": c[s]["out_of_band"]}  # noqa: E731
        bn = lambda s: [_tone(r["n"], r["f_tone_hz"], r["f_fold_hz"], None, r["p_ant_dbm"], judged=True, v_pin_uv=_r(r["v_pin_v"] * 1e6, 4), duty=_r(r["duty"], 4)) for r in c[s]["by_n"]]  # noqa: E731
        out[rid[len("sns05_"):]] = _entry(rows, rid, f("typ"), f("worst"), "buck tone at the converter or its IF amplifier, through the decimator's fold", _rail(a, key), False, {"typ": bn("typ"), "worst": bn("worst")})
    # PA keying (SNS-04)
    lv = a["keying"]["cases"]
    k = lambda c: {"f_tone_hz": _r(lv[c]["level"]["top"]["f_tone_hz"], 0), "f_fold_hz": _r(lv[c]["level"]["top"]["f_fold_hz"], 0), "p_decimated_dbm": _r(lv[c]["level"]["top"]["p_ant_dbm"], 2), "tx_dbc": None, "tx_f_hz": None, "n_not_judged": lv[c]["level"]["n_out_of_band"]}  # noqa: E731
    kt = lambda c: [_tone(r["k"], r["f_tone_hz"], r["f_fold_hz"], None, r["p_ant_dbm"], judged=True, v_5vf_mv=_r(r["v_5vf_v"] * 1e3, 4)) for r in lv[c]["level"]["lines"]]  # noqa: E731
    out["pa_keying"] = _entry(rows, "sns04_if", k("typ"), k("worst"), "chirp-rate PA enable keying on 5V6 and 5 V into the mixer's 5VF, through the IF pull-up mismatch (A-CM); harmonic = multiple of the chirp repetition rate",
                              _rail(a, "U29:6,13,24") + "; the step is taken from 5V6 (U19) through U22 (5V)", False, {"typ": kt("typ"), "worst": kt("worst")})
    return {"unit": "typ and worst: f in Hz; p_decimated_dbm in dBm at the antenna port after the decimator; tx_dbc in dBc of the TX carrier", "spurs": out,
            "note": "`typ` and `worst` hold the tone that judges the mechanism; `tones` holds every tone (one per harmonic at its worst band point, or the line of the keying) with its frequency, harmonic, TX sideband and decimated level, "
                    "typical and bound; the worst column is a bound where the row says so (extrapolated sensitivities); `flagged` rows carry a finding; a tone that folds below 20 kHz is counted in n_not_judged and is "
                    "listed with judged false (no level) where the model evaluated it, and not listed for the converter and keying lines"}


def receive_floor(a: dict, rows: dict) -> dict:
    out = {}
    for rid in ("sns07_leak_noise", "sns07_leak_noise_20mhz", "sns08_vco", "sns08_tune", "sns08_gain_blocks", "sns08_lnas"):
        r = rows[rid]
        out[rid[len("sns0"):]] = {"typ_dbm_hz": _r(r["typ"], 2), "worst_dbm_hz": _r(r["worst"], 2), "thermal_floor_dbm_hz": _r(r["limit"], 2), "status": r["status"], "finding": r["finding"] or None, "description": r["corner"]}
    iso = {k: _r(v["top"]["iso_for_floor_db"], 1) for k, v in a["floors"]["leak"].items()}
    return {"unit": "dBm/Hz at the antenna port", "contributions": out, "isolation_for_floor_db": iso, "note": "isolation_for_floor_db is the TX-RX isolation at which the leakage phase noise equals the thermal floor, per case and corner"}


def valid_spurs() -> str:
    return ("tones of the three bucks (1.1 MHz class, harmonics to 10 MHz), the 12 V chain, the clock supplies and the chirp-rate keying; levels at the antenna port at the placeholder TX-RX isolation (the user's antennas) and the "
            f"typical vented board noise figure of if_adc (placeholder); IF band 20 kHz to 1 MHz; {_band_text()}; the 20 MHz PFD special case is published per tone as tune_line_buck_20mhz (the other mechanisms are "
            "evaluated at the 40 MHz PFD as built only); spurs above 3 MHz hold the if_adc IF gain at its table end (tune_line_buck, tune_line_buck_20mhz: an overestimate)")


def valid_floor() -> str:
    return (VALID_FLOOR_PREFIX + f"{_band_text()}; isolation at the placeholder of rf_chain; regulators' noise densities read from the sheets' plots (+-10 %); the noise at a beat frequency is taken at the LO offsets f -/+ the "
            "leakage beat (SNS-07)")


def quantities(a: dict) -> dict:
    rows = _rows()
    return {
        "pin_ripple": {"value": pin_ripple(rows), "unit": "uV", "case": "typical and worst-case knobs", "validity_range": VALID_PINS, "placeholder": False, "depends_on": ["power.regulator_step_response"]},
        "tone_spurs": {"value": tone_spurs(a, rows), "unit": "dBm and dBc", "case": "typical and worst-case (bound) per tone", "validity_range": valid_spurs(), "placeholder": True,
                       "depends_on": ["clocks.phase_noise", "clocks.loop_transfer", "rf_chain.tx_rx_leakage", "if_adc.if_gain_vs_frequency", "if_adc.decimator_response", "if_adc.board_noise_figure"]},
        "receive_floor": {"value": receive_floor(a, rows), "unit": "dBm/Hz", "case": "typical and worst-case", "validity_range": valid_floor(), "placeholder": True,
                          "depends_on": ["clocks.phase_noise", "rf_chain.tx_rx_leakage", "rf_chain.tx_power", "if_adc.board_noise_figure"]},
    }


def main() -> int:
    a = survey.analyses()
    qs = quantities(a)
    files = sorted((HERE / "models").glob("*.py")) + [HERE / "publish.py", HERE / "survey.py", HERE / "views.py", HERE / "inputs.py", SURVEY_JSON]
    out = HO.write_handover("supply_noise", producer=PRODUCER, producer_hash_val=HO.producer_hash(files), quantities=qs, consumes=["power", "clocks", "rf_chain", "if_adc", "layout"])
    print(f"wrote {out.relative_to(ROOT)} ({len(qs)} quantities)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
