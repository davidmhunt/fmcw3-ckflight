"""rx1-03 step 5: the netlist of kicad-1rx/ against the netlist of kicad/, row by row.

Exports both netlists headless (kicad-cli; nothing is written under kicad/ or kicad-1rx/) and checks
  - every difference (a part added, removed or changed in value, footprint, DNP mark or fields; a
    pin on another net; a named net gone) belongs to a row of parts/rx1_changes.csv: the part is a
    ref of an applied row, or the net is named by one;
  - every applied row's change is present (the part is added, removed, changed or marked not
    fitted; a net row has its net changed or a pin of its part on another net; a row that par-12
    already applied to kicad/ is in both netlists, identical, on the same nets);
  - nothing else changed: every other part is identical in both, and every other pin has the
    same neighbours on its net, leaving out the parts of rows.

What it does not see: a wire between a part of a row and a part with no row is accepted, because the
row part may legitimately gain it. The pin-level checks of the rows are in test_rx1_adc_sheet.py and
test_rx1_other_sheets.py.

A row is applied unless it is in NOT_APPLIED (an option the 1-RX schematic does not take).
"""
import csv
import re
import shutil
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
CHANGES = ROOT / "parts" / "rx1_changes.csv"
SCH_2RX = ROOT / "kicad" / "fmcw3.kicad_sch"
SCH_1RX = ROOT / "kicad-1rx" / "fmcw3_1rx.kicad_sch"

pytestmark = pytest.mark.skipif(shutil.which("kicad-cli") is None, reason="kicad-cli not on PATH")

# Option rows of rx1_changes.csv that the 1-RX schematic does not apply, and why:
# rx1-065  /ADC_VCMA merged into /ADC_VCMB: applies only when rx1-opamp != B, and U45 is the LT6231 (B);
# rx1-066  U30 stays XC7A100T-1FTG256C (rx1-fpga not decided in this directive);
# rx1-071, rx1-072  P1, U15 (rx1-sma undecided);
# rx1-076  U3 fields only, not applied by rx1-03;
# rx1-078 to rx1-083  LEDs D1-D3, D5-D7, fields only, not applied by rx1-03.
NOT_APPLIED = {"rx1-065", "rx1-066", "rx1-071", "rx1-072", "rx1-076",
               "rx1-078", "rx1-079", "rx1-080", "rx1-081", "rx1-082", "rx1-083"}

# Rows whose change par-12 (or par-04, for the fields of CON2 and J2) already applied to kicad/ ("exactly as
# par-12 applies it"): U21 with R306, R307, C309 and C95, L5-L7, U12, Y2, R19 to C308, the supervisors U50
# and U51. The 1-RX carries the same part on
# the same nets, so both netlists must agree on them (checked, so a stale entry fails).
SHARED_WITH_2RX = {"rx1-070", "rx1-073", "rx1-074", "rx1-075", "rx1-077", "rx1-090", "rx1-091", "rx1-098",
                   "rx1-103", "rx1-104", "rx1-105", "rx1-106", "rx1-107",
                   "rx1-084", "rx1-085"}          # CON2, J2: fields applied to both boards by par-04

FIELDS = ("MPN", "Manufacturer", "LCSC", "DigiKey PN", "manf#", "Assembly")


# ------------------------------------------------------------------------------------ the netlists

def _parse(text):
    toks = re.findall(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()]+', text)
    pos = 0

    def rd():
        nonlocal pos
        tk = toks[pos]
        pos += 1
        if tk == "(":
            lst = []
            while toks[pos] != ")":
                lst.append(rd())
            pos += 1
            return lst
        return tk.strip('"')
    return rd()


def export(sch):
    """{'parts': {ref: dict}, 'nets': {name: frozenset((ref, pin))}} from a headless export."""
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
        parts[d["ref"][0]] = dict(
            value=d.get("value", [""])[0],
            fp=d.get("footprint", [""])[0].split(":")[-1],
            dnp="dnp" in props,
            bom_off="exclude_from_bom" in props,
            fields={k: props[k] for k in FIELDS if k in props},
        )
    nets = {}
    for n in sub(sub(tree, "nets")[0], "net"):
        name = [x for x in n if isinstance(x, list) and x[0] == "name"][0][1]
        nets[name] = frozenset((x[1][1], x[2][1]) for x in n if isinstance(x, list) and x[0] == "node")
    return {"parts": parts, "nets": nets}


@pytest.fixture(scope="module")
def two():
    # kicad/ before par-16 (the AD9238 on the 2-RX): kicad-1rx/ is derived from that state, and
    # par-16's own rows are checked by test_par16_adc.py
    from pre_par16 import sch_2rx
    return export(sch_2rx()), export(SCH_1RX)


def rows():
    with CHANGES.open(newline="") as fh:
        return list(csv.DictReader(fh))


def applied_rows():
    return [r for r in rows() if r["id"] not in NOT_APPLIED]


def row_refs(r):
    """Part refs a row names (a net row may name a net instead)."""
    return {x for x in r["refs"].split(";") if re.fullmatch(r"[A-Z]+\d+", x)}


def row_nets(r):
    return {x for x in r["refs"].split(";") if x.startswith("/")}


def allowed_refs():
    out = set()
    for r in applied_rows():
        out |= row_refs(r)
    return out


# ------------------------------------------------------------------------------------ differences

def mates(side):
    """(ref, pin) -> the other nodes on its net."""
    out = {}
    for nodes in side["nets"].values():
        for node in nodes:
            out[node] = nodes - {node}
    return out


