"""par-12 step 7: the schematic of kicad/ differs from the par-04 state only by the rows of
parts/par03_changes.csv. The netlist is exported headless with kicad-cli; the par-04 state is the
project as committed at 90484fc (par-12 step 4, schematics unchanged since par-04)."""
import csv
import io
import re
import shutil
import subprocess
import tarfile
from collections import defaultdict
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PAR04 = "90484fc"
V_FB = 1.185  # ti-tps7a49-datasheet p.6

pytestmark = pytest.mark.skipif(shutil.which("kicad-cli") is None, reason="kicad-cli not on PATH")


# --- a small s-expression reader -------------------------------------------------------------
def parse(text):
    tok = re.findall(r'"(?:[^"\\]|\\.)*"|\(|\)|[^\s()"]+', text)
    pos = 0

    def rd():
        nonlocal pos
        t = tok[pos]
        pos += 1
        if t == "(":
            out = []
            while tok[pos] != ")":
                out.append(rd())
            pos += 1
            return out
        if t.startswith('"'):
            return re.sub(r"\\(.)", r"\1", t[1:-1])
        return t

    return rd()


def sub(node, name):
    return [c for c in node if isinstance(c, list) and c and c[0] == name]


class Netlist:
    def __init__(self, path):
        root = parse(Path(path).read_text())
        self.comps = {}
        for c in sub(sub(root, "components")[0], "comp"):
            d = {k[0]: k[1] for k in c[1:] if isinstance(k, list) and len(k) == 2}
            fields = {}
            for fl in sub(c, "fields"):
                for f in sub(fl, "field"):
                    fields[f[1][1]] = f[2] if len(f) > 2 else ""
            self.comps[d["ref"]] = {"value": d.get("value"), "footprint": d.get("footprint"),
                                    "fields": fields}
        self.pin_net = {}
        self.net_nodes = defaultdict(set)
        for n in sub(sub(root, "nets")[0], "net"):
            name = sub(n, "name")[0][1]
            for nd in sub(n, "node"):
                d = {k[0]: k[1] for k in nd[1:]}
                self.pin_net[(d["ref"], d["pin"])] = name
                self.net_nodes[name].add((d["ref"], d["pin"]))

    def net(self, ref, pin):
        return self.pin_net.get((ref, str(pin)))

    def nodes(self, ref, pin):
        n = self.net(ref, pin)
        return set() if n is None else set(self.net_nodes[n])

    def unconnected(self, ref, pin):
        """No net: the pin has none, or sits alone on a KiCad 'unconnected-(...)' net."""
        n = self.net(ref, pin)
        return n is None or (n.startswith("unconnected-") and self.net_nodes[n] == {(ref, str(pin))})


def export(project_dir, out):
    r = subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr",
                        "-o", str(out), str(Path(project_dir) / "fmcw3.kicad_sch")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return Netlist(out)


@pytest.fixture(scope="module")
def new(tmp_path_factory):
    # kicad/ before par-16 step 6 (par-16 replaced U8, U39 and more; test_par16_adc.py covers that)
    from pre_par16 import kicad_dir
    return export(kicad_dir(), tmp_path_factory.mktemp("new") / "new.net")


@pytest.fixture(scope="module")
def old(tmp_path_factory):
    d = tmp_path_factory.mktemp("old")
    r = subprocess.run(["git", "-C", str(ROOT), "archive", PAR04, "kicad"], capture_output=True)
    if r.returncode != 0:
        pytest.skip(f"commit {PAR04} not available")
    with tarfile.open(fileobj=io.BytesIO(r.stdout)) as t:
        t.extractall(d, filter="data")
    return export(d / "kicad", d / "old.net")


@pytest.fixture(scope="module")
def rows():
    with open(ROOT / "parts" / "par03_changes.csv", newline="") as f:
        return list(csv.DictReader(f))


def refs_of(rows):
    return {r["refs"]: r for r in rows}


def unit(value):
    m = re.fullmatch(r"([\d.]+)\s*([kKMmuUnp]?)", value)
    return float(m.group(1)) * {"": 1, "k": 1e3, "K": 1e3, "M": 1e6}[m.group(2)]


# --- every difference is a row, every row is present ------------------------------------------
def replacement_ref(row):
    m = re.search(r"reference (C\d+)", row["to"])
    return m.group(1) if m else None


def par17_refs():
    with open(ROOT / "parts" / "par17_changes.csv", newline="") as f:
        return {r["refs"] for r in csv.DictReader(f)}


