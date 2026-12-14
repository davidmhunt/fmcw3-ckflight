"""rf-01: the RF level plan.

Step 2 (second half of this file): analysis/33_rf_chain/stages.csv, written by build_stages.py, has a row
for every stage of both chain files with gain or loss, NF, output P1dB and maximum input at 5.8 GHz, each
with a source cell (par-02 manifest id, PDF page, condition). The tests check the file is current, covers
every stage, that every number has a source naming a manifest entry that exists, and the hand-worked and
S-parameter numbers against the vendor files.

Step 1: analysis/33_rf_chain/chain.yaml (2-RX, kicad/) and chain_1rx.yaml (1-RX,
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
DIR = ROOT / "analysis" / "33_rf_chain"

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
        assert comps["U8"]["mpn"] == "LTC2292IUP#PBF"         # par-20: the LTC2292 again (par-16's AD9238 undone)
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


# ---- step 3: level_plan.py ------------------------------------------------------------------------------------
import copy  # noqa: E402
import json  # noqa: E402
import sys  # noqa: E402

sys.path.insert(0, str(ROOT / "tools"))


def _lp():
    spec = importlib.util.spec_from_file_location("level_plan", DIR / "level_plan.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def lp():
    return _lp()


@pytest.fixture(scope="module")
def plan(lp):
    import targets
    ts = targets.load("default")
    return {b: lp.analyse_board(b, ts) for b in ("2rx",)}      # the 1-RX is shelved and is not analysed (level_plan.run writes no 1-RX result)


def test_friis_cascade_hand_worked(lp):
    # LNA 13 dB / 1.0 dB, 0.1 dB DC block, TRF37A73 10.84 dB / 5.7 dB:
    # F = 1.2589 + (1.0233 - 1) / 19.953 + (3.7154 - 1) / (19.953 * 0.97724) = 1.2589 + 0.00117 + 0.13926 = 1.39935 -> 1.4595 dB
    assert lp.friis_nf_db([(13, 1.0), (-0.1, 0.1), (10.84, 5.7)]) == pytest.approx(1.4595, abs=0.002)
    # a matched 3 dB pad ahead of a 3 dB NF stage: F = 2 + (2 - 1) / 0.5 = 4 -> 6.02 dB
    assert lp.friis_nf_db([(-3.0103, 3.0103), (10, 3.0103)]) == pytest.approx(6.0206, abs=0.001)


def test_status_thresholds(lp):
    assert lp.status(-0.01) == "fail" and lp.status(0.0) == "marginal" and lp.status(2.99) == "marginal"
    assert lp.status(3.0) == "pass" and lp.status(None) == "n/a"


def test_tx_levels_hand_worked(plan):
    for board in ("2rx",):
        tx = plan[board]["tx"]
        # VCO +2 dBm - 6.051 (splitter) - 2.92 (YAT-3A+) - 0.1 (C300) = -7.071 dBm at the PA input
        assert tx["pa_in_dbm"] == pytest.approx(2 - 6.051 - 2.92 - 0.1, abs=0.01)
        assert tx["pa_in_dbm"] == pytest.approx(-7.2, abs=0.2)           # analysis/02_pa 'Drive at RFIN', par-07
        # + 32 dB PA = 24.93 dBm; - 0.5 dB to the SMA = 24.43 dBm
        assert tx["pa_out_dbm"] == pytest.approx(24.93, abs=0.01)
        assert tx["typ_sma_dbm"] == pytest.approx(24.43, abs=0.01)
        # the target set asks for 24.4 dBm (the user, 2026-12-08; it was 25 dBm): the typical chain reaches it by 0.03 dB
        assert tx["shortfall_db"] == pytest.approx(24.4 - 24.43, abs=0.01) and tx["reaches_target"]
        assert tx["used_dbm"] == tx["target_dbm"] == pytest.approx(24.4)  # the radar is run at the target, backed off 0.03 dB
        # PA input 1 dB point = 33 - 32 + 1 = +2 dBm: margin 9.07 dB typ
        assert tx["pa_margin_p1db_db"]["typ"] == pytest.approx(2 + 7.071, abs=0.01)
        # corners (ana-03 audit): every stage at its datasheet minimum, as tx.py's minimum case: VCO -1 dBm, splitter arm -6.0875 (1 % resistors),
        # pad 3.5 dB (YAT-3A+ p2 maximum attenuation), C300 0.16, PA 29.5 dB, Z1 through 0.5: 18.25 dBm; high = 36 dB gain, P1dB 29.5: input P1dB -5.5 dBm
        assert tx["low_sma_dbm"] == pytest.approx(-1 - 6.0875 - 3.5 - 0.16 + 29.5 - 0.5, abs=0.01)
        # the same minima at 70 C and at the clamped 85 C: the PA's gain curve (31.5 dB at 25 C, 29.0 dB at 85 C, qpa9501 p5) and the VCO's (0 and -0.4 dB, hmc431 p2)
        # read linearly: at 70 C the PA gives 31.5 - 2.5 * 45 / 60 and the VCO -0.4 * 45 / 60
        assert tx["low_hot_sma_dbm"] == pytest.approx(tx["low_sma_dbm"] - 2.5 * 45 / 60 - 0.4 * 45 / 60, abs=0.01)
        assert tx["low_local_sma_dbm"] == pytest.approx(tx["low_sma_dbm"] - 2.5 - 0.4, abs=0.01)
        # the maxima: PA input 2 - 6.0144 (splitter at its highest) - 2.5 (pad) - 0 (C300) = -6.5144 dBm against an input 1 dB point of 29.5 - 36 + 1
        assert tx["pa_margin_p1db_db"]["high"] == pytest.approx((29.5 - 36 + 1) - (2 - 6.0144 - 2.5), abs=0.01)


def test_lo_drive_hand_worked(plan):
    import json
    cj = json.loads((DIR / "coupler.json").read_text())       # Z1 from the openEMS run (ana-03 step 3), read here, not from the table
    line = cj["line_loss"]["db"]
    cpl = cj["cases"]["bare"]["spots"]["5.80"]["coupling_db"] + line            # the coupled port, the bare case, with its line loss
    route = cj["lo_path"]["total_db"]                                           # /LO tracks and the two vias
    bands = [v["coupling_band_5p6_5p9_db"] for v in cj["cases"].values()]
    cpl_lo, cpl_hi = max(b[1] for b in bands) + line, min(b[0] for b in bands) + line
    for board, bal in (("2rx", 0.73),):
        lo = plan[board]["lo"]
        # PA out 24.93 - coupling and line - route - 6 (PAT1220) - balun - 0.1 (DC block) at the ADL5802 pins
        assert lo["on"]["typ"]["p_mixer_pins_dbm"] == pytest.approx(24.929 - cpl - route - 6 - bal - 0.1, abs=0.02)
        assert lo["on"]["typ"]["p_balun_in_dbm"] == pytest.approx(24.929 - cpl - route - 6, abs=0.02)
        assert lo["limits"] == dict(min_dbm=-10, max_dbm=10, typ_dbm=0.0)
        assert lo["on"]["typ"]["status"] == "pass"
        # every stage at its datasheet minimum at 25 C: VCO -1, splitter -6.0875, pad 3.5, C300 0.16, PA 29.5 dB (PA output 18.7525 dBm); the weakest coupling of the
        # openEMS cases, route, the PAT1220's -6.3 dB (+-0.3 dB, p1), the balun at its minimum -1.0 dB and 0.16 dB of DC block: under the mixer's -10 dBm
        pa_low = -1 - 6.0875 - 3.5 - 0.16 + 29.5
        lo_low = pa_low - cpl_lo - route - 6.3 - 1.0 - 0.16
        assert lo["on"]["low"]["p_mixer_pins_dbm"] == pytest.approx(lo_low, abs=0.03)
        assert lo["on"]["low"]["status"] == "fail"
        # the same at the 70 C ambient and at the 85 C clamp: the PA and VCO curves move the PA output by -1.875 - 0.3 and -2.5 - 0.4 dB
        assert lo["on"]["low_hot"]["p_mixer_pins_dbm"] == pytest.approx(lo_low - 2.5 * 45 / 60 - 0.4 * 45 / 60, abs=0.03)
        assert lo["on"]["low_local"]["p_mixer_pins_dbm"] == pytest.approx(lo_low - 2.5 - 0.4, abs=0.03)
        assert lo["on"]["low_local"]["margin_db"] < lo["on"]["low_hot"]["margin_db"] < lo["on"]["low"]["margin_db"] < 0
        # the maxima: VCO +2, splitter -6.0144, pad 2.5, no DC block loss, PA 36 dB, the strongest coupling, the pad at -5.7, no balun loss
        hi = 2 - 6.0144 - 2.5 + 36 - (cpl_hi) - route - 5.7
        assert lo["on"]["high"]["p_mixer_pins_dbm"] == pytest.approx(hi, abs=0.03)
        assert lo["on"]["high"]["status"] == "pass"
        # at 0 C: the PA gain curve (33.7 dB at -40 C, 31.5 at 25 C) and the VCO's (-0.1 and 0 dB) read linearly at 0 C
        assert lo["on"]["high_cold"]["p_mixer_pins_dbm"] == pytest.approx(hi + 2.2 * 25 / 65 - 0.1 * 25 / 65, abs=0.03)
        # ana-03 step 2: with the splitter bound on top (the unterminated ADF4158 input) the low end leaves -10 dBm
        assert lo["on"]["bound_low"]["status"] == "fail"
        assert lo["status"] == "fail"                        # judged at the worst case
        # PA off: even a lossless PA gives -7.071 - Z1 - route - 6 - balun - 0.1, more than 18 dB under the -10 dBm minimum
        off = lo["off"]
        assert off["p_mixer_pins_dbm"] == pytest.approx(-7.071 - cpl - route - 6 - bal - 0.1, abs=0.02)
        assert off["status"] == "fail" and off["margin_low_db"] < -18


def test_pll_rfin_hand_worked(plan):
    for board in ("2rx",):
        p = plan[board]["pll"]
        assert p["corners"]["typ"]["rfin_dbm"] == pytest.approx(2 - 6.051 - 0.1, abs=0.01)
        assert p["corners"]["typ"]["status"] == "pass"
        # minimum: VCO -1 dBm, the PLL arm at -6.0875 (1 % resistors), C11 at 0.16 dB; the VCO's curve takes 0.3 dB off at 70 C and 0.4 dB at 85 C
        assert p["corners"]["low"]["rfin_dbm"] == pytest.approx(-1 - 6.0875 - 0.16, abs=0.01)
        assert p["corners"]["low_hot"]["rfin_dbm"] == pytest.approx(-1 - 6.0875 - 0.16 - 0.3, abs=0.01)
        assert p["corners"]["low_local"]["rfin_dbm"] == pytest.approx(-1 - 6.0875 - 0.16 - 0.4, abs=0.01)
        assert p["corners"]["low_local"]["margin_db"] == pytest.approx(-7.6475 + 10, abs=0.01) and p["corners"]["low_local"]["status"] == "marginal"
        # the check is judged with every extreme at once: the PLL arm's reflection bound (-8.52 dB) on the VCO minimum at 85 C local,
        # -1 - 0.4 - 8.52 - 0.16 = -10.08 dBm, 0.08 dB under the -10 dBm minimum (within the uncertainty; the deck says so)
        assert p["corners"]["bound_low_local"]["rfin_dbm"] == pytest.approx(-1 - 0.4 - 8.52 - 0.16, abs=0.01)
        assert p["three_cases"]["worst_local"]["corner"] == "bound_low_local" and p["status"] == "fail"


def test_pfd_against_the_datasheet_limit(lp):
    r = lp.pfd_check()
    assert r["pfd_hz"] == 40e6 and r["limit_hz"] == 32e6 and r["exceeds"] and r["status"] == "fail"
    assert r["n_now"] == pytest.approx(145.0)                       # 5800 / 40
    o = r["option_r_counter"]
    assert o["r_counter"] == 2 and o["pfd_hz"] == 20e6 and o["n"] == pytest.approx(290.0)
    # PN_TOT = PN_synth + 10 log fPFD + 20 log N: -3.01 dB + 6.02 dB = +3.01 dB in-band
    assert o["inband_phase_noise_delta_db"] == pytest.approx(3.0103, abs=1e-3)
    assert o["loop_gain_ratio"] == 0.5
    assert o["icp_now_ma"] == pytest.approx(4.6875) and o["icp_max_ma"] == pytest.approx(5.0)   # datasheet p17 table: 4.69 and 5 mA
    assert o["icp_needed_for_same_loop_gain_ma"] > o["icp_max_ma"]
    ok = lp.pfd_check(r_counter=2)
    assert ok["status"] == "pass" and "option_r_counter" not in ok
    assert lp.pfd_check(ref_hz=32e6)["status"] == "pass"            # exactly at the limit is within it


def test_pfd_numbers_match_the_firmware_and_datasheet_sources(lp, rows):
    pll = next(r for r in rows if r["stage_id"] == "pll")
    assert "32 MHz" in pll["note"] and "adf4158-datasheet p4" in pll["note"]
    assert lp.FW_PLL == dict(ref_hz=40e6, r_counter=1, comment_limit_hz=32e6)
    fw = ROOT / "runs" / "fnd-01" / "fw" / "FMCW3_Microblaze" / "FMCW3_App" / "src" / "helloworld.c"
    if fw.exists():                                                  # runs/ is untracked: only where the survey checkout exists
        src = fw.read_text()
        assert "#define FREQ_REF       40000000U" in src and "FREQ_REF / 1" in src and "max pfd is 32mhz" in src


def test_radar_equation_hand_worked(lp):
    # 24.43 dBm + 18 + 18 dBi, lambda = 0.051688 m (-25.730 dB), sigma 1 m2, (4 pi)^3 = 32.976 dB, R = 100 m (80 dB)
    pr = lp.radar_pr_dbm(24.43, 18, 18, 1.0, 100.0)
    assert pr == pytest.approx(24.43 + 36 - 25.730 - 32.976 - 80, abs=0.01) and pr == pytest.approx(-78.28, abs=0.02)
    # R^4: doubling the range costs 12.04 dB; 10 dB more RCS gains 10 dB
    assert lp.radar_pr_dbm(24.43, 18, 18, 1.0, 200.0) - pr == pytest.approx(-12.041, abs=1e-3)
    assert lp.radar_pr_dbm(24.43, 18, 18, 10.0, 100.0) - pr == pytest.approx(10.0, abs=1e-9)
    assert lp.radar_range_m(24.43, 18, 18, 1.0, pr) == pytest.approx(100.0, rel=1e-9)


def test_noise_floor_and_beat_frequency_hand_worked(lp):
    assert lp.noise_floor_dbm(1000.0, 0.0) == pytest.approx(-173.98 + 30, abs=0.01)
    assert lp.noise_floor_dbm(1000.0, 5.0) == pytest.approx(-138.98, abs=0.01)
    # 2 R B / (c T) = 2 * 1500 * 300e6 / (299792458 * 1e-3) = 3.0021 MHz
    assert lp.beat_hz(1500, 300e6, 1e-3) == pytest.approx(3.00208e6, rel=1e-5)
    assert lp.range_for_beat_m(1e6, 300e6, 1e-3) == pytest.approx(499.65, abs=0.01)     # output Nyquist 1 MHz
    assert lp.range_for_beat_m(lp.beat_hz(321.0, 300e6, 1e-3), 300e6, 1e-3) == pytest.approx(321.0)


def test_mixer_core_does_not_count_the_balun_twice(lp):
    assert lp.mixer_addback_db() == pytest.approx(0.73, abs=0.01)
    rows2 = lp.load_rows("2rx")
    chain = yaml.safe_load(BOARDS["2rx"][0].read_text())
    st = lp.build_stages("2rx", chain, rows2, "rx_p1")
    mix = next(s for s in st if s.sid == "mixer")
    assert mix.gain_db == pytest.approx(-3.0 + 0.73, abs=0.01) and mix.nf_db == pytest.approx(14 - 0.73, abs=0.01)
    assert mix.ip1db == pytest.approx(13.0)                           # datasheet input P1dB +13 dBm, unchanged by the add-back
    # balun + core give the datasheet's -3 dB and 14 dB again
    bal = next(s for s in st if s.sid == "p1_balun")
    assert bal.gain_db + mix.gain_db == pytest.approx(-3.0, abs=0.01)
    assert lp.friis_nf_db([(bal.gain_db, bal.nf_db), (mix.gain_db, mix.nf_db)]) == pytest.approx(14.0, abs=0.01)


def test_rx_compression_at_the_isolation_limit_hand_worked(plan):
    for board, path in (("2rx", "rx_p1"), ("2rx", "rx_p2")):
        rx = plan[board]["rx"][path]
        # 24.4 dBm (the target set, 2026-12-08) - 40 dB isolation = -15.6 dBm at the LNA; LNA +13, DC block -0.1:
        # -2.7 dBm at the TRF37A73 input, whose input P1dB is 9.3 - 10.8 + 1 = -0.5 dBm (stages.csv gain 10.8 dB):
        # margin 2.2 dB
        assert rx["leakage"]["p_antenna_dbm"] == pytest.approx(24.4 - 40, abs=0.01)
        w = rx["leakage"]["worst"]
        assert w["refdes"] in ("U9", "U13") and w["kind"] == "compression"
        assert w["margin_db"] == pytest.approx((9.3 - 10.8 + 1) - (-15.6 + 13 - 0.1), abs=0.01)
        assert rx["compression"]["status"] == "marginal"
        # isolation that restores 3 dB at that stage
        assert rx["compression"]["isolation_for_3db_margin_db"] == pytest.approx(40 + 3 - w["margin_db"], abs=0.01)
        # mixer input level: -2.67 + 10.8 - 0.1 - balun - 0.1, below the +13 dBm input P1dB
        bal = 0.73 if board == "2rx" else 0.8
        assert rx["leakage"]["p_mixer_in_dbm"] == pytest.approx(-15.6 + 13 - 0.1 + 10.8 - 0.1 - bal - 0.1, abs=0.01)


def test_rx_sensitivity_and_range_hand_worked(lp, plan):
    rx = plan["2rx"]["rx"]["rx_p1"]
    s = rx["sensitivity"]
    assert s["tx_dbm"] == pytest.approx(24.4, abs=0.01) and s["bin_hz"] == pytest.approx(1000.0)
    for k in ("rf_only", "ideal_filter", "as_built"):
        d = s[k]
        assert d["noise_floor_dbm"] == pytest.approx(-173.98 + 30 + d["nf_db"], abs=0.01)
        assert d["min_signal_dbm"] == pytest.approx(d["noise_floor_dbm"] + 13, abs=1e-9)
        assert lp.radar_pr_dbm(24.4, 18, 18, 1.0, d["max_range_m"]) == pytest.approx(d["min_signal_dbm"], abs=0.02)
    assert s["rf_only"]["nf_db"] < s["ideal_filter"]["nf_db"] < s["as_built"]["nf_db"]
    assert s["rf_only"]["max_range_m"] > s["ideal_filter"]["max_range_m"] > s["as_built"]["max_range_m"]
    # RF-only NF: the cascade of the chain file, at the mixer output (stages.csv gain, NF)
    assert rx["nf"]["to_mixer_input_db"] == pytest.approx(1.46, abs=0.02)


def test_the_two_receive_paths_of_the_2rx_board_are_the_same(plan):
    a, b = plan["2rx"]["rx"]["rx_p1"], plan["2rx"]["rx"]["rx_p2"]
    assert a["nf"] == b["nf"] and a["leakage"]["worst"]["margin_db"] == b["leakage"]["worst"]["margin_db"]


def test_if_circuit_values_are_the_schematic_values(lp, board):
    name, _, comps, _ = board
    def num_(t):
        m = re.fullmatch(r"([\d.]+)([pnuk]?)", t)
        return float(m.group(1)) * {"": 1.0, "p": 1e-12, "n": 1e-9, "u": 1e-6, "k": 1e3}[m.group(2)]
    v = lp.IF_VALUES
    for ref, key in (("R53", "r_pull"), ("R54", "r_pull"), ("R51", "r_pull"), ("R52", "r_pull"), ("L12", "l_leg"), ("L13", "l_leg"),
                     ("L14", "l_leg"), ("L15", "l_leg"), ("C13", "c_diff"), ("C36", "c_diff"), ("C9", "c_dc"), ("C16", "c_dc"),
                     ("C37", "c_dc"), ("C38", "c_dc"), ("R26", "r_in"), ("R28", "r_in"), ("R31", "r_in"), ("R38", "r_in"),
                     ("R29", "r_f"), ("R30", "r_f"), ("R39", "r_f"), ("R40", "r_f"), ("C33", "c_f"), ("C34", "c_f"),
                     ("C39", "c_f"), ("C40", "c_f")):
        if ref in comps:
            assert num_(comps[ref]["value"]) == pytest.approx(v[key]), f"{name} {ref}"
    assert {"R53", "L12", "C13", "C9", "R26", "R29", "C33"} <= set(comps)


def test_if_response_hand_worked(lp):
    v = lp.IF_VALUES
    g_t = v["r_f"] / (v["r_in"] + v["r_pull"])                          # 10 k / 1049.9 = 9.525
    assert g_t == pytest.approx(9.5247, abs=1e-3)
    f_hp = 1 / (2 * math.pi * (v["r_in"] + v["r_pull"]) * v["c_dc"])      # DC block corner 15.16 kHz
    assert f_hp == pytest.approx(15.16e3, rel=1e-3)
    hand_100k = g_t / math.sqrt(1 + (f_hp / 100e3) ** 2)                 # LC and GBW droop at 100 kHz are under 0.1 dB
    assert abs(lp.if_response(100e3)) == pytest.approx(hand_100k, rel=0.015)
    cor = lp.if_corners()
    assert cor["low_3db_hz"] == pytest.approx(f_hp, rel=0.05)
    assert 0.7e6 < cor["high_3db_hz"] < 1.1e6                            # LC (L 2.2 uH, C 4.4 nF per leg, 49.9 ohm source) and the 3.2 MHz feedback pole
    assert lp.if_gain_db(100e3) == pytest.approx(19.43, abs=0.1)
    # far above the passband the response falls: 3 MHz is already more than 15 dB below the passband (about 17 dB)
    assert lp.if_gain_db(3e6) < lp.if_gain_db(100e3) - 15
    assert lp.if_gain_db(10e6) < -20


def test_fir_is_a_high_pass_without_an_antialias_response(lp):
    taps = lp.read_coe()
    assert len(taps) == 121 and sum(taps) == pytest.approx(1.28382, abs=1e-4)    # DC gain: sum of the coefficients
    assert lp.fir_gain(0.0, taps) == pytest.approx(sum(taps), abs=1e-9)
    g_hi = lp.fir_gain(10e6, taps)
    assert g_hi == pytest.approx(16.0, abs=0.05)                                 # 'gain16'
    assert lp.fir_gain(1e6, taps) == pytest.approx(16.0, rel=0.01) and lp.fir_gain(20e6, taps) == pytest.approx(16.0, abs=0.05)
    assert lp.fir_corner_hz(taps) == pytest.approx(534e3, rel=0.03)              # -3 dB point of the '400 kHz' high-pass
    f = lp.fold_factors(7e5, taps)
    assert f["adc"] > 15 and 1.0 < f["analog"] < 2.0 and f["output_nyquist_hz"] == 1e6


def test_if_noise_hand_worked(lp):
    n = lp.if_amp_noise_v()
    leg = n["per_leg"]
    assert leg["pull_up"] == pytest.approx(0.894e-9, rel=2e-3)      # sqrt(4 k T 49.9)
    assert leg["r_in"] == pytest.approx(4.002e-9, rel=2e-3)         # sqrt(4 k T 1k)
    assert leg["r_f"] == pytest.approx(12.655e-9 / 9.5247, rel=2e-3)
    assert leg["amp_en"] == pytest.approx(1.1e-9 * 10.5247 / 9.5247, rel=1e-3)
    assert leg["amp_in"] == pytest.approx(1e-12 * 1e4 / 9.5247, rel=1e-3)
    assert n["total_diff"] == pytest.approx(6.505e-9, rel=3e-3)     # sqrt(21.16 nV^2 per leg) * sqrt 2
    assert lp.adc_noise_density(2.0, 70.3) == pytest.approx(45.6e-9, rel=3e-3)   # 0.6676 V rms / 3273 / sqrt 20 MHz
    assert lp.emf_diff_rms(0.0) == pytest.approx(math.sqrt(1e-3 * 200) * 99.8 / 200, rel=1e-9)


def test_adc_full_scale_check(plan):
    for board, path in (("2rx", "rx_p1"),):
        rx = plan[board]["rx"][path]
        for k in ("leakage", "strong"):
            assert rx[k]["adc_fs_peak_v"] == 1.0
            assert rx[k]["adc_margin_db"] == pytest.approx(20 * math.log10(1.0 / rx[k]["adc_peak_v"]), abs=1e-9)
        assert rx["leakage"]["beat_hz"] == pytest.approx(300.0, rel=1e-3)        # S * tau = 3e11 Hz/s * 1 ns


def test_beat_frequency_against_the_if_band(plan):
    for board in ("2rx",):
        b = plan[board]["beat"]
        assert b["target_max_range"]["beat_hz"] == pytest.approx(3.002e6, rel=1e-3)
        assert b["status"] == "fail"                                   # 3 MHz is over the 1 MHz output Nyquist
        assert b["range_at_output_nyquist_m"] == pytest.approx(499.65, abs=0.01)
        assert b["range_at_if_max_m"] == pytest.approx(999.3, abs=0.1)
        assert b["range_at_fw_hpf_m"] == pytest.approx(199.86, abs=0.01)
        ib = plan[board]["if_band"]
        assert (ib["adc_clock_hz"], ib["decimation"], ib["output_rate_hz"]) == (40e6, 20, 2e6)
        assert ib["output_nyquist_hz"] == 1e6 and ib["adc_nyquist_hz"] == 20e6


def test_every_check_has_an_explicit_status(plan):
    allowed = {"pass", "marginal", "fail"}
    for board in ("2rx",):
        p = plan[board]
        assert p["lo"]["status"] in allowed and p["lo"]["off"]["status"] in allowed
        assert p["pll"]["status"] in allowed and p["pll_pfd"]["status"] in allowed
        for rx in p["rx"].values():
            assert rx["compression"]["status"] in allowed and rx["strong"]["status"] in allowed
        assert p["beat"]["status"] in allowed


def test_a_different_target_set_changes_the_plan(lp):
    import targets
    ts = targets.load("default")
    low = copy.deepcopy(ts)
    low["design"]["tx_power_dbm"]["value"] = 20
    low["performance"]["tx_rx_isolation_db"]["value"] = 50       # an open placeholder since 2026-12-08, still read by this model
    low["performance"]["antenna_gain_dbi"]["value"] = 10
    a, b = lp.analyse_board("2rx", ts), lp.analyse_board("2rx", low)
    assert b["tx"]["used_dbm"] == 20 and b["tx"]["reaches_target"]            # the chain exceeds 20 dBm: back off to the target
    assert a["tx"]["used_dbm"] == pytest.approx(24.4, abs=0.01)
    pa, pb = a["rx"]["rx_p1"], b["rx"]["rx_p1"]
    assert pb["leakage"]["p_antenna_dbm"] == pytest.approx(20 - 50, abs=1e-9)
    assert pb["compression"]["status"] == "pass"                               # 50 dB isolation clears it
    # range scales with (Pt Gt Gr)^(1/4): -4.4 dB power and -16 dB of antenna gain = -20.4 dB -> x 0.3090
    ratio = pb["sensitivity"]["ideal_filter"]["max_range_m"] / pa["sensitivity"]["ideal_filter"]["max_range_m"]
    assert ratio == pytest.approx(10 ** (-(4.4 + 16) / 40), rel=2e-3)


def test_corner_numbers_are_in_the_stage_sources(lp, rows):
    by = {r["stage_id"]: r for r in rows if "2rx" in r["boards"]}
    assert "min 29.5, max 36" in by["pa"]["gain_src"] and "min +29.5 dBm" in by["pa"]["op1db_src"]
    assert "min -1 dBm" in by["vco"]["out_level_src"]
    assert "typ 0 dBm" in by["mixer_lo"]["min_in_src"]
    c = lp.corners(lp.load_rows("2rx"))
    assert (c["low"]["vco"], c["low"]["pa_gain"], c["low"]["pa_p1db"], c["high"]["pa_gain"], c["high"]["pa_p1db"]) == (-1.0, 29.5, 29.5, 36.0, 29.5)
    assert (c["low"]["k"], c["low_hot"]["k"], c["low_local"]["k"], c["high"]["k"], c["high_cold"]["k"], c["typ"]["k"]) == (1, 1, 1, 2, 2, 0)


def test_level_outputs_are_current(lp, tmp_path):
    lp.run("default", tmp_path)
    for name in ("levels.csv", "level_plan.json"):
        assert (tmp_path / name).read_text() == (DIR / name).read_text(), f"{name} is stale: rerun level_plan.py"
    levels = list(csv.DictReader((DIR / "levels.csv").open()))
    assert {r["board"] for r in levels} == {"2rx"}      # no 1-RX rows: shelved
    assert {"tx_typ", "lo_pa_on_typ", "lo_pa_off_bound", "pll_typ", "rx_p1_leakage", "rx_p1_strong_target"} <= {
        r["scenario"] for r in levels}
    summary = json.loads((DIR / "level_plan.json").read_text())
    assert summary["target_set"] == "default" and summary["margin_ok_db"] == 3.0
