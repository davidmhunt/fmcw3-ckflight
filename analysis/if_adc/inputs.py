#!/usr/bin/env python3
"""Inputs of `analysis/if_adc/` (`brd-05` step 1): read from the hand-overs, the specs and the firmware extract, never recomputed.

    ./run uv run python analysis/if_adc/inputs.py          # what was found for U45, U8 and the chain, and what is missing

  rail_at_pin(ref)      power.yaml `rail_voltage_at_pin` rows of the part (typ, min, max volt at its supply pins)
  local_temp(ref)       thermal.yaml `local_temperature_per_part`: {case_key: degC}, the headline, hot and cold readings
  adc_clock()           clocks.yaml `clock_frequencies`: the ADC sample rate and the decimated output rate as built
  chirp()               clocks.yaml `chirp_timing`: the as-built host chirp at the 40 MHz PFD (`main`) and the 20 MHz case (`special`)
  jitter()              clocks.yaml `clock_jitter_adc`: rms jitter of the ADC clock and the sheet's aperture jitter
  front_end(ch, case)   rf_chain.yaml `front_end_gain_nf`: SMA-to-mixer-IF-output gain and noise figure per channel and case
  mixer_core()          rf_chain.yaml `mixer_core`: the mixer's conversion gain (sheet basis) and noise figure
  mixer_if_source()     rf_chain.yaml `mixer_if_source`: IF source impedance and the leakage level (a placeholder)
  leakage()             rf_chain.yaml `tx_rx_leakage`: the leakage beat and the isolation (a placeholder)
  limit(id)             spec/limits.yaml through tools/limits.py (never typed into a model)
  decimator()           spec/firmware/decimator.yaml: the as-built decimator, each item with its file and line at firmware cb7f097

`missing()` lists what no hand-over carries for the parts of this domain, so the models say "not on file" instead of inventing a number.
"""
from __future__ import annotations

import functools
import pathlib
import sys

import yaml

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import limits as LIM  # noqa: E402
import targets as TGT  # noqa: E402

HO = ROOT / "analysis" / "_shared" / "handover"
HEADLINE_CASE = "still/typ/typ/none"          # thermal.yaml headline: still air, typical dissipation, 25 C ambient, no radiation
CORNER_CASES = ("still/max/req_max/none", "vented/typ/req_min/none")   # hottest and coldest of the required 0 to 70 C span
VENTED_CASE = "vented/typ/typ/none"            # rf_chain's headline for gains and noise figures: vented, typical dissipation, 25 C
# The parts of this domain that make heat or take a supply rail.
SUPPLIED = {"U45": "IF amplifier (LT6232)", "U8": "converter (LTC2292)", "U29": "mixer (its IF source)"}
CHANNELS = ("RX1", "RX2")


def _load(path: pathlib.Path):
    return yaml.load(path.read_text(), Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))


@functools.lru_cache(maxsize=None)
def _ho(name: str) -> dict:
    return _load(HO / f"{name}.yaml")["quantities"]


def rail_at_pin(ref: str) -> list[dict]:
    return [dict(r) for r in _ho("power")["rail_voltage_at_pin"]["value"] if r["part"] == ref]


def local_temp(ref: str) -> dict | None:
    t = _ho("thermal")["local_temperature_per_part"]["value"]
    series = t["t_local_c"].get(ref)
    if series is None:
        return None
    by_case = dict(zip(t["case_order"], series))
    return {"by_case": by_case, "headline_c": by_case[HEADLINE_CASE], "vented_c": by_case[VENTED_CASE],
            "hot_c": by_case[CORNER_CASES[0]], "cold_c": by_case[CORNER_CASES[1]],
            "headline_case": HEADLINE_CASE, "vented_case": VENTED_CASE, "hot_case": CORNER_CASES[0], "cold_case": CORNER_CASES[1]}


def rail_v(ref: str, rail: str) -> dict:
    """Voltage of one rail at the supply pins of `ref` from power.yaml: {'min': , 'typ': , 'max': } in volts (the first pin group of that rail), rounded to the millivolt."""
    rows = [r for r in rail_at_pin(ref) if r["rail"] == rail]
    if not rows:
        raise KeyError(f"power.yaml has no rail_voltage_at_pin row of {ref} on {rail}")
    r = rows[0]
    return {k: round(float(r[f"{k}_v"]), 3) for k in ("min", "typ", "max")}      # the hand-over carries 3.333333 V: the millivolt is the precision of the rail table


def mixer_r_out_ohm() -> float:
    """Differential output impedance of the mixer, rf_chain.yaml mixer_if_source (the sheet gives it at 200 MHz only)."""
    return float(mixer_if_source()["source_impedance_ohm_differential"])


