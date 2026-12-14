#!/usr/bin/env python3
"""Content-based stale-data guard shared by the analyses (ana-12 step 7, reworked in ana-12-audit).

An analysis folder with a `freshness.yaml` (data, inputs, check) records, when its models write their data, the sha256 of every
input file in `<analysis>/freshness.sha256.json`:

    {"inputs": {"analysis/31_power/bucks.py": "<sha256 of the file bytes>", ...}}

Keys are repository-relative paths (forward slashes), sorted; the file is committed with the data. The build compares the inputs'
hashes now with the record: the data is stale when one differs, or when the record is missing. File dates play no part, so a
checkout, merge or `touch` (new mtime, same bytes) is never a false alarm.

    ./run python3 tools/freshness.py write analysis/31_power     write the record (run.py does it after a full run)
    ./run python3 tools/freshness.py check analysis/31_power     print the problems, exit 1 when there are any
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent.parent
FRESHNESS = "freshness.yaml"
RECORD = "freshness.sha256.json"


def _cfg(adir: Path) -> dict | None:
    f = adir / FRESHNESS
    return (yaml.safe_load(f.read_text()) or {}) if f.is_file() else None


def input_files(adir: Path, cfg: dict) -> list[Path]:
    return sorted({p.resolve() for g in cfg.get("inputs", []) for p in adir.glob(g) if p.is_file()})


def data_files(adir: Path, cfg: dict) -> list[Path]:
    return sorted({p.resolve() for g in cfg.get("data", []) for p in adir.glob(g) if p.is_file()})


def _rel(p: Path, repo: Path) -> str:
    try:
        return p.resolve().relative_to(repo.resolve()).as_posix()
    except ValueError:
        return p.as_posix()


def input_hashes(adir: Path, repo: Path = REPO) -> dict[str, str]:
    cfg = _cfg(adir) or {}
    return {_rel(p, repo): hashlib.sha256(p.read_bytes()).hexdigest() for p in input_files(adir, cfg)}


def rerun_command(adir: Path, repo: Path = REPO) -> str:
    """The command that rewrites the data and the record: `rerun:` of freshness.yaml, else `check:` without its --check."""
    cfg = _cfg(adir) or {}
    cmd = cfg.get("rerun") or str(cfg.get("check", "")).replace(" --check", "").strip()
    return f"./run {cmd}" if cmd else f"./run python3 tools/freshness.py write {_rel(adir, repo)}"


def write_record(adir: Path, repo: Path = REPO) -> Path:
    out = adir / RECORD
    out.write_text(json.dumps({"inputs": dict(sorted(input_hashes(adir, repo).items()))}, indent=1, sort_keys=True) + "\n")
    return out


def problems(adir: Path, repo: Path = REPO) -> list[str]:
    """Why the data may not be what the models give now: [] when the inputs hash as recorded (or there is no freshness.yaml)."""
    cfg = _cfg(adir)
    if cfg is None or not cfg.get("data") or not cfg.get("inputs"):
        return []
    rec = adir / RECORD
    rel = _rel(rec, repo)
    cmd = rerun_command(adir, repo)
    if not rec.is_file():
        return [f"{rel} is missing: there is no record of the inputs the data was computed from; `{cmd}` writes it"]
    old = json.loads(rec.read_text()).get("inputs", {})
    now = input_hashes(adir, repo)
    out = []
    for name in sorted(set(old) | set(now)):
        if name not in now:
            out.append(f"{name} was an input of the data in {rel} and is gone; `{cmd}` rewrites the data and the record")
        elif name not in old:
            out.append(f"{name} is an input not in {rel}; `{cmd}` rewrites the data and the record")
        elif old[name] != now[name]:
            out.append(f"{name} changed since the data in {_rel(adir, repo)} was written (its sha256 differs from {rel}); `{cmd}` rewrites it")
    return out


def main(argv: list[str] | None = None) -> int:
    a = argv if argv is not None else sys.argv[1:]
    if len(a) != 2 or a[0] not in ("write", "check"):
        print(__doc__)
        return 2
    adir = Path(a[1]).resolve()
    if _cfg(adir) is None:
        print(f"error: {adir / FRESHNESS} not found")
        return 2
    if a[0] == "write":
        print(f"wrote {write_record(adir).relative_to(REPO)}")
        return 0
    ps = problems(adir)
    print("\n".join(ps) if ps else f"{adir.name}: inputs match the record")
    return 1 if ps else 0


if __name__ == "__main__":
    sys.exit(main())
