"""Stale-data checks of cardkit (`--check`; skipped by `--no-freshness`).

What is checked, and what is not guaranteed:

  * The analysis's own record: `tools/freshness.py` compares the sha256 of the model sources and constants listed in the
    analysis's `freshness.yaml` with `freshness.sha256.json`. A difference, a missing record or a missing input is an error
    (the message names the command that rewrites the data). An analysis without a `freshness.yaml` gets a warning: nothing
    ties its data to its models, so nothing below can be trusted either. This is content-based; file dates play no part.
  * Every stored LTspice `.raw` a chart draws: its recorded hash must be that of the committed `.cir` (an error on mismatch; a
    warning when no record of the run exists). A circuit drawn from an `.asc`, or a `.cir` shown as a netlist, is held to
    the same rule when a stored run of the same name exists under the analysis's `build/`.
  * Figures: a `result.figure`, a `visual: image|kicad` file or a `context.system_figure` that lives in the analysis's
    gitignored `build/` is fresh when the analysis's freshness check passes and the file exists, and is also required to be
    no older than the data files it is drawn from (those `freshness.yaml` lists under `data:`, else `sim/*.json`) (an error naming the rebuild command). A data file counts only when its
    content is newer too (modified or untracked in git, or committed after the figure), so a cache rewritten with the same
    bytes does not make every figure stale. Not guaranteed: file dates change on checkout or copy, so this date test is a
    guard against forgetting to rebuild, not proof; a figure outside `build/` (committed
    files) is not dated at all and gets a warning; charts drawn by cardkit (`result.chart`) are redrawn from the data on every
    render and need no test. The freshness record covers the models' inputs, not a hand edit of a `sim/*.json`.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "tools"))

import freshness as FR  # noqa: E402
from . import ltraw  # noqa: E402


def _rel(p: Path) -> str:
    try:
        return Path(p).resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return str(p)


def _stored_runs(adir: Path) -> dict[str, Path]:
    return {p.stem: p for p in sorted((adir / "build").glob("**/out_*/*.raw"))}


def _git(*args: str) -> str | None:
    try:
        r = subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def _dirty_paths(rels: list[str]) -> set[str] | None:
    """The repository-relative paths among `rels` that are modified, added, renamed or untracked in git (None when git cannot
    say). Read from `status --porcelain -z`, so a path with a space or a rename (`R  new\\0old`) is read correctly."""
    txt = _git("status", "--porcelain", "-z", "--", *rels)
    if txt is None:
        return None
    out: set[str] = set()
    parts = txt.split("\0")
    i = 0
    while i < len(parts):
        e = parts[i]
        i += 1
        if len(e) < 4:
            continue
        out.add(e[3:])
        if e[0] in "RC" or e[1] in "RC":          # a rename or copy lists its source as the next entry
            if i < len(parts):
                out.add(parts[i])
            i += 1
    return out


_TIMES: dict[tuple[str, int, int], float | None] = {}


def _data_times(files: list[Path]) -> dict[Path, tuple[float, float | None]]:
    """{file: (mtime, changed)}: `changed` is when the content last changed according to git (its last commit), or None when
    the file is untracked or differs from HEAD (then only the mtime speaks) or git is not available. The git answer is cached
    per (file, mtime, size) for the process, so a figure check does not run `git log` again for every file of every figure."""
    out: dict[Path, tuple[float, float | None]] = {}
    keys = {}
    for f in files:
        st = f.stat()
        keys[f] = (_rel(f), st.st_mtime_ns, st.st_size)
    todo = [f for f in files if keys[f] not in _TIMES]
    if todo:
        dirty = _dirty_paths([keys[f][0] for f in todo])
        for f in todo:
            ct = None
            if dirty is not None and keys[f][0] not in dirty:
                t = _git("log", "-1", "--format=%ct", "--", keys[f][0])
                ct = float(t) if t and t.strip() else None
            _TIMES[keys[f]] = ct
    for f in files:
        out[f] = (f.stat().st_mtime, _TIMES[keys[f]])
    return out


def data_sources(adir: Path) -> list[Path]:
    """The data files a figure is drawn from: those the analysis's freshness.yaml lists under `data:` (any suffix, any folder),
    else every `sim/*.json`. The domain's own hand-over (`_shared/handover/*.yaml`) is an output written after the figures
    (and rewritten by a commit or a rebuild with the same content), not data a figure is drawn from, so it is left out; the
    freshness record still hashes it."""
    cfg = FR._cfg(adir) if (Path(adir) / FR.FRESHNESS).is_file() else None
    files = FR.data_files(Path(adir), cfg) if cfg else []
    files = [f for f in files if Path(f).resolve().parent.name != "handover"]
    return files or sorted((Path(adir) / "sim").glob("*.json"))


def newer_data(files: list[Path], image_mtime: float) -> Path | None:
    """A data file the figure predates, else None. A file counts when its mtime is newer than the figure's and its content is
    newer too: modified or untracked in git, or committed after the figure was made. A file rewritten with the same bytes (a
    cache, a test run) and committed before the figure therefore does not count."""
    for f, (mt, ct) in sorted(_data_times(files).items(), key=lambda kv: -kv[1][0]):
        if mt > image_mtime and (ct is None or ct > image_mtime):
            return f
    return None


def _figures(bundle: dict) -> list[tuple[str, Path, str]]:
    """(where, file, rebuild command) of every figure file the cards use that cardkit does not draw itself."""
    out = []
    for c in bundle["cards"]:
        cmd = next((x for x in reversed(c["commands"]) if "plots" in x or "figures" in x), None) or (c["commands"][-1] if c["commands"] else "")
        if c["result_figure"] and not c.get("result_chart") and not c.get("result_em"):   # an em figure is drawn at build time
            out.append((f"card '{c['id']}' result.figure", Path(c["result_figure"]), cmd))
        for k in ("visual", "visual2"):
            v = c.get(k)
            if v and v.get("type") in ("image", "kicad") and v.get("file"):
                out.append((f"card '{c['id']}' {k}", Path(v["file"]), cmd))
    ctx = bundle.get("context") or {}
    if ctx.get("system_figure"):
        out.append(("context.system_figure", Path(ctx["system_figure"]), ""))
    return out


def _rebuild_command(adir: Path, bundle: dict, cards: list[str]) -> str:
    """The command that rebuilds the derived (gitignored) files of an analysis: a figures or plots command of the cards that read
    them, else the analysis's figures.py, else the freshness record's rerun command."""
    for c in bundle["cards"]:
        if f"card '{c['id']}'" in cards:
            cmd = next((x for x in reversed(c["commands"]) if "plots" in x or "figures" in x), None)
            if cmd:
                return cmd
    if (adir / "figures.py").is_file():
        return f"./run python3 {_rel(adir)}/figures.py"
    return FR.rerun_command(adir)


def data_coverage(bundle: dict, has_record: bool, data_ok: bool, strict: bool = False) -> tuple[list[str], list[str]]:
    """(errors, warnings) about the data files the manifest reads (`bundle['data_reads']`: {file: {kind: [cards]}}).

      * A tracked data file (a `sim/*.json`, a YAML, a CSV outside `build/`) must be covered by the analysis's freshness record:
        listed under `data:` (a file the models write) or under `inputs:` (what they are computed from). Otherwise the cards show
        numbers that no hash ties to the models: a warning, an error with `strict`.
      * A derived file in the gitignored `build/` (`facts.json`, a table CSV) is dated like a figure: it must not be older than the
        `sim/*.json` it derives from (an error naming the rebuild command). A table CSV or chart CSV read from `build/` is also a
        warning: it is the old report flow's model of the numbers, not the survey data, so a card may disagree with its verdict."""
    errs: list[str] = []
    warns: list[str] = []
    adir = Path(bundle["analysis_dir"])
    cfg = FR._cfg(adir) if has_record else None
    covered: set[Path] = set()
    if cfg:
        covered = set(FR.data_files(adir, cfg)) | set(FR.input_files(adir, cfg))
    build = (adir / "build").resolve()
    sim_json = data_sources(adir)
    for fname, kinds in sorted(bundle.get("data_reads", {}).items()):
        f = Path(fname).resolve()
        cards = sorted({c for v in kinds.values() for c in v})
        who = ", ".join(cards)
        if build in f.parents:
            if "csv" in kinds:
                warns.append(f"{_rel(f)} is a table read from build/ (derived by the old report flow, not the survey data) by {who}; "
                             f"build the table from sim/ data or coverage rows so one model feeds the card")
            if f.is_file() and has_record and data_ok and sim_json:
                newer = newer_data(sim_json, f.stat().st_mtime)
                if newer is not None:
                    errs.append(f"{_rel(f)} (read by {who}) is older than {_rel(newer)}; rebuild it with "
                                f"`{_rebuild_command(adir, bundle, cards)}`")
            continue
        if not has_record or f in covered:
            continue
        inside = [b for b in (adir.resolve(), REPO_ROOT) if b in f.parents]
        if not inside or (inside[0] == REPO_ROOT and "datasheets" in f.relative_to(REPO_ROOT).parts[:1]):
            continue
        msg = (f"data file {_rel(f)} read by {who} is not covered by {FR.FRESHNESS}: list it under `data:` (a model writes it) "
               f"or `inputs:` (it feeds the models), and rewrite the record")
        (errs if strict else warns).append(msg)
    return errs, warns


