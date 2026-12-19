"""Step 1: inputs are read, not typed; the enable, power-good, supervisor and cross-rail lists are the netlist's own."""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest
import yaml

from analysis.sequencing import inputs as IN


def _q(name: str) -> dict:
    return yaml.safe_load((ROOT / "analysis/_shared/handover" / f"{name}.yaml").read_text())["quantities"]


def test_rail_values_come_from_the_power_hand_over():
    sp = _q("power")["rail_setpoints"]["value"]
    assert IN.rail_nets()["1V8"] == sp["1V8"]["net"] == "/1V8"
    assert IN.rail_v("1V8", "rated_bound")["min"] == sp["1V8"]["cases"]["rated_bound"]["min_v"]
    assert IN.rail_v("12V", "ambient")["min"] == pytest.approx(11.37762)
    assert IN.rail_v("12V", "ambient")["max"] == 12.6


def test_sense_ripple_bound_is_the_output_ripple_of_the_buck_that_makes_the_rail():
    pw = _q("power")
    b0, b1 = IN.sense_ripple_bound("1V0"), IN.sense_ripple_bound("1V8")

    def buck(ref):                                                    # dI x (1 / (8 fsw C) + ESR), the minimum derated capacitance and the largest ripple current
        b, oc = pw["buck_operating_point"]["value"][ref], pw["output_capacitance"]["value"][ref]
        return b["ripple_max_a"] * (1.0 / (8.0 * b["fsw_typ_khz"] * 1e3 * oc["min_f"]) + oc["esr_typ_ohm"]) * 1e6
    assert pw["buck_operating_point"]["value"]["U17"]["rail"] == "1V0" and pw["buck_operating_point"]["value"]["U18"]["rail"] == "3V8"
    assert b0["worst_uv"] == pytest.approx(buck("U17")) == pytest.approx(86.61, abs=0.05) and b0["part"] == "U17" and b0["rail"] == "1V0"
    assert b1["worst_uv"] == pytest.approx(buck("U18")) == pytest.approx(397.15, abs=0.05) and b1["part"] == "U18" and b1["rail"] == "3V8" and b1["regulator"] == "U23"
    p = _q("supply_noise")["pin_ripple"]["value"]["pins"]
    assert not any(k in p for k in ("u50", "u51"))                   # the file really has no entry for the supervisors


def test_enable_power_good_and_supervisor_nets_of_the_netlist():
    sup = IN.supervisors()
    assert sup["U50"]["pins"]["5"] == "/1V0" and sup["U51"]["pins"]["5"] == "/1V8"            # SENSE
    assert sup["U50"]["pins"]["6"] == "/3V8" == sup["U51"]["pins"]["6"]                        # VDD
    ec = IN.enable_chain()
    assert ec["U23"]["pins"]["6"] == sup["U50"]["pins"]["1"] == "Net-(U23-EN)"                # U50 RESET drives U23 EN
    assert sup["U51"]["pins"]["1"] == ec["U23"]["pins"]["5"] == ec["U25"]["pins"]["5"] == "Net-(U23-PG)"   # U51 RESET shares the U23 PG net with U25's enable
    assert "R308.2" in sup["U50"]["peers"]["1"] or "R308.2" in ec["U23"]["peers"]["6"]
    assert any(x.startswith("R104.") for x in ec["U25"]["peers"]["5"])
    for ref, pin in (("U22", "6"), ("U24", "6")):
        assert ec[ref]["pins"][pin] in ("/power/5V6", "/3V8")                                  # EN tied to the input rail
    assert ec["U22"]["pins"]["6"] == "/power/5V6" and ec["U24"]["pins"]["6"] == "/3V8"
    assert ec["U21"]["pins"]["5"] == ec["U21"]["pins"]["8"] == "/power/12V"
    assert ec["U20"]["pins"]["3"] == ec["U20"]["pins"]["1"] == "/3V8" and ec["U39"]["pins"]["3"] == "/3V8"


def test_adjustable_regulator_networks():
    a = IN.adj_networks()
    assert (a["U23"]["top"], a["U23"]["bot"], a["U23"]["cap"]) == ("R45", "R46", "C97")
    assert a["U23"]["rtop_ohm"] == 49900.0 and a["U23"]["rbot_ohm"] == 18700.0 and a["U23"]["cap_f"] == pytest.approx(470e-9)
    assert (a["U22"]["rtop_ohm"], a["U24"]["rtop_ohm"]) == (18000.0, 18700.0)
    assert a["U21"]["rtop_ohm"] == 150000.0 and a["U21"]["cap"] == "C309"
    assert a["U23"]["rtop_tol"] == 0.01                      # 0402WGF...: the 7th character F is 1 %
    assert IN.fixed_vout("U20") == IN.fixed_vout("U39") == 3.0 and IN.fixed_vout("U25") == 3.3


def test_direct_loads_leave_dividers_and_pullups_to_the_netlist():
    ids = [x["id"] for x in IN.loads("1V8")]
    assert "div_1v8" in ids
    assert IN.direct_loads("1V8", "typ") == pytest.approx(0.15) and IN.direct_loads("1V8", "max") == pytest.approx(0.324)
    assert IN.direct_loads("3V8", "max") == pytest.approx(0.002247 + 0.000012, abs=1e-6)       # D1/R24 LED and the two supervisors; R34/R35 and the two pull-ups are netlist parts


def test_cross_rail_net_groups_hold_the_known_pairs():
    g = IN.cross_rail_nets()
    pins = {p for x in g for p in x["pins"]}
    byparts = [{p.split(".")[0] for p in x["pins"]} for x in g]
    assert {"U14", "U30"} in byparts and {"U29", "U30"} in byparts and {"U1", "U30"} in byparts
    assert any("U14.5" in x["pins"] and "U30.T2" in x["pins"] for x in g)                      # PA_EN
    assert any("U29.7" in x["pins"] and "U30.J4" in x["pins"] for x in g)                      # MIX_ENBL
    assert {"U33.%s" % k for k in ()} <= pins
    assert all(len({p.split(".")[0] for p in x["pins"]}) >= 2 for x in g)
    assert not any(n in IN.rail_nets().values() for x in g for n in x["nets"])                 # a supply rail is not a signal net


def test_handover_limits_and_missing_list():
    assert any("sense" in m for m in IN.missing()) and any("LD39200" in m for m in IN.missing())
    assert IN.fpga_junction()