def test_every_difference_is_a_row_and_every_row_is_present(old, new, rows):
    by_ref = refs_of(rows)
    assert len(by_ref) == len(rows), "one row per ref"
    added = [r for r in rows if r["kind"] == "new"]
    expected_new = {r["refs"] for r in added} | {replacement_ref(r) for r in rows if replacement_ref(r)}
    expected_gone = {r["refs"] for r in rows if replacement_ref(r)}
    # components
    assert set(new.comps) - set(old.comps) == expected_new
    assert set(old.comps) - set(new.comps) == expected_gone
    changed = {r for r in set(old.comps) & set(new.comps) if old.comps[r] != new.comps[r]}
    # net-only rows (C95, U23) leave the component itself alone
    # par-17 (parts/par17_changes.csv) changed R306, R307, SW1, SW2 after par-12; its own test
    # (tests/test_par17_changes.py) pins those differences
    later = par17_refs()
    assert changed - later == {r["refs"] for r in rows if r["kind"] in ("swap", "value")} - expected_gone
    # every row's ref exists on the new side (or is replaced by its capacitor)
    for r in rows:
        assert r["refs"] in new.comps or replacement_ref(r) in new.comps, r["id"]
    # the MPN and LCSC fields of every row are the ones the row names
    for r in rows:
        if r["kind"] == "net":
            continue  # net-only rows keep the part and its par-04 fields
        ref = replacement_ref(r) or r["refs"]
        if ref in later:
            continue  # re-chosen by par-17
        f = new.comps[ref]["fields"]
        for key in ("MPN", "LCSC"):
            if key in f:
                assert f[key] in r["to"], (r["id"], key)
        if r["kind"] in ("new", "swap"):
            assert "MPN" in f and "LCSC" in f and "Manufacturer" in f, r["id"]
    # pins: a pin whose net differs belongs to a row ref, a replacement, or the two parts whose
    # signal net the U12 swap renamed (R11 pad 1, C300 pad 1)
    allowed = {r["refs"] for r in rows} | expected_new | {"R11", "C300"}
    pins = set(old.pin_net) | set(new.pin_net)
    diff = {k for k in pins if old.pin_net.get(k) != new.pin_net.get(k)}
    assert {k[0] for k in diff} <= allowed, sorted(k for k in diff if k[0] not in allowed)
    # nothing else in the part lists moved: every other component is identical
    assert all(old.comps[r] == new.comps[r] for r in set(old.comps) & set(new.comps)
               if r not in allowed | later)


def test_other_connections_are_unchanged(old, new, rows):
    """Compare connectivity independent of net names: node sets of every net not touched by a row."""
    touched = {r["refs"] for r in rows} | {replacement_ref(r) for r in rows if replacement_ref(r)}
    touched |= {"R11", "C300"}

    def groups(n):
        return {frozenset(x for x in nodes if x[0] not in touched)
                for nodes in n.net_nodes.values()} - {frozenset()}

    o, w = groups(old), groups(new)
    # a net that lost or gained only touched parts keeps its remaining nodes; singletons may vanish
    o = {g for g in o if len(g) > 1}
    w = {g for g in w if len(g) > 1}
    assert o == w


# --- R19 becomes a capacitor on the same two nets -----------------------------------------------
def test_r19_replacement_is_a_capacitor_on_the_same_nets(old, new, rows):
    row = refs_of(rows)["R19"]
    cap = replacement_ref(row)
    assert cap == "C308" and "R19" not in new.comps
    assert new.comps[cap]["value"] == "10n"
    assert new.comps[cap]["footprint"] == old.comps["R19"]["footprint"] == "Footprints:SMD_0402"
    assert {new.net(cap, 1), new.net(cap, 2)} == {"Net-(Y2-OUT)", "Net-(U6-FIN)"}
    assert (old.net("R19", 1), old.net("R19", 2)) == (new.net(cap, 1), new.net(cap, 2))
    assert new.comps[cap]["fields"]["LCSC"] == "C15195"
    assert new.comps[cap]["fields"]["MPN"] == "CL05B103KB5NNNC"
    # Y2: the footprint and every pad's net are unchanged
    assert new.comps["Y2"]["footprint"] == old.comps["Y2"]["footprint"]
    assert {k: v for k, v in new.pin_net.items() if k[0] == "Y2"} == \
           {k: v for k, v in old.pin_net.items() if k[0] == "Y2"}
    assert new.comps["Y2"]["fields"]["MPN"] == "X1G0054210307"


# --- footprints ----------------------------------------------------------------------------------
def pads(path):
    fp = parse(Path(path).read_text())
    out = {}
    for p in sub(fp, "pad"):
        at = sub(p, "at")[0]
        size = sub(p, "size")[0]
        out[p[1]] = (float(at[1]), float(at[2]), float(size[1]), float(size[2]))
    return fp, out


