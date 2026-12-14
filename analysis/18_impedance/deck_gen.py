"""deck.yaml of the 18_impedance deck (rf-02 step 5): the slide list, from the report data and the figures.

Called by figures.py (which rewrites deck.yaml on every build); edit report_data.py, never deck.yaml.
"""
from __future__ import annotations

import csv
from pathlib import Path

import yaml

import report_data as rd

HEADER = ("# Written by deck_gen.py (called from figures.py) from data/*.csv, data/impedance_summary.json and stackups.yaml; "
          "edit those and report_data.py, not this file.\n")
SRC_IMP = "data/impedance_2rx.csv, data/impedance_1rx.csv (impedance.py), JLC06161H-3313 at 5.8 GHz"
SRC_JLC = "docs/references/jlc-impedance-2026-12-02.md; stackups.yaml; data/jlc_crosscheck.csv"
SRC_SIM = "data/sim_launch.json, data/sim_via.json (sim_launch.py, sim_via.py in fmcw3-sim); sim_geometry.py"

GROUP_NOTES = {
    "tx": "VCO U10 to splitter R9 R11 R12, pad U12, C300, PA U14, coupler Z1, SMA U15, LO pad U3, and the PLL feed C11, U1. "
          "The 0.23 mm necks at pads and the SMA pad are the flagged pieces.",
    "lo": "LO from pad U3 on F.Cu down to B.Cu at via F2, along B.Cu, back up at F1 to balun U26, then the 0.4 mm legs to the mixer U29. "
          "Left: B.Cu; right: the balun end on F.Cu.",
    "rx1": "SMA P1, LNA U11, gain block U9, DC blocks, balun U27 and the 0.4 mm legs to U29 pins RF2. The pad of P1 is the flagged "
           "launch; the legs read {z040} ohm against 25.",
    "rx2": "SMA P2, LNA U16, gain block U13, balun U28 and the legs to U29 pins RF1. On the 1-RX this path is not fitted.",
}


