#!/usr/bin/env python3
"""One-run overrides ("what if") and the shared command line of an analysis model (ana-12 step 7; ana-03 onward use it).

A model of an analysis folder runs alone and prints its table; `--set NAME=VALUE` (repeatable) changes an input for that
run only. The run is written to a scratch folder (`<analysis>/build/whatif/<tag>/`, a copy of the committed `sim/` and CSV
files, gitignored), never to the committed data, and the changed results are printed beside the committed ones:

    ./run python3 analysis/31_power/bucks.py --set L5,L6,L7=4.7u
    ./run python3 analysis/31_power/run.py --set ambient=85          (the whole chain, to its fixed point, in the scratch folder)

What a name can be (the first rule that fits):

    ambient, ambient_cold, ambient_goal   the hot / cold / goal-hot ambient of limits.yaml, deg C
    h                                     the film coefficient of the thermal model, W/m^2 K
    load.REF                              the supply current of a part, relative to the file: `*1.2`, `+20%`, `-10%`
    REF  (L5, R306, C64, ...)             the value of a part of the netlist (`4.7u`, `150k`); `L5,L6,L7=4.7u` and
                                          `L5..L7=4.7u` set several
    ID                                    a limit of limits.yaml (`supply_min_v`) or a target of the set (`tx_power_dbm`)

An override that the run does not use is an error (a typo, or an input that belongs to another evaluation): the message
says so. The model files read their values through this module: `netlist.read()` applies the part values, `limits.value()`
and `targets.load()` the limits and targets, `currents.table()` the loads, and the data folder of every model is
`data_dir(HERE)` (the scratch folder when an override is active).

API
  early(doc, extra=())      first lines of a model's `__main__` path: --help and the relaunch with the overrides
  data_dir(here)            the folder holding sim/ and the CSV files: `here`, or the scratch folder
  parser(doc, extra=())     the standard argparse parser: --check --show --verbose --all --set --fresh
  run(args, name=..., here=..., build=..., check=..., headlines=..., files=...)   the standard flow of a model
  get/number/relative       the override of a name; scale_rows(rows) for the loads; apply_netlist(nl)
  cached(path_key, ...)     a result cached on disk by the hash of its inputs (the thermal solve)
  sets_from(items)          "NAME=VALUE" items to {name: value}
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ENV = "FMCW_WHATIF"
REFDES = re.compile(r"^[A-Z]{1,3}\d+$")
ALIASES = {"ambient": "ambient_hot_c", "ambient_cold": "ambient_cold_c", "ambient_goal": "ambient_hot_c@goal"}
_used: set[str] = set()


class WhatIfError(SystemExit):
    def __init__(self, msg):
        super().__init__(f"what-if: {msg}")


# ---------------------------------------------------------------------------------------------------- the overrides
def _spec():
    raw = os.environ.get(ENV)
    return json.loads(raw) if raw else None


def active() -> bool:
    return _spec() is not None


def sets() -> dict:
    s = _spec()
    return dict(s["sets"]) if s else {}


def _expand(name: str) -> list[str]:
    """`L5,L6,L7` and `L5..L7` to separate names."""
    out = []
    for part in name.split(","):
        part = part.strip()
        m = re.match(r"^([A-Za-z]+)(\d+)\.\.(?:\1)?(\d+)$", part)
        if m:
            a, b = int(m.group(2)), int(m.group(3))
            if b < a:
                raise WhatIfError(f"range {part!r} runs backwards")
            out += [f"{m.group(1)}{n}" for n in range(a, b + 1)]
        elif part:
            out.append(part)
    return out


def sets_from(items) -> dict:
    """["L5..L7=4.7u", "ambient=85"] -> {"L5": "4.7u", "L6": "4.7u", "L7": "4.7u", "ambient_hot_c": "85"}."""
    out = {}
    for item in items or []:
        if "=" not in item:
            raise WhatIfError(f"--set needs NAME=VALUE, got {item!r}")
        name, value = item.split("=", 1)
        value = value.strip()
        if not value:
            raise WhatIfError(f"--set {name}= has no value")
        for n in _expand(name):
            out[ALIASES.get(n, n)] = value
    return out


def get(name: str, default=None):
    """The override of `name` as the text given, or `default`; marks it used."""
    s = sets()
    if name in s:
        _used.add(name)
        return s[name]
    return default


def number(name: str, default: float) -> float:
    v = get(name)
    if v is None:
        return default
    try:
        return float(v)
    except ValueError:
        raise WhatIfError(f"{name}={v!r} is not a number") from None


def relative(text: str, base: float) -> float:
    """`*1.2` (factor), `+20%` / `-10%` (percent of base), `+5` / `-5` (an amount) or a plain number (replace)."""
    t = text.strip()
    try:
        if t.startswith("*"):
            return base * float(t[1:])
        if t.endswith("%") and t[0] in "+-":
            return base * (1.0 + float(t[:-1]) / 100.0)
        if t[0] in "+-":
            return base + float(t)
        return float(t)
    except ValueError:
        raise WhatIfError(f"{text!r} is not a number, `*factor`, `+N%` or `+amount`") from None


def limit_override(limit_id: str, goal: bool = False):
    """The value that replaces limits.yaml's `limit_id` (a float), or None."""
    key = f"{limit_id}@goal" if goal else limit_id
    v = get(key)
    return None if v is None else number(key, 0.0)


