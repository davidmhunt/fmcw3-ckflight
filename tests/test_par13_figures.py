"""par-13 step 5: the figures of the final parts deck (analysis/13_parts_final/figures.py).

Fast tests read the sheet files and the records only. The build test runs figures.py itself and
needs a Python with pcbnew, Ghostscript and kicad-cli (all in the fmcw3-tools image and on a host
with KiCad 10); it is skipped where one is missing.
"""
import importlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
ADIR = ROOT / "parts/reports/decisions"
sys.path[:0] = [str(ADIR), str(ROOT / "parts"), str(ROOT / "tools")]
sch_geom = importlib.import_module("sch_geom")
figures = importlib.import_module("figures")
tg = importlib.import_module("targets")


@pytest.fixture(scope="module")
def proj2():
    return sch_geom.Project(ROOT / "kicad/fmcw3.kicad_sch")


@pytest.fixture(scope="module")
def proj1():
    return sch_geom.Project(ROOT / "kicad-1rx/fmcw3_1rx.kicad_sch")


@pytest.fixture(scope="module")
def rec():
    spec = yaml.safe_load((ADIR / "figures.yaml").read_text())
    return figures.Records(spec, tg.load("default"))


# ------------------------------------------------------------------ transform
def test_place_rotation_and_mirror():
    at = (100.0, 50.0, 0)
    assert sch_geom.place(2.0, 1.0, at, None) == (102.0, 49.0)          # library y up, sheet y down
    assert sch_geom.place(2.0, 0.0, (100.0, 50.0, 90), None) == (100.0, 48.0)   # 90 deg counter-clockwise
    assert sch_geom.place(2.0, 0.0, (100.0, 50.0, 270), None) == (100.0, 52.0)
    assert sch_geom.place(2.0, 0.0, (100.0, 50.0, 180), None) == (98.0, 50.0)
    assert sch_geom.place(0.0, 1.0, at, "x") == (100.0, 51.0)           # mirror x flips top to bottom
    assert sch_geom.place(2.0, 0.0, at, "y") == (98.0, 50.0)            # mirror y flips left to right
    # mirror after rotation: rotate (2, 0) to (0, -2) on the sheet, then flip top to bottom
    assert sch_geom.place(2.0, 0.0, (100.0, 50.0, 90), "x") == (100.0, 52.0)


@pytest.mark.parametrize("which", ["proj2", "proj1"])
def test_pin_ends_land_on_connections(which, request):
    """With the transform right, pin ends of rotated and mirrored symbols land on wires or labels;
    the few misses are unconnected pins (U23 NC pins on today's sheet)."""
    hits, tot, miss = request.getfixturevalue(which).pin_check()
    assert tot > 1000
    assert hits / tot > 0.99, miss


def test_multi_unit_and_rotated_symbols(proj2):
    assert len({p.unit for p in proj2.boxes("U30")}) == 7
    assert len({p.unit for p in proj2.boxes("U45")}) == 4
    rotated = [p for p in proj2.placed() if p.at[2] in (90, 270) and not p.ref.startswith("#")]
    assert rotated, "expected rotated symbols on the sheets"
    for p in rotated[:50]:
        x0, y0, x1, y1 = p.box
        assert x1 > x0 and y1 > y0


def test_hierarchical_instances(proj2):
    """rx.kicad_sch is placed twice: P1 on the first instance, P2 on the second, same symbol."""
    i1, i2 = proj2.instance_of("P1"), proj2.instance_of("P2")
    assert i1.file == i2.file and i1.file.name == "rx.kicad_sch"
    assert i1.path != i2.path
    assert proj2.boxes("P1")[0].box == proj2.boxes("P2")[0].box
    with pytest.raises(KeyError):
        proj2.instance_of(["P1", "P2"])


