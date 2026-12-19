#!/usr/bin/env python3
"""Publish `analysis/_shared/handover/if_adc.yaml`, the one file `analysis/if_adc/` owns (PLAN.md Rule 2, Appendix A; `brd-05` step 9).

Every number is read from the models' own output (`survey.analyses()`) or from the committed `sim/survey.json` rows, never typed. Quantities:
  if_gain_vs_frequency      voltage gain, mixer IF pins (the mixer's 200 ohm sheet load) to the converter pins, per channel: typical curve,
                            lowest and highest gain over the tolerance corners (the ten corner sets that decide the named points), corners
  decimator_response        the as-built decimator: signal response against input frequency, output rate, alias rule, word widths, rejection
  board_noise_figure        antenna port to the decimated samples, per channel and case, as built and with the ideal brick wall, and the floor curves
  converter_full_scale      the converter's full scale and the conversion between volts at its pins, dBFS and the antenna-port level
  leakage_at_converter      the TX leakage at the converter pins at the placeholder isolation: peak, step, isolation for full scale (placeholder)

Consumers: `supply_noise` (brd-06: IF gain and the decimator for the buck tone and the PA-keying step, the noise figure for the floor), `spurs` (brd-10:
the decimator's alias map and the noise figure for the open spur limit's formula), `system`.
"""
from __future__ import annotations

import json
import pathlib
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import handover as HO  # noqa: E402

from analysis.if_adc import inputs as IN  # noqa: E402
from analysis.if_adc import survey  # noqa: E402
from analysis.if_adc.models import decimator as DEC  # noqa: E402
from analysis.if_adc.models import if_network as N  # noqa: E402
from analysis.if_adc.models import noise as Z  # noqa: E402

PRODUCER = "analysis/if_adc/publish.py"
SURVEY_JSON = HERE / "sim" / "survey.json"
VALID_IF = "1 kHz to 3 MHz at the converter pins; mixer output resistance swept 120 ohm to open (no sheet value at the IF); U45 values at 25 C sheet values (local temperature 69 C vented)"
IF_GAIN_F_HZ = [1e3, 2e3, 5e3, 1e4, 1.5e4, 2e4, 3e4, 5e4, 7e4, 1e5, 1.5e5, 2e5, 3e5, 5e5, 7e5, 1e6, 1.2e6, 1.5e6, 2e6, 2.5e6, 3e6]
DEC_F_HZ = ([2e4, 5e4] + [1e5 * k for k in range(1, 41)] + [5e5 * k for k in range(9, 41)])        # 20 kHz to 20 MHz
NF_CASES = ("vented", "still", "hot", "worst_hot")


def _r(x, n: int = 3):
    return None if x is None else round(float(x), n)


def _rows(rid: str) -> dict:
    return json.loads(SURVEY_JSON.read_text())["rows"][rid]


def if_gain(a: dict) -> dict:
    nw = a["if_network"]
    out: dict = {"frequency_hz": [float(f) for f in IF_GAIN_F_HZ], "reference": "voltage gain from the mixer's differential output into its 200 ohm sheet load to the converter's differential pins, dB",
                 "channels": {}}
    f = np.array(IF_GAIN_F_HZ)
    for ch, c in nw["channels"].items():
        circ = N.build(ch)
        ex = c["extremes"]
        sets = [ex[k][side][1] for k in N.NAMED for side in ("min", "max")]
        typ = N.gain_db(circ, N.typical_params(), f)
        curves = np.array([N.gain_db(circ, P, f) for P in sets])
        out["channels"][ch] = {
            "typ_db": [_r(x, 2) for x in typ], "lowest_db": [_r(x, 2) for x in curves.min(axis=0)], "highest_db": [_r(x, 2) for x in curves.max(axis=0)],
            "named_points_db": {k: {"typ": _r(c["typ"][k], 2), "lowest": _r(ex[k]["min"][0], 2), "highest": _r(ex[k]["max"][0], 2)} for k in N.NAMED},
            "flatness_half_span_db": {"20k_to_2m": {"typ": _r(c["typ"]["span_2m_db"] / 2, 2), "worst": _r(ex["span_2m_db"]["max"][0] / 2, 2)},
                                      "20k_to_3m": {"typ": _r(c["typ"]["span_3m_db"] / 2, 2), "worst": _r(ex["span_3m_db"]["max"][0] / 2, 2)}},
            "corner_low_hz": {"typ": _r(c["typ"]["f_lo_hz"], 0), "worst": _r(ex["f_lo_hz"]["max"][0], 0)},
            "corner_high_hz": {"typ": _r(c["typ"]["f_hi_hz"], 0), "worst": _r(ex["f_hi_hz"]["min"][0], 0)},
            "corners_searched": c["n_combinations"]}
    out["note"] = ("lowest and highest are the pointwise extremes over the ten parameter sets that give the lowest and highest gain at 20 kHz, 100 kHz, 1 MHz, 2 MHz and 3 MHz "
                   "(each the exact extreme at its own point; between the points an estimate, not a search of every corner)")
    return out


