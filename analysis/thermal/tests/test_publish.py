"""brd-02 step 6: the published thermal.yaml. Expected numbers are written out by hand from the sheets and power.yaml."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import handover as HO  # noqa: E402
from analysis.thermal import publish as PUB  # noqa: E402
from analysis.thermal.models import plate as PL  # noqa: E402

HERE = ROOT / "analysis" / "_shared" / "handover" / "thermal.yaml"
COOL = ("still", "vented")


@pytest.fixture(scope="module")
def doc():
    return yaml.safe_load(HERE.read_text())


@pytest.fixture(scope="module")
def Q(doc):
    return {k: v["value"] for k, v in doc["quantities"].items()}


def K(c="still", d="max", a="req_max", r="none"):
    return PL.case_key(c, d, a, r)


def test_contract_is_valid_and_not_a_placeholder(doc):
    assert HO.validate_document(doc, expected_stem="thermal") == []
    assert doc["placeholder"] is False
    assert doc["consumes"] == ["power"]
    for q in doc["quantities"].values():
        assert q["placeholder"] is False and "10 and vented h = 20" in q["validity_range"]


def test_published_file_matches_live_recomputation(doc):
    qs, _ = PUB.build()
    assert doc["quantities"] == json.loads(json.dumps(qs))


def test_every_quantity_the_directive_names_is_published(Q):
    assert {"local_temperature_per_part", "fpga_junction", "bom_rating_checks", "junction_temperature",
            "flagged_rows", "assumptions"} <= set(Q)


def T(Q, ref, key):
    loc = Q["local_temperature_per_part"]
    return loc["t_local_c"][ref][loc["case_order"].index(key)]


def test_every_table_has_still_and_vented_side_by_side_and_both_emissivities(Q):
    order = Q["local_temperature_per_part"]["case_order"]
    assert len(order) == 40 and Q["junction_temperature"]["case_order"] == order == Q["bom_rating_checks"]["case_order"]
    for c in COOL:
        for rad in ("none", "black"):
            assert any(k.startswith(f"{c}/") and k.endswith(f"/{rad}") for k in order)
    for ref, v in Q["local_temperature_per_part"]["t_local_c"].items():
        assert len(v) == 40, ref
    for key, line in Q["bom_rating_checks"]["lines"].items():
        if not line["excluded"]:
            assert len(line["verdict"]) == len(line["hottest_local_c"]) == len(line["hottest_ref"]) == 40, key
    for ref, row in Q["junction_temperature"]["rows"].items():
        if row["placed"] and "verdict" in row:
            assert len(row["verdict"]) == len(row["tj_c"]) == 40, ref


def test_every_netlist_part_has_a_temperature_or_a_reason(Q):
    loc = Q["local_temperature_per_part"]
    placed = set(loc["t_local_c"])
    assert placed.isdisjoint(loc["excluded"])
    assert len(placed) + len(loc["excluded"]) == 388
    cov = Q["bom_rating_checks"]["coverage"]
    assert cov["n_in_lines"] == 388 and cov["missing"] == [] and cov["duplicated"] == []


def test_board_heat_balance_closes_against_p_over_2hA(Q):
    # worked by hand: 14.091 W worst case over 4952 mm2, emissivity 0: 14.091 / (2 x 10 x 4.952e-3) = 142.3 K still
    bal = Q["board_heat_balance"]
    a = 4952e-6
    for c, h in (("still", 10.0), ("vented", 20.0)):
        row = bal["cases"][K(c, "max", "req_max", "none")]
        assert row["q_in_w"] == pytest.approx(14.09, abs=0.01)
        assert row["mean_rise_k"] == pytest.approx(row["q_in_w"] / (2 * h * a), rel=0.01)
        assert row["rad_out_w"] == 0.0
        assert row["conv_out_w"] == pytest.approx(row["q_in_w"], rel=1e-3)


def test_physical_ordering_of_cases(Q):
    loc = Q["local_temperature_per_part"]["t_local_c"]
    order = Q["local_temperature_per_part"]["case_order"]
    for ref, v in loc.items():
        t = dict(zip(order, v))
        for d in ("typ", "max"):
            for a in ("req_min", "typ", "req_max", "goal_min", "goal_max"):
                assert t[K("vented", d, a)] <= t[K("still", d, a)] + 1e-6, ref   # more air, cooler
                assert t[K("still", d, a, "black")] <= t[K("still", d, a)] + 1e-6, ref  # radiation only removes heat
        assert t[K("still", "typ")] <= t[K("still", "max")] + 1e-6
        assert t[K("still", "max", "goal_min")] < t[K("still", "max", "req_min")] < t[K("still", "max", "req_max")] < t[K("still", "max", "goal_max")]
    # ambient shifts convection-only temperatures one for one
    ref = next(iter(loc))
    assert T(Q, ref, K("still", "max", "req_max")) - T(Q, ref, K("still", "max", "req_min")) == pytest.approx(70.0, abs=0.02)


def test_u30_junction_is_local_plus_power_times_package_term(Q):
    f = Q["fpga_junction"]
    assert f["bound_c"] == 100.0 and f["mpn"].startswith("XC7A100T")
    # UG475 p310: theta JB 6.9 C/W is the term where no soldered-pad theta JC applies; theta JC 3.34 on the lid
    assert f["package_term_c_per_w"] in (3.34, 6.9)
    for k, c in f["tj_c"].items():
        cooling, diss = k.split("/")[:2]
        expect = c["t_local_c"] + f["dissipation_w"][diss] * f["package_term_c_per_w"]
        assert c["tj_c"] == pytest.approx(expect, abs=0.02), k
        assert (c["verdict"] == "pass") == (c["tj_c"] <= 100.0)
        assert c["margin_to_bound_k"] == pytest.approx(100.0 - c["tj_c"], abs=0.02)


def test_u30_ambient_that_holds_the_bound_follows_from_the_70c_case(Q):
    f = Q["fpga_junction"]
    for k, amb in f["highest_ambient_that_holds_the_bound_c"].items():
        c = f["tj_c"][f"{k}/req_max/none"]
        assert amb == pytest.approx(100.0 - (c["tj_c"] - 70.0), abs=0.02)


def test_every_failed_rating_names_a_test_and_flags_have_a_reason(Q):
    for key, line in Q["bom_rating_checks"]["lines"].items():
        if line["excluded"]:
            continue
        if "f" in line["verdict"]:
            assert line["failing_tests"], key
        order = Q["bom_rating_checks"]["case_order"]
        for k, wt in line["worst_test"].items():
            v = line["verdict"][order.index(k)]
            if v == "f":
                assert wt["verdict"] == "fail" and wt["id"] in line["failing_tests"], (key, k)
            elif v == "p":
                assert wt["verdict"] == "pass", (key, k)
        if line["flags"]:
            assert all(isinstance(x, str) and x for x in line["flags"])
    flagged = Q["flagged_rows"]["parts_without_dissipation_or_position"]
    for ref in ("L12", "U3", "U12", "R302", "Y1", "Z1", "C308", "U50"):
        assert ref in flagged, ref


def test_bom_summary_counts_are_the_verdict_strings_counted(Q):
    b = Q["bom_rating_checks"]
    for i, k in enumerate(b["case_order"]):
        rows = [v["verdict"][i] for v in b["lines"].values() if not v["excluded"]]
        s = b["summary"][k]
        assert (s["n_fail"], s["n_pass"], s["n_flagged"]) == (rows.count("f"), rows.count("p"), rows.count("-")), k


def test_handover_is_compact(doc):
    n = len(HERE.read_text().splitlines())
    assert n < 6000, n       # power.yaml 2740, layout.yaml 5506: one row per part, not one line per number


def test_emissivity_decision_and_source_are_on_record(Q):
    d = Q["assumptions"]["emissivity_decision"]
    assert "2026-12-16" in d["decided"]
    assert "https://jlcpcb.com/blog/pcb-solder-mask-colors-performance" in d["reference"]
    assert "Heat Absorption: Low" in d["finding"] and "no number" in d["finding"]
    assert d["headline"].startswith("emissivity 0") and d["bracket"].startswith("emissivity 1")


def test_cooling_needed_is_consistent_with_the_limit(Q):
    row = Q["cooling_needed"]["cases"]["req_max/max"]["U30"]
    # room = 100 - 70 - P x term; the h needed is only meaningful when room > 0
    assert row["room_k"] == pytest.approx(30.0 - row["p_w"] * Q["fpga_junction"]["package_term_c_per_w"], abs=0.02)
    assert row["h_needed_w_m2k"] > 20.0          # vented air alone does not hold U30 at 70 C worst case


def test_every_quantity_with_a_case_table_describes_its_keys(Q):
    """Each case-keyed quantity decodes its own keys (no reader has to find them in another quantity)."""
    for name in ("local_temperature_per_part", "board_heat_balance", "junction_temperature", "fpga_junction", "bom_rating_checks"):
        text = Q[name]["case_keys"]
        for word in ("still", "vented", "typ", "max", "req_min", "goal_max", "emissivity 0", "emissivity 1"):
            assert word in text, (name, word)
    assert Q["junction_temperature"]["case_order"] == Q["bom_rating_checks"]["case_order"] == Q["local_temperature_per_part"]["case_order"]
