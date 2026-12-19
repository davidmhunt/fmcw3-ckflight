#!/usr/bin/env python3
"""Inputs of `analysis/spurs/` (`brd-10` step 1): read from the hand-overs and `spec/`, never recomputed.

    ./run uv run python analysis/spurs/inputs.py     # what the five hand-overs give and what is not published

Consumes ONLY: `power`, `clocks`, `rf_chain`, `if_adc`, `supply_noise` hand-overs, plus `spec/` (`limits.yaml`,
`targets.yaml`, `firmware/decimator.yaml`, `regulatory.md`). A source or level no hand-over publishes is listed
as "not published" and flagged, never estimated.
"""
from __future__ import annotations

import functools
import pathlib
import re
import sys
from typing import Any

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


def _load(path: pathlib.Path) -> Any:
    return yaml.load(path.read_text(), Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))


@functools.lru_cache(maxsize=None)
def _ho(name: str) -> dict:
    return _load(HO / f"{name}.yaml")["quantities"]


@functools.lru_cache(maxsize=None)
def _ho_meta(name: str) -> dict:
    d = _load(HO / f"{name}.yaml")
    return {k: v for k, v in d.items() if k != "quantities"}


def handover_placeholder(owner: str, quantity: str | None = None) -> bool:
    if quantity is None:
        return bool(_ho_meta(owner).get("placeholder", False))
    return bool(_ho(owner)[quantity].get("placeholder", False))


# ----------------------------------------------------------------------------------------------------------------------- power
def bucks() -> dict[str, dict[str, Any]]:
    """Buck operating points (U17, U18, U19): nominal, max, fold-back, and spread from power.yaml and supply_noise.yaml."""
    bop = _ho("power")["buck_operating_point"]["value"]
    # No power quantity gives the minimum switching frequency as a number: power.yaml buck_operating_point.validity_range states it in words
    # ("switching frequency 0.95 to 1.25 MHz"), and supply_noise.yaml tone_spurs carries it as the lowest buck tone it judges. Both are read and
    # must agree (a change in either makes this raise); the derivation is fragile by nature (text and a minimum over published tones).
    sn_spurs = _ho("supply_noise")["tone_spurs"]["value"]["spurs"]
    fsw_tone_hz = min(
        float(v["worst"]["f_tone_hz"])
        for v in sn_spurs.values()
        if v.get("worst") and v["worst"].get("f_tone_hz") and float(v["worst"]["f_tone_hz"]) >= 900e3
    )
    m = re.search(r"switching frequency ([0-9.]+) to ([0-9.]+) MHz", _ho("power")["buck_operating_point"]["validity_range"])
    if m is None:
        raise ValueError("power.yaml buck_operating_point.validity_range no longer states the switching frequency range")
    fsw_min_hz = float(m.group(1)) * 1e6
    if abs(fsw_min_hz - fsw_tone_hz) > 1.0:
        raise ValueError(f"minimum switching frequency: power.yaml text {fsw_min_hz} Hz vs supply_noise lowest tone {fsw_tone_hz} Hz")
    out: dict[str, dict[str, Any]] = {}
    for ref in BUCKS:
        r = bop[ref]
        out[ref] = {
            "ref": ref,
            "rail": r["rail"],
            "inductor": r["inductor"],
            "fsw_min_hz": fsw_min_hz,
            "fsw_typ_hz": float(r["fsw_typ_khz"]) * 1e3,
            "fsw_max_hz": float(r["fsw_max_khz"]) * 1e3,
            "folds_in_range": bool(r["folds_in_range"]),
            "f_fold_worst_hz": float(r["f_fold_worst_khz"]) * 1e3,
            "vin_foldback_typ_v": float(r["vin_foldback_typ_v"]),
            "vin_foldback_worst_v": float(r["vin_foldback_worst_v"]),
        }
    return out


# ----------------------------------------------------------------------------------------------------------------------- clocks
def clock_frequencies() -> dict[str, dict[str, Any]]:
    """All periodic clock sources published in clocks.yaml clock_frequencies."""
    return {k: dict(v) for k, v in _ho("clocks")["clock_frequencies"]["value"].items()}


def pfd_rates() -> dict[str, dict[str, Any]]:
    """ADF4158 PFD rates: main (40 MHz as built) and special (20 MHz)."""
    return {k: dict(v) for k, v in _ho("clocks")["pfd_rate"]["value"].items()}


def reference_accuracy() -> dict[str, Any]:
    """Y2 (40 MHz TCXO) and Y1 (12 MHz crystal) frequency tolerances from clocks.yaml."""
    return dict(_ho("clocks")["reference_accuracy"]["value"])


