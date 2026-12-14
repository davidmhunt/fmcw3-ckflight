"""Shared 16:9 deck template for every analysis deck.

Five layouts: title, bullet, figure, table, decisions. All slides are drawn on the blank
layout of python-pptx's default template with explicit text boxes, so the geometry below is
the single source of truth for both rendering and the overflow estimate.

A deck whose deck.yaml has `template: <path>` is drawn on that pptx instead (see
`TemplateDeck` below), with the extra layouts outline, summary, figure_pair, figure_bullets
and followup, and for the parts-availability deck (par-14) glance, method, outline_status and
steps.
"""
from __future__ import annotations

import csv
import math
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

REPO = Path(__file__).resolve().parent.parent
DEFAULT_TEMPLATE = REPO / "tools" / "templates" / "CPSL@Duke_Template.pptx"
SLIDE_W_IN = 13.333
SLIDE_H_IN = 7.5

LAYOUTS = ("title", "bullet", "figure", "table", "decisions")

# Average glyph width as a fraction of the font size (sans serif, mixed text), line height as
# a multiple of the font size, and extra space after each paragraph in points.
CHAR_WIDTH_EM = 0.52
LINE_HEIGHT_EM = 1.2
PARA_SPACE_PT = 6.0
BOX_PAD_IN = 0.1  # left/right/top/bottom inset of a text box

NAVY = RGBColor(0x1F, 0x2A, 0x44)
GREY = RGBColor(0x55, 0x55, 0x55)
ACCENT = RGBColor(0xC0, 0x39, 0x2B)


@dataclass(frozen=True)
class Box:
    left: float
    top: float
    width: float
    height: float


@dataclass(frozen=True)
class LayoutSpec:
    title_box: Box
    title_pt: int
    body_box: Box | None  # bullets, figure, or table area
    body_pt: int


_TITLE = Box(0.6, 0.35, 12.1, 1.0)
_BODY = Box(0.6, 1.6, 12.1, 5.2)

SPECS: dict[str, LayoutSpec] = {
    "title": LayoutSpec(Box(0.9, 2.4, 11.5, 1.6), 44, Box(0.9, 4.2, 11.5, 1.4), 20),
    "bullet": LayoutSpec(_TITLE, 32, _BODY, 22),
    "figure": LayoutSpec(_TITLE, 32, Box(0.6, 1.5, 12.1, 5.4), 18),
    "table": LayoutSpec(_TITLE, 32, _BODY, 14),
    "decisions": LayoutSpec(_TITLE, 32, _BODY, 20),
}


def estimate_lines(text: str, width_in: float, font_pt: float) -> int:
    """Wrapped line count of one paragraph in a box of the given usable width."""
    usable_pt = max(width_in - 2 * BOX_PAD_IN, 0.1) * 72
    chars_per_line = max(int(usable_pt / (font_pt * CHAR_WIDTH_EM)), 1)
    return max(1, math.ceil(len(text) / chars_per_line))


def estimate_height_in(paragraphs: list[str], width_in: float, font_pt: float) -> float:
    """Height in inches the paragraphs need, including box insets."""
    lines = sum(estimate_lines(p, width_in, font_pt) for p in paragraphs)
    pts = lines * font_pt * LINE_HEIGHT_EM + len(paragraphs) * PARA_SPACE_PT
    return pts / 72 + 2 * BOX_PAD_IN


def _bullet_text(b: str) -> str:
    return "• " + b  # bullet glyph plus space counts toward width


def overflow_problems(slide: dict) -> list[str]:
    """Return a message per text box of `slide` that the estimate says overflows."""
    layout = slide.get("layout")
    if layout not in SPECS:
        return []
    spec = SPECS[layout]
    out: list[str] = []
    title = str(slide.get("title", ""))
    need = estimate_height_in([title], spec.title_box.width, spec.title_pt)
    if need > spec.title_box.height:
        out.append(f"title overflows ({need:.2f} in needed, {spec.title_box.height:.2f} in box)")
    if layout in ("bullet", "decisions"):
        paras = [_bullet_text(str(b)) for b in slide.get("bullets", [])]
        need = estimate_height_in(paras, spec.body_box.width, spec.body_pt)
        if need > spec.body_box.height:
            out.append(f"bullets overflow ({need:.2f} in needed, {spec.body_box.height:.2f} in box)")
    elif layout == "title":
        sub = [str(b) for b in slide.get("bullets", [])]
        if sub:
            need = estimate_height_in(sub, spec.body_box.width, spec.body_pt)
            if need > spec.body_box.height:
                out.append(f"subtitle overflows ({need:.2f} in needed, {spec.body_box.height:.2f} in box)")
    return out


def table_problems(rows: list[list[str]]) -> list[str]:
    """Estimate whether a CSV table fits the table layout (row height from the wrapped cells)."""
    spec = SPECS["table"]
    if not rows:
        return ["table is empty"]
    ncols = max(len(r) for r in rows)
    col_w = spec.body_box.width / ncols
    total = 0.0
    for r in rows:
        total += max(estimate_height_in([c], col_w, spec.body_pt) for c in r) + 0.05
    if total > spec.body_box.height:
        return [f"table overflows ({total:.2f} in needed, {spec.body_box.height:.2f} in box)"]
    return []


def read_csv(path: Path) -> list[list[str]]:
    with open(path, newline="") as f:
        return [row for row in csv.reader(f)]


def _text(slide, box: Box, paras: list[str], pt: int, *, color=NAVY, bold=False):
    tb = slide.shapes.add_textbox(Inches(box.left), Inches(box.top), Inches(box.width), Inches(box.height))
    tf = tb.text_frame
    tf.word_wrap = True
    for i, p in enumerate(paras):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.space_after = Pt(PARA_SPACE_PT)
        run = para.add_run()
        run.text = p
        run.font.size = Pt(pt)
        run.font.bold = bold
        run.font.color.rgb = color
    return tb


def new_presentation() -> Presentation:
    prs = Presentation()
    prs.slide_width = Inches(SLIDE_W_IN)
    prs.slide_height = Inches(SLIDE_H_IN)
    return prs


def add_slide(prs, slide: dict, build_dir: Path) -> None:
    """Append one slide described by a deck.yaml entry."""
    layout = slide["layout"]
    spec = SPECS[layout]
    s = prs.slides.add_slide(prs.slide_layouts[6])  # blank
    title = str(slide.get("title", ""))
    _text(s, spec.title_box, [title], spec.title_pt, bold=True)
    bullets = [str(b) for b in slide.get("bullets", [])]
    if layout in ("bullet", "decisions"):
        color = ACCENT if layout == "decisions" else NAVY
        if layout == "decisions":
            # accent bar marks the "decisions needed" layout
            bar = s.shapes.add_shape(1, Inches(0), Inches(0), Inches(0.25), Inches(SLIDE_H_IN))
            bar.fill.solid()
            bar.fill.fore_color.rgb = ACCENT
            bar.line.fill.background()
        _text(s, spec.body_box, [_bullet_text(b) for b in bullets], spec.body_pt, color=NAVY if layout == "bullet" else color)
    elif layout == "title":
        if bullets:
            _text(s, spec.body_box, bullets, spec.body_pt, color=GREY)
    elif layout == "figure":
        pic_path = build_dir / slide["figure"]
        b = spec.body_box
        pic = s.shapes.add_picture(str(pic_path), Inches(b.left), Inches(b.top))
        # fit inside the body box, keep aspect, centre
        scale = min(Inches(b.width) / pic.width, Inches(b.height) / pic.height)
        pic.width, pic.height = int(pic.width * scale), int(pic.height * scale)
        pic.left = int(Inches(b.left) + (Inches(b.width) - pic.width) / 2)
        pic.top = int(Inches(b.top) + (Inches(b.height) - pic.height) / 2)
    elif layout == "table":
        rows = read_csv(build_dir / slide["table"])
        b = spec.body_box
        ncols = max(len(r) for r in rows)
        gt = s.shapes.add_table(len(rows), ncols, Inches(b.left), Inches(b.top), Inches(b.width), Inches(0.4 * len(rows)))
        for ri, r in enumerate(rows):
            for ci in range(ncols):
                cell = gt.table.cell(ri, ci)
                cell.text = r[ci] if ci < len(r) else ""
                for p in cell.text_frame.paragraphs:
                    for run in p.runs:
                        run.font.size = Pt(spec.body_pt)
    note = slide.get("note")
    if note:
        s.notes_slide.notes_text_frame.text = str(note)


