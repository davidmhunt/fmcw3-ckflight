"""brd-08 step 5 (CLK-07): spur positions against counting and hand arithmetic that do not call the model."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from analysis._shared import netlist as NL  # noqa: E402
from analysis.clocks.models import pll_spurs as SP  # noqa: E402

RES = SP.analyse()


def test_constants_match_their_sheet_pages():
    entries = yaml.safe_load((ROOT / "datasheets" / "manifest.yaml").read_text())["entries"]
    assert SP.TABLE.problems({e["id"] for e in entries}) == []
    errs = SP.TABLE.verify_pdf_tables(entries)
    assert errs == [], "\n".join(errs)


def test_crossings_by_counting():
    """5.60 to 5.90 GHz at 40 MHz: multiples 140 to 147 (5600 ... 5880 MHz) = 8; at 20 MHz: 280 to 295 = 16. As built, 5.20 to 6.00: 130 to 150 = 21."""
    assert RES["cases"]["planning@main"]["boundary"]["n_cross"] == 8
    assert RES["cases"]["planning@special"]["boundary"]["n_cross"] == 16
    assert RES["cases"]["asbuilt@main"]["boundary"]["n_cross"] == 21
    assert RES["cases"]["asbuilt@special"]["boundary"]["n_cross"] == 41
    assert RES["cases"]["planning@main"]["boundary"]["at_start"] and RES["cases"]["asbuilt@main"]["boundary"]["at_start"]
    assert not RES["cases"]["planning@main"]["boundary"]["at_end"]            # 5.90 GHz = 147.5 x 40 MHz, half way between two multiples
    assert RES["cases"]["planning@special"]["boundary"]["at_end"]             # 5.90 GHz = 295 x 20 MHz


def test_share_inside_the_loop_by_hand():
    """Planning chirp at 40 MHz: one crossing at the start (half a window, X) and seven interior ones (2 X each), over 300 MHz: 15 X / 300 MHz."""
    c = RES["cases"]["planning@main"]
    x = c["fc_hz"]
    assert abs(c["boundary"]["share_in_fc"] - 15 * x / 300e6) < 2e-4
    assert abs(c["boundary"]["share_in_5fc"] - 15 * 5 * x / 300e6) < 2e-3
    slope = c["inputs"]["sweep_hz"] / c["inputs"]["ramp_s"]       # the decoded words, not the nominal 300 MHz / 1 ms
    assert abs(c["boundary"]["dwell_us"] - 2 * x / slope * 1e6) < 1e-9


def test_positions():
    for key, c in RES["cases"].items():
        ch = c["inputs"]
        pos = c["positions"]
        lo, hi = ch["start_hz"] / 1e9, ch["stop_hz"] / 1e9
        assert math.isclose(pos["sidebands_ghz"]["+-1fPFD"][0], lo - ch["pfd_hz"] / 1e9)
        assert math.isclose(pos["sidebands_ghz"]["+-2fPFD"][1], hi + 2 * ch["pfd_hz"] / 1e9)
        assert pos["ref_hz"] == 40e6
        assert pos["ref_is_pfd_multiple"] == (1 if key.endswith("main") else 2)


def test_loop_bandwidth_is_the_clock1_one():
    """The planning band's bandwidth at 40 MHz is the 823 kHz CLK-01 found at its worst point of the typical search."""
    assert 700e3 < RES["cases"]["planning@main"]["fc_hz"] < 1000e3
    assert RES["cases"]["planning@special"]["fc_hz"] < RES["cases"]["planning@main"]["fc_hz"]


def test_ripple_transfer_bound_by_hand():
    """At 40 MHz the filter node is no more than 1 / (2 pi f (C14 + U7 input)) ohms; U7 and the port can only lower it. The sideband follows
    from beta = Kv V / fm and sideband = beta / 2."""
    nl = NL.read()
    c1 = NL.farads(nl.value("C14")) + 4e-12
    for key in ("planning@main", "planning@special"):
        c = RES["cases"][key]
        r = c["ripple"]
        f = c["inputs"]["pfd_hz"]
        bound = 1.0 / (2 * math.pi * f * c1)                       # ohms
        assert 0 < r["v_per_ua"] * 1e6 < bound
        assert abs(r["dbc_per_ua"] - 20 * math.log10(r["kv"] * r["v_per_ua"] / f / 2)) < 1e-9
        assert r["beta"] < 1e-3                                    # small signal, as assumed (A-RIPPLE)
    # halving the PFD makes the ripple at the tune line larger (the filter and U7 pass more at 20 MHz)
    assert RES["cases"]["planning@special"]["ripple"]["dbc_per_ua"] > RES["cases"]["planning@main"]["ripple"]["dbc_per_ua"]


def test_rows_cover_every_chirp_at_both_pfd_cases_and_state_their_limit():
    keys = {r["case"] for r in RES["rows"]}
    assert keys == {f"{c}@{p}" for c in ("asbuilt", "host250", "planning") for p in ("main", "special")}
    for r in RES["rows"]:
        assert r["limit"] and r["status"] in ("pass", "flag", "fail") and r["note"]
        if r["case"].endswith("@special"):
            assert "special" in r["note"]
    assert any(r["id"] == "ref_spur" and r["value"] == 40.0 for r in RES["rows"])
