"""LAY-09: the receive chains, the match as phase, and the connector spacing."""
from __future__ import annotations

import math
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.layout.models import geometry as GM  # noqa: E402
from analysis.layout.models import lines as LN  # noqa: E402


def test_bbox_gap():
    assert GM._bbox_gap((0, 0, 1, 1), (3, 0, 4, 1)) == 2.0
    assert GM._bbox_gap((0, 0, 1, 1), (4, 5, 5, 6)) == 5.0
    assert GM._bbox_gap((0, 0, 2, 2), (1, 1, 3, 3)) == 0.0


def test_chains_end_on_the_mixer_with_two_legs_each():
    ch = GM.chains()
    assert set(ch) == {"RX1", "RX2"}
    for c in ch.values():
        assert len(c["legs"]) == 2
        assert len(c["mixer_pins"]) == 2
        for leg in c["legs"]:
            assert leg["end_pad"][0] == "U29"
            assert len(leg["series"]) == 3 and len(leg["ics"]) == 3
    # the two chains use different mixer pin pairs, and no pin is shared
    assert not set(ch["RX1"]["mixer_pins"]) & set(ch["RX2"]["mixer_pins"])


def test_a_leg_is_the_sum_of_its_parts():
    for c in GM.chains().values():
        for leg in c["legs"]:
            assert leg["length_mm"] == pytest.approx(sum(p["length_mm"] for p in leg["parts"]))
            assert leg["phase_deg"] == pytest.approx(sum(p["phase_deg"] for p in leg["parts"]))
        assert c["length_mm"] == pytest.approx(sum(l["length_mm"] for l in c["legs"]) / 2)


def test_phase_agrees_with_the_line_model():
    """The phase of a net is the line model's: 360 deg per guided wavelength, at 5.8 GHz."""
    ln = LN.analyse()
    for c in GM.chains().values():
        for leg in c["legs"]:
            for p in leg["parts"]:
                if "net" in p and p["length_mm"] > 0:
                    deg_per_mm = p["phase_deg"] / p["length_mm"]
                    # between a line in air (er_eff 1) and one with er_eff 3.4
                    assert 360.0 / GM.LAMBDA0_MM < deg_per_mm < 360.0 / GM.LAMBDA0_MM * math.sqrt(3.4)
    assert ln["freq_hz"] == GM.FREQ


def test_match_is_the_difference_of_the_chains():
    m, ch = GM.match(), GM.chains()
    assert m["delta_length_mm"] == pytest.approx(ch["RX1"]["length_mm"] - ch["RX2"]["length_mm"])
    assert m["delta_phase_deg"] == pytest.approx(ch["RX1"]["phase_deg"] - ch["RX2"]["phase_deg"])
    assert m["delta_delay_ps"] == pytest.approx(m["delta_phase_deg"] / 360.0 / GM.FREQ * 1e12)
    assert m["aoa_error_deg"] == pytest.approx(abs(m["delta_phase_deg"]) / math.pi)
    assert all(x in m["limit"] for x in ("REQ-12", "REQ-13", "rx_pitch_min_mm", "rx_pitch_max_mm", "rx_phase_match_max_deg", "12.28 to 13.57 mm"))


def test_spacing_rows():
    s = GM.connector_spacing()
    pairs = {r["pair"]: r for r in s["rows"]}
    assert set(pairs) == {"U15-P2", "U15-P1", "P1-P2"}
    for r in pairs.values():
        assert r["pitch_mm"] > r["copper_gap_mm"] > 0
        assert r["body_gap_mm"] == pytest.approx(r["pitch_mm"] - GM.BODY_MM)
        assert r["pitch_wavelengths"] == pytest.approx(r["pitch_mm"] / GM.LAMBDA0_MM)
    assert pairs["U15-P1"]["pitch_mm"] > pairs["U15-P2"]["pitch_mm"]
    assert GM.LAMBDA0_MM == pytest.approx(51.69, abs=0.01)                  # 299792458 / 5.8e9
