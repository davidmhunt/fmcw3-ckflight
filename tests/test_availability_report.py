"""Tests of parts/availability_report.py (par-14) on fixture JLC, DigiKey and inventory data."""
import csv
import datetime as dt
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "parts"))
sys.path.insert(0, str(ROOT / "tools"))
import availability_report as ar  # noqa: E402
import final_parts as fp  # noqa: E402

JLC_DB = {
    "C1": {"stock": 1000, "library": "Basic"},
    "C2": {"stock": 1000, "library": "Extended"},
    "C3": {"stock": 5, "library": "Extended"},
}


def jlc(lcsc):
    return JLC_DB.get(lcsc)


def row(**kw):
    base = {c: "" for c in fp.COLUMNS}
    base.update(board="2rx", refs="U1", role="role", original_mpn="A", chosen_mpn="A", change="none",
                route="jlc-stock", status="applied", fitted="yes", lcsc="C2", fallback="use B")
    base.update(kw)
    return base


def ev(r, boards=10, spares=2, dk=None, inv=None):
    dk = dk or (lambda row_, need: (None, "not cached"))
    return ar.evaluate(r, boards, spares, jlc, dk, {} if inv is None else inv)


# ---------------------------------------------------------------- need arithmetic

def test_need_qty():
    assert ar.need_qty(3, 10, 2) == 32
    assert ar.need_qty(1, 1, 0) == 1


def test_need_counts_refs_and_spares():
    rec = ev(row(refs="U1;U2;U3"))
    assert (rec["per_board"], rec["spares"], rec["need"]) == (3, 2, 32)


def test_basic_parts_get_no_spares():
    rec = ev(row(lcsc="C1", refs="R1;R2"))
    assert rec["library"] == "Basic" and rec["spares"] == 0 and rec["need"] == 20


def test_boards_and_spares_arguments():
    rec = ev(row(), boards=4, spares=5)
    assert rec["need"] == 9


# ---------------------------------------------------------------- inventory first

def test_inventory_taken_first_for_jlc_library():
    inv = {"C2": 6}
    rec = ev(row(route="jlc-library"), inv=inv)     # need 12
    assert rec["inventory"] == 6 and rec["inventory_used"] == 6 and inv["C2"] == 0
    assert rec["stock"] == 1006 and rec["source"] == "inventory+jlc"


def test_inventory_capped_at_need_and_shared():
    inv = {"C2": 15}
    a = ev(row(route="jlc-library", refs="U1"), inv=inv)           # need 12
    b = ev(row(route="jlc-library", refs="U2", board="1rx"), inv=inv)
    assert (a["inventory_used"], b["inventory"], b["inventory_used"]) == (12, 3, 3)
    assert inv["C2"] == 0


def test_inventory_ignored_for_jlc_stock_route():
    inv = {"C2": 50}
    rec = ev(row(route="jlc-stock"), inv=inv)
    assert rec["inventory"] == "" and rec["stock"] == 1000 and inv["C2"] == 50


def test_inventory_rescues_a_short_line():
    assert ev(row(lcsc="C3", route="jlc-stock"))["status"] == "cannot-build"
    assert ev(row(lcsc="C3", route="jlc-library"), inv={"C3": 100})["status"] == "ok"


# ---------------------------------------------------------------- status boundaries

@pytest.mark.parametrize("stock,need,status", [
    (None, 10, "unknown"),
    (0, 10, "cannot-build"),
    (9, 10, "cannot-build"),
    (10, 10, "low-margin"),       # covers it, nothing left
    (39, 10, "low-margin"),       # 29 left < 30
    (40, 10, "ok"),               # 30 left = 3 x need
    (41, 10, "ok"),
])
def test_classify_boundaries(stock, need, status):
    assert ar.classify(stock, need) == status


@pytest.mark.parametrize("stock,status", [
    (None, "unknown"),
    (0, "cannot-build"),
    (19, "cannot-build"),     # below refs x boards (20)
    (20, "no-spare"),         # covers the boards, not the spares
    (21, "no-spare"),
    (22, "low-margin"),       # need 22 covered, 0 left
    (87, "low-margin"),       # 65 left < 66
    (88, "ok"),               # 66 left = 3 x need
])
def test_classify_build_need_boundaries(stock, status):
    assert ar.classify(stock, 22, 20) == status     # 2 refs x 10 boards + 2 spares


