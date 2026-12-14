"""par-20 step 3: kicad/ is the 2-RX schematic before par-16 (LTC2292 at U8) with par-17 kept.

  - the netlist of kicad/ today equals the netlist of the tree at 4e30259^ (the commit before
    par-16 step 6 wrote kicad/): every ref, value, footprint, field and net;
  - the par-17 rows of parts/par17_changes.csv for the 2-RX still hold on kicad/;
  - no ref that parts/adc2rx_changes.csv added is placed; U8 is the LTC2292 and U39 the LP5907.
"""
import csv
import io
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

import pytest

from test_par17_changes import export, parse_to

ROOT = Path(__file__).resolve().parent.parent
BEFORE_PAR16 = "4e30259^"
PAR17 = ROOT / "parts" / "legacy" / "par17_changes.csv"
PAR16 = ROOT / "parts" / "legacy" / "adc2rx_changes.csv"

pytestmark = pytest.mark.skipif(shutil.which("kicad-cli") is None, reason="kicad-cli not on PATH")


@pytest.fixture(scope="module")
def nets():
    tmp = Path(tempfile.mkdtemp())
    try:
        raw = subprocess.run(["git", "-C", str(ROOT), "archive", BEFORE_PAR16, "kicad"],
                             check=True, capture_output=True).stdout
        with tarfile.open(fileobj=io.BytesIO(raw)) as tf:
            tf.extractall(tmp, filter="data")
        before = export(tmp / "kicad" / "fmcw3.kicad_sch")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return before, export(ROOT / "kicad" / "fmcw3.kicad_sch")


def test_netlist_equals_the_tree_before_par16(nets):
    before, now = nets
    assert set(before["parts"]) == set(now["parts"])
    diff = {r for r in before["parts"] if before["parts"][r] != now["parts"][r]}
    assert not diff, f"parts differ (ref, value, footprint, fields): {sorted(diff)}"
    assert before["nets"] == now["nets"], "every net with the same pins"


def test_par17_rows_still_hold(nets):
    _, now = nets
    with PAR17.open(newline="") as fh:
        rows = [r for r in csv.DictReader(fh) if r["to"].startswith("2-RX:")]
    assert {r["refs"] for r in rows} == {"R306", "R307", "SW1", "SW2"}
    for r in rows:
        to, part = parse_to(r["to"]), now["parts"][r["refs"]]
        if r["kind"] == "value":
            assert part["value"] == to["value"]
            for k in ("MPN", "Manufacturer", "LCSC"):
                assert part["props"].get(k) == to[k], (r["refs"], k)
        else:
            assert part["footprint"] == to["footprint"]


def test_no_par16_ref_is_placed(nets):
    _, now = nets
    with PAR16.open(newline="") as fh:
        added = {r["refs"] for r in csv.DictReader(fh) if r["kind"] == "new"}
    assert {"R309", "R315", "D8", "RN1", "C313"} <= added
    assert not added & set(now["parts"]), sorted(added & set(now["parts"]))


def test_ltc2292_and_lp5907_are_back(nets):
    _, now = nets
    u8, u39 = now["parts"]["U8"], now["parts"]["U39"]
    assert u8["props"]["MPN"] == "LTC2292IUP#PBF"
    assert u8["props"]["LCSC"] == "C679870"
    # the sheet carries no DigiKey PN field for U8 (par-04 wrote MPN, Manufacturer, LCSC only)
    assert u8["props"]["Manufacturer"] == "Analog Devices"
    assert u39["props"]["MPN"] == "LP5907MFX-3.0/NOPB"
    for r in ("R20", "R21", "R91", "R92", "R93"):
        assert r in now["parts"], r
