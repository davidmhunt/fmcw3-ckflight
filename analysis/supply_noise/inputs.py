#!/usr/bin/env python3
"""Inputs of `analysis/supply_noise/` (`brd-06` step 1): read from the hand-overs, the specs and the datasheet constants, never recomputed.

    ./run uv run python analysis/supply_noise/inputs.py     # what each hand-over gives and what is missing

  buck(ref)            power.yaml `buck_operating_point`: operating point of U17, U18 or U19 (rail, ripple current min / typ / max, load, duty inputs)
  fsw_hz()             switching frequency (min, typ, max) of the LMR51420: the sheet's 0.95, 1.10, 1.25 MHz (`_shared/parts/lmr51420.py`, p5)
  rail_net(rail)       power.yaml `rail_setpoints`: the net of a rail; rail_v(rail, case) its voltage (typical / ambient min and max)
  rail_load(rail)      power.yaml `rail_load_current`: typical and maximum load of a rail
  rail_at_pin(ref)     power.yaml `rail_voltage_at_pin` rows of a part (the supply pins of the netlist cross-check against these)
  v12_input_caps()     power.yaml `input_capacitance`: the 12 V caps and the jack cap, per part and per group, derated min / typ / max, ESR
  v12_inductance()     layout.yaml `v12_trace_inductance`: pair inductances of the 12 V pour with their low / high
  step(ref)            power.yaml `regulator_step_response`: step, peak deviation and recovery of a regulator (the output impedance of the library comes from it)
  pll(f_ghz, case)     clocks.yaml `loop_transfer`: the tune line to output phase transfer (rad per volt) by offset, and `linear_loop_stable`
  vco_kv(f_ghz)        clocks.yaml `vco_tuning`: tuning gain at 25 C (Hz per V, the sensitivity curve) at the band points
  phase_noise(f, case) clocks.yaml `phase_noise`: total and by source, dBc/Hz by offset
  chirp()              clocks.yaml `chirp_timing`: the as-built host chirp at the 40 MHz PFD (`main`) and the 20 MHz case (`special`)
  adc_clock()          clocks.yaml `clock_frequencies`: the ADC sample rate and the decimated output rate
  front_end(ch, case)  rf_chain.yaml `front_end_gain_nf`; tx_power(); leakage() (placeholder isolation); mixer_if_source() (placeholder)
  if_gain(ch)          if_adc.yaml `if_gain_vs_frequency`: typical, lowest and highest IF gain by frequency
  decimator()          if_adc.yaml `decimator_response`: the as-built filter's gain by input frequency, the output rate
  board_nf()           if_adc.yaml `board_noise_figure`: the floor at the antenna port by IF frequency, typical and worst
  converter()          if_adc.yaml `converter_full_scale`: the converter's full scale; leakage_at_converter() its leakage level (a placeholder)
  limit(id)            spec/limits.yaml through tools/limits.py (never typed into a model)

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
BUCKS = ("U17", "U18", "U19")
CHANNELS = ("RX1", "RX2")
# The sensitive supply pins of the board (step 1): the part, what it is, and the pins the netlist puts on a supply net (models/pins.py checks them).
SENSITIVE = {
    "U10": "VCO (HMC431LP4)", "U1": "PLL (ADF4158)", "U7": "tune amplifier (TLV172)", "U14": "power amplifier (QPA9501)",
    "U9": "gain block RX1 (TRF37A73)", "U13": "gain block RX2 (TRF37A73)", "U11": "LNA RX1 (SKY65404)", "U16": "LNA RX2 (SKY65404)",
    "U29": "mixer (ADL5802)", "U45": "IF amplifier (LT6232)", "U8": "converter (LTC2292)", "Y2": "reference TCXO (TG2520SMN)", "U6": "clock buffer (PL133-37)"}


def _load(path: pathlib.Path):
    return yaml.load(path.read_text(), Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))


@functools.lru_cache(maxsize=None)
def _ho(name: str) -> dict:
    return _load(HO / f"{name}.yaml")["quantities"]


def placeholder(owner: str, quantity: str) -> bool:
    return bool(_ho(owner)[quantity]["placeholder"])


# ----------------------------------------------------------------------------------------------------------------------- power
def buck(ref: str) -> dict:
    """The operating point of one buck (power.yaml buck_operating_point) with its rail, ripple current min / typ / max and load."""
    r = dict(_ho("power")["buck_operating_point"]["value"][ref])
    return {"ref": ref, "rail": r["rail"], "inductor": r["inductor"], "l_nom_h": r["l_nom_uh"] * 1e-6, "ripple_a": {"min": r["ripple_min_a"], "typ": r["ripple_typ_a"], "max": r["ripple_max_a"]},
            "i_out_a": {"typ": r["i_out_typ_a"], "max": r["i_out_max_a"]}, "t_on_typ_s": r["t_on_typ_ns"] * 1e-9, "t_on_worst_s": r["t_on_worst_ns"] * 1e-9,
            "folds_in_range": bool(r["folds_in_range"]), "fsw_typ_hz": r["fsw_typ_khz"] * 1e3, "fsw_max_hz": r["fsw_max_khz"] * 1e3}


def fsw_hz() -> dict:
    """Switching frequency of the LMR51420 (sheet p5): minimum, typical and maximum, Hz; the minimum is the sheet's (the power hand-over carries typical and maximum)."""
    from analysis._shared.parts import lmr51420 as B
    return {"min": float(B.FSW_MIN_HZ), "typ": float(B.FSW_TYP_HZ), "max": float(B.FSW_MAX_HZ)}


