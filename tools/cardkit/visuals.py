"""Visual renderers for cardkit:
  - type: asc      LTspice .asc rendered cleanly (3-color board/assumed/model, typical stepped params, SVG + PNG)
  - type: formula  Equation + assumptions card (mathtext PNG)
  - type: kicad    KiCad schematic crop or board highlight (existing file or via tools/pictures.py)
  - type: image    Any pre-rendered PNG/SVG diagram (RF cascade, timing diagram, block diagram)
  - type: table    Structured data table (power budget, RF link/level budget, spur table)
"""
from __future__ import annotations

import io
import math
import re
import sys
import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Arc, Circle, Polygon, Rectangle  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "tools"))

import asc_draw as A  # noqa: E402
from . import report_checks as RC  # noqa: E402

BOARD_C, ASSUME_C, MODEL_C, WIRE_C = "#0b3d91", "#c05a00", "#6b6b6b", "#1a5fb4"
UNIT = {"L": "H", "C": "F", "R": "Ω"}


def nat_key(s: str):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", s)]


def cir_params(cir_text: str) -> dict:
    """Return {name: (typical_value, is_stepped)} from .param lines of a .cir netlist."""
    out = {}
    for ln in cir_text.splitlines():
        if not ln.lower().startswith(".param"):
            continue
        body = ln[6:].strip()
        for m in re.finditer(r"(\w+)=(table\(case,([^)]*)\)|[^\s]+)", body):
            name, val = m.group(1), m.group(2)
            if val.startswith("table("):
                nums = m.group(3).split(",")
                v = A.spice_float(nums[1]) if len(nums) > 1 else None
                out[name] = (v, True)
            else:
                v = A.spice_float(val)
                if v is not None:
                    out[name] = (v, False)
    return out


def nice_eng(x: float) -> str:
    return A.eng(x, 3).replace("u", "µ").replace("Meg", " M")


def value_text(kind: str, raw: str | None, params: dict, value_subs: list | None = None) -> tuple[str, bool]:
    """Format a component's SPICE value for display and report whether it uses a stepped parameter."""
    if raw is None:
        return "", False
    if raw.startswith("Q=table"):
        return "charge table\n(DC-bias curve)", False

    stepped = False
    for rule in (value_subs or []):
        pat, repl = rule[0], rule[1]
        is_step = bool(rule[2]) if len(rule) > 2 else False
        if re.search(pat, raw):
            return repl, is_step

    def sub(m):
        nonlocal stepped
        name = m.group(1)
        if name in params and params[name][0] is not None:
            stepped |= params[name][1]
            return nice_eng(params[name][0]) + ("*" if params[name][1] else "")
        return m.group(0)

    t = re.sub(r"\{(\w+)\}", sub, raw)
    t = re.sub(r"\s*Rser=1m$", "", t)
    t = re.sub(
        r"Rser=([0-9.eE+-]+[a-zA-Z]*)",
        lambda m: "Rser " + nice_eng(A.spice_float(m.group(1)) or 0) + "Ω",
        t,
    )
    tok = t.split()[0] if t.split() else ""
    if kind in UNIT and tok and re.fullmatch(r"[0-9.]+ ?[a-zA-Zµ]*\*?", tok) and not tok.endswith(UNIT[kind]):
        unit = UNIT[kind]
        if re.fullmatch(r"[0-9.eE+-]+", tok):
            tok2 = nice_eng(A.spice_float(tok)) + unit
        else:
            star = "*" if tok.endswith("*") else ""
            tok2 = tok.rstrip("*") + unit + star
        t = t.replace(tok, tok2, 1)
    if len(t) > 30:        # a long value wraps onto more lines; it is never cut off
        t = textwrap.fill(t, 30)
    return t, stepped


# Prefixes of elements that are models, not parts: behavioural and controlled sources, subcircuits and the devices that exist only
# through a `.model` card. Independent sources (V, I) are assumptions; any other element not on the board is an assumption too.
MODEL_PREFIXES = set("XBEGFHDQMJSWTOUYZ")
SOURCE_PREFIXES = set("VI")


def _role_of(name: str, board: set[str], assumed_pat: str | None = None, board_pat: str | None = None,
             model_pat: str | None = None) -> str:
    """Role of a drawn element: `board`, `assumed` or `model`, from the data.

    Order: an override pattern (`model_pat`, `assumed_pat`, `board_pat`, in that order) wins; then a name that is a refdes of
    the board (`board`, with the subcircuit X stripped) is a board part; independent sources V*/I* are assumed; behavioural,
    controlled and `.model`-only elements are model elements; every other element that is not on the board is assumed."""
    bare = name[1:] if name[:1] == "X" else name
    for pat, role in ((model_pat, "model"), (assumed_pat, "assumed"), (board_pat, "board")):
        if pat and re.fullmatch(pat, name):
            return role
    if name in board or bare in board:
        return "board"
    first = name[:1].upper()
    if first in SOURCE_PREFIXES:
        return "assumed"
    if first in MODEL_PREFIXES:
        return "model"
    return "assumed"


