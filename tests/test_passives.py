"""rf-01 step 4: the passive checks (analysis/33_rf_chain/passives.py).

Hand-worked numbers for the stand-in capacitor model, the choke fit, the star splitter and the ideal pads; every
refdes and value the checks name against the schematic netlist (both boards); the netlist and the LTspice schematic
describing the same circuit; the stored LTspice result against the hand calculation; and that passives.csv and
passives.json are what the script writes.
"""
import cmath
import csv
import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "analysis" / "33_rf_chain"
sys.path.insert(0, str(DIR))

import passives  # noqa: E402
import passives_asc  # noqa: E402

M = passives.build_models()
ROWS = {r["id"]: r for r in passives.checks(M)}


def approx(x, **kw):
    return pytest.approx(x, **kw)


# ---- the stand-in model of the 18 pF DC block, worked by hand ------------------------------------------------------
def test_standin_esl_and_esr_from_the_220pf_file():
    # Murata GRM1555C1H221JA01D at 5.8 GHz: Z = 1.116 + j15.218 ohm (series mode, S21 -> Z = 2 Z0 (1/S21 - 1)).
    f, z = passives.load_z("murata/grm1555c1h221ja01d.s2p")
    zz = passives.interp(f, z, 5.8e9)
    assert zz.real == approx(1.116, abs=0.01) and zz.imag == approx(15.218, abs=0.02)
    # ESL = (Im Z + 1/(w C)) / w with C = 220 pF: 1/(w C) = 0.1247 ohm, w = 3.644e10
    w = 2 * math.pi * 5.8e9
    esl = (15.218 + 1 / (w * 220e-12)) / w
    assert esl == approx(0.4209e-9, rel=2e-3)
    assert M["dc18"]["l_h"] == approx(esl, rel=2e-3) and M["dc18"]["r_ohm"] == approx(1.116, abs=0.01)
    # the smallest ESL is the 10 nF file: (8.892 + 0.0027)/w = 0.2441 nH
    assert M["standin"]["esl_min_h"] == approx(0.2441e-9, rel=3e-3)


def test_18pf_block_loss_by_hand():
    d = M["dc18"]
    w = 2 * math.pi * 5.8e9
    z = complex(d["r_ohm"], w * d["l_h"] - 1 / (w * 18e-12))      # 1.116 + j(15.34 - 1.525) = 1.116 + j13.82
    assert z.imag == approx(13.82, abs=0.05)
    s21 = 100 / abs(100 + z)                                        # |2 Z0 / (2 Z0 + Z)|
    assert -20 * math.log10(s21) == approx(0.177, abs=0.003)
    r = ROWS["dc18"]
    assert -r["s21_db"] == approx(0.177, abs=0.003)
    assert r["s11_db"] == approx(20 * math.log10(abs(z) / abs(100 + z)), abs=0.02)   # about -17.2 dB
    assert r["srf_ghz"] == approx(1 / (2 * math.pi * math.sqrt(18e-12 * d["l_h"])) / 1e9, abs=0.01)
    # assumed 0.1 dB in stages.csv: 0.177 dB is above it but under 0.3 dB -> marginal; the best reference file is under it
    assert r["assumed_loss_db"] == 0.1 and r["status"] == "marginal"
    # 10 nF file parasitics (ESL 0.244 nH, ESR 0.347 ohm): Z = 0.347 + j7.37 -> 0.053 dB
    assert r["loss_db_best"] == approx(0.053, abs=0.004)


def test_10pf_block_is_a_little_lossier_than_18pf_is_not():
    assert ROWS["dc10"]["status"] == "marginal"
    # a smaller capacitor has more reactance: 1/(w 10p) = 2.74 ohm against 1.525 ohm for 18 pF
    assert -ROWS["dc10"]["s21_db"] < -ROWS["dc18"]["s21_db"] + 0.01


