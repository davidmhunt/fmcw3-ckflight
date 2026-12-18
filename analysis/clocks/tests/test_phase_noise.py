"""brd-08 step 5 (CLK-04): the phase-noise model against hand arithmetic that does not call it.

In band the closed loop is N, so each source reaches the output by a one-line formula; far outside it the loop does nothing and the VCO's
own curve is the answer. Each check below re-derives a number that way, from the sheet's constants, with plain Python.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from analysis.clocks.models import loop as LOOP  # noqa: E402
from analysis.clocks.models import phase_noise as PN  # noqa: E402

RES = PN.analyse()


def _sp(case: str, f_ghz: float):
    return RES["spectra"][f"{f_ghz:.2f}@{case}"]


def _at(sp, key, off):
    return PN._at(sp, key, off)


def test_constants_match_their_sheet_pages():
    entries = yaml.safe_load((ROOT / "datasheets" / "manifest.yaml").read_text())["entries"]
    assert PN.TABLE.problems({e["id"] for e in entries}) == []
    errs = PN.TABLE.verify_pdf_tables(entries)
    assert errs == [], "\n".join(errs)


def test_y2_table_is_the_40mhz_chart_and_ordered_against_the_26mhz_unit():
    """Phase noise falls with offset; the 40 MHz unit is not better than the 26 MHz unit of the table on p5 (-142 dBc/Hz at 1 kHz)."""
    ys = [y for _, y in PN.Y2_PN]
    assert all(a > b for a, b in zip(ys, ys[1:]))
    assert PN.Y2_PN[3][0] == 1e3 and PN.Y2_PN[3][1] > PN.Y2_PN_26_1K


def test_u6_floor_from_jitter_by_hand():
    """70 fs at 26 MHz over 12 kHz to 5 MHz: sigma^2 = (2 pi f J)^2 = 2 L B, so L = -168.8 dBc/Hz."""
    sig2 = (2 * math.pi * 26e6 * 70e-15) ** 2
    hand = 10 * math.log10(sig2 / (2 * (5e6 - 12e3)))
    assert abs(PN.u6_floor_dbc(26e6, 70.0) - hand) < 1e-9
    assert abs(hand + 168.8) < 0.1
    assert abs(PN.u6_floor_dbc() - (-163.9)) < 0.2            # 80 fs at 40 MHz


def test_sheet_point_by_hand():
    """5805 MHz, 32 MHz PFD, 5 kHz offset: N = 181.4, floor -95.8, 1/f -91.7, sum -90.3 dBc/Hz (the sheet's typical -93 includes more)."""
    sc = PN.sheet_check()
    n = 5805 / 32
    assert math.isclose(sc["n"], n)
    assert abs(sc["floor"] - (-216 + 75.05 + 20 * math.log10(n))) < 0.01
    assert abs(sc["floor"] + 95.8) < 0.1 and abs(sc["flicker"] + 91.7) < 0.1 and abs(sc["total"] + 90.3) < 0.1
    assert 0 < sc["diff"] < 3.5                                # the sheet's formulas are slightly pessimistic, never optimistic


def test_in_band_sources_by_closed_form():
    """At 10 kHz, far inside the 0.8 MHz loop, closed = N: the synthesiser floor is -216 + 10 log fPFD + 20 log N, the reference is
    Y2 + 20 log (N / R), and the 1/f term is the sheet's formula, each within 0.3 dB."""
    for case, pfd, r in (("main", 40e6, 1), ("special", 20e6, 2)):
        for fg in PN.BAND_GHZ:
            sp = _sp(case, fg)
            n = fg * 1e9 / pfd
            f = 1e4
            assert abs(_at(sp, "adf_floor", f) - (-216 + 10 * math.log10(pfd) + 20 * math.log10(n))) < 0.3
            assert abs(_at(sp, "y2", f) - (float(PN.y2_dbc(f)) + 20 * math.log10(n / r))) < 0.3
            assert abs(_at(sp, "adf_1f", f) - (-110 + 10 * math.log10(1e4 / f) + 20 * math.log10(fg))) < 0.3
            assert abs(_at(sp, "u6", f) - (PN.u6_floor_dbc() + 20 * math.log10(n / r))) < 0.3


def test_far_out_the_loop_does_nothing_to_the_vco():
    """At 10 MHz offset the loop gain is far below 1: the VCO term is its free-running curve (within 0.5 dB). The synthesiser floor, filtered
    only by the loop's roll-off, is still within a few dB of it, so the total is above the VCO and no more than 6 dB above it."""
    for case in ("main", "special"):
        sp = _sp(case, 5.75)
        assert abs(_at(sp, "vco", 1e7) - _at(sp, "vco_free", 1e7)) < 0.5
        assert 0 <= _at(sp, "total", 1e7) - _at(sp, "vco_free", 1e7) < 6.0
        assert _at(sp, "adf_floor", 1e7) < _at(sp, "adf_floor", 1e5) - 25       # the loop has rolled the floor off by 10 MHz


def test_total_is_the_power_sum_of_the_sources():
    for sp in RES["spectra"].values():
        tot = sum(10 ** (sp[k] / 10) for k in sp["meta"]["names"])
        assert np.allclose(10 * np.log10(tot), sp["total"])
        assert np.all(sp["total"] >= np.max([sp[k] for k in sp["meta"]["names"]], axis=0) - 1e-9)


def test_r4_noise_by_hand_at_5mhz():
    """Well above R4 C10's corner and with |T| small, the series noise of R4 reaches the filter node as 1 / (1 + j w C1 R4) and then goes
    through U7 and the tune port to the VCO: L = (1/2) (Kv / f)^2 |H G P|^2 4 k T R4."""
    sp = _sp("main", 5.75)
    f = 5e6
    parts = LOOP.loop_parts()
    p = LOOP.nominal(parts, 40e6, False)
    s = 2j * math.pi * f
    c1 = p["c14"] + LOOP.U7_CIN_CM_F
    h = 1.0 / (1.0 + s * c1 * p["r4"])                          # C10 is a short here
    gp = LOOP.u7_gain(np.array([s]), p["r5"], p["r6"], p["a0_db"], cj=p["cj"])[0] * LOOP.port_ratio(np.array([s]), p["cj"])[0]
    kv = sp["meta"]["kv"]
    hand = 10 * math.log10(0.5 * (kv / f) ** 2 * abs(h * gp) ** 2 * 4 * PN.KB * PN.T_K * p["r4"])
    assert abs(_at(sp, "r4", f) - hand) < 1.0, (_at(sp, "r4", f), hand)


def test_jitter_of_a_flat_spectrum():
    f = np.logspace(2, 7, 2001)
    j = PN.jitter(f, np.full_like(f, -100.0), 5.75)
    var = 2e-10 * (1e7 - 1e3)
    assert abs(j["rad"] - math.sqrt(var)) / math.sqrt(var) < 1e-3
    assert abs(j["fs"] - j["rad"] / (2 * math.pi * 5.75e9) * 1e15) < 1e-6


def test_physical_sense():
    """The loop peaks near its crossover (about 25 degrees of margin at 40 MHz), so the total near 1 MHz sits above the synthesiser floor
    by a few dB; the 20 MHz PFD has 6 dB more N^2 in band but more margin, so less peaking."""
    for fg in PN.BAND_GHZ:
        sp = _sp("main", fg)
        assert _at(sp, "total", 1e6) > _at(sp, "adf_floor", 1e5) - 12          # the floor is flat in band, the peak is above its in-band level or near it
        assert _at(sp, "total", 1e3) < -75 and _at(sp, "total", 1e3) > -95
    assert _at(_sp("special", 5.75), "adf_floor", 1e4) > _at(_sp("main", 5.75), "adf_floor", 1e4) + 0.5   # 20 MHz: N doubles, PFD halves: +3 dB
    st = RES["stable"]
    assert [x["f_ghz"] for x in st["main"] if not x["stable"]] == [5.2]    # the bottom of the as-built sweep, as CLK-01 found
    assert all(x["stable"] for x in st["special"])


def test_rows_carry_both_cases_and_a_sheet_page_or_reason():
    rows = RES["rows"]
    assert {r["case"].split("@")[-1] for r in rows if "@" in r["case"] and r["id"] != "adf_sheet_point"} == {"main", "special"}
    for r in rows:
        assert r["limit"] and r["status"] in ("pass", "flag", "fail")
        if "@special" in r["case"] and r["id"] not in ("vco_100k_vs_sheet",):
            assert "special" in r["note"]
    assert any(r["id"] == "adf_floor_vs_pfd_limit" and r["status"] == "flag" and "@main" in r["case"] for r in rows)
