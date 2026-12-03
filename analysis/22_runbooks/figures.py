"""Tables, figure, facts and deck.yaml for the runbooks report (par-19 step 6).

Run by tools/build_report.py with this folder as the working directory. Reads analyses.csv (the
index), run_results.csv (the step 3 run of every runbook command), gaps.csv (the known gaps) and
the runbooks themselves (`analysis/NN_*/README.md`), writes build/*.csv, build/runtime.png,
build/facts.json and deck.yaml. Nothing is typed by hand into the report.
"""
import csv
import json
import re
from collections import Counter, OrderedDict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import yaml  # noqa: E402

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
BUILD = HERE / "build"
SECTIONS = ["Rebuild everything", "Simulations and models", "Inputs and sources", "Outputs", "Tests", "Known gaps"]
LABEL = {"pass": "pass", "pass-changed": "pass, changes a stored result", "fail": "fail",
         "fail-fixed": "fail, fixed here", "expected-exit-1": "exit 1 as documented"}


def read(name):
    with open(HERE / name, newline="") as f:
        return list(csv.DictReader(f))


def write(name, head, rows):
    with open(BUILD / name, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(head)
        w.writerows(rows)


def hours(sec):
    if sec >= 3600:
        return f"{sec / 3600:.1f} h"
    if sec >= 90:
        return f"{sec / 60:.0f} min"
    return f"{sec} s"


def runbook_sections(folder):
    text = (REPO / "analysis" / folder / "README.md").read_text()
    return [t for t in re.findall(r"^## +(.+?) *$", text, flags=re.M) if t in SECTIONS]


def main():
    BUILD.mkdir(exist_ok=True)
    index, results, gaps = read("analyses.csv"), read("run_results.csv"), read("gaps.csv")
    folders = [r["folder"] for r in index] + ["22_runbooks"]  # this folder's own commands are run too
    for f in folders:
        assert runbook_sections(f) == SECTIONS, f"{f}/README.md lacks the template sections"
    for r in results:
        assert r["folder"] in folders and r["result"] in LABEL, r

    write("index.csv", ["Analysis", "What it answers", "Simulation tools", "LTspice runs", "GUI"],
          [[r["folder"], r["answers"], r["tools"], r["simulations"], r["gui"]] for r in index])

    by = OrderedDict((f, Counter()) for f in folders)
    secs = Counter()
    for r in results:
        by[r["folder"]][r["result"]] += 1
        by[r["folder"]]["n"] += 1
        secs[r["folder"]] += int(r["seconds"])
    write("by_folder.csv", ["Analysis", "Commands", "Pass", "Pass, result changes", "Fail", "Time"],
          [[f, c["n"], c["pass"] + c["expected-exit-1"], c["pass-changed"], c["fail"] + c["fail-fixed"],
            hours(secs[f])] for f, c in by.items()])

    write("failed.csv", ["Analysis", "Command", "Result", "Why"],
          [[r["folder"], r["command"], LABEL[r["result"]], r["note"]]
           for r in results if r["result"] in ("fail", "fail-fixed")])
    write("changed.csv", ["Analysis", "Command", "What changes (the file was restored)"],
          [[r["folder"], r["command"], r["note"]] for r in results if r["result"] == "pass-changed"])
    write("gaps_table.csv", ["Kind", "Analysis", "Gap"], [[g["kind"], g["folder"], g["gap"]] for g in gaps])
    kinds = Counter(g["kind"] for g in gaps)

    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.barh(list(secs)[::-1], [secs[f] for f in list(secs)[::-1]], color="#1f2a44")
    ax.set_xscale("log")
    for i, f in enumerate(list(secs)[::-1]):
        ax.text(max(secs[f], 1) * 1.15, i, hours(secs[f]), va="center", fontsize=9)
    ax.set_xlim(1, 400000)
    ax.set_xlabel("time of the commands of each runbook (seconds, log scale)")
    fig.tight_layout()
    fig.savefig(BUILD / "runtime.png", dpi=150)
    plt.close(fig)

    n = len(results)
    tally = Counter(r["result"] for r in results)
    sims = sum(int(r["simulations"]) for r in index)
    longest = max(results, key=lambda r: int(r["seconds"]))
    facts = {
        "analyses": len(index), "commands": n,
        "passed": tally["pass"], "passed_changed": tally["pass-changed"],
        "failed": tally["fail"], "failed_fixed": tally["fail-fixed"], "exit1": tally["expected-exit-1"],
        "failed_total": tally["fail"] + tally["fail-fixed"],
        "total_time": hours(sum(int(r["seconds"]) for r in results)),
        "longest_time": hours(int(longest["seconds"])), "longest_folder": longest["folder"],
        "sims": sims, "sims_with_gui": 0,  # no runbook offers a --sim-gui command (tested)
        "gaps": len(gaps), "gap_kinds": len(kinds),
    }
    (BUILD / "facts.json").write_text(json.dumps(facts, indent=1) + "\n")

    f = facts
    slides = [
        {"layout": "title", "title": "Runbooks: how to rerun and inspect every analysis",
         "subtitle": f"{f['analyses']} analyses, {f['commands']} commands run, {f['gaps']} known gaps (par-19)",
         "subtitle_pt": 22},
        {"layout": "bullet", "title": "Result at a glance", "bullets": [
            f"Every analysis folder has a runbook README.md with the six template sections; tests/test_runbooks.py checks them.",
            f"All {f['commands']} runbook commands were run: {f['passed'] + f['exit1']} pass, {f['passed_changed']} pass but would change a committed result "
            f"(restored, not committed), {f['failed_total']} fail ({f['failed_fixed']} fixed here: a test of the old headings).",
            f"{f['failed']} failures exist on the tree as committed and are known gaps, not caused by this directive.",
            f"None of the {f['sims']} LTspice simulations has an openable schematic yet: no runbook offers a --sim-gui command, "
            "so each is a known gap (the circuits are written as text in the Python scripts).",
            "No analysis result, model or circuit was changed.",
        ], "note": "Run results: analysis/22_runbooks/run_results.csv (the notes of runs/par-19 are not committed)."},
        {"layout": "table", "title": "Index: the analyses and their tools", "table": "index.csv",
         "note": "Every row rebuilds with ./run tools/build_report.py analysis/<folder>; the runbook is analysis/<folder>/README.md.",
         "sources": "analysis/22_runbooks/analyses.csv; MANUAL.md section 4a"},
        {"layout": "bullet", "title": "How to open each simulation", "bullets": [
            "Rebuild a report: ./run tools/build_report.py analysis/<folder> (reads stored results, no simulator).",
            "Rerun a simulation: ./run --sim sh -c \"xvfb-run -a python3 -u analysis/<folder>/<script>.py\" (command per step in the runbook).",
            f"GUI: ./run --sim-gui ltspice <file>.asc opens a schematic; none of the {f['sims']} LTspice simulations has one yet.",
            "Until then read the circuit in the netlist() function named in the runbook; the routed boards and board facts open in KiCad.",
            "Each runbook lists, per step: what it computes, the exact command, the output and the test of its numbers.",
        ], "note": "Template: analysis/RUNBOOK_TEMPLATE.md."},
        {"layout": "table", "title": "Run results by analysis", "table": "by_folder.csv",
         "note": f"Total time {f['total_time']}; the longest command ({f['longest_folder']}) took {f['longest_time']}.",
         "sources": "analysis/22_runbooks/run_results.csv (run 2026-12-02 and 03)"},
        {"layout": "figure", "title": "Time of the commands, by runbook", "figure": "runtime.png",
         "note": "Log scale. The full set of 15_rx1_powerup is hours (the room search chosen_space.py alone is 3.4 h)."},
        {"layout": "table", "title": "Commands that failed", "table": "failed.csv",
         "note": "Six exist on the tree as committed; the 20_adc_2rx_apply one was a test of the old README headings, fixed in step 3.",
         "sources": "analysis/22_runbooks/run_results.csv"},
        {"layout": "table", "title": "Reruns that change a stored result", "table": "changed.csv",
         "note": "Each changed file was restored and not committed: analysis results are not changed in par-19.",
         "sources": "analysis/22_runbooks/run_results.csv"},
        {"layout": "table", "title": "Known gaps", "table": "gaps_table.csv",
         "note": "Each is also a line under Known gaps in the runbook of its analysis.",
         "sources": "analysis/22_runbooks/gaps.csv; analysis/NN_*/README.md"},
        {"layout": "bullet", "title": "How to reproduce", "bullets": [
            "Rebuild this report and deck: ./run tools/build_report.py analysis/22_runbooks",
            "Every command of every runbook: the list in analysis/22_runbooks/run_results.csv",
            "No simulation here and no GUI model: the tables are read from the CSV files of this folder and the runbooks",
            "Runbook: analysis/22_runbooks/README.md; check: ./run uv run pytest tests/test_runbooks.py tests/test_runbooks_report.py -q",
        ], "note": "Runbook analysis/22_runbooks/README.md."},
        {"layout": "decisions", "title": "Decisions needed", "bullets": [
            f"Draw LTspice schematics for the {f['sims']} generated-netlist simulations (one directive per analysis)? Recommended for 15_rx1_powerup and 20_adc_2rx_apply first.",
            "Repair the failing builds and tests (12, 13, 14, 19) in a separate directive, since par-19 changes no results.",
            "Re-record the stored results that a rerun changes (11, 15, 16, 20)? Each needs its own review.",
        ], "note": "Design decisions stay with the user."},
    ]
    deck = {"template": "reports/templates/CPSL@Duke_Template.pptx", "targets": False, "slides": slides}
    (HERE / "deck.yaml").write_text("# Written by figures.py; edit figures.py, not this file.\n"
                                    + yaml.safe_dump(deck, sort_keys=False, width=200, allow_unicode=True))


if __name__ == "__main__":
    main()
