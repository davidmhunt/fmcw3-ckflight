#!/usr/bin/env python3
"""Publish `analysis/_shared/handover/rf_chain.yaml`, the one file `analysis/rf_chain/` owns (PLAN.md Rule 2, Appendix A; `brd-04` step 9).

Every number is read from the committed `sim/survey.json` rows or from the models' own output, never typed. Quantities (Appendix A):
  front_end_gain_nf         gain and noise figure per channel (RX1, RX2) and case (typical vented, still, hot, worst)
  mixer_core                U29 conversion gain, NF, compression, intercepts, LO range, channel isolation
  tx_power                  TX power typ / high / low at the SMA, or "missing" until the coupler EM run is cached; the PA-output plane beside it
  tx_harmonics              second and third harmonic at the SMA, or "missing"
  tx_rx_leakage             delay, beat, chirp slope and isolation (the isolation is the target set's placeholder)
  mixer_if_source           IF source impedance and the IF level (leakage level and the compression-limited level)
"""
from __future__ import annotations

import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import handover as HO  # noqa: E402

from analysis.rf_chain import survey  # noqa: E402
from analysis.rf_chain.models import cascade as K  # noqa: E402
from analysis.rf_chain.models import levels as LV  # noqa: E402
from analysis.rf_chain.models import receive as R  # noqa: E402

PRODUCER = "analysis/rf_chain/publish.py"
VALIDITY = "typical vented case at 5.8 GHz unless the key says otherwise; 0 to 70 C ambient by the cases named; 12 V input as power.yaml"
DEPS = ["power.rail_voltage_at_pin", "thermal.local_temperature_per_part", "layout.rf_line_segments"]


def _r(x, n=3):
    return None if x is None else round(float(x), n)