def part_diff(a, b):
    """{ref: what changed} for parts added, removed or changed."""
    out = {}
    for ref in sorted(set(a["parts"]) | set(b["parts"])):
        pa, pb = a["parts"].get(ref), b["parts"].get(ref)
        if pa is None:
            out[ref] = "added"
        elif pb is None:
            out[ref] = "removed"
        elif pa != pb:
            out[ref] = "changed: " + ", ".join(k for k in pa if pa[k] != pb[k])
    return out


def pin_diff(a, b):
    """{node: the neighbours it gained or lost} for every pin whose net differs between the two."""
    ma, mb = mates(a), mates(b)
    moved = defaultdict(set)
    for node in set(ma) | set(mb):
        da, db = ma.get(node, frozenset()), mb.get(node, frozenset())
        moved[node] |= set(da ^ db)
    return {n: o for n, o in moved.items() if o}


def lost_nets(a, b):
    """Nets of the 2-RX netlist with two or more pins that have no net of the same name in the 1-RX one."""
    return {n for n in a["nets"] if n not in b["nets"] and len(a["nets"][n]) > 1}


# ------------------------------------------------------------------------------------ tests

def test_every_part_difference_is_a_row(two):
    a, b = two
    stray = {ref: why for ref, why in part_diff(a, b).items() if ref not in allowed_refs()}
    assert not stray, f"parts that differ and are not in an applied row of rx1_changes.csv: {stray}"


def test_every_net_difference_is_a_row(two):
    """A pin whose net changed belongs to a part of a row, or only gained or lost neighbours that do."""
    a, b = two
    refs = allowed_refs()
    stray = []
    for node, others in pin_diff(a, b).items():
        if node[0] not in refs:
            bad = sorted(f"{o[0]}.{o[1]}" for o in others if o[0] not in refs)
            if bad:
                stray.append(f"{node[0]}.{node[1]} with {bad}")
    assert not stray, f"pins on another net with no row part on either end: {sorted(stray)}"
    # a named net that is gone is named by a row, or holds only parts of rows
    named = set().union(*(row_nets(r) for r in applied_rows()))
    for n in lost_nets(a, b):
        members = {ref for ref, _ in a["nets"][n]}
        assert n in named or members <= refs or not n.startswith("/"), f"net {n} lost, no row"


def test_not_applied_rows_changed_nothing(two):
    a, b = two
    diff = part_diff(a, b)
    applied = allowed_refs()
    seen = 0
    for r in rows():
        if r["id"] not in NOT_APPLIED:
            continue
        for ref in row_refs(r) - applied:
            seen += 1
            assert ref not in diff, (r["id"], ref, diff[ref])
    assert seen            # U30, P1, U15, U3 and the LEDs are named by not-applied rows only


def test_every_applied_row_is_present(two):
    a, b = two
    diff = part_diff(a, b)
    moved = {n[0] for n in pin_diff(a, b)}
    missing = []
    for r in applied_rows():
        kind, refs = r["kind"], row_refs(r)
        if r["id"] in SHARED_WITH_2RX:
            # already in kicad/ (par-12): in both netlists and identical
            ok = all(x in a["parts"] and x in b["parts"] and a["parts"][x] == b["parts"][x] for x in refs
                     if x != "R19")
            if r["id"] == "rx1-107":                    # R19 is gone from both, C308 is in both
                ok = ok and "R19" not in a["parts"] and "R19" not in b["parts"]
        elif kind == "dnp":
            ok = all(b["parts"].get(x, {}).get("dnp") and not a["parts"][x]["dnp"] for x in refs)
        elif kind in ("swap", "value", "fields"):
            ok = all(x in diff for x in refs)
        elif kind == "new":
            ok = all(x not in a["parts"] and x in b["parts"] for x in refs)
        elif kind == "net":
            ok = all(a["nets"].get(n) != b["nets"].get(n) for n in row_nets(r))
            ok = ok and all(x in diff or x in moved for x in refs)
        else:
            pytest.fail(f"{r['id']}: unknown kind {kind}")
        if not ok:
            missing.append(r["id"])
    assert not missing, f"rows whose change is not in the 1-RX netlist: {missing}"


def test_shared_rows_are_on_the_same_nets_in_both(two):
    a, b = two
    shared = set()
    for r in applied_rows():
        if r["id"] in SHARED_WITH_2RX:
            shared |= row_refs(r)
    ma, mb = mates(a), mates(b)
    pins = {n for n in ma if n[0] in shared}
    assert pins and pins == {n for n in mb if n[0] in shared}
    only = allowed_refs() - shared                      # parts the boards do not share: left out
    for n in pins:
        da = {m for m in ma[n] if m[0] not in only}
        db = {m for m in mb[n] if m[0] not in only}
        assert da == db, (n, sorted(da ^ db))


def test_no_other_part_changed(two):
    """Every part of kicad/ outside the rows is identical in kicad-1rx/ (value, footprint, fields,
    DNP) and on the same nets, leaving out the parts of rows."""
    a, b = two
    refs = allowed_refs()
    ma, mb = mates(a), mates(b)
    for ref in sorted(set(a["parts"]) - refs):
        assert ref in b["parts"], ref
        assert a["parts"][ref] == b["parts"][ref], (ref, a["parts"][ref], b["parts"][ref])
    assert not (set(b["parts"]) - set(a["parts"]) - refs)
    pins_a = {n for n in ma if n[0] not in refs}
    pins_b = {n for n in mb if n[0] not in refs}
    assert pins_a == pins_b
    for n in pins_a:
        da = {m for m in ma[n] if m[0] not in refs}
        db = {m for m in mb[n] if m[0] not in refs}
        assert da == db, (n, sorted(da ^ db))