def decimator_q(a: dict) -> dict:
    d = a["decimator"]
    dec = IN.decimator()["items"]
    v = lambda k: dec[k]["value"]  # noqa: E731
    fs_in = d["fs_in_hz"]
    h = DEC.quantise(DEC.read_coe(ROOT / IN.decimator()["coefficient_file_local"]), int(v("coefficient_fractional_bits")), int(v("coefficient_width_bits")))
    f = np.array(DEC_F_HZ)
    resp = 20 * np.log10(np.abs(DEC.response(h, f, fs_in)))
    fold = [float(abs(x - round(x / d["fs_out_hz"]) * d["fs_out_hz"])) for x in f]
    w = d["words"]
    n = a["noise"]
    return {
        "filter": {"taps": d["taps"], "coefficient_file": IN.decimator()["coefficient_file_local"], "firmware_commit": IN.decimator()["commit"], "decimation": d["m"], "instances": IN.decimator()["instances"]},
        "rate": {"input_hz": fs_in, "output_hz": d["fs_out_hz"], "nyquist_hz": d["nyquist_out_hz"], "required_output_hz": IN.limit("output_rate_hz"), "decimation_max": IN.limit("decimation_ratio_max")},
        "response": {"frequency_hz": [float(x) for x in f], "gain_db": [_r(x, 2) for x in resp], "output_frequency_hz": [_r(x, 0) for x in fold],
                     "rule": "a tone at f at the converter lands at |f - round(f / fs_out) fs_out| in the output; its amplitude is gain_db at f (absolute, the filter's own gain of 16 included)"},
        "passband": {"peak_db": _r(d["passband"]["peak_db"], 2), "gain_at_20khz_db": _r(d["passband"]["gain_lo_edge_db"], 2), "ripple_db": _r(d["passband"]["ripple_db"], 2), "corner_high_pass_hz": _r(d["passband"]["corner_hz"], 0),
                     "flat_to_hz": d["nyquist_out_hz"]},
        "alias_rejection_db": {"as_built": _r(d["alias_as_built"]["rejection_db"], 2), "required": _r(d["required_db_limit"], 2), "required_goal": _r(d["required_db_goal"], 2),
                               "ideal_reference": "unbounded (brick wall at the output Nyquist frequency)"},
        "noise_folding_penalty_db": {k: _r(d[k]["penalty_db"], 2) for k in ("f_100k", "f_300k", "f_900k")},
        "words": {"coefficient_bits": int(v("coefficient_width_bits")), "coefficient_fraction_bits": int(v("coefficient_fractional_bits")), "data_bits": int(v("data_width_bits")),
                  "accumulator_bits": int(v("accumulator_width_bits")), "output_bits": int(v("output_width_bits")), "rounding": v("rounding_mode") if "rounding_mode" in dec else None,
                  "output_step_accumulator_units": _r(w["step_input_codes"], 1), "output_step_converter_lsb": _r(1 / w["output_codes_per_input_code"], 2), "rounding_rms_input_referred_codes": _r(w["rounding_rms_input_referred_codes"], 3),
                  "full_scale_output_codes": _r(w["sine_fullscale_output_codes"], 0), "output_headroom_db": _r(w["output_headroom_db"], 1)},
        "ideal_reference": {"2msps_nyquist_hz": d["ideal"]["2msps"]["nyquist_hz"], "5msps_nyquist_hz": d["ideal"]["5msps"]["nyquist_hz"], "folded_gain_db": 0.0},
        "images_included": n["images_included"]}