def adc_clock() -> dict:
    f = _ho("clocks")["clock_frequencies"]["value"]
    return {"adc_sample_rate_hz": float(f["adc_sample_rate"]["hz"]), "adc_output_rate_hz": float(f["adc_output_rate"]["hz"]),
            "source": f["adc_sample_rate"]["source"], "status": f["adc_sample_rate"]["status"]}


def chirp() -> dict:
    c = _ho("clocks")["chirp_timing"]["value"]
    out = {}
    for case in ("asbuilt@main", "asbuilt@special"):
        r = c[case]
        out[case.split("@")[1]] = {"label": r["label"], "ramp_s": float(r["ramp_s"]), "delay_s": float(r["delay_s"]), "sweep_hz": float(r["sweep_hz"]),
                                   "slope_hz_per_s": float(r["slope_hz_per_s"]), "repetition_hz": float(r["repetition_hz"]), "status": r["chirp_status"]}
    return out


def jitter() -> dict:
    j = _ho("clocks")["clock_jitter_adc"]["value"]
    return {"clock_s_rms": float(j["clock_s_rms"]), "adc_aperture_s_rms": float(j["adc_aperture_s_rms"]), "total_s_rms": float(j["total_s_rms"]),
            "snr_db": j["snr_db"], "basis": j["basis"]}


def front_end(ch: str, case: str) -> dict:
    """Gain and noise figure from the SMA to the mixer IF output of one channel in one case: vented, still, hot, worst_hot (rf_chain.yaml)."""
    d = _ho("rf_chain")["front_end_gain_nf"]["value"][ch][case]
    return {"gain_db": float(d["gain_db"]), "nf_db": float(d["nf_db"])}


def mixer_core() -> dict:
    return dict(_ho("rf_chain")["mixer_core"]["value"])


def mixer_if_source() -> dict:
    q = _ho("rf_chain")["mixer_if_source"]
    return {**q["value"], "placeholder": bool(q["placeholder"])}


def tx_power() -> dict:
    """TX power at the SMA from rf_chain: typical and low (hot corner, sheet-minimum gains), dBm; the status is the hand-over's."""
    q = _ho("rf_chain")["tx_power"]
    v = q["value"]["at_sma"]
    return {"typ_dbm": float(v["typ_dbm"]), "low_dbm": float(v["low_dbm"]), "high_dbm": float(v["high_dbm"]), "placeholder": bool(q["placeholder"])}


def leakage() -> dict:
    q = _ho("rf_chain")["tx_rx_leakage"]
    return {**q["value"], "placeholder": bool(q["placeholder"])}


@functools.lru_cache(maxsize=None)
def _limits() -> dict:
    return LIM.load()


def limit(i: str, goal: bool = False) -> float:
    return LIM.value(_limits(), i, goal=goal)


def target(key: str) -> float:
    """A design target of spec/targets.yaml (if_min_hz, if_max_hz, if_max_stretch_hz, sample_rate_hz)."""
    return TGT.value(TGT.load(), key)


@functools.lru_cache(maxsize=None)
def decimator() -> dict:
    return _load(ROOT / "spec" / "firmware" / "decimator.yaml")


def missing() -> dict[str, list[str]]:
    """What no hand-over carries: supplied parts with no rail row or no local temperature."""
    return {"supplied_parts_without_rail_row": [r for r in SUPPLIED if r != "U29" and not rail_at_pin(r)],
            "supplied_parts_without_local_temperature": [r for r in SUPPLIED if local_temp(r) is None]}


def main() -> int:
    for ref, note in SUPPLIED.items():
        for r in rail_at_pin(ref):
            print(f"  rail {ref:4s} {note:26s} {r['rail']:8s} {r['pin_group']:30s} typ {r['typ_v']:.3f} min {r['min_v']:.3f} max {r['max_v']:.3f} V  {r['status']}")
        t = local_temp(ref)
        print(f"  temp {ref:4s} " + ("none" if t is None else f"vented {t['vented_c']:.1f} C, headline {t['headline_c']:.1f} C, cold {t['cold_c']:.1f} C, hot {t['hot_c']:.1f} C"))
    print("adc clock", adc_clock())
    print("chirp", chirp())
    print("jitter", {k: v for k, v in jitter().items() if k != "basis"})
    for ch in CHANNELS:
        for case in ("vented", "still", "hot", "worst_hot"):
            print(f"  front end {ch} {case:9s}", front_end(ch, case))
    print("mixer", mixer_core()["gain_db"], mixer_core()["nf_db"], "if source", mixer_if_source()["source_impedance_ohm_differential"])
    print("limits", {k: limit(k) for k in ("if_flatness_db", "alias_rejection_db", "output_rate_hz", "decimation_ratio_max")})
    d = decimator()
    print("decimator", {k: v["value"] for k, v in d["items"].items()})
    print("missing", missing())
    return 0


if __name__ == "__main__":
    sys.exit(main())
