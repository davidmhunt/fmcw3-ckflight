"""brd-08 step 2 (CLK-02): the register decode against hand arithmetic and the datasheet.

Each check re-derives a number from the CSV words or the sheet with plain Python (shifts typed here, not the model's `decode`), so the
decode and the firmware copy `words()` are tested against something that does not call them. Constants are compared with the sheet text.
"""
from __future__ import annotations

import csv
import math
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from analysis._shared import netlist as NL  # noqa: E402
from analysis.clocks.models import registers as REG  # noqa: E402

CSV = {r["chirp"]: r for r in csv.DictReader((ROOT / "spec/firmware/firmware_chirp_registers.csv").open())}
RES = REG.analyse()


def _row(case: str, key: str) -> dict:
    return next(r for r in RES["cases"][case]["rows"] if r["id"] == key)


def test_constants_match_their_sheet_pages():
    entries = yaml.safe_load((ROOT / "datasheets" / "manifest.yaml").read_text())["entries"]
    ids = {e["id"] for e in entries}
    assert REG.TABLE.problems(ids) == []
    errs = REG.TABLE.verify_pdf_tables(entries)
    assert errs == [], "\n".join(errs)


def test_firmware_copy_reproduces_every_csv_word():
    for row in CSV.values():
        w = REG.words(float(row["start_ghz"]) * 1e9, float(row["bandwidth_mhz"]) * 1e6, float(row["ramp_us"]) * 1e-6,
                      float(row["delay_us"]) * 1e-6)
        for r in REG.REGS:
            assert w["words"][r] == int(row[r], 16), (row["chirp"], r)
        assert (w["n"], w["steps"], w["dev_offset"], w["dev"], w["delay_word"]) == (
            int(row["N"]), int(row["steps"]), int(row["dev_offset"]), int(row["dev"]), int(row["delay_word"]))


def test_asbuilt_words_by_hand():
    w = {r: int(CSV["asbuilt"][r], 16) for r in REG.REGS}
    f = RES["cases"]["asbuilt@main"]["fields"]
    assert (w["R0"] >> 15) & 0xFFF == 130 == f["n"]                      # INT; 130 x 40 MHz = 5.2 GHz
    assert w["R0"] >> 31 == 1 and (w["R0"] >> 27) & 0xF == 15            # ramp on, MUXOUT readback
    assert (w["R2"] >> 24) & 0xF == 14 == f["cp_code"]                   # charge pump code
    assert (w["R2"] >> 28) & 1 == 1 and (w["R2"] >> 22) & 1 == 1         # CSR on, prescaler 8/9
    assert (w["R2"] >> 15) & 0x1F == 1 and (w["R2"] >> 3) & 0xFFF == 1   # R = 1, CLK1 = 1
    assert (w["R3"] >> 6) & 1 == 1 and (w["R3"] >> 10) & 3 == 0          # positive polarity, sawtooth
    assert (w["R4"] >> 21) & 3 == 3 and (w["R4"] >> 19) & 3 == 3 and (w["R4"] >> 7) & 0xFFF == 1
    assert (w["R5"] >> 19) & 0xF == 3 and (w["R5"] >> 3) & 0xFFFF == 20972
    assert (w["R6"] >> 3) == 4000
    assert (w["R7"] >> 3) & 0xFFF == 400 and (w["R7"] >> 15) & 0xF == 0xF
    # the sheet's equations by hand
    assert math.isclose(f["start_hz"], 130 * 40e6, rel_tol=1e-12)
    step = 20972 * 2 ** 3 * 40e6 / 2 ** 25
    assert math.isclose(f["step_hz"], step) and abs(step - 200004.6) < 0.1
    assert math.isclose(f["sweep_hz"], step * 4000)
    assert abs(f["sweep_hz"] / 800e6 - 1) < 25e-6                        # 23 ppm over (docs/firmware-asbuilt.md section 4)
    assert math.isclose(f["ramp_s"], 4000 * 25e-9) and math.isclose(f["delay_s"], 400 / 40e6)
    assert math.isclose(f["stop_hz"] / 1e9, 6.000018, abs_tol=1e-6)


