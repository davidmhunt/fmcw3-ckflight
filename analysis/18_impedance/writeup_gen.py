"""Report text blocks of the 18_impedance report (rf-02 step 5): markdown for writeup.md's {{fact:KEY}} placeholders,
from the same data as the deck (report_data.py). ASCII only: the report is typeset with pdflatex.
"""
from __future__ import annotations

import report_data as rd


def esc(c) -> str:
    return str(c).replace("|", "\\|").replace("\n", " ")


def md_table(head: list[str], rows: list[list[str]], weights: list[float] | None = None, small: bool = True) -> str:
    """A pipe table; the separator dashes carry the relative column widths (pandoc wraps long rows by them)."""
    n = len(head)
    w = weights or [max(len(str(head[i])), min(40, max([len(str(r[i])) for r in rows] + [4]))) for i in range(n)]
    tot = float(sum(w))
    dashes = ["-" * max(3, round(60 * x / tot)) for x in w]
    lines = ["| " + " | ".join(esc(h) for h in head) + " |", "|" + "|".join(dashes) + "|"]
    lines += ["| " + " | ".join(esc(c) for c in r) + " |" for r in rows]
    t = "\n".join(lines)
    return f"\\begingroup\\footnotesize\n\n{t}\n\n\\endgroup" if small else t


def bullets(items: list[str]) -> str:
    return "\n".join(f"- {x}" for x in items)


# ---------------------------------------------------------------------------------------------- per net sections
SEG_HEAD = ["Seg.piece", "Layer", "Width mm", "Length mm", "Gap L / R mm", "Plane under", "Z read ohm", "Dev %", "Length in wavelengths",
            "Note"]


def seg_rows(rows: list[dict]) -> list[list[str]]:
    out = []
    for r in rows:
        note = []
        if r["kind"] != "track":
            note.append(r["kind"])
        if r["flag"] == "True" and r["negligible"] == "True":
            note.append("stub, flagged, under 0.01 wavelength")
        elif r["flag"] == "True":
            note.append("FLAG")
        if r["layout_label"]:
            note.append("changes in layout")
        if r["status"] == "not fitted":
            note.append("not fitted")
        z = r["z_jlc_ohm"] or "-"
        out.append([f"{r['seg']}.{r['part']}", r["layer"], r["width_mm"], r["length_mm"],
                    f"{r['gap_left_med_mm']} / {r['gap_right_med_mm']}", f"{r['reference']} ({r['ref_status']})", z,
                    r["dev_pct"] or "-", r["lambda_fraction"] or "-", "; ".join(note)])
    return out


def net_sections(D: dict, figs: dict) -> str:
    out = []
    n = 0
    for k, g in rd.GROUPS.items():
        for net in g["nets"]:
            n += 1
            s2 = rd.net_summary(D, "2rx", net)
            ex = next(x for x in D["extract"]["2rx"]["nets"] if x["net"] == net)
            other = rd.on_other_board(D, net)
            head = (f"### 12.{n} {net}\n\n{g['label']}; board net {ex['board_net']}; stages {', '.join(ex['stages'])}; "
                    f"{ex['segment_count']} segments, {s2['length']:.2f} mm; status on the 2-RX: {s2['status']}. "
                    f"Target {s2['target']:g} ohm. On the 1-RX board: {other}.")
            if ex.get("note"):
                head += f" Note from the extractor: {ex['note']}."
            img = f"![{net} on the 2-RX board: numbered net, colour by reading (green in tolerance, red out, amber stub, blue via region)]" \
                  f"(build/{figs['net_' + rd.slug(net)]})"
            tab = md_table(SEG_HEAD, seg_rows(s2["rows"]), [7, 5, 6, 7, 9, 12, 6, 5, 8, 18])
            block = [head, img, "2-RX rows:", tab]
            if other == "differs":
                s1 = rd.net_summary(D, "1rx", net)
                block += ["1-RX rows (this net differs on the 1-RX board):", md_table(SEG_HEAD, seg_rows(s1["rows"]),
                                                                                    [7, 5, 6, 7, 9, 12, 6, 5, 8, 18])]
            out.append("\n\n".join(block))
    return "\n\n".join(out)


def group_figs(figs: dict) -> str:
    out = []
    for k, g in rd.GROUPS.items():
        out.append(f"![{g['label']} on the 2-RX board, with the net numbers and the reading of each]"
                   f"(build/{figs['group_' + k]})")
        if figs.get(f"group_{k}_1rx"):
            out.append(f"![{g['label']} on the 1-RX board (the geometry differs here)](build/{figs['group_' + k + '_1rx']})")
    return "\n\n".join(out)


