"""Report checks of cardkit: they run on every build and every `--check` of every domain, and a failure is a build error that names
the card, slide or table. (Stale data is `checks.py`; this module is about the report itself.)

  1. Every evaluation of the domain (`spec/evaluations.yaml`) is answered by at least one card: a card lists survey rows, a row's
     `answers:` names evaluations (`evaluation_problems`). Exact.
  2. Text fits its box. The estimate lives in `tools/deck_template.py` (`TemplateDeck.text` records a problem when the wrapped text
     needs more height than its box) and is run for every box of the deck by `render_pptx`. This module adds the same estimate for
     the cells of the tables that `python-pptx` draws as real tables (`pptx_problems`). LIMIT: an estimate (Arial at 0.5 em for
     lower case, 0.68 em for upper case, 0.56 em for digits); LibreOffice or PowerPoint may wrap a line earlier or later.
  3. No font below `MIN_FONT_PT` (9 pt) in the deck (every run with an explicit size, every table cell) and in the text of every chart
     drawn by cardkit (`small_chart_text`, run by `check_figure` before every `savefig` of `charts.py`, `emfig.py` and `visuals.py`). `docs/design-review-decks.md` asks 12 pt for the main slides of a `deckkit` deck
     (`tests/test_deck_standard.py` holds those); an evidence-card deck is dense by design, and its smallest body text was 9 pt
     before this check, so 9 pt is the floor here. LIMIT: a run without an explicit size inherits the template's and is not
     seen; a chart image is judged at its drawn size, and a slide that scales the picture down shrinks it further.
     STILL UNCHECKED: text fit in the HTML, Markdown and PDF outputs (only the PPTX/LibreOffice-PDF estimate in 2 and 4 exists),
     fonts of images cardkit only copies in (a pre-rendered `image` card, KiCad crops), and fonts set by CSS.
  4. No table cell cut: a single word (a part number) wider than its column is broken across lines by the renderer and reads as
     cut (`cut_words`), and a cell that needs more height than its row is cut (`pptx_problems`). Same estimate as 2.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "tools"))

MIN_FONT_PT = 9.0
CELL_PAD_IN = 0.1            # python-pptx's default left/right inset of a table cell
SLACK_IN = 0.03


# ------------------------------------------------------------------------------------------------ 1. every evaluation has a card
def evaluation_problems(bundle: dict, root: Path | None = None) -> list[str]:
    """One error per evaluation of the domain that no card answers. A card answers an evaluation through the survey rows it lists:
    a row's `answers:` (coverage.yaml) names the evaluations it answers. A fixture analysis outside the register (no
    `spec/evaluations.yaml` two folders above it, or its name is not a domain there) has nothing to check."""
    import evaluations as EV

    adir = Path(bundle["analysis_dir"]).resolve()
    root = Path(root) if root else adir.parent.parent
    if not (root / EV.REGISTER).is_file():
        return []
    try:
        reg = EV.load_register(root)
    except Exception as exc:                     # a broken register is reported by tools/evaluations.py, not here
        return [f"evaluations: the register could not be read ({exc})"]
    dom = adir.name
    if dom not in reg.get("domains", {}):
        return []
    cov = EV.load_coverage(root, dom)
    ans = EV.answering(cov)
    on_cards: dict[str, str] = {}                # survey row id -> a card that lists it
    for c in bundle["cards"]:
        for rid in c.get("rows", []):
            on_cards.setdefault(rid, c["id"])
    out = []
    for e in EV.of_domain(reg, dom):
        eid = str(e["id"])
        rows = [str(r.get("id")) for r in ans.get(eid, [])]
        if not any(r in on_cards for r in rows):
            why = (f"its answering row(s) {', '.join(rows)} are on no card" if rows
                   else "no coverage row answers it")
            out.append(f"evaluation {eid} ({str(e.get('what', e.get('title', '')))[:60]}) has no card: {why}")
    return out


# ------------------------------------------------------------------------------------------------ 3, 4. fonts and cut cells
def _char_em(ch: str) -> float:
    if ch.isupper():
        return 0.68
    if ch.isdigit():
        return 0.56
    if ch in " iljtf.,:;|!'":
        return 0.3
    return 0.52


def word_width_in(word: str, pt: float, bold: bool = False) -> float:
    """Estimated width of an unbroken word in inches (Arial; a bold face is about 8 % wider)."""
    return sum(_char_em(ch) for ch in word) * pt / 72 * (1.08 if bold else 1.0)


def cut_words(cells: list[str], widths: list[float], pt: float, pad: float = 0.12, bold_first: bool = False) -> list[str]:
    """The words (no space inside: a part number, a path) of `cells` that are wider than their column minus `pad`; the renderer
    breaks such a word across lines, which reads as a cut cell. `widths` are the column widths in inches."""
    out = []
    for i, (txt, w) in enumerate(zip(cells, widths)):
        for word in str(txt).split():
            if word_width_in(word, pt, bold_first and i == 0) > w - pad + SLACK_IN:
                out.append(f"{word!r} ({word_width_in(word, pt):.2f} in at {pt:g} pt) in a {w:.2f} in column")
    return out


def column_widths(head: list[str], rows: list[list[str]], total: float, pt: float, floor: float = 0.55, pad: float = 0.12) -> list[float]:
    """Column widths (inches, summing to `total`) for a table of `head` and `rows`: every column gets at least the width of its
    longest unbroken word (so a part number is never cut), the rest is shared in proportion to the length of each column's text."""
    n = max([len(head)] + [len(r) for r in rows]) if (head or rows) else 0
    if not n:
        return []
    need = [floor] * n
    wt = [0.0] * n
    for r in [head] + rows:
        r = list(r) + [""] * (n - len(r))
        for i, c in enumerate(r):
            words = str(c).split()
            if words:
                need[i] = max(need[i], max(word_width_in(w_, pt, i == 0) for w_ in words) + pad)
            wt[i] = max(wt[i], min(len(str(c)), 40))
    if sum(need) >= total:                        # no room for even the words: scale (the check then names the cells)
        return [total * x / sum(need) for x in need]
    spare = total - sum(need)
    s = sum(wt) or 1.0
    return [need[i] + spare * wt[i] / s for i in range(n)]