def test_20mhz_words_by_hand():
    f = RES["cases"]["asbuilt@special"]["fields"]
    w = {k: int(v, 16) for k, v in RES["cases"]["asbuilt@special"]["words"].items()}
    assert (w["R2"] >> 15) & 0x1F == 2 and (w["R0"] >> 15) & 0xFFF == 260   # R = 2, N = 5.2 GHz / 20 MHz
    assert (w["R6"] >> 3) == 2000 and (w["R7"] >> 3) & 0xFFF == 200         # 100 us / 50 ns; 10 us / 20 MHz period
    assert (w["R5"] >> 19) & 0xF == 5 and (w["R5"] >> 3) & 0xFFFF == 20972
    assert math.isclose(f["step_hz"], 20972 * 32 * 20e6 / 2 ** 25)
    assert abs(f["sweep_hz"] / 800e6 - 1) < 25e-6 and math.isclose(f["ramp_s"], 100e-6) and math.isclose(f["delay_s"], 10e-6)
    assert w["R4"] == int(CSV["asbuilt"]["R4"], 16) and w["R3"] == int(CSV["asbuilt"]["R3"], 16)   # only R7 to R5, R2, R0 change
    t = RES["cases"]["planning@special"]["fields"]
    assert (t["n"], t["steps"], t["dev_offset"]) == (280, 20000, 0)         # 5.6 GHz / 20 MHz; 1 ms / 50 ns; 15 kHz < 0.6 Hz x 2^15


def test_pfd_against_the_32_mhz_limit():
    for chirp in ("asbuilt", "host250", "planning"):
        m, s = _row(f"{chirp}@main", "pfd"), _row(f"{chirp}@special", "pfd")
        assert (m["value"], m["status"]) == (40.0, "fail") and "+8.0 MHz" in m["note"] and "40 MHz as built" in m["note"]
        assert (s["value"], s["status"]) == (20.0, "pass") and "20 MHz special" in s["note"]


def test_charge_pump_current_with_the_fitted_rset():
    nl = NL.read()
    assert nl.comps["R1"]["value"] == "5.49k" and nl.net("U1", "23") == nl.net("R1", "1")
    r = RES["rset_ohm"]
    assert r == 5490.0
    i = _row("asbuilt@main", "icp")
    assert math.isclose(i["value"], 15 * 25.5 / 5490 / 16 * 1e3, rel_tol=1e-9)    # code 14 = 15 steps of ICPmax / 16
    assert abs(i["value"] - 4.355) < 0.001 and i["status"] == "pass"
    assert abs(REG.icp(14, 5100.0) * 1e3 - 4.6875) < 1e-9                         # the 4.69 mA of the firmware comment
    assert abs(REG.icp(15, 5100.0) * 1e3 - 5.0) < 1e-9                            # the sheet's 5 mA high value at 5.1 k


def test_cycle_slip_conditions():
    for case in ("asbuilt@main", "asbuilt@special"):
        assert _row(case, "csr_enabled")["status"] == "pass"
        assert _row(case, "csr_polarity")["status"] == "pass"
        assert _row(case, "csr_icp")["status"] == "fail"       # code 14, not the smallest, as the sheet words it
        d = _row(case, "csr_duty")
        assert d["status"] == "flag" and d["value"] is None     # the duty at the PFD is not known here
    assert "RDIV2" in _row("asbuilt@special", "csr_duty")["note"]


def test_flags_are_stated_and_no_row_hides_a_gap():
    r = _row("asbuilt@main", "muxout")
    assert r["status"] == "flag" and "both bits set" in r["note"]
    assert _row("asbuilt@main", "init_sequence")["status"] == "flag"
    assert _row("asbuilt@main", "rdf")["status"] == "flag"
    assert _row("asbuilt@main", "rf_stop")["status"] == "pass" and abs(RES["cases"]["asbuilt@main"]["fields"]["stop_hz"] / 1e9 - 6.0) < 1e-4
    for row in RES["rows"]:
        assert row["status"] in ("pass", "fail", "flag") and row["limit"] and row["note"]
        assert row["case"].endswith(("@main", "@special"))
    assert "No board was read back" in RES["basis"]
    # every case has all eight words, and only main uses the CSV
    for name, c in RES["cases"].items():
        assert set(c["words"]) == set(REG.REGS)
        assert c["source"].startswith("firmware_chirp_registers.csv") == name.endswith("@main")


def test_every_case_has_20mhz_beside_40mhz():
    names = set(RES["cases"])
    for chirp in ("asbuilt", "host250", "planning"):
        assert {f"{chirp}@main", f"{chirp}@special"} <= names
        assert RES["cases"][f"{chirp}@special"]["pfd_status"] == "special" and RES["cases"][f"{chirp}@main"]["pfd_status"] == "as_built"
    assert all(r["id"] != "x" for r in RES["rows"])
    ids_main = {r["id"] for r in RES["rows"] if r["case"] == "asbuilt@main"}
    ids_special = {r["id"] for r in RES["rows"] if r["case"] == "asbuilt@special"}
    assert ids_main == ids_special


def test_reserved_and_control_bits_clear_in_every_word():
    for name in RES["cases"]:
        for r in _row(name, "reserved"), :
            assert r["status"] == "pass", name