def test_evaluate_fills_build_need_and_no_spare():
    rec = ev(row(lcsc="C3", refs="U1"), boards=2, spares=2)      # build 2, need 4, stock 5
    assert (rec["build_need"], rec["need"], rec["status"]) == (2, 4, "low-margin")
    rec = ev(row(lcsc="C3", refs="U1"), boards=4, spares=2)      # build 4, need 6, stock 5
    assert (rec["build_need"], rec["need"], rec["status"]) == (4, 6, "no-spare")
    assert ev(row(lcsc="C3", refs="U1"), boards=6, spares=2)["status"] == "cannot-build"


def test_basic_part_is_never_no_spare():
    rec = ev(row(lcsc="C1", refs="R1"), boards=1000)        # build need = need = 1000
    assert rec["build_need"] == rec["need"] == 1000 and rec["status"] == "low-margin"
    assert ev(row(lcsc="C1", refs="R1"), boards=1001)["status"] == "cannot-build"


def test_no_part_has_no_build_need():
    assert ev(row(route="", lcsc=""))["build_need"] == 0


def test_unknown_lcsc_and_no_route():
    rec = ev(row(lcsc="C999"))
    assert rec["status"] == "unknown" and "not in the JLC database" in rec["note"]
    rec = ev(row(route="", lcsc=""))
    assert rec["status"] == "no part" and rec["need"] == 0


def test_digikey_routes_use_digikey_stock():
    seen = []

    def dk(r, need):
        seen.append(need)
        return 25, "in stock"
    for route in ("jlc-sourcing", "hand-solder"):
        rec = ev(row(route=route, lcsc="", refs="U1;U2"), dk=dk)    # need 22
        assert rec["source"] == "digikey" and rec["stock"] == 25 and rec["status"] == "low-margin"
    assert seen == [22, 22]


def test_digikey_no_answer_is_unknown():
    rec = ev(row(route="hand-solder", lcsc=""))
    assert rec["status"] == "unknown" and "no DigiKey data" in rec["note"]


# ---------------------------------------------------------------- snapshot naming

def test_snapshot_naming_never_overwrites(tmp_path):
    day = dt.date(2026, 11, 25)
    lines = [ev(row())]
    extra = {"jlc_db_date": "2026-11-25", "dk_mode": "cache only", "boards": 10, "spares": 2}
    p1 = ar.write_snapshot(tmp_path, day, lines, extra, "cmd")
    first = (p1 / "lines.csv").read_text()
    p2 = ar.write_snapshot(tmp_path, day, lines, extra, "cmd")
    p3 = ar.write_snapshot(tmp_path, day, lines, extra, "cmd")
    assert [p.name for p in (p1, p2, p3)] == ["2026-11-25", "2026-11-25-2", "2026-11-25-3"]
    assert (p1 / "lines.csv").read_text() == first
    for name in ("lines.csv", "summary.json", "changes.csv", "provenance.md"):
        assert (p2 / name).is_file()
    assert ar.snapshots(tmp_path) == [p1, p2, p3]
    assert ar.previous_snapshot(tmp_path, p3) == p2
    assert ar.previous_snapshot(tmp_path, p1) == p3     # latest other than the new one
    assert ar.snapshot_dir(tmp_path, day).name == "2026-11-25-4"


def test_snapshot_ordering_by_date_then_suffix(tmp_path):
    for n in ("2026-11-24", "2026-11-25-2", "2026-11-25", "2026-11-25-10"):
        (tmp_path / n).mkdir()
        (tmp_path / n / "lines.csv").write_text("")
    assert [p.name for p in ar.snapshots(tmp_path)] == [
        "2026-11-24", "2026-11-25", "2026-11-25-2", "2026-11-25-10"]
    assert ar.previous_snapshot(tmp_path).name == "2026-11-25-10"


def test_second_snapshot_records_diff(tmp_path):
    extra = {"jlc_db_date": "d", "dk_mode": "cache only", "boards": 10, "spares": 2}
    p1 = ar.write_snapshot(tmp_path, dt.date(2026, 11, 24), [ev(row(lcsc="C2"))], extra, "c")
    assert (p1 / "changes.csv").read_text().strip().count("\n") == 0
    p2 = ar.write_snapshot(tmp_path, dt.date(2026, 11, 25), [ev(row(lcsc="C3"))], extra, "c")
    import json
    s = json.loads((p2 / "summary.json").read_text())
    assert s["previous_snapshot"] == p1.name and s["changes_since_previous"] == 1
    assert s["cannot_build"] == 1 and s["counts_by_board"] == {"2rx": {"cannot-build": 1}}
    assert (s["no_spare"], s["low_margin"], s["shared_low"]) == (0, 0, 0)
    with (p2 / "changes.csv").open(newline="") as fh:
        ch = list(csv.DictReader(fh))
    assert ch[0]["old_status"] == "ok" and ch[0]["new_status"] == "cannot-build"
    assert ch[0]["under_100x"] == "yes" and ch[0]["stock_change_pct"] == "-100"