def rail_net(rail: str) -> str:
    return _ho("power")["rail_setpoints"]["value"][rail]["net"]


def rail_nets() -> dict[str, str]:
    return {k: v["net"] for k, v in _ho("power")["rail_setpoints"]["value"].items()}


def rail_v(rail: str, case: str = "typ") -> dict:
    """Voltage of a rail: {'nom','min','max'} from power.yaml rail_setpoints (case typ, ambient or rated_bound)."""
    c = _ho("power")["rail_setpoints"]["value"][rail]["cases"][case]
    return {"nom": c["nom_v"], "min": c["min_v"], "max": c["max_v"]}


def rail_load(rail: str) -> dict:
    r = _ho("power")["rail_load_current"]["value"]["rails"][rail]
    return {"typ_a": r["typ_a"], "max_a": r["max_a"], "max_without_assumptions_a": r["max_without_assumptions_a"]}


def load_item(item_id: str) -> dict:
    """One load of power.yaml `rail_load_current.loads` by id (U29's VPOS feed is `u29_vpos`): typical and maximum current, A."""
    for r in _ho("power")["rail_load_current"]["value"]["loads"]:
        if r["id"] == item_id:
            return {"ref": r["ref"], "rail": r["rail"], "typ_a": float(r["typ_a"]), "max_a": float(r["max_a"])}
    raise KeyError(item_id)


def bead_dcr_ohm() -> dict:
    """DC resistance of the BLM18PG181SN1D beads (FB13 in the mixer's supply): the sheet's 0.09 ohm initial maximum (typical case; the sheet gives no typical) and 0.18 ohm after testing (worst), the
    values power.yaml uses for FB13 (`_shared/parts/passives.py`, murata BLM18PG sheet p1)."""
    from analysis._shared.parts import passives as PS
    return {"typ": float(PS.BLM18PG_DCR_INIT_MAX_OHM), "worst": float(PS.BLM18PG_DCR_POST_MAX_OHM)}


def regulator_input_a(ref: str) -> dict:
    """power.yaml `rail_load_current.regulator_inputs`: the total current a regulator draws from its input rail (typical and maximum, A), the PA's step included (U22: 0.842 A typical, 1.074 A maximum)."""
    for r in _ho("power")["rail_load_current"]["value"]["regulator_inputs"]:
        if r["ref"] == ref:
            return {"typ_a": float(r["typ_a"]), "max_a": float(r["max_a"]), "rail_in": r["rail_in"], "rail_out": r["rail_out"]}
    raise KeyError(ref)


