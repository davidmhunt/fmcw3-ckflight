"""No UUID is shared between two sheet files of kicad-1rx/ (rx1-03 review fix).

Upstream used one rx file for two sheet instances; kicad-1rx/rx2.kicad_sch was split off from
rx.kicad_sch and first kept every UUID. KiCad expects each UUID once per schematic, and Annotate's
duplicate repair could renumber either copy.
"""
import collections
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHEETS = sorted((ROOT / "kicad-1rx").glob("*.kicad_sch"))
UUID = re.compile(r'\(uuid "([0-9a-fA-F-]{36})"\)')


def _uuids(path):
    return UUID.findall(path.read_text())


def test_sheets_found():
    assert len(SHEETS) == 12


def test_rx_and_rx2_share_no_uuid():
    rx = set(_uuids(ROOT / "kicad-1rx" / "rx.kicad_sch"))
    rx2 = set(_uuids(ROOT / "kicad-1rx" / "rx2.kicad_sch"))
    assert rx and rx2
    assert not rx & rx2, sorted(rx & rx2)[:5]


def test_no_uuid_in_two_sheet_files():
    where = collections.defaultdict(set)
    for p in SHEETS:
        for u in _uuids(p):
            where[u].add(p.name)
    shared = {u: sorted(f) for u, f in where.items() if len(f) > 1}
    assert not shared, f"{len(shared)} shared, e.g. {list(shared.items())[:3]}"


def test_rx2_uuids_unique_within_file():
    ids = _uuids(ROOT / "kicad-1rx" / "rx2.kicad_sch")
    assert len(ids) == len(set(ids))
