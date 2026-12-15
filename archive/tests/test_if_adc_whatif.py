"""ana-04 step 9: the what-if of analysis/34_if_adc (`run.py --set`, `if_model.py --set`, `headroom.py --set`) against hand
calculations, and the driver's refusals. Nothing here writes a tracked file: the what-if runs write nothing."""
import hashlib
import json
import math
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
AN_DIR = ROOT / "analysis" / "34_if_adc"
sys.path.insert(0, str(AN_DIR))
sys.path.insert(0, str(ROOT / "tools"))

pytestmark = pytest.mark.skipif(not subprocess.run(["which", "kicad-cli"], capture_output=True).returncode == 0,
                                reason="kicad-cli needed to export the netlist")


def run(*args):
    return subprocess.run([sys.executable, *args], capture_output=True, text=True, cwd=ROOT)


def committed_hashes():
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((AN_DIR / "sim").iterdir())}


def test_part_value_what_if_matches_the_hand_gain_and_writes_nothing():
    import test_if_adc as T
    before = committed_hashes()
    r = run(str(AN_DIR / "run.py"), "--set", "C13=47p")
    assert r.returncode == 0, r.stdout + r.stderr
    assert committed_hashes() == before
    table = r.stdout.split("what if\nIF chain gain")[1]
    typ = [float(x) for x in re.search(r"^typical\s+([-\d. ]+)$", table, re.M).group(1).split()]
    nl = T.M.netlist()
    vals = T.M.values("a", None, 25.0, nl)
    vals["C13"] = 47e-12                                   # the across capacitor of channel A, by hand
    for f, shown in zip((1e5, 1e6, 2e6, 5e6, 1e7), typ):             # the model's nodal solve with the part changed
        assert shown == pytest.approx(float(T.M.db(T.M.gain(vals, f, "a"))[0]), abs=0.01)
    # the ideal-amplifier closed form of the tests (a second method; it holds where the loop gain is large, 100 kHz)
    assert typ[0] == pytest.approx(20 * math.log10(abs(T.hand_gain(vals, 1e5))), abs=0.12)
    assert typ[4] > 9.0                                       # 10 MHz: 47 pF no longer rolls the response off (committed: -30 dB)


def test_the_committed_value_is_named_and_the_change_is_printed():
    r = run(str(AN_DIR / "if_model.py"), "--set", "C13=47p")
    assert "C13=47p (committed 2.2n)" in r.stdout
    assert "change, dB" in r.stdout


def test_isolation_what_if_moves_the_leakage_by_the_same_amount():
    import headroom as H
    base, new = H.derive(), H.derive({"isolation_db": 30.0})
    for case in base["cases"]:
        assert new["cases"][case]["leak_at_antenna_dbm"] - base["cases"][case]["leak_at_antenna_dbm"] == pytest.approx(10.0, abs=1e-9)
        for k, row in base["cases"][case]["leakage"].items():
            assert new["cases"][case]["leakage"][k]["level_dbfs"] - row["level_dbfs"] == pytest.approx(10.0, abs=1e-9)


def test_cross_section_what_if_moves_the_return_by_the_same_ratio():
    import headroom as H
    base, new = H.derive(), H.derive({"rcs_m2": 10.0})
    for a, b in zip(base["cases"]["typical"]["returns"], new["cases"]["typical"]["returns"]):
        assert b["return_dbm"] - a["return_dbm"] == pytest.approx(10.0, abs=1e-9)    # 10 log10(10 / 1)


def test_range_what_if_moves_the_snr_by_the_radar_equation():
    import range_model as RM
    base, new = RM.derive(), RM.derive({"rcs_m2": 10.0, "extra_loss_db": 3.0})
    for case, c in base["cases"].items():
        for dn, row in c["decimators"].items():
            for tk, q in row["ramps"].items():
                # the SNR at the band top (a fixed range, a fixed floor): +10 dB for ten times the cross-section, -3 dB for 3 dB more loss
                assert new["cases"][case]["decimators"][dn]["ramps"][tk]["snr_at_band_top_db"] - q["snr_at_band_top_db"] == pytest.approx(7.0, abs=1e-6)


def test_range_what_if_runs_through_the_driver_and_writes_nothing():
    before = committed_hashes()
    r = run(str(AN_DIR / "run.py"), "--set", "rcs_m2=10", "--set", "chirp_duration_s=1e-3")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "== range_model" in r.stdout and "lines change" in r.stdout
    assert committed_hashes() == before
    r = run(str(AN_DIR / "noise.py"), "--set", "sample_rate_hz=8e6")
    assert r.returncode == 0 and "committed data untouched" in r.stdout
    r = run(str(AN_DIR / "decimator.py"), "--set", "not_a_target=1")
    assert r.returncode != 0


def test_a_name_no_model_owns_stops_the_run_and_lists_the_names():
    before = committed_hashes()
    r = run(str(AN_DIR / "run.py"), "--set", "not_an_input=1")
    assert r.returncode != 0
    assert "no model of this analysis owns" in (r.stdout + r.stderr)
    assert committed_hashes() == before


def test_a_part_that_is_not_in_the_netlist_is_an_error():
    r = run(str(AN_DIR / "if_model.py"), "--set", "C99999=1p")
    assert r.returncode != 0


def test_run_py_help_lists_the_models_in_order():
    r = run(str(AN_DIR / "run.py"), "--help")
    assert r.returncode == 0
    order = ["if_model", "if_cases", "if_chain", "noise", "decimator", "range_model", "headroom", "options"]
    pos = [r.stdout.index(m) for m in order]
    assert pos == sorted(pos)