def rail_at_pin(ref: str) -> list[dict]:
    return [dict(r) for r in _ho("power")["rail_voltage_at_pin"]["value"] if r["part"] == ref]


def v12_input_caps() -> dict:
    """The 12 V input capacitors per part (derated min / typ / max in uF) and per group, with the group ESR (ohm); the jack capacitor C64 is ahead of FB11."""
    v = _ho("power")["input_capacitance"]["value"]
    return {g: {"parts": {p["ref"]: {"nom_uf": p["nominal_uf"], "min_uf": p["min_uf"], "typ_uf": p["typ_uf"], "max_uf": p["max_uf"]} for p in v[g]["parts"]},
                "min_f": v[g]["min_f"], "typ_f": v[g]["typ_f"], "max_f": v[g]["max_f"], "esr_ohm": v[g]["esr_typ_ohm"]} for g in ("rail", "jack")}


def v12_inductance() -> dict:
    """Pair inductances of the 12 V pour, nH: {pair: {'typ','low','high'}} (layout.yaml v12_trace_inductance)."""
    p = _ho("layout")["v12_trace_inductance"]["value"]["pairs"]
    return {k: {"typ_nh": v["l_nh"], "low_nh": v["low_nh"], "high_nh": v["high_nh"], "from": v["from"], "to": v["to"], "mm": v["shortest_path_mm"]} for k, v in p.items()}


def step(ref: str) -> dict:
    r = _ho("power")["regulator_step_response"]["value"][ref]
    return {"rail": r["rail"], "kind": r["kind"], "step_a": r["step_typ_a"], "step_max_a": r["step_max_a"], "peak_typ_v": r["peak_dev_typ_v"], "peak_worst_v": r["peak_dev_worst_v"],
            "t20_typ_us": r["t20_typ_us"], "t20_worst_us": r["t20_worst_us"], "edge_s": r["edge_s"]}


def output_caps(ref: str) -> dict:
    r = _ho("power")["output_capacitance"]["value"][ref]
    return {"rail": r["rail"], "kind": r["kind"], "min_f": r["min_f"], "typ_f": r["typ_f"], "max_f": r["max_f"], "esr_ohm": r["esr_typ_ohm"]}


# ----------------------------------------------------------------------------------------------------------------------- clocks
def pll(f_ghz: float, case: str = "main") -> dict | None:
    """The tune line to output phase transfer at one band point and PFD case ('main' 40 MHz as built, 'special' 20 MHz): offsets (Hz) and |H| in dB (rad/V)."""
    t = _ho("clocks")["loop_transfer"]["value"].get(f"{f_ghz:.2f}@{case}")
    if t is None:
        return None
    return {"offset_hz": [float(x) for x in t["offset_hz"]], "tune_to_out_db": [float(x) for x in t["tune_to_out_rad_per_v_mag_db"]], "closed_db": [float(x) for x in t["closed_mag_db"]],
            "stable": bool(t["linear_loop_stable"]), "pm_deg": t["pm_deg_nominal"], "fc_hz": t["crossover_hz_nominal"], "kv_hz_per_v": t["kv_hz_per_v"], "n": t["n"], "vtune_v": t["vtune_v"], "label": t["label"]}


def pll_points() -> list[str]:
    return sorted(_ho("clocks")["loop_transfer"]["value"].keys())


def vco_tuning() -> dict:
    v = _ho("clocks")["vco_tuning"]["value"]
    return {"f_ghz": list(v["f_ghz"]), "kv_25c_hz_per_v": list(v["kv_hz_per_v"]["25C"]), "kv_slope_25c_hz_per_v": list(v["kv_slope_hz_per_v"]["25C"]), "vtune_25c_v": list(v["vtune_v"]["25C"])}


