"""brd-08 step 1: `spec/chirp.yaml` holds inputs only, each with its source, and agrees with the files it cites.

The values are compared with `spec/firmware/firmware_chirp_registers.csv` and `spec/targets.yaml`, read here directly.
"""
from __future__ import annotations

import csv
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
SPEC = yaml.safe_load((ROOT / "spec" / "chirp.yaml").read_text())
CSV_ROWS = {r["chirp"]: r for r in csv.DictReader((ROOT / "spec/firmware/firmware_chirp_registers.csv").open())}
TARGETS = yaml.safe_load((ROOT / "spec" / "targets.yaml").read_text())

FIELDS = {"start_ghz", "bandwidth_mhz", "ramp_us", "delay_us", "waveform"}
CSV_COL = {"start_ghz": "start_ghz", "bandwidth_mhz": "bandwidth_mhz", "ramp_us": "ramp_us", "delay_us": "delay_us"}
DERIVED = {"slope", "stop", "stop_ghz", "repetition", "steps", "words", "step_dev_hz", "n", "frac", "settling", "margin"}


def _walk(node, path=""):
    if isinstance(node, dict):
        for k, v in node.items():
            yield from _walk(v, f"{path}/{k}")
    else:
        yield path, node


def test_three_chirps_and_two_pfd_cases():
    assert set(SPEC["chirps"]) == {"asbuilt", "host250", "planning"}
    assert set(SPEC["pfd_cases"]) == {"main", "special"}
    assert SPEC["pfd_cases"]["main"]["pfd_mhz"]["value"] == 40.0
    assert SPEC["pfd_cases"]["special"]["pfd_mhz"]["value"] == 20.0
    assert SPEC["pfd_cases"]["special"]["status"] == "special"


def test_every_value_has_a_source_and_no_derived_key():
    for cname, ch in SPEC["chirps"].items():
        for f in FIELDS:
            assert f in ch, (cname, f)
            assert ch[f]["source"].strip(), (cname, f)
        assert not (set(ch) & DERIVED), cname
    for pname, pc in SPEC["pfd_cases"].items():
        for f in ("pfd_mhz", "reference_mhz", "r_counter"):
            assert pc[f]["source"].strip(), (pname, f)
    for path, _ in _walk(SPEC):
        assert not path.split("/")[-1] in DERIVED, path


def test_values_match_the_firmware_csv():
    for cname, ch in SPEC["chirps"].items():
        row = CSV_ROWS[ch["csv_row"]]
        for f, col in CSV_COL.items():
            assert ch[f]["value"] == float(row[col]), (cname, f)
    assert float(CSV_ROWS["asbuilt"]["pfd_mhz"]) == SPEC["pfd_cases"]["main"]["pfd_mhz"]["value"]


def test_pfd_is_reference_over_r_counter():
    for name, pc in SPEC["pfd_cases"].items():
        assert pc["reference_mhz"]["value"] / pc["r_counter"]["value"] == pc["pfd_mhz"]["value"], name


def test_planning_chirp_follows_targets_and_keeps_placeholders():
    p = SPEC["chirps"]["planning"]
    d, perf = TARGETS["design"], TARGETS["performance"]
    assert p["start_ghz"]["value"] == d["freq_min_ghz"]["value"]
    assert p["bandwidth_mhz"]["value"] * 1e6 == d["chirp_bandwidth_hz"]["value"]
    assert p["start_ghz"]["status"] == p["bandwidth_mhz"]["status"] == "set"
    # targets.yaml calls the duration an open placeholder, so it stays one here
    assert perf["chirp_duration_s"]["status"] == "open"
    assert p["ramp_us"]["value"] * 1e-6 == perf["chirp_duration_s"]["value"]
    assert p["ramp_us"]["status"] == "placeholder" and p["status"] == "placeholder"


def test_as_built_sweep_sits_below_the_tune_band_start():
    # physical sense: 5.20 GHz + 800 MHz ends at 6.00 GHz, inside 5.2 to 6.1 GHz; the planning sweep fits the REQ-01 span
    a, p = SPEC["chirps"]["asbuilt"], SPEC["chirps"]["planning"]
    assert abs(a["start_ghz"]["value"] + a["bandwidth_mhz"]["value"] / 1e3 - 6.00) < 1e-9
    assert p["start_ghz"]["value"] + p["bandwidth_mhz"]["value"] / 1e3 <= TARGETS["design"]["freq_max_ghz"]["value"] + 1e-9
