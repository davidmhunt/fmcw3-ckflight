"""ana-13 step 4: tools/analysis_kit.py, the pieces 31, 32 and 33 share (driver, corners, simulation cache, constants)."""
import itertools
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import analysis_kit as K  # noqa: E402


# ---- corners ---------------------------------------------------------------------------------------------------------
def divider(r1, r2, vfb):
    return vfb * (1 + r1 / r2)


RANGES = {"r1": (9.9e3, 10e3, 10.1e3), "r2": (1.98e3, 2e3, 2.02e3), "vfb": (0.591, 0.6, 0.609)}


def test_sign_combinations_are_all_of_them():
    got = list(K.sign_combinations(RANGES))
    assert len(got) == 27 and len({tuple(sorted(g.items())) for g in got}) == 27


def test_worst_case_equals_the_hand_corner():
    """The output of a divider is highest with r1 high, r2 low, vfb high (an independent hand calculation)."""
    w = K.worst_case(divider, RANGES)
    hi = 0.609 * (1 + 10.1e3 / 1.98e3)
    lo = 0.591 * (1 + 9.9e3 / 2.02e3)
    assert w["max"] == pytest.approx(hi) and w["min"] == pytest.approx(lo) and w["n"] == 27
    assert w["max_at"] == {"r1": 10.1e3, "r2": 1.98e3, "vfb": 0.609}


def test_a_non_monotonic_corner_is_found_not_assumed():
    """A function with an interior optimum: the search finds the end combination a monotonic guess would miss."""
    f = lambda a, b: (a - 1.0) ** 2 * (1 if b > 0 else -1)
    w = K.worst_case(f, {"a": (0.0, 1.0, 3.0), "b": (-1, 0, 1)})
    assert w["max"] == 4.0 and w["min"] == -4.0


def test_three_cases_and_the_clamp():
    local = {"vfb": (0.58, 0.6, 0.62)}                       # the wider range at the local temperature
    c = K.three_cases(divider, RANGES, local)
    assert c["typ"] == pytest.approx(0.6 * 6)
    assert c["local_worst"]["max"] > c["worst"]["max"] > c["typ"] > c["worst"]["min"] > c["local_worst"]["min"]
    nl = K.three_cases(divider, RANGES)
    assert nl["local_worst"] == nl["worst"]
    assert K.clamp_temperature(131.0, 125.0) == 125.0
    assert K.clamp_temperature(80.0, 125.0) == 80.0
    assert K.clamp_temperature(131.0, None) == 131.0


def test_monotonic_direction_helper():
    K.assert_monotonic(divider, RANGES, "r1", increasing=True)
    K.assert_monotonic(divider, RANGES, "r2", increasing=False)
    with pytest.raises(AssertionError):
        K.assert_monotonic(divider, RANGES, "r2", increasing=True)


# ---- constants -------------------------------------------------------------------------------------------------------
def test_constants_table():
    t = K.Constants()
    assert t.const("X", 1.5, "sheet-a", 7, "x is 1.5") == 1.5
    assert t.lookup("X") == 1.5 and t.source("X") == ("sheet-a", 7, "x is 1.5")
    with pytest.raises(AssertionError):
        t.const("X", 2, "sheet-a", 7, "again")
    with pytest.raises(AssertionError):
        t.const("Y", 2, "sheet-a", 0, "page must be 1 or more")
    assert t.problems(["sheet-a"]) == [] and t.problems(["other"])


def test_power_datasheet_is_the_kit_table():
    sys.path.insert(0, str(ROOT / "analysis" / "31_power"))
    import datasheet as ds
    assert isinstance(ds.TABLE, K.Constants) and ds.SRC is ds.TABLE.src
    assert ds.TABLE.lookup("LMR_TON_MIN") == ds.LMR_TON_MIN == 70e-9
    assert ds.TABLE.source("LMR_TON_MIN")[1] == 5


# ---- the simulation runner (a fake simulator: no LTspice here) ------------------------------------------------------
class _FakeRaw:
    def __init__(self, n):
        self.n = n

    def get_trace_names(self):
        return ["time", "V(out)", "V(x)"]

    def get_trace(self, name):
        class T:
            def get_wave(s, i=0):
                return np.linspace(0, 1, 5) * (2.0 if name == "V(out)" else 1.0)
        return T()


class _FakeBackend:
    def __init__(self, tmp):
        self.work, self.calls = tmp, 0

    def setup(self):
        pass

    def run(self, text, label, timeout=300.0, **kw):
        self.calls += 1
        return _FakeRaw(self.calls), "tran done\nvmax: MAX(v(out))=1.25\nwarning: timestep too small\n"

    def time_axis(self, raw):
        return np.linspace(0, 1e-3, 5)


def test_runner_caches_by_netlist_hash(tmp_path):
    b = _FakeBackend(tmp_path / "work")
    r = K.SimRunner(tmp_path / "cache", "v1", b)
    text = "* a\nR1 a 0 1k\n.end\n"
    o1 = r.run(text, ["V(out)"])
    o2 = r.run(text, ["V(out)"])
    assert b.calls == 1 and r.stats["runs"] == 1 and r.stats["hits"] == 1
    assert o1["meas"] == {"vmax": 1.25} == o2["meas"] and o1["log_warn"] and o2["log_warn"]
    np.testing.assert_allclose(o2["V(out)"], np.linspace(0, 2, 5))
    assert "V(x)" not in o2                               # the short save list: only what was asked for
    r.run(text + "* changed\n", ["V(out)"])
    assert b.calls == 2                                   # another netlist is another case
    assert r.cached(text) is not None
    assert K.SimRunner(tmp_path / "cache", "v2", b).cached(text) is None      # a version bump empties it
    assert K.Raw(o2).get_trace("v(OUT)").get_wave()[-1] == 2.0