def freshness(bundle: dict) -> tuple[list[str], list[str]]:
    """(errors, warnings) of the stale-data checks for a loaded bundle."""
    errs: list[str] = []
    warns: list[str] = []
    adir = Path(bundle["analysis_dir"])
    has_record = (adir / FR.FRESHNESS).is_file()
    data_ok = False
    if not has_record:
        warns.append(f"{_rel(adir)} has no {FR.FRESHNESS}: its data is not tied to the models that compute it, so staleness is not checked")
    else:
        probs = FR.problems(adir)
        errs += [f"stale data: {p}" for p in probs]
        data_ok = not probs

    e2, w2 = data_coverage(bundle, has_record, data_ok, bool(bundle.get("strict_freshness")))
    errs += e2
    warns += w2

    # stored runs against their committed circuits
    for c in bundle["cards"]:
        for pn in (c.get("result_chart") or {}).get("panels", []):
            raw = pn.get("raw") or {}
            if raw.get("state") == "unchecked":
                warns.append(f"card '{c['id']}': stored run {raw.get('file')} is not verified: {raw.get('message')}")
            elif raw.get("state") == "mismatch":
                errs.append(f"card '{c['id']}': {raw.get('message')}")
    runs = _stored_runs(adir)
    seen: set[str] = set()
    shown: list[tuple[str, Path]] = []
    for c in bundle["cards"]:
        for k in ("visual", "visual2"):
            v = c.get(k)
            if v and v.get("type") == "asc" and v.get("file"):
                shown.append((f"card '{c['id']}' {k}", Path(v["file"])))
        for np_ in c.get("netlist_paths", []):
            shown.append((f"card '{c['id']}' netlist", Path(np_)))
    for where, f in shown:
        stem = f.stem
        if stem in runs and (where, stem) not in seen:
            seen.add((where, stem))
            state, msg = ltraw.check_against_cir(runs[stem], f.with_suffix(".cir"))
            if state == "mismatch":
                errs.append(f"{where}: {f.name} is shown, but " + msg)

    # figures against the data they are drawn from
    sim_json = data_sources(adir)
    build = (adir / "build").resolve()
    for where, f, cmd in _figures(bundle):
        f = f.resolve()
        if not f.is_file():
            continue
        if build not in f.parents:
            warns.append(f"{where}: {_rel(f)} is outside {_rel(build)}/, so its age is not checked")
            continue
        newer = newer_data(sim_json, f.stat().st_mtime) if (has_record and data_ok and sim_json) else None
        if newer is not None:
            rebuild = cmd or FR.rerun_command(adir)
            errs.append(f"{where}: {_rel(f)} is older than {_rel(newer)}; rebuild it with `{rebuild}`")
    return errs, warns