def noise_q(a: dict) -> dict:
    n = a["noise"]
    f = n["f_eval_hz"]
    out: dict = {"band_hz": [n["f_lo_hz"], n["nyquist_hz"]], "frequency_hz": [_r(x, 0) for x in f[::4]], "channels": {}}
    for ch, c in n["channels"].items():
        cases = {}
        for case in NF_CASES:
            s = c["cases"][case]
            cases[case] = {"front_end": {k: _r(x, 3) for k, x in s["front_end"].items()},
                           "nf_db": {"at_100khz": {"as_built": _r(s["nf_100k_as_built_db"], 2), "ideal": _r(s["nf_100k_ideal_db"], 2)},
                                     "band": {"as_built": _r(s["nf_band_as_built_db"], 2), "ideal": _r(s["nf_band_ideal_db"], 2), "ideal_5msps_to_2p5mhz": _r(s["nf_band_ideal_5msps_db"], 2)}},
                           "firmware_share_db": {"at_100khz": _r(s["nf_100k_as_built_db"] - s["nf_100k_ideal_db"], 2), "band": _r(s["nf_band_as_built_db"] - s["nf_band_ideal_db"], 2)},
                           "floor_dbm_hz": {"at_100khz": {"as_built": _r(s["floor_100k_as_built_dbm_hz"], 2), "ideal": _r(s["floor_100k_ideal_dbm_hz"], 2)}},
                           "floor_dbm": {"band": {"as_built": _r(s["floor_band_as_built_dbm"], 2), "ideal": _r(s["floor_band_ideal_dbm"], 2)}},
                           "floor_dbfs_hz_at_100khz": {"as_built": _r(s["dbfs_hz_100k_as_built"], 2), "ideal": _r(s["dbfs_hz_100k_ideal"], 2)},
                           "temperatures_c": {k: _r(x, 1) for k, x in s["temps_c"].items()}}
        for case in ("vented", "worst_hot"):
            s = c["cases"][case]
            cases[case]["floor_curve_dbm_hz"] = {"as_built": [_r(x, 2) for x in s["floor_curve_dbm_hz"][::4]], "ideal": [_r(x, 2) for x in s["floor_curve_ideal_dbm_hz"][::4]],
                                                 "dbfs_hz_at_converter_as_built": [_r(x, 2) for x in s["dbfs_hz_curve"][::4]]}
        out["channels"][ch] = cases
    out["typical_case"] = "vented (25 C ambient, typical parts, converter SNR typical, U45 noise typical)"
    out["worst_case"] = "worst_hot: sheet-limit front end, hot corner local temperatures, tolerance corner of lowest IF gain, U45 noise maximum, converter SNR minimum"
    out["jitter"] = {"clock_s_rms": n["jitter"]["clock_s_rms"], "snr_1mhz_db": _r(n["jitter"]["snr_clock_1mhz_db"], 1), "snr_2mhz_db": _r(n["jitter"]["snr_clock_2mhz_db"], 1),
                     "note": "signal dependent (scales with the tone), not part of the floor"}
    return out


def full_scale_q() -> dict:
    return {"peak_v_differential": Z.ADC_FS_PEAK_V, "bits": Z.ADC_BITS, "lsb_v": Z.LSB_V, "sine_power_v2": Z.FS_SINE_POWER_V2, "sense": "SENSE tied to 3V0 (VDD): +-1 V range (ltc2292 p12)",
            "conversion": "level_dbfs = 20 log10(v_peak / 1 V) at the converter pins; level at the antenna port = level at the pins - IF gain - front-end gain (rf_chain), in dB; the 200 ohm sheet reference of the IF gain applies"}