# ---------------------------------------------------------------- diff

def rec(refs, status, stock, board="2rx", need=12, per_board=1, boards=10):
    return {"board": board, "refs": refs, "status": status, "stock": stock, "need": need,
            "per_board": per_board, "boards": boards}


def test_diff_lines():
    old = [rec("U1", "ok", 100), rec("U2", "low-margin", 15), rec("U3", "ok", 50), rec("U9", "ok", 1)]
    new = [rec("U1", "ok", 100), rec("U2", "cannot-build", 5), rec("U3", "ok", 60), rec("U4", "ok", 7)]
    d = {r["refs"]: r for r in ar.diff_lines(old, new)}
    assert set(d) == {"U2", "U3", "U4", "U9"}
    assert (d["U2"]["change"], d["U2"]["old_status"], d["U2"]["new_status"]) == (
        "changed", "low-margin", "cannot-build")
    assert (d["U3"]["old_stock"], d["U3"]["new_stock"]) == (50, 60)    # same status, 20 % move
    assert d["U4"]["change"] == "new line" and d["U9"]["change"] == "removed line"


def test_diff_stock_move_threshold_and_under_100x_column():
    old = [rec("U1", "ok", 1000), rec("U2", "ok", 1000), rec("U3", "ok", 100), rec("U4", "ok", 5000)]
    new = [rec("U1", "ok", 801), rec("U2", "ok", 800), rec("U3", "ok", 100), rec("U4", "ok", 1000)]
    d = {r["refs"]: r for r in ar.diff_lines(old, new)}
    assert set(d) == {"U2", "U4"}                 # 19.9 % is not a change, 20 % is
    assert d["U2"]["stock_change_pct"] == "-20" and d["U2"]["under_100x"] == "yes"    # 800 < 1200
    assert d["U4"]["stock_change_pct"] == "-80" and d["U4"]["under_100x"] == "yes"
    d = ar.diff_lines([rec("U5", "ok", 5000)], [rec("U5", "ok", 2000)])
    assert d[0]["under_100x"] == "no" and d[0]["need"] == 12      # 2000 >= 1200
    d = ar.diff_lines([rec("U5", "ok", 5000)], [rec("U5", "ok", 1000, need=5)])
    assert d[0]["under_100x"] == "no"
    assert set(d[0]) >= {"stock_change_pct", "under_100x"}


def test_diff_status_change_without_stock_move_and_no_data():
    d = ar.diff_lines([rec("U1", "ok", 100)], [rec("U1", "unknown", "")])
    assert d[0]["under_100x"] == "" and d[0]["stock_change_pct"] == ""
    d = ar.diff_lines([rec("U1", "ok", "")], [rec("U1", "ok", "")])
    assert d == []


def test_old_statuses_are_mapped():
    assert ar.map_old_status(rec("U1", "thin", 20)) == "low-margin"
    assert ar.map_old_status(rec("U1", "short", 5)) == "cannot-build"       # 5 < 1 x 10
    assert ar.map_old_status(rec("U1", "short", 11)) == "no-spare"          # covers 10, not 12
    assert ar.map_old_status({"status": "short", "stock": 1}) == "cannot-build"   # no line data
    for st in ("ok", "unknown", "no part", "cannot-build", "no-spare", "low-margin"):
        assert ar.map_old_status(rec("U1", st, 1)) == st


def test_diff_reads_old_short_and_thin_as_new_names():
    old = [rec("U1", "short", 5), rec("U2", "thin", 20), rec("U3", "short", 11)]
    new = [rec("U1", "cannot-build", 5), rec("U2", "low-margin", 20), rec("U3", "no-spare", 11)]
    assert ar.diff_lines(old, new) == []            # no change, only the names moved
    d = ar.diff_lines(old, [rec("U1", "ok", 5), rec("U2", "low-margin", 20), rec("U3", "ok", 11)])
    assert {(r["refs"], r["old_status"], r["new_status"]) for r in d} == {
        ("U1", "cannot-build", "ok"), ("U3", "no-spare", "ok")}