def apply_targets(ts: dict) -> dict:
    """Targets of a loaded set replaced by `--set key=value` (key a target name)."""
    for group in ("design", "performance"):
        for key, p in (ts.get(group) or {}).items():
            v = get(key)
            if v is not None:
                p["value"] = number(key, p["value"])
    return ts


class Overridden(str):
    """A part value set by `--set REF=VALUE`. The models guard the netlist they were written for (`EXPECTED` lists of values and
    parts: the build stops when the board differs); a deliberate what-if is not a changed board, so the value also compares
    equal to the committed value it replaces. Every other use (parsing the number, printing) sees the new text."""

    committed = ""

    def __new__(cls, value, committed):
        o = super().__new__(cls, value)
        o.committed = committed
        return o

    def __eq__(self, other):
        return str.__eq__(self, other) or str.__eq__(self.committed, other)

    def __ne__(self, other):
        return not self.__eq__(other)

    __hash__ = str.__hash__


def apply_netlist(nl) -> None:
    """Part values of the netlist replaced by `--set REF=VALUE`."""
    for name, value in sets().items():
        if REFDES.match(name):
            if name not in nl.comps:
                raise WhatIfError(f"{name} is not a part of the netlist")
            nl.comps[name]["value"] = Overridden(value, nl.comps[name]["value"])
            _used.add(name)


def scale_rows(rows) -> None:
    """Supply currents of consumer rows scaled by `--set load.REF=...` (typ, max and the floor of an unknown row)."""
    for name, value in sets().items():
        if not name.startswith("load."):
            continue
        ref = name[5:]
        hit = [r for r in rows if r["ref"] == ref]
        if not hit:
            raise WhatIfError(f"{name}: no consumer row of {ref}")
        for r in hit:
            for k in ("typ", "max"):
                if r.get(k) is not None:
                    r[k] = relative(value, r[k])
            if r.get("floor"):
                r["floor"] = dict(r["floor"], **{k: relative(value, r["floor"][k]) for k in ("typ", "max")})
        _used.add(name)


# ---------------------------------------------------------------------------------------------------- the scratch folder
def tag_of(sets_: dict) -> str:
    return hashlib.sha1("\n".join(f"{k}={v}" for k, v in sorted(sets_.items())).encode()).hexdigest()[:8]


def scratch_dir(here: Path, sets_: dict) -> Path:
    return Path(here) / "build" / "whatif" / tag_of(sets_)


def prepare(here: Path, d: Path) -> Path:
    """Copy of the committed data in the scratch folder `d`: sim/ and the CSV files of the analysis folder."""
    if not (d / "sim").exists():
        d.mkdir(parents=True, exist_ok=True)
        shutil.copytree(Path(here) / "sim", d / "sim")
        for f in Path(here).glob("*.csv"):
            shutil.copy2(f, d / f.name)
    return d


def data_dir(here) -> Path:
    s = _spec()
    if not s:
        return Path(here)
    d = Path(s["dir"])
    if Path(here).resolve() not in d.resolve().parents:
        return Path(here)       # a module of another analysis folder imported here: its committed data, not this scratch folder
    return prepare(Path(here), d)


def fresh(here: Path, sets_: dict) -> Path:
    d = scratch_dir(here, sets_)
    shutil.rmtree(d, ignore_errors=True)
    return d


