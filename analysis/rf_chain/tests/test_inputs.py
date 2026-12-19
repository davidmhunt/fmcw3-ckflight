"""brd-04 step 2: the inputs are read from the hand-overs and specs, with the gaps named."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from analysis.rf_chain import inputs as IN  # noqa: E402


def test_every_supplied_rf_part_has_a_rail_row_with_min_typ_max():
    for ref in IN.SUPPLIED:
        rows = IN.rail_at_pin(ref)
        assert rows, ref
        for r in rows:
            assert r["min_v"] <= r["typ_v"] <= r["max_v"]


def test_local_temperature_is_read_per_case_and_ordered():
    t = IN.local_temp("U14")
    assert len(t["by_case"]) == 40
    assert t["cold_c"] < t["headline_c"] < t["hot_c"]


def test_layout_segments_are_read_by_net_and_the_gaps_are_the_known_ones():
    gaps = IN.missing()["nets_without_layout_segment"]
    # U12 has no board geometry in layout.yaml (no_geometry_parts C300 / U12 net names differ); the IF nets are brd-05's
    assert sorted(gaps) == ["/mixer/IF1+", "/mixer/IF1-", "/mixer/IF2+", "/mixer/IF2-", "Net-(U12-RF-IN)", "Net-(U12-RF-OUT)"]
    seg = IN.line_segment("Net-(U14-RFOUT)")
    assert seg["loss_db"] > 0 and seg["routed_length_mm"] > 0


def test_chirp_slope_equals_what_clocks_publishes_for_the_asbuilt_ramp():
    c = IN.chirp()["asbuilt"]
    assert c["bandwidth_mhz"] == 800.0 and c["ramp_us"] == 100.0
    pub = IN.slope_check()["published_hz_per_s"]
    assert any(abs(p - c["slope_hz_per_s"]) / c["slope_hz_per_s"] < 1e-4 for p in pub)


def test_isolation_is_a_placeholder_and_tx_power_is_a_requirement():
    i = IN.isolation_placeholder()
    assert i["tx_rx_isolation_db"]["status"] == "open" and i["tx_rx_isolation_db"]["value"] == 40
    assert i["tx_power_dbm"]["value"] == 24.4 and i["tx_power_dbm"]["bound"] == "min"