# ---- the 0.5 pF shunt ---------------------------------------------------------------------------------------------
def test_shunt_05pf_from_the_vendor_file():
    r = ROWS["sh05"]
    # file at 5.8 GHz: Z = 0.298 - j44.382 ohm
    assert r["z_re_ohm"] == approx(0.298, abs=0.01) and r["z_im_ohm"] == approx(-44.38, abs=0.05)
    w = 2 * math.pi * 5.8e9
    assert r["c_eff_pf"] == approx(1 / (w * 44.382) * 1e12, rel=1e-3)     # 0.618 pF
    assert r["c_dev_pct"] == approx(23.8, abs=0.3)
    # shunt on a 50 ohm line: S21 = 2 Z / (2 Z + 50)
    z = complex(0.298, -44.382)
    assert r["s21_db"] == approx(20 * math.log10(abs(2 * z / (2 * z + 50))), abs=0.01)    # -1.21 dB
    assert r["s11_db"] == approx(20 * math.log10(abs(50 / (2 * z + 50))), abs=0.05)       # -6.2 dB
    assert r["status"] == "marginal"
    # the model fit: 0.5 pF with ESL 0.287 nH reproduces the file's impedance at 5.8 GHz
    s = M["sh05"]
    zm = passives.z_cap(5.8e9, s["c_f"], s["l_h"], s["r_ohm"])
    assert abs(zm - z) < 0.2


# ---- the 9.9 nH choke ---------------------------------------------------------------------------------------------
def test_choke_from_the_vendor_file():
    r = ROWS["chk99"]
    # file at 5.8 GHz: Z = 21.57 + j526.7 ohm: inductive, 1.46 times the 361 ohm of an ideal 9.9 nH
    assert r["z_re_ohm"] == approx(21.57, abs=0.2) and r["z_im_ohm"] == approx(526.7, abs=1.0)
    assert 526.7 / (2 * math.pi * 5.8e9 * 9.9e-9) == approx(1.46, abs=0.01)
    z = complex(21.57, 526.7)
    assert r["s21_db"] == approx(20 * math.log10(abs(2 * z / (2 * z + 50))), abs=0.005)    # -0.027 dB
    # an ideal 100 nH (the TRF37A73 characterisation) loads the line less
    assert r["loss_db_100nh"] < r["loss_db"] < 0.1
    # worst case in the band: L -5 % and no self-capacitance: |Z| = w L = 0.95 * 9.9 nH * 2 pi 5.6 GHz = 331 ohm
    zw = 2 * math.pi * 5.6e9 * 9.9e-9 * 0.95
    assert r["loss_db_worst"] == approx(-20 * math.log10(abs(2j * zw / (2j * zw + 50))), abs=0.002)
    assert r["status"] == "pass"
    # the fit reproduces the file's impedance at 5.8 GHz and the low-frequency inductance
    c = M["chk99"]
    zm = passives.z_choke(5.8e9, c["l_h"], c["cp_f"], c["r_ohm"])
    assert abs(zm - z) < 1.0
    assert 9.0e-9 < c["l_h"] < 10.2e-9


def test_choke_reactance_is_still_rising_at_9ghz_in_the_file():
    f, z = passives.load_z("murata/lqw15an9n9j80d.s2p")
    assert passives.srf_of(f, z) is None or passives.srf_of(f, z) > 9e9
    fpk, zpk = passives.zpeak(f, z)
    assert fpk > 9e9 and zpk > 3000


