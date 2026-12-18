"""PowerPoint (.pptx) renderer for cardkit, built on tools/deck_template.py (CPSL@Duke_Template.pptx)."""
from __future__ import annotations

import re
import sys
import tempfile
from pathlib import Path

from PIL import Image
from pptx.dml.color import RGBColor
from pptx.util import Pt

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "tools"))

import deck_template as DT  # noqa: E402
from . import report_checks as RC  # noqa: E402
from . import schema as SC  # noqa: E402
from . import visuals as VIS  # noqa: E402

DEFAULT_TEMPLATE = DT.DEFAULT_TEMPLATE


def _repo_rel(p) -> str:
    try:
        return Path(p).resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return str(p)


def _rgb(h: str) -> RGBColor:
    return RGBColor.from_string(h.lstrip("#"))


def _short_sentences(text: str, n: int) -> str:
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return " ".join(parts[:n])


TITLE_MIN_ONE_LINE_PT = 20     # a title shrinks to this before it wraps
TITLE_WRAP_PTS = (18, 16)      # then it wraps to two lines at one of these (the title box holds two lines of 18 pt)


class CardDeck(DT.TemplateDeck):
    """TemplateDeck with the cardkit title rule: a title is never cut off with an ellipsis.

    The title is used whole if it fits on one line at the template's size; else `title_subs` = (full, short) swaps the card's
    full title for its `short:` label; else the title shrinks (down to 20 pt), else it wraps onto two lines (18, then 16 pt).
    What still does not fit is recorded as a layout problem, which `--check` reports as an error."""

    title_subs: tuple[str, str] | None = None
    title_alts: tuple[str, ...] = ()           # further, shorter wordings tried before the title shrinks

    @staticmethod
    def _lines(t: str, pt: float) -> int:
        return DT.text_lines(t, DT.T_TITLE_BOX.width, pt, 0.1, DT.T_TITLE_EM)

    def new_slide(self, title: str):
        cands = [title]
        if self.title_subs and self.title_subs[0] in title:
            cands.append(title.replace(self.title_subs[0], self.title_subs[1], 1))
        cands += list(self.title_alts)
        size, chosen = DT.T_TITLE_PT, None
        for t in cands:
            if self._lines(t, DT.T_TITLE_PT) == 1:
                chosen = t
                break
        n_before = len(self.problems)
        if chosen is None:
            t = cands[-1]
            for pt in range(DT.T_TITLE_PT - 2, TITLE_MIN_ONE_LINE_PT - 1, -2):
                if self._lines(t, pt) == 1:
                    chosen, size = t, pt
                    break
            else:
                for pt in TITLE_WRAP_PTS:
                    if self._lines(t, pt) <= 2:
                        chosen, size = t, pt
                        break
                else:
                    chosen, size = t, TITLE_WRAP_PTS[-1]
        s = super().new_slide(chosen)
        if size != DT.T_TITLE_PT:
            del self.problems[n_before:]          # the parent's "title wraps" message: handled here
            for r in s.shapes.title.text_frame.paragraphs[0].runs:
                r.font.size = Pt(size)
            if self._lines(chosen, size) > 2:
                self.problem(f"title does not fit even on two lines at {size} pt: {chosen!r}")
        return s


def _sentences(text: str) -> list[str]:
    return re.split(r"(?<=[.!?])\s+", text.strip()) if text.strip() else []


def _fit_sentences(text: str, width: float, height: float, pt: float, lead: str = "", limit: int = 4) -> str:
    """The longest run of whole sentences of `text` (at most `limit`, at least one) that fits a box `width` x `height` with `lead`
    in front. Nothing is cut inside a sentence; the full text is in the HTML and the report."""
    parts = _sentences(text)
    best = parts[:1]
    for n in range(2, min(limit, len(parts)) + 1):
        t = lead + " ".join(parts[:n])
        if DT.text_lines(t, width, pt) * pt * DT.T_LINE_EM / 72 + 0.04 <= height:
            best = parts[:n]
        else:
            break
    return " ".join(best)


def _draw_card_badge(deck: DT.TemplateDeck, slide, label: str, fill_hex: str, fg_hex: str = "#ffffff"):
    """Subtle top-right card badge (e.g., 'Card 3/12', 'Deep Dive', 'Budget Table') for easy Q&A navigation."""
    w = max(1.45, min(2.3, 0.11 * len(label) + 0.4))
    x = 13.05 - w
    deck.rect(slide, x, 1.04, w, 0.30, _rgb(fill_hex))
    deck.text(slide, x + 0.06, 1.06, w - 0.12, 0.26, label, 10.5, True, _rgb(fg_hex), one_line=True)