def roles_note(*visuals: dict | None, max_names: int | None = None) -> str:
    """The diagram note, generated from the roles of the drawn elements of one or two circuit visuals ('' for none).
    With `max_names`, a longer list ends in "and N more" (never cut off silently; the full lists are in the HTML and report)."""
    vs = [v for v in visuals if v and (v.get("type") == "asc" or v.get("board"))]
    if not vs:
        return ""

    def names(role, strip=False):
        out = {n for v in vs for n in v.get(role, [])}
        ns = sorted({n[1:] if strip and n.startswith("X") else n for n in out}, key=nat_key)
        if max_names and len(ns) > max_names:
            return ", ".join(ns[:max_names]) + f" and {len(ns) - max_names} more"
        return ", ".join(ns) or "none"
    return (f"Blue: board parts {names('board', True)}. Orange: assumptions {names('assumed')}. "
            f"Grey: model elements {names('model')}.")


def roles_problems(card_id: str, *visuals: dict | None) -> list[str]:
    """Validation errors of the colouring: an independent source drawn as anything but an assumption."""
    out = []
    for v in visuals:
        if v and v.get("type") == "asc":
            for n in v.get("sources_not_assumed", []):
                out.append(f"card '{card_id}': independent source {n} is drawn as a {v['roles'][n]} element, so the diagram note "
                           "would not list it among the assumptions (check `model_pat`/`board_pat`)")
    return out


def _board_parts(text: str) -> set[str]:
    m = re.search(r";board parts: ([^\n]*)", text)
    return set(m.group(1).split()) if m else set()


