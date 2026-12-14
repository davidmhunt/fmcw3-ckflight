#!/usr/bin/env -S uv run --quiet
"""Turn an analysis folder into reports/NN_name.pdf and reports/NN_name.pptx.

usage: build_report.py <analysis dir> [--targets NAME] [--check] [--out DIR] [--no-template] [--allow-stale] [--no-model-check] [--deck-only] [--no-pdf]

An analysis with a `freshness.yaml` (data, inputs, check; ana-12 step 7) is built only from fresh data: an input whose sha256 differs from
the record written with the data (or a missing record), or a failing model check, stops the build and names what to rerun; --allow-stale builds anyway with STALE on the
title slide and the first page of the report. A deck template that is not in the clone (it is not committed) stops the build
with the path to put it at; --no-template draws the deck on the default layout instead.

An analysis whose deck.yaml has `archive: true` is written to <out>/archive/ (reports/archive/).
A deck.yaml with `template: <path>` (a pptx) is drawn on that file's title slide and its
"Body slide Type 1" layout, with the layouts of tools/deck_template.py (outline, summary,
figure, figure_pair, figure_bullets, table, followup; glance, method, outline_status and steps for
the parts-availability deck); without the key the deck is as before.
A slide with `targets: true` stands in for the standard design-targets slide; a top-level
`targets: false` in deck.yaml leaves the target slides out (the deck's own order is kept).

Runs <dir>/figures.py (cwd = the analysis dir, env FMCW_TARGETS = target set name), then
--deck-only: build only the .pptx (skips pandoc and LibreOffice) while iterating on slides; --no-pdf: skip only the
LibreOffice deck PDF. --check is unchanged.
A build also writes reports/NN_name.build.json (commit, dirty flag, freshness, UTC date); build_all.py --check lists built
reports older than the last commit of their analysis.
--check: validates deck.yaml and writeup.md references and text fit, builds nothing and leaves every tracked file as it was
(figures.py rewrites deck.yaml; --check restores the committed copy and fails when an analysis with a review.yaml, or whose
figures.py writes deck.yaml itself (31, 32), has a deck.yaml that is behind it);
otherwise: builds the PDF with pandoc, the deck with python-pptx and the deck as a PDF
(reports/NN_name_ppt.pdf) with LibreOffice Impress headless. A targets slide (design targets
first) follows the title slide of every deck. Run through ./run so pandoc, LaTeX and
LibreOffice are available.
"""
from __future__ import annotations

import argparse
import csv
import datetime
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import deck_template as dt  # noqa: E402
import freshness as fr  # noqa: E402
import targets as tg  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
_LINK = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)[^)]*\)")


def run_figures(adir: Path, targets: str) -> None:
    script = adir / "figures.py"
    if not script.is_file():
        raise SystemExit(f"error: {script} not found")
    env = dict(os.environ, FMCW_TARGETS=targets)
    r = subprocess.run([sys.executable, str(script)], cwd=adir, env=env)
    if r.returncode:
        raise SystemExit(f"error: figures.py failed ({r.returncode})")


def figures_write_deck(adir: Path) -> bool:
    """True when the analysis's figures.py writes its own deck.yaml (analyses 31 and 32), so --check can compare the committed
    deck with the generated one."""
    script = adir / "figures.py"
    return script.is_file() and bool(re.search(r"deck\.yaml[\"']\)\.write_text", script.read_text()))


def load_deck(adir: Path) -> list[dict]:
    p = adir / "deck.yaml"
    if not p.is_file():
        raise SystemExit(f"error: {p} not found")
    data = yaml.safe_load(p.read_text()) or {}
    slides = data.get("slides") if isinstance(data, dict) else None
    if not isinstance(slides, list) or not slides:
        raise SystemExit(f"error: {p} has no 'slides' list")
    return slides


def is_archived(adir: Path) -> bool:
    """True when deck.yaml has `archive: true`: the built files go to <out>/archive/."""
    p = adir / "deck.yaml"
    data = yaml.safe_load(p.read_text()) if p.is_file() else None
    return bool(isinstance(data, dict) and data.get("archive") is True)


def output_dir(adir: Path, out: Path) -> Path:
    return out / "archive" if is_archived(adir) else out