def _draw_mini_verdict_table(deck: DT.TemplateDeck, slide, x: float, y: float, w: float, card_rows: list[str], rows: dict,
                             short_labels: dict, max_h: float = 4.0):
    """A compact 4-column verdict table (item, worst, limit, status) for a card with more than 3 rows. Cells wrap; the font
    shrinks (to 9 pt) to keep every row on the slide; a table that still does not fit is a layout problem."""
    from pptx.util import Inches
    from pptx.enum.text import MSO_ANCHOR

    valid = [rid for rid in card_rows if rid in rows]
    if not valid:
        return y
    col_fracs = [0.34, 0.21, 0.21, 0.24]
    heads = ["Item", "Worst", "Limit", "Status"]
    body = []
    for rid in valid:
        r = rows[rid]
        u = SC.row_unit(r)
        val = f"{r.worst.text} {u}".strip() if r.worst else (f"{r.typ.text} {u}".strip() if r.typ else "-")
        body.append([short_labels.get(rid, rid), val, SC.CH.limit_text(r), r.status])

    def layout(pt):
        hs = []
        for cells in [heads] + body:
            n = max(DT.text_lines(t, w * f - 0.2, pt) for t, f in zip(cells, col_fracs))
            hs.append(0.1 + n * pt * 1.2 / 72)
        return hs
    pt = 10.5
    hs = layout(pt)
    while sum(hs) > max_h and pt > 9:
        pt -= 0.5
        hs = layout(pt)
    if sum(hs) > max_h + DT.T_SLACK_IN:
        deck.problem(f"verdict table needs {sum(hs):.2f} in at {pt:g} pt, more than the {max_h:.2f} in available ({len(valid)} rows)")
    tbl_shape = slide.shapes.add_table(len(body) + 1, 4, Inches(x), Inches(y), Inches(w), Inches(sum(hs)))
    tbl = tbl_shape.table
    for ci, frac in enumerate(col_fracs):
        tbl.columns[ci].width = Inches(w * frac)
    for ri, h in enumerate(hs):
        tbl.rows[ri].height = Inches(h)
    for ci, h in enumerate(heads):
        cell = tbl.cell(0, ci)
        cell.fill.solid()
        cell.fill.fore_color.rgb = DT.T_NAVY
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = cell.text_frame.paragraphs[0]
        p.text = h
        p.font.name = "Arial"
        p.font.size = Pt(pt)
        p.font.bold = True
        p.font.color.rgb = DT.T_WHITE
    for ri, (rid, vals) in enumerate(zip(valid, body), 1):
        r = rows[rid]
        for ci, txt in enumerate(vals):
            cell = tbl.cell(ri, ci)
            cell.fill.solid()
            cell.fill.fore_color.rgb = _rgb(SC.STATUS_FILL.get(r.status, "#eeeeee")) if ci == 3 else (
                _rgb("#ffffff") if ri % 2 == 1 else _rgb("#f5f7fa"))
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = cell.text_frame.paragraphs[0]
            p.text = txt
            p.font.name = "Arial"
            p.font.size = Pt(pt)
            p.font.bold = (ci == 3)
            p.font.color.rgb = _rgb(SC.STATUS_EDGE.get(r.status, "#333333")) if ci == 3 else DT.T_INK
    return y + sum(hs) + 0.14


def _draw_table_slide(deck: DT.TemplateDeck, title: str, tbl: dict, note: str, source: str, slide_num_fn, short: str = "",
                      full: str = ""):
    """Render a budget/summary table onto one or more slides (the template deck pages a long table itself). `full` is the part
    of `title` that `short` replaces when the title is too long (default: the whole title)."""
    headers = tbl.get("headers", [])
    rows = tbl.get("rows", [])
    spec = {"layout": "table", "title": title, "head": headers, "rows": rows, "sources": source}
    if note:
        spec["note"] = note
    num = slide_num_fn()
    deck.where = f"slide {num}"
    # column widths follow the content (a part number is never broken across lines); a word that fits no column is a problem
    body = [[str(c) for c in r] for r in rows]
    widths = RC.column_widths([str(h) for h in headers], body, 12.6, 11.0)
    if widths:
        spec["widths"] = [round(w_, 3) for w_ in widths]
        for r in body[:200]:
            for m in RC.cut_words(r + [""] * (len(widths) - len(r)), widths, 11.0, 0.12, True):
                deck.problem(f"table cell cut: {m}")
    deck.title_subs = (full or title, short) if short else None
    deck.render(spec, num)
    deck.title_subs = None


WIDE_ASPECT = 1.95   # a result figure wider than this (multi-panel charts) gets the full slide width


def _is_wide(path) -> bool:
    w, h = Image.open(path).size
    return w / h > WIDE_ASPECT