def leakage_q() -> dict:
    pk, st, iso, lin = _rows("ifa04_headroom_fs"), _rows("ifa04_step"), _rows("ifa04_iso_full_scale"), _rows("ifa04_lin_peak")
    return {"isolation_assumed_db": IN.leakage()["isolation_db"], "isolation_status": "placeholder (spec/targets.yaml tx_rx_isolation_db, open: the user's antennas)",
            "peak_headroom_db": {"typ": _r(pk["typ"], 2), "worst": _r(pk["worst"], 2), "note": "negative: U45 clips at the placeholder isolation, the peak is its rail"},
            "unclipped_peak_dbfs": {"typ": _r(lin["typ"], 2), "worst": _r(lin["worst"], 2)},
            "ramp_start_step_v": {"typ": _r(st["typ"], 3), "worst": _r(st["worst"], 3)},
            "isolation_for_full_scale_db": {"typ": _r(iso["typ"], 2), "worst": _r(iso["worst"], 2)},
            "ramps_to_settle": {"typ": int(_rows("ifa04_settle_ramps")["typ"]), "worst": int(_rows("ifa04_settle_ramps")["worst"])}}


def quantities(a: dict) -> dict:
    ph_note = "placeholder only through the clocks and rf_chain hand-over flags (isolation, delay and target set values are the user's); the front-end gain and noise figure are not placeholders in rf_chain.front_end_gain_nf"
    return {
        "if_gain_vs_frequency": {"value": if_gain(a), "unit": "dB", "case": "typical: nominal parts, mixer output resistance 240 ohm; lowest / highest: tolerance corners and mixer output resistance 120 ohm to open, U45 gain-bandwidth at its sheet minimum for the lowest",
                                 "validity_range": VALID_IF, "placeholder": False, "depends_on": []},
        "decimator_response": {"value": decimator_q(a), "unit": "dB, Hz, bits", "case": "the as-built firmware (commit cb7f097): FIR Compiler instance per channel, coefficients of fir_hpf_400khz_gain16.coe quantised to 11 fractional bits, decimation 20 at 40 MSPS",
                               "validity_range": "20 kHz to 20 MHz at the converter (the Nyquist band of the 40 MHz clock); the response is a direct DFT of the quantised coefficients; the output word keeps the top 16 of 32 accumulator bits (assumption A-OUTPUT-BITS: the .xci gives the widths, not which bits)",
                               "placeholder": False, "depends_on": []},
        "board_noise_figure": {"value": noise_q(a), "unit": "dB, dBm/Hz, dBm", "case": "per channel and case (vented, still, hot, worst_hot), antenna port to the decimated samples, as built and with an ideal brick-wall decimator at the output Nyquist frequency; kT0 = -174.0 dBm/Hz",
                               "validity_range": "20 kHz to the output Nyquist frequency of 1 MHz (as built); the ideal reference at 5 MSPS covers 20 kHz to 2.5 MHz; " + ph_note,
                               "placeholder": True, "depends_on": ["rf_chain.front_end_gain_nf", "thermal.local_temperature_per_part", "clocks.clock_jitter_adc"]},
        "converter_full_scale": {"value": full_scale_q(), "unit": "V, dBFS", "case": "LTC2292 U8 with SENSE at VDD", "validity_range": "converter pins differential, 1 V peak = 0 dBFS", "placeholder": False, "depends_on": []},
        "leakage_at_converter": {"value": leakage_q(), "unit": "dB, dBFS, V, ramps", "case": "100 ramps of the as-built chirp (100 us ramp, 10 us gap) from the DC operating point, LTspice with the LT6231 subcircuit for U45, at the placeholder 40 dB isolation; typ / high leakage level of rf_chain",
                                 "validity_range": "the isolation, the leakage delay and the mixer's IF output resistance are placeholders or unpublished; isolation below the rf_chain compression value scales one dB per dB as an upper bound; " + ph_note,
                                 "placeholder": True, "depends_on": ["rf_chain.tx_rx_leakage", "rf_chain.mixer_if_source", "clocks.chirp_timing"]},
    }


def main() -> int:
    a = survey.analyses()
    qs = quantities(a)
    files = sorted((HERE / "models").glob("*.py")) + [HERE / "publish.py", HERE / "survey.py", HERE / "views.py", HERE / "inputs.py", SURVEY_JSON]
    out = HO.write_handover("if_adc", producer=PRODUCER, producer_hash_val=HO.producer_hash(files), quantities=qs, consumes=["power", "thermal", "clocks", "rf_chain"])
    print(f"wrote {out.relative_to(ROOT)} ({len(qs)} quantities)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
