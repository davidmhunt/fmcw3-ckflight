#!/usr/bin/env python3
"""Start a new analysis folder from the shared kit (ana-13 step 5).

    ./run python3 tools/new_analysis.py 34 adc_2rx            writes analysis/34_adc_2rx/ and tests/test_adc_2rx.py
    ./run python3 tools/new_analysis.py 34 adc_2rx --dry-run  lists what it would write
    ./run python3 tools/new_analysis.py 34 adc_2rx --out DIR  puts the folder under DIR (default: analysis/)

The folder holds:

    run.py          the driver (tools/analysis_kit.py): models in order, --from, --set, --whatif, --check, --show, --help
    review.yaml     the review data of the deck (tools/deckkit.py), every section with a comment per field
    README.md       the runbook, from analysis/RUNBOOK_TEMPLATE.md (six sections and "What if"), NN_name filled in
    freshness.yaml  what the data is computed from (tools/freshness.py, tools/build_report.py)

and `tests/test_<name>.py` has the stubs every analysis owes: the netlist dependency (a refdes, value or net the model relies on
must be in the netlist export) and the second method (each headline against a calculation that is not the model's own).
Nothing is overwritten: an existing folder or test file stops the run.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "analysis" / "RUNBOOK_TEMPLATE.md"

RUN_PY = '''"""One command for the whole {folder} analysis: its models in order, the loop between them iterated, nothing written by --check.

    ./run --native python3 analysis/{folder}/run.py [--from NAME] [--check] [--show] [--set NAME=VALUE ...] [--whatif LABEL]

The order (each model reads the files of the ones before it): write it here, one line per model, and the loop if there is one.

No flag     run every model, writing the committed data, and print each model's table.
--check     run every model's own `--check` (build in memory, compare with the committed files); writes nothing.
--show      the tables of the committed state, nothing written.
--from N    skip the models before N.
--set N=V   a what-if (tools/whatif.py): the models that own the input N run alone in `build/whatif/<tag>/` and print what changes
            beside the committed result; the committed data is untouched. A netlist value is set by refdes (`--set R12=20k`).
            `--whatif LABEL` keeps the scratch folder as `build/whatif/LABEL/`.

A whole run (no --from, no --set) also writes `freshness.sha256.json` (the inputs freshness.yaml names).
"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import analysis_kit  # noqa: E402

PRE = []         # models run once, first: names of NAME.py files in this folder
LOOP = []        # models that feed each other, repeated until LOOP_FILES stop changing
POST = []        # models that read the files of the ones before, once
LOOP_FILES = []  # paths under HERE
OWNS = {{}}        # {{model: {{input names a --set may change}}}}: every target, load, ambient or part value, each owned by one model

DRIVER = analysis_kit.Driver(HERE, __doc__, pre=PRE, loop=LOOP, post=POST, loop_files=LOOP_FILES, owns=OWNS, max_iter=6,
                             show_always=True)

if __name__ == "__main__":
    sys.exit(DRIVER.main())
'''

FRESHNESS = """# Read by tools/build_report.py before it builds: the report and deck are not built from data older than what computes it.
#
# data:    the files the models write (the committed results the report and deck read)
# inputs:  what they are computed from: the model sources, the datasheet constants, the targets and limits, the committed outputs of
#          other analyses, the vendor files. The schematic is not listed: the netlist test and each model's --check catch a change.
# check:   every model in memory, its own checks, and a comparison with the committed files; writes nothing.
#          The fix for a stale answer is the one command `./run --native python3 analysis/{folder}/run.py`, which rewrites the files.
data: []
inputs:
  - ../targets/*.yaml
  - ../../tools/limits.py
  - ../../tools/targets.py
check: python3 analysis/{folder}/run.py --check
"""

REVIEW = '''# The review data of the {folder} deck (tools/deckkit.py builds deck.yaml from it, in the order of docs/design-review-decks.md).
# Words and references to facts only. A number in prose is a {{fact}} (facts come from build/facts.json, written by this analysis's
# facts step); a literal number is a constant under `facts:` or a phrase under `allow:` with its reason. A status is never typed:
# it is derived from each check's result, limit and rule. Fill every section; delete the comments you have answered.
title: "TITLE of the analysis: what it decides"          # the title slide
board: 2-RX                                                # the board (the 1-RX is shelved)
kicad: kicad                                               # the project the netlist and pictures come from

status_rule: {{tight: 3, unit: dB}}                          # inside `tight` of a limit is Marginal; unit of the margins

facts: {{}}                                                 # constants with no fact: {{name: {{value: "51", source: "datasheet id, page"}}}}
allow: {{}}                                                 # phrases that keep a digit string: {{"pin 9": "the part's pin name"}}

purpose:
  title: "Purpose and scope of the REVIEW"                 # slide title
  covers: "What the analysis covers, with the corners in words and facts."
  not_covered: "What it does not cover, so nobody reads a gap as a pass."
  sources: "analysis/{folder} (runbook); docs/design-review-decks.md"   # the Sources line of the slide

