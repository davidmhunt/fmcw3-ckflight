"""Tests of parts/sourcing_routes.py (par-21): each rule on fixture rows, and the committed routes
against the parts record, the spares list and the inventory."""
import csv
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "parts"))
sys.path.insert(0, str(ROOT / "tools"))
import final_parts as fp  # noqa: E402
import sourcing_routes as sr  # noqa: E402

JLC_DB = {"C1": {"stock": 1000, "library": "Basic", "price": 0.01},
          "C2": {"stock": 5, "library": "Extended", "price": 1.5},
          "C3": {"stock": 0, "library": "Extended", "price": 2.0}}
DK = {"STOCKED": {"stock": 500, "unit_price": 3.0, "pn": "X-ND", "lifecycle": "Active",
                  "lead_weeks": "", "checked": "2026-12-08T15:40-05:00"},
      "THIN": {"stock": 7, "unit_price": 3.0, "pn": "T-ND", "lifecycle": "Active",
               "lead_weeks": "", "checked": ""},
      "NFND": {"stock": 900, "unit_price": 3.0, "pn": "N-ND", "lifecycle": "NFND",
               "lead_weeks": "12", "checked": ""},
      "EMPTY": {"stock": 0, "unit_price": None, "pn": "", "lifecycle": "Active",
                "lead_weeks": "", "checked": ""}}


def jlc(lcsc):
    return JLC_DB.get(lcsc)


def dk(term, need):
    return DK.get(term)


def row(**kw):
    base = {c: "" for c in fp.COLUMNS}
    base.update(board="2rx", refs="U1", role="r", original_mpn="STOCKED", chosen_mpn="STOCKED",
                route="jlc-stock", fitted="yes", status="applied", change="none", lcsc="C1")
    base.update(kw)
    return base


def ev(r, boards=3, spares=None, inv=None, watch=None):
    return sr.evaluate(r, boards, spares or {}, jlc, dk, inv or {}, watch or [], "2026-12-08")


# ---------------------------------------------------------------- the rules

def test_jlc_stock_when_stock_covers_need_plus_spares():
    rec = ev(row(lcsc="C1"), spares={("2rx", "STOCKED"): 2})
    assert (rec["need"], rec["spares"], rec["buy_qty"], rec["route"]) == (3, 2, 5, "jlc-stock")


def test_jlc_stock_at_exactly_buy_qty():
    rec = ev(row(lcsc="C2"), spares={("2rx", "STOCKED"): 2})        # JLC 5 = 3 + 2
    assert rec["route"] == "jlc-stock"


def test_one_short_of_need_plus_spares_goes_to_global_sourcing():
    rec = ev(row(lcsc="C2"), spares={("2rx", "STOCKED"): 3})        # JLC 5 < 6, DigiKey 500
    assert rec["route"] == "global-sourcing"


def test_inventory_counts_as_jlc_stock():
    rec = ev(row(lcsc="C3"), inv={"C3": 5}, spares={("2rx", "STOCKED"): 2})
    assert (rec["jlc_stock"], rec["held"], rec["route"]) == (5, 5, "jlc-stock")


def test_global_sourcing_when_jlc_has_none_and_digikey_covers():
    rec = ev(row(lcsc="C3"))
    assert rec["route"] == "global-sourcing" and rec["dk_stock"] == 500


def test_global_sourcing_when_not_in_the_jlc_library():
    rec = ev(row(lcsc=""))
    assert rec["route"] == "global-sourcing" and "not in the JLC library" in rec["note"]


def test_needs_replacement_when_neither_has_stock():
    rec = ev(row(lcsc="C3", chosen_mpn="EMPTY", original_mpn="EMPTY"))
    assert rec["route"] == "needs-replacement"