def draw_asc(
    asc: Path,
    out_png: Path,
    assumed_pat: str | None = None,
    y_window: tuple[float, float] | None = None,
    keep_labels: bool = True,
    scale: float = 1 / 80.0,
    font: float = 11,
    title: str | None = None,
    moves: list | tuple = (),
    value_subs: list | None = None,
    board_refs=None,
    board_pat: str | None = None,
    model_pat: str | None = None,
) -> dict:
    """Render an LTspice .asc circuit to PNG + inline SVG with 3-color board/assumed/model role coding.

    Roles come from the data (see `_role_of`): `board_refs` is the set of refdes of the board; the `;board parts:` line of the
    .asc may add names (each one not in `board_refs` is returned in `board_not_on_board`); `assumed_pat`, `board_pat` and
    `model_pat` are optional overrides."""
    asc = Path(asc)
    text = asc.read_text()
    cir = asc.with_suffix(".cir")
    params = cir_params(cir.read_text()) if cir.is_file() else {}
    symbols = {p.stem: p.read_text() for p in asc.parent.glob("*.asy")}
    table = A.symbol_table(symbols)
    syms, wires, flags, texts = A.read_asc_geometry(text)
    listed = _board_parts(text)
    refs = set(board_refs) if board_refs is not None else None
    board = set(listed) | (refs or set())
    ytop = min([w[1] for w in wires] + [s["org"][1] for s in syms]) - 160

    def inwin(y):
        return y_window is None or (y_window[0] <= y <= y_window[1])

    def mv(x, y):
        for y0, y1, dx, dy in moves:
            if y0 <= y <= y1:
                return x + dx, y + dy
        return x, y

    if moves:
        for s_ in syms:
            s_["org"] = mv(*s_["org"])
        wires = [(*mv(w[0], w[1]), *mv(w[2], w[3])) for w in wires]
        flags = [(*mv(x, y), n) for x, y, n in flags]
        texts = [(*mv(x, y), t) for x, y, t in texts]

    syms = [s for s in syms if inwin(s["org"][1])]
    wires = [w for w in wires if inwin(w[1]) and inwin(w[3])]
    flags = [f for f in flags if inwin(f[1])]
    labels = [(x, y, t[1:]) for x, y, t in texts if t.startswith(";") and y >= ytop and inwin(y + 60) and keep_labels]

    # Collapse empty vertical bands left by directive blocks
    occ = [(min(w[1], w[3]) - 20, max(w[1], w[3]) + 20) for w in wires] + [(y - 30, y + 30) for _, y, _ in labels]
    occ += [(f[1] - 30, f[1] + 30) for f in flags]
    for s_ in syms:
        bx_ = A._bbox(table[s_["sym"]], s_["rot"], s_["org"])
        occ.append((bx_[1] - 30, bx_[3] + 50))
    occ.sort()
    cuts, cur = [], None
    for a, b in occ:
        if cur is None:
            cur = [a, b]
        elif a > cur[1] + 60:
            cuts.append((cur[1] + 60, a))
            cur = [a, b]
        else:
            cur[1] = max(cur[1], b)

    def fy(y):
        return y - sum(min(max(y - a, 0), b - a) for a, b in cuts)

    xs = [v for w in wires for v in w[0::2]] + [s["org"][0] for s in syms]
    ys = [fy(v) for w in wires for v in w[1::2]] + [fy(s["org"][1]) for s in syms] + [fy(y) for _, y, _ in labels]
    x0, x1, y0, y1 = min(xs) - 80, max(xs) + 260, min(ys) - 40, max(ys) + 120

    fig, ax = plt.subplots(figsize=(max(5, (x1 - x0) * scale), max(2.2, (y1 - y0) * scale)))
    try:
        P = lambda p: (p[0], -fy(p[1]))  # noqa: E731
        for w in wires:
            ax.plot([w[0], w[2]], [-fy(w[1]), -fy(w[3])], color=WIRE_C, lw=1.3)
        ends: dict[tuple, int] = {}
        for w in wires:
            for p in (w[:2], w[2:]):
                ends[p] = ends.get(p, 0) + 1
        for p, c in ends.items():
            if c >= 3:
                ax.add_patch(Circle(P(p), 5, color=WIRE_C))

        seen = {"board": [], "assumed": [], "model": []}
        roles: dict[str, str] = {}
        stepped_any = False
        for s in syms:
            sym = table[s["sym"]]
            tf = lambda p: P(A._xf(s["rot"], s["org"], p))  # noqa: E731
            name = A._netlist_name(s["name"], sym.prefix)
            role = _role_of(name, board, assumed_pat, board_pat, model_pat)
            seen[role].append(name)
            roles[name] = role
            col = {"board": BOARD_C, "assumed": ASSUME_C, "model": MODEL_C}[role]
            for kind, c in sym.shapes:
                if kind == "LINE":
                    a, b = tf(c[0:2]), tf(c[2:4])
                    ax.plot([a[0], b[0]], [a[1], b[1]], color=col, lw=1.3)
                elif kind == "RECTANGLE":
                    a, b = tf(c[0:2]), tf(c[2:4])
                    ax.add_patch(
                        Rectangle((min(a[0], b[0]), min(a[1], b[1])), abs(a[0] - b[0]), abs(a[1] - b[1]), fill=False, color=col, lw=1.3)
                    )
                elif kind in ("CIRCLE", "ARC"):
                    a, b = tf(c[0:2]), tf(c[2:4])
                    cx, cy, wd, ht = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, abs(a[0] - b[0]), abs(a[1] - b[1])
                    if kind == "CIRCLE":
                        ax.add_patch(Arc((cx, cy), wd, ht, color=col, lw=1.3))
                    else:
                        s1, s2 = tf(c[4:6]), tf(c[6:8])
                        t1 = math.degrees(math.atan2((s1[1] - cy) / (ht / 2), (s1[0] - cx) / (wd / 2)))
                        t2 = math.degrees(math.atan2((s2[1] - cy) / (ht / 2), (s2[0] - cx) / (wd / 2)))
                        ax.add_patch(Arc((cx, cy), wd, ht, theta1=t1, theta2=t2, color=col, lw=1.3))

            bx = list(A._bbox(sym, s["rot"], s["org"]))
            bx[1], bx[3] = fy(bx[1]), fy(bx[3])
            raw = s["value"] if s["value"] is not None else sym.value
            val, st = value_text(sym.prefix, raw, params, value_subs=value_subs)
            stepped_any |= st
            ncol = {"board": BOARD_C, "assumed": ASSUME_C, "model": MODEL_C}[role]
            weight = "bold" if role == "board" else "normal"
            disp = name[1:] if name.startswith("X") and role == "board" else name
            horiz = (bx[2] - bx[0]) > (bx[3] - bx[1])
            if horiz:
                ax.text((bx[0] + bx[2]) / 2, -bx[1] + 6, disp, ha="center", va="bottom", fontsize=font, color=ncol, fontweight=weight)
                ax.text((bx[0] + bx[2]) / 2, -bx[3] - 6, val, ha="center", va="top", fontsize=font - 1.5, color="#333")
            else:
                ax.text(bx[2] + 8, -(bx[1] + bx[3]) / 2 + 4, disp, ha="left", va="bottom", fontsize=font, color=ncol, fontweight=weight)
                ax.text(bx[2] + 8, -(bx[1] + bx[3]) / 2 - 4, val, ha="left", va="top", fontsize=font - 1.5, color="#333")

        for x, y, n in flags:
            y = fy(y)
            if n == "0":
                ax.add_patch(Polygon([(x - 14, -y), (x + 14, -y), (x, -y - 14)], closed=True, fill=False, color="k", lw=1.1))
            else:
                ax.plot([x], [-y], marker="s", color="#26a269", ms=3)
                ax.text(x + 4, -y + 4, n, fontsize=font - 1.5, color="#26a269", ha="left", va="bottom")
        for x, y, t in labels:
            ax.text(x, -fy(y), textwrap.fill(t, 72), fontsize=font - 1.5, ha="left", va="top", color="#444", style="italic")

        ax.set_xlim(x0, x1)
        ax.set_ylim(-y1, -y0)
        ax.set_aspect("equal")
        ax.axis("off")
        if title:
            ax.set_title(title, fontsize=font + 1)

        RC.check_figure(fig, "asc picture")
        out_png = Path(out_png)
        out_png.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out_png, dpi=170, bbox_inches="tight", facecolor="white")
        buf = io.StringIO()
        with plt.rc_context({"svg.fonttype": "none"}):
            fig.savefig(buf, format="svg", bbox_inches="tight", facecolor="white")
    finally:
        plt.close(fig)
    svg = buf.getvalue()
    svg = svg[svg.find("<svg"):]
    return dict(
        type="asc",
        png=out_png,
        svg=svg,
        board=sorted(set(seen["board"]), key=nat_key),
        assumed=sorted(set(seen["assumed"]), key=nat_key),
        model=sorted(set(seen["model"]), key=nat_key),
        stepped=stepped_any,
        roles=roles,
        sources_not_assumed=sorted((n for n, r in roles.items() if n[:1].upper() in SOURCE_PREFIXES and r != "assumed"), key=nat_key),
        board_not_on_board=(sorted((n for n, r in roles.items() if r == "board" and n not in refs
                                    and (n[1:] if n[:1] == "X" else n) not in refs), key=nat_key)
                            if refs is not None else []),
    )