how:                                                       # three steps: how it was checked
  steps:
    - {{head: "Read the board", lines: ["Parts and nets from the netlist", "Limits with their datasheet page"]}}
    - {{head: "Model", lines: ["The model and its equations", "Its anchor that is not the model"]}}
    - {{head: "Judge at the corners", lines: ["Typical, worst, worst with the local temperature"]}}
  sources: "analysis/{folder}/README.md"

system:                                                    # the system picture, with the findings coloured by status
  title: "the subsystem, its levels and findings"
  figure: system.png                                       # drawn by this analysis's figures step into build/
  width: 12.6
  bullet: "What the picture shows; the numbers are the rows of the bottom line (slide @@bottom@@)."
  sources: "the data files the figure reads"

corners:                                                   # the corner table: every varied parameter, its range, its source
  - {{parameter: "NAME", range: "LOW to HIGH, as facts", source: "datasheet, page", used_in: "checks that use it"}}
worst_combination: "which combination of the corners forms the worst case, and that it is found, not assumed"   # the combination that forms the worst case
corners_sources: "the data files"   # Sources line of the corner slide

anchors:                                                   # every headline compared with something that is not the model
  - {{model: "MODEL", anchor: "the upstream board, a vendor evaluation figure or a limiting case", how_close: "how near, as facts", settles: "the bench reading that settles it"}}
anchor_note: "What no anchor can show, and where the bring-up list names the reading."   # the note under the anchor table
anchor_sources: "the data files"   # Sources line of the anchor slide

evaluations:                                               # one Methods group per model, simulation or audit ("Method N: name")
  - key: method1                                           # reference as @@m.method1@@
    name: "Name"                                           # one or two words
    about: "what it computes, one line"
    question: "The question this evaluation answers."
    method: "What was done, in words."
    parts: "The refdes the model stands for (drawn highlighted in the picture)."
    inputs: "Where each input comes from (netlist, datasheet, target)."
    conditions: "The corners the evaluation runs at."
    limits: "The range of validity of the model."
    picture: {{file: method1_sch.png, caption: "The sheet it comes from", sch_crop: null}}   # sch_crop or board: what to draw
    sources: "files"
    diagram: {{figure: method1_model.png, title: "The circuit or calculation", bullets: ["what each part of the diagram stands for"]}}
    figures:                                               # result slides: a figure or a table each
      - {{title: "Result", figure: method1_result.png, bullets: ["the reading"]}}
    run:                                                   # how to run it and view the results
      - {{head: "Run it", cmd: "./run --native python3 analysis/{folder}/run.py --show", why: "prints the result table"}}
    test: {{head: "Check the headline", cmd: "./run uv run pytest tests/test_NAME.py -q", why: "against a second method"}}
    run_sources: "files"

checks:                                                    # one item slide per check; the status is derived
  - id: check1                                             # reference as @@check1@@
    item: "Item in words"
    requirement: "the requirement it checks (number from docs/requirements.md)"
    rule: margin                                           # margin | choice | unpublished | information
    title: "Slide title: the answer first"
    finding: "What was found."
    why: "What it costs the radar."
    result: {{typ: FACT, worst: FACT, worst_temp: FACT}}     # the three cases, as fact names
    limit: {{fact: FACT, type: min, unit: dB, kind: "the requirement | absolute maximum | recommended operating range", source: "where the limit is written"}}
    margin: {{uncertainty: FACT}}                           # a headline is not quoted finer than its uncertainty
    method: method1                                        # the evaluation key
    figure: check1.png
    caption: "caption"
    options: [{{text: "an option", cost: "what it costs"}}]
    recommendation: "what to do"
    sources: "files"
    bottom: {{title: "Row of the bottom line", number: "{{FACT}} dB", consequence: "what it means for the radar"}}

# the checks that meet their limits, one table slide (title, number of items, what depends on them, note, Sources line)
rest: {{title: "The rest meets its limits", number: "{{FACT}} items", dependents: "none", note: "each is a worst-case figure", sources: "files"}}

decisions_per: 6                                           # decisions per slide of the decision table
decisions:                                                 # what the user must decide
  - id: key
    check: check1
    question: "The decision, as a question."
    options: [{{text: "option", cost: "cost", consequence: "consequence"}}]
    recommendation: "your recommendation"
    gate: "what it blocks"
decisions_sources: "files"   # Sources line of the decision table

risks:                                                     # what the analysis cannot show: each is a row of docs/findings.md
  - {{item: "what cannot be shown", check: check1, owner: "who", closes: "the bench measurement or data that settles it"}}
risks_sources: "docs/findings.md"   # Sources line of the risk table

backup:                                                    # full tables and figures after the deck's How to reproduce
  - {{key: table1, title: "Full table", table: build/table1.csv, widths: [3, 3, 3], size: 11, sources: "files"}}
reproduce:                                                 # the commands of the runbook, in order
  - {{head: "Rebuild everything", cmd: "./run --native python3 analysis/{folder}/run.py", why: "writes the data"}}
  - {{head: "Build the deck", cmd: "./run tools/build_report.py analysis/{folder}", why: "report and deck"}}