# ---------------------------------------------------------------- shared.csv

def line(board, mpn, refs, route="jlc-stock", lcsc="C2", **kw):
    r = ev(row(board=board, chosen_mpn=mpn, refs=refs, route=route, lcsc=lcsc), **kw)
    return r


def test_shared_lists_parts_on_both_boards_only():
    lines = [line("2rx", "A", "U1"), line("1rx", "A", "U1"), line("2rx", "B", "U2"),
             line("1rx", "C", "U3"), line("2rx", "D", "U4", route="hand-solder", lcsc=""),
             line("1rx", "D", "U4", route="hand-solder", lcsc="")]
    sh = ar.shared_lines(lines)
    assert [r["mpn"] for r in sh] == ["A"]          # B and C on one board, D not a JLC route


def test_shared_combined_need_and_status():
    # C3: JLC stock 5. Each board needs 1 x 2 boards + 2 spares = 4 (build 2): alone low-margin
    # or no-spare is not enough; both together need 8 (build 4) against 5: no-spare.
    a, b = line("2rx", "A", "U1", lcsc="C3", boards=2), line("1rx", "A", "U1", lcsc="C3", boards=2)
    assert a["status"] == b["status"] == "low-margin"
    (s,) = ar.shared_lines([a, b])
    assert (s["need_2rx"], s["need_1rx"], s["combined_need"]) == (4, 4, 8)
    assert (s["combined_build_need"], s["stock"], s["status"]) == (4, 5, "no-spare")
    # three boards each: build 6, need 10 per board; combined build 6 > ... 12 > 5
    a, b = line("2rx", "A", "U1", lcsc="C3", boards=3), line("1rx", "A", "U1", lcsc="C3", boards=3)
    assert ar.shared_lines([a, b])[0]["status"] == "cannot-build"


def test_shared_fine_alone_cannot_build_together():
    lines = [line("2rx", "V", "U10;U11;U12;U13;U14", lcsc="C3", boards=1, spares=0),
             line("1rx", "V", "U10;U11;U12;U13;U14", lcsc="C3", boards=1, spares=0)]
    assert [r["status"] for r in lines] == ["low-margin", "low-margin"]    # 5 stock, need 5
    (s,) = ar.shared_lines(lines)
    assert (s["combined_need"], s["stock"], s["status"]) == (10, 5, "cannot-build")


def test_shared_adds_needs_of_the_same_mpn_on_one_board_and_counts_inventory_once():
    lines = [line("2rx", "A", "U1", route="jlc-library", boards=1, spares=0),
             line("2rx", "A", "U2", route="jlc-library", boards=1, spares=0),
             line("1rx", "A", "U1", route="jlc-library", boards=1, spares=0)]
    (s,) = ar.shared_lines(lines, {"C2": 7})
    assert (s["need_2rx"], s["need_1rx"], s["combined_need"]) == (2, 1, 3)
    assert (s["jlc_stock"], s["inventory"], s["stock"]) == (1000, 7, 1007)
    assert s["refs_2rx"] == "U1;U2" and s["route"] == "jlc-library"
    (s,) = ar.shared_lines([line("2rx", "A", "U1", boards=1), line("1rx", "A", "U1", boards=1)],
                           {"C2": 7})                      # jlc-stock route: inventory not used
    assert (s["inventory"], s["stock"]) == (0, 1000)


def test_shared_unknown_stock_and_order():
    lines = [line("2rx", "A", "U1", lcsc="C999"), line("1rx", "A", "U1", lcsc="C999"),
             line("2rx", "B", "U2", lcsc="C3"), line("1rx", "B", "U2", lcsc="C3"),
             line("2rx", "Z", "U3"), line("1rx", "Z", "U3")]
    sh = ar.shared_lines(lines)
    assert [(r["mpn"], r["status"]) for r in sh] == [
        ("B", "cannot-build"), ("A", "unknown"), ("Z", "ok")]
    assert sh[1]["stock"] == ""