def chirp_timing() -> dict[str, dict[str, Any]]:
    """As-built, host250, and planning chirp timing from clocks.yaml."""
    out = {k: dict(v) for k, v in _ho("clocks")["chirp_timing"]["value"].items()}
    out.update({k: dict(v) for k, v in _ho("clocks")["chirp_timing_planning"]["value"].items()})
    return out


def pll_spur_positions() -> dict[str, dict[str, Any]]:
    """PLL integer-boundary and PFD sideband positions and reference feedthrough bound from clocks.yaml."""
    return {k: dict(v) for k, v in _ho("clocks")["pll_spur_positions"]["value"].items()}


# ----------------------------------------------------------------------------------------------------------------------- rf_chain
def tx_power() -> dict[str, Any]:
    """TX power at SMA and PA output plane from rf_chain.yaml."""
    return dict(_ho("rf_chain")["tx_power"]["value"])


def tx_harmonics() -> dict[str, Any]:
    """TX harmonic levels (or missing markers) from rf_chain.yaml."""
    return dict(_ho("rf_chain")["tx_harmonics"]["value"])


def tx_rx_leakage() -> dict[str, Any]:
    """TX-to-RX leakage beat and isolation (placeholder) from rf_chain.yaml."""
    return dict(_ho("rf_chain")["tx_rx_leakage"]["value"])


# ----------------------------------------------------------------------------------------------------------------------- if_adc
def board_noise_figure() -> dict[str, Any]:
    """Board noise figure and noise floor per channel and case from if_adc.yaml."""
    return dict(_ho("if_adc")["board_noise_figure"]["value"])


# ----------------------------------------------------------------------------------------------------------------------- supply_noise
def supply_tone_spurs() -> dict[str, dict[str, Any]]:
    """Spur made by each supply tone (decimated antenna-referred dBm and TX dBc) from supply_noise.yaml."""
    return {k: dict(v) for k, v in _ho("supply_noise")["tone_spurs"]["value"]["spurs"].items()}


# ----------------------------------------------------------------------------------------------------------------------- spec
@functools.lru_cache(maxsize=1)
def _limits_loaded() -> dict[str, Any]:
    return LIM.load()


def limit(limit_id: str, goal: bool = False) -> float:
    return float(LIM.value(_limits_loaded(), limit_id, goal=goal))


def target(section: str, key: str) -> dict[str, Any]:
    return dict(TGT.load("default")[section][key])


@functools.lru_cache(maxsize=1)
def firmware_decimator() -> dict[str, Any]:
    """As-built decimator specification from spec/firmware/decimator.yaml."""
    return dict(_load(ROOT / "spec" / "firmware" / "decimator.yaml"))


# ----------------------------------------------------------------------------------------------------------------------- not published
# The ISM band of the plan: ETSI EN 300 440 Table 1 and FCC 47 CFR 15.249(a) both give 5725-5875 MHz (spec/regulatory.md; FCC 15.247 is 5725-5850 MHz).
ISM_BAND_HZ = (5.725e9, 5.875e9)


def excluded_sources() -> list[dict[str, str]]:
    """Periodic sources of the board that the frequency plan does not place, each with its reason (acceptance 2 of brd-10)."""
    return [
        {"id": "mmcm_vco", "source": "U30 MMCM VCO (clk_wiz_0, inside the FPGA)",
         "reason": "its frequency is not in any hand-over (clocks.yaml lists only the 40 MHz and 100 MHz outputs); the outputs are in the plan"},
        {"id": "adc_data_bus", "source": "ADC U8 data bus to U30 (12 bit, channel A on the rising and B on the falling edge)",
         "reason": "data-dependent switching, not a line spectrum; its repetition is the 40 MHz ADC clock, whose harmonics are in the plan"},
        {"id": "usb_fifo_bus", "source": "FT2232H U33 FIFO data and control bus (FT245 synchronous mode assumed)",
         "reason": "data-dependent switching, not a line spectrum; its repetition is the 60 MHz CLKOUT, whose harmonics are in the plan"},
        {"id": "adf4158_spi", "source": "ADF4158 U1 programming interface (SPI clock from U30)",
         "reason": "register-write bursts, not a steady clock; its rate is not in any hand-over"},
        {"id": "fpga_config_clock", "source": "U30 configuration clock (CCLK, fpga_config sheet)",
         "reason": "used to load the bitstream; its rate is not in any hand-over"},
    ]


def level_owner() -> dict[str, str]:
    """Which source of the plan has a level some hand-over publishes (the verdict of its coincidences), and which hand-over: the others are '' (not published)."""
    spurs = supply_tone_spurs()
    prf = ", ".join(sorted(k for k, v in spurs.items() if k.startswith("load_") or k == "pa_keying"))
    buck = ", ".join(sorted(k for k in spurs if k.startswith(("tune_line_buck", "u45", "u8_"))))
    return {
        **{f"buck_{r.lower()}": f"supply_noise tone_spurs {buck}" for r in BUCKS},
        "buck_beat": "",
        **{f"prf_{k}": f"supply_noise tone_spurs {prf}" for k in ("asbuilt", "host250", "planning")},
        "tx_rx_leakage_beat": "rf_chain tx_rx_leakage level_at_lna_input_dbm, wanted-path leakage",
    }