# ---- splitter and pads --------------------------------------------------------------------------------------------
def test_star_splitter_by_hand():
    r, z0 = 16.9, 50.0
    zin = r + (r + z0) / 2                       # 16.9 + 33.45 = 50.35
    assert zin == approx(50.35)
    s11 = (zin - z0) / (zin + z0)
    assert 20 * math.log10(abs(s11)) == approx(-49.1, abs=0.1)
    # centre node: v1 = zin / (z0 + zin); vc = v1 * ((r + z0) / 2) / zin; output = vc * z0 / (r + z0)
    v1 = zin / (z0 + zin)
    vc = v1 * ((r + z0) / 2) / zin
    s21 = 2 * vc * z0 / (r + z0)
    assert 20 * math.log10(s21) == approx(-6.051, abs=0.002)
    v = passives.star(r, z0, z0)
    assert abs(v["s21"]) == approx(s21, rel=1e-9) and abs(v["s31"]) == approx(s21, rel=1e-9) and abs(v["s11"]) == approx(abs(s11), rel=1e-6)
    assert abs(passives.star3(r, r, r)["s21"]) == approx(s21, rel=1e-9)
    # the ideal star: R = Z0 / 3 gives a perfect match and -6.02 dB (S21 = 1/2)
    vi = passives.star(z0 / 3, z0, z0)
    assert abs(vi["s11"]) < 1e-12 and abs(vi["s21"]) == approx(0.5, rel=1e-12)
    # R9 carries R / Zin of the input power into the star: 16.9 / 50.35 = 0.3357 (stages.csv uses 0.3357)
    assert 16.9 / 50.35 == approx(0.3357, abs=1e-4)
    r_ = ROWS["split"]
    assert r_["s21_db"] == approx(-6.051, abs=0.002) and r_["s11_db"] == approx(-49.1, abs=0.1) and r_["status"] == "pass"
    # the TX arm depends on what the PLL arm is terminated in: 25 ohm -> -7.63 dB, 100 ohm -> -4.71 dB (a 2:1 mismatch moves
    # it by about 1.5 dB), worked by hand for 25 ohm: zin = 16.9 + (66.9 || 41.9) = 42.2 ... see star()
    sens = {s["pll_load_ohm"]: s for s in r_["sensitivity"]}
    assert sens[50.0]["tx_arm_db"] == approx(-6.05, abs=0.01)
    assert sens[25.0]["tx_arm_db"] == approx(-7.63, abs=0.02) and sens[100.0]["tx_arm_db"] == approx(-4.71, abs=0.02)
    zl = 25.0
    ya, yb = 1 / (16.9 + 50.0), 1 / (16.9 + zl)
    zin = 16.9 + 1 / (ya + yb)
    vin = zin / (50 + zin)
    vc = vin * (1 / (ya + yb)) / zin
    assert 20 * math.log10(2 * vc * 50 / (16.9 + 50)) == approx(sens[25.0]["tx_arm_db"], abs=0.01)


def test_ideal_t_pads_are_the_textbook_values():
    p3, p6 = M["pad3"], M["pad6"]
    assert p3["t_series_ohm"] == approx(8.55, abs=0.01) and p3["t_shunt_ohm"] == approx(141.9, abs=0.1)
    assert p6["t_series_ohm"] == approx(16.61, abs=0.01) and p6["t_shunt_ohm"] == approx(66.93, abs=0.05)
    for tag, att in (("pad3", 3.0), ("pad6", 6.0)):
        s = passives.solve_bench(tag, M, 5.8e9)
        assert -20 * math.log10(abs(s["s21"])) == approx(att, abs=0.01)
        assert abs(s["s11"]) < 1e-3                # matched
    # pi pad of 3 dB: shunt 292.4, series 17.61
    assert p3["pi_shunt_ohm"] == approx(292.4, abs=0.2) and p3["pi_series_ohm"] == approx(17.61, abs=0.02)


def test_pad_checks_use_the_datasheet_and_the_level_plan():
    a, b = ROWS["pad3"], ROWS["pad6"]
    assert a["s21_db"] == -2.92 and a["rating_dbm"] == 33.0 and a["status"] == "pass"
    assert b["s21_db"] == -6.0 and b["rating_dbm"] == 20.0 and b["status"] == "pass"
    # highest level at U3 in the level plan (PA on, high corner) is below the 100 mW rating by at least 3 dB
    assert b["pin_max_dbm"] <= 17.0
    # U12's highest level is the splitter TX arm minus nothing: -4.05 dBm at the VCO's 2.0 dBm
    assert a["pin_max_dbm"] == approx(-4.05, abs=0.1)
    # VSWR 1.20 -> return loss 20.8 dB
    assert passives.vswr_to_rl(1.2) == approx(20.83, abs=0.01)