def env_for(here: Path, sets_: dict, direct: bool) -> dict:
    return dict(os.environ, **{ENV: json.dumps(dict(sets=sets_, dir=str(scratch_dir(here, sets_)), direct=direct))})


# ---------------------------------------------------------------------------------------------------- the command line
def _argv_items(argv) -> list[str]:
    out, it = [], iter(argv)
    for a in it:
        if a == "--set":
            out.append(next(it, ""))
        elif a.startswith("--set="):
            out.append(a[6:])
    return out


def parser(doc: str | None, extra=(), prog: str | None = None) -> argparse.ArgumentParser:
    first = (doc or "").strip().split("\n\n")[0].replace("\n", " ")
    ap = argparse.ArgumentParser(prog=prog or Path(sys.argv[0]).name, description=first,
                                 epilog="--set NAME=VALUE changes an input for this run only, written to build/whatif/ (see "
                                        "tools/whatif.py): ambient=85, h=7, load.U14=+20%, L5..L7=4.7u, supply_min_v=11. "
                                        + " ".join(f"{k}: {v}." for k, v in extra))
    ap.add_argument("--check", action="store_true", help="build in memory, run the model's checks, compare with the committed "
                                                         "files; never writes; exit 1 when they differ")
    ap.add_argument("--show", action="store_true", help="print the table without writing the data")
    ap.add_argument("--verbose", action="store_true", help="also print the model's detailed text")
    ap.add_argument("--all", action="store_true", help="with --set: print the unchanged rows too")
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="override one input for this run (repeatable)")
    ap.add_argument("--fresh", action="store_true", help="with --set: start the scratch folder from the committed data again")
    return ap


def early(doc: str | None, extra=()) -> None:
    """--help (without running anything) and the relaunch with the overrides in the environment. Call it at the top of a
    model, after the tools folder is on sys.path and before the model's own imports (they read the overrides at import)."""
    caller = sys._getframe(1).f_globals.get("__file__")
    if not caller or Path(caller).resolve() != Path(sys.argv[0]).resolve():
        return                                  # imported by another module or by a test: not this command line
    argv = sys.argv[1:]
    if "-h" in argv or "--help" in argv:
        parser(doc, extra).print_help()
        sys.exit(0)
    items = _argv_items(argv)
    if items and not active():
        here = Path(sys.argv[0]).resolve().parent
        s = sets_from(items)
        if "--fresh" in argv:
            fresh(here, s)
        sys.exit(subprocess.run([sys.executable] + sys.argv, env=env_for(here, s, True)).returncode)


def _fmt(v) -> str:
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, float):
        return f"{v:.5g}"
    return "" if v is None else str(v)


def _same(a, b) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool):
        return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)
    return a == b


def print_table(header, rows) -> None:
    rows = [[_fmt(c) for c in r] for r in rows]
    w = [max(len(str(h)), *(len(r[i]) for r in rows)) if rows else len(str(h)) for i, h in enumerate(header)]
    print("  ".join(str(h).ljust(w[i]) for i, h in enumerate(header)).rstrip())
    print("  ".join("-" * x for x in w))
    for r in rows:
        print("  ".join(c.ljust(w[i]) for i, c in enumerate(r)).rstrip())


def _delta(old, new) -> str:
    if isinstance(old, (int, float)) and isinstance(new, (int, float)) and not isinstance(old, bool):
        d = new - old
        pct = f" ({d / abs(old) * 100:+.1f} %)" if old not in (0, 0.0) else ""
        return f"{d:+.5g}{pct}"
    return "changed"


def compare_rows(old, new) -> list[list]:
    """[[label, committed, what-if, change, unit], ...] of every headline of `new`, with `old` beside it."""
    o = {r[0]: r for r in old}
    out = []
    for r in new:
        label, v, unit = r[0], r[1], (r[2] if len(r) > 2 else "")
        ov = o[label][1] if label in o else None
        out.append([label, ov, v, "" if _same(ov, v) else _delta(ov, v), unit])
    return out


def dumps(d) -> str:
    """The committed form of a model's JSON result."""
    return json.dumps(d, indent=1, sort_keys=True, default=str) + "\n"


def json_snapshot(texts: dict):
    return json.loads(next(iter(texts.values())))