def quantities(a: dict) -> dict:
    rx, k, lv = a["receive"], a["cascade"], a["levels"]
    q = {}
    fe = {}
    for ch, d in rx["channels"].items():
        fe[ch] = {c: {"gain_db": _r(d["typ"][c]["gain_db"]), "nf_db": _r(d["typ"][c]["nf_db"]), "beyond_range_parts": d["typ"][c]["beyond"]} for c in d["typ"]}
        fe[ch]["worst_hot"] = {"gain_db": _r(d["worst_gain_f"]["gain_db"]), "nf_db": _r(d["worst_f"]["nf_db"]), "corner": "sheet-limit gains and NF together, hot corner, worst band point"}
        fe[ch]["input_return_loss_db"] = {"typ": _r(d["match"]["typ_rl_db"]), "worst": _r(d["match"]["worst_rl_db"])}
    mix = rx["mixer"]
    q["front_end_gain_nf"] = {"value": fe, "unit": "dB", "case": "SMA to mixer IF output per channel; cases vented (25 C), still (25 C still air), hot corner (70 C, maximum dissipation)",
                              "validity_range": VALIDITY + "; stage figures behavioural from sheets (R24); balun and legs from files and layout", "placeholder": False, "depends_on": DEPS}
    q["mixer_core"] = {"value": {"part": "U29 ADL5802", "gain_db": {"typ": R.MIX["gain"][0].value, "worst": mix["gain"][0], "best": mix["gain"][1]}, "nf_db": {"typ": R.MIX["nf"][0].value, "best": mix["nf"][0], "worst": mix["nf"][1]},
                                  "vset_span_v": list(mix["vset_span_v"]), "ip1db_dbm": LV.MIX_IP1DB.value, "iip3_dbm": LV.MIX_IIP3.value, "iip2_dbm": LV.MIX_IIP2.value,
                                  "lo_dbm": {"min": K.MIX_LO["min"].value, "typ": K.MIX_LO["typ"].value, "max": K.MIX_LO["max"].value}, "channel_isolation_db": R.MIX["chan_iso"].value,
                                  "note": "gain and NF limits read from the datasheet curves (p18, p19); compression and intercepts typical only, fRF = 5500 MHz column (p4); the VSET voltage on the board is unknown (R11)"},
                       "unit": "dB, dBm, V", "case": "datasheet typical at VSET 4.8 V; limits over the 2 to 5 V VSET span", "validity_range": "5.5 to 5.9 GHz, LO 0 dBm, -40 to 85 C", "placeholder": False, "depends_on": DEPS}
    tx = lv["tx"]
    qs = k["quantities"]
    sma = qs.get("sma")
    pa = qs["pa_out"]
    q["tx_power"] = {"value": {"at_sma": {"typ_dbm": _r(k["mesh_envelope"]["worst"]["sma_typ_dbm"]), "high_dbm": _r(k["mesh_envelope"]["worst"]["sma_high_dbm"]), "low_dbm": _r(k["mesh_envelope"]["worst"]["sma_low_dbm"]),
                                           "note": f"Z1 EM result, the {k['em']['mesh']} mesh, not settled by the 0.3 dB rule: every value is the worst over the cached meshes (typical: the lowest; finest-mesh typical {_r(sma['nominal_vented_5p8'])} dBm)"} if sma else "missing: EM run not cached (Z1 through loss)",
                               "at_pa_output_plane": {"typ_dbm": _r(pa["nominal_vented_5p8"]), "high_dbm": _r(pa["corner_max"]["value"]), "low_dbm": _r(pa["corner_min"]["value"]),
                                                      "note": "before the coupler Z1: an upper bound of the SMA power"},
                               "req04_min_dbm": K.REQ04_MIN_DBM, "typ_case": "typical vented, 5.8 GHz, nominal parts", "high_case": "cold corner, maximum stage gains, PA output held at its typical P1dB (+33 dBm) as an estimate (Psat unpublished)",
                               "low_case": "hot corner, sheet-minimum gains, extreme reflections at the worst phase"},
                      "unit": "dBm", "case": "typ, high and low per the keys", "validity_range": "5.6 to 5.9 GHz, 0 to 70 C ambient", "placeholder": False, "depends_on": DEPS}
    h = a["harmonics"]
    q["tx_harmonics"] = {"value": {"second_11p6ghz": {"ceiling_dbm_at_pa_output_plane": _r(h["h2"]["dbm_ceiling"]), "ceiling_dbc": _r(h["h2"]["dbc_ceiling"]), "scope": "VCO-sourced part only; not the PA's own"},
                                   "third_17p4ghz": "missing: " + h["h3"]["missing"], "pa_own_harmonics": "missing: " + h["pa_own"], "at_sma": "missing: Z1 and U15 above the band are not on file"},
                         "unit": "dBm, dBc", "case": "typical VCO harmonics (-15 and -30 dBc, no min or max), PA gain at 11.6 GHz taken at the file's last point as a ceiling",
                         "validity_range": "11.6 GHz (2nd) only", "placeholder": False, "depends_on": DEPS}
    d = lv["delay"]
    q["tx_rx_leakage"] = {"value": {"isolation_db": lv["isolation_db"], "isolation_status": "placeholder (spec/targets.yaml tx_rx_isolation_db, open: the user's antennas)", "slope_hz_per_s": lv["slope_hz_per_s"],
                                    "delay_s": {"typ": d["typ"]["delay_s"], "worst": d["worst"]["delay_s"]}, "beat_hz": {"typ": _r(d["typ"]["beat_hz"], 1), "worst": _r(d["worst"]["beat_hz"], 1)},
                                    "path_m_assumed": lv["assumptions"]["A-DELAY_m"], "tx_power_plane": tx["plane"],
                                    "level_at_lna_input_dbm": {"typ": _r(lv["channels"]["RX1"]["typ"]["lna_in"]), "high": _r(lv["channels"]["RX1"]["high"]["lna_in"])},
                                    "isolation_required_db": {"typ": _r(max(lv["channels"]["RX1"]["need_typ_db"].values())), "high": _r(max(lv["channels"]["RX1"]["need_db"].values()))}},
                          "unit": "dB, s, Hz, Hz/s, dBm", "case": "as-built chirp (800 MHz in 100 us); delay 0.3 m typical, 3 m worst (assumed)", "validity_range": "as-built chirp",
                          "placeholder": True, "depends_on": DEPS}
    c1 = lv["channels"]["RX1"]
    q["mixer_if_source"] = {"value": {"source_impedance_ohm_differential": 240.0, "src": "adi-adl5802-datasheet p3 Output Impedance, differential, f = 200 MHz, 240 ohm",
                                      "leakage_level_dbm": {"typ": _r(c1["typ"]["mix_out"]), "high": _r(c1["high"]["mix_out"])},
                                      "level_at_input_p1db_dbm": _r(LV.MIX_IP1DB.value + R.MIX["gain"][0].value),
                                      "note": "level = TX leakage at the mixer's IF output (isolation placeholder), and the output level at the mixer's input 1 dB point with the typical gain"},
                            "unit": "ohm, dBm", "case": "leakage typ and high as tx_rx_leakage; mixer typical", "validity_range": "IF 0 to 600 MHz (the sheet's p3 range)", "placeholder": True, "depends_on": DEPS}
    return q


def main() -> int:
    a = survey.analyses()
    qs = quantities(a)
    files = sorted((HERE / "models").glob("*.py")) + [HERE / "publish.py", HERE / "survey.py", HERE / "views.py", HERE / "sim" / "survey.json"]
    out = HO.write_handover("rf_chain", producer=PRODUCER, producer_hash_val=HO.producer_hash(files), quantities=qs, consumes=["power", "layout", "thermal"])
    print(f"wrote {out.relative_to(ROOT)} ({len(qs)} quantities)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