def load_template(adir: Path) -> Path | None:
    """The pptx named by `template:` in deck.yaml (relative to the analysis folder, then to the
    repo root), or None for a deck drawn on the default template."""
    p = adir / "deck.yaml"
    data = yaml.safe_load(p.read_text()) if p.is_file() else None
    ref = data.get("template") if isinstance(data, dict) else None
    if not ref:
        return None
    for cand in (adir / str(ref), REPO / str(ref)):
        if cand.is_file():
            return cand.resolve()
    raise SystemExit(
        f"error: the deck template {ref} (named by `template:` in {adir.name}/deck.yaml) is not in this clone.\n"
        f"  It is the group's slide template, a file that is not committed (reports/templates/ is untracked). What to do:\n"
        f"    1. copy the template to {REPO / str(ref)} (ask the user for it; it is also listed in docs/user-fetch.md), or\n"
        f"    2. build on the plain default layout: add --no-template (the deck is then not in the group's style).")


# ------------------------------------------------------------------------------------------------ freshness (ana-12 step 7)
FRESHNESS = fr.FRESHNESS


def freshness_problems(adir: Path, run_check: bool = True) -> list[str]:
    """Why the committed data of an analysis may not be what its models give now. `<adir>/freshness.yaml` names

        data:    globs (relative to the analysis folder) of the files the models write
        inputs:  globs of what they are computed from (the model sources, the schematic, the targets)
        check:   a command (run from the repository root) that rebuilds in memory and compares: it fails when a model's
                 own check fails or a data file differs from what its model computes now

    The data is stale when the sha256 of an input differs from the record `freshness.sha256.json` written with the data, or the
    record is missing (tools/freshness.py; file dates are not compared). A failing check is stale or wrong data. No file: no check."""
    f = adir / FRESHNESS
    if not f.is_file():
        return []
    cfg = yaml.safe_load(f.read_text()) or {}
    out: list[str] = fr.problems(adir, REPO)
    cmd = cfg.get("check")
    if run_check and cmd:
        argv = [sys.executable if a == "python3" else a for a in shlex.split(cmd)]
        r = subprocess.run(argv, cwd=REPO, capture_output=True, text=True)
        if r.returncode:
            tail = "\n".join((r.stdout + r.stderr).strip().splitlines()[-6:])
            out.append(f"model check failed (`{cmd}`, exit {r.returncode}):\n{tail}")
    return out


def check_deck(slides: list[dict], build: Path, template: Path | None = None) -> list[str]:
    """Problems with a slide list: bad layout, missing figure/table, text overflow. With a
    template the deck is drawn in memory on it and the problems of that drawing are returned."""
    if template is not None:
        return dt.template_problems(template, slides, build)
    errs: list[str] = []
    for i, s in enumerate(slides, 1):
        where = f"slide {i} ({s.get('title', '?')!r})"
        layout = s.get("layout")
        if layout not in dt.LAYOUTS:
            errs.append(f"{where}: layout {layout!r} not one of {', '.join(dt.LAYOUTS)}")
            continue
        if not s.get("title"):
            errs.append(f"{where}: missing title")
        for key in ("figure", "table"):
            if layout == key:
                ref = s.get(key)
                if not ref:
                    errs.append(f"{where}: layout {key} needs a '{key}' entry")
                elif not (build / ref).is_file():
                    errs.append(f"{where}: missing {key} build/{ref}")
                elif key == "table":
                    errs += [f"{where}: {m}" for m in dt.table_problems(dt.read_csv(build / ref))]
        errs += [f"{where}: {m}" for m in dt.overflow_problems(s)]
    return errs


def check_report(adir: Path, ts: dict | None = None) -> list[str]:
    """Problems in writeup.md: unresolved local links/images and unresolved placeholders."""
    p = adir / "writeup.md"
    if not p.is_file():
        return [f"{p} not found"]
    text = p.read_text()
    errs = []
    for m in _LINK.finditer(text):
        ref = m.group(1)
        if re.match(r"^(https?:|mailto:|#)", ref):
            continue
        if not (adir / ref).exists():
            errs.append(f"writeup.md: unresolved reference {ref}")
    try:
        expand_report(text, adir / "build", ts or {"name": "?"})
    except ValueError as e:
        errs.append(f"writeup.md: {e}")
    return errs


def _csv_table(path: Path) -> str:
    with open(path, newline="") as f:
        rows = list(csv.reader(f))
    esc = lambda c: c.replace("|", "\\|")  # noqa: E731
    out = ["| " + " | ".join(esc(c) for c in rows[0]) + " |",
           "|" + "|".join("---" for _ in rows[0]) + "|"]
    out += ["| " + " | ".join(esc(c) for c in r) + " |" for r in rows[1:]]
    return "\n".join(out)


_PLACEHOLDER = re.compile(r"\{\{\s*([a-z_]+)(?::([^}\s]+))?\s*\}\}")


