"""PowerPoint (.pptx) renderer for cardkit, built on tools/deck_template.py (CPSL@Duke_Template.pptx)."""
from __future__ import annotations

import re
import sys
from pathlib import Path

from PIL import Image
from pptx.dml.color import RGBColor

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "tools"))

import deck_template as DT  # noqa: E402
from . import schema as SC  # noqa: E402

DEFAULT_TEMPLATE = REPO_ROOT / "reports" / "templates" / "CPSL@Duke_Template.pptx"


def _rgb(h: str) -> RGBColor:
    return RGBColor.from_string(h.lstrip("#"))


def _short_sentences(text: str, n: int) -> str:
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return " ".join(parts[:n])


def _fit_title(title: str, reserve: int = 0) -> str:
    t = title
    while len(t) > 20 and DT.text_lines(t + (" " * reserve), DT.T_TITLE_BOX.width, DT.T_TITLE_PT, 0.1, DT.T_TITLE_EM) > 1:
        t = t[:-4].rstrip() + "…"
    return t


def _draw_card_badge(deck: DT.TemplateDeck, slide, label: str, fill_hex: str, fg_hex: str = "#ffffff"):
    """Subtle top-right card badge (e.g., 'Card 3/12', 'Deep Dive', 'Budget Table') for easy Q&A navigation."""
    w = max(1.45, min(2.3, 0.11 * len(label) + 0.4))
    x = 13.05 - w
    deck.rect(slide, x, 1.04, w, 0.30, _rgb(fill_hex))
    deck.text(slide, x + 0.06, 1.06, w - 0.12, 0.26, label, 10.5, True, _rgb(fg_hex), one_line=True)


def _draw_mini_verdict_table(deck: DT.TemplateDeck, slide, x: float, y: float, w: float, card_rows: list[str], rows: dict, short_labels: dict):
    """Render a compact 4-column verdict mini-table when a card has >3 rows so projector text stays readable."""
    from pptx.util import Inches, Pt
    from pptx.enum.text import MSO_ANCHOR

    valid = [rid for rid in card_rows if rid in rows][:7]
    if not valid:
        return y
    ncols = 4
    nrows = len(valid) + 1
    row_h = min(0.46, 3.8 / nrows)
    tbl_shape = slide.shapes.add_table(nrows, ncols, Inches(x), Inches(y), Inches(w), Inches(row_h * nrows))
    tbl = tbl_shape.table
    col_fracs = [0.34, 0.21, 0.21, 0.24]
    for ci, frac in enumerate(col_fracs):
        tbl.columns[ci].width = Inches(w * frac)
    headers = ["Item", "Worst", "Limit", "Status"]
    for ci, h in enumerate(headers):
        cell = tbl.cell(0, ci)
        cell.fill.solid()
        cell.fill.fore_color.rgb = DT.T_NAVY
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = cell.text_frame.paragraphs[0]
        p.text = h
        p.font.name = "Arial"
        p.font.size = Pt(10.5)
        p.font.bold = True
        p.font.color.rgb = DT.T_WHITE
    for ri, rid in enumerate(valid, 1):
        r = rows[rid]
        u = SC.row_unit(r)
        val = f"{r.worst.text} {u}".strip() if r.worst else (f"{r.typ.text} {u}".strip() if r.typ else "-")
        lim = SC.COV.limit_text(r)
        if len(lim) > 16:
            lim = lim[:15] + "…"
        vals = [short_labels.get(rid, rid), val, lim, r.status]
        bg = _rgb(SC.STATUS_FILL.get(r.status, "#ffffff")) if ri % 2 == 1 else _rgb("#f7f9fc")
        for ci, txt in enumerate(vals):
            cell = tbl.cell(ri, ci)
            cell.fill.solid()
            cell.fill.fore_color.rgb = _rgb(SC.STATUS_FILL.get(r.status, "#eeeeee")) if ci == 3 else (
                _rgb("#ffffff") if ri % 2 == 1 else _rgb("#f5f7fa")
            )
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = cell.text_frame.paragraphs[0]
            p.text = txt
            p.font.name = "Arial"
            p.font.size = Pt(10)
            p.font.bold = (ci == 3)
            p.font.color.rgb = _rgb(SC.STATUS_EDGE.get(r.status, "#333333")) if ci == 3 else DT.T_INK
    return y + row_h * nrows + 0.14


