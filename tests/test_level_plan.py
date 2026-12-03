"""rf-01: the RF level plan.

Step 2 (second half of this file): analysis/17_rf_chain/stages.csv, written by build_stages.py, has a row
for every stage of both chain files with gain or loss, NF, output P1dB and maximum input at 5.8 GHz, each
with a source cell (par-02 manifest id, PDF page, condition). The tests check the file is current, covers
every stage, that every number has a source naming a manifest entry that exists, and the hand-worked and
S-parameter numbers against the vendor files.

Step 1: analysis/17_rf_chain/chain.yaml (2-RX, kicad/) and chain_1rx.yaml (1-RX,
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
    if shutil.which("kicad-cli") is None:
        pytest.skip("kicad-cli not on PATH")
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


# ---- step 2: stages.csv ---------------------------------------------------------------------------------------
import csv  # noqa: E402
import importlib.util  # noqa: E402
import re  # noqa: E402
import math  # noqa: E402

STAGES = DIR / "stages.csv"
MANIFEST = ROOT / "datasheets" / "manifest.yaml"
# rows that are not a stage id of the chain files: the coupled port of Z1 and the mixer LO port
EXTRA_ROWS = {"coupler_cpl", "mixer_lo"}
VALUE_SRC = [("gain_db", "gain_src"), ("nf_db", "nf_src"), ("op1db_dbm", "op1db_src"), ("max_in_dbm", "max_in_src"),
             ("min_in_dbm", "min_in_src"), ("out_level_dbm", "out_level_src")]


def _gen():
    spec = importlib.util.spec_from_file_location("build_stages", DIR / "build_stages.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _vendor_files_present():
    return all((ROOT / "datasheets" / "files" / p).exists()
               for p in ("ti/slam237.zip", "qorvo/qpa9501.s2p", "johanson/5400bl15b050.s3p"))


needs_files = pytest.mark.skipif(not _vendor_files_present(),
                                 reason="vendor S-parameter files missing (run ./run tools/fetch_sources.py)")


@pytest.fixture(scope="module")
def rows():
    return list(csv.DictReader(STAGES.open()))


@pytest.fixture(scope="module")
def manifest_ids():
    return {e["id"] for e in yaml.safe_load(MANIFEST.read_text())["entries"]}


def test_stages_csv_columns(rows):
    mod = _gen()
    assert list(rows[0]) == mod.COLUMNS


@needs_files
def test_stages_csv_is_what_build_stages_writes(rows):
    mod = _gen()
    want = mod.build()
    assert len(want) == len(rows)
    for w, got in zip(want, rows):
        for col in mod.COLUMNS:
            assert str(w[col]) == got[col], f"{w['stage_id']} {w['boards']}: column {col}"


def test_every_stage_of_each_chain_file_has_a_row(rows):
    for board, (chain_file, _) in BOARDS.items():
        ids = set(yaml.safe_load(chain_file.read_text())["stages"])
        have = {r["stage_id"] for r in rows if board in r["boards"].split(",")}
        assert ids <= have, f"{board}: stages without a row: {sorted(ids - have)}"
        extra = {r["stage_id"] for r in rows if board in r["boards"].split(",")} - ids
        assert extra <= EXTRA_ROWS, f"{board}: rows that are not a stage: {sorted(extra - EXTRA_ROWS)}"


def test_rows_are_unique_per_board(rows):
    seen = set()
    for r in rows:
        for b in r["boards"].split(","):
            assert (r["stage_id"], b) not in seen, f"duplicate row {r['stage_id']} on {b}"
            seen.add((r["stage_id"], b))


def test_the_row_parts_are_the_chain_parts(rows):
    for board, (chain_file, _) in BOARDS.items():
        st = yaml.safe_load(chain_file.read_text())["stages"]
        for r in rows:
            if board in r["boards"].split(",") and r["stage_id"] in st:
                refs = st[r["stage_id"]]["refdes"]
                mine = r["refdes"].split(",")
                assert mine[0] == refs[0] and set(mine) <= set(refs), f"{board} {r['stage_id']}: {r['refdes']} vs {refs}"


def test_every_number_has_a_source_that_names_a_manifest_entry(rows, manifest_ids):
    bad = []
    for r in rows:
        for val, src in VALUE_SRC:
            if r[val] != "":
                float(r[val])
                s = r[src]
                derived = s.startswith(("computed:", "assumed:", "derived:"))
                cites_page = any(i in s for i in manifest_ids) and re.search(r"\bp\d+\b", s)
                cites_file = any(i in s and i.endswith("sparams") for i in manifest_ids)
                if not (derived or cites_page or cites_file):
                    bad.append(f"{r['stage_id']} {r['boards']}: {src} names no manifest id and page: {s[:70]!r}")
            else:
                assert r[src] == "", f"{r['stage_id']}: {src} without {val}"
        if r["fs_vpp"] != "":
            assert "p4" in r["adc_src"] or "p3" in r["adc_src"]
            assert any(i in r["adc_src"] for i in manifest_ids)
    assert not bad, "\n".join(bad)


def test_every_cited_manifest_id_exists(rows, manifest_ids):
    ids = set()
    for r in rows:
        text = " ".join(r[c] for c in ("gain_src", "nf_src", "op1db_src", "max_in_src", "min_in_src", "out_level_src",
                                        "adc_src", "note"))
        ids |= set(re.findall(r"\b((?:adi|ti|qorvo|skyworks|johanson|tdk|minicircuits|pat1220|susumu|dk|murata)-[a-z0-9.\-]+?)(?= p\d|[ ;,):]|$)", text))
        if r["sparam_file"]:
            assert r["sparam_file"] in manifest_ids, r["sparam_file"]
    unknown = {i for i in ids if i not in manifest_ids}
    assert not unknown, f"cited ids not in datasheets/manifest.yaml: {sorted(unknown)}"


def test_each_row_says_where_its_numbers_come_from(rows):
    for r in rows:
        assert r["data_basis"] in {"datasheet", "datasheet+s2p", "datasheet-only", "computed", "assumed", "unpublished"}
        assert r["freq_ghz"] and r["role"] and r["part"]
        if r["gain_db"] != "" and r["data_basis"] == "assumed":
            assert r["gain_src"].startswith("assumed:")


def test_the_1rx_baluns_are_datasheet_only_from_tdk_p3(rows):
    for sid in ("balun_lo", "p1_balun"):
        r = next(x for x in rows if x["stage_id"] == sid and x["boards"] == "1rx")
        assert r["part"] == "HHM1907B1" and r["data_basis"] == "datasheet-only"
        assert float(r["gain_db"]) == -0.8 and "tdk-hhm1907b1-datasheet p3" in r["gain_src"]
        assert r["sparam_file"] == "" and "datasheet-only" in r["note"]
        assert "+-2.5 dB" in r["note"] and "170-190" in r["note"]


def test_the_2rx_baluns_use_the_johanson_file(rows):
    for sid in ("balun_lo", "p1_balun", "p2_balun"):
        r = next(x for x in rows if x["stage_id"] == sid and "2rx" in x["boards"])
        assert r["part"] == "5400BL15B0050001E" and r["sparam_file"] == "johanson-5400bl15b050-sparams"
        assert 0.5 < float(r["nf_db"]) < 1.0      # under the datasheet's 1.0 dB maximum (p1)


def test_star_splitter_hand_worked():
    mod = _gen()
    # ideal star: R = Z0/3 gives S21 = 1/2, -6.0206 dB
    s21, _, zin = mod.star_splitter(r=50 / 3)
    assert s21 == pytest.approx(20 * math.log10(0.5), abs=1e-6) and zin == pytest.approx(50.0)
    # 16.9 ohm: input arm 16.9 + (66.9 / 2) = 50.35 ohm; centre node 0.3333 Vs, port voltage 0.3333 * 50 / 66.9 = 0.2491 Vs
    s21, share, zin = mod.star_splitter(r=16.9)
    assert zin == pytest.approx(50.35)
    assert s21 == pytest.approx(20 * math.log10(2 * (33.45 / (50 + 50.35)) * 50 / 66.9), abs=1e-9)
    assert s21 == pytest.approx(-6.05, abs=0.01)
    assert share == pytest.approx(16.9 / 50.35)
    row = next(r for r in csv.DictReader(STAGES.open()) if r["stage_id"] == "split_tx")
    assert float(row["gain_db"]) == pytest.approx(s21, abs=0.005) and float(row["nf_db"]) == pytest.approx(-s21, abs=0.005)


def test_pads_and_pa_values_against_their_datasheet_numbers(rows):
    by = {(r["stage_id"], r["boards"]): r for r in rows}
    yat = float(by[("pad_tx", "2rx,1rx")]["gain_db"])
    assert 2.91 <= -yat <= 2.95           # minicircuits-yat-3a-datasheet p4: 2.91 dB at 5 GHz, 2.95 dB at 8 GHz
    assert float(by[("pad_lo", "2rx,1rx")]["gain_db"]) == -6.0
    assert float(by[("pad_lo", "2rx,1rx")]["max_in_dbm"]) == pytest.approx(10 * math.log10(100), abs=1e-9)   # 100 mW
    assert float(by[("pad_tx", "2rx,1rx")]["max_in_dbm"]) == pytest.approx(10 * math.log10(2000), abs=0.05)  # 2 W
    pa = by[("pa", "2rx,1rx")]
    assert (float(pa["gain_db"]), float(pa["nf_db"]), float(pa["op1db_dbm"]), float(pa["max_in_dbm"])) == (32, 7, 33, 5)
    assert float(by[("vco", "2rx,1rx")]["out_level_dbm"]) == 2
    lna = by[("p1_lna", "2rx,1rx")]
    assert (float(lna["gain_db"]), float(lna["nf_db"]), float(lna["max_in_dbm"])) == (13, 1.0, 1)
    assert float(lna["op1db_dbm"]) == -4 + 13 - 1      # derived from IP1dB -4 dBm
    lo = by[("mixer_lo", "2rx,1rx")]
    assert (float(lo["min_in_dbm"]), float(lo["max_in_dbm"])) == (-10, 10)
    pll = by[("pll", "2rx,1rx")]
    assert (float(pll["min_in_dbm"]), float(pll["max_in_dbm"])) == (-10, 0)
    assert "32 MHz" in pll["note"]
    for k in ("adc_a", "adc_b"):
        assert float(by[(k, "2rx")]["fs_vpp"]) == 2.0 and float(by[(k, "2rx")]["snr_dbc"]) == 70.3
    assert float(by[("adc", "1rx")]["snr_dbc"]) == 66.5
    assert float(by[("if2_amp", "2rx")]["gain_db"]) == 20 * math.log10(10e3 / 1e3)


@needs_files
def test_sparameter_values_against_the_vendor_files():
    mod = _gen()
    sp = mod.sparams()
    # hand-read from the files at 5.800 GHz (qpa9501.s2p, line '5800000000 ...': S11 S21 S12 S22 in dB/deg)
    f, d = sp["qpa"]
    assert mod.at(f, d[(1, 0)]) == pytest.approx(30.93935, abs=1e-4)
    # johanson s3p, three lines per frequency; S21 = first value of the second line, S31 of the third
    f, d = sp["bal"]
    assert mod.at(f, d[(1, 0)]) == pytest.approx(-3.872438, abs=1e-5)
    assert mod.at(f, d[(2, 0)]) == pytest.approx(-3.608026, abs=1e-5)
    il, *_ = mod.balun_il(sp["bal"])
    assert il == pytest.approx(-10 * math.log10(10 ** -0.3872438 + 10 ** -0.3608026), abs=1e-4)
    assert 0.6 < il < 1.0                     # johanson-5400bl15b0050001e-datasheet p1: 1.0 dB max
    # TRF37A73: the datasheet table gives 11 dB at 5000 MHz and 10.5 dB at 6000 MHz (p5): the file must fall between
    f, d = sp["trf"]
    assert 10.3 <= mod.at(f, d[(1, 0)]) <= 11.2
    assert mod.at(f, d[(1, 0)]) == pytest.approx(float(next(r for r in csv.DictReader(STAGES.open()) if r["stage_id"] == "p1_gain")["gain_db"]), abs=0.05)