def follow_block(D: dict) -> str:
    """The nets with a piece outside the tolerance and the command that selects each in KiCad."""
    lines = []
    for b, name in (("2rx", "2-RX (kicad/fmcw3.kicad_pcb)"), ("1rx", "1-RX (kicad-1rx/fmcw3_1rx.kicad_pcb)")):
        nets = [r[1] for r in rd.flagged_table(D, b)]
        full = [n for g in rd.GROUPS.values() for n in g["nets"] if rd.short(n) in nets]
        lines.append(f"{name}: {len(full)} nets with a flagged piece.")
        lines.append("```\n" + "\n".join(f"./run --native tools/kicad_ipc.py show --pcb --nets '{n}'" for n in full) + "\n```")
    return "\n\n".join(lines)


def ipc_lines(D: dict) -> list[str]:
    out = []
    for b in rd.BOARDS:
        for r in rd.flagged_table(D, b):
            full = [n for g in rd.GROUPS.values() for n in g["nets"] if rd.short(n) == r[1]]
            out += [f"{b}\t./run --native tools/kicad_ipc.py show --pcb --nets '{n}'" for n in full]
    return out


# ---------------------------------------------------------------------------------------------- facts
def blocks(D: dict, F: dict, figs: dict) -> dict:
    B = {}
    B["answer_md"] = bullets(rd.answer_bullets(D, F))
    B["layers_md"] = md_table(rd.LAYER_HEAD, rd.layer_rows(D), [8, 6, 5, 3, 12])
    B["layers_board_md"] = md_table(rd.LAYER_HEAD, rd.layer_rows(D, "board_file"), [8, 6, 5, 3, 12])
    B["crosscheck_md"] = md_table(rd.CROSS_HEAD, rd.crosscheck_rows(D), [12, 6, 6, 6, 8], small=False)
    B["formulas_md"] = md_table(rd.FORMULA_HEAD, rd.formula_rows(), [14, 14, 16, 16, 6])
    B["nets_md"] = md_table(rd.NET_HEAD, rd.net_table(D), [5, 13, 4, 9, 6, 9, 5, 22, 7])
    B["flagged_2rx_md"] = md_table(rd.FLAG_HEAD, rd.flagged_table(D, "2rx"), [5, 12, 4, 6, 8, 5, 8, 5, 6, 7, 18])
    B["flagged_1rx_md"] = md_table(rd.FLAG_HEAD, rd.flagged_table(D, "1rx"), [5, 12, 4, 6, 8, 5, 8, 5, 6, 7, 18])
    B["sims_md"] = md_table(rd.SIM_HEAD, rd.sim_rows(D), [30, 5, 5, 7, 6])
    B["u12_md"] = md_table(rd.U12_HEAD, rd.u12_rows(D, F), [12, 28, 20, 9])
    B["balun_md"] = md_table(rd.BALUN_HEAD, rd.balun_rows(D, F), [12, 26, 26, 18])
    B["rec_md"] = md_table(rd.REC_HEAD, rd.rec_rows(D, F), [12, 40, 16])
    B["fab_md"] = md_table(rd.FAB_HEAD, [list(x) for x in rd.fab_text(D, F)], [10, 60], small=False)
    B["decisions_md"] = md_table(rd.DECISION_HEAD, rd.decisions(D, F), [3, 14, 28, 28])
    B["group_figs_md"] = group_figs(figs)
    diff = [g["label"] for k, g in rd.GROUPS.items() if figs.get(f"group_{k}_1rx")]
    B["group_note"] = ("The 1-RX board draws these nets the same way as the 2-RX board (the segments are identical, checked "
                       "net by net), so one image serves both." if not diff else
                       "The 1-RX board draws " + ", ".join(diff) + " differently; its image follows the 2-RX one. "
                       "The other paths are identical on both boards.")
    B["net_sections_md"] = net_sections(D, figs)
    B["follow_md"] = follow_block(D)
    B["board_figs_md"] = (f"![2-RX board: every RF net coloured by its reading](build/{figs['board_2rx']})\n\n"
                          f"![1-RX board: every RF net coloured by its reading; receive chain 2 not fitted](build/{figs['board_1rx']})")
    return B
