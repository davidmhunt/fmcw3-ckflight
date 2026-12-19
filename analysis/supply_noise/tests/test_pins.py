"""Step 1: the sensitive supply pins from the netlist agree with power.yaml's rail row of each part."""
from __future__ import annotations

import pathlib
import shutil
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.supply_noise import inputs as IN
from analysis.supply_noise.models import pins as PN


class FakeNL:
    def __init__(self, byref, comps=None):
        self.byref = byref
        self.comps = comps or {r: {"value": "10u", "mpn": "CL21A106KAYNNNE", "fp": ""} for r in byref if r.startswith("C")}
        self.nets = {}
        for ref, pm in byref.items():
            for pin, net in pm.items():
                self.nets.setdefault(net, []).append((ref, pin))


def test_walk_crosses_series_elements_to_the_regulator_net():
    nl = FakeNL({"U1": {"1": "A"}, "FB1": {"1": "A", "2": "B"}, "R302": {"1": "B", "2": "/5V"}, "C1": {"1": "A", "2": "GND"}, "C2": {"1": "/5V", "2": "GND"}})
    w = PN.walk(nl, "A", {"5V": "/5V"})
    assert w["rail"] == "5V" and w["series"] == ["FB1", "R302"] and w["nets"] == ["A", "B", "/5V"]
    assert [c["ref"] for c in PN.caps_on(nl, "A")] == ["C1"]


def test_a_series_cap_between_two_signal_nets_is_not_decoupling():
    nl = FakeNL({"C9": {"1": "A", "2": "B"}, "C8": {"1": "A", "2": "GND"}})
    assert [c["ref"] for c in PN.caps_on(nl, "A")] == ["C8"]


def test_farads_prefixes():
    assert PN._farads("10u") == pytest.approx(10e-6) and PN._farads("100p") == pytest.approx(100e-12) and PN._farads("470n") == pytest.approx(470e-9)


@pytest.mark.skipif(shutil.which("kicad-cli") is None, reason="needs the netlist (kicad-cli)")
def test_survey_groups_cover_every_sensitive_part():
    from analysis.supply_noise import survey as SV
    a = SV.analyses()["pins"]
    assert {g["part"] for g in a["groups"]} == set(IN.SENSITIVE)


def test_fed_pins_finds_series_and_resistor_feeds_and_flags_the_uncovered():
    nl = FakeNL({"U1": {"1": "A", "2": "E", "3": "X", "4": "GND"}, "FB1": {"1": "A", "2": "/3V0"}, "R9": {"1": "E", "2": "/3V0"}, "C1": {"1": "/3V0", "2": "GND"}, "C2": {"1": "X", "2": "GND"}})
    assert PN.fed_pins(nl, "U1", {"3V0": "/3V0"}) == {"1": "series", "2": "resistor"}      # pin 3 has no feed, pin 4 is ground


@pytest.mark.skipif(shutil.which("kicad-cli") is None, reason="needs the netlist (kicad-cli)")
def test_every_pin_a_rail_reaches_is_covered_or_excluded_with_a_reason():
    """N6: the pins of each sensitive part that a regulator rail reaches (derived from the netlist, through series elements or one resistor) are all in PIN_SPEC or in EXCLUDED_PINS with a reason,
    and every PIN_SPEC pin is fed; an excluded pin is fed as its reason says, except U14.9 whose reason is that it has no feed (rf_chain finding R1)."""
    from analysis._shared import netlist as NL
    nl = NL.read()
    assert PN.uncovered_pins(nl, IN.rail_nets()) == {}
    for (part, pin), why in PN.EXCLUDED_PINS.items():
        assert len(why) > 40 and nl.byref[part][pin] != "GND"
        fed = PN.fed_pins(nl, part, IN.rail_nets()).get(pin)
        if (part, pin) == ("U14", "9"):
            assert fed is None and "R1" in why
            assert {r for r, _ in nl.nets[nl.byref["U14"]["9"]]} == {"U14", "C306", "C307"}          # only the two capacitors, no DC feed
        else:
            assert fed == "resistor"
    assert {p for p in PN.PIN_SPEC["U14"]} == {"18", "19", "20"}