def test_aps0650_pads_match_the_datasheet():
    # coilank-aps1040m330a-datasheet p.1, APS0650 row: F 8.4, G 3.5, H 3.6 mm
    F, G, H = 8.4, 3.5, 3.6
    _, p = pads(ROOT / "kicad" / "fmcw3.pretty" / "APS0650.kicad_mod")
    assert set(p) == {"1", "2"}
    ph = (F - H) / 2  # pad length along Y
    assert p["1"] == (0, pytest.approx(-(H + ph) / 2), pytest.approx(G), pytest.approx(ph))
    assert p["2"] == (0, pytest.approx((H + ph) / 2), pytest.approx(G), pytest.approx(ph))
    assert p["1"][1] < 0 < p["2"][1]  # pad 1 at -Y, as SRR6040A
    # the shared file is the same in both boards
    a = (ROOT / "kicad" / "fmcw3.pretty" / "APS0650.kicad_mod").read_bytes()
    assert a == (ROOT / "kicad-1rx" / "fmcw3.pretty" / "APS0650.kicad_mod").read_bytes()


def board_at(ref):
    # (x, y, rotation) of a footprint on kicad/fmcw3.kicad_pcb, read headless
    text = (ROOT / "kicad" / "fmcw3.kicad_pcb").read_text()
    m = re.search(r'\(at ([-\d.]+) ([-\d.]+)(?: ([-\d.]+))?\)\s*\(property "Reference" "%s"' % ref, text)
    assert m, ref
    return float(m.group(1)), float(m.group(2)), float(m.group(3) or 0)


def test_mc1630_pads_match_the_drawing():
    # minicircuits-mc1630-case sheet 1: L 2.70 overall, pads Q 0.30 x P 0.80 at H 0.65,
    # centre pad M 1.25 x N 0.65, body 2.00 x 2.00, courtyard 0.25. The footprint is the drawing
    # rotated 90 degrees: rows along X, pin 2 (RF-IN) at +X, pin 5 (RF-OUT) at -X, like the PAT1220.
    path = ROOT / "kicad" / "fmcw3.pretty" / "MC1630.kicad_mod"
    fp, p = pads(path)
    assert set(p) == {str(i) for i in range(1, 8)}
    for n in "123456":
        assert p[n][2:] == (0.8, 0.3)
    ys = {"1": 0.65, "2": 0.0, "3": -0.65, "4": -0.65, "5": 0.0, "6": 0.65}
    for n, y in ys.items():
        assert p[n][1] == pytest.approx(y)
    assert {p[n][0] for n in "123"} == {0.95} and {p[n][0] for n in "456"} == {-0.95}
    assert max(abs(p[n][0]) + p[n][2] / 2 for n in "123456") * 2 == pytest.approx(2.70)
    assert p["7"][:2] == (0, 0) and p["7"][2:] == (0.65, 1.25)
    # pin 1 chamfer on the centre pad, on the pin 1 corner (+X, +Y); body 2.00 x 2.00;
    # courtyard 0.25 around body and pads
    pad7 = [x for x in sub(fp, "pad") if x[1] == "7"][0]
    assert sub(pad7, "chamfer")[0][1] == "bottom_right"
    assert p["1"][0] > 0 and p["1"][1] > 0
    fab = [r for r in sub(fp, "fp_rect") if sub(r, "layer")[0][1] == "F.Fab"][0]
    s, e = sub(fab, "start")[0], sub(fab, "end")[0]
    assert (float(e[1]) - float(s[1]), float(e[2]) - float(s[2])) == (2.0, 2.0)
    crt = [r for r in sub(fp, "fp_rect") if sub(r, "layer")[0][1] == "F.CrtYd"][0]
    s, e = sub(crt, "start")[0], sub(crt, "end")[0]
    hx = max(1.0, max(abs(v[0]) + v[2] / 2 for v in p.values())) + 0.25
    hy = max(1.0, max(abs(v[1]) + v[3] / 2 for v in p.values())) + 0.25
    assert (float(s[1]), float(s[2]), float(e[1]), float(e[2])) == pytest.approx((-hx, -hy, hx, hy))
    assert path.read_bytes() == (ROOT / "kicad-1rx" / "fmcw3.pretty" / "MC1630.kicad_mod").read_bytes()


def test_mc1630_rf_pads_face_r11_and_c300_at_the_board_rotation():
    import math

    _, p = pads(ROOT / "kicad" / "fmcw3.pretty" / "MC1630.kicad_mod")
    assert p["2"][0] > 0 > p["5"][0]
    ux, uy, rot = board_at("U12")
    c, s_ = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    gx = {n: ux + p[n][0] * c - p[n][1] * s_ for n in ("2", "5")}
    r11, c300 = board_at("R11")[0], board_at("C300")[0]
    assert abs(gx["2"] - r11) < abs(gx["5"] - r11)  # RF-IN nearer R11
    assert abs(gx["5"] - c300) < abs(gx["2"] - c300)  # RF-OUT nearer C300