def phase_noise(f_ghz: float, case: str = "main") -> dict | None:
    p = _ho("clocks")["phase_noise"]["value"].get(f"{f_ghz:.2f}@{case}")
    if p is None:
        return None
    return {"offset_hz": list(p["offset_hz"]), "total_dbc_hz": list(p["total_dbc_hz"]), "by_source": dict(p["by_source_dbc_hz"]), "stable": bool(p["linear_loop_stable"])}


def chirp() -> dict:
    c = _ho("clocks")["chirp_timing"]["value"]
    out = {}
    for case in ("asbuilt@main", "asbuilt@special"):
        r = c[case]
        out[case.split("@")[1]] = {"label": r["label"], "ramp_s": float(r["ramp_s"]), "delay_s": float(r["delay_s"]), "sweep_hz": float(r["sweep_hz"]), "slope_hz_per_s": float(r["slope_hz_per_s"]),
                                   "repetition_hz": float(r["repetition_hz"])}
    return out


def clock_hz(name: str) -> float:
    """A clock of clocks.yaml `clock_frequencies` by name ('y2', 'u6_clk1', 'u6_clk2', 'adf4158_refin', ...), Hz."""
    return float(_ho("clocks")["clock_frequencies"]["value"][name]["hz"])


def adc_clock() -> dict:
    f = _ho("clocks")["clock_frequencies"]["value"]
    return {"adc_sample_rate_hz": float(f["adc_sample_rate"]["hz"]), "adc_output_rate_hz": float(f["adc_output_rate"]["hz"])}


# ----------------------------------------------------------------------------------------------------------------------- rf_chain, if_adc
def front_end(ch: str, case: str) -> dict:
    d = _ho("rf_chain")["front_end_gain_nf"]["value"][ch][case]
    return {"gain_db": float(d["gain_db"]), "nf_db": float(d["nf_db"])}


def tx_power() -> dict:
    v = _ho("rf_chain")["tx_power"]["value"]["at_sma"]
    return {"typ_dbm": float(v["typ_dbm"]), "low_dbm": float(v["low_dbm"]), "high_dbm": float(v["high_dbm"])}


def leakage() -> dict:
    q = _ho("rf_chain")["tx_rx_leakage"]
    return {**q["value"], "placeholder": bool(q["placeholder"])}


def mixer_if_source() -> dict:
    q = _ho("rf_chain")["mixer_if_source"]
    return {**q["value"], "placeholder": bool(q["placeholder"])}


def if_gain(ch: str = "RX1") -> dict:
    g = _ho("if_adc")["if_gain_vs_frequency"]["value"]
    c = g["channels"][ch]
    return {"frequency_hz": [float(f) for f in g["frequency_hz"]], "typ_db": [float(x) for x in c["typ_db"]], "lowest_db": [float(x) for x in c["lowest_db"]], "highest_db": [float(x) for x in c["highest_db"]]}


def decimator() -> dict:
    d = _ho("if_adc")["decimator_response"]["value"]
    return {"frequency_hz": [float(f) for f in d["response"]["frequency_hz"]], "gain_db": [float(x) for x in d["response"]["gain_db"]], "input_hz": float(d["rate"]["input_hz"]),
            "output_hz": float(d["rate"]["output_hz"]), "decimation": int(d["filter"]["decimation"])}


def board_nf(ch: str = "RX1") -> dict:
    n = _ho("if_adc")["board_noise_figure"]["value"]
    c = n["channels"][ch]
    return {"frequency_hz": [float(f) for f in n["frequency_hz"]], "typ_dbm_hz": [float(x) for x in c["vented"]["floor_curve_dbm_hz"]["as_built"]],
            "worst_dbm_hz": [float(x) for x in c["worst_hot"]["floor_curve_dbm_hz"]["as_built"]], "ideal_typ_dbm_hz": [float(x) for x in c["vented"]["floor_curve_dbm_hz"]["ideal"]],
            "ideal_worst_dbm_hz": [float(x) for x in c["worst_hot"]["floor_curve_dbm_hz"]["ideal"]], "band_hz": [float(x) for x in n["band_hz"]], "placeholder": placeholder("if_adc", "board_noise_figure")}