def _draw_table_slide(deck: DT.TemplateDeck, title: str, tbl: dict, note: str, source: str, slide_num_fn):
    """Render a budget/summary table onto one or more slides using TemplateDeck's native table layout."""
    headers = tbl.get("headers", [])
    rows = tbl.get("rows", [])
    per_slide = 10
    chunks = [rows[i : i + per_slide] for i in range(0, max(len(rows), 1), per_slide)]
    for idx, chunk in enumerate(chunks):
        t = f"{title} ({idx + 1} of {len(chunks)})" if len(chunks) > 1 else title
        t = _fit_title(t, reserve=10)
        spec = {
            "layout": "table",
            "title": t,
            "rows": [headers] + chunk,
            "sources": source[:120],
        }
        if note and idx == len(chunks) - 1:
            spec["note"] = note[:220]
        num = slide_num_fn()
        deck.where = f"slide {num}"
        deck.render(spec, num)


def render_pptx(bundle: dict, out_path: Path, template_path: Path | None = None) -> tuple[Path, list[str]]:
    """Render the bundle to a PPTX file on CPSL@Duke_Template.pptx; return (path, layout_problems)."""
    tpl = template_path or DEFAULT_TEMPLATE
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig_base = out_path.parent / "fig"
    deck = DT.TemplateDeck(tpl, fig_base)

    n = 1

    def next_n():
        nonlocal n
        n += 1
        return n

    def new_slide(title: str):
        num = next_n()
        deck.where = f"slide {num}"
        if DT.text_lines(title, DT.T_TITLE_BOX.width, DT.T_TITLE_PT, 0.1, DT.T_TITLE_EM) > 1:
            title = title[:66] + "…"
        return deck.new_slide(title)

    # Slide 1: Title
    deck.where = "slide 1"
    deck.render(
        dict(layout="title", title=bundle["title"], subtitle=bundle["subtitle"], subtitle_pt=22),
        1,
    )
    deck._title_done = True

    rows = bundle["rows"]
    cards = bundle["cards"]
    short_labels = bundle["short_labels"]

    # Optional Slide 2: Scope & System Context
    ctx = bundle.get("context")
    if ctx:
        s = new_slide("Scope and system context")
        paras = []
        if ctx.get("in_scope"):
            paras.append([("In scope. ", True, DT.T_NAVY, 13), (ctx["in_scope"], False, DT.T_INK, 13)])
        if ctx.get("out_of_scope"):
            paras.append([("Out of scope. ", True, DT.T_NAVY, 13), (ctx["out_of_scope"], False, DT.T_INK, 13)])
        if ctx.get("conditions"):
            paras.append([("Operating conditions & corners:", True, DT.T_NAVY, 13)])
            for cond in ctx["conditions"]:
                paras.append([("• " + cond, False, DT.T_INK, 12)])
        if ctx.get("system_figure"):
            deck.text(s, 0.4, 1.15, 5.7, 5.75, paras, 12.5)
            got = deck.picture(s, str(ctx["system_figure"]), 6.25, 1.18, 6.75, max_h=5.2, centre=True)
            if ctx.get("system_caption") and got:
                deck.text(s, 6.25, 1.18 + got[3] + 0.08, 6.75, 0.55, ctx["system_caption"], 10.5, False, DT.T_GREY)
        else:
            deck.text(s, 0.45, 1.18, 12.4, 5.7, paras, 13.5)
        deck.sources(s, f"analysis/{bundle['analysis_name']} · {Path(bundle['source_yaml']).name}")

    # Slide 2: Overview map (auto-sized columns from bundle['groups'])
    groups = [g for g in bundle["groups"] if g.get("rows")]
    if groups:
        s = new_slide("Survey overview: what was checked, by group")
        core = [rid for c in cards if not c["outside"] for rid in c["rows"] if rid in rows]
        cnt: dict[str, int] = {}
        for rid in core:
            cnt[rows[rid].status] = cnt.get(rows[rid].status, 0) + 1
        n_survey = sum(1 for c in cards if c["kind"] in ("survey", "table") and not c["outside"])
        n_dd = sum(1 for c in cards if c["kind"] == "deep_dive")
        header_runs = [
            (f"{len(core)} survey rows in {len(groups)} groups, answered by {n_survey} cards and {n_dd} deep dives.  ", False, DT.T_INK, 12.5)
        ] + [(f"{st} {cnt[st]}   ", True, _rgb(SC.STATUS_EDGE.get(st, "#333333")), 12.5) for st in SC.STATUS_ORDER if st in cnt]
        deck.text(s, 0.4, 1.1, 12.5, 0.55, [header_runs])

        shown_groups = groups[:5]
        total_w = 12.6
        gap = 0.08
        colw = (total_w - gap * (len(shown_groups) - 1)) / len(shown_groups)
        x0 = 0.35
        for gi, g in enumerate(shown_groups):
            x = x0 + gi * (colw + gap)
            is_out = bool(g.get("outside"))
            deck.rect(s, x, 1.72, colw, 0.42, _rgb("#8a8f98") if is_out else DT.T_NAVY)
            deck.text(s, x + 0.06, 1.75, colw - 0.12, 0.36, g["name"], 12.5, True, DT.T_WHITE, one_line=True)
            g_rows = [rid for rid in g["rows"] if rid in rows][:6]
            row_h = min(0.62, 4.4 / max(len(g_rows), 1) - 0.06)
            for k, rid in enumerate(g_rows):
                r = rows[rid]
                y = 2.24 + k * (row_h + 0.06)
                deck.rect(s, x, y, colw, row_h, _rgb(SC.STATUS_FILL.get(r.status, "#eeeeee")))
                deck.rect(s, x, y, 0.07, row_h, _rgb(SC.STATUS_EDGE.get(r.status, "#666666")))
                deck.text(s, x + 0.12, y + 0.02, colw - 0.18, row_h * 0.52, short_labels.get(rid, rid), 11, True, one_line=True)
                deck.text(s, x + 0.12, y + row_h * 0.48, colw - 0.18, row_h * 0.48, r.status, 10, False, _rgb(SC.STATUS_EDGE.get(r.status, "#555555")), one_line=True)
        deck.text(
            s, 0.4, 6.42, 12.5, 0.52,
            "Each group is answered by evidence cards: question & diagram/table, then result & verdict arithmetic. Deep dives follow flagged cards.",
            11.5, False, DT.T_GREY,
        )
        deck.sources(s, f"analysis/{bundle['analysis_name']}/coverage.yaml (status by tools/coverage.py)")

    # Optional Decisions slide
    if bundle["decisions"]:
        d_rows = [["Decision", "Recommendation", "Needed by"]] + [
            [d["question"], d["recommendation"], d["gate"]] for d in bundle["decisions"]
        ]
        _draw_table_slide(
            deck, "Decisions needed", dict(headers=d_rows[0], rows=d_rows[1:]), "", bundle["source_yaml"], next_n
        )

    # Per-card slides
    total_cards = len(cards)
    for card_idx, c in enumerate(cards, 1):
        deep = c["kind"] == "deep_dive"
        is_table = c["kind"] == "table"
        short = c["short"]
        badge_lbl = f"Deep Dive · {card_idx}/{total_cards}" if deep else (f"Budget · {card_idx}/{total_cards}" if is_table else f"Card {card_idx}/{total_cards}")
        badge_col = "#8a5300" if deep else ("#1f5fa8" if is_table else "#2c4a75")

        # Table-first / budget card
        if is_table:
            tbl = (c["visual"] or {}).get("table") or c["result_table"]
            if tbl and tbl.get("headers"):
                note = _short_sentences(c["question"] + (" " + c["result_note"] if c["result_note"] else ""), 2)
                src = (c["commands"][-1] if c["commands"] else f"analysis/{bundle['analysis_name']}")
                _draw_table_slide(deck, c["title"], tbl, note, src, next_n)
            if not c["result_figure"] and not c["rows"]:
                continue

        # Slide A: What was checked + visual (when visual is an image/circuit/formula)
        vis1 = c["visual"]
        if vis1 and vis1["type"] != "table" and vis1.get("png"):
            s = new_slide(f"{short}: what was checked")
            _draw_card_badge(deck, s, badge_lbl, badge_col)
            tag = (
                "Deep dive of " + ", ".join(c["raised_by"][:4]) + ("…" if len(c["raised_by"]) > 4 else "")
                if deep
                else ("Outside core slice" if c["outside"] else "Rows: " + ", ".join(c["rows"]))
            )
            deck.text(s, 0.4, 1.08, 8.5, 0.3, tag, 11, True, _rgb("#7a4b00") if deep else DT.T_GREY, one_line=True)
            pics = [vis1["png"]] + ([c["visual2"]["png"]] if c["visual2"] and c["visual2"].get("png") else [])
            sizes = [Image.open(pp).size for pp in pics]
            aspect = sum(w for w, _ in sizes) / len(sizes) / max(sum(h for _, h in sizes), 1)
            q = _short_sentences(c["question"], 2)
            bp = list(vis1.get("board", [])) + list((c["visual2"] or {}).get("board", []))
            asm = list(vis1.get("assumed", [])) + list((c["visual2"] or {}).get("assumed", []))
            if bp:
                bp_s = ", ".join(sorted(set(x[1:] if x.startswith("X") else x for x in bp)))
                asm_s = ", ".join(sorted(set(asm))) or "none"
                legend = f"Blue: board parts {bp_s}. Orange: assumptions {asm_s}. Red: model elements."
            else:
                legend = _short_sentences(c["visual_note"], 2) or "See diagram."
            items = [("Question. ", q), ("What was run. ", _short_sentences(c["model"], 1)), ("Diagram notes. ", legend)]

            if aspect > 1.45:
                y = 1.42
                hmax = 4.0 / len(pics)
                for pp in pics:
                    got = deck.picture(s, str(pp), 0.35, y, 12.6, max_h=hmax, centre=True)
                    if got:
                        y += got[3] + 0.05
                ytxt = min(max(y + 0.05, 5.0), 5.55)
                for k, (h_, t_) in enumerate(items):
                    deck.text(s, 0.4 + k * 4.2, ytxt, 4.05, 6.95 - ytxt, [[(h_, True, DT.T_NAVY, 10.5), (t_, False, DT.T_INK, 10.5)]], 10.5)
            else:
                y = 1.45
                avail = 5.45
                for k, pp in enumerate(pics):
                    got = deck.picture(s, str(pp), 0.35, y, 8.3, max_h=(avail if len(pics) == 1 else avail * (0.45 if k == 0 else 0.55)))
                    if got:
                        y += got[3] + 0.08
                paras = [[(h_, True, DT.T_NAVY, 11.5), (t_, False, DT.T_INK, 11.5)] for h_, t_ in items]
                deck.text(s, 8.85, 1.1, 4.2, 5.85, paras, 11.5)
            deck.sources(s, (c["open_tool"] or (c["commands"][-1] if c["commands"] else ""))[:120])

        # Slide B: Result & verdict
        if c["result_figure"] or c["rows"] or (deep and c["dd_verdict"]):
            sts = sorted(
                {rows[r].status for r in c["rows"] if r in rows},
                key=lambda z: SC.STATUS_ORDER.index(z) if z in SC.STATUS_ORDER else 99,
            )
            word = " / ".join(sts[:2]) if sts else ""
            title = f"{short}: result, {word}" if word else f"{short}: result"
            if DT.text_lines(title, DT.T_TITLE_BOX.width, DT.T_TITLE_PT, 0.1, DT.T_TITLE_EM) > 1:
                title = f"{short}: result and verdict"
            s = new_slide(title)
            _draw_card_badge(deck, s, badge_lbl, badge_col)

            if c["result_figure"]:
                got = deck.picture(s, str(c["result_figure"]), 0.35, 1.15, 7.7, max_h=4.2)
                ybelow = 1.15 + (got[3] if got else 4.0) + 0.1
                if deep and c["moved"]:
                    deck.text(s, 0.4, ybelow, 7.6, 6.95 - ybelow, [[("How the number moved. ", True, _rgb("#7a4b00"), 11), (c["moved"], False, DT.T_INK, 11)]], 11)
                elif c["changes"]:
                    deck.text(s, 0.4, ybelow, 7.6, 6.95 - ybelow, [[("What would change it. ", True, DT.T_NAVY, 11), (c["changes"], False, DT.T_INK, 11)]], 11)
                rx, rw = 8.3, 4.8
            else:
                rx, rw = 0.45, 12.4

            lead = ", ".join(f["id"] for f in c["findings"]) or "none"
            nxt = ""
            if c["deep"]:
                d = next((x for x in cards if x["id"] == c["deep"]), None)
                if d:
                    nxt = f" Deep dive follows: {d['short']}."
            elif c["no_follow"]:
                nxt = " " + c["no_follow"]

            if len(c["rows"]) > 3 and not deep:
                # Compact 4-column mini-table keeps projector fonts crisp on dense multi-row cards
                y_after = _draw_mini_verdict_table(deck, s, rx, 1.42, rw, c["rows"], rows, short_labels)
                deck.text(
                    s, rx, y_after, rw, max(0.8, 6.9 - y_after),
                    [[("Leads to. ", True, DT.T_NAVY, 11), (f"Findings: {lead}.{nxt}", False, DT.T_INK, 11)]],
                    11,
                )
            else:
                paras = []
                if deep and c["dd_verdict"]:
                    paras.append([("Verdict. ", True, DT.T_NAVY, 11.5), (c["dd_verdict"], False, DT.T_INK, 11.5)])
                for rid in c["rows"]:
                    if rid not in rows:
                        continue
                    r = rows[rid]
                    paras.append(
                        [
                            (f"{short_labels.get(rid, rid)}: {r.status}. ", True, _rgb(SC.STATUS_EDGE.get(r.status, "#333333")), 11.5),
                            (SC.verdict_short(r), False, DT.T_INK, 11.5),
                        ]
                    )
                paras.append([("Leads to. ", True, DT.T_NAVY, 11.5), (f"Findings: {lead}.{nxt}", False, DT.T_INK, 11.5)])

                size = 11.5
                while size > 9.5:
                    need = sum(DT.text_lines("".join(t for t, *_ in pp), rw - 0.1, size) for pp in paras) * size * DT.T_LINE_EM / 72 + 0.15
                    if need <= 5.5:
                        break
                    size -= 0.5
                paras = [[(t, b, col, size) for t, b, col, _ in pp] for pp in paras]
                deck.text(s, rx, 1.42, rw, 5.5, paras, size)
            cmd_src = (c["commands"][-1].split("  #")[0].strip() if c["commands"] else f"analysis/{bundle['analysis_name']}")
            deck.sources(s, ("rerun: " + cmd_src)[:125])

    # Optional Proposed Changes & Action Plan slide
    if bundle.get("proposed_changes"):
        ch_rows = [
            [ch["area"], ch["change"], ch["effect"], ch["impact"], ch["finding"], ch["owner"], ch["gate"]]
            for ch in bundle["proposed_changes"]
        ]
        _draw_table_slide(
            deck,
            "Proposed changes and action plan",
            dict(
                headers=["Area", "Proposed change", "Margin / effect", "Impact", "Finding", "Owner", "Gate"],
                rows=ch_rows,
            ),
            "",
            f"analysis/{bundle['analysis_name']} · findings_register.yaml",
            next_n,
        )

    # Closing slide
    if bundle["conclusions"]:
        s = new_slide("Conclusions and next steps")
        deck.bullets(s, 0.5, 1.25, 12.3, 5.6, bundle["conclusions"], 16)
        deck.sources(s, f"analysis/{bundle['analysis_name']} · analysis/30_requirements/findings_register.yaml")

    deck.prs.save(str(out_path))
    return out_path, deck.problems