def write_csv(build: Path, name: str, head: list[str], rows: list[list[str]]) -> str:
    with open(build / name, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(head)
        w.writerows(rows)
    return name


def table_slide(build: Path, title: str, name: str, head, rows, sources, widths, note="", size=10.5, fill=None,
                max_h=5.2) -> dict:
    write_csv(build, name, head, rows)
    s = {"layout": "table", "title": title, "table": name, "head": list(head), "widths": widths, "size": size,
         "max_h": max_h}
    if fill:
        s["fill"] = fill
    if note:
        s["note"] = note
    s["sources"] = sources
    return s


def build(D: dict, F: dict, figs: dict, build_dir: Path) -> list[dict]:
    S = D["summary"]
    sl: list[dict] = []
    sl.append({"layout": "title",
               "title": "Transmission-line impedance of the FMCW radar boards, from the layout and JLC's stackup (rf-02)",
               "subtitle": f"Every RF segment of the 2-RX and 1-RX boards read from the board files, at {F['freq_ghz']} GHz on JLC06161H-3313",
               "subtitle_pt": 22})
    sl.append({"layout": "bullet", "title": "Answer first", "bullets": rd.answer_bullets(D, F),
               "sources": f"{SRC_IMP}; data/sim_launch.json, data/sim_via.json (openEMS)"})
    sl.append({"layout": "bullet", "title": "JLC stackup and calculator: made and checked",
               "bullets": [
                   "Inputs: JLC's calculator (jlcpcb.com/pcb-impedance-calculator) set to rigid, 6 layers, 1.6 mm, outer 1 oz, inner 0.5 oz, "
                   "mm; one row at a time (type, target, signal layer L1, reference L2, gap), read on the tab JLC marks as recommended, "
                   f"JLC06161H-3313 (standard, 1.54 mm +-10 %). Captured {F['captured']}.",
                   "Layer-by-layer match: the stackup the calculator printed equals JLC's published table on jlcpcb.com/impedance (copper "
                   "0.035 mm, prepreg 3313 0.0994 mm, core 0.55 mm, prepreg 2116 0.1088 mm, core 0.55 mm, prepreg 3313 0.0994 mm, copper 0.035 mm).",
                   f"Dk source: the same JLC page (3313 4.1, 2116 4.16, core 4.6; solder mask Er {F['mask_er']}). JLC prints no loss tangent: 0.02 is assumed.",
                   f"Check: zcalc.py against all {F['cross_rows']} JLC rows. zcalc's widths are larger by {F['cross_ms']} mm (microstrip) and "
                   f"{F['cross_cp']} mm (coplanar), over the 0.01 mm limit, so JLC's calculator is the reference for the fab-facing widths "
                   "and the tables read zcalc plus that offset.",
                   "What the check does not show: JLC's model is unpublished, so it compares a formula with it and proves neither; the TDR "
                   "coupon on the order is the final check."],
               "sources": SRC_JLC})
    sl.append(table_slide(build_dir, "JLC calculator rows against zcalc.py (JLC06161H-3313)", "crosscheck.csv", rd.CROSS_HEAD,
                          rd.crosscheck_rows(D), SRC_JLC, [4.2, 1.8, 1.9, 1.9, 2.8], size=12,
                          note="L1 over L2, 5.8 GHz, copper 0.035 mm, solder mask on in JLC's rows. The offset is the etched trapezoid plus the "
                               "mask, which zcalc does not model; the 0.30 and 0.50 mm gap rows are JLC's uncoupled rows."))
    sl.append(table_slide(build_dir, "Impedance of every RF net, 2-RX board", "nets_2rx.csv", rd.NET_HEAD, rd.net_table(D),
                          SRC_IMP + "; extract.py", [0.75, 1.75, 0.55, 1.25, 0.9, 1.45, 0.75, 3.95, 1.25], size=9.5,
                          fill={7: {"ok": "good", "out": "bad", "not": "neutral"}, 8: {"not": "neutral", "differs": "warn"}},
                          note="Z read is JLC's reading (zcalc plus JLC's width offset); target 50 ohm, 25 ohm per leg on the balanced nets. "
                               "Every segment of every net is in the report. The 1-RX column says whether the net reads the same."))
    sl.append(table_slide(build_dir, "Outside 50 ohm +-10 %, 2-RX: length in wavelengths", "flagged_2rx.csv", rd.FLAG_HEAD,
                          rd.flagged_table(D, "2rx"), SRC_IMP, [0.7, 1.85, 0.5, 0.9, 1.1, 0.7, 1.15, 0.7, 0.8, 1.0, 3.2], size=9.5,
                          note=f"{F['out_pieces_2rx']} pieces on {F['out_nets_2rx']} nets; {F['stubs_2rx']} further stubs under 0.01 wavelength "
                               f"(a few hundredths of a mm at pad ends) are in the report. 1-RX: {F['out_pieces_1rx']} pieces on "
                               f"{F['out_nets_1rx']} nets, the same segments plus the pending TDK pairs."))
    sl.append({"layout": "figure_pair", "title": "RF nets on both boards, coloured by reading",
               "figures": [figs["board_2rx"], figs["board_1rx"]],
               "bullets": ["Top view; green reads inside 50 ohm +-10 % (25 ohm per leg on balanced nets), red outside, amber a stub, blue a "
                           "via region, grey not fitted (1-RX receive chain 2). Each path is on the next four slides."],
               "sources": "kicad/fmcw3.kicad_pcb, kicad-1rx/fmcw3_1rx.kicad_pcb (kicad-cli pcb export svg, read headless); " + SRC_IMP})
    for k, g in rd.GROUPS.items():
        other = ("; the 1-RX board draws these nets differently (report, section 7)" if figs.get(f"group_{k}_1rx")
                 else "; the 1-RX board routes these nets the same way")
        sl.append({"layout": "figure", "title": f"{g['label']}: boards and readings", "figure": figs[f"group_{k}"], "width": 12.4,
                   "y": 1.2, "bullets": [GROUP_NOTES[k].format(z040=F["z040"])],
                   "sources": "kicad/fmcw3.kicad_pcb (kicad-cli pcb export svg, read headless); " + SRC_IMP + other})
    sl.append(table_slide(build_dir, "SMA launch and LO via: openEMS results", "sims.csv", rd.SIM_HEAD, rd.sim_rows(D), SRC_SIM,
                          [6.7, 1.3, 1.3, 1.8, 1.5], size=11.5,
                          note=f"Board side only (no connector body, lossless dielectric, no mask). The pad reads {F['launch_zformula']} ohm as a "
                               f"formula and {F['launch_zpad']} ohm in openEMS; without the voids it would be {F['launch_novoid_z']} ohm. "
                               "The via's own contribution is its S11 minus the step alone. CST cross-check prepared, optional (cst_checklist.md)."))
    sl.append(table_slide(build_dir, "U12 (YAT-3A+, MC1630 pads) on both boards", "u12.csv", rd.U12_HEAD, rd.u12_rows(D, F),
                          "data/impedance_summary.json (checks.u12, u12_necks); minicircuits-yat-3a-datasheet p.2, p.3; parts/rx1_changes.csv rx1-077",
                          [2.4, 5.3, 3.4, 1.5], size=10.5,
                          fill={3: {"changes": "warn", "target": "warn", "old": "neutral", "do not": "bad", "ok": "good"}},
                          note="Both boards are identical here. The board files still carry the old three-pad footprint, so this is read as it is today."))
    sl.append(table_slide(build_dir, "Baluns: 2-RX Johanson pairs and 1-RX TDK pairs", "baluns.csv", rd.BALUN_HEAD, rd.balun_rows(D, F),
                          "data/impedance_summary.json (checks, recommendation); datasheets as named", [2.0, 4.0, 4.0, 2.6], size=10.5,
                          note="The 1-RX pairs change in layout; they are reported as they are today, with the target width for the layout."))
    sl.append(table_slide(build_dir, "Recommendation: stackup and widths", "recommendation.csv", rd.REC_HEAD, rd.rec_rows(D, F),
                          "data/impedance_summary.json (recommendation); " + SRC_JLC, [3.0, 7.1, 2.5], size=11.5,
                          note="Changing widths or the stackup setting is out of scope here; these are the numbers for the layouts."))
    sl.append(table_slide(build_dir, "Text to give the fab for controlled impedance", "fab_text.csv", rd.FAB_HEAD,
                          [list(x) for x in rd.fab_text(D, F)],
                          "data/impedance_summary.json; docs/references/jlc-impedance-2026-12-02.md", [2.1, 10.5], size=10.5))
    sl.append(table_slide(build_dir, "Open decisions and your next actions", "decisions.csv", rd.DECISION_HEAD, rd.decisions(D, F),
                          "report_data.py decisions; data/impedance_summary.json", [0.4, 2.6, 5.0, 4.6], size=10.5,
                          note="Your next actions: decide 1 to 6; the CST cross-check (cst_checklist.md) is optional and nothing waits for it."))
    sl.append({"layout": "steps", "title": "How to reproduce", "steps": [
        {"n": 1, "head": "Rebuild the report and deck", "cmd": "./run tools/build_report.py analysis/18_impedance",
         "why": "Runs figures.py (board images by kicad-cli pcb export svg, tables, deck.yaml); writes reports/18_impedance.pdf, .pptx and _ppt.pdf."},
        {"n": 2, "head": "Rerun the model behind the numbers", "cmd": "./run uv run python analysis/18_impedance/impedance.py",
         "why": "extract.py, sim_launch.py and sim_via.py come first (README.md, Rebuild everything); tests: ./run uv run pytest tests/test_impedance.py tests/test_impedance_report.py -q."},
        {"n": 3, "head": "Follow a flagged net in KiCad", "cmd": "./run --native tools/kicad_ipc.py show --pcb --nets 'Net-(U11-RF_IN)'",
         "why": "Needs the project open (status prints ipc); the nets to select are in the report, section 'Follow along in KiCad'."}],
        "sources": "analysis/18_impedance/README.md; MANUAL.md"})
    return sl


def write(slides: list[dict], path: Path) -> int:
    doc = {"template": "reports/templates/CPSL@Duke_Template.pptx", "targets": False, "slides": slides}
    path.write_text(HEADER + yaml.safe_dump(doc, sort_keys=False, width=1000, allow_unicode=False))
    return len(slides)