def not_published() -> list[dict[str, str]]:
    """Every source or level that no hand-over publishes: listed as 'not published' and flagged, never estimated."""
    clocks_missing = _ho("clocks")["missing_quantities"]["value"]["items"]
    rf_harm = tx_harmonics()
    return [
        {
            "id": "clk_digital_spur_levels",
            "item": "Conducted/radiated coupling levels of clocks (Y2 40 MHz, U6 40 MHz, FPGA 40/100 MHz, USB Y1 12 MHz / FT2232H 60 MHz & 480 MHz) into IF/RF",
            "status": "not published",
            "owner": "none (not in clocks, rf_chain, if_adc, or supply_noise)",
            "note": "Frequencies and folding are computed in SPR-01; coupling levels are not published in any hand-over and are flagged in SPR-02.",
        },
        {
            "id": "pll_pfd_and_ib_spur_levels",
            "item": "ADF4158 PFD (40 MHz / 20 MHz) and integer-boundary spur levels",
            "status": "not published",
            "owner": "clocks (missing_quantities.pll_spur_levels_pfd_and_integer_boundary)",
            "note": f"clocks.yaml: {clocks_missing['pll_spur_levels_pfd_and_integer_boundary']}. Only the -90 dBc reference feedthrough bound is on the ADF4158 sheet.",
        },
        {
            "id": "tx_harm2_at_sma",
            "item": "TX 2nd harmonic (11.6 GHz) level at the TX SMA connector U15",
            "status": "not published",
            "owner": "rf_chain (tx_harmonics.at_sma)",
            "note": f"rf_chain.yaml: {rf_harm['at_sma']}. Only the VCO-sourced ceiling at the PA output plane ({rf_harm['second_11p6ghz']['ceiling_dbm_at_pa_output_plane']} dBm) is published.",
        },
        {
            "id": "tx_harm3_17p4ghz",
            "item": "TX 3rd harmonic (17.4 GHz) level",
            "status": "not published",
            "owner": "rf_chain (tx_harmonics.third_17p4ghz)",
            "note": f"rf_chain.yaml: {rf_harm['third_17p4ghz']}",
        },
        {
            "id": "pa_own_harmonics",
            "item": "QPA9501 PA own harmonic generation",
            "status": "not published",
            "owner": "rf_chain (tx_harmonics.pa_own_harmonics)",
            "note": f"rf_chain.yaml: {rf_harm['pa_own_harmonics']}",
        },
        {
            "id": "harmonic_antenna_gain",
            "item": "TX antenna gain at harmonic frequencies (11.6 GHz, 17.4 GHz)",
            "status": "not published",
            "owner": f"open (spec/targets.yaml antenna_gain_dbi is {target('performance', 'antenna_gain_dbi')['value']} dBi placeholder at fundamental only)",
            "note": "Required to convert conducted harmonic dBm to 3 m field strength (FCC 15.249) or EIRP; stated as an explicit assumption in SPR-03.",
        },
        {
            "id": "spur_limit_dbm_set",
            "item": "User-confirmed spur criterion (spur_limit_dbm)",
            "status": "open",
            "owner": "spec/limits.yaml (spur_limit_dbm, status: open)",
            "note": "Formula kT0 + NF + 10*log10(1/T) evaluated on published board_noise_figure and as-built ramp time in SPR-02.",
        },
    ]


def main() -> int:
    b = bucks()
    cf = clock_frequencies()
    ch = chirp_timing()
    txp = tx_power()
    txh = tx_harmonics()
    sn = supply_tone_spurs()
    np_list = not_published()
    buck_strs = [f"{k} ({v['rail']} {v['fsw_typ_hz']/1e6:.2f} MHz, fold={v['folds_in_range']})" for k, v in b.items()]
    print(f"Bucks: {', '.join(buck_strs)}")
    print(f"Clocks: {len(cf)} entries; Chirps: {list(ch.keys())}")
    print(f"TX power at SMA: typ={txp['at_sma']['typ_dbm']} dBm; 2nd harm PA-plane ceiling={txh['second_11p6ghz']['ceiling_dbm_at_pa_output_plane']} dBm")
    print(f"Supply tone spurs: {len(sn)} mechanisms")
    print(f"Not published items ({len(np_list)}):")
    for item in np_list:
        print(f"  - [{item['id']}] {item['item']} ({item['status']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