def test_status_of_every_check():
    got = {k: v["status"] for k, v in ROWS.items()}
    assert got == {"dc18": "marginal", "dc10": "marginal", "sh05": "marginal", "chk99": "pass",
                   "ind06": "info", "split": "pass", "pad3": "pass", "pad6": "pass"}
    assert all(v["status"] in ("pass", "marginal", "fail", "info") for v in ROWS.values())


# ---- every refdes and value the checks name, against the schematic ----------------------------------------------------
NAMED = {"kicad": {"C42": "18p", "C46": "18p", "C52": "18p", "C55": "18p", "C48": "0.5p", "C57": "0.5p",
                   "L1": "LQW15AN9N9J80D", "L3": "LQW15AN9N9J80D", "L2": "0.6n", "L4": "0.6n",
                   "R9": "16.9", "R11": "16.9", "R12": "16.9", "C300": "10p", "C11": "10p",
                   "C109": "10p", "C110": "10p", "C111": "10p", "C112": "10p", "C113": "10p", "C114": "10p",
                   "U12": "YAT-3A+", "U3": "PAT1220-6dB"},
         "kicad-1rx": {"C42": "18p", "C46": "18p", "C48": "0.5p", "L1": "LQW15AN9N9J80D", "L2": "0.6n",
                       "R9": "16.9", "R11": "16.9", "R12": "16.9", "C300": "10p", "U12": "YAT-3A+"}}


@pytest.mark.parametrize("proj", sorted(NAMED))
def test_named_parts_and_values_are_in_the_schematic(proj, tmp_path):
    if shutil.which("kicad-cli") is None:
        pytest.skip("kicad-cli not on PATH")
    sch = ROOT / proj / ("fmcw3.kicad_sch" if proj == "kicad" else "fmcw3_1rx.kicad_sch")
    out = tmp_path / "n.net"
    subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr", "-o", str(out), str(sch)],
                   check=True, capture_output=True)
    text = out.read_text()
    bad = []
    for ref, val in NAMED[proj].items():
        mt = re.search(r'\(comp\s+\(ref "%s"\)\s+\(value "([^"]*)"\)' % re.escape(ref), text)
        if not mt:
            bad.append("%s missing" % ref)
        elif mt.group(1) != val:
            bad.append("%s is %r, expected %r" % (ref, mt.group(1), val))
    assert not bad, bad


def test_rows_list_the_refdes_the_netlist_check_covers():
    named = set(NAMED["kicad"])
    for r in ROWS.values():
        for tok in re.findall(r"\b[CLRU]\d+\b", r["refdes"]):
            assert tok in named, "%s (row %s) is not checked against the schematic" % (tok, r["id"])


# ---- sources ---------------------------------------------------------------------------------------------------
def test_sources_name_manifest_ids_that_exist():
    manifest = yaml.safe_load((ROOT / "datasheets" / "manifest.yaml").read_text())
    ids = {e["id"] for e in (manifest if isinstance(manifest, list) else manifest.get("sources", manifest.get("entries", [])))}
    cited = set()
    for r in ROWS.values():
        cited |= set(re.findall(r"\b(?:murata|tdk|mlcc|dk|fh|minicircuits|ti|pat1220|qorvo)-[a-z0-9-]+", r["source"]))
    cited = {c for c in cited if c in ids or c.endswith(("-model", "-datasheet", "-sparams"))}
    assert {"murata-gjm1555c1hr50wb01d-model", "murata-lqw15an9n9j80d-model", "tdk-mlg1005s0n6bt000-model",
            "mlcc-grm1555c1h221ja01d-model", "minicircuits-yat-3a-datasheet", "pat1220-attenuator-datasheet",
            "fh-0402cg180j500nt-model"} <= ids
    assert cited <= ids
    for r in ROWS.values():
        assert r["source"] and r["basis"]
    # the data files named exist
    for rel in ("murata/gjm1555c1hr50wb01d.s2p", "murata/lqw15an9n9j80d.s2p", "tdk/mlg1005s0n6bt000.s2p",
                "murata/grm1555c1h221ja01d.s2p", "murata/grm1555c1h222ga01d.s2p", "murata/grm1555c1h103je01d.s2p"):
        assert (ROOT / "datasheets" / "files" / rel).is_file()


