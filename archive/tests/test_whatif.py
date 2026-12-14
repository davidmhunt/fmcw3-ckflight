"""ana-12 step 7: the one-run overrides of tools/whatif.py, the shared command line of the models of analysis/31_power, the
what-if chain of run.py, and that a what-if never changes a tracked file."""
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
POWER = ROOT / "analysis" / "31_power"
sys.path.insert(0, str(ROOT / "tools"))
import whatif  # noqa: E402


def env_of(monkeypatch, sets, tmp_path=None):
    monkeypatch.setenv(whatif.ENV, json.dumps(dict(sets=sets, dir=str(tmp_path or "/nonexistent"), direct=True)))
    whatif._used.clear()


def run_py(name, *args, timeout=600):
    return subprocess.run([sys.executable, str(POWER / f"{name}.py"), *args], cwd=ROOT, capture_output=True, text=True, timeout=timeout)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ---- the grammar -------------------------------------------------------------------------------------------------------------
def test_sets_parse_ranges_lists_and_aliases():
    s = whatif.sets_from(["L5..L7=4.7u", "ambient=85", "R1,R2=10k", "load.U14=+20%", "h=7"])
    assert s == {"L5": "4.7u", "L6": "4.7u", "L7": "4.7u", "ambient_hot_c": "85", "R1": "10k", "R2": "10k", "load.U14": "+20%", "h": "7"}
    assert whatif.sets_from(["ambient_goal=90"]) == {"ambient_hot_c@goal": "90"}
    with pytest.raises(SystemExit, match="NAME=VALUE"):
        whatif.sets_from(["ambient"])
    with pytest.raises(SystemExit, match="no value"):
        whatif.sets_from(["ambient="])
    with pytest.raises(SystemExit, match="backwards"):
        whatif.sets_from(["L7..L5=1u"])


def test_relative_values_by_hand():
    assert whatif.relative("*1.2", 500.0) == pytest.approx(600.0)
    assert whatif.relative("+20%", 500.0) == pytest.approx(600.0)
    assert whatif.relative("-10%", 500.0) == pytest.approx(450.0)
    assert whatif.relative("+5", 500.0) == pytest.approx(505.0)
    assert whatif.relative("-5", 500.0) == pytest.approx(495.0)
    assert whatif.relative("7", 500.0) == 7.0
    with pytest.raises(SystemExit):
        whatif.relative("lots", 1.0)


def test_nothing_is_active_without_the_environment(monkeypatch):
    monkeypatch.delenv(whatif.ENV, raising=False)
    assert not whatif.active() and whatif.sets() == {} and whatif.get("h") is None
    assert whatif.number("h", 10.0) == 10.0
    assert whatif.data_dir(POWER) == POWER
    rows = [{"ref": "U14", "typ": None, "max": None, "floor": {"typ": 520.0, "max": 650.0}}]
    whatif.scale_rows(rows)
    assert rows[0]["floor"] == {"typ": 520.0, "max": 650.0}


# ---- the overrides, each at the place that reads it --------------------------------------------------------------------------
class FakeNetlist:
    def __init__(self):
        self.comps = {"L5": {"value": "33u (APS0650M330A)"}, "R1": {"value": "10k"}}


def test_a_part_value_is_replaced_and_the_guards_of_the_committed_board_still_pass(monkeypatch):
    env_of(monkeypatch, {"L5": "4.7u"})
    nl = FakeNetlist()
    whatif.apply_netlist(nl)
    v = nl.comps["L5"]["value"]
    assert str(v) == "4.7u" and v.startswith("4.7") and "L5" in whatif._used
    assert v == "33u (APS0650M330A)" and not (v != "33u (APS0650M330A)")      # the model's EXPECTED guard
    assert v == "4.7u" and v != "47u"
    assert {"L5": v} == {"L5": "33u (APS0650M330A)"}                          # inside a dict compared with the expected one
    assert nl.comps["R1"]["value"] == "10k" and not isinstance(nl.comps["R1"]["value"], whatif.Overridden)
    env_of(monkeypatch, {"L99": "1u"})
    with pytest.raises(SystemExit, match="L99 is not a part of the netlist"):
        whatif.apply_netlist(FakeNetlist())


def test_the_real_netlist_reads_the_override(monkeypatch):
    sys.path.insert(0, str(POWER))
    import netlist  # noqa: PLC0415  (analysis/31_power)
    env_of(monkeypatch, {"L5": "4.7u", "L6": "4.7u", "L7": "4.7u"})
    nl = netlist.export()
    whatif.apply_netlist(nl)
    assert netlist.henries(nl.value("L5")) == pytest.approx(4.7e-6)
    assert nl.value("L5") == "33u (APS0650M330A)"             # the guard of consumers.py compares with the committed value