def render_pptx(bundle: dict, out_path: Path, template_path: Path | None = None) -> tuple[Path, list[str]]:
    """Render the bundle to a PPTX file on CPSL@Duke_Template.pptx; return (path, layout_problems).

    A layout problem is text that the estimate says does not fit its box (or a title that fits on no line count); nothing is cut
    off to hide it, so `--check` reports every one as an error."""
    svgs = SC.svg_problems(bundle)
    if svgs:
        raise ValueError("; ".join(svgs))
    tpl = template_path or DEFAULT_TEMPLATE
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig_base = out_path.parent / "fig"
    deck = CardDeck(tpl, fig_base)

    def next_n():
        """The number of the slide about to be added (a long table spreads over several slides, so count the slides, not calls)."""
        return len(deck.prs.slides) + 1

    def new_slide(title: str):
        num = next_n()
        deck.where = f"slide {num}"
        deck.title_subs = None
        return deck.new_slide(title)

    def card_slide(full: str, short: str, suffix: str, plain_suffix: str | None = None):
        """A slide titled `<full>: <suffix>`, else `<short>: <suffix>`, else `<short>: <plain_suffix>` (see CardDeck)."""
        num = next_n()
        deck.where = f"slide {num}"
        deck.title_subs = (full, short)
        deck.title_alts = (f"{short}: {plain_suffix}",) if plain_suffix else ()
        s_ = deck.new_slide(f"{full}: {suffix}")
        deck.title_subs, deck.title_alts = None, ()
        return s_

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
                deck.text(s, 6.25, 1.18 + got[3] + 0.08, 6.75, max(0.5, 6.95 - (1.18 + got[3] + 0.08)), ctx["system_caption"], 10.5, False, DT.T_GREY)
        else:
            deck.text(s, 0.45, 1.18, 12.4, 5.7, paras, 13.5)
        deck.sources(s, f"analysis/{bundle['analysis_name']} · {Path(bundle['source_yaml']).name}")

    # Overview map: groups in columns, five to a slide (a sixth group starts another slide), every row shown
    groups = [g for g in bundle["groups"] if g.get("rows")]
    if groups:
        core = [rid for c in cards if not c["outside"] for rid in c["rows"] if rid in rows]
        cnt: dict[str, int] = {}
        for rid in core:
            cnt[rows[rid].status] = cnt.get(rows[rid].status, 0) + 1
        n_survey = sum(1 for c in cards if c["kind"] in ("survey", "table") and not c["outside"])
        n_dd = sum(1 for c in cards if c["kind"] == "deep_dive")
        pages = [groups[i:i + 5] for i in range(0, len(groups), 5)]
        for pi, shown_groups in enumerate(pages):
            title = "Survey overview: what was checked, by group" + (f" ({pi + 1} of {len(pages)})" if len(pages) > 1 else "")
            s = new_slide(title)
            header_runs = [
                (f"{len(core)} survey rows in {len(groups)} groups, answered by {n_survey} cards and {n_dd} deep dives.  ", False, DT.T_INK, 12.5)
            ] + [(f"{st} {cnt[st]}   ", True, _rgb(SC.STATUS_EDGE.get(st, "#333333")), 12.5) for st in SC.STATUS_ORDER if st in cnt]
            deck.text(s, 0.4, 1.1, 12.5, 0.55, [header_runs])
            total_w = 12.6
            gap = 0.08
            colw = (total_w - gap * (len(shown_groups) - 1)) / len(shown_groups)
            x0 = 0.35
            for gi, g in enumerate(shown_groups):
                x = x0 + gi * (colw + gap)
                is_out = bool(g.get("outside"))
                deck.rect(s, x, 1.72, colw, 0.42, _rgb("#8a8f98") if is_out else DT.T_NAVY)
                deck.text(s, x + 0.06, 1.75, colw - 0.12, 0.36, g["name"], 12.5, True, DT.T_WHITE)
                g_rows = [rid for rid in g["rows"] if rid in rows]
                row_h = min(0.58, 4.18 / max(len(g_rows), 1) - 0.06)
                shown_rows, more = g_rows, 0
                if row_h < 0.34:                       # too many rows for the column: the rest is counted, not dropped silently
                    row_h = 0.34
                    fit = int(4.18 // (row_h + 0.06)) - 1
                    shown_rows, more = g_rows[:fit], len(g_rows) - fit
                for k, rid in enumerate(shown_rows):
                    r = rows[rid]
                    y = 2.24 + k * (row_h + 0.06)
                    deck.rect(s, x, y, colw, row_h, _rgb(SC.STATUS_FILL.get(r.status, "#eeeeee")))
                    deck.rect(s, x, y, 0.07, row_h, _rgb(SC.STATUS_EDGE.get(r.status, "#666666")))
                    deck.text(s, x + 0.12, y + 0.01, colw - 0.18, row_h * 0.64, short_labels.get(rid, rid), 9.5, True)
                    deck.text(s, x + 0.12, y + row_h * 0.62, colw - 0.18, row_h * 0.36, r.status, 9, False, _rgb(SC.STATUS_EDGE.get(r.status, "#555555")), one_line=True)
                if more:
                    deck.text(s, x, 2.24 + len(shown_rows) * (row_h + 0.06), colw, 0.3, f"and {more} more rows (see the cards)", 10, False, DT.T_GREY)
            deck.text(
                s, 0.4, 6.5, 12.5, 0.45,
                "Each group is answered by evidence cards: question & diagram/table, then result & verdict arithmetic. Deep dives follow flagged cards.",
                11.5, False, DT.T_GREY,
            )
            deck.sources(s, f"analysis/{bundle['analysis_name']}/coverage.yaml (status by tools/coverage.py)")

    # Optional Attention Required: Flagged Gaps & Next Steps slide (grouped by finding/card so it stays concise)
    att = bundle.get("attention_items") or []
    if att:
        grouped: list[dict] = []
        by_key: dict[tuple[str, str], dict] = {}
        for it in att:
            key = (it["card_id"], it["finding"])
            item_txt = (f"{it['lead']} " if it.get("lead") else "") + (f"{it['label']} ({it['cases']}; margin {it['margin']})" if it.get("cases") and it["margin"]
                                                                       else f"{it['label']} ({it['margin']})" if it["margin"] else it["label"])
            if key not in by_key:
                rec = dict(
                    card=it["card_short"],
                    finding=SC.finding_label(it),
                    status=it["status"],
                    items=[item_txt],
                    deep_dive=it.get("deep_dive_short", ""),
                    next_step=it["next_step"],
                )
                by_key[key] = rec
                grouped.append(rec)
            else:
                rec = by_key[key]
                rec["items"].append(item_txt)
                if it.get("deep_dive_short") and not rec["deep_dive"]:
                    rec["deep_dive"] = it["deep_dive_short"]
                if SC.STATUS_ORDER.index(it["status"]) < SC.STATUS_ORDER.index(rec["status"]):
                    rec["status"] = it["status"]
        att_rows = [
            [
                g["finding"],
                g["status"],
                "; ".join(g["items"][:3]) + (f" (+{len(g['items']) - 3} more)" if len(g["items"]) > 3 else ""),
                (
                    (f"[{g['deep_dive']}] " if (g["deep_dive"] and g["deep_dive"] not in (g["next_step"] or "")) else "")
                    + (g["next_step"] or "See card")
                ),
            ]
            for g in grouped
        ]
        _draw_table_slide(
            deck,
            "Attention required: flagged gaps & next steps",
            dict(headers=["Finding", "Worst", "Flagged items (margin)", "Recommended next step"], rows=att_rows),
            "Every Gap and Marginal row from the survey grouped by finding, traced to deep dives and next steps.",
            _repo_rel(bundle["source_yaml"]),
            next_n,
            short="Flagged gaps & next steps",
        )

    # Optional Deep-Dive Recommendations slide (traces deep dives directly to flagged findings & next steps)
    dd_recs = bundle.get("deep_recommendations") or []
    if dd_recs:
        dd_rows = [
            [
                r["short"],
                ", ".join(r["findings"]) + (f" ({', '.join(r['raised_labels'][:3])})" if r["raised_labels"] else ""),
                r["verdict"],
                r["next_step"],
            ]
            for r in dd_recs
        ]
        _draw_table_slide(
            deck,
            "Deep-dive recommendations (traced to findings)",
            dict(headers=["Deep dive", "Traced findings & rows", "Recommendation", "Next step"], rows=dd_rows),
            "Recommendations produced by completed deep dives, traced directly back to flagged breadth rows and findings.",
            _repo_rel(bundle["source_yaml"]),
            next_n,
            short="Deep-dive recommendations",
        )

    # Optional Decisions slide
    if bundle["decisions"]:
        d_rows = [["Decision", "Recommendation", "Needed by"]] + [
            [d["question"], d["recommendation"], d["gate"]] for d in bundle["decisions"]
        ]
        _draw_table_slide(
            deck, "Decisions needed", dict(headers=d_rows[0], rows=d_rows[1:]), "", _repo_rel(bundle["source_yaml"]), next_n
        )

    # Per-card slides
    total_cards = len(cards)
    for card_idx, c in enumerate(cards, 1):
        deep = c["kind"] == "deep_dive"
        is_table = c["kind"] == "table"
        short = c["short"]
        full = c["title"]
        badge_lbl = f"Deep Dive · {card_idx}/{total_cards}" if deep else (f"Budget · {card_idx}/{total_cards}" if is_table else f"Card {card_idx}/{total_cards}")
        badge_col = "#8a5300" if deep else ("#1f5fa8" if is_table else "#2c4a75")

        # Table-first / budget card
        src_cmd = c["commands"][-1] if c["commands"] else f"analysis/{bundle['analysis_name']}"
        vis_tbl = (c["visual"] or {}).get("table") if (c["visual"] or {}).get("type") == "table" else None
        vis_tbl = vis_tbl if vis_tbl and vis_tbl.get("headers") else None
        vis2_tbl = (c["visual2"] or {}).get("table") if (c["visual2"] or {}).get("type") == "table" else None
        vis2_tbl = vis2_tbl if vis2_tbl and vis2_tbl.get("headers") else None
        res_tbl = c["result_table"] if c["result_table"] and c["result_table"].get("headers") else None
        if is_table:
            first = vis_tbl or res_tbl
            if first:
                note = _fit_sentences(c["question"] + (" " + c["result_note"] if c["result_note"] else ""), 12.5, 0.9, 11, limit=3)
                _draw_table_slide(deck, full, first, note, src_cmd, next_n, short=short)
            if vis2_tbl:
                _draw_table_slide(
                    deck,
                    vis2_tbl.get("title") or f"{full}: detail table",
                    vis2_tbl,
                    vis2_tbl.get("note", ""),
                    src_cmd,
                    next_n,
                    short=short,
                    full=full,
                )
            if vis_tbl and res_tbl:                       # both: the HTML and the report show both, so the deck does too
                _draw_table_slide(deck, f"{full}: result table", res_tbl, "", src_cmd, next_n, short=short, full=full)
            if not c["result_figure"] and not c["rows"]:
                continue
        else:
            if vis_tbl:
                _draw_table_slide(deck, f"{full}: budget table", vis_tbl, "", src_cmd, next_n, short=short, full=full)
            if vis2_tbl:
                _draw_table_slide(
                    deck,
                    vis2_tbl.get("title") or f"{full}: detail table",
                    vis2_tbl,
                    vis2_tbl.get("note", ""),
                    src_cmd,
                    next_n,
                    short=short,
                    full=full,
                )

        # Slide A: What was checked + visual (when visual is an image/circuit/formula)
        vis1 = c["visual"]
        if vis1 and vis1["type"] != "table" and vis1.get("png"):
            s = card_slide(full, short, "what was checked")
            _draw_card_badge(deck, s, badge_lbl, badge_col)
            tag = (
                "Deep dive of " + ", ".join(c["raised_by"])
                if deep
                else ("Outside core slice" if c["outside"] else "Rows: " + ", ".join(c["rows"]))
            )
            deck.text(s, 0.4, 1.08, 8.5 if len(tag) < 90 else 9.0, 0.3 if len(tag) < 90 else 0.5, tag, 11, True, _rgb("#7a4b00") if deep else DT.T_GREY)
            pics = [vis1["png"]] + ([c["visual2"]["png"]] if c["visual2"] and c["visual2"].get("png") else [])
            sizes = [Image.open(pp).size for pp in pics]
            aspect = sum(w for w, _ in sizes) / len(sizes) / max(sum(h for _, h in sizes), 1)
            roles = VIS.roles_note(vis1, c["visual2"], max_names=10)
            legend = roles or (c["visual_note"] or "See diagram.")

            eq_png = None
            if c.get("equations"):
                eq_dir = Path(tempfile.mkdtemp(prefix="cardkit_eq_"))
                wide = aspect > 1.45
                ew = 12.6 if wide else 4.2
                ecols = 2 if wide else 1
                eqs = VIS.split_equations(c["equations"])
                eh = VIS.equation_panel_height(len(eqs), ecols, ew)
                panel = VIS.draw_equation_panel(eq_dir / f"eq_{c['id']}.png", eqs, ew, eh, ecols)
                eq_png = panel["png"]
                if not panel["fits"]:
                    deck.problem(f"Governing Equations panel of card '{c['id']}' does not fit at {panel['pt']:g} pt")
            if aspect > 1.45:
                y = 1.42
                hmax = ((4.45 - eh) if eq_png else 4.0) / len(pics)
                for pp in pics:
                    got = deck.picture(s, str(pp), 0.35, y, 12.6, max_h=hmax, centre=True)
                    if got:
                        y += got[3] + 0.05
                if eq_png:
                    got_eq = deck.picture(s, str(eq_png), 0.35, y, 12.6, max_h=eh + 0.05, centre=True)
                    if got_eq:
                        y += got_eq[3] + 0.04
                ytxt = min(max(y + 0.05, 5.0), 5.65)
                bw, bh = 4.05, 6.95 - ytxt
                items = [("Question. ", _fit_sentences(c["question"], bw, bh, 10.5, "Question. ")),
                         ("What was run. ", _fit_sentences(c["model"], bw, bh, 10.5, "What was run. ")),
                         ("Diagram notes. ", legend if roles else _fit_sentences(legend, bw, bh, 10.5, "Diagram notes. "))]
                for k, (h_, t_) in enumerate(items):
                    deck.text(s, 0.4 + k * 4.2, ytxt, bw, bh, [[(h_, True, DT.T_NAVY, 10.5), (t_, False, DT.T_INK, 10.5)]], 10.5)
            else:
                y = 1.45
                avail = 5.45
                for k, pp in enumerate(pics):
                    got = deck.picture(s, str(pp), 0.35, y, 8.3, max_h=(avail if len(pics) == 1 else avail * (0.45 if k == 0 else 0.55)))
                    if got:
                        y += got[3] + 0.08
                bw = 4.2
                bh = (6.95 - eh - 0.1 - 1.45) if eq_png else 5.4   # card badge owns top-right (y 1.04..1.34); reserve bottom for equations if present
                pt_r = 10.5 if eq_png else 11.5
                paras = [[("Question. ", True, DT.T_NAVY, pt_r), (_fit_sentences(c["question"], bw, bh / 3, pt_r, "Question. "), False, DT.T_INK, pt_r)],
                         [("What was run. ", True, DT.T_NAVY, pt_r), (_fit_sentences(c["model"], bw, bh / 3.5, pt_r, "What was run. "), False, DT.T_INK, pt_r)],
                         [("Diagram notes. ", True, DT.T_NAVY, pt_r), (legend if roles else _fit_sentences(legend, bw, bh / 3.5, pt_r, "Diagram notes. "), False, DT.T_INK, pt_r)]]
                deck.text(s, 8.85, 1.45, bw, bh, paras, pt_r)
                if eq_png:
                    deck.picture(s, str(eq_png), 8.85, 6.95 - eh, bw, max_h=eh + 0.05)
            deck.sources(s, c["open_tool"] or (c["commands"][-1] if c["commands"] else ""))

        # A result table of a card that is not a table card has its own slide before the verdict
        if res_tbl and not is_table:
            _draw_table_slide(deck, f"{full}: result table", res_tbl, _fit_sentences(c["result_note"], 12.5, 0.9, 11, limit=3) if c["result_note"] else "",
                              src_cmd, next_n, short=short, full=full)

        # Slide B: Result & verdict
        if c["result_figure"] or c["rows"] or (deep and c["dd_verdict"]):
            sts = sorted(
                {rows[r].status for r in c["rows"] if r in rows},
                key=lambda z: SC.STATUS_ORDER.index(z) if z in SC.STATUS_ORDER else 99,
            )
            word = " / ".join(sts[:2]) if sts else ""
            lead = ", ".join(f["id"] for f in c["findings"]) or "none"
            nxt = ""
            if c["deep"]:
                d = next((x for x in cards if x["id"] == c["deep"]), None)
                if d:
                    nxt = f" Deep dive follows: {d['short']}."
            elif c["no_follow"]:
                nxt = " " + c["no_follow"]
            cmd_src = (c["commands"][-1].split("  #")[0].strip() if c["commands"] else f"analysis/{bundle['analysis_name']}")
            below_note = None
            if deep and c["moved"]:
                below_note = ("How the number moved. ", _rgb("#7a4b00"), c["moved"])
            elif c.get("next_step"):
                below_note = ("Next step. ", DT.T_NAVY, c["next_step"])
            elif c["changes"]:
                below_note = ("What would change it. ", DT.T_NAVY, c["changes"])

            def verdict_body(s, rx, rw, top=1.42, bottom=6.9):
                if len(c["rows"]) > 3 and not deep:
                    # Compact 4-column mini-table keeps projector fonts crisp on dense multi-row cards
                    y_after = _draw_mini_verdict_table(deck, s, rx, top, rw, c["rows"], rows, short_labels, max_h=bottom - top - 0.9)
                    deck.text(s, rx, y_after, rw, max(0.8, bottom - y_after),
                              [[("Leads to. ", True, DT.T_NAVY, 11), (f"Findings: {lead}.{nxt}", False, DT.T_INK, 11)]], 11)
                    return y_after + 0.2 + 11 * DT.T_LINE_EM / 72 * DT.text_lines(f"Leads to. Findings: {lead}.{nxt}", rw - 0.1, 11)
                paras = []
                if deep and c["dd_verdict"]:
                    paras.append([("Verdict. ", True, DT.T_NAVY, 11.5), (c["dd_verdict"], False, DT.T_INK, 11.5)])
                for rid in c["rows"]:
                    if rid not in rows:
                        continue
                    r = rows[rid]
                    paras.append([(f"{short_labels.get(rid, rid)}: {r.status}. ", True, _rgb(SC.STATUS_EDGE.get(r.status, "#333333")), 11.5),
                                  (SC.verdict_short(r, c.get("case_labels"), (c.get("row_lead") or {}).get(rid, "")), False, DT.T_INK, 11.5)])
                paras.append([("Leads to. ", True, DT.T_NAVY, 11.5), (f"Findings: {lead}.{nxt}", False, DT.T_INK, 11.5)])
                size = 11.5
                avail = bottom - top
                while size > 9.5:
                    need = sum(DT.text_lines("".join(t for t, *_ in pp), rw - 0.1, size) for pp in paras) * size * DT.T_LINE_EM / 72 + 0.15
                    if need <= avail:
                        break
                    size -= 0.5
                paras = [[(t, b, col, size) for t, b, col, _ in pp] for pp in paras]
                deck.text(s, rx, top, rw, avail, paras, size)
                return top + min(avail, need)

            def verdict_extra(s, y0, bottom=6.9):
                """What the verdict slide of a wide chart carries besides the verdict: the arithmetic behind each status (margin and
                rule of coverage.yaml) on the left, the inputs, corners and commands on the right, so the slide is not nearly empty."""
                avail = bottom - y0 - 0.1
                if avail < 0.8:
                    return
                lw_, rw_ = 6.15, 5.95
                left = [[("Why these statuses. ", True, DT.T_NAVY, 10)]]
                for rid in c["rows"]:
                    if rid in rows and rid in c["verdicts"]:
                        ln = c["verdicts"][rid]["lines"]
                        left.append([(f"{short_labels.get(rid, rid)}: ", True, DT.T_INK, 10),
                                     (" ".join(ln[-2:] if len(ln) > 2 else ln[-1:]), False, DT.T_INK, 10)])
                right = [[("Inputs. ", True, DT.T_NAVY, 10)]]
                for inp in c["inputs"]:
                    sh = inp.get("sheet")
                    right.append([("• " + inp["text"] + (f" ({sh['id']}, p. {sh['page']})" if sh and sh.get("page") else ""), False, DT.T_INK, 10)])
                if c["corners"]:
                    right.append([("Corners. ", True, DT.T_NAVY, 10)])
                    right += [[("• " + t_, False, DT.T_INK, 10)] for t_ in c["corners"]]
                if c["commands"]:
                    right.append([("Run. ", True, DT.T_NAVY, 10)])
                    right += [[("• " + t_.split("  #")[0], False, DT.T_GREY, 9)] for t_ in c["commands"]]

                def need(pp, w, size):
                    return sum(DT.text_lines("".join(t for t, *_ in q), w - 0.1, size) for q in pp) * size * DT.T_LINE_EM / 72 + 0.1

                def fit(pp, w, keep_head=1):
                    """The paragraphs that fit `avail` at 10 pt, else at 9 pt (whole paragraphs; the rest is in the HTML)."""
                    for size in (10, 9.5, 9):
                        scaled = [[(t, b, col, min(sz, size) if sz > 9 else sz) for t, b, col, sz in q] for q in pp]
                        if need(scaled, w, size) <= avail:
                            return scaled, size, 0
                    size = 9
                    scaled = [[(t, b, col, min(sz, size) if sz > 9 else sz) for t, b, col, sz in q] for q in pp]
                    keep = list(scaled)
                    more = [[("(and 99 more in the HTML and the report)", False, DT.T_GREY, 9)]]    # the line that reports what was dropped
                    while len(keep) > keep_head + 1 and need(keep + more, w, size) > avail:
                        keep.pop()
                    return keep, size, len(scaled) - len(keep)
                for pp, x_, w_ in ((left, 0.45, lw_), (right, 6.85, rw_)):
                    if len(pp) <= 1:
                        continue
                    shown, size, dropped = fit(pp, w_)
                    if dropped:
                        shown.append([(f"(and {dropped} more in the HTML and the report)", False, DT.T_GREY, 9)])
                    deck.text(s, x_, y0 + 0.1, w_, avail, shown, size)

            wide = bool(c["result_figure"]) and _is_wide(c["result_figure"])
            suffix = f"result, {word}" if word else "result"
            s = card_slide(full, short, suffix if not wide else "result", "result")
            _draw_card_badge(deck, s, badge_lbl, badge_col)
            if c["result_figure"] and wide:
                # a multi-panel chart is drawn across the whole slide; the verdict follows on its own slide
                got = deck.picture(s, str(c["result_figure"]), 0.35, 1.42, 12.6, max_h=4.6, centre=True)
                ybelow = 1.42 + (got[3] if got else 4.0) + 0.1
                if below_note:
                    h_, col_, t_ = below_note
                    deck.text(s, 0.4, ybelow, 12.5, max(0.4, 6.95 - ybelow), [[(h_, True, col_, 11), (t_, False, DT.T_INK, 11)]], 11)
                deck.sources(s, "rerun: " + cmd_src)
                s = card_slide(full, short, f"verdict, {word}" if word else "verdict", "verdict")
                _draw_card_badge(deck, s, badge_lbl, badge_col)
                if deep:
                    # Dedicated 2-column executive layout for Deep Dive verdict + recommendation + traceability
                    deck.rect(s, 0.42, 1.42, 6.20, 5.40, _rgb("#eef4fb"))
                    deck.rect(s, 0.42, 1.42, 0.08, 5.40, DT.T_NAVY)
                    rec_paras = []
                    if c["dd_verdict"]:
                        rec_paras.append([("Recommendation. ", True, DT.T_NAVY, 12), (c["dd_verdict"], False, DT.T_INK, 11.5)])
                    if c.get("next_step"):
                        rec_paras.append([("Next step. ", True, _rgb("#1b5e20"), 11.5), (c["next_step"], False, DT.T_INK, 11)])
                    if c["raised_by"]:
                        rlabs = ", ".join(short_labels.get(r, r) for r in c["raised_by"])
                        rec_paras.append([("Traced from. ", True, _rgb("#7a4b00"), 11), (f"{rlabs} (Findings: {lead})", False, DT.T_INK, 10.5)])
                    if c["findings"]:
                        for fobj in c["findings"][:3]:
                            rec_paras.append([(f"• {fobj['id']}{SC.severity_suffix(fobj)}: ", True, DT.T_NAVY, 10), (fobj["what"], False, DT.T_INK, 10)])
                    if c["changes"]:
                        rec_paras.append([("Board impact. ", True, DT.T_NAVY, 10.5), (c["changes"], False, DT.T_INK, 10)])
                    deck.text(s, 0.62, 1.52, 5.88, 5.20, rec_paras, 11)
                    # Right column: How the number moved + Inputs + Run
                    r_paras = []
                    if c["moved"]:
                        r_paras.append([("How the number moved. ", True, _rgb("#7a4b00"), 11), (c["moved"], False, DT.T_INK, 10.5)])
                    if c["inputs"]:
                        r_paras.append([("Inputs & datasheets.", True, DT.T_NAVY, 10.5)])
                        for inp in c["inputs"]:
                            sh = inp.get("sheet")
                            r_paras.append([("• " + inp["text"] + (f" ({sh['id']}, p. {sh['page']})" if sh and sh.get("page") else ""), False, DT.T_INK, 9.5)])
                    if c["commands"]:
                        r_paras.append([("Run.", True, DT.T_NAVY, 10)])
                        for cmd in c["commands"]:
                            r_paras.append([("• " + cmd.split("  #")[0], False, DT.T_GREY, 9)])
                    deck.text(s, 6.85, 1.45, 5.95, 5.38, r_paras, 10.5)
                else:
                    yv = verdict_body(s, 0.45, 12.4)
                    verdict_extra(s, yv)
            elif c["result_figure"]:
                got = deck.picture(s, str(c["result_figure"]), 0.35, 1.15, 7.7, max_h=4.2)
                ybelow = 1.15 + (got[3] if got else 4.0) + 0.1
                if below_note:
                    h_, col_, t_ = below_note
                    deck.text(s, 0.4, ybelow, 7.6, max(0.4, 6.95 - ybelow), [[(h_, True, col_, 11), (t_, False, DT.T_INK, 11)]], 11)
                verdict_body(s, 8.3, 4.8)
            else:
                verdict_body(s, 0.45, 12.4)
            deck.sources(s, "rerun: " + cmd_src)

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
            f"analysis/{bundle['analysis_name']} · spec/findings.yaml",
            next_n,
        )

    # Closing slide
    if bundle["conclusions"]:
        s = new_slide("Conclusions and next steps")
        deck.bullets(s, 0.5, 1.25, 12.3, 5.6, bundle["conclusions"], 16)
        deck.sources(s, f"analysis/{bundle['analysis_name']} · spec/findings.yaml")

    deck.prs.save(str(out_path))
    deck.problems += RC.pptx_problems(out_path)          # fonts under the minimum, cut table cells (report_checks.py)
    return out_path, deck.problems