def test_digikey_stock_below_buy_qty_is_needs_replacement():
    rec = ev(row(lcsc="C3", chosen_mpn="THIN"), boards=3, spares={("2rx", "THIN"): 5})   # 7 < 8
    assert rec["route"] == "needs-replacement"
    assert ev(row(lcsc="C3", chosen_mpn="THIN"), boards=3, spares={("2rx", "THIN"): 4})["route"] == "global-sourcing"


def test_no_digikey_answer_is_needs_replacement_and_says_so():
    rec = ev(row(lcsc="C3", chosen_mpn="UNCACHED", original_mpn="UNCACHED"))
    assert rec["route"] == "needs-replacement" and "no DigiKey answer cached" in rec["note"]


def test_hand_soldered_is_digikey_direct_whatever_the_stock():
    assert ev(row(route="hand-solder", lcsc="C1"))["route"] == "digikey-direct"
    assert ev(row(route="hand-solder", lcsc="", chosen_mpn="EMPTY"))["route"] == "digikey-direct"


def test_part_not_named_is_needs_replacement_and_says_so():
    rec = ev(row(lcsc="", chosen_mpn="10 nF 0402 DC-cut capacitor (part named by par-12)"))
    assert rec["route"] == "needs-replacement" and "not named yet" in rec["note"]


# ---------------------------------------------------------------- global-sourcing stock (par-22)

def g(mpn="UNCACHED", stock=59, date="2026-12-08"):
    return {mpn: {"date": date, "mpn": mpn, "stock": stock, "where_seen": "JLC global sourcing", "who": "the user"}}


def evg(glob, boards=3, spares=None, **kw):
    kw.setdefault("lcsc", "C3")
    return sr.evaluate(row(**kw), boards, spares or {}, jlc, dk, {}, [], "2026-12-08", glob)


def test_global_stock_covers_a_line_digikey_has_no_answer_for():
    rec = evg(g(), chosen_mpn="UNCACHED", original_mpn="UNCACHED")
    assert rec["route"] == "global-sourcing" and rec["global_stock"] == 59
    assert (rec["global_date"], rec["global_who"]) == ("2026-12-08", "the user")
    assert "seen 2026-12-08 by the user" in rec["note"] and "older than" not in rec["note"]


def test_global_stock_short_of_buy_qty_does_not_cover():
    rec = evg(g(stock=5), spares={("2rx", "UNCACHED"): 3}, chosen_mpn="UNCACHED", original_mpn="UNCACHED")
    assert rec["route"] == "needs-replacement"
    rec = evg(g(stock=6), spares={("2rx", "UNCACHED"): 3}, chosen_mpn="UNCACHED", original_mpn="UNCACHED")
    assert rec["route"] == "global-sourcing"


def test_jlc_stock_comes_before_global_stock_and_global_before_digikey():
    assert sr.route_for(False, 10, 500, 10, 99) == "jlc-stock"
    assert sr.route_for(False, 0, None, 10, 10) == "global-sourcing"
    assert sr.route_for(False, 0, 0, 10, 9) == "needs-replacement"
    assert sr.route_for(True, 0, None, 10, 99) == "digikey-direct"
    # DigiKey also covers it: still global-sourcing, and the row is named in the note
    rec = evg(g("STOCKED"), chosen_mpn="STOCKED", original_mpn="STOCKED")
    assert rec["route"] == "global-sourcing" and "global-sourcing stock 59" in rec["note"]


def test_a_global_row_older_than_the_stock_check_shows_its_age():
    rec = evg(g(date="2026-12-05"), chosen_mpn="UNCACHED", original_mpn="UNCACHED")
    assert "3 days older than the stock check" in rec["note"]
    rec = evg(g(date="2026-12-07"), chosen_mpn="UNCACHED", original_mpn="UNCACHED")
    assert "1 day older than the stock check" in rec["note"]


def test_global_stock_is_not_summed_with_other_sources():
    # buy 6: JLC 5 + global 2 would make 7, but each source stands alone
    rec = evg(g(stock=2), spares={("2rx", "UNCACHED"): 3}, chosen_mpn="UNCACHED", original_mpn="UNCACHED", lcsc="C2")
    assert rec["route"] == "needs-replacement"


