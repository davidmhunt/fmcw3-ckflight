"""DIO-07 hand check: capacitors per U30 supply rail against UG483 Table 2-2 (XC7A100T, FTG256). The table row is typed in with its page and the
capacitors are counted from the netlist; nothing comes from `analysis.digital_io.models`."""
from __future__ import annotations

import json
import math
import pathlib
import sys
from collections import Counter

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis._shared import netlist as NL  # noqa: E402

UF = {"470n": 0.47, "100n": 0.1, "4.7u": 4.7, "10u": 10.0, "47u": 47.0, "100u": 100.0}


def _fitted(nl, net: str, sheets: tuple[str, ...]) -> Counter:
    """Capacitors (value string -> count) on `net` whose sheet is one of `sheets`; DNP parts are skipped."""
    out: Counter = Counter()
    for ref, _ in nl.nets[net]:
        c = nl.comps[ref]
        if ref[0] == "C" and ref[1:].isdigit() and c["value"] != "DNP" and c["sheet"] in sheets:
            out[c["value"]] += 1
    return out


@pytest.mark.handcheck("DIO-07")
def test_dio07_decoupling_counts_against_ug483_by_hand():
    nl = NL.read()
    u30 = nl.byref["U30"]

    # 1. UG483 v1.14 Table 2-2 (p.15), row FTG256 / XC7A100T, columns in the table's order:
    #    VCCINT 680/330/100/47/4.7/0.47 uF = 0 1 0 0 6 8; VCCBRAM 100/47/4.7/0.47 = 1 0 0 2; VCCAUX 47/4.7/0.47 = 1 2 3;
    #    VCCO bank 0: 47 uF = 1; other banks (per bank) 47(or 100)/4.7/0.47 = 1 2 4, where Note 3 (p.16) says one 47 uF per up to four banks on one voltage.
    vccint = {"330u": 1, "4.7u": 6, "0.47u": 8}
    vccbram = {"100u": 1, "0.47u": 2}
    vccaux = {"47u": 1, "4.7u": 2, "0.47u": 3}
    need_1v0 = {"bulk_n": 2, "bulk_uf": 330 + 100, "mid": 6, "hf": 8 + 2}
    need_1v8 = {"bulk_n": 1, "bulk_uf": 47, "mid": 2, "hf": 3}
    assert need_1v0["hf"] == vccint["0.47u"] + vccbram["0.47u"] and need_1v0["mid"] == vccint["4.7u"] and need_1v8["hf"] == vccaux["0.47u"]
    n_other_banks = 4                                                        # banks 14, 15, 34, 35; bank 0 has its own column
    need_3v3 = {"bulk_n": 1 + 1, "bulk_uf": 2 * 47, "mid": n_other_banks * 2, "hf": n_other_banks * 4}
    assert (need_3v3["mid"], need_3v3["hf"]) == (8, 16)
    totals = (sum(vccint.values()) + sum(vccbram.values()), sum(vccaux.values()), need_3v3["bulk_n"] + need_3v3["mid"] + need_3v3["hf"])
    assert totals == (18, 6, 26)

    # 2. which rail each U30 supply ball sits on (ball names from xc7a100tftg256pkg.txt)
    for ball in ("F7", "F9", "G6", "H9", "J6", "K9", "L8", "E10", "F11"):      # VCCINT, VCCBRAM
        assert u30[ball] == "/1V0"
    for ball in ("G10", "J10", "K11", "L10"):                                   # VCCAUX
        assert u30[ball] == "/1V8"
    for ball in ("L6", "L16", "M13", "N10", "P7", "R14", "T11", "A16", "B13", "C10", "E14", "H15", "J12", "M3", "R4", "T1", "A6", "B3", "D7", "E4",
                 "F1", "J2"):                                                   # VCCO 0, 14, 15, 34, 35
        assert u30[ball] == "/3V3D"

    # 3. fitted capacitors: count by value from the netlist, only on the FPGA schematic sheets
    f1v0 = _fitted(nl, "/1V0", ("/fpga/fpga_config/",))
    f1v8 = _fitted(nl, "/1V8", ("/fpga/fpga_config/", "/fpga/"))
    f3v3 = _fitted(nl, "/3V3D", ("/fpga/fpga_config/",))                         # not U33's and U8's own 100 nF on /fpga/usb/ and /fpga/adc/
    assert dict(f1v0) == {"100u": 1, "47u": 1, "4.7u": 2, "470n": 4}
    assert dict(f1v8) == {"47u": 1, "4.7u": 2, "470n": 4}
    assert dict(f3v3) == {"47u": 1, "4.7u": 2, "470n": 11, "100n": 2}
    # the two 10 uF on /1V0 sit on the power sheet (the regulator output), so they are shown but not counted against the guide
    assert dict(_fitted(nl, "/1V0", ("/power/",))) == {"10u": 2}

    def tiers(c: Counter) -> dict:
        bulk = sum(n for v, n in c.items() if UF[v] >= 47)
        mid = sum(n for v, n in c.items() if 2.2 <= UF[v] < 47)
        hf = sum(n for v, n in c.items() if 0.45 <= UF[v] < 2.2)               # only parts of 0.47 uF count; 100 nF is smaller than the guide's part
        return {"bulk_n": bulk, "bulk_uf": sum(UF[v] * n for v, n in c.items() if UF[v] >= 47), "mid": mid, "hf": hf, "all": sum(c.values())}

    t1v0, t1v8, t3v3 = tiers(f1v0), tiers(f1v8), tiers(f3v3)
    assert (t1v0["all"], t1v0["bulk_uf"], t1v0["mid"], t1v0["hf"]) == (8, 147.0, 2, 4)
    assert (t1v8["all"], t1v8["bulk_uf"], t1v8["mid"], t1v8["hf"]) == (7, 47.0, 2, 4)
    assert (t3v3["all"], t3v3["bulk_uf"], t3v3["mid"], t3v3["hf"]) == (16, 47.0, 2, 11)

    # 4. verdicts: /1V0 and /3V3D fall short; /1V8 meets every column
    assert t1v0["bulk_uf"] < need_1v0["bulk_uf"] and t1v0["mid"] < need_1v0["mid"] and t1v0["hf"] < need_1v0["hf"]
    assert (18 - t1v0["all"], 26 - t3v3["all"]) == (10, 10)
    assert t3v3["bulk_uf"] < need_3v3["bulk_uf"] and t3v3["mid"] < need_3v3["mid"] and t3v3["hf"] < need_3v3["hf"]
    assert t1v8["bulk_uf"] >= need_1v8["bulk_uf"] and t1v8["mid"] >= need_1v8["mid"] and t1v8["hf"] >= need_1v8["hf"]
    assert math.isclose(t1v0["bulk_uf"] / need_1v0["bulk_uf"], 0.342, abs_tol=1e-3)     # 147 of 430 uF

    # 5. the survey agrees
    d = json.loads((ROOT / "analysis/digital_io/sim/survey.json").read_text())["decoupling"]["rails"]
    for key, t, need in (("1V0", t1v0, need_1v0), ("1V8", t1v8, need_1v8), ("3V3D", t3v3, need_3v3)):
        assert d[key]["fitted_fpga"]["total_count"] == t["all"] and d[key]["fitted_fpga"]["hf_count"] == t["hf"]
        assert d[key]["fitted_fpga"]["mid_count"] == t["mid"] and math.isclose(d[key]["fitted_fpga"]["bulk_uf"], t["bulk_uf"])
        assert d[key]["ug483_hf"] == need["hf"] and d[key]["ug483_mid"] == need["mid"] and math.isclose(d[key]["ug483_bulk_uf"], need["bulk_uf"])
    assert [d[k]["status"] for k in ("1V0", "1V8", "3V3D")] == ["Gap", "Meets", "Gap"]
