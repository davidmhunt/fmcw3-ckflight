"""par-17 step 6: the netlist change of each board is exactly the rows of parts/par17_changes.csv.

Before = the schematics at the commit before par-17 step 5 (git archive, read only), after = the
working tree; both exported headless with kicad-cli. Asserts per board that
  - the parts that differ are exactly R306, R307, SW1, SW2;
  - R306 and R307 differ in value and in the part fields, to the values of the csv rows; their
    footprint is unchanged; SW1 and SW2 differ in the footprint only, to the csv row's footprint;
  - no net changes (same nets, same pins on each);
and that R306/R307 give 10.07 V within 1 % of 10 V at VFB 1.185 V, with the divider current at
least 5 uA and R2 at most 237 k (ti-tps7a49-datasheet p.5, p.6, p.14).
"""
import csv
import io
import re
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

import pytest

from test_rx1_netlist import _parse

ROOT = Path(__file__).resolve().parent.parent
CHANGES = ROOT / "parts" / "par17_changes.csv"
BEFORE_COMMIT = "8496947"        # par-17 step 3, the last commit before step 5 touched kicad/ and kicad-1rx/
BOARDS = {"2-RX": ("kicad", "fmcw3.kicad_sch"), "1-RX": ("kicad-1rx", "fmcw3_1rx.kicad_sch")}
FIELDS = ("MPN", "Manufacturer", "LCSC", "DigiKey PN")

pytestmark = pytest.mark.skipif(shutil.which("kicad-cli") is None, reason="kicad-cli not on PATH")


def export(sch):
    tmp = Path(tempfile.mkdtemp())
    try:
        out = tmp / "n.net"
        subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr",
                        "-o", str(out), str(sch)], check=True, capture_output=True)
        tree = _parse(out.read_text())
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    sub = lambda n, k: [x for x in n if isinstance(x, list) and x and x[0] == k]
    parts = {}
    for c in sub(sub(tree, "components")[0], "comp"):
        d = {x[0]: x[1:] for x in c if isinstance(x, list)}
        props = {}
        for p in sub(c, "property"):
            kv = {x[0]: x[1:] for x in p if isinstance(x, list)}
            props[kv["name"][0]] = kv["value"][0] if "value" in kv else "yes"
        parts[d["ref"][0]] = dict(value=d.get("value", [""])[0],
                                  footprint=d.get("footprint", [""])[0],
                                  props=props)
    nets = {}
    for n in sub(sub(tree, "nets")[0], "net"):
        name = [x for x in n if isinstance(x, list) and x[0] == "name"][0][1]
        nets[name] = frozenset((x[1][1], x[2][1]) for x in n if isinstance(x, list) and x[0] == "node")
    return {"parts": parts, "nets": nets}


@pytest.fixture(scope="module")
def netlists():
    tmp = Path(tempfile.mkdtemp())
    try:
        raw = subprocess.run(["git", "-C", str(ROOT), "archive", BEFORE_COMMIT, "kicad", "kicad-1rx"],
                             check=True, capture_output=True).stdout
        with tarfile.open(fileobj=io.BytesIO(raw)) as tf:
            tf.extractall(tmp, filter="data")
        # after = kicad-1rx/ as it is; kicad/ as it was before par-16 step 6 (par-16 changed more of
        # the 2-RX schematic, covered by test_par16_adc.py)
        from pre_par16 import sch_2rx
        after = {"2-RX": sch_2rx(), "1-RX": ROOT / "kicad-1rx" / "fmcw3_1rx.kicad_sch"}
        return {b: (export(tmp / d / s), export(after[b])) for b, (d, s) in BOARDS.items()}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def rows(board):
    with CHANGES.open(newline="") as fh:
        return [r for r in csv.DictReader(fh) if r["to"].startswith(board + ":")]


def parse_to(text):
    """From a row's `to` cell: footprint (if named) and the fields named."""
    out = {}
    m = re.search(r"value (\S+?),", text)
    if m:
        out["value"] = m.group(1)
    m = re.search(r"footprint (\S+?)[ ,;]", text + " ")
    if m and "unchanged" not in text.split(m.group(0))[1][:12]:
        out["footprint"] = m.group(1)
    m = re.search(r"MPN (\S+),", text)
    if m:
        out["MPN"] = m.group(1)
    m = re.search(r"Manufacturer (.+?), LCSC", text)
    if m:
        out["Manufacturer"] = m.group(1)
    m = re.search(r"LCSC (C\d+)", text)
    if m:
        out["LCSC"] = m.group(1)
    return out


@pytest.mark.parametrize("board", list(BOARDS))
def test_netlist_difference_is_the_csv_rows(netlists, board):
    before, after = netlists[board]
    rs = rows(board)
    assert len(rs) == 4, "two resistors and two switches per board"
    refs = {r["refs"] for r in rs}
    assert refs == {"R306", "R307", "SW1", "SW2"}

    assert set(before["parts"]) == set(after["parts"]), "no part added or removed"
    changed = {r for r in before["parts"] if before["parts"][r] != after["parts"][r]}
    assert changed == refs

    for r in rs:
        ref, to = r["refs"], parse_to(r["to"])
        b, a = before["parts"][ref], after["parts"][ref]
        if r["kind"] == "value":
            assert a["value"] == to["value"] and b["value"] != a["value"]
            assert a["footprint"] == b["footprint"], "resistor footprint unchanged"
            for k in ("MPN", "Manufacturer", "LCSC"):
                assert a["props"].get(k) == to[k], (ref, k)
            assert a["props"].get("DigiKey PN", "") in ("", "none") or "DigiKey PN none" not in r["to"]
        else:
            assert to["footprint"] == "Button_Switch_SMD:SW_SPST_B3U-1000P"
            assert a["footprint"] == to["footprint"] and b["footprint"].endswith("EVP-AWBA2A")
            assert a["value"] == b["value"]
            assert a["props"] == b["props"], "switch fields unchanged"
    # R306 and R307 differ only in value and the part fields
    for ref in ("R306", "R307"):
        pb, pa = before["parts"][ref]["props"], after["parts"][ref]["props"]
        diff = {k for k in set(pb) | set(pa) if pb.get(k) != pa.get(k)}
        assert diff <= {"Value", "MPN", "LCSC", "Manufacturer", "DigiKey PN", "manf#"}, diff

    assert before["nets"] == after["nets"], "no net changes"


def to_ohm(s):
    m = re.fullmatch(r"([\d.]+)([kM]?)", s)
    return float(m.group(1)) * {"": 1, "k": 1e3, "M": 1e6}[m.group(2)]


@pytest.mark.parametrize("board", list(BOARDS))
def test_u21_divider_gives_10v(netlists, board):
    _, after = netlists[board]
    r1, r2 = (to_ohm(after["parts"][r]["value"]) for r in ("R306", "R307"))
    assert (r1, r2) == (150e3, 20e3)
    vfb = 1.185
    vout = vfb * (1 + r1 / r2)
    assert vout == pytest.approx(10.07, abs=0.005)
    assert abs(vout - 10.0) / 10.0 < 0.01
    assert r2 <= 237e3                       # ti-tps7a49-datasheet p.5
    assert vout / (r1 + r2) >= 5e-6          # p.14; about 59 uA
    assert vout / (r1 + r2) == pytest.approx(59e-6, rel=0.01)
