"""brd-04 step 1: `analysis/_shared/rf_nets.yaml` against the netlist it is selected from."""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from analysis._shared import netlist as NL  # noqa: E402
from analysis.rf_chain import rf_nets  # noqa: E402

DOC = yaml.safe_load((ROOT / "analysis" / "_shared" / "rf_nets.yaml").read_text())
MANIFEST = {e["id"] for e in yaml.safe_load((ROOT / "datasheets" / "manifest.yaml").read_text())["entries"]}


def test_file_is_current_with_the_selection():
    assert rf_nets.OUT.read_text() == rf_nets.render(rf_nets.build())


def test_every_selected_net_is_listed_once_and_exists():
    nl = NL.read()
    sel = set(rf_nets.select(nl))
    assert sel == set(DOC["nets"]) and DOC["count"] == len(sel)
    for net, rec in DOC["nets"].items():
        assert sorted(rec["parts"]) == sorted(f"{r}.{p}" for r, p in nl.nets[net])


def test_chains_cover_the_six_chains_and_order_nets():
    assert set(DOC["chains"]) == {"TX", "PLL", "LO", "RX1", "RX2", "IF"}
    for c, ch in DOC["chains"].items():
        assert all(DOC["nets"][n]["chain"] == c for n in ch["nets_in_order"])


def test_ports_cite_a_manifest_entry_or_the_board_and_a_page():
    for ref, part in DOC["parts"].items():
        for pt in part["ports"]:
            assert pt["doc"] == "board" or pt["doc"] in MANIFEST, (ref, pt["doc"])
            assert pt["page"] or pt["doc"] == "board"
            assert pt["mode"] in ("single-ended", "balanced")


def test_vendor_files_exist_and_johanson_file_is_the_fitted_part():
    for ref, part in DOC["parts"].items():
        if part["vendor_file"]:
            assert (ROOT / part["vendor_file"]).is_file(), (ref, part["vendor_file"])
    nl = NL.read()
    assert {nl.comps[r]["mpn"] for r in ("U26", "U27", "U28")} == {"5400BL15B0050001E"}
    assert "5400BL15B050" in (ROOT / "datasheets/files/johanson/5400bl15b050.s3p").read_text().splitlines()[0]
    assert nl.comps["U14"]["mpn"].startswith("QPA9501") and nl.comps["U14"]["value"] == "TQP5525"