reproduce_sources: "analysis/{folder}/README.md"   # Sources line of the How to reproduce slide
'''

TESTS = '''"""{folder}: the tests every analysis owes (stubs from tools/new_analysis.py: fill them and remove the skips).

1. The netlist dependency: every refdes, value and net the model relies on is read from the netlist export when the analysis builds,
   and this test fails when one is missing or differs from what the model expects.
2. A second method: each headline number is checked against a calculation written in the test (a hand calculation, a datasheet figure
   or a different method), never against the model's stored output or its own equation with its own constants.
"""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "analysis" / "{folder}"
sys.path.insert(0, str(ROOT / "tools"))

# {{refdes: {{"value": text, "mpn": text}}}}: what the model depends on (fill in; only the keys given are compared)
EXPECTED = {{}}
# the nets the model depends on: {{net name: [(refdes, pin), ...]}} (each pin is on that net)
EXPECTED_NETS = {{}}


def _netlist():
    spec = importlib.util.spec_from_file_location("netlist", ROOT / "analysis" / "31_power" / "netlist.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.read()


@pytest.mark.skip(reason="stub: list the refdes, values and nets the model depends on in EXPECTED and EXPECTED_NETS")
def test_the_model_depends_on_the_netlist_and_fails_when_it_differs():
    nl = _netlist()
    for ref, want in EXPECTED.items():
        assert ref in nl.comps, f"{{ref}} is not in the netlist export"
        for key, val in want.items():
            assert nl.comps[ref][key] == val, f"{{ref}} {{key}}: netlist {{nl.comps[ref][key]!r}}, model expects {{val!r}}"
    for net, pins in EXPECTED_NETS.items():
        assert net in nl.nets, f"net {{net}} is not in the netlist export"
        for ref, pin in pins:
            assert (ref, pin) in nl.nets[net], f"{{ref}} pin {{pin}} is not on {{net}}"


@pytest.mark.skip(reason="stub: one test per headline number, against a hand calculation or a datasheet figure")
def test_headline_against_a_second_method():
    # headline = <read the committed result of the model>
    # second   = <calculate it here, with constants read from the one source of the datasheet constants>
    # assert headline == pytest.approx(second, rel=...)
    raise NotImplementedError


@pytest.mark.skip(reason="stub: a model input never comes from a stored output of the model itself")
def test_no_input_is_typed_into_the_model():
    # search the model sources for the literals of the ambient, part values and constants that are read from the targets,
    # the netlist or the datasheet table (see tests/test_power_constants.py)
    assert FOLDER.is_dir()
'''


def files(nn: str, name: str) -> dict[str, str]:
    """Relative path (from the repo root, under analysis/ or tests/) -> content."""
    folder = f"{nn}_{name}"
    readme = TEMPLATE.read_text().replace("NN_name", folder)
    return {
        f"analysis/{folder}/run.py": RUN_PY.format(folder=folder),
        f"analysis/{folder}/review.yaml": REVIEW.format(folder=folder),
        f"analysis/{folder}/README.md": readme,
        f"analysis/{folder}/freshness.yaml": FRESHNESS.format(folder=folder),
        f"tests/test_{name}.py": TESTS.format(folder=folder),
    }


def scaffold(nn: str, name: str, out: Path | None = None, dry_run: bool = False) -> list[Path]:
    """Write the folder and the test file; refuse to overwrite. `out` is the directory that holds `analysis/` and `tests/`."""
    if not re.fullmatch(r"\d\d", nn):
        raise SystemExit(f"NN must be two digits, got {nn!r}")
    if not re.fullmatch(r"[a-z][a-z0-9_]*", name):
        raise SystemExit(f"name must be lower case letters, digits and underscores, got {name!r}")
    base = Path(out) if out else ROOT
    todo = {base / rel: text for rel, text in files(nn, name).items()}
    clash = [str(p) for p in todo if p.exists()]
    if clash:
        raise SystemExit("refusing to overwrite: " + ", ".join(clash))
    other = sorted(p.name for p in (base / "analysis").glob(f"{nn}_*") if p.is_dir()) if (base / "analysis").is_dir() else []
    if other:
        raise SystemExit(f"number {nn} is taken by analysis/{other[0]}")
    if not dry_run:
        for p, text in todo.items():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
    return list(todo)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("nn", help="the two-digit number of the analysis, for example 34")
    ap.add_argument("name", help="the short name, lower case with underscores, for example adc_2rx")
    ap.add_argument("--out", help="the directory that holds analysis/ and tests/ (default: the repository)")
    ap.add_argument("--dry-run", action="store_true", help="list the files and write nothing")
    a = ap.parse_args(argv)
    paths = scaffold(a.nn, a.name, a.out, a.dry_run)
    for p in paths:
        try:
            shown = p.relative_to(ROOT)
        except ValueError:
            shown = p
        print(("would write " if a.dry_run else "wrote ") + str(shown))
    if not a.dry_run:
        print(f"next: list the models in analysis/{a.nn}_{a.name}/run.py, fill review.yaml, and `./run uv run pytest tests/test_{a.name}.py -q`")
    return 0


if __name__ == "__main__":
    sys.exit(main())