def test_loads_scale_typ_max_and_the_floor_of_an_unknown_row(monkeypatch):
    env_of(monkeypatch, {"load.U14": "+20%", "load.U9": "*0.5"})
    rows = [{"ref": "U14", "typ": None, "max": None, "floor": {"typ": 520.0, "max": 650.0, "at_dbm": 22.0}},
            {"ref": "U9", "typ": 40.0, "max": 60.0, "floor": None}, {"ref": "U1", "typ": 5.0, "max": 6.0, "floor": None}]
    shared = rows[0]["floor"]
    whatif.scale_rows(rows)
    assert rows[0]["floor"]["typ"] == pytest.approx(624.0) and rows[0]["floor"]["max"] == pytest.approx(780.0)
    assert rows[0]["floor"]["at_dbm"] == 22.0 and shared["typ"] == 520.0            # the table of currents.py is not edited in place
    assert (rows[1]["typ"], rows[1]["max"]) == (20.0, 30.0) and (rows[2]["typ"], rows[2]["max"]) == (5.0, 6.0)
    env_of(monkeypatch, {"load.U77": "+1%"})
    with pytest.raises(SystemExit, match="no consumer row of U77"):
        whatif.scale_rows(rows)


def test_a_limit_and_a_target_are_replaced(monkeypatch):
    import limits  # noqa: PLC0415
    import targets  # noqa: PLC0415
    monkeypatch.delenv(whatif.ENV, raising=False)
    base = limits.load()
    t0 = limits.value(base, "ambient_hot_c")
    env_of(monkeypatch, {"ambient_hot_c": "85", "ambient_hot_c@goal": "95", "tx_power_dbm": "20"})
    lims = limits.load()                       # the stored values are not compared when an override is active
    assert limits.value(lims, "ambient_hot_c") == 85.0 and limits.value(lims, "ambient_hot_c", True) == 95.0
    assert limits.value(lims, "ambient_cold_c") == limits.value(base, "ambient_cold_c") and t0 == 70
    assert targets.value(targets.load("default"), "tx_power_dbm") == 20.0
    assert limits.value(lims, "tx_power_min_dbm") == 20.0           # the limit follows the target it derives from
    assert {"ambient_hot_c", "ambient_hot_c@goal", "tx_power_dbm"} <= whatif._used


def test_h_is_the_film_coefficient_of_the_plate(monkeypatch):
    # ana-01 audit: the film coefficient of record is computed for open still air (plate_physics.still_air_h); `--set h=N`
    # is H_SET, which replaces it; H_AIR is the former fixed 10, kept as a sensitivity point, and does not move
    code = "import sys; sys.path.insert(0, 'analysis/31_power'); import plate_physics as P; print(P.H_SET, P.H_JEDEC, P.H_AIR)"
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True,
                       env={**os.environ, whatif.ENV: json.dumps(dict(sets={"h": "7"}, dir="x", direct=True))})
    assert r.stdout.split() == ["7.0", "10.0", "10.0"], r.stderr  # the JEDEC condition does not move with the cooling
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
    assert r.stdout.split()[0] == "None", r.stderr                # no --set: the computed still-air coefficient


# ---- the scratch folder, the table and the cache -----------------------------------------------------------------------------
def test_scratch_folder_is_a_copy_and_the_tag_follows_the_sets(tmp_path):
    here = tmp_path / "an"
    (here / "sim").mkdir(parents=True)
    (here / "sim" / "a.json").write_text("{}")
    (here / "x.csv").write_text("a\n1\n")
    s = {"h": "7"}
    d = whatif.prepare(here, whatif.scratch_dir(here, s))
    assert (d / "sim" / "a.json").read_text() == "{}" and (d / "x.csv").exists()
    assert d.parent == here / "build" / "whatif" and whatif.tag_of(s) == whatif.tag_of({"h": "7"}) != whatif.tag_of({"h": "8"})
    (d / "sim" / "a.json").write_text('{"changed": 1}')
    assert (here / "sim" / "a.json").read_text() == "{}"
    assert whatif.prepare(here, d) == d and (d / "sim" / "a.json").read_text() == '{"changed": 1}'     # reused, not overwritten
    assert not (whatif.fresh(here, s)).exists()


def test_the_table_puts_the_committed_value_beside_the_new_one():
    old = [("a", 1.0, "V"), ("b", 2.0, "V"), ("c", "x", ""), ("d", True, "")]
    new = [("a", 1.5, "V"), ("b", 2.0, "V"), ("c", "y", ""), ("d", True, "")]
    rows = {r[0]: r for r in whatif.compare_rows(old, new)}
    assert rows["a"][1:4] == [1.0, 1.5, "+0.5 (+50.0 %)"] and rows["b"][3] == "" and rows["c"][3] == "changed" and rows["d"][3] == ""
    neg = whatif.compare_rows([("t", -10.0, "C")], [("t", -20.0, "C")])[0]
    assert neg[3] == "-10 (-100.0 %)"                                # relative to the size of the committed value