def _run_sizes(tf):
    for p in tf.paragraphs:
        for r in p.runs:
            if r.font.size is not None and r.text.strip():
                yield r.font.size.pt, r.text
        if p.font.size is not None and p.text.strip() and not p.runs:
            yield p.font.size.pt, p.text


def pptx_problems(path: Path, min_pt: float = MIN_FONT_PT) -> list[str]:
    """Font and table-cell problems read back from a saved deck: a run under `min_pt`; a table cell with a word wider than its
    column or more text than its row's height holds. Every message starts with the slide number and title."""
    from pptx import Presentation
    import deck_template as DT

    prs = Presentation(str(path))
    out: list[str] = []
    for n, slide in enumerate(prs.slides, 1):
        title = ""
        if slide.shapes.title is not None and slide.shapes.title.has_text_frame:
            title = slide.shapes.title.text_frame.text.strip()
        where = f"slide {n} ({title[:60]})" if title else f"slide {n}"
        small: dict[float, str] = {}

        def note(shape):
            if shape.has_text_frame:
                for sz, txt in _run_sizes(shape.text_frame):
                    if sz < min_pt - 1e-6:
                        small.setdefault(sz, txt)
            if getattr(shape, "has_table", False) and shape.has_table:
                tbl = shape.table
                cw = [c.width / 914400 for c in tbl.columns]
                for ri, row in enumerate(tbl.rows):
                    rh = row.height / 914400
                    for ci, cell in enumerate(row.cells):
                        for sz, txt in _run_sizes(cell.text_frame):
                            if sz < min_pt - 1e-6:
                                small.setdefault(sz, txt)
                        txt = cell.text_frame.text
                        sizes = [s for s, _ in _run_sizes(cell.text_frame)]
                        if not txt.strip() or not sizes:
                            continue
                        pt = max(sizes)
                        for w in cut_words([txt], [cw[ci]], pt):
                            out.append(f"{where}: table cell cut (row {ri + 1}, column {ci + 1}): {w}")
                        need = DT.text_height_in(txt, cw[ci] - 2 * CELL_PAD_IN + 0.04, pt) + 0.1
                        if need > rh + 0.05:
                            out.append(f"{where}: table cell cut (row {ri + 1}, column {ci + 1}): needs {need:.2f} in, the row is "
                                       f"{rh:.2f} in: {txt[:40]!r}")
            if shape.shape_type == 6:                  # a group
                for s in shape.shapes:
                    note(s)

        for sh in slide.shapes:
            note(sh)
        for sz, txt in sorted(small.items()):
            out.append(f"{where}: font {sz:g} pt is below the {min_pt:g} pt minimum: {txt[:40]!r}")
    return out


def small_chart_text(fig, min_pt: float = MIN_FONT_PT) -> list[str]:
    """The text of a matplotlib figure under `min_pt` (axis labels, ticks, annotations, legends), as {size: first text}."""
    from matplotlib.text import Text

    seen: dict[float, str] = {}
    for t in fig.findobj(Text):
        s = t.get_text().strip()
        if s and t.get_visible() and t.get_fontsize() < min_pt - 1e-6:
            seen.setdefault(round(t.get_fontsize(), 2), s)
    return [f"chart text {sz:g} pt is below the {min_pt:g} pt minimum: {txt[:40]!r}" for sz, txt in sorted(seen.items())]


def check_figure(fig, what: str, min_pt: float = MIN_FONT_PT) -> None:
    """Raise `ValueError` naming `what` when a matplotlib figure about to be saved has text under `min_pt` (see `small_chart_text`)."""
    small = small_chart_text(fig, min_pt)
    if small:
        raise ValueError(f"{what}: " + "; ".join(small))