def test_snapshot_writes_shared_csv_and_counts(tmp_path):
    lines = [line("2rx", "V", "U10", lcsc="C3", boards=3), line("1rx", "V", "U10", lcsc="C3", boards=3),
             line("2rx", "A", "U1"), line("1rx", "A", "U1")]
    extra = {"jlc_db_date": "d", "dk_mode": "cache only", "boards": 3, "spares": 2,
             "inventory": {}}
    p = ar.write_snapshot(tmp_path, dt.date(2026, 12, 1), lines, extra, "c")
    with (p / "shared.csv").open(newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert list(rows[0]) == ar.SHARED_COLS
    assert [(r["mpn"], r["status"]) for r in rows] == [("V", "cannot-build"), ("A", "ok")]
    import json
    s = json.loads((p / "summary.json").read_text())
    assert s["shared_parts"] == 2 and s["shared_low"] == 1
    assert s["shared_counts"] == {"cannot-build": 1, "ok": 1}
    assert s["counts_by_board"]["1rx"] == {"low-margin": 1, "ok": 1}   # fine alone


def test_diff_compares_stock_as_text_and_keys_by_board():
    assert ar.diff_lines([rec("U1", "ok", "100")], [rec("U1", "ok", 100)]) == []
    d = ar.diff_lines([rec("U1", "ok", 1)], [rec("U1", "ok", 1, board="1rx")])
    assert {r["change"] for r in d} == {"new line", "removed line"}


# ---------------------------------------------------------------- --check failures

def good_rows():
    return [row(), row(refs="U2", route="hand-solder", lcsc="", chosen_mpn="X1")]


def test_check_inputs_good():
    assert ar.check_inputs(good_rows(), [{"lcsc": "C2", "qty": "3"}]) == []


def test_check_inputs_failures():
    p = ar.check_inputs([row(lcsc="")], [])
    assert len(p) == 1 and "no LCSC number" in p[0]
    p = ar.check_inputs([row(route="hand-solder", lcsc="", chosen_mpn="", digikey_pn="")], [])
    assert len(p) == 1 and "no MPN or DigiKey number" in p[0]
    assert any("route" in x for x in ar.check_inputs([row(route="bogus")], []))
    assert any("board" in x for x in ar.check_inputs([row(board="3rx")], []))
    assert any("no refs" in x for x in ar.check_inputs([row(refs="")], []))
    assert any("qty" in x for x in ar.check_inputs([], [{"lcsc": "C1", "qty": "x"}]))
    assert any("qty" in x for x in ar.check_inputs([], [{"lcsc": "C1", "qty": "-1"}]))
    assert any("no lcsc" in x for x in ar.check_inputs([], [{"lcsc": " ", "qty": "1"}]))
    assert "lacks columns" in ar.check_inputs([{"board": "2rx"}], [])[0]


def test_check_inputs_ignores_unfitted_and_planned_unnamed():
    assert ar.check_inputs([row(lcsc="", fitted="no")], []) == []
    planned = row(lcsc="", change="design", status="decided")
    assert ar.check_inputs([planned], []) == []
    assert ar.check_inputs([row(lcsc="", change="design", status="applied")], []) != []


def write_csv(path, cols, rows):
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


def test_main_check_exits_1_on_bad_row_without_writing(tmp_path, capsys):
    parts, inv, out = tmp_path / "p.csv", tmp_path / "i.csv", tmp_path / "out"
    write_csv(parts, fp.COLUMNS, [row(lcsc="")])
    write_csv(inv, fp.INV_COLUMNS, [])
    rc = ar.main(["--offline", "--check", "--parts", str(parts), "--inventory", str(inv),
                  "--out", str(out)])
    assert rc == 1 and not out.exists()
    assert "no LCSC number" in capsys.readouterr().err


def test_main_check_on_good_input_writes_no_snapshot(tmp_path, capsys):
    parts, inv, out = tmp_path / "p.csv", tmp_path / "i.csv", tmp_path / "out"
    write_csv(parts, fp.COLUMNS, [row()])
    write_csv(inv, fp.INV_COLUMNS, [])
    rc = ar.main(["--offline", "--check", "--parts", str(parts), "--inventory", str(inv),
                  "--out", str(out)])
    assert rc == 0 and not out.exists()
    assert "no snapshot written" in capsys.readouterr().out


def test_main_check_exits_1_on_malformed_inventory(tmp_path):
    parts, inv, out = tmp_path / "p.csv", tmp_path / "i.csv", tmp_path / "out"
    write_csv(parts, fp.COLUMNS, [row()])
    write_csv(inv, fp.INV_COLUMNS, [{"mpn": "A", "lcsc": "C2", "qty": "many"}])
    rc = ar.main(["--offline", "--check", "--parts", str(parts), "--inventory", str(inv),
                  "--out", str(out)])
    assert rc == 1 and not out.exists()