# ---------------------------------------------------------------------------------------------
# Template decks (`template: <path>` in deck.yaml): the Rev A look on the CPSL@Duke template.
#
# The template's title slide and its "Body slide Type 1" layout (title, red rule, Duke logo) are
# kept; its sample slides are dropped and the theme's shape shadows removed. Everything on a body
# slide is drawn with explicit text boxes and rectangles, so the geometry below is the single
# source of truth for the drawing and for the overflow check: `template_problems` draws the deck
# into a throw-away presentation and collects a message for every title that wraps and every text
# that the estimate says does not fit its box.
# ---------------------------------------------------------------------------------------------
TEMPLATE_LAYOUTS = ("title", "bullet", "decisions", "outline", "summary", "figure", "figure_pair",
                    "figure_bullets", "figure_table", "table", "followup", "glance", "method", "outline_status",
                    "steps")

FONT = "Arial"
T_NAVY = RGBColor(0x01, 0x21, 0x69)
T_INK = RGBColor(0x22, 0x22, 0x22)
T_GREY = RGBColor(0x59, 0x59, 0x59)
T_LIGHT = RGBColor(0xF2, 0xF4, 0xF8)
T_RULE = RGBColor(0xD0, 0xD5, 0xDD)
T_WHITE = RGBColor(0xFF, 0xFF, 0xFF)
T_AMBER = RGBColor(0xFF, 0xF0, 0xC7)
T_AMBER_TEXT = RGBColor(0x8A, 0x5A, 0x00)

_GREYCHIP = (RGBColor(0xE3, 0xE7, 0xEE), T_INK)
_GREENCHIP = (RGBColor(0xD8, 0xEE, 0xD8), T_INK)
_ORANGECHIP = (RGBColor(0xFC, 0xE1, 0xC8), T_INK)
_REDCHIP = (RGBColor(0xF6, 0xC6, 0xC6), T_INK)
CHIPS: dict[str, tuple[RGBColor, RGBColor]] = {  # label: (fill, text)
    "Both": (T_NAVY, T_WHITE),
    "2-RX": (RGBColor(0x00, 0x7A, 0x87), T_WHITE),
    "1-RX": (RGBColor(0xC8, 0x6B, 0x00), T_WHITE),
    "Part number only": _GREYCHIP, "No board change": _GREYCHIP, "Not bought": _GREYCHIP,
    "New footprint": (RGBColor(0xFF, 0xE2, 0x9A), T_INK),
    "Circuit change": _REDCHIP, "Footprint + circuit": _REDCHIP, "New board variant": _REDCHIP,
    "Not fitted": (RGBColor(0xC9, 0xC9, 0xC9), T_INK),
    "JLC stock": _GREENCHIP, "JLC stock (pre-bought)": _GREENCHIP,
    "JLC stock (pre-order)": _ORANGECHIP, "JLC global sourcing": _ORANGECHIP,
    # status vocabulary of the design-review standard (docs/design-review-decks.md)
    "Meets": _GREENCHIP, "Marginal": (RGBColor(0xFF, 0xE2, 0x9A), T_INK), "Not checked yet": _GREYCHIP,
    "Decision needed": (RGBColor(0xD6, 0xE4, 0xF7), T_INK),
    "Needs a replacement": _REDCHIP,   # route of the sourcing report (par-21)
    "DigiKey, hand-solder": (RGBColor(0xEE, 0xDD, 0xF3), T_INK),
    # stock status of the parts-availability deck (par-14), worst first; "Cannot build 3" is drawn
    # as the "Cannot build" chip (a trailing board count is dropped for the lookup)
    "Cannot build": (RGBColor(0xC6, 0x28, 0x28), T_WHITE),
    "No spare": (RGBColor(0xEF, 0x6C, 0x00), T_WHITE),
    "Low margin": (RGBColor(0xF9, 0xA8, 0x25), T_INK),
    "No stock data": (RGBColor(0x7E, 0x57, 0xC2), T_WHITE),
    "In stock": (RGBColor(0x2E, 0x7D, 0x32), T_WHITE),
    # requirements deck (spec-01): kind of requirement, what the board does today, who owns an open item
    "Requirement": (T_NAVY, T_WHITE), "Requirement and goal": (T_NAVY, T_WHITE),
    "Goal": (RGBColor(0x00, 0x7A, 0x87), T_WHITE), "Firmware requirement": (RGBColor(0x00, 0x7A, 0x87), T_WHITE),
    "Planning value": _GREYCHIP, "Deliverable": (RGBColor(0xEE, 0xDD, 0xF3), T_INK),
    "Meets": _GREENCHIP, "Meets, thin margin": _ORANGECHIP, "Gap": _REDCHIP,
    "Not checked yet": _GREYCHIP, "Not applicable": _GREYCHIP,
    "You": (T_NAVY, T_WHITE), "Analysis": (RGBColor(0x00, 0x7A, 0x87), T_WHITE),
    "Firmware": (RGBColor(0xC8, 0x6B, 0x00), T_WHITE),
    # RF level plan (33_rf_chain): the result of a check against its limit
    "Pass": _GREENCHIP, "Marginal": _ORANGECHIP, "Fail": _REDCHIP, "Information": _GREYCHIP,
    # design-review decks (docs/design-review-decks.md): a result the user has to settle, not a pass or fail
    "Decision needed": (RGBColor(0xD6, 0xE4, 0xF5), T_INK), "Gap / Fails": _REDCHIP, "Fails": _REDCHIP,
    # a comparison with a reference that is not a limit (tools/deckkit.py rule: reference): neither a Gap nor a Meets
    "Above reference floor": _ORANGECHIP, "Below reference floor": (RGBColor(0xD6, 0xE4, 0xF5), T_INK),
    "At reference floor": (RGBColor(0xFF, 0xF0, 0xC7), T_INK),
    # the same against a minimum-type reference (wrong side below it)
    "Below reference minimum": _ORANGECHIP, "Above reference minimum": (RGBColor(0xD6, 0xE4, 0xF5), T_INK),
    "At reference minimum": (RGBColor(0xFF, 0xF0, 0xC7), T_INK),
}

# Table cell colours, named in deck.yaml (`fill`, `fill_sign`).
CELL_COLOURS = {
    "good": RGBColor(0xD8, 0xEE, 0xD8), "warn": RGBColor(0xFF, 0xF0, 0xC7),
    "bad": RGBColor(0xF6, 0xD0, 0xD0), "neutral": RGBColor(0xEE, 0xEE, 0xEE),
    "orange": RGBColor(0xFC, 0xE1, 0xC8), "lavender": RGBColor(0xE6, 0xDD, 0xF5),
    "lilac": RGBColor(0xEE, 0xDD, 0xF3), "blue": RGBColor(0xD6, 0xE4, 0xF7),
}