def test_loader_reads_the_committed_file_and_keeps_the_newest_row(tmp_path):
    got = sr.load_global_stock()
    u30 = got["XC7A100T-1FTG256I"]
    assert (u30["stock"], u30["where_seen"], u30["who"], u30["date"]) == (59, "JLC global sourcing", "the user", "2026-12-08")
    f = tmp_path / "g.csv"
    f.write_text("# c\ndate,mpn,stock,where_seen,who\n2026-12-01,A,5,x,me\n2026-12-03,A,2,x,me\n2026-12-02,A,9,x,me\n")
    assert sr.load_global_stock(f)["A"]["stock"] == 2
    assert sr.load_global_stock(tmp_path / "none.csv") == {}


def test_committed_global_stock_is_well_formed_and_names_fitted_parts():
    assert sr.check_global_stock() == []
    mpns = {r["chosen_mpn"].strip() for r in fp.load_parts() if r["fitted"] == "yes"}
    assert set(sr.load_global_stock()) <= mpns


def test_check_global_stock_flags_bad_rows(tmp_path):
    f = tmp_path / "g.csv"
    f.write_text("date,mpn,stock,where_seen,who\nyesterday,A,5,x,me\n2026-12-01,B,-1,x,me\n2026-12-01,C,2,,\n")
    assert len(sr.check_global_stock(f)) == 4


def test_global_age_days():
    assert sr.global_age_days("2026-12-05", "2026-12-08") == 3
    assert sr.global_age_days("2026-12-08", "2026-12-08") == 0
    assert sr.global_age_days("bad", "2026-12-08") is None


# ---------------------------------------------------------------- at risk

def test_not_for_new_designs_is_at_risk_whatever_the_route():
    for r in (row(chosen_mpn="NFND", lcsc="C1"), row(chosen_mpn="NFND", lcsc="C3"),
              row(chosen_mpn="NFND", route="hand-solder")):
        rec = ev(r)
        assert rec["at_risk"] == "at risk" and "not for new designs" in rec["risk"]


def test_digikey_stock_under_twice_the_need_is_at_risk():
    assert ev(row(chosen_mpn="THIN"), boards=4)["at_risk"] == "at risk"        # 7 < 8
    assert ev(row(chosen_mpn="THIN"), boards=3)["at_risk"] == ""               # 7 >= 6


def test_twice_the_need_is_not_counted_with_spares():
    # need 3, spares 10: twice the need is 6, DigiKey 7 is not at risk
    assert ev(row(chosen_mpn="THIN"), spares={("2rx", "THIN"): 10})["at_risk"] == ""


def test_stock_ok_and_active_is_not_at_risk():
    assert ev(row())["at_risk"] == ""


def test_unknown_digikey_stock_is_not_flagged_for_stock():
    assert ev(row(chosen_mpn="UNCACHED"))["at_risk"] == ""


def test_route_for_arithmetic():
    assert sr.route_for(False, 10, None, 10) == "jlc-stock"
    assert sr.route_for(False, 9, 10, 10) == "global-sourcing"
    assert sr.route_for(False, 9, 9, 10) == "needs-replacement"
    assert sr.route_for(False, 0, None, 1) == "needs-replacement"
    assert sr.route_for(True, 0, 0, 10) == "digikey-direct"


# ---------------------------------------------------------------- candidates

WATCH = [{"mpn": "A", "refdes": "U1", "role": "self", "drop_in": "self", "jlc_stock": "0", "dk_stock": "4"},
         {"mpn": "B", "refdes": "U1", "role": "substitute", "drop_in": "yes", "jlc_stock": "9", "dk_stock": ""},
         {"mpn": "C", "refdes": "U2", "role": "substitute", "drop_in": "no"}]