def _to_mathtext(eq: str) -> str:
    """Normalize common LaTeX display math into matplotlib mathtext (`$...$`)."""
    s = str(eq).strip()
    if not s:
        return s
    has_dollar = "$" in s
    looks_latex = any(tok in s for tok in ("\\", "_{", "^{"))
    if not has_dollar and not looks_latex:
        return s
    # Convert LaTeX commands matplotlib's mathtext doesn't implement natively
    s = re.sub(r"\\text\{([^}]*)\}", r"\\mathrm{\1}", s)
    s = s.replace("\\tfrac", "\\frac").replace("\\dfrac", "\\frac")
    s = re.sub(r"\\le(?![a-zA-Z])", r"\\leq", s)
    s = re.sub(r"\\ge(?![a-zA-Z])", r"\\geq", s)
    s = re.sub(r"\\ne(?![a-zA-Z])", r"\\neq", s)
    s = re.sub(r"\\to(?![a-zA-Z])", r"\\rightarrow", s)
    s = s.replace("\\qquad", "\\ \\ \\ \\ ").replace("\\quad", "\\ \\ ")
    s = s.replace("\\,", "\\ ").replace("\\;", "\\ ").replace("\\!", "")
    if not has_dollar:
        s = f"${s}$"
    return s


def draw_formula(out_png: Path, title: str, equations: list[str], notes: list[str], width: float = 9.5) -> dict:
    """Render an equation + assumptions card as a crisp PNG with wrapped title/notes so aspect stays readable."""
    import textwrap
    from matplotlib.mathtext import MathTextParser

    mt_parser = MathTextParser("agg")

    def _safe_eq(raw: str) -> str:
        cand = _to_mathtext(raw)
        if "$" in cand:
            try:
                mt_parser.parse(cand)
            except Exception:
                return str(raw)
        return cand

    rendered_eqs = [_safe_eq(e) for e in equations]
    title_w = max(40, int(width * 8.5))
    note_w = max(55, int(width * 10.5))
    wrapped_title = textwrap.fill(str(title), width=title_w) if title else ""
    title_lines = wrapped_title.count("\n") + 1 if wrapped_title else 0
    wrapped_notes = [
        textwrap.fill("• " + str(ln), width=note_w, subsequent_indent="  ")
        for ln in notes
    ]
    note_line_counts = [w.count("\n") + 1 for w in wrapped_notes]

    eq_step = 0.68
    H = max(
        1.25 if not wrapped_notes else 2.2,
        0.26
        + (0.32 * title_lines + 0.14 if title_lines else 0.0)
        + eq_step * len(rendered_eqs)
        + sum(0.24 * n_ln + 0.08 for n_ln in note_line_counts)
        + 0.14,
    )
    fig, ax = plt.subplots(figsize=(width, H))
    try:
        ax.axis("off")
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        # Anchor horizontal span when notes are present so multi-line notes keep full panel width
        if wrapped_notes:
            ax.plot([0.0, 1.0], [0.0, 0.0], alpha=0.0)
        y = 1.0 - 0.12 / H                                                    # every step below is in inches, divided by H
        if wrapped_title:
            ax.text(0.02, y, wrapped_title, fontsize=11.5, fontweight="bold", color="#0b2a5b", va="top", linespacing=1.25)
            y -= (0.32 * title_lines + 0.14) / H
        for eq in rendered_eqs:
            ax.text(0.04, y, eq, fontsize=13.0, va="top", color="#111111")
            y -= eq_step / H
        for wnote, n_ln in zip(wrapped_notes, note_line_counts):
            ax.text(0.03, y, wnote, fontsize=9.2, va="top", color="#333333", linespacing=1.28)
            y -= (0.24 * n_ln + 0.08) / H
        RC.check_figure(fig, "formula picture")
        out_png = Path(out_png)
        out_png.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out_png, dpi=180, bbox_inches="tight", pad_inches=0.10, facecolor="white")
    finally:
        plt.close(fig)
    return dict(type="formula", png=out_png, svg=None, board=[], assumed=[], model=[], stepped=False)