def chip_key(label: str) -> str:
    """The CHIPS entry a chip label is drawn with: "1-RX: JLC stock" is the JLC stock chip and
    "Cannot build 3" the Cannot build chip."""
    key = label.split(": ", 1)[-1]
    if key not in CHIPS:
        head, _, tail = key.rpartition(" ")
        if head in CHIPS and tail.isdigit():
            return head
    return key

# Text estimate on the template: Arial measured on the Rev A render (a 53-character 28 pt bold
# title takes 9.9 in; 89 characters at 11 pt take 6.5 in).
T_CHAR_EM = 0.50
T_TITLE_EM = 0.49
T_LINE_EM = 1.15
T_SLACK_IN = 0.03
T_TITLE_BOX = Box(0.139, 0.157, 10.455, 0.780)  # the layout's title placeholder
T_TITLE_PT = 28
T_RIGHT_EDGE = 13.333
T_BODY_BOTTOM = 7.0  # sources line starts at 7.05

# Title slide of the template: box 0 is the title, box 1 the subtitle.
T_TITLE_SLIDE_TITLE = Box(0.547, 0.305, 12.170, 1.450)
T_TITLE_SLIDE_TITLE_PT = 32
T_TITLE_SLIDE_SUB = Box(0.917, 2.958, 11.5, 1.406)


def _plain(para) -> str:
    return para if isinstance(para, str) else "".join(r[0] for r in para)


def text_lines(s: str, width_in: float, pt: float, pad: float = 0.02, em: float = T_CHAR_EM) -> int:
    """Wrapped line count of a string (newlines start a new line) in a box `width_in` wide."""
    cpl = max(int((max(width_in - 2 * pad, 0.1)) * 72 / (pt * em)), 1)
    return sum(_wrapped(p, cpl) for p in s.split("\n"))


def _wrapped(par: str, cpl: int) -> int:
    """Lines of one paragraph wrapped greedily at word boundaries, `cpl` characters to a line (a word
    longer than a line is broken). A renderer wraps at spaces, so this counts more lines than
    len / cpl does when a long word is pushed to the next line."""
    lines, cur = 1, 0
    for w in par.split(" "):
        n = len(w)
        if cur == 0:
            cur = n
        elif cur + 1 + n <= cpl:
            cur += 1 + n
        else:
            lines += 1
            cur = n
        while cur > cpl:  # a word wider than the box breaks across lines
            lines += 1
            cur -= cpl
    return lines


def text_height_in(s: str, width_in: float, pt: float, pad: float = 0.02, em: float = T_CHAR_EM) -> float:
    return text_lines(s, width_in, pt, pad, em) * pt * T_LINE_EM / 72


def image_size_in(path: Path) -> tuple[float, float]:
    from PIL import Image
    with Image.open(path) as im:
        return im.width / 96.0, im.height / 96.0  # only the aspect ratio is used


def _chips_of(v) -> list[str]:
    return [str(x) for x in v] if isinstance(v, list) else [str(v)]


def _colour_key(k) -> str:
    """YAML reads yes and no as booleans: a fill rule may name them either way."""
    return {True: "yes", False: "no"}.get(k, str(k)).lower()


def cell_fill(slide: dict):
    """A function (col, value) -> RGBColor | None from the slide's `fill` and `fill_sign` rules.

    fill:      {col: {leading word: colour name}}   the cell's text starts with the word
    fill_sign: [cols] or {cols: [..], bad_if_positive: true}   numbers over 0 red, others green
    """
    words = {int(c): {_colour_key(w): n for w, n in m.items()} for c, m in (slide.get("fill") or {}).items()}
    sign = slide.get("fill_sign")
    if isinstance(sign, list):
        sign = {"cols": sign}
    sign_cols = {int(c) for c in (sign or {}).get("cols", [])}
    bad_pos = (sign or {}).get("bad_if_positive", True)

    def f(col: int, value) -> RGBColor | None:
        if col in words:
            low = str(value).strip().lower()
            for w, name in words[col].items():
                if low.startswith(w):
                    return CELL_COLOURS.get(name)  # an unknown name is reported by fill_problems
        if col in sign_cols:
            try:
                x = float(str(value).split()[0])
            except (ValueError, IndexError):
                return None
            good, bad = CELL_COLOURS["good"], CELL_COLOURS["bad"]
            return (bad if x > 0.0005 else good) if bad_pos else (good if x > 0 else bad)
        return None
    return f


def fill_problems(slide: dict) -> list[str]:
    out = []
    for c, m in (slide.get("fill") or {}).items():
        for w, name in m.items():
            if name not in CELL_COLOURS:
                out.append(f"fill colour {name!r} for {w!r} is not one of {', '.join(CELL_COLOURS)}")
    return out


def split_rows(rows: list, heights: list[float], max_h: float) -> list[list[int]]:
    """Indexes of `rows` per page: rows are packed in order until the next would pass `max_h`."""
    pages: list[list[int]] = []
    cur: list[int] = []
    used = 0.0
    for i, h in enumerate(heights):
        if cur and used + h > max_h:
            pages.append(cur)
            cur, used = [], 0.0
        cur.append(i)
        used += h
    pages.append(cur)
    return pages


def _sources_text(src) -> str:
    return "; ".join(str(x) for x in src) if isinstance(src, list) else str(src)