def test_candidates_list_the_other_watch_parts_of_the_same_refs():
    rec = ev(row(lcsc="C3", chosen_mpn="EMPTY", original_mpn="EMPTY"), watch=WATCH)
    assert rec["candidates"] == "A [self] JLC 0 DigiKey 4; B [yes] JLC 9 DigiKey 0"


def test_candidates_leave_out_the_chosen_part_and_other_refs():
    got = sr.candidates(row(refs="U1", chosen_mpn="A", original_mpn="A"), WATCH)
    assert got == "B [yes] JLC 9 DigiKey 0"


def test_a_replacement_line_without_a_candidate_says_none():
    rec = ev(row(lcsc="C3", chosen_mpn="EMPTY", refs="U9"), watch=WATCH)
    assert rec["candidates"] == "" and "no candidate in parts/watch.csv" in rec["note"]


def test_only_replacement_lines_have_candidates():
    assert ev(row(), watch=WATCH)["candidates"] == ""


# ---------------------------------------------------------------- spares

def test_spares_come_only_from_the_spares_list():
    assert ev(row())["spares"] == 0
    assert ev(row(), spares={("2rx", "STOCKED"): 4})["spares"] == 4
    assert ev(row(), spares={("1rx", "STOCKED"): 4})["spares"] == 0


def test_check_spares_flags_a_bad_or_stale_row():
    parts = [row(chosen_mpn="STOCKED")]
    good = {"board": "2rx", "mpn": "STOCKED", "spares": "2", "source": "x"}
    assert sr.check_spares([good], parts) == []
    assert sr.check_spares([{**good, "spares": "-1"}], parts)
    assert sr.check_spares([{**good, "spares": "two"}], parts)
    assert sr.check_spares([{**good, "source": ""}], parts)
    assert sr.check_spares([{**good, "mpn": "GONE"}], parts)
    assert sr.check_spares([good, good], parts)
    assert sr.check_spares([{**good, "board": "3rx"}], parts)


def test_no_spare_count_without_a_row_in_spares_csv():
    spares = sr.load_spares(sr.SPARES)
    with (ROOT / "parts" / "out" / "routes.csv").open(newline="") as fh:
        recs = list(csv.DictReader(fh))
    for r in recs:
        want = spares.get((r["board"], r["mpn"].strip()), 0)
        assert int(r["spares"]) == want, f"{r['refs']}: {r['spares']} spares, spares.csv says {want}"
        assert int(r["buy_qty"]) == int(r["need"]) + int(r["spares"])