def _committed_texts(here: Path, files: dict) -> dict:
    base = data_dir(here)
    out = {}
    for p in files:
        c = Path(here) / Path(p).relative_to(base)
        if not c.exists():
            raise WhatIfError(f"no committed file {c} to compare with")
        out[Path(p).name] = c.read_text()
    return out


def run(a, *, name: str, here, build, check, headlines, files, snapshot=None, show=None) -> int:
    """The standard flow of a model of an analysis folder.

    build() -> the result d; check(d) raises AssertionError when the model's own checks fail; files(d) -> {Path: text} the
    files the model writes (under data_dir(here)); headlines(snap) -> [(label, value, unit)] the numbers the table shows,
    from snapshot({file name: text}) (json.loads of the first file by default); show(d) the detailed text of --verbose.

      no flag      write the files, print the table
      --show       print the table, write nothing
      --check      model checks, then compare the files with the committed ones; writes nothing; exit 1 when they differ
      --set ...    the files go to the scratch folder (data_dir); the table prints the committed numbers beside the new ones
    """
    snapshot = snapshot or json_snapshot
    here = Path(here)
    d = build()
    _unused_error(name)               # a typo or another evaluation's input stops the run before anything is written
    new = files(d)
    new_snap = snapshot({Path(p).name: t for p, t in new.items()})
    if a.check:
        try:
            check(d)
        except AssertionError as e:
            print(f"{name}: check failed: {e}", file=sys.stderr)
            return 1
        if not active():
            stale = [str(Path(p).relative_to(here)) for p, t in new.items() if not Path(p).exists() or Path(p).read_text() != t]
            if stale:
                print(f"{name}: stale: {', '.join(stale)} differ from what this run computes; run without --check "
                      f"(this check wrote nothing)")
                return 1
            print(f"{name}: check ok; {', '.join(str(Path(p).relative_to(here)) for p in new)} up to date (nothing written)")
            return 0
    elif not a.show:
        for p, t in new.items():
            Path(p).parent.mkdir(parents=True, exist_ok=True)
            Path(p).write_text(t)
        print(f"{name}: wrote " + ", ".join(str(Path(p).relative_to(here)) for p in new)
              + (" (scratch folder; the committed data is untouched)" if active() else ""))
    rows = headlines(new_snap)
    if active():
        old_snap = snapshot(_committed_texts(here, new))
        cmp = compare_rows(headlines(old_snap), rows)
        changed = [r for r in cmp if r[3]]
        sets_txt = ", ".join(f"{k}={v}" for k, v in sets().items())
        print(f"what if {sets_txt}: {len(changed)} of {len(cmp)} results of {name} change (committed data untouched)")
        shown = cmp if a.all else changed
        if shown:
            print_table(["result", "committed", "what if", "change", "unit"], shown)
    else:
        print_table(["result", "value", "unit"], [[r[0], r[1], r[2] if len(r) > 2 else ""] for r in rows])
    if a.verbose and show:
        show(d)
    return 0


def _unused_error(name: str) -> None:
    s = _spec()
    if not s or not s.get("direct"):
        return
    unused = sorted(set(sets()) - _used)
    if unused:
        raise WhatIfError(f"{', '.join(unused)} not used by {name}: it belongs to another evaluation (or is misspelled); "
                          f"`run.py --set ...` runs the whole chain")


# ---------------------------------------------------------------------------------------------------- the solve cache
def cached(cache_dir: Path, name: str, files, fn):
    """fn() cached in cache_dir/<name>-<hash>.json by the hash of the contents of `files` and of the active overrides.
    Anything fn reads must be in `files` (the model's sources, its input data, the netlist and the limits)."""
    h = hashlib.sha256()
    for f in sorted(Path(x) for x in files):
        h.update(f.name.encode())
        h.update(f.read_bytes() if f.exists() else b"-")
    h.update(json.dumps(sets(), sort_keys=True).encode())
    path = Path(cache_dir) / f"{name}-{h.hexdigest()[:16]}.json"
    if path.exists():
        return json.loads(path.read_text())
    res = fn()
    path.parent.mkdir(parents=True, exist_ok=True)
    olds = sorted(path.parent.glob(f"{name}-*.json"), key=lambda q: q.stat().st_mtime)
    for old in olds[:-7]:
        old.unlink()
    path.write_text(json.dumps(res, default=str))
    return json.loads(path.read_text())


if __name__ == "__main__":
    print(__doc__)