def if_gain_reference_ohm() -> float:
    """The sheet load the IF gain refers to, ohm: if_adc.yaml `if_gain_vs_frequency.reference` carries it as text ("... into its 200 ohm sheet load ...") and no numeric field, so it is read from that
    sentence; a hand-over that stops naming it makes this raise, not fall back to a typed value."""
    import re
    ref = _ho("if_adc")["if_gain_vs_frequency"]["value"]["reference"]
    m = re.search(r"([0-9.]+)\s*ohm", ref)
    if m is None:
        raise ValueError("if_adc.yaml if_gain_vs_frequency.reference no longer names the sheet load in ohm")
    return float(m.group(1))


def if_gain_table_end_hz() -> float:
    """The last frequency of the IF gain table of if_adc (the highest frequency a tone is judged at)."""
    return float(_ho("if_adc")["if_gain_vs_frequency"]["value"]["frequency_hz"][-1])


def if_band_hz() -> tuple[float, float]:
    """The IF band of if_adc `board_noise_figure` (lower and upper edge, Hz)."""
    b = _ho("if_adc")["board_noise_figure"]["value"]["band_hz"]
    return float(b[0]), float(b[1])


def converter() -> dict:
    v = _ho("if_adc")["converter_full_scale"]["value"]
    return {"peak_v_differential": float(v["peak_v_differential"]), "bits": int(v["bits"]), "lsb_v": float(v["lsb_v"])}


def leakage_at_converter() -> dict:
    q = _ho("if_adc")["leakage_at_converter"]
    return {**q["value"], "placeholder": bool(q["placeholder"])}


@functools.lru_cache(maxsize=None)
def _limits() -> dict:
    return LIM.load()


def limit(i: str, goal: bool = False) -> float:
    return LIM.value(_limits(), i, goal=goal)


def target(key: str) -> float:
    return TGT.value(TGT.load(), key)


def missing() -> dict[str, list[str]]:
    """What no hand-over carries for this domain's parts: sensitive parts with no rail row in power.yaml."""
    return {"sensitive_parts_without_rail_row": [r for r in SENSITIVE if not rail_at_pin(r)]}


def main() -> int:
    for r in BUCKS:
        b = buck(r)
        print(f"  {r} {b['rail']:4s} ripple min/typ/max {b['ripple_a']['min']:.4f}/{b['ripple_a']['typ']:.4f}/{b['ripple_a']['max']:.4f} A  load typ/max {b['i_out_a']['typ']:.3f}/{b['i_out_a']['max']:.3f} A")
    print("fsw", fsw_hz())
    v12 = v12_input_caps()
    print("12 V caps (uF min/typ/max)", {g: (round(v12[g]["min_f"] * 1e6, 3), round(v12[g]["typ_f"] * 1e6, 3), round(v12[g]["max_f"] * 1e6, 3)) for g in v12})
    print("12 V pairs (nH)", {k: (v["low_nh"], v["typ_nh"], v["high_nh"]) for k, v in v12_inductance().items()})
    for p in pll_points():
        t = pll(float(p.split("@")[0]), p.split("@")[1])
        print(f"  pll {p:14s} stable {t['stable']!s:5s} PM {t['pm_deg']} deg  fc {t['fc_hz']:.0f} Hz")
    print("chirp", chirp())
    print("adc clock", adc_clock())
    for ch in CHANNELS:
        print("front end", ch, front_end(ch, "vented"), front_end(ch, "worst_hot"))
    print("leakage", {k: v for k, v in leakage().items() if k in ("isolation_db", "delay_s", "beat_hz", "placeholder")})
    g = if_gain("RX1")
    print("if gain typ at", g["frequency_hz"][:3], g["typ_db"][:3], "...")
    print("converter", converter(), "decimator out", decimator()["output_hz"])
    print("missing", missing())
    return 0


if __name__ == "__main__":
    sys.exit(main())
