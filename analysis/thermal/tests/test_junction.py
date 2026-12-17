"""brd-02 step 4 (THM-02): junction temperature of every heat-making part."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis._shared import board_geometry as G  # noqa: E402
from analysis.thermal.models import inputs as I  # noqa: E402
from analysis.thermal.models import junction as J  # noqa: E402
from analysis.thermal.models import packages as PK  # noqa: E402
from analysis.thermal.models import plate as PL  # noqa: E402

K70 = {c: PL.case_key(c, "max", "req_max", "none") for c in ("still", "vented")}


@pytest.fixture(scope="module")
def world():
    inp = I.load()
    geom = G.read()
    stackup = yaml.safe_load((ROOT / "analysis" / "_shared" / "stackup.yaml").read_text())
    plate = PL.from_inputs(inp, geom, stackup)
    res = PL.run(inp, plate, geom.pads)
    pk = PK.build(inp)
    return inp, pk, res, J.build(inp, pk, res)


def test_arithmetic_on_a_hand_case():
    """Tj = T_local + P x term, written out for one fake part (no board)."""
    inp = {"parts": {"X1": {"ref": "X1", "value": "x", "heat": "published", "placed": True, "typ_w": 1.5, "max_w": 2.0,
                            "position_flag": None}}}
    pkrow = {"mpn": "NOPE", "ref": "X1", "flags": [], "tj_limit": {"c": 125.0, "kind": "operating", "sheet": "s", "page": 1, "what": "w"},
             "package_term": {"c_per_w": 10.0, "basis": "theta_jb"}, "theta_ja": {"c_per_w": 50.0}, "tj_equals_local_by_sheet": False}
    local = {PL.case_key(c, d, a, r): 80.0 for c, d, a, r in J.case_keys()}
    row = J.part_row("X1", inp, pkrow, local)
    c = row["cases"][PL.case_key("still", "max", "req_max", "none")]
    assert c["tj_c"] == pytest.approx(80.0 + 2.0 * 10.0)
    assert c["tests"][0]["margin_k"] == pytest.approx(125.0 - 100.0)
    assert c["verdict"] == "pass"
    c = row["cases"][PL.case_key("still", "typ", "req_max", "none")]
    assert c["tj_c"] == pytest.approx(95.0)
    # theta JA only: bracket, upper bound is the verdict
    pkrow["package_term"] = None
    row = J.part_row("X1", inp, pkrow, local)
    c = row["cases"][PL.case_key("still", "max", "req_max", "none")]
    assert (c["tj_lower_c"], c["tj_c"]) == (80.0, pytest.approx(180.0))
    assert c["verdict"] == "fail" and row["bracketed"]


def test_every_heat_making_part_has_a_row_in_every_case(world):
    inp, pk, res, rows = world
    assert set(rows) == set(pk)
    n_cases = 2 * 2 * 5 * 2
    for ref, r in rows.items():
        if inp["parts"][ref]["placed"]:
            assert len(r["cases"]) == n_cases, ref
        else:
            assert not r["cases"] and r["flag"], ref
    assert {"U30", "U14", "U22", "U8", "U45"} <= set(rows)


def test_junction_is_at_least_local_and_follows_cooling(world):
    _, _, _, rows = world
    for ref, r in rows.items():
        for k, c in r["cases"].items():
            if c["tj_c"] is not None:
                assert c["tj_c"] >= c["t_local_c"] - 1e-9, (ref, k)
                assert c["tj_lower_c"] <= c["tj_c"] + 1e-9
        for diss in ("typ", "max"):
            for rad in ("none", "black"):
                s = r["cases"].get(PL.case_key("still", diss, "req_max", rad))
                v = r["cases"].get(PL.case_key("vented", diss, "req_max", rad))
                if s and s["tj_c"] is not None:
                    assert v["tj_c"] <= s["tj_c"] + 1e-9, ref


def test_rule5_fpga_junction_bound(world):
    """Rule 5: U30 Tj <= 100 C (corners.yaml, DS181 p3, I grade). The bound is read, not typed here."""
    inp, _, _, rows = world
    bound = inp["film"]["fpga_tj_max_c"]
    assert bound == 100.0
    assert rows["U30"]["limits"][0]["limit_c"] == bound
    assert rows["U30"]["term_c_per_w"] == 6.9 and rows["U30"]["grade"]["grade_applied"] == "I"
    f = J.fpga(rows, bound)
    # the FPGA holds the bound where it is cool enough, and every failing case is a published fail, never silent
    for k, v in f.items():
        c = rows["U30"]["cases"][k]
        assert (v["verdict"] == "fail") == (c["verdict"] == "fail") or c["tests"][1]["verdict"] == "fail"
    # at the required 70 C ambient the worst case is past the bound in both cooling cases (expected, see the findings)
    assert f[K70["still"]]["verdict"] == "fail" and f[K70["vented"]]["verdict"] == "fail"
    # at 0 C ambient and typical dissipation vented, it holds
    assert f[PL.case_key("vented", "typ", "req_min", "none")]["verdict"] == "pass"


def test_every_part_past_a_bound_is_a_flagged_row(world):
    """Every failing (part, limit) at the required ambient sits on a row that is a published fail with its sheet page."""
    _, _, _, rows = world
    for cooling in J.COOLING:
        for diss in J.DISS:
            ex = J.exceedances(rows, cooling, diss, "req_max")
            assert ex == sorted(ex, key=lambda x: x["margin_k"])
            for e in ex:
                r = rows[e["ref"]]
                lim = next(x for x in r["limits"] if x["name"] == e["limit"])
                assert lim["sheet"] and lim["page"], e
                assert r["cases"][PL.case_key(cooling, diss, "req_max", "none")]["verdict"] == "fail"
                assert e["margin_k"] < 0


def test_part_without_thermal_resistance_is_flagged_not_computed(world):
    inp, _, _, rows = world
    for ref in ("U11", "U16", "U32", "U40", "U6", "Y2"):
        r = rows[ref]
        assert r["flag"] and r["term_c_per_w"] is None, ref
        c = r["cases"][K70["still"]]
        assert c["tj_c"] is None
        # held to its sheet's operating or ambient range on the local temperature instead
        assert r["limits"][0]["kind"] == "local"
    for ref in ("U1", "U8", "U33", "U45"):                  # theta JA only: bracketed
        assert rows[ref]["bracketed"] and rows[ref]["term_lower_c_per_w"] == 0.0


def test_unpublished_dissipation_is_a_flag_never_zero(world):
    inp, _, _, rows = world
    for ref, p in inp["parts"].items():
        if p["heat"] in ("flagged_no_row", "flagged_unknown") and ref in rows:
            assert rows[ref]["flag"] and rows[ref]["typ_w"] is None
            for c in rows[ref]["cases"].values():
                assert c["tj_c"] is None and c["verdict"] != "pass"


def test_pa_and_fpga_extra_limits_are_tested(world):
    _, _, _, rows = world
    names = [x["name"] for x in rows["U14"]["limits"]]
    assert any("TQP5525" in n for n in names) and rows["U14"]["limits"][0]["limit_c"] == 170.0
    assert any("not fed back" in f for f in rows["U14"]["flags"])
    assert [x["limit_c"] for x in rows["U30"]["limits"]] == [100.0, 85.0]
    # the stricter commercial limit can only fail more
    for c in rows["U30"]["cases"].values():
        t = c["tests"]
        assert not (t[0]["verdict"] == "fail" and t[1]["verdict"] == "pass")


def test_max_ambient_consistent_with_a_direct_solve(world):
    """The ambient at which U30 holds 100 C, from the 70 C case, gives Tj = 100 C when the ambient is that."""
    _, _, _, rows = world
    amb = J.max_ambient_for_limits(rows, "vented", "max")["U30"]
    c = rows["U30"]["cases"][PL.case_key("vented", "max", "req_max", "none")]
    assert c["tj_c"] - 70.0 + amb == pytest.approx(100.0)