class TemplateDeck:
    """Draws a deck.yaml slide list on the template. `problems` collects the check messages."""

    def __init__(self, template: Path, build: Path):
        self.build = build
        self.prs = Presentation(str(template))
        self.problems: list[str] = []
        self.where = ""
        self._title_slide = self.prs.slides[0] if len(self.prs.slides) else None
        ids = self.prs.slides._sldIdLst
        for sld in list(ids)[1:]:  # keep the title slide; drop the sample body and ending slides
            self.prs.part.drop_rel(sld.rId)
            ids.remove(sld)

    # ------------------------------------------------------------------ primitives
    def problem(self, msg: str) -> None:
        self.problems.append(f"{self.where}: {msg}")

    def new_slide(self, title: str):
        s = self.prs.slides.add_slide(self.prs.slide_layouts[1])  # Body slide Type 1
        s.shapes.title.text = title
        # Name the layout's font on the run: where the renderer has no Arial it then substitutes a
        # metric-compatible face (Liberation, Nimbus) as it does for every other text on the slide,
        # and not the much wider DejaVu Sans that the placeholder's inherited font fell back to.
        for r in s.shapes.title.text_frame.paragraphs[0].runs:
            r.font.name = FONT
            r.font.bold = True
            r.font.size = Pt(T_TITLE_PT)
        lines = text_lines(title, T_TITLE_BOX.width, T_TITLE_PT, 0.1, T_TITLE_EM)
        if lines > 1:
            self.problem("title wraps to a second line; shorten it to fit on one line")
        return s

    def text(self, slide, x, y, w, h, content, size=14, bold=False, color=T_INK, align=PP_ALIGN.LEFT,
             anchor=MSO_ANCHOR.TOP, one_line=False):
        """content: a string, or a list of paragraphs; a paragraph is a string or a list of
        (text, bold, color, size) runs. Records a problem when the estimate says it does not fit."""
        tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = anchor
        for m in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
            setattr(tf, m, Inches(0.02))
        need = 0.04
        paras = content if isinstance(content, list) else [content]
        for i, para in enumerate(paras):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.alignment = align
            runs = para if isinstance(para, list) else [(para, bold, color, size)]
            for t, b, c, sz in runs:
                r = p.add_run()
                r.text = t
                r.font.size = Pt(sz)
                r.font.bold = b
                r.font.color.rgb = c
                r.font.name = FONT
            pt = max(r[3] for r in runs)
            n = text_lines(_plain(para), w, pt)
            need += n * pt * T_LINE_EM / 72
            if one_line and n > 1:
                self.problem(f"text must stay on one line: {_plain(para)[:50]!r}")
        if need > h + T_SLACK_IN:
            first = _plain(paras[0])[:40] if paras else ""
            self.problem(f"text overflows its box ({need:.2f} in needed, {h:.2f} in box): {first!r}")
        return tb

    def rect(self, slide, x, y, w, h, fill, shape=MSO_SHAPE.RECTANGLE):
        s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
        s.fill.solid()
        s.fill.fore_color.rgb = fill
        s.line.fill.background()
        st = s._element.find(qn("p:style"))  # the theme adds a shadow through the shape style
        if st is not None:
            s._element.remove(st)
        return s

    def chip(self, slide, x, y, w, label, h=0.27, size=10.5):
        key = chip_key(label)  # "1-RX: JLC stock" is drawn as the JLC stock chip
        if key not in CHIPS:
            self.problem(f"unknown chip {label!r}")
            return
        fill, fg = CHIPS[key]
        s = self.rect(slide, x, y, w, h, fill, MSO_SHAPE.ROUNDED_RECTANGLE)
        s.adjustments[0] = 0.5
        tf = s.text_frame
        for m in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
            setattr(tf, m, Inches(0.03))
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        r = p.add_run()
        r.text = label
        r.font.size = Pt(size)
        r.font.color.rgb = fg
        r.font.name = FONT
        r.font.bold = label in ("Both", "2-RX", "1-RX")
        if text_lines(label, w, size, 0.03) > 1:
            self.problem(f"chip {label!r} does not fit on one line")

    def badge(self, slide, x, y, d, label, fill=T_NAVY, size=12):
        c = self.rect(slide, x, y, d, d, fill, MSO_SHAPE.OVAL)
        tf = c.text_frame
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        r = p.add_run()
        r.text = label
        r.font.size = Pt(size)
        r.font.bold = True
        r.font.color.rgb = T_WHITE
        if len(label) * size * T_CHAR_EM * 1.1 / 72 > d:
            self.problem(f"badge {label!r} does not fit its circle")

    def figure_path(self, ref) -> Path | None:
        """A figure is a file in build/, or a path from the repo root (another analysis' figure)."""
        for p in (self.build / str(ref), REPO / str(ref)):
            if p.is_file():
                return p
        self.problem(f"missing figure build/{ref}")
        return None

    def picture(self, slide, ref, x, y, w, max_h=None, centre=False, right=None):
        """Place a figure `w` wide, shrunk to `max_h` if taller; returns (left, top, width, height)
        in inches, or None when missing. A shrunk figure is centred on the slide (`centre`) or kept
        against the right edge `right`."""
        p = self.figure_path(ref)
        if p is None:
            return None
        iw, ih = image_size_in(p)
        pw = w
        ph = pw * ih / iw
        if max_h is not None and ph > max_h:
            pw, ph = pw * max_h / ph, max_h
            if centre:
                x = (T_RIGHT_EDGE - pw) / 2
            elif right is not None:
                x = right - pw
        slide.shapes.add_picture(str(p), Inches(x), Inches(y), width=Inches(pw), height=Inches(ph))
        return x, y, pw, ph

    def sources(self, slide, src) -> None:
        if src:
            self.text(slide, 0.3, 7.05, 12.8, 0.4,
                      [[("Sources: ", True, T_GREY, 10), (_sources_text(src), False, T_GREY, 10)]])

    def caption(self, slide, x, y, w, content, size=11.5):
        self.text(slide, x, y, w, max(T_BODY_BOTTOM - y, 0.3), content, size, False, T_GREY)

    @staticmethod
    def bullets_height(items, w, size=13) -> float:
        """Height in inches that `items` need as bullets in a box `w` wide (0 for none)."""
        if not items:
            return 0.0
        return 0.04 + sum(text_lines("•  " + str(t), w, size) for t in items) * size * T_LINE_EM / 72

    def bullets(self, slide, x, y, w, h, items, size=13):
        self.text(slide, x, y, w, h, [[("•  ", True, T_NAVY, size), (str(t), False, T_INK, size)] for t in items])

    # ------------------------------------------------------------------ layouts
    def render(self, slide: dict, index: int) -> None:
        layout = slide.get("layout")
        self.where = f"slide {index} ({slide.get('title', '?')!r})"
        if layout not in TEMPLATE_LAYOUTS:
            self.problem(f"layout {layout!r} not one of {', '.join(TEMPLATE_LAYOUTS)}")
            return
        if not slide.get("title"):
            self.problem("missing title")
        s = getattr(self, f"_{layout}")(slide)
        note = slide.get("note")
        if note and s is not None and layout in ("title", "bullet", "decisions", "table", "outline"):
            s.notes_slide.notes_text_frame.text = str(note)

    def _title(self, slide):
        s = self._title_slide
        if s is None or getattr(self, "_title_done", False):
            self.problem("a template deck takes one title slide, and it must come first")
            return None
        self._title_done = True
        boxes = [sh for sh in s.shapes if sh.has_text_frame]

        def set_text(shape, value, size=None):
            p = shape.text_frame.paragraphs[0]
            if not p.runs:
                p.add_run()
            p.runs[0].text = value
            for r in p.runs[1:]:
                r._r.getparent().remove(r._r)
            if size:
                p.runs[0].font.size = Pt(size)
            for extra in shape.text_frame.paragraphs[1:]:
                extra._p.getparent().remove(extra._p)

        # Name the size: the template's run inherits it, and LibreOffice renders that wider than the mockup did.
        set_text(boxes[0], str(slide.get("title", "")), size=T_TITLE_SLIDE_TITLE_PT)
        t = str(slide.get("title", ""))
        b = T_TITLE_SLIDE_TITLE
        if text_height_in(t, b.width, T_TITLE_SLIDE_TITLE_PT, 0.1, T_TITLE_EM) + 0.2 > b.height + T_SLACK_IN:
            self.problem("title overflows the template's title box")
        sub = slide.get("subtitle") or " ".join(str(x) for x in slide.get("bullets", []))
        if sub:
            pt = slide.get("subtitle_pt", 22)
            set_text(boxes[1], str(sub), size=pt)
            b = T_TITLE_SLIDE_SUB
            if text_height_in(str(sub), b.width, pt, 0.1) + 0.2 > b.height + T_SLACK_IN:
                self.problem("subtitle overflows the template's subtitle box")
        return s

    def _bullet(self, slide):
        s = self.new_slide(str(slide.get("title", "")))
        self.bullets(s, 0.6, 1.4, 12.1, 5.5, slide.get("bullets", []), 18)
        self.sources(s, slide.get("sources"))
        return s

    _decisions = _bullet

    # ---- outline
    OL_X = [0.3, 0.85, 7.6, 8.95, 10.95]
    OL_W = [0.45, 6.6, 1.25, 1.9, 2.25]

    def _outline_header(self, s, y, heads):
        for i, h in enumerate(heads):
            self.text(s, self.OL_X[i], y, self.OL_W[i], 0.28, h, 11.5, True, T_GREY,
                      PP_ALIGN.CENTER if i != 1 else PP_ALIGN.LEFT)
        y += 0.3
        self.rect(s, 0.3, y, 12.9, 0.02, T_NAVY)
        return y + 0.05

    def _outline_rows(self, s, items, y, n, rh):
        for it in items:
            if "section" in it:
                self.text(s, 0.85, y + 0.03, 12, 0.3, str(it["section"]), 12.5, True, T_NAVY)
                y += 0.32
                continue
            n = int(it.get("n", n))
            if n % 2 == 0:
                self.rect(s, 0.3, y, 12.9, rh, T_LIGHT)
            self.badge(s, self.OL_X[0] + 0.06, y + (rh - 0.36) / 2, 0.36, str(n))
            self.text(s, self.OL_X[1], y + 0.02, self.OL_W[1], rh,
                      [[(str(it["title"]), True, T_INK, 14)], [(str(it.get("why", "")), False, T_GREY, 11)]])
            if text_lines(str(it["title"]), self.OL_W[1], 14) > 1:
                self.problem(f"decision {n}: the title must stay on one line")
            for col, key in ((2, "boards"), (3, "change"), (4, "bought")):
                raw = it.get(key, "")
                if isinstance(raw, dict):  # plain text instead of a chip: {text, small}
                    paras = [[(str(raw.get("text", "")), False, T_INK, 11)]]
                    if raw.get("small"):
                        paras.append([(str(raw["small"]), False, T_GREY, 9)])
                    self.text(s, self.OL_X[col], y + 0.02, self.OL_W[col], rh - 0.02, paras,
                              anchor=MSO_ANCHOR.MIDDLE)
                    continue
                vals = _chips_of(raw)
                if len(vals) == 1:
                    self.chip(s, self.OL_X[col] + 0.05, y + (rh - 0.27) / 2, self.OL_W[col] - 0.1, vals[0])
                else:
                    for k, v in enumerate(vals):
                        self.chip(s, self.OL_X[col] + 0.05, y + (rh - 0.52) / 2 + k * 0.28,
                                  self.OL_W[col] - 0.1, v, h=0.24, size=9.5)
            y += rh
            n += 1
        return y, n

    def _outline(self, slide):
        s = self.new_slide(str(slide.get("title", "")))
        if slide.get("col_x") and slide.get("col_w"):  # per-slide column geometry (5 entries each)
            self.OL_X, self.OL_W = [float(v) for v in slide["col_x"]], [float(v) for v in slide["col_w"]]
        heads = slide.get("heads") or ["#", "Decision", "Boards", "Board change", "How it is bought"]
        y = self._outline_header(s, 1.18, heads)
        y, _ = self._outline_rows(s, slide.get("rows", []), y, int(slide.get("start", 1)),
                                  float(slide.get("row_h", 0.6)))
        if y > T_BODY_BOTTOM + T_SLACK_IN:
            self.problem(f"rows run past the slide ({y:.2f} in, limit {T_BODY_BOTTOM:.2f} in)")
        fu = slide.get("followups")
        if fu:
            y += 0.2
            self.text(s, 0.85, y, 12, 0.3, [[(str(fu.get("heading", "Follow-ups")), True, T_NAVY, 12.5),
                                              ("   " + str(fu.get("note", "")), False, T_GREY, 11)]])
            y += 0.34
            fx, fw = [0.85, 8.6, 10.0], [7.6, 1.3, 3.2]
            for i, h in enumerate(fu.get("head") or ["Follow-up", "From item", "Where it is closed"]):
                self.text(s, fx[i], y, fw[i], 0.26, h, 11, True, T_GREY)
            y += 0.28
            self.rect(s, 0.85, y, 12.35, 0.015, T_NAVY)
            y += 0.04
            rows = fu.get("rows", [])
            # the outline slide has no sources line, so the table may use the slide down to 7.3 in;
            # a long table steps its text down from 10.5 to 9 pt before it is called too tight
            frh = min(0.33, (7.3 - y) / max(len(rows), 1))
            pt = 10.5 if frh >= 0.26 else 9.0
            bd = 0.25 if frh >= 0.26 else 0.2
            if frh < 0.2:
                self.problem(f"{len(rows)} follow-up rows do not fit under the outline (row {frh:.2f} in)")
            for i, r in enumerate(rows):
                if i % 2 == 0:
                    self.rect(s, 0.85, y, 12.35, frh, T_LIGHT)
                self.text(s, 0.9, y, 7.9, frh, str(r["what"]), pt, anchor=MSO_ANCHOR.MIDDLE, one_line=True)
                self.badge(s, 9.08, y + (frh - bd) / 2, bd, str(r["frm"]), fill=T_GREY, size=pt - 2)
                self.text(s, 10.0, y, 3.2, frh, str(r["where"]), pt, False, T_GREY,
                          anchor=MSO_ANCHOR.MIDDLE, one_line=True)
                y += frh
        self.__dict__.pop("OL_X", None)  # back to the class geometry for the next outline
        self.__dict__.pop("OL_W", None)
        self.sources(s, slide.get("sources"))
        return s

    def tag_chip(self, s, tag, x=0.4, y=1.25) -> float:
        """The navy tag chip ("Requirement 3", "Method 2") under the title; returns the x after it."""
        w = max(1.3, len(str(tag)) * 11 * 0.55 / 72 + 0.45)
        c = self.rect(s, x, y, w, 0.3, T_NAVY, MSO_SHAPE.ROUNDED_RECTANGLE)
        c.adjustments[0] = 0.5
        tf = c.text_frame
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        p0 = tf.paragraphs[0]
        p0.alignment = PP_ALIGN.CENTER
        r = p0.add_run()
        r.text = str(tag)
        r.font.size = Pt(11)
        r.font.bold = True
        r.font.color.rgb = T_WHITE
        r.font.name = FONT
        return x + w + 0.12

    # ---- summary: labelled rows on the left, a figure and its caption on the right
    # Optional keys: pills (chip labels in a row under the title), val_w (width of the value column, 3.65),
    # size (row text size, 12.5), fig_x (left of the figure), fig_w (its width), fig_h (its largest height),
    # gap (space between rows, 0.24 in; 0.12 for a dense item slide of nine rows).
    # `tag` (summary, figure, steps and table): a navy chip under the title naming what the slide traces to
    # ("Requirement 3", "Method 2"); the body starts below it.
    def _summary(self, slide):
        s = self.new_slide(str(slide.get("title", "")))
        y = 1.3
        pills = slide.get("pills") or []
        tag = slide.get("tag")  # e.g. "Requirement 3": a navy chip ahead of the pills, so the item is easy to track
        if pills or tag:
            px = 0.4
            if tag:
                px = self.tag_chip(s, tag, px)
            for p in pills:
                w = max(1.3, len(str(p)) * 10.5 * 0.5 / 72 + 0.45)
                self.chip(s, px, 1.25, w, str(p), h=0.3, size=11)
                px += w + 0.12
            y = 1.75
        val_w = float(slide.get("val_w", 3.65))
        size = float(slide.get("size", 12.5))
        lh = size * 1.2 / 72 + 0.003
        gap = float(slide.get("gap", 0.24))   # space between rows; a dense item slide (nine rows) sets less
        for lab, val in slide.get("rows", []):
            paras = [str(p) for p in (val if isinstance(val, list) else [val])]
            lines = sum(text_lines(p, val_w, size) for p in paras)
            self.text(s, 0.4, y, 1.55, 0.3, str(lab), 11, True, T_NAVY, one_line=True)
            self.text(s, 1.95, y - 0.02, val_w, lines * lh + 0.06, paras, size)
            y += (lh + 0.01) * lines + gap
            self.rect(s, 0.4, y - gap / 2, 1.55 + val_w, 0.01, T_RULE)
        if y - gap / 2 > T_BODY_BOTTOM:
            self.problem(f"rows run past the slide ({y - gap / 2:.2f} in, limit {T_BODY_BOTTOM:.2f} in)")
        if slide.get("figure"):
            default = val_w == 3.65 and "fig_x" not in slide
            fx = float(slide.get("fig_x", 5.75 if default else 0.4 + 1.55 + val_w + 0.25))
            pic = self.picture(s, slide["figure"], fx, 1.45, w=float(slide.get("fig_w", 7.4 if default else 13.0 - fx - 0.15)),
                               max_h=float(slide.get("fig_h", 5.2)))
            if pic and slide.get("caption"):
                self.caption(s, fx + 0.1, pic[1] + pic[3] + 0.1, 7.2 if default else 13.0 - fx - 0.2, str(slide["caption"]))
        self.sources(s, slide.get("sources"))
        return s

    # ---- figure_table: a figure on top, a small table under it (rows listed in `highlight` coloured)
    def _figure_table(self, slide):
        s = self.new_slide(str(slide.get("title", "")))
        head = [str(h) for h in slide.get("head") or []]
        rows = [[str(c) for c in r] for r in slide.get("rows") or []]
        if not head or not rows:
            self.problem("figure_table needs 'head' and 'rows'")
            return s
        n = len(head)
        widths = [float(w) for w in slide.get("widths") or [12.4 / n] * n]
        size = float(slide.get("size", 12))
        rh = float(slide.get("row_h", 0.36))
        th = rh * (len(rows) + 1)
        cap = str(slide.get("caption", ""))
        cap_h = text_height_in(cap, 12.4, 11.5) + 0.06 if cap else 0.0
        top = T_BODY_BOTTOM - th - cap_h - 0.08
        pic = self.picture(s, slide.get("figure", ""), 0.5, 1.2, w=float(slide.get("fig_w", 8.5)),
                           max_h=max(1.5, top - 1.2 - 0.1), centre=True)
        x0 = (T_RIGHT_EDGE - sum(widths)) / 2
        y = top
        xs = [x0]
        for w in widths[:-1]:
            xs.append(xs[-1] + w)
        for i, h in enumerate(head):
            self.text(s, xs[i], y, widths[i], rh, h, 10.5, True, T_GREY, anchor=MSO_ANCHOR.MIDDLE)
        y += rh
        self.rect(s, x0, y - 0.02, sum(widths), 0.02, T_NAVY)
        hot = {int(i) for i in slide.get("highlight") or []}
        for ri, r in enumerate(rows):
            if ri in hot:
                box = self.rect(s, x0, y, sum(widths), rh, CELL_COLOURS["warn"], MSO_SHAPE.ROUNDED_RECTANGLE)
                box.adjustments[0] = 0.15
            elif ri % 2 == 0:
                self.rect(s, x0, y, sum(widths), rh, T_LIGHT)
            for i, v in enumerate(r + [""] * (n - len(r))):
                self.text(s, xs[i] + 0.06, y, widths[i] - 0.12, rh, v, size, ri in hot or i == 0, T_INK,
                          anchor=MSO_ANCHOR.MIDDLE, one_line=True)
            y += rh
        if cap:
            self.caption(s, 0.5, y + 0.05, 12.4, cap)
        self.sources(s, slide.get("sources"))
        return s

    # ---- figures
    def _figure(self, slide):
        s = self.new_slide(str(slide.get("title", "")))
        w = float(slide.get("width", 12.3))
        x = float(slide.get("x", 0.5 if "width" not in slide else (T_RIGHT_EDGE - w) / 2))
        tag = slide.get("tag")
        if tag:
            self.tag_chip(s, tag)
        y = float(slide.get("y", 1.65 if tag else 1.25))
        # leave room under the figure for its bullets (13 pt, 12.1 in wide)
        need = self.bullets_height(slide.get("bullets"), 12.1, 13)
        cap = slide.get("caption") or slide.get("note")
        if cap and not slide.get("bullets"):
            need = text_height_in(str(cap), 12.1, 11.5) + 0.04
        pic = self.picture(s, slide.get("figure", ""), x, y, w=w, max_h=max(2.0, min(5.2, T_BODY_BOTTOM - y - 0.1 - need)),
                           centre=True)
        if pic:
            lx, ly, pw, ph = pic
            ny = float(slide["note_y"]) if "note_y" in slide else ly + ph + 0.1
            if slide.get("bullets"):
                self.bullets(s, 0.6, ny, 12.1, T_BODY_BOTTOM - ny, slide["bullets"], 13)
            elif slide.get("caption") or slide.get("note"):
                self.caption(s, 0.6, ny, 12.1, str(slide.get("caption") or slide.get("note")))
        self.sources(s, slide.get("sources"))
        return s

    def _figure_pair(self, slide):
        s = self.new_slide(str(slide.get("title", "")))
        figs = slide.get("figures") or []
        if len(figs) != 2:
            self.problem("figure_pair needs 'figures' with two entries")
            return s
        need = self.bullets_height(slide.get("bullets"), 12.1, 13)
        mh = max(2.0, min(5.0, T_BODY_BOTTOM - 1.4 - 0.1 - need))
        a = self.picture(s, figs[0], 0.4, 1.3, w=6.15, max_h=mh)
        b = self.picture(s, figs[1], 6.75, 1.3, w=6.15, max_h=mh)
        if a and b:
            ny = 1.4 + max(a[3], b[3])
            if slide.get("bullets"):
                self.bullets(s, 0.6, ny, 12.1, T_BODY_BOTTOM - ny, slide["bullets"], 13)
            elif slide.get("caption") or slide.get("note"):
                self.caption(s, 0.6, ny, 12.1, str(slide.get("caption") or slide.get("note")))
        self.sources(s, slide.get("sources"))
        return s

    def _figure_bullets(self, slide):
        s = self.new_slide(str(slide.get("title", "")))
        fw = float(slide.get("fig_w", 5.4))
        pic = self.picture(s, slide.get("figure", ""), 0.4, 1.3, w=fw, max_h=5.6)
        if pic:
            x = 0.4 + pic[2] + 0.3
            self.bullets(s, x, 1.4, 13.0 - x, 5.5, slide.get("bullets", []), 14)
        self.sources(s, slide.get("sources"))
        return s

    # ---- table, split across slides
    def _table(self, slide):
        head, rows = slide.get("head"), slide.get("rows")
        ref = slide.get("table") or slide.get("data")
        if rows is None:
            f = self.build / str(ref) if ref else None
            if f is None or not f.is_file():
                self.problem(f"missing table build/{ref}" if ref else "table needs 'rows' or a 'table' csv")
                return self.new_slide(str(slide.get("title", "")))
            data = read_csv(f)
            head, rows = (head or data[0]), data[1:]
        head = [str(h) for h in (head or [])]
        rows = [[str(c) for c in r] for r in rows]
        ncols = max([len(head)] + [len(r) for r in rows]) if (head or rows) else 0
        if not ncols or not rows:
            self.problem("table is empty")
            return self.new_slide(str(slide.get("title", "")))
        widths = [float(w) for w in slide.get("widths") or [12.6 / ncols] * ncols]
        if len(widths) != ncols:
            self.problem(f"widths has {len(widths)} entries for {ncols} columns")
            widths = [12.6 / ncols] * ncols
        if sum(widths) > 12.65:
            self.problem(f"column widths add up to {sum(widths):.2f} in, more than the 12.65 in of the slide")
        head += [""] * (ncols - len(head))
        size = float(slide.get("size", 11))
        tag = slide.get("tag")
        top = 1.65 if tag else 1.22     # a tagged table starts below its chip and has that much less height
        max_h = float(slide.get("max_h", 5.3)) - (top - 1.22)
        bold_first = bool(slide.get("bold_first", True))
        for m in fill_problems(slide):
            self.problem(m)
        fill = cell_fill(slide)

        def height(row):
            row = row + [""] * (ncols - len(row))
            n = max(text_lines(c, w - 0.12, size) for c, w in zip(row, widths))  # as the cell box is drawn
            return 0.1 + n * size / 72 * 1.25

        hs = [height(r) for r in rows]
        for r, h in zip(rows, hs):
            if h > max_h:
                self.problem(f"row {r[0][:30]!r} needs {h:.2f} in, more than max_h {max_h:.2f} in")
        pages = split_rows(rows, hs, max_h)
        xs = [0.35]
        for w in widths[:-1]:
            xs.append(xs[-1] + w)
        title = str(slide.get("title", ""))
        s = None
        for pi, page in enumerate(pages):
            t = title if len(pages) == 1 else f"{title} ({pi + 1} of {len(pages)})"
            s = self.new_slide(t)
            if tag:
                self.tag_chip(s, tag)
            y = top
            for i, hd in enumerate(head):
                self.text(s, xs[i], y, widths[i], 0.45, hd, 10.5, True, T_GREY, anchor=MSO_ANCHOR.BOTTOM)
            y += 0.48
            self.rect(s, 0.35, y, sum(widths), 0.02, T_NAVY)
            y += 0.04
            for k, ri in enumerate(page):
                row = rows[ri] + [""] * (ncols - len(rows[ri]))
                rh = hs[ri]
                if k % 2 == 0:
                    self.rect(s, 0.35, y, sum(widths), rh, T_LIGHT)
                for i, v in enumerate(row):
                    c = fill(i, v)
                    if c is not None:
                        box = self.rect(s, xs[i] + 0.03, y + 0.03, widths[i] - 0.06, rh - 0.06, c,
                                        MSO_SHAPE.ROUNDED_RECTANGLE)
                        box.adjustments[0] = 0.15
                    self.text(s, xs[i] + 0.06, y, widths[i] - 0.12, rh, v, size, bold_first and i == 0, T_INK,
                              anchor=MSO_ANCHOR.MIDDLE)
                y += rh
            if y > T_BODY_BOTTOM + T_SLACK_IN:
                self.problem(f"table runs past the slide ({y:.2f} in); lower max_h")
            if slide.get("note") and pi == len(pages) - 1:
                self.caption(s, 0.4, y + 0.08, 12.5, str(slide["note"]), 11)
            self.sources(s, slide.get("sources"))
        return s

    # ---- follow-up: the "Open follow-up" tag and its labelled fields
    def _followup(self, slide):
        s = self.new_slide(str(slide.get("title", "")))
        tag = str(slide.get("tag", "Open follow-up"))
        box = self.rect(s, 0.4, 1.2, 2.3, 0.32, T_AMBER, MSO_SHAPE.ROUNDED_RECTANGLE)
        box.adjustments[0] = 0.5
        tf = box.text_frame
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        r = tf.paragraphs[0].add_run()
        r.text = tag
        r.font.size, r.font.bold, r.font.color.rgb, r.font.name = Pt(12), True, T_AMBER_TEXT, FONT
        tf.paragraphs[0].alignment = PP_ALIGN.CENTER
        fig_w = float(slide.get("fig_w", 5.6))
        has_fig = bool(slide.get("figure"))
        tw = 12.5 - (fig_w + 0.3 if has_fig else 0)
        y = 1.7
        for lab, val in slide.get("fields", []):
            paras = [str(p) for p in (val if isinstance(val, list) else [val])]
            lines = sum(text_lines(p, tw - 1.8, 12.5) for p in paras)
            self.text(s, 0.4, y, 1.8, 0.3, str(lab), 11.5, True, T_NAVY, one_line=True)
            self.text(s, 2.2, y - 0.02, tw - 1.8, lines * 0.21 + 0.06, paras, 12.5)
            y += 0.22 * lines + 0.24
            self.rect(s, 0.4, y - 0.12, tw, 0.01, T_RULE)
        if y - 0.12 > T_BODY_BOTTOM:
            self.problem(f"fields run past the slide ({y - 0.12:.2f} in, limit {T_BODY_BOTTOM:.2f} in)")
        if has_fig:
            self.picture(s, slide["figure"], 13.0 - fig_w, 1.3, w=fig_w, max_h=5.6, right=13.0)
        self.sources(s, slide.get("sources"))
        return s

    # ------------------------------------------------------------------ parts-availability layouts
    def _labelled_rows(self, s, rows, x, y, lab_w, val_w, size=12.5):
        """Labelled rows with a rule under each (as on the summary slide); returns the next y."""
        for lab, val in rows:
            paras = [str(p) for p in (val if isinstance(val, list) else [val])]
            lines = sum(text_lines(p, val_w, size) for p in paras)
            self.text(s, x, y, lab_w, 0.3, str(lab), 11, True, T_NAVY, one_line=True)
            self.text(s, x + lab_w, y - 0.02, val_w, lines * 0.21 + 0.06, paras, size)
            y += 0.22 * lines + 0.28
            self.rect(s, x, y - 0.12, lab_w + val_w, 0.01, T_RULE)
        return y

    # ---- glance: facts and a figure on the left, a count tile per status and board on the right
    def _glance(self, slide):
        s = self.new_slide(str(slide.get("title", "")))
        y = self._labelled_rows(s, slide.get("facts", []), 0.4, 1.3, 1.6, 3.6)
        if slide.get("figure"):
            self.picture(s, slide["figure"], 0.3, y + 0.02, w=5.4, max_h=max(1.0, T_BODY_BOTTOM - y - 0.1))
        boards = slide.get("boards") or []
        tile_h = float(slide.get("tile_h", 0.88))
        for bi, b in enumerate(boards[:2]):
            x = 6.1 + bi * 3.55
            self.text(s, x, 1.25, 3.3, 0.35, str(b.get("name", "")), 15, True, T_NAVY, PP_ALIGN.CENTER, one_line=True)
            yy = 1.7
            for label, n in b.get("counts", []):
                label, n = str(label), int(n)
                key = chip_key(label)
                if key not in CHIPS:
                    self.problem(f"unknown status tile {label!r}")
                    continue
                fill, fg = CHIPS[key] if n else (RGBColor(0xEE, 0xEE, 0xEE), T_GREY)
                box = self.rect(s, x, yy, 3.3, tile_h, fill, MSO_SHAPE.ROUNDED_RECTANGLE)
                box.adjustments[0] = 0.15
                self.text(s, x + 0.15, yy, 1.0, tile_h, str(n), 28, True, fg, anchor=MSO_ANCHOR.MIDDLE, one_line=True)
                self.text(s, x + 1.1, yy, 2.1, tile_h, label, 13, True, fg, anchor=MSO_ANCHOR.MIDDLE, one_line=True)
                yy += tile_h + 0.1
            if yy > T_BODY_BOTTOM + T_SLACK_IN:
                self.problem(f"status tiles run past the slide ({yy:.2f} in)")
        if slide.get("caption"):
            self.caption(s, 6.1, 1.7 + 5 * (tile_h + 0.1) - 0.05, 6.9, str(slide["caption"]))
        self.sources(s, slide.get("sources"))
        return s

    # ---- method: three boxes joined by arrows, then a status rule table with chips
    def _method(self, slide):
        s = self.new_slide(str(slide.get("title", "")))
        steps = slide.get("steps") or []
        n = max(len(steps), 1)
        gap = 0.35
        bw = (12.6 - gap * (n - 1)) / n
        for i, st in enumerate(steps):
            x = 0.4 + i * (bw + gap)
            box = self.rect(s, x, 1.3, bw, 2.6, T_LIGHT, MSO_SHAPE.ROUNDED_RECTANGLE)
            box.adjustments[0] = 0.08
            self.text(s, x + 0.2, 1.4, bw - 0.4, 0.4, str(st.get("head", "")), 16, True, T_NAVY, one_line=True)
            self.bullets(s, x + 0.2, 1.9, bw - 0.4, 1.95, st.get("lines", []), 13)
            if i < n - 1:
                self.rect(s, x + bw + 0.05, 2.4, gap - 0.1, 0.4, T_NAVY, MSO_SHAPE.RIGHT_ARROW)
        y = 4.2
        cx, cw = [0.4, 2.9, 7.8], [2.4, 4.8, 5.2]
        for i, h in enumerate(slide.get("rule_head") or ["Status", "Means", "Action"]):
            self.text(s, cx[i], y, cw[i], 0.3, str(h), 11, True, T_GREY)
        y += 0.32
        self.rect(s, 0.4, y, 12.6, 0.02, T_NAVY)
        y += 0.06
        for st, means, act in slide.get("rules") or []:
            self.chip(s, 0.45, y + 0.04, 2.2, str(st), h=0.3, size=11)
            self.text(s, cx[1], y, cw[1], 0.38, str(means), 12.5, anchor=MSO_ANCHOR.MIDDLE)
            self.text(s, cx[2], y, cw[2], 0.38, str(act), 12.5, False, T_GREY, anchor=MSO_ANCHOR.MIDDLE)
            y += 0.44
        if y > T_BODY_BOTTOM + T_SLACK_IN:
            self.problem(f"rule rows run past the slide ({y:.2f} in)")
        self.sources(s, slide.get("sources"))
        return s

    # ---- outline_status: numbered lines with board, route and status chips, an action, then a list
    OS_X = [0.3, 0.85, 6.25, 7.5, 9.5, 11.2]
    OS_W = [0.45, 5.3, 1.2, 1.95, 1.65, 2.0]

    def _outline_status(self, slide):
        s = self.new_slide(str(slide.get("title", "")))
        heads = slide.get("heads") or ["#", "Line", "Boards", "How it is bought", "Status", "Action"]
        for i, h in enumerate(heads):
            self.text(s, self.OS_X[i], 1.2, self.OS_W[i], 0.28, str(h), 11.5, True, T_GREY,
                      PP_ALIGN.LEFT if i in (1, 5) else PP_ALIGN.CENTER)
        self.rect(s, 0.3, 1.5, 12.9, 0.02, T_NAVY)
        y = 1.56
        rh = float(slide.get("row_h", 0.66))
        for it in slide.get("rows", []):
            n = int(it["n"])
            if n % 2:
                self.rect(s, 0.3, y, 12.9, rh, T_LIGHT)
            self.badge(s, self.OS_X[0] + 0.06, y + (rh - 0.36) / 2, 0.36, str(n))
            self.text(s, self.OS_X[1], y + 0.04, self.OS_W[1], rh - 0.04,
                      [[(str(it["title"]), True, T_INK, 14)], [(str(it.get("why", "")), False, T_GREY, 11)]])
            if text_lines(str(it["title"]), self.OS_W[1], 14) > 1:
                self.problem(f"line {n}: the title must stay on one line")
            for col, key in ((2, "boards"), (3, "bought"), (4, "status")):
                vals = _chips_of(it.get(key, ""))
                if len(vals) == 1:
                    self.chip(s, self.OS_X[col] + 0.05, y + (rh - 0.27) / 2, self.OS_W[col] - 0.1, vals[0])
                else:
                    top = y + (rh - 0.26 * len(vals) - 0.02 * (len(vals) - 1)) / 2
                    for k, v in enumerate(vals):
                        self.chip(s, self.OS_X[col] + 0.05, top + k * 0.28, self.OS_W[col] - 0.1, v, h=0.24, size=9.5)
            self.text(s, self.OS_X[5], y, self.OS_W[5], rh, str(it.get("action", "")), 11.5, anchor=MSO_ANCHOR.MIDDLE)
            y += rh
        also = slide.get("also") or {}
        rows = also.get("rows") or []
        if rows:
            y += 0.25
            self.text(s, 0.85, y, 12, 0.3, [[(str(also.get("heading", "Also in this report")), True, T_NAVY, 12.5)]])
            y += 0.34
            for i, t in enumerate(rows):
                if i % 2 == 0:
                    self.rect(s, 0.85, y, 12.35, 0.31, T_LIGHT)
                self.text(s, 0.95, y, 11, 0.31, str(t), 12, anchor=MSO_ANCHOR.MIDDLE, one_line=True)
                y += 0.31
        if y > T_BODY_BOTTOM + T_SLACK_IN:
            self.problem(f"rows run past the slide ({y:.2f} in, limit {T_BODY_BOTTOM:.2f} in)")
        self.sources(s, slide.get("sources"))
        return s

    # ---- steps: numbered steps, each a heading, a command box and a line of explanation
    def _steps(self, slide):
        s = self.new_slide(str(slide.get("title", "")))
        tag = slide.get("tag")
        y = 1.4
        if tag:
            self.tag_chip(s, tag)
            y = 1.8
        for st in slide.get("steps") or []:
            self.badge(s, 0.5, y + 0.05, 0.5, str(st.get("n", "")), size=16)
            self.text(s, 1.2, y, 11.5, 0.4, str(st.get("head", "")), 16, True, T_NAVY, one_line=True)
            self.rect(s, 1.2, y + 0.45, 11.5, 0.42, T_LIGHT)
            self.text(s, 1.35, y + 0.45, 11.3, 0.42, str(st.get("cmd", "")), 13, False, T_INK,
                      anchor=MSO_ANCHOR.MIDDLE, one_line=True)
            self.text(s, 1.2, y + 0.95, 11.5, 0.5, str(st.get("why", "")), 12.5, False, T_GREY)
            y += 1.75
        if y - 0.3 > T_BODY_BOTTOM + T_SLACK_IN:
            self.problem(f"steps run past the slide ({y - 0.3:.2f} in)")
        self.sources(s, slide.get("sources"))
        return s


def draw_template_deck(template: Path, slides: list[dict], build: Path) -> TemplateDeck:
    """Draw every slide on the template; the caller saves `.prs` or reads `.problems`."""
    deck = TemplateDeck(template, build)
    for i, sl in enumerate(slides, 1):
        deck.render(sl, i)
    if deck._title_slide is not None and not getattr(deck, "_title_done", False):
        # no title slide in the deck: the template's own is dropped
        ids = deck.prs.slides._sldIdLst
        first = list(ids)[0]
        deck.prs.part.drop_rel(first.rId)
        ids.remove(first)
    return deck


def template_problems(template: Path, slides: list[dict], build: Path) -> list[str]:
    """Check messages for a template deck: unknown layouts, missing figures and tables, titles
    that wrap, and text the estimate says does not fit its box."""
    return draw_template_deck(template, slides, build).problems


def soffice_bin() -> str | None:
    return shutil.which("soffice") or shutil.which("libreoffice")


def build_deck_pdf(pptx: Path, out: Path) -> None:
    """Export a PPTX deck to PDF with LibreOffice Impress headless."""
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