def test_job_limit_and_estimate(tmp_path, capsys):
    r = K.SimRunner(tmp_path, "v", _FakeBackend(tmp_path))
    out = r.pmap(lambda x: x * 2, range(6), jobs=9, label="demo", est_s=30)
    assert out == [0, 2, 4, 6, 8, 10] and K.MAX_JOBS == 4
    assert "6 cases, 4 jobs, about 45 s" in capsys.readouterr().out


def test_save_and_meas():
    assert K.add_save("R1 a 0 1\n.end\n", ["V(a)", "I(R1)"]) == "R1 a 0 1\n.save V(a) I(R1)\n.end\n"
    assert K.add_save(".save V(b)\n.end\n", ["V(a)"]) == ".save V(b)\n.end\n"
    assert K.parse_meas("vmax: MAX(v(out))=1.25 FROM 0 TO 1\ntrise=3.5e-6\nStep Information: x") == {"vmax": 1.25, "trise": 3.5e-6}


def test_simcache_of_32_uses_the_kit_and_keeps_its_hash():
    sys.path.insert(0, str(ROOT / "analysis" / "32_sequencing"))
    import simcache
    import hashlib
    assert simcache.RUNNER.__class__ is K.SimRunner and simcache.MAX_JOBS == 4
    text = "R1 a 0 1\n.end\n"          # no LP5907 include: the key is the hash of the version and the text (as before the move)
    assert simcache.key(text) == hashlib.sha256((simcache.VERSION + text).encode()).hexdigest()[:24]


# ---- the driver ------------------------------------------------------------------------------------------------------
def _folder(tmp_path, loop_changes=2):
    """A fake analysis folder: pre.py, a.py (loop; its file changes `loop_changes` passes), post.py, owner.py."""
    root = tmp_path / "repo"
    here = root / "analysis" / "99_demo"
    (here / "sim").mkdir(parents=True)
    (root / "analysis" / "x").mkdir()
    for n, body in {
        "pre": "print('pre table')",
        "a": ("import sys, pathlib\np = pathlib.Path(__file__).parent / 'sim' / 'a.txt'\n"
              f"n = int(p.read_text()) if p.exists() else 0\np.write_text(str(min(n + 1, {loop_changes})))\nprint('a table')"),
        "post": "import sys\nsys.exit(3 if '--boom' in sys.argv else 0)\nprint('post table')",
    }.items():
        (here / f"{n}.py").write_text(body)
    return here


def _driver(here, **kw):
    return K.Driver(here, "demo doc line.\n\nmore text.", pre=["pre"], loop=["a"], post=["post"],
                    loop_files=[here / "sim" / "a.txt"], **kw)


def test_driver_loop_iterates_to_a_fixed_point(tmp_path, capsys, monkeypatch):
    here = _folder(tmp_path)
    d = _driver(here)
    monkeypatch.setattr(K, "freshness_record", lambda h: here / "freshness.sha256.json")   # the fake folder has no freshness.yaml
    assert d.main([]) == 0
    out = capsys.readouterr().out
    assert "loop pass 3" in out and "fixed point after pass 3" in out and "run: done" in out
    assert (here / "sim" / "a.txt").read_text() == "2"


def test_driver_from_check_and_show(tmp_path, capsys):
    here = _folder(tmp_path)
    d = _driver(here)
    assert d.main(["--from", "post", "--show"]) == 0
    assert "pre table" not in capsys.readouterr().out
    assert not (here / "sim" / "a.txt").exists()          # --show wrote nothing
    assert d.main(["--check"]) == 0                        # every model gets --check; these ignore it and write nothing here
    with pytest.raises(SystemExit):
        d.main(["--set", "x=1", "--check"])


def test_driver_help_names_every_option(capsys):
    d = K.Driver(ROOT / "analysis" / "31_power", "first line.\n\nrest", pre=["consumers"])
    with pytest.raises(SystemExit) as e:
        d.main(["--help"])
    assert e.value.code == 0
    h = capsys.readouterr().out
    for opt in ("--from", "--check", "--show", "--set", "--whatif", "--max-iter"):
        assert opt in h


def test_driver_stops_on_first_failure(tmp_path, capsys):
    here = _folder(tmp_path)
    (here / "pre.py").write_text("import sys\nsys.exit(2)")
    with pytest.raises(SystemExit):
        _driver(here).main([])
    assert "pre.py  failed (exit 2)" in capsys.readouterr().out and not (here / "sim" / "a.txt").exists()


def test_driver_case_hook_and_owned_whatif(tmp_path, capsys):
    here = _folder(tmp_path)
    seen = []
    d = _driver(here, cases=lambda a: seen.append(a.case) or 0)
    assert d.main(["--case", "typ"]) == 0 and seen == ["typ"]
    d2 = _driver(here, owns={"a": {"foo"}})
    with pytest.raises(SystemExit) as e:
        d2.main(["--set", "bar=1"])
    assert "no model of this analysis owns 'bar'" in str(e.value)


# ---- 31 and 33 use it, and keep their command line ---------------------------------------------------------------------
@pytest.mark.parametrize("folder", ["31_power", "33_rf_chain"])
def test_run_py_of_31_and_33_is_the_kit_driver(folder):
    r = subprocess.run([sys.executable, str(ROOT / "analysis" / folder / "run.py"), "--help"], capture_output=True, text=True)
    assert r.returncode == 0
    for opt in ("--from", "--check", "--show", "--set", "--whatif"):
        assert opt in r.stdout, (folder, opt)
    assert "analysis_kit" in (ROOT / "analysis" / folder / "run.py").read_text()