def expand_report(text: str, build: Path, ts: dict) -> str:
    """Replace placeholders in writeup.md with generated content, so nothing is typed by hand.

    {{targets}}      the target set used (name, status count, value table), from --targets
    {{table:F.csv}}  build/F.csv as a markdown table
    {{fact:KEY}}     KEY from build/facts.json (written by figures.py)
    """
    def sub(m: re.Match) -> str:
        kind, arg = m.group(1), m.group(2)
        if kind == "targets":
            return (f"Target set used: {tg.describe(ts)}. Design targets first, then performance "
                    f"targets; range resolution is derived, not set.\n\n{tg.format_table(ts)}"
                    if ts.get("design") else "")
        if kind == "table" and arg:
            f = build / arg
            if not f.is_file():
                raise ValueError(f"missing table build/{arg}")
            return _csv_table(f)
        if kind == "fact" and arg:
            f = build / "facts.json"
            facts = json.loads(f.read_text()) if f.is_file() else {}
            if arg not in facts:
                raise ValueError(f"unknown fact {arg!r} (build/facts.json)")
            return str(facts[arg])
        raise ValueError(f"bad placeholder {m.group(0)}")
    return _PLACEHOLDER.sub(sub, text)


def build_pdf(adir: Path, out: Path, ts: dict, stamp: str = "") -> None:
    if not shutil.which("pandoc"):
        raise SystemExit("error: pandoc not found (run through ./run)")
    expanded = adir / "build" / "writeup.expanded.md"
    banner = f"**STALE: {stamp}**\n\n" if stamp else ""
    expanded.write_text(banner + expand_report((adir / "writeup.md").read_text(), adir / "build", ts))
    subprocess.run(
        ["pandoc", str(expanded.relative_to(adir)), "-o", str(out), "--resource-path", str(adir),
         "-V", "geometry:margin=2.2cm"],
        cwd=adir, check=True)


def build_pptx(slides: list[dict], build: Path, out: Path, template: Path | None = None) -> None:
    if template is not None:
        dt.draw_template_deck(template, slides, build).prs.save(str(out))
        return
    prs = dt.new_presentation()
    for s in slides:
        dt.add_slide(prs, s, build)
    prs.save(str(out))


TARGETS_CSV = "targets_design.csv"
PERF_CSV = "targets_performance.csv"


def wants_targets(adir: Path) -> bool:
    """False when deck.yaml has a top-level `targets: false` (a deck whose layout is fixed and
    has no target slides, such as the parts-availability deck)."""
    p = adir / "deck.yaml"
    data = yaml.safe_load(p.read_text()) if p.is_file() else None
    return not (isinstance(data, dict) and data.get("targets") is False)


def _table_pages(rows: list[list[str]]) -> list[list[list[str]]]:
    """Split a table (header first) into pages that each fit the table layout, header repeated."""
    spec = dt.SPECS["table"]
    head, body = rows[0], rows[1:]
    col_w = spec.body_box.width / len(head)
    cost = lambda r: max(dt.estimate_height_in([c], col_w, spec.body_pt) for c in r) + 0.05  # noqa: E731
    pages, cur, used = [], [], cost(head)
    for r in body:
        c = cost(r)
        if cur and used + c > spec.body_box.height:
            pages.append([head] + cur)
            cur, used = [], cost(head)
        cur.append(r)
        used += c
    pages.append([head] + cur)
    return pages


ALL_CSV = "targets_all.csv"


def with_targets_slide(slides: list[dict], build: Path, ts: dict, enabled: bool = True,
                       template: bool = False) -> list[dict]:
    """Write the target tables into build/ and put a design-targets slide (with the derived
    quantities and the range resolution), then a performance-targets slide if the set has any,
    right after the title slide, so the design targets are printed first in every deck. With
    enabled=False the slides are returned as they are.

    A deck drawn on a template (template=True) gets one table slide holding all groups, design
    first, which the template renderer splits over as many slides as it needs. A plain deck gets
    its design table cut into pages that fit the plain table layout, then the performance slide."""
    if not enabled:
        return slides
    build.mkdir(exist_ok=True)
    for name, groups in ((TARGETS_CSV, ("design", "derived")), (PERF_CSV, ("performance",)),
                         (ALL_CSV, ("design", "performance", "derived"))):
        with open(build / name, "w", newline="") as f:
            csv.writer(f).writerows(tg.rows(ts, groups))
    if any(s.get("table") == TARGETS_CSV or s.get("targets") for s in slides):
        return slides
    at = 1 if slides and slides[0].get("layout") == "title" else 0
    if template:
        one = {"layout": "table", "title": f"Design targets: {ts['name']}", "table": ALL_CSV, "size": 10.5,
               "widths": [1.2, 3.0, 2.4, 0.9, 5.1], "bold_first": False,
               "note": f"{tg.describe(ts)}. Design group first, then the performance group (the user's link budget and "
                       "the chirp, open: placeholders), then the derived values; range resolution is derived from the bandwidth."}
        return slides[:at] + [one] + slides[at:]
    pages = _table_pages(tg.rows(ts, ("design", "derived")))
    new = []
    for i, page in enumerate(pages, 1):
        name = TARGETS_CSV if len(pages) == 1 else f"targets_design_{i}.csv"
        if len(pages) > 1:
            with open(build / name, "w", newline="") as f:
                csv.writer(f).writerows(page)
        new.append({"layout": "table", "title": f"Design targets: {ts['name']}" + (f" ({i} of {len(pages)})" if len(pages) > 1 else ""),
                    "table": name,
                    "note": f"{tg.describe(ts)}. Range resolution is derived from the bandwidth, not set."})
    if ts.get("performance"):
        new.append({"layout": "table", "title": f"Performance targets: {ts['name']}", "table": PERF_CSV,
                    "note": "The user's link-budget items and the chirp (open: placeholders), printed after the design targets."})
    return slides[:at] + new + slides[at:]