# ------------------------------------------------------------------ records and specs
def test_every_register_figure_has_a_spec():
    spec = yaml.safe_load((ADIR / "figures.yaml").read_text())
    dec = yaml.safe_load((ADIR / "decisions.yaml").read_text())
    kinds = ("board_maps", "board_groups", "board_dnp", "previews", "schematics", "matrices", "charts")
    known = {n for k in kinds for n in (spec.get(k) or {})}
    names = [f for _, f in figures.figure_refs(dec)]
    assert names
    missing = [f for f in names if "/" not in f and f not in known]
    assert not missing, f"figures in decisions.yaml with no spec in figures.yaml: {missing}"
    for f in names:
        if "/" in f:
            assert f.startswith("parts/reports/decisions/data/"), f
    assert set(spec["charts"]) <= set(figures.CHARTS)


def test_tokens_read_the_records(rec):
    assert rec.resolve("{choice:fpga:B:1:1}") == "59"                     # choice_fpga.csv, JLC stock
    assert rec.resolve("{inv:YAT-3A+:qty}") == "10"                        # parts/inventory.csv
    assert rec.resolve("{target:board_quantity}") == "4"                    # REQ-09, 4 from 2026-12-14
    assert rec.resolve("{part:2rx:U14:chosen_mpn}") == "QPA9501TR13"
    assert rec.resolve("{fact:12_rail_loads:isat}") == "3.53"
    assert rec.resolve("{value:U14}") == "TQP5525"                         # schematic value, as drawn today
    assert rec.resolve("no token here") == "no token here"
    with pytest.raises(SystemExit):
        rec.resolve("{choice:fpga:Z:1}")
    with pytest.raises(SystemExit):
        rec.resolve("{nosuch:x}")


def test_every_matrix_and_title_token_resolves(rec):
    spec = yaml.safe_load((ADIR / "figures.yaml").read_text())
    for name, m in spec["matrices"].items():
        for c in m["cols"]:
            rec.resolve(c)
        for row_name, cells in m["rows"]:
            assert len(cells) == len(m["cols"]), (name, row_name)
            for k, t in cells:
                assert str(k) in figures.MATRIX_C or isinstance(k, bool), (name, k)
                assert "{" not in rec.resolve(t), (name, t)
    for name, m in spec["schematics"].items():
        assert "{" not in rec.resolve(m.get("title", "")), name


def test_tables_from_other_analyses(rec):
    dec = yaml.safe_load((ADIR / "decisions.yaml").read_text())
    for it in dec["items"]:
        for s in it.get("slides") or []:
            if s.get("type") != "table":
                continue
            d = s.get("data") or {}
            if d and not (ROOT / d["csv"]).is_file():
                pytest.skip(f"{d['csv']} not built (run tools/build_all.py)")
            head, rows = figures.table_rows(rec, dec, it, s)
            assert rows, s["title"]
            assert all(len(r) == len(head) for r in rows), s["title"]


# ------------------------------------------------------------------ the build
def _can_build():
    if not shutil.which("gs") or not shutil.which("kicad-cli"):
        return False
    try:
        figures.pcbnew_python()
    except SystemExit:
        return False
    return True


@pytest.mark.skipif(not _can_build(), reason="needs pcbnew, Ghostscript and kicad-cli (./run)")
def test_figures_build(tmp_path):
    r = subprocess.run([sys.executable, str(ADIR / "figures.py")], cwd=ADIR, capture_output=True, text=True,
                       env=dict(os.environ, FMCW_TARGETS="default"))
    assert r.returncode == 0, r.stderr[-2000:]
    m = json.loads((ADIR / "build/figures.json").read_text())
    dec = yaml.safe_load((ADIR / "decisions.yaml").read_text())
    for _, f in figures.figure_refs(dec):
        if "/" in f:
            assert (ROOT / f).is_file(), f
            assert f in m["external"]
        else:
            assert (ADIR / "build" / f"{f}.png").is_file(), f
            assert f in m["figures"]
    for v in m["variants_1rx"].values():
        assert (ADIR / "build" / v).is_file()
    for t in m["tables"]:
        assert (ADIR / "build" / t).is_file()
    # the schematic crops are found on the right sheet instance and PDF page
    assert m["figures"]["sch_P1"]["instance"] != m["figures"]["sch_U15"]["instance"]
    assert m["figures"]["sch_U30"]["units"] == 7
    assert m["figures"]["sch_U45"]["units"] == 4
    assert m["figures"]["board_rx2"]["board"] == "1rx"