def test_spares_csv_is_well_formed_and_matches_the_parts_record():
    with sr.SPARES.open(newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert rows and list(rows[0]) == sr.SPARES_COLS
    assert sr.check_spares(rows, fp.load_parts()) == []


# ---------------------------------------------------------------- the committed routes

def committed():
    with (ROOT / "parts" / "out" / "routes.csv").open(newline="") as fh:
        return list(csv.DictReader(fh))


def test_every_line_has_a_digikey_answer_or_says_why_not():
    """par-21 review: DigiKey is asked for every line, not only the thin ones. A line has a check
    time, and either a stock figure, `not listed at DigiKey`, or the note that it was not asked."""
    for r in committed():
        assert r["dk_checked"] or "DigiKey not asked" in r["note"], f"{r['refs'][:20]}: no DigiKey check"
        if r["dk_checked"] and r["dk_stock"] == "":
            assert "not listed at DigiKey" in r["note"], f"{r['refs'][:20]}: blank DigiKey stock"
        if r["dk_stock"] != "":
            assert r["lifecycle"], f"{r['refs'][:20]}: DigiKey stock without a lifecycle"


def test_a_part_digikey_does_not_list_is_not_stock_zero():
    def none_listed(term, need):
        return {"stock": None, "lifecycle": "", "checked": "2026-12-08T10:00+00:00"}
    rec = sr.evaluate(row(lcsc="C1"), 3, {}, jlc, none_listed, {}, [])
    assert rec["dk_stock"] == "" and rec["dk_checked"] and "not listed at DigiKey" in rec["note"]
    assert rec["at_risk"] == "" and rec["route"] == "jlc-stock"


def test_r19_is_not_a_route_line():
    assert "R19" not in {x for r in committed() for x in r["refs"].split(";")}


def test_every_fitted_line_of_the_2rx_has_exactly_one_route():
    want = [r["refs"] for r in fp.load_parts()
            if r["board"] == "2rx" and r["fitted"] == "yes" and r["route"]]
    got = committed()
    assert sorted(r["refs"] for r in got) == sorted(want)
    assert len(set(r["refs"] for r in got)) == len(got)
    assert {r["board"] for r in got} == {"2rx"}
    assert all(r["route"] in sr.ROUTES for r in got)


def test_every_ref_of_the_2rx_is_in_one_line_only():
    seen = [ref for r in committed() for ref in fp.split_refs(r["refs"])]
    assert len(seen) == len(set(seen))


def test_routes_obey_the_rules_row_by_row():
    for r in committed():
        buy, jlc_stock = int(r["buy_qty"]), int(r["jlc_stock"])
        dk_stock = None if r["dk_stock"] == "" else int(r["dk_stock"])
        hand = next(x for x in fp.load_parts() if x["board"] == "2rx" and x["refs"] == r["refs"])["route"] == "hand-solder"
        assert r["route"] == sr.route_for(hand, jlc_stock, dk_stock, buy), r["refs"]
        assert bool(r["at_risk"]) == bool(sr.risk_for(r["lifecycle"], dk_stock, int(r["need"]))), r["refs"]


def test_needs_replacement_lines_list_candidates_or_say_none():
    for r in committed():
        if r["route"] == "needs-replacement":
            assert r["candidates"] or "no candidate" in r["note"] or "not named yet" in r["note"], r["refs"]


def test_every_line_carries_the_date_of_its_stock():
    for r in committed():
        assert r["jlc_db_date"], r["refs"]
        if r["dk_stock"] != "":
            assert r["dk_checked"], r["refs"]


def test_inventory_held_is_what_inventory_csv_says():
    held = sr.held_lookup(fp.load_inventory())
    for r in committed():
        assert int(r["held"] or 0) == held(r["lcsc"], r["mpn"]), r["refs"]


def test_held_matches_by_lcsc_or_mpn_and_counts_each_row_once():
    held = sr.held_lookup([{"mpn": "A", "lcsc": "C1", "qty": "3"}, {"mpn": "A", "lcsc": "", "qty": "2"},
                           {"mpn": "B (x)", "lcsc": "C9", "qty": "5"}, {"mpn": "Z", "lcsc": "C7", "qty": "1"}])
    assert held("C1", "A") == 5          # one by LCSC and MPN, one by MPN only
    assert held("", "B") == 5            # no LCSC on the line: matched by MPN
    assert held("C7", "Y") == 1 and held("", "Q") == 0


# ---------------------------------------------------------------- the purchase list

def rrow(**kw):
    base = {c: "" for c in sr.COLS}
    base.update(board="2rx", refs="U1", role="r", mpn="M", lcsc="C1", boards=3, need=3, spares=0,
                buy_qty=3, jlc_stock=1000, jlc_unit_price="0.5", dk_unit_price="2", route="jlc-stock",
                jlc_db_date="2026-12-08")
    base.update(kw)
    return base


def test_purchase_row_leaves_out_what_is_held_in_full():
    assert sr.purchase_row(rrow(held=3, buy_qty=3, jlc_stock=1003)) is None
    p = sr.purchase_row(rrow(held=2, buy_qty=5, jlc_stock=1002))
    assert (p["buy_qty"], p["jlc_db_stock"], p["ext_price"]) == (3, 1000, "1.50")


def test_buy_now_for_global_sourcing_and_thin_jlc_only_lines():
    assert sr.purchase_row(rrow(route="global-sourcing", jlc_stock=0, dk_stock=50))["buy_now"] == "buy now"
    assert sr.purchase_row(rrow(jlc_stock=20, dk_stock=0, buy_qty=5))["buy_now"] == "buy now"   # 20 < 25
    assert sr.purchase_row(rrow(jlc_stock=25, dk_stock=0, buy_qty=5))["buy_now"] == ""
    assert sr.purchase_row(rrow(jlc_stock=20, dk_stock=900, buy_qty=5))["buy_now"] == ""        # DigiKey too
    assert sr.purchase_row(rrow())["buy_now"] == ""


def test_unit_price_comes_from_the_source_and_replacement_lines_have_none():
    assert sr.purchase_row(rrow())["unit_price"] == "0.5"
    assert sr.purchase_row(rrow(route="global-sourcing", jlc_stock=0, dk_stock=9))["unit_price"] == "2"
    p = sr.purchase_row(rrow(route="needs-replacement", jlc_stock=0, dk_stock=0))
    assert p["unit_price"] == p["ext_price"] == "" and p["buy_now"] == ""


def test_totals_sum_the_rows():
    rows = sr.purchase_list([rrow(refs="A"), rrow(refs="B", buy_qty=4),
                             rrow(refs="C", route="needs-replacement", jlc_stock=0)])
    t = sr.totals(rows)
    assert t["jlc-stock"] == {"lines": 2, "units": 7, "price": 3.5, "unpriced": 0}
    assert t["needs-replacement"]["unpriced"] == 1


def purchase_committed():
    with (ROOT / "parts" / "out" / "purchase_list.csv").open(newline="") as fh:
        return list(csv.DictReader(fh))


def test_purchase_list_equals_the_lines_to_buy_less_the_inventory():
    want = {r["refs"]: int(r["buy_qty"]) - int(r["held"] or 0) for r in committed()
            if int(r["buy_qty"]) > int(r["held"] or 0)}
    got = purchase_committed()
    assert {p["refs"]: int(p["buy_qty"]) for p in got} == want
    assert [dict(p) for p in got] == [{k: str(v) for k, v in p.items()} for p in sr.purchase_list(committed())]


def test_purchase_list_extended_prices_and_totals_recompute():
    rows = purchase_committed()
    for p in rows:
        if p["unit_price"]:
            assert float(p["ext_price"]) == pytest.approx(float(p["unit_price"]) * int(p["buy_qty"]), abs=0.0051)
    t = sr.totals(rows)
    assert sum(v["lines"] for v in t.values()) == len(rows)
    doc = (ROOT / "docs" / "par-03-choices.md").read_text()
    assert sr.render_doc(sr.purchase_list(committed()), committed()) in doc


def test_purchase_list_marks_the_urgent_lines():
    now = {p["mpn"] for p in purchase_committed() if p["buy_now"]}
    held_in_full = {r["mpn"] for r in committed() if sr.purchase_row(r) is None}
    for mpn in ("HMC431LP4E", "LTC2292IUP#PBF", "PL133-37TI-R", "ADL5802ACPZ-R7", "5400BL15B0050001E"):
        assert mpn in now or mpn in held_in_full, mpn   # urgent until bought
    for p in purchase_committed():
        if p["route"] == "global-sourcing":
            assert p["buy_now"], p["refs"]


# ---------------------------------------------------------------- the order pack

def prow(**kw):
    base = rrow(**kw)
    return sr.purchase_row(base)


def test_order_for_each_route():
    assert sr.order_for(prow(route="global-sourcing", jlc_stock=0, dk_stock=50)) == "jlc_global_sourcing"
    assert sr.order_for(prow(route="digikey-direct", jlc_stock=0)) == "digikey"
    assert sr.order_for(prow(jlc_stock=14, buy_qty=3)) == "jlc_prebuy"        # 14 < 5 x 3
    assert sr.order_for(prow(jlc_stock=15, buy_qty=3)) is None                # with the assembly order
    assert sr.order_for(prow(route="needs-replacement", jlc_stock=0)) is None


def test_prebuy_compares_jlc_own_stock_with_what_is_bought():
    # held 3 of buy 4: JLC's own stock 2 against 5 x 1 to buy
    p = prow(held=3, buy_qty=4, jlc_stock=5)
    assert (p["buy_qty"], p["jlc_db_stock"], sr.order_for(p)) == (1, 2, "jlc_prebuy")


def fixture_routes():
    return [rrow(refs="A", route="global-sourcing", jlc_stock=0, dk_stock=50, mpn="GS", lcsc=""),
            rrow(refs="B;C", jlc_stock=10, buy_qty=8, need=8, mpn="THIN", lcsc="C9"),
            rrow(refs="D", route="digikey-direct", jlc_stock=0, dk_stock=99, dk_pn="D-ND", mpn="SMA"),
            rrow(refs="E", mpn="PLENTY")]


def test_order_pack_puts_each_line_in_its_file():
    routes = fixture_routes()
    pns = {r["refs"]: r["dk_pn"] for r in routes}
    rows = [dict(p, dk_pn=pns[p["refs"]]) for p in sr.purchase_list(routes)]
    pack = sr.order_pack(rows, {("2rx", "A"): "Maker", ("2rx", "B;C"): "Maker2"})
    assert [(r["Designator"], r["Digi-Key Part Number"]) for r in pack["jlc_global_sourcing"]] == [("A", "")]
    assert pack["jlc_prebuy"] == [{"LCSC Part Number": "C9", "Quantity": 8, "Manufacturer Part Number": "THIN",
                                   "Manufacturer": "Maker2", "Description": "r", "Designator": "B,C"}]
    assert pack["digikey"][0]["Digi-Key Part Number"] == "D-ND"
    assert sr.check_order_pack(routes, pack) == []


def test_check_order_pack_finds_missing_wrong_and_incomplete_rows():
    routes = fixture_routes()
    pack = sr.order_pack(sr.purchase_list(routes), {("2rx", "A"): "Maker"})
    pack["jlc_prebuy"][0]["Quantity"] = 7
    pack["digikey"] = []
    pack["jlc_global_sourcing"][0]["Quantity"] = 60
    probs = sr.check_order_pack(routes, pack)
    assert any("B,C: quantity 7, should be 8" in p for p in probs)
    assert any("digikey D: missing" in p for p in probs)
    assert any("over DigiKey stock 50" in p for p in probs)
    pack = sr.order_pack(sr.purchase_list(routes), {})
    assert any("no manufacturer part number or manufacturer" in p for p in sr.check_order_pack(routes, pack))


def test_check_order_pack_accepts_a_global_sourcing_line_the_global_stock_covers():
    # DigiKey 5 short of 8, but the hand-kept global-sourcing stock (par-22) covers it alone
    routes = [rrow(refs="A", route="global-sourcing", jlc_stock=0, dk_stock=5, global_stock=59,
                   buy_qty=8, need=8, mpn="GS", lcsc="")]
    pack = sr.order_pack(sr.purchase_list(routes), {("2rx", "A"): "Maker"})
    assert sr.check_order_pack(routes, pack) == []
    routes[0]["global_stock"] = 6
    assert any("over DigiKey stock 5 and global-sourcing stock 6" in p for p in sr.check_order_pack(routes, pack))


def test_the_latest_committed_order_pack_matches_the_routes():
    base = ROOT / "parts" / "out" / "orders"
    if not base.is_dir():
        pytest.skip("no order pack written yet")
    latest = max(base.iterdir(), key=lambda d: d.stat().st_mtime)
    pack = {}
    for o in sr.ORDERS:
        with (latest / f"{o}.csv").open(newline="") as fh:
            rows = list(csv.DictReader(fh))
        assert not rows or list(rows[0]) == sr.ORDER_COLS[o]
        pack[o] = rows
    assert sr.check_order_pack(committed(), pack) == []