# ---- netlist and schematic describe the same circuit ---------------------------------------------------------------
def _same(a, b):
    """Elements of two netlists equal: same names, kinds, values; nodes equal as sets (two-terminal R L C) or in order (V)."""
    assert set(a) == set(b), (sorted(set(a) ^ set(b)))
    for name in a:
        ka, na1, na2, va = a[name]
        kb, nb1, nb2, vb = b[name]
        assert ka == kb, name
        if ka == "V":
            assert (na1, na2) == (nb1, nb2) and va.replace(" ", "") == vb.replace(" ", ""), name
        else:
            assert {na1, na2} == {nb1, nb2}, "%s: %s-%s vs %s-%s" % (name, na1, na2, nb1, nb2)
            assert va == approx(vb, rel=1e-9), name


def _bench_elements(m):
    out = {}
    for b in passives.benches(m):
        for name, n1, n2, v in b["elements"]:
            out[name] = (name[0].upper(), n1, n2, v)
    return out


def test_netlist_matches_the_bench_definitions():
    net = passives.parse_netlist((DIR / "sim" / "passives.net").read_text())
    _same(net, _bench_elements(M))
    assert passives.netlist_ac_directive((DIR / "sim" / "passives.net").read_text()).startswith(".ac list")


def test_schematic_and_netlist_describe_the_same_circuit():
    net_text = (DIR / "sim" / "passives.net").read_text()
    asc_text = (DIR / "sim" / "passives.asc").read_text()
    net = passives.parse_netlist(net_text)
    elems, directive = passives_asc.parse_asc(asc_text)
    _same(elems, net)
    assert directive.split() == passives.netlist_ac_directive(net_text).split()
    # every net in the drawing carries a name (none is left to LTspice to generate)
    assert not [n for e in elems.values() for n in e[1:3] if str(n).startswith("unnamed")]


def test_schematic_geometry_is_what_the_symbols_say():
    # a resistor drawn R90 at (112, 96) (the offsets LTspice -netlist reported for res R90 at (200, 200): pin A at
    # (184, 216), pin B at (104, 216), i.e. A = origin + (-16, 16), B = origin + (-96, 16))
    txt = "\n".join(["Version 4", "SHEET 1 880 680", "FLAG 96 112 a", "FLAG 16 112 0",
                     "SYMBOL res 112 96 R90", "SYMATTR InstName R1", "SYMATTR Value 50"])
    elems, _ = passives_asc.parse_asc(txt)
    assert elems["R1"][:3] == ("R", "a", "0") or {elems["R1"][1], elems["R1"][2]} == {"a", "0"}
    # a vertical capacitor R0 at (16, 0): pins (32, 0) and (32, 64); a flag on each
    txt = "\n".join(["Version 4", "FLAG 32 0 top", "FLAG 32 64 0", "SYMBOL cap 16 0 R0", "SYMATTR InstName C1", "SYMATTR Value 1e-12"])
    elems, _ = passives_asc.parse_asc(txt)
    assert {elems["C1"][1], elems["C1"][2]} == {"top", "0"}


