"""par-22 step 6: the records behind decks 13 and 14 (the FPGA bought, the global-sourcing rows with their date).

The decks' own tests are tests/test_par13_deck.py and tests/test_availability_deck.py; the net diff is
tests/test_net_changes.py; the identifier rule over both decks is tests/test_deck_standard.py.
"""
import csv
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "parts")]
import sourcing_routes as sr  # noqa: E402

DECKS = ("13_parts_final", "14_parts_availability")


def test_both_decks_are_checked_by_the_design_review_standard():
    from test_deck_standard import DECKS as checked
    names = {p.parent.name for p in checked}
    assert set(DECKS) <= names
    for d in DECKS:
        deck = yaml.safe_load((ROOT / "analysis" / d / "deck.yaml").read_text())
        assert deck["standard"] == "design-review" and deck["reference"] is True


def test_u30_is_held_in_the_inventory_as_user_reported():
    with (ROOT / "parts/inventory.csv").open(newline="") as fh:
        rows = [r for r in csv.DictReader(fh) if r.get("lcsc") == "C1521781"]
    assert len(rows) == 1 and int(rows[0]["qty"]) == 4
    assert "user-reported" in " ".join(rows[0].values()) and "2026-12-08" in " ".join(rows[0].values())


def test_u30_is_held_in_the_routes_and_not_on_the_purchase_list():
    with (ROOT / "parts/out/routes.csv").open(newline="") as fh:
        u30 = next(r for r in csv.DictReader(fh) if r["refs"] == "U30")
    assert int(u30["held"]) >= int(u30["need"])
    with (ROOT / "parts/out/purchase_list.csv").open(newline="") as fh:
        assert "U30" not in {r["refs"] for r in csv.DictReader(fh)}


def test_every_global_sourcing_row_is_read_with_its_date_and_who():
    rows = sr.load_global_stock()
    assert rows
    for mpn, r in rows.items():
        assert re.fullmatch(r"\d{4}-\d\d-\d\d", r["date"]), mpn
        assert r["who"].strip() and r["where_seen"].strip(), mpn
        assert sr.global_age_days(r["date"], "2026-12-09") is not None