def soffice_bin() -> str | None:
    return shutil.which("soffice") or shutil.which("libreoffice")


def build_deck_pdf(pptx: Path, out: Path) -> None:
    """Export the deck to a PDF with LibreOffice Impress headless (out = reports/NN_name_ppt.pdf)."""
    exe = soffice_bin()
    if not exe:
        raise SystemExit("error: soffice not found (LibreOffice Impress; run through ./run)")
    with tempfile.TemporaryDirectory() as tmp:
        tmp_p = Path(tmp)
        r = subprocess.run(
            [exe, f"-env:UserInstallation={(tmp_p / 'profile').as_uri()}", "--headless",
             "--convert-to", "pdf", "--outdir", str(tmp_p), str(pptx)],
            capture_output=True, text=True)
        produced = tmp_p / (pptx.stem + ".pdf")
        if r.returncode or not produced.is_file():
            raise SystemExit(f"error: LibreOffice export failed ({r.returncode}): {r.stderr.strip()}")
        shutil.move(str(produced), str(out))


def _git(*args: str) -> str:
    r = subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def write_stamp(adir: Path, out: Path, stale: list[str], allow_stale: bool) -> Path:
    """reports/NN_name.build.json beside the built files (gitignored like them): the commit the report was built at, whether the
    working tree had uncommitted changes in the analysis or tools, the state of its data (fresh / stale and the reason) and the UTC
    date. tools/build_all.py --check lists a built report older than the last commit of its analysis."""
    scope = [str(adir.relative_to(REPO)) if adir.is_relative_to(REPO) else str(adir), "tools"]
    if not (adir / FRESHNESS).is_file():
        freshness = "no freshness.yaml"
    elif stale:
        freshness = "stale (built with --allow-stale): " + "; ".join(s.splitlines()[0] for s in stale)
    else:
        freshness = "fresh"
    stamp = {"analysis": adir.name, "commit": _git("rev-parse", "HEAD"),
             "dirty": bool(_git("status", "--porcelain", "--untracked-files=no", "--", *scope)),
             "freshness": freshness,
             "built_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    p = out / f"{adir.name}.build.json"
    p.write_text(json.dumps(stamp, indent=1) + "\n")
    return p


def stamp_problem(adir: Path, out: Path) -> str:
    """Why the built report of an analysis is older than its sources ('' when current or not built): the stamp is missing, was
    built from a dirty tree, or the last commit that touched the analysis folder is not in the history of the stamped commit."""
    built = [f for f in (out / f"{adir.name}.pptx", out / f"{adir.name}_ppt.pdf", out / f"{adir.name}.pdf") if f.is_file()]
    if not built:
        return ""
    stamp = out / f"{adir.name}.build.json"
    if not stamp.is_file():
        return "built before reports were stamped (no .build.json): rebuild"
    s = json.loads(stamp.read_text())
    rel = str(adir.relative_to(REPO)) if adir.is_relative_to(REPO) else str(adir)
    last = _git("log", "-1", "--format=%H", "--", rel)
    if not last or not s.get("commit"):
        return ""
    if subprocess.run(["git", "merge-base", "--is-ancestor", last, s["commit"]], cwd=REPO).returncode:
        return f"built at {s['commit'][:8]}, before the last commit of the analysis ({last[:8]}): rebuild"
    return ""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("analysis_dir")
    ap.add_argument("--targets", default="default", help="target set name (default: default)")
    ap.add_argument("--check", action="store_true", help="validate only, build nothing")
    ap.add_argument("--out", default=str(REPO / "reports"), help="output directory")
    ap.add_argument("--no-template", action="store_true", help="draw the deck on the default layout, not on the template named in deck.yaml")
    ap.add_argument("--allow-stale", action="store_true",
                    help="build even when an input differs from the record of the data or a model check fails, with STALE on the title slide and "
                         "the first page of the report (without it the build stops)")
    ap.add_argument("--no-model-check", action="store_true", help="skip the model check of freshness.yaml (the input hashes are still compared)")
    ap.add_argument("--deck-only", action="store_true",
                    help="build only reports/NN_name.pptx (no report PDF, no LibreOffice deck PDF); for iterating on slides")
    ap.add_argument("--no-pdf", action="store_true",
                    help="skip the LibreOffice export of the deck (NN_name_ppt.pdf); the report PDF and the pptx are built")
    a = ap.parse_args(argv)

    adir = Path(a.analysis_dir).resolve()
    if not adir.is_dir():
        raise SystemExit(f"error: {adir} is not a directory")
    try:
        ts = tg.load(a.targets)
    except tg.TargetError as e:
        raise SystemExit(f"error: {e}")
    print(f"using {tg.describe(ts)}")
    print(tg.format_table(ts))
    stale = freshness_problems(adir, not a.no_model_check)
    stamp = ""
    if stale:
        print("stale data:\n  " + "\n  ".join(stale), file=sys.stderr)
        if not a.allow_stale:
            print(f"build stopped: rerun the models of {adir.name} (its README names the one command; it rewrites the files), or "
                  f"pass --allow-stale to build with STALE stamped on the title slide and the report", file=sys.stderr)
            return 1
        stamp = "; ".join(s.splitlines()[0] for s in stale)
    deck_file = adir / "deck.yaml"
    committed = deck_file.read_bytes() if deck_file.is_file() else None
    behind = ""
    try:
        run_figures(adir, a.targets)
        fresh_slides = load_deck(adir)
        if a.check and committed is not None:
            # figures.py writes deck.yaml; --check must leave the tracked file as it was and say when it is behind
            if deck_file.read_bytes() != committed and (adir / "review.yaml").is_file():
                behind = (f"{adir.name}/deck.yaml is behind review.yaml (or tools/deckkit.py): run "
                          f"`./run --native python3 tools/deckkit.py {adir.relative_to(REPO) if adir.is_relative_to(REPO) else adir}` "
                          f"(or the analysis's figures.py) to regenerate it, and commit the result")
            elif deck_file.read_bytes() != committed and figures_write_deck(adir):
                behind = (f"{adir.name}/deck.yaml is behind its figures.py (which writes it): run "
                          f"`./run tools/build_report.py {adir.relative_to(REPO) if adir.is_relative_to(REPO) else adir}` "
                          f"to regenerate it, and commit the result")
    finally:
        if a.check and committed is not None and deck_file.read_bytes() != committed:
            deck_file.write_bytes(committed)
    build = adir / "build"
    template = None if a.no_template else load_template(adir)
    slides = with_targets_slide(fresh_slides, build, ts, wants_targets(adir), template is not None)
    if stamp:
        slides[0] = dict(slides[0], title="STALE: " + str(slides[0].get("title", "")))
    errs = check_deck(slides, build, template) + check_report(adir, ts)
    if behind:
        errs.append(behind)
    if a.check and not soffice_bin():
        errs.append("soffice not found: the deck PDF export needs LibreOffice Impress (run through ./run)")
    if errs:
        print("check failed:", file=sys.stderr)
        for e in errs:
            print(f"  {e}", file=sys.stderr)
        return 1
    if a.check:
        print(f"check ok: {adir.name} ({len(slides)} slides)")
        return 0
    out = output_dir(adir, Path(a.out))
    out.mkdir(parents=True, exist_ok=True)
    built = []
    if not a.deck_only:
        build_pdf(adir, out / f"{adir.name}.pdf", ts, stamp)
        built.append(out / f"{adir.name}.pdf")
    build_pptx(slides, build, out / f"{adir.name}.pptx", template)
    built.append(out / f"{adir.name}.pptx")
    if not (a.deck_only or a.no_pdf):
        build_deck_pdf(out / f"{adir.name}.pptx", out / f"{adir.name}_ppt.pdf")
        built.append(out / f"{adir.name}_ppt.pdf")
    built.append(write_stamp(adir, out, stale, a.allow_stale))
    print("built " + ", ".join(str(b) for b in built))
    return 0


if __name__ == "__main__":
    sys.exit(main())