def test_the_solve_cache_returns_the_stored_result_until_an_input_changes(tmp_path, monkeypatch):
    monkeypatch.delenv(whatif.ENV, raising=False)
    src = tmp_path / "in.json"
    src.write_text("1")
    calls = []

    def solve():
        calls.append(1)
        return {"v": (1, 2), "n": len(calls)}
    a = whatif.cached(tmp_path / "c", "t", [src], solve)
    b = whatif.cached(tmp_path / "c", "t", [src], solve)
    assert a == b == {"v": [1, 2], "n": 1} and len(calls) == 1
    src.write_text("2")
    assert whatif.cached(tmp_path / "c", "t", [src], solve)["n"] == 2
    env_of(monkeypatch, {"h": "7"})
    assert whatif.cached(tmp_path / "c", "t", [src], solve)["n"] == 3          # an active override is part of the key
    assert len(list((tmp_path / "c").glob("t-*.json"))) == 3


# ---- the models, run as the runbook runs them ------------------------------------------------------------------------------
def test_check_never_writes_and_help_runs_nothing():
    f = POWER / "sim" / "loads.json"
    before, mtime = sha(f), f.stat().st_mtime_ns
    r = run_py("loads", "--check")
    assert r.returncode == 0 and "nothing written" in r.stdout, r.stdout + r.stderr
    assert sha(f) == before and f.stat().st_mtime_ns == mtime
    h = run_py("loads", "--help")
    assert h.returncode == 0 and "--set NAME=VALUE" in h.stdout and "usage" in h.stdout and "wrote" not in h.stdout


def test_show_prints_a_table_and_writes_nothing():
    f = POWER / "sim" / "loads.json"
    mtime = f.stat().st_mtime_ns
    r = run_py("loads", "--show")
    assert r.returncode == 0 and "result" in r.stdout and "5V6: DC load, maximum" in r.stdout and "wrote" not in r.stdout, r.stderr
    assert f.stat().st_mtime_ns == mtime


def test_a_what_if_changes_the_printed_result_and_no_tracked_file():
    files = sorted((POWER / "sim").glob("*.json")) + sorted(POWER.glob("*.csv"))
    before = {f: sha(f) for f in files}
    r = run_py("loads", "--set", "load.U14=+20%")
    assert r.returncode == 0, r.stdout + r.stderr
    line = next(ln for ln in r.stdout.splitlines() if ln.startswith("12 V input, max: current at 12 V"))
    cells = re.split(r"\s{2,}", line.strip())                      # result, committed, what if, change, unit
    committed = json.loads((POWER / "sim" / "loads.json").read_text())["budget"]["with_floor"]["max"]["i12_mA"]
    assert float(cells[1]) == pytest.approx(committed, abs=0.06) and float(cells[2]) > float(cells[1])
    assert "committed data untouched" in r.stdout and "build/whatif/" in r.stdout
    scratch = next((POWER / "build" / "whatif").glob(f"{whatif.tag_of({'load.U14': '+20%'})}/sim/loads.json"))
    new = json.loads(scratch.read_text())["budget"]["with_floor"]["max"]["i12_mA"]
    assert new > committed * 1.05
    assert {f: sha(f) for f in files} == before


def test_an_override_the_evaluation_does_not_use_is_an_error():
    r = run_py("loads", "--set", "ambient=85")
    assert r.returncode != 0 and "ambient_hot_c not used by loads" in (r.stdout + r.stderr)
    r = run_py("bucks", "--set", "L77=1u")
    assert r.returncode != 0 and "L77 is not a part of the netlist" in (r.stdout + r.stderr)


def test_the_inductor_what_if_takes_the_aps0650_row_of_the_new_value():
    r = run_py("loads", "--set", "L5..L7=4.7u", "--all")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "APS0650M330A" in r.stdout and "APS0650M4R7A" in r.stdout
    r = run_py("loads", "--set", "L5..L7=5u")
    assert r.returncode != 0 and "no APS0650 row for 5 uH" in (r.stdout + r.stderr)


def test_the_whole_chain_takes_set_and_refuses_it_with_check():
    r = subprocess.run([sys.executable, str(POWER / "run.py"), "--check", "--set", "h=7"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode != 0 and "--check compares with the committed data" in (r.stdout + r.stderr)
    h = subprocess.run([sys.executable, str(POWER / "run.py"), "--help"], cwd=ROOT, capture_output=True, text=True)
    assert all(k in h.stdout for k in ("--set", "--check", "--show", "--from", "--max-iter"))


def test_every_evaluation_of_the_directive_has_the_standard_flags():
    for name in ("loads", "bucks", "regulators", "thermal", "temperature_audit", "input12v", "vccint"):
        h = run_py(name, "--help")
        assert h.returncode == 0 and "--set NAME=VALUE" in h.stdout and "--check" in h.stdout and "--show" in h.stdout, name


def test_the_batch_mode_wraps_the_command_in_a_shell_not_as_process_one():
    text = (ROOT / "run").read_text()
    assert "--sim-batch)" in text and "sh -c 'xvfb-run -a \"$@\"' sh \"$@\"" in text
    assert "exec xvfb-run" not in text            # as the container's process 1 xvfb-run hangs: the shell must stay
