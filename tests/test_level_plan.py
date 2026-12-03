"""rf-01: the RF level plan.

Step 1 (this file so far): analysis/17_rf_chain/chain.yaml (2-RX, kicad/) and chain_1rx.yaml (1-RX,
kicad-1rx/) are the chain traced from the netlist. The netlist is exported headless with kicad-cli
(nothing is written under kicad/ or kicad-1rx/) and every claim of the chain files is checked against it:
  - every refdes exists, and the Value and MPN fields of the stage's primary part match;
  - every REFDES.PIN of a stage port is a pin of a part of that stage and is on the named net;
  - the stage's sheet is the hierarchical sheet of its primary part;
  - along each path, an output net of a stage is an input net of the next stage (the chain is connected);
  - the parts the brief names are all in the chain (1-RX: only the fitted receive path).
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "analysis" / "17_rf_chain"

pytestmark = pytest.mark.skipif(shutil.which("kicad-cli") is None, reason="kicad-cli not on PATH")

BOARDS = {
    "2rx": (DIR / "chain.yaml", ROOT / "kicad" / "fmcw3.kicad_sch"),
    "1rx": (DIR / "chain_1rx.yaml", ROOT / "kicad-1rx" / "fmcw3_1rx.kicad_sch"),
}

# The parts the brief names for step 1; U16, U13, U28 and P2 are receive chain 2, not fitted on 1-RX.
BRIEF = {"U10", "R9", "R11", "R12", "U12", "U3", "U14", "Z1", "U26", "U27", "U11", "U9", "U29", "U45", "U8"}
CHAIN2 = {"U16", "U13", "U28"}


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


def _netlist(sch, out):
    subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr",
                    "-o", str(out), str(sch)], check=True, capture_output=True)
    tree = _parse(out.read_text())
    comps, pins = {}, {}
    for sec in tree:
        if not isinstance(sec, list):
            continue
        if sec[0] == "components":
            for c in sec[1:]:
                d = {x[0]: x[1:] for x in c[1:] if isinstance(x, list)}
                fields = {f[1][1]: (f[2] if len(f) > 2 else "")
                          for f in d.get("fields", []) if isinstance(f, list) and f[0] == "field"}
                sheet = [x[1] for x in d.get("sheetpath", []) if isinstance(x, list) and x[0] == "names"]
                comps[d["ref"][0]] = {"value": d["value"][0], "mpn": fields.get("MPN"),
                                      "sheet": sheet[0] if sheet else None}
        if sec[0] == "nets":
            for n in sec[1:]:
                name = None
                for x in n[1:]:
                    if x[0] == "name":
                        name = x[1]
                    if x[0] == "node":
                        dd = {y[0]: y[1] for y in x[1:]}
                        pins[f"{dd['ref']}.{dd['pin']}"] = name
    return comps, pins


@pytest.fixture(scope="module", params=sorted(BOARDS))
def board(request, tmp_path_factory):
    chain_file, sch = BOARDS[request.param]
    comps, pins = _netlist(sch, tmp_path_factory.mktemp("net") / "n.net")
    return request.param, yaml.safe_load(chain_file.read_text()), comps, pins


def _refs(stage):
    refs = set(stage["refdes"])
    for grp in stage["ports"].values():
        refs |= {k.split(".")[0] for k in grp}
    return refs


def test_every_refdes_exists(board):
    _, chain, comps, _ = board
    missing = {r for s in chain["stages"].values() for r in _refs(s) if r not in comps}
    assert not missing, f"refdes not in the schematic export: {sorted(missing)}"


def test_value_and_mpn_match_the_primary_part(board):
    _, chain, comps, _ = board
    bad = []
    for sid, s in chain["stages"].items():
        c = comps[s["refdes"][0]]
        if str(s["value"]) != c["value"]:
            bad.append(f"{sid}: value {s['value']!r} != {c['value']!r}")
        if "mpn" in s and s["mpn"] != c["mpn"]:
            bad.append(f"{sid}: mpn {s['mpn']!r} != {c['mpn']!r}")
        if s["sheet"] != c["sheet"]:
            bad.append(f"{sid}: sheet {s['sheet']!r} != {c['sheet']!r}")
    assert not bad, "\n".join(bad)


def test_every_port_pin_is_on_its_net(board):
    _, chain, _, pins = board
    bad = []
    for sid, s in chain["stages"].items():
        for grp, mapping in s["ports"].items():
            for pin, net in mapping.items():
                if pin.split(".")[0] not in s["refdes"]:
                    bad.append(f"{sid}.{grp}: {pin} is not a part of the stage")
                if pins.get(pin) != net:
                    bad.append(f"{sid}.{grp}: {pin} is on {pins.get(pin)!r}, chain says {net!r}")
    assert not bad, "\n".join(bad)


def test_paths_are_connected(board):
    _, chain, _, _ = board
    st = chain["stages"]
    bad = []
    for pid, path in chain["paths"].items():
        for a, b in zip(path, path[1:]):
            outs = {n for g, m in st[a]["ports"].items() if g.startswith("out") for n in m.values()}
            ins = {n for n in st[b]["ports"].get("in", {}).values()}
            if not outs & ins:
                bad.append(f"{pid}: {a} -> {b}: no shared net ({sorted(outs)} vs {sorted(ins)})")
    assert not bad, "\n".join(bad)


def test_the_briefs_parts_are_in_the_chain(board):
    name, chain, _, _ = board
    present = {r for s in chain["stages"].values() for r in s["refdes"]}
    want = BRIEF | (CHAIN2 if name == "2rx" else set())
    assert want <= present, f"missing: {sorted(want - present)}"
    if name == "1rx":
        assert not (CHAIN2 & present), "receive chain 2 is not fitted on the 1-RX board"
    assert {"C300", "U15", "U1", "C11"} <= present


def test_board_specific_parts(board):
    name, chain, comps, _ = board
    st = chain["stages"]
    assert comps["U14"]["mpn"] == "QPA9501TR13"
    if name == "2rx":
        assert comps["U8"]["mpn"] == "AD9238BSTZ-65"          # par-16 applied
        assert comps["U45"]["value"] == "LT6232"
        assert comps["U26"]["mpn"] == comps["U27"]["mpn"] == comps["U28"]["mpn"] == "5400BL15B0050001E"
        assert set(chain["paths"]) == {"tx", "lo", "pll", "rx_p1", "rx_p2"}
    else:
        assert comps["U8"]["mpn"] == "AD9237BCPZ-40"
        assert comps["U45"]["mpn"] == "LT6231CS8#TRPBF"
        assert comps["U26"]["mpn"] == comps["U27"]["mpn"] == "HHM1907B1"
        assert set(chain["datasheet_only"]) == {"balun_lo", "p1_balun"}
        assert set(chain["paths"]) == {"tx", "lo", "pll", "rx"}
    # the baluns of the chain are the baluns of the board
    assert st["balun_lo"]["mpn"] == comps["U26"]["mpn"]