def test_generated_files_are_current():
    assert (DIR / "sim" / "passives.net").read_text() == passives.netlist_text(M)
    assert (DIR / "sim" / "passives.asc").read_text() == passives_asc.asc_text(M)
    with open(DIR / "passives.csv", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert [r["id"] for r in rows] == list(ROWS)
    assert {r["id"]: r["status"] for r in rows} == {k: v["status"] for k, v in ROWS.items()}
    js = json.loads((DIR / "passives.json").read_text())
    assert js["statuses"] == {k: v["status"] for k, v in ROWS.items()}
    assert js["models"]["dc18"]["l_h"] == M["dc18"]["l_h"]


# ---- the stored LTspice result against the hand calculation -------------------------------------------------------------
AC = DIR / "sim" / "passives_ac.json"


@pytest.mark.skipif(not AC.exists(), reason="sim/passives_ac.json not written (run passives_sim.py in the sim image)")
@pytest.mark.parametrize("src", ["from_net", "from_asc"])
def test_ltspice_result_matches_the_hand_calculation(src):
    res = json.loads(AC.read_text())
    if res.get(src) is None:
        pytest.skip("%s: LTspice did not run the schematic in batch mode here" % src)
    freqs = res["freqs_hz"]
    assert freqs == [float(f) for f in passives.SIM_FREQS] or all(abs(a - b) < 1 for a, b in zip(freqs, passives.SIM_FREQS))
    worst = 0.0
    for tag, ports in res[src].items():
        for pname, d in ports.items():
            for k, fq in enumerate(freqs):
                want = passives.solve_bench(tag, M, fq)[pname]
                got = complex(d["re"][k], d["im"][k])
                worst = max(worst, abs(got - want))
    assert worst < 2e-4, worst


@pytest.mark.skipif(not AC.exists(), reason="sim/passives_ac.json not written")
def test_stored_result_at_5p8ghz_is_the_headline_number():
    res = json.loads(AC.read_text())
    k = [round(f / 1e6) for f in res["freqs_hz"]].index(5800)
    assert res["from_net"]["dc18"]["s21"]["mag_db"][k] == approx(ROWS["dc18"]["s21_db"], abs=0.01)
    assert res["from_net"]["split"]["s21"]["mag_db"][k] == approx(ROWS["split"]["s21_db"], abs=0.01)
    assert res["from_net"]["chk99"]["s21"]["mag_db"][k] == approx(ROWS["chk99"]["s21_db"], abs=0.01)


NET_ASC = DIR / "sim" / "passives_from_asc.net"


@pytest.mark.skipif(not NET_ASC.exists(), reason="LTspice's netlist of the schematic is not stored")
def test_ltspice_netlist_of_the_schematic_equals_ours():
    text = NET_ASC.read_text(errors="replace")
    # LTspice writes the same element lines (it adds a title line and its own directives)
    theirs = {}
    for line in text.splitlines():
        t = line.split()
        if t and t[0][0].upper() in "RLCV" and len(t) >= 4 and not line.startswith(("*", ".")):
            name = t[0]
            val = " ".join(t[3:]) if name[0].upper() == "V" else None
            theirs[name] = (name[0].upper(), t[1].lower(), t[2].lower(), val if val else _num(t[3]))
    ours = {k: (v[0], v[1].lower(), v[2].lower(), v[3]) for k, v in passives.parse_netlist((DIR / "sim" / "passives.net").read_text()).items()}
    assert set(theirs) == set(ours)
    for k in ours:
        assert {theirs[k][1], theirs[k][2]} == {ours[k][1], ours[k][2]} if ours[k][0] != "V" else (theirs[k][1], theirs[k][2]) == (ours[k][1], ours[k][2])
        if ours[k][0] != "V":
            assert theirs[k][3] == approx(ours[k][3], rel=1e-6)


def _num(s):
    m = re.fullmatch(r"([-+0-9.eE]+)(meg|[fpnumkgt])?", s.strip().lower())
    scale = {None: 1, "f": 1e-15, "p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "k": 1e3, "meg": 1e6, "g": 1e9, "t": 1e12}
    return float(m.group(1)) * scale[m.group(2)]