def split_equations(equations: list[str]) -> list[str]:
    """One equation per line: an equation written as several joined by `\\qquad` or `\\quad` is shown as separate lines (the panel is
    only 4 in wide beside a diagram)."""
    out = []
    for e in equations:
        for part in re.split(r"\\q?quad", str(e)):
            part = part.strip().rstrip(",;").strip()
            if part:
                out.append(part)
    return out


def equation_panel_height(n: int, cols: int, width_in: float) -> float:
    """Height in inches a Governing Equations panel needs for `n` equations in `cols` columns at a readable size."""
    rows = -(-n // cols)
    return round(0.34 + rows * 0.52, 2)


def draw_equation_panel(out_png: Path, equations: list[str], width_in: float, height_in: float, cols: int = 1,
                        title: str = "Governing equations", pt: float = 12.0, min_pt: float = 9.0) -> dict:
    """The Governing Equations panel at the size it is placed (`width_in` x `height_in`, no scaling on the slide), so the type is
    `pt` on the slide, not a scaled-down 13 pt. Equations fill `cols` columns row by row; the type shrinks (never under `min_pt`)
    until every equation fits its cell, measured on the rendered text. Returns {png, pt, fits}."""
    from matplotlib.mathtext import MathTextParser

    parser = MathTextParser("agg")

    def safe(raw: str) -> str:
        cand = _to_mathtext(raw)
        if "$" in cand:
            try:
                parser.parse(cand)
            except Exception:
                return str(raw)
        return cand

    eqs = [safe(e) for e in equations]
    rows = -(-len(eqs) // cols) if eqs else 1
    head = 0.3
    cell_w, cell_h = (width_in - 0.1) / cols, (height_in - head) / rows
    fig = plt.figure(figsize=(width_in, height_in), dpi=200)
    try:
        r = fig.canvas.get_renderer()
        size, fits = pt, True
        while True:
            for t in list(fig.texts):
                t.remove()
            fig.text(0.01, 1 - 0.04 / height_in, title, fontsize=10, fontweight="bold", color="#0b2a5b", va="top")
            texts = []
            for i, eq in enumerate(eqs):
                cx, cy = i % cols, i // cols
                x = (0.05 + cx * cell_w) / width_in
                y = 1 - (head + cy * cell_h + cell_h / 2) / height_in
                texts.append(fig.text(x, y, eq, fontsize=size, va="center", color="#111111"))
            boxes = [t.get_window_extent(r) for t in texts]
            ok = all(b.width <= (cell_w - 0.1) * 200 and b.height <= cell_h * 200 for b in boxes)
            if ok or size <= min_pt:
                fits = ok
                break
            size = max(min_pt, size - 0.5)
        RC.check_figure(fig, "equations picture")
        out_png = Path(out_png)
        out_png.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out_png, dpi=200, facecolor="white")
    finally:
        plt.close(fig)
    return dict(png=out_png, pt=size, fits=fits)
