"""Figures, tables, deck.yaml and report text of the 18_impedance report (rf-02 step 5).

Run by tools/build_report.py with this folder as the working directory (env FMCW_TARGETS is not used: the
impedance does not depend on the target set). Read only: nothing under kicad/ or kicad-1rx/ is written.

Inputs   data/impedance_*.csv, data/impedance_summary.json, data/extract_*.json, data/jlc_crosscheck.csv,
         data/sim_*.json, stackups.yaml (all committed; rebuild them with the runbook), the two board files
         (kicad-cli pcb export svg, headless).
Outputs  build/*.png        the whole-board images, one image per path (and per net), the board backgrounds
                            (build/geom/, a cache keyed on the board file's modification time)
         build/*.csv        the deck's tables
         build/facts.json   every number and markdown block writeup.md names ({{fact:KEY}})
         build/ipc_show.txt the commands that select each flagged net in KiCad (tools/kicad_ipc.py show)
         deck.yaml          the slide list (deck_gen.py)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import board_images as bi  # noqa: E402
import deck_gen  # noqa: E402
import report_data as rd  # noqa: E402
import writeup_gen  # noqa: E402

BUILD = HERE / "build"
GEOM = BUILD / "geom"


def index_rows(rows: list[dict]) -> tuple[dict, dict]:
    by_net: dict = {}
    by_seg: dict = {}
    for r in rows:
        by_net.setdefault(r["net"], []).append(r)
        by_seg.setdefault((r["net"], int(r["seg"])), []).append(r)
    return by_net, by_seg


def group_panels(extract: dict, key: str) -> list:
    nets = rd.GROUPS[key]["nets"]
    if key == "lo":
        bal = [n for n in nets if n != "/LO"]
        return [bi.Panel("B", bi.nets_bbox(extract, ["/LO"], pad=2.5), ["/LO"], "B.Cu: U3, F2, F1"),
                bi.Panel("F", bi.nets_bbox(extract, bal, pad=2.5, min_span=11.0), nets, "F.Cu: balun U26 and mixer U29")]
    return [bi.Panel("F", bi.nets_bbox(extract, nets, pad=2.5), nets)]


def main() -> int:
    BUILD.mkdir(exist_ok=True)
    GEOM.mkdir(parents=True, exist_ok=True)
    D = rd.load()
    idx = {b: index_rows(D["rows"][b]) for b in rd.BOARDS}
    figs: dict[str, str] = {}

    # every net of the extract is in exactly one group
    allnets = [n["net"] for n in D["extract"]["2rx"]["nets"]]
    grouped = [n for g in rd.GROUPS.values() for n in g["nets"]]
    if sorted(allnets) != sorted(grouped):
        raise SystemExit("error: figures.py: the groups of report_data.GROUPS do not cover the extract's nets exactly once: "
                         f"{sorted(set(allnets) ^ set(grouped))}")

    for b in rd.BOARDS:
        ex = D["extract"][b]
        boxes = {g["short"]: bi.nets_bbox(ex, g["nets"], pad=1.5) for g in rd.GROUPS.values()}
        name = f"board_{b}.png"
        bi.whole_board_figure(b, ex, idx[b][1], boxes, BUILD / name, GEOM,
                              f"{rd.BOARD_NAME[b]} board ({'kicad' if b == '2rx' else 'kicad-1rx'}/), top view")
        figs[f"board_{b}"] = name

    for k in rd.GROUPS:
        name = f"group_{k}.png"
        bi.group_figure("2rx", group_panels(D["extract"]["2rx"], k), D["extract"]["2rx"], idx["2rx"][0], idx["2rx"][1],
                        BUILD / name, GEOM)
        figs[f"group_{k}"] = name
        if rd.group_geometry_differs(D, k):
            name1 = f"group_{k}_1rx.png"
            bi.group_figure("1rx", group_panels(D["extract"]["1rx"], k), D["extract"]["1rx"], idx["1rx"][0], idx["1rx"][1],
                            BUILD / name1, GEOM)
            figs[f"group_{k}_1rx"] = name1

    ex = D["extract"]["2rx"]
    for net in allnets:
        segs = bi.net_segments(ex, net)
        b_len = sum(s["length_mm"] for s in segs if s["layer"] == "B.Cu")
        f_len = sum(s["length_mm"] for s in segs if s["layer"] == "F.Cu")
        side = "B" if b_len > f_len else "F"
        name = f"net_{rd.slug(net)}.png"
        bi.group_figure("2rx", [bi.Panel(side, bi.nets_bbox(ex, [net], pad=2.5, min_span=10.0), [net])], ex, idx["2rx"][0],
                        idx["2rx"][1], BUILD / name, GEOM, W=8.4, legend_w=3.0, max_h=3.6)
        figs[f"net_{rd.slug(net)}"] = name

    F = rd.facts(D)
    F.update(writeup_gen.blocks(D, F, figs))
    (BUILD / "facts.json").write_text(json.dumps(F, indent=1))
    (BUILD / "ipc_show.txt").write_text("\n".join(writeup_gen.ipc_lines(D)) + "\n")
    (BUILD / "figures.json").write_text(json.dumps(figs, indent=1))
    slides = deck_gen.build(D, F, figs, BUILD)
    n = deck_gen.write(slides, HERE / "deck.yaml")
    print(f"18_impedance: {len(figs)} images, {n} slides (deck.yaml), {len(F)} facts")
    return 0


if __name__ == "__main__":
    sys.exit(main())