# --- U21 -----------------------------------------------------------------------------------------
def test_u21_pins_nets_and_divider(new):
    c = new.comps["U21"]
    assert c["footprint"] == "Package_SO:HVSSOP-8-1EP_3x3mm_P0.65mm_EP1.57x1.89mm_ThermalVias"
    n = lambda p: new.net("U21", p)  # noqa: E731
    assert n(1) == "/10V"                                    # OUT
    assert n(5) == n(8) == "/power/12V"                      # EN, IN
    assert n(3) == n(4) == n(9) == "GND"                     # NC, GND, PowerPAD
    assert new.unconnected("U21", 7)                         # DNC, no-connect flag
    fb, nrss = n(2), n(6)
    assert fb not in (None, "/10V", "GND") and nrss not in (None, "GND", fb)
    # C95 is CNR/SS: pad 1 on pin 6, pad 2 on GND
    assert new.net("C95", 1) == nrss and new.net("C95", 2) == "GND"
    # divider R1 OUT to FB, R2 FB to GND; CFF 10 nF OUT to FB
    assert {new.net("R306", 1), new.net("R306", 2)} == {fb, "/10V"}
    assert {new.net("R307", 1), new.net("R307", 2)} == {fb, "GND"}
    assert {new.net("C309", 1), new.net("C309", 2)} == {fb, "/10V"}
    assert new.comps["C309"]["value"] == "10n"
    r1, r2 = unit(new.comps["R306"]["value"]), unit(new.comps["R307"]["value"])
    vout = V_FB * (1 + r1 / r2)
    assert abs(vout - 10.0) <= 0.01 * 10.0, vout
    assert r2 <= 237e3                       # p.5
    assert vout / (r1 + r2) >= 5e-6          # p.14, divider current


# --- U12 -----------------------------------------------------------------------------------------
def test_u12_rf_pins_on_the_old_signal_nets_and_the_rest_on_gnd(old, new):
    assert new.comps["U12"]["footprint"] == "fmcw3:MC1630"
    for pin, other, old_pin in ((2, ("R11", "1"), 2), (5, ("C300", "1"), 1)):
        on_new = new.nodes("U12", pin)
        on_old = old.nodes(*other)
        assert other in on_new
        # the old signal net, with the old U12 pad swapped for the new one
        assert {x for x in on_old if x[0] != "U12"} == {x for x in on_new if x[0] != "U12"}
        assert ("U12", str(old_pin)) in on_old
    for pin in (1, 3, 4, 6, 7):
        assert new.net("U12", pin) == "GND", pin
    # the two signal nets are not GND and not each other
    assert len({new.net("U12", 2), new.net("U12", 5), "GND"}) == 3


# --- the supervisors -----------------------------------------------------------------------------
def test_f1c_supervisor_on_1v0_and_the_u23_en_node(old, new):
    s = "U50"
    assert new.comps[s]["footprint"] == "Package_TO_SOT_SMD:SOT-23-6"
    assert new.net(s, 5) == "/1V0"        # SENSE
    assert new.net(s, 6) == "/3V8"        # VDD
    assert new.net(s, 2) == "GND"
    assert new.unconnected(s, 3) and new.unconnected(s, 4)   # MR, CT
    en = new.net("U23", 6)
    assert en == new.net(s, 1)            # RESET on the U23 EN node
    assert en != "/3V8" and old.net("U23", 6) == "/3V8"
    assert {new.net("R308", 1), new.net("R308", 2)} == {"/3V8", en}
    assert new.comps["R308"]["value"] == "10k"
    assert new.nodes("U23", 6) == {("U23", "6"), (s, "1"), ("R308", "2")} \
        or {("U23", "6"), (s, "1"), ("R308", "2")} <= new.nodes("U23", 6)
    # U23 IN stays on /3V8
    assert new.net("U23", 7) == new.net("U23", 8) == "/3V8"


def test_f1d_supervisor_on_1v8_and_the_u25_en_node(new):
    s = "U51"
    assert new.comps[s]["footprint"] == "Package_TO_SOT_SMD:SOT-23-6"
    assert new.net(s, 5) == "/1V8"        # SENSE
    assert new.net(s, 6) == "/3V8"        # VDD
    assert new.net(s, 2) == "GND"
    assert new.unconnected(s, 3) and new.unconnected(s, 4)
    en = new.net("U25", 5)
    assert en == new.net(s, 1) == new.net("U23", 5)   # RESET on the U25 EN node with the U23 PG
    assert en not in ("/3V8", "GND", None)
