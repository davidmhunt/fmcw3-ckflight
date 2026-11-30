"""Figures for parts_final_ppt_revA (mockup). Reads kicad/ headless; writes reports/temp/revA_build/.

Run from the repo root: ./run --native python3 reports/temp/revA_figs.py
(needs pcbnew and matplotlib; kicad-cli, pdftoppm and pdftotext on PATH)
"""
import re
import subprocess
from pathlib import Path

import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Rectangle  # noqa: E402
import pcbnew  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
OUT = REPO / 'reports/temp/revA_build'
OUT.mkdir(parents=True, exist_ok=True)
BOARD = REPO / 'kicad/fmcw3.kicad_pcb'
SCH = REPO / 'kicad/fmcw3.kicad_sch'

NAVY, RED, GREY, LIGHT, GREEN, AMBER = '#012169', '#C00000', '#8a8f98', '#dfe3ea', '#2e7d32', '#b26a00'
plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 11, 'axes.edgecolor': '#999999',
                     'axes.spines.top': False, 'axes.spines.right': False})
mm = pcbnew.ToMM

# board landmarks, to orient the reader (ref: label)
LANDMARKS = {'U30': 'FPGA', 'U8': 'ADC', 'U14': 'PA', 'U29': 'Mixer', 'U33': 'USB (FT2232)', 'CON2': 'DC in',
             'U10': 'VCO', 'P1': 'SMA', 'P2': 'SMA', 'U15': 'SMA', 'U17': 'Bucks'}


# ------------------------------------------------------------------------------------------ board
def fp_box(fp):
    ks = [p.GetBoundingBox() for p in fp.Pads()]
    return (min(mm(k.GetLeft()) for k in ks), min(mm(k.GetTop()) for k in ks),
            max(mm(k.GetRight()) for k in ks), max(mm(k.GetBottom()) for k in ks))


def draw_board(ax, b, targets, xlim=None, ylim=None, labels=True, ref_labels=False, extra=()):
    """targets: refs drawn red and boxed; extra: neighbour refs drawn amber (for a fit discussion)."""
    poly = pcbnew.SHAPE_POLY_SET()
    b.GetBoardPolygonOutlines(poly, True)
    o = poly.Outline(0)
    xs = [mm(o.CPoint(i).x) for i in range(o.PointCount())]
    ys = [mm(o.CPoint(i).y) for i in range(o.PointCount())]
    ax.fill(xs, ys, color='#f7f8fa', zorder=0)
    ax.plot(xs + xs[:1], ys + ys[:1], color='#555555', lw=1.2, zorder=1)
    for fp in b.GetFootprints():
        if not len(fp.Pads()):
            continue
        ref = fp.GetReference()
        hot, amb = ref in targets, ref in extra
        bottom = fp.IsFlipped()
        for p in fp.Pads():
            k = p.GetBoundingBox()
            x0, y0, x1, y1 = mm(k.GetLeft()), mm(k.GetTop()), mm(k.GetRight()), mm(k.GetBottom())
            col = RED if hot else ('#e8a317' if amb else ('#e6e8ec' if bottom else '#b9bec7'))
            ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, color=col, lw=0, zorder=3 if hot or amb else 2))
        px, py = fp.GetPosition().x / 1e6, fp.GetPosition().y / 1e6
        if ref_labels and not bottom and xlim and xlim[0] < px < xlim[1] and ylim[0] < py < ylim[1]:
            x0, y0, x1, y1 = fp_box(fp)
            ax.text((x0 + x1) / 2, (y0 + y1) / 2, ref, fontsize=9 if hot or amb else 6.5,
                    fontweight='bold' if hot or amb else 'normal',
                    color=RED if hot else ('#8a5a00' if amb else '#555555'), ha='center', va='center', zorder=8,
                    bbox=dict(boxstyle='round,pad=0.1', fc='white', ec='none', alpha=0.75) if hot or amb else None)
    boxes = []
    for t in targets:
        x0, y0, x1, y1 = fp_box(b.FindFootprintByReference(t))
        boxes.append((x0, y0, x1, y1))
        pad = 0.6 if ref_labels else 1.0
        ax.add_patch(Rectangle((x0 - pad, y0 - pad), x1 - x0 + 2 * pad, y1 - y0 + 2 * pad, fill=False,
                               ec=RED, lw=2.0, zorder=5))
    if labels:
        for ref, lab in LANDMARKS.items():
            if ref in targets:
                continue
            f = b.FindFootprintByReference(ref)
            if f is None:
                continue
            a = fp_box(f)
            ax.text((a[0] + a[2]) / 2, a[3] + 1.5, lab, fontsize=8.5, color='#444444', ha='center', va='top',
                    zorder=6, bbox=dict(boxstyle='round,pad=0.15', fc='white', ec='none', alpha=0.8))
    ax.set_aspect('equal')
    if xlim:
        ax.set_xlim(*xlim)
        ax.set_ylim(*ylim)
    else:
        ax.set_xlim(min(xs) - 2, max(xs) + 2)
        ax.set_ylim(min(ys) - 2, max(ys) + 2)
    ax.invert_yaxis()
    ax.axis('off')
    return (min(x[0] for x in boxes), min(x[1] for x in boxes), max(x[2] for x in boxes), max(x[3] for x in boxes))


def board_locator(targets, title, out, zoom=14.0, extra=(), callout=(12, -10)):
    targets = [targets] if isinstance(targets, str) else list(targets)
    b = pcbnew.LoadBoard(str(BOARD))
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11.5, 5.2), gridspec_kw=dict(width_ratios=[1.55, 1]))
    box = draw_board(a1, b, targets)
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    a1.annotate(f'{", ".join(targets)}  {title}', xy=(box[2] + 1, box[1] - 1),
                xytext=(box[2] + callout[0], box[1] + callout[1]),
                color=RED, fontsize=12, fontweight='bold', arrowprops=dict(arrowstyle='-', color=RED, lw=1.5),
                zorder=7, bbox=dict(boxstyle='round,pad=0.2', fc='white', ec=RED))
    a1.set_title('Whole board, top view (bottom-side pads pale)', fontsize=11, color='#333333')
    half = max(zoom, (box[2] - box[0]) / 2 + 4, (box[3] - box[1]) / 2 + 4)
    xl, yl = (cx - half, cx + half), (cy - half, cy + half)
    a1.add_patch(Rectangle((xl[0], yl[0]), 2 * half, 2 * half, fill=False, ec=NAVY, lw=1, ls='--', zorder=6))
    draw_board(a2, b, targets, xl, yl, labels=False, ref_labels=True, extra=extra)
    a2.set_title(f'Close-up around {", ".join(targets)}', fontsize=11, color='#333333')
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)


def board_closeup(targets, out, half, extra=(), overlays=(), title='', size=(7.5, 6.0)):
    """One close-up panel. overlays: (x0, y0, w, h, colour, linestyle, label) in board mm, drawn as outlines."""
    targets = [targets] if isinstance(targets, str) else list(targets)
    b = pcbnew.LoadBoard(str(BOARD))
    boxes = [fp_box(b.FindFootprintByReference(t)) for t in targets]
    cx = (min(x[0] for x in boxes) + max(x[2] for x in boxes)) / 2
    cy = (min(x[1] for x in boxes) + max(x[3] for x in boxes)) / 2
    fig, ax = plt.subplots(figsize=size)
    draw_board(ax, b, targets, (cx - half, cx + half), (cy - half * size[1] / size[0], cy + half * size[1] / size[0]),
               labels=False, ref_labels=True, extra=extra)
    for x0, y0, w, h, c, ls, lab in overlays:
        ax.add_patch(Rectangle((x0, y0), w, h, fill=c.startswith('fill:'), fc=c[5:] if c.startswith('fill:') else 'none',
                               ec=c[5:] if c.startswith('fill:') else c, lw=1.8, ls=ls, zorder=9, alpha=0.9))
        if lab:
            ax.text(x0 + w / 2, y0 - 0.15, lab, ha='center', va='bottom', fontsize=9, color=c[5:] if c.startswith('fill:') else c,
                    zorder=10, bbox=dict(boxstyle='round,pad=0.1', fc='white', ec='none', alpha=0.8))
    ax.set_title(title, fontsize=11, color='#333333')
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)


def board_groups(groups, out, title=''):
    """Whole board only, every group of refs in red with one label per group: groups = [(label, [refs], (dx, dy))]."""
    b = pcbnew.LoadBoard(str(BOARD))
    allrefs = [r for _, refs, _ in groups for r in refs]
    fig, ax = plt.subplots(figsize=(12.5, 6.0))
    draw_board(ax, b, allrefs, labels=False)
    for lab, refs, _ in groups:
        for r in refs:
            x0, y0, x1, y1 = fp_box(b.FindFootprintByReference(r))
            ax.text((x0 + x1) / 2, y1 + 1.3, r, color=RED, fontsize=9, fontweight='bold', ha='center', va='top',
                    zorder=9, bbox=dict(boxstyle='round,pad=0.12', fc='white', ec='none', alpha=0.9))
    ax.set_title(title, fontsize=11, color='#333333')
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)


def board_dnp(red, amber, out, board, title=''):
    """Whole 1-RX board: refs not fitted in red, removed refs in amber, a legend instead of labels."""
    b = pcbnew.LoadBoard(str(board))
    fig, ax = plt.subplots(figsize=(12.5, 6.0))
    draw_board(ax, b, list(red), labels=True, extra=amber)
    ax.add_patch(Rectangle((0, 0), 0, 0, color=RED, label=f'not fitted ({len(red)} refs)'))
    ax.add_patch(Rectangle((0, 0), 0, 0, color='#e8a317', label=f'removed with /ADC_VCMA ({len(amber)} refs)'))
    ax.legend(loc='lower right', fontsize=10, framealpha=0.95)
    ax.set_title(title, fontsize=11, color='#333333')
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)


def mc1630_overlay(cx, cy):
    """YAT-3A+ land pattern from the MC1630 case drawing as par-12 states it: two rows of three 0.80 x 0.30 mm pads at
    0.65 mm pitch, row centres 1.90 mm apart along the signal path (2.70 mm overall), centre pad 0.65 x 1.25 mm."""
    o = []
    for sx in (-0.95, 0.95):
        for k in (-1, 0, 1):
            o.append((cx + sx - 0.40, cy + k * 0.65 - 0.15, 0.80, 0.30, 'fill:#1565c0', '-', ''))
    o.append((cx - 0.325, cy - 0.625, 0.65, 1.25, 'fill:#1565c0', '-', ''))
    o.append((cx - 1.35, cy - 1.0, 2.70, 2.0, '#1565c0', '--', 'YAT-3A+ pads, 2.70 mm'))
    return o


# ------------------------------------------------------------------------------------------ schematic
def sexp(s):
    tok = re.findall(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()]+', s)
    st = [[]]
    for t in tok:
        if t == '(':
            st.append([])
        elif t == ')':
            x = st.pop()
            st[-1].append(x)
        else:
            st[-1].append(t[1:-1] if t.startswith('"') else t)
    return st[0][0]


def find(node, key):
    return [c for c in node if isinstance(c, list) and c and c[0] == key]


def unit_bbox(sheet_file, ref):
    """Bounding boxes (mm, page coordinates) of every placed unit of ref on a sheet (rotation 0 only)."""
    root = sexp(Path(sheet_file).read_text())
    libs = {s[1]: s for s in find(find(root, 'lib_symbols')[0], 'symbol')}
    out = []
    for sym in find(root, 'symbol'):
        props = {p[1]: p[2] for p in find(sym, 'property')}
        if props.get('Reference') != ref:
            continue
        lib_id = find(sym, 'lib_id')[0][1]
        at = find(sym, 'at')[0]
        X, Y, rot = float(at[1]), float(at[2]), int(float(at[3])) if len(at) > 3 else 0
        mir = find(sym, 'mirror')
        unit = int(find(sym, 'unit')[0][1])
        pts = []
        for sub in find(libs[lib_id], 'symbol'):
            u = int(sub[1].rsplit('_', 2)[-2])
            if u not in (0, unit):
                continue
            for r in find(sub, 'rectangle'):
                for k in ('start', 'end'):
                    e = find(r, k)[0]
                    pts.append((float(e[1]), float(e[2])))
            for pl in find(sub, 'polyline'):
                for xy in find(find(pl, 'pts')[0], 'xy'):
                    pts.append((float(xy[1]), float(xy[2])))
            for pin in find(sub, 'pin'):
                a = find(pin, 'at')[0]
                px, py, pr = float(a[1]), float(a[2]), float(a[3])
                ln = float(find(pin, 'length')[0][1])
                d = {0: (1, 0), 90: (0, 1), 180: (-1, 0), 270: (0, -1)}[int(pr)]
                pts += [(px, py), (px + d[0] * ln, py + d[1] * ln)]
        # library y is up, sheet y is down; the bounding box is the same for either rotation sense
        sp = [(p[0], -p[1]) for p in pts]
        if mir and mir[0][1] == 'x':
            sp = [(x, -y) for x, y in sp]
        elif mir and mir[0][1] == 'y':
            sp = [(-x, y) for x, y in sp]
        if rot in (90, 270):
            sp = [(y, x) for x, y in sp]
        xs = [X + p[0] for p in sp]
        ys = [Y + p[1] for p in sp]
        out.append(dict(unit=unit, box=(min(xs), min(ys), max(xs), max(ys)), value=props.get('Value', '')))
    return out


def paper_mm(sheet_file):
    p = re.search(r'\(paper "(\w+)"', Path(sheet_file).read_text()).group(1)
    return {'A4': 297.0, 'A3': 420.0}[p]       # landscape page width


def sch_pdf():
    pdf = OUT / 'schematic.pdf'
    if not pdf.exists():
        subprocess.run(['kicad-cli', 'sch', 'export', 'pdf', '--exclude-drawing-sheet', '-o', str(pdf), str(SCH)],
                       check=True, capture_output=True)
    return pdf


def sch_page(must):
    """The PDF page whose text holds every string in must."""
    pdf = sch_pdf()
    n = int(re.search(r'Pages:\s+(\d+)', subprocess.run(['pdfinfo', str(pdf)], capture_output=True,
                                                         text=True).stdout).group(1))
    for i in range(1, n + 1):
        t = subprocess.run(['pdftotext', '-f', str(i), '-l', str(i), str(pdf), '-'], capture_output=True,
                           text=True).stdout
        if all(m in t for m in must):
            return i
    raise SystemExit(f'no page with {must}')


def render_page(page, dpi=200):
    png = OUT / f'sch_p{page}'
    subprocess.run(['pdftoppm', '-f', str(page), '-l', str(page), '-r', str(dpi), '-png', '-singlefile',
                    str(sch_pdf()), str(png)], check=True)
    return plt.imread(str(png) + '.png')


def schematic_figure(sheet, refs, must, out, margin=18.0, whole=False, title='', page=None):
    refs = [refs] if isinstance(refs, str) else refs
    boxes = [bx for r in refs for bx in unit_bbox(REPO / 'kicad' / sheet, r)]
    page = page or sch_page(must)
    img = render_page(page)
    h, w = img.shape[:2]
    s = w / paper_mm(REPO / 'kicad' / sheet)   # px per mm
    ref = ', '.join(refs)
    fig, ax = plt.subplots(figsize=(11.5, 5.6))
    if whole:
        ax.imshow(img)
        for bx in boxes:
            x0, y0, x1, y1 = bx['box']
            ax.add_patch(Rectangle((x0 * s - 8, y0 * s - 8), (x1 - x0) * s + 16, (y1 - y0) * s + 16, fill=False,
                                   ec=RED, lw=2))
        ax.set_title(title or f'Sheet {sheet}: every red box is a part of {ref} ({len(boxes)} symbol units)',
                     fontsize=11, color='#333333')
    else:
        x0 = min(b['box'][0] for b in boxes) - margin
        y0 = min(b['box'][1] for b in boxes) - margin
        x1 = max(b['box'][2] for b in boxes) + margin
        y1 = max(b['box'][3] for b in boxes) + margin
        ax.imshow(img[int(max(y0, 0) * s):int(y1 * s), int(max(x0, 0) * s):int(x1 * s)])
        for bx in boxes:
            a, b_, c, d = bx['box']
            ax.add_patch(Rectangle(((a - max(x0, 0)) * s - 8, (b_ - max(y0, 0)) * s - 8), (c - a) * s + 16,
                                   (d - b_) * s + 16, fill=False, ec=RED, lw=2))
        ax.set_title(title or f'Sheet {sheet}, around {ref}', fontsize=11, color='#333333')
    ax.axis('off')
    fig.tight_layout()
    fig.savefig(out, dpi=170)
    plt.close(fig)


# ------------------------------------------------------------------------------------------ charts
def fpga_options(out):
    # analysis/01_parts/build/choice_fpga.csv (par-03, JLC and DigiKey 2026-11-21);
    # amd-ds180-7series-overview p.3 Table 4 (logic cells, block RAM), p.15 Table 12 (temperature, Tj)
    rows = [  # label, jlc stock, jlc usd, cells, bram kb, tmin, tmax, note, chosen
        ('XC7A100T-1FTG256C\n(on the schematic)', 0, None, 101440, 4860, 0, 85,
         'Not stocked by JLC. DigiKey: 16, 52-week lead time', False),
        ('XC7A100T-1FTG256I\n(chosen)', 59, 123.59, 101440, 4860, -40, 100,
         'Same die, package and pins. Part number change only', True),
        ('XC7A35T-1FTG256C\n(upstream as-ordered)', 160, 97.98, 33280, 1800, 0, 85,
         'All 256 pins match, but 1/3 of the logic and a new bitstream', False),
        ('XC7A35T-1FTG256I', 51, 114.83, 33280, 1800, -40, 100,
         'As above, industrial temperature', False),
    ]
    fig, axs = plt.subplots(1, 4, figsize=(12.6, 4.6), sharey=True,
                            gridspec_kw=dict(width_ratios=[1, 1, 1, 1.25]))
    ys = list(range(len(rows)))[::-1]
    labels = [r[0] for r in rows]
    cols = [NAVY if r[8] else '#aab2c0' for r in rows]
    # 1 stock
    ax = axs[0]
    ax.barh(ys, [r[1] for r in rows], color=cols)
    ax.axvline(3, color=RED, ls='--', lw=1.3)
    ax.text(5, -0.55, 'need: 3', color=RED, fontsize=9.5, va='center')
    for y, r in zip(ys, rows):
        ax.text(r[1] + 3, y, str(r[1]) if r[1] else 'none', va='center', fontsize=10)
    ax.set_title('JLC stock\n(2026-11-21)', fontsize=11)
    ax.set_yticks(ys, labels, fontsize=10)
    ax.set_xlim(0, 200)
    # 2 price
    ax = axs[1]
    for y, r, c in zip(ys, rows, cols):
        if r[2] is None:
            ax.text(5, y, 'not at JLC\n(DigiKey 126.25)', va='center', fontsize=9, color=GREY)
        else:
            ax.barh(y, r[2], color=c)
            ax.text(r[2] + 2, y, f'${r[2]:.0f}', va='center', fontsize=10)
    ax.set_title('Price each at JLC\n(USD)', fontsize=11)
    ax.set_xlim(0, 160)
    # 3 logic
    ax = axs[2]
    ax.barh(ys, [r[3] / 1000 for r in rows], color=cols)
    for y, r in zip(ys, rows):
        ax.text(r[3] / 1000 + 2, y, f'{r[3] / 1000:.0f}k cells\n{r[4]:,} Kb RAM', va='center', fontsize=9)
    ax.set_title('Logic and block RAM\n(DS180 p.3, Table 4)', fontsize=11)
    ax.set_xlim(0, 150)
    # 4 temperature
    ax = axs[3]
    for y, r, c in zip(ys, rows, cols):
        ax.barh(y, r[6] - r[5], left=r[5], color=c, height=0.5)
        ax.text(r[6] + 3, y, f'{r[5]} to {r[6]} °C', va='center', fontsize=9.5)
    ax.axvline(0, color='#999999', lw=0.8)
    ax.set_xlim(-50, 160)
    ax.set_title('Junction temperature range\n(DS180 p.15, Table 12)', fontsize=11)
    for a in axs:
        a.tick_params(axis='x', labelsize=9)
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)


def pa_budget(out):
    # analysis/02_pa/build/requirements.csv (par-07): VCO +2 dBm, splitter 6.1 dB, PAT1220 3 dB, C300 0.1 dB,
    # 0.5 dB U14 to SMA (assumed); QPA9501 32 dB typ gain at 5.8 GHz (qorvo-qpa9501-datasheet p.2)
    steps = [('VCO out\n(U10)', 2.0), ('Splitter\nR9/R11/R12', -6.1), ('3 dB attenuator\n(U12)', -3.0),
             ('C300', -0.1), ('PA gain\n(U14, 32 dB typ)', 32.0), ('Line + coupler\n(assumed)', -0.5)]
    fig, ax = plt.subplots(figsize=(11.5, 4.6))
    lvl = 0.0
    xs = []
    for i, (lab, d) in enumerate(steps):
        start = lvl if i else 0.0
        lvl = start + d if i else d
        lo, hi = sorted((start, lvl))
        col = NAVY if d > 0 else '#aab2c0'
        if i == 0:
            lo, hi = 0, d
        ax.bar(i, hi - lo, bottom=lo, color=col, width=0.6)
        ax.text(i, hi + 0.8, f'{lvl:+.1f} dBm', ha='center', fontsize=10.5, fontweight='bold')
        xs.append(lab)
    ax.axhline(25, color=RED, ls='--', lw=1.4)
    ax.text(-0.3, 25.6, 'target: 25 dBm at the SMA', color=RED, ha='left', fontsize=10)
    ax.axhline(0, color='#999999', lw=0.8)
    ax.set_xticks(range(len(steps)), xs, fontsize=9.5)
    ax.set_ylabel('Signal level (dBm)')
    ax.set_ylim(-12, 30)
    ax.set_title('TX power budget with the QPA9501: about 24.3 dBm at the SMA, 0.7 dB under the 25 dBm target',
                 fontsize=11)
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)


MATRIX_C = {'y': '#d8eed8', 'p': '#fff0c7', 'n': '#f6d0d0', '?': '#eeeeee'}


def matrix(cols, rows, out, W=2.2, L=2.6, H=0.82, fs=9.5):
    """Options table drawn as coloured cells: rows = [(name, [(y|p|n|?, text), ...])]; '(chosen)' in a name boxes it."""
    fig, ax = plt.subplots(figsize=(12.6, 0.95 * len(rows) + 1.0))
    for j, c in enumerate(cols):
        ax.text(L + j * W + W / 2, 0.15, c, ha='center', va='bottom', fontsize=10, fontweight='bold', color='#333333')
    for i, (name, cells) in enumerate(rows):
        y = -(i + 1) * H
        chosen = 'chosen' in name
        ax.text(0.05, y + H / 2, name, va='center', fontsize=10.5, fontweight='bold' if chosen else 'normal',
                color=NAVY if chosen else '#333333')
        for j, (k, t) in enumerate(cells):
            ax.add_patch(FancyBboxPatch((L + j * W + 0.06, y + 0.06), W - 0.12, H - 0.12,
                                        boxstyle='round,pad=0,rounding_size=0.08', fc=MATRIX_C[k], ec='none'))
            ax.text(L + j * W + W / 2, y + H / 2, t, ha='center', va='center', fontsize=fs, color='#222222')
        if chosen:
            ax.add_patch(Rectangle((0, y + 0.02), L + len(cols) * W, H - 0.04, fill=False, ec=NAVY, lw=1.8))
    ax.set_xlim(0, L + len(cols) * W)
    ax.set_ylim(-(len(rows) + 0.1) * H, 0.9)
    ax.axis('off')
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)


def atten_matrix(out):
    # analysis/01_parts/build/choice_atten.csv; docs/par-03-choices.md (atten); pat1220-attenuator-datasheet p.1
    # (PAT0816 DC-10 GHz 64 mW, PAT1220 DC-3 GHz 100 mW); minicircuits-yat-3a-datasheet p.1-2, p.4
    matrix(['Rated frequency', 'Power rating\n(drive about -4 dBm)', 'Board change', 'JLC stock\n(need 6, both boards)',
            'Loss at 5.8 GHz'], [
        ('YAT-3A+ (chosen)', [('y', 'DC to 18 GHz'), ('y', '2 W'), ('p', 'new 2 x 2 mm\nland pattern'),
                              ('y', '95; 10 bought'), ('y', '2.92 dB typ\n(2.5-3.5 dB spec)')]),
        ('PAT1220-C-3DB-T5\n(original)', [('n', 'DC to 3 GHz only'), ('y', '100 mW'), ('y', 'none'),
                                          ('n', 'out of stock\n2026-11-24'), ('?', 'not specified\nabove 3 GHz')]),
        ('PAT0816-C-3DB-T5', [('y', 'DC to 10 GHz'), ('y', '64 mW'), ('p', '0603 footprint'),
                              ('n', 'pre-order only\n2026-11-24'), ('?', 'not compared')]),
        ('T pad of three 0402s\n(10 / 120 / 10 ohm)', [('?', 'not evaluated'), ('?', 'not evaluated'),
                                                        ('p', 'three resistors'), ('y', 'Basic parts'),
                                                        ('?', 'not evaluated')]),
    ], out)


def y2_matrix(out):
    # analysis/01_parts/build/choice_y2.csv; epson-tg2520smn-datasheet p.1; par-14 snapshot 2026-11-25 (Epson stock)
    matrix(['Package against the\n2.5 x 2.0 mm footprint', 'Frequency\nand stability', 'Supply', 'JLC stock',
            'Extra part needed'], [
        ('X1G0054210307\nEpson TG2520SMN (chosen)', [('y', '2.5 x 2.0 mm: fits'), ('y', '40 MHz, +/-0.5 ppm\n-40 to 85 C'),
                                                     ('y', '2.66-3.465 V\n(board: 3.3 V)'), ('y', '4775 (2026-11-25)'),
                                                     ('p', '10 nF DC block\n(R19 becomes it)')]),
        ('ECS-TXO-32CSMV-400\n(on the schematic)', [('n', '3.2 x 2.5 mm:\ndoes not fit'), ('y', '40 MHz, 1.0 ppm'),
                                                     ('?', 'not compared'), ('n', '24 (2026-11-21)'), ('y', 'none')]),
    ], out, H=0.95)


def y2_path(out):
    # epson-tg2520smn-datasheet p.1: clipped sine, external DC-cut capacitor of at least 0.01 uF on the output
    fig, ax = plt.subplots(figsize=(12.0, 2.6))
    blocks = [(0.3, 'Y2  TCXO\nEpson TG2520SMN\n40 MHz clipped sine', NAVY, 'white'),
              (4.4, 'R19\nwas a 0 ohm link\nnow a 10 nF capacitor', '#fff0c7', '#222222'),
              (8.5, 'U6  clock generator\nPL133-37\ninput FIN', '#e3e7ee', '#222222')]
    for x, t, fc, tc in blocks:
        ax.add_patch(FancyBboxPatch((x, 0.3), 3.2, 1.5, boxstyle='round,pad=0.05,rounding_size=0.15', fc=fc,
                                    ec='#666666'))
        ax.text(x + 1.6, 1.05, t, ha='center', va='center', fontsize=11.5, color=tc, fontweight='bold')
    for x in (3.55, 7.65):
        ax.annotate('', xy=(x + 0.8, 1.05), xytext=(x, 1.05), arrowprops=dict(arrowstyle='->', lw=2, color='#444444'))
    ax.text(6.0, 2.15, 'Epson: "Please attach an external DC-cut capacitor to the out pin" (at least 0.01 uF)',
            ha='center', fontsize=10.5, color=RED)
    ax.set_xlim(0, 12)
    ax.set_ylim(0, 2.5)
    ax.axis('off')
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)


def inductor_peaks(out):
    # analysis/12_rail_loads/build/summary.csv (par-11); APS0650M330A Isat 3.53 A typ (coilank-aps1040m330a-datasheet
    # p.6); SRR6040A about 1.0 A (analysis/01_parts/build/choice_inductor.csv)
    import csv
    rows = list(csv.DictReader(open(REPO / 'analysis/12_rail_loads/build/summary.csv')))
    fig, ax = plt.subplots(figsize=(12.0, 4.6))
    labels, x = [], 0
    for r in rows:
        c = NAVY if r['Board'] == '2-RX' else '#c86b00'
        ax.bar(x, float(r['Peak A']), color=c, width=0.7)
        ax.text(x, float(r['Peak A']) + 0.06, f"{float(r['Peak A']):.2f} A", ha='center', fontsize=9.5)
        labels.append(f"{r['Board']}\n{r['Rail']}")
        x += 1
    for y, t, c, ls, x0, dy, va in ((3.53, 'APS0650M330A saturation current, 3.53 A (chosen)', NAVY, '-', -0.45, 0.06,
                                     'bottom'),
                                    (2.1, '60 % of that, 2.1 A: the design mark used in par-11', GREEN, '--', -0.45,
                                     0.06, 'bottom'),
                                    (1.0, 'SRR6040A (original), about 1.0 A', RED, ':', 2.4, -0.06, 'top')):
        ax.axhline(y, color=c, ls=ls, lw=1.6)
        ax.text(x0, y + dy, t, color=c, fontsize=9.5, ha='left', va=va,
                bbox=dict(boxstyle='round,pad=0.1', fc='white', ec='none', alpha=0.85))
    ax.set_xticks(range(len(labels)), labels)
    ax.set_ylabel('Worst-case peak inductor current (A)')
    ax.set_ylim(0, 4.0)
    ax.set_title('Every rail on both boards stays under 36 % of the new inductor\'s saturation current; '
                 'the original part sits below the 3V8 and 5V6 peaks', fontsize=11)
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)


def inductor_options(out):
    # analysis/01_parts/build/choice_inductor.csv (par-03, JLC 2026-11-21/22); APS0650M330A stock: par-14 2026-11-25;
    # LMR51420 current limit 3.5 A typ, 5.1 A max (ti-lmr51420-datasheet p.5; p.18 asks for Isat above it)
    opts = [('SRR6040A-330M (original)', 1.0, None, 'existing footprint', 'JLC 3 (need 9)'),
            ('CDRH6D28NP-330NC', 0.97, None, '6.7 mm class', 'JLC 2386'),
            ('SRR6038-330Y', 1.20, None, '6.8 mm class', 'JLC 88'),
            ('SMS0650-330MT', 2.8, 3.3, '7 x 6.6 mm', 'JLC 21335'),
            ('APS0650M330A (chosen)', 3.53, None, '7.7 x 6.6 mm', 'JLC 16114'),
            ('APS1040M330A', 4.4, 5.0, '11 x 10 mm', 'JLC 19638')]
    fig, ax = plt.subplots(figsize=(12.4, 4.6))
    ys = list(range(len(opts)))[::-1]
    ax.axvspan(3.5, 5.1, color='#f6d0d0', alpha=0.6, zorder=0)
    ax.text(4.3, len(opts) - 0.35, 'regulator current limit\n3.5 A typ to 5.1 A max', ha='center', fontsize=9.5,
            color=RED, va='bottom')
    ax.axvline(1.28, color=GREY, ls='--', lw=1.3)
    ax.text(1.3, -0.75, 'worst-case peak in use: 1.28 A', fontsize=9.5, color=GREY)
    for y, (n, a, b, size, stock) in zip(ys, opts):
        c = NAVY if 'chosen' in n else '#aab2c0'
        ax.barh(y, a, color=c, height=0.6, zorder=2)
        ax.text(a + 0.05, y, f'{a:g} A' + (f' / {b:g} A' if b else ''), va='center', fontsize=9.5, zorder=3)
        ax.text(6.9, y, f'{size}   |   {stock}', va='center', fontsize=9.5, color='#333333')
    ax.set_yticks(ys, [o[0] for o in opts], fontsize=10)
    ax.set_xlim(0, 10.5)
    ax.set_ylim(-1, len(opts) + 0.4)
    ax.set_xticks([0, 1, 2, 3, 4, 5, 6])
    ax.set_xlabel('Rated current (A), as listed in the par-03 comparison')
    ax.text(6.9, len(opts) - 0.35, 'Body size   |   stock', fontsize=10, fontweight='bold', va='bottom')
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)


def ldo_matrix(out):
    # analysis/01_parts/build/choice_ldo.csv (par-03); docs/par-03-choices.md (ldo); TPS7A4901 stock 11192 at the choice
    matrix(['In JLC stock\n(need 6, both boards)', 'Board change', 'Output noise', 'Other'], [
        ('TPS7A4901DGNR (chosen)', [('y', '11192'), ('p', 'new 8-pin footprint\n+ feedback divider'),
                                    ('y', '21 uVrms\n(datasheet p.6)'), ('p', 'tight fit at U21')]),
        ('LP2985A-10DBVR\n(on the schematic)', [('n', 'not in the JLC\ndatabase'), ('y', 'none'), ('y', '30 uVrms'),
                                                 ('n', 'DigiKey 2467,\n26-week lead')]),
        ('LP2985-10DBVR\n(non-A)', [('n', '0'), ('y', 'none'), ('?', 'not compared'), ('p', '1.5 % instead of 1 %')]),
        ('TPS7A2401DBVR', [('y', '10510'), ('p', 'same 5-pin footprint\n+ feedback divider'), ('?', 'not compared'),
                           ('y', 'the fallback if\nU21 does not fit')]),
        ('MIC5205YM5-TR', [('y', '7432'), ('p', 'feedback divider'), ('?', 'not compared'),
                           ('n', '16 V max input\non the 12 V rail')]),
    ], out, W=2.5)


def ldo_fit(out):
    # docs/par-03-choices.md (ldo): about 3.6 x 5.7 mm free around U21, about 3.1 x 5.8 mm for the part, no vias
    fig, ax = plt.subplots(figsize=(6.0, 4.6))
    ax.add_patch(Rectangle((0, 0), 3.6, 5.7, fill=True, fc='#d8eed8', ec=GREEN, lw=2, ls='--'))
    ax.add_patch(Rectangle((0.25, -0.05), 3.1, 5.8, fill=False, ec=NAVY, lw=2.5))
    ax.text(1.8, 5.95, 'free space: about 3.6 x 5.7 mm', ha='center', color=GREEN, fontsize=11)
    ax.text(1.8, 2.85, 'TPS7A4901\nwith pads\nabout 3.1 x 5.8 mm', ha='center', va='center', color=NAVY, fontsize=11,
            fontweight='bold')
    ax.text(1.8, -0.45, '0.1 mm longer than the space: C85 or C102 may move about 1 mm', ha='center', color=RED,
            fontsize=10)
    ax.set_xlim(-0.8, 4.4)
    ax.set_ylim(-0.8, 6.4)
    ax.set_aspect('equal')
    ax.axis('off')
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)


def sma_matrix(out):
    # docs/par-03-choices.md (sma); analysis/01_parts/build/choice_sma.csv; batwireless-bwsma-ke-p001-datasheet p.4-6
    matrix(['Type', 'Rated to', 'Board change', 'Stock', 'Assembly'], [
        ('CONSMA003.062\nTE/Linx (chosen)', [('y', 'edge launch'), ('y', 'on the schematic'), ('y', 'none'),
                                             ('y', 'DigiKey 5353, $4.35'), ('p', 'hand-soldered\nafter JLC assembly')]),
        ('BWSMA-KE-P001\nBat Wireless', [('n', 'vertical\nthrough-hole jack'), ('p', '6 GHz'), ('n', 'new footprint'),
                                         ('y', 'JLC 84178, $0.41'), ('y', 'JLC places it')]),
        ('Amphenol 132134\n(C3174425)', [('y', 'edge launch'), ('?', 'not checked'), ('?', 'fit not checked'),
                                         ('y', 'JLC stock'), ('y', 'JLC places it')]),
        ('Cinch 142-0701-201\n(C3176078)', [('y', 'edge launch'), ('?', 'not checked'), ('?', 'fit not checked'),
                                            ('y', 'JLC stock'), ('y', 'JLC places it')]),
    ], out)


def mixer_matrix(out):
    # docs/par-03-choices.md (mixer, 2026-11-24); adi-adl5801-datasheet p.4; adi-adl5802-datasheet p.4, p.6
    matrix(['Channels', 'Noise figure\nat 5500 MHz', 'Conversion gain', 'Board change', 'Stock'], [
        ('ADL5802ACPZ-R7\n(kept, chosen)', [('y', '2 (one per RX chain)'), ('y', '14 dB'), ('y', 'higher'),
                                            ('y', 'none'), ('p', 'JLC 0; 3 bought;\n3 through sourcing')]),
        ('ADL5801\n(1-RX only option)', [('y', '1 (enough for 1-RX)'), ('n', '16.2 dB'), ('n', 'lower (p.4)'),
                                         ('n', 'every signal pin moves:\nreroute + new IF sims'), ('?', 'not compared')]),
    ], out, H=0.95)


def lmr_matrix(out):
    # analysis/01_parts/build/choice_lmr.csv; ti-lmr51420-datasheet p.3 (variants), p.26 (package)
    matrix(['Switching', 'Light-load mode', 'JLC stock\n(need 9)', 'Effect on the IF'], [
        ('LMR51420YFDDCR\n(chosen)', [('y', '1.1 MHz'), ('y', 'fixed frequency\n(FPWM)'), ('y', '3046'),
                                      ('p', 'one tone at 1.1 MHz,\nabove the 1 MHz band')]),
        ('LMR51420Y', [('y', '1.1 MHz'), ('n', 'pulse skipping\n(PFM)'), ('y', '16547'), ('n', 'burst tones that\nmove with load')]),
        ('LMR51420X', [('y', '500 kHz'), ('n', 'PFM'), ('n', '2'), ('n', '500 kHz: inside\nthe 1 MHz band')]),
        ('LMR51420XF', [('y', '500 kHz'), ('y', 'FPWM'), ('n', '0'), ('n', '500 kHz: inside\nthe 1 MHz band')]),
    ], out, W=2.6)


def tgrade_matrix(out):
    # analysis/01_parts/build/choice_tgrade.csv; docs/par-03-choices.md (tgrade); microchip-pl133-37-datasheet p.5
    matrix(['Temperature range', 'Package', 'Stock', 'Used on'], [
        ('PL133-37TC-R', [('p', '0 to 70 °C'), ('y', 'SOT23-6, same footprint'), ('y', 'JLC 99, $1.03'),
                          ('y', '1-RX (JLC stock only)')]),
        ('PL133-37TI-R', [('y', '-40 to 85 °C'), ('y', 'SOT23-6, same footprint'), ('p', 'not at JLC;\nDigiKey 2245'),
                          ('y', '2-RX (sourcing order)')]),
    ], out, W=2.7, H=0.95)


def opamp_matrix(out):
    # analysis/01_parts/build/choice_opamp.csv; docs/par-03-choices.md (opamp); adi-lt6232-datasheet p.2-4, p.9, p.22
    matrix(['Temperature', 'Footprint', 'JLC stock', 'Board'], [
        ('LT6232CGN#PBF quad\n(chosen, 2-RX)', [('p', 'spec 0 to 70 °C,\nworks -40 to 85 °C'), ('y', 'SSOP-16, as today'),
                                                ('p', '2 for 3 boards; 3 bought\n2026-11-30, no spare'), ('y', '2-RX')]),
        ('LT6231CS8 dual\n(chosen, 1-RX)', [('p', 'C grade'), ('p', 'SO-8: reroute amp B,\nV+ and V-'), ('y', '54'),
                                            ('y', '1-RX (amps A, B only)')]),
        ('LT6232IGN#PBF quad\n(on the schematic)', [('y', '-40 to 85 °C'), ('y', 'SSOP-16, as today'),
                                                    ('n', 'not stocked;\nDigiKey 63, 24 wk'), ('?', 'not chosen')]),
        ('2 x LT6231CS8 per board', [('p', 'C grade'), ('n', 'two SO-8 in place\nof one SSOP-16'), ('y', '54'),
                                     ('?', 'not chosen for 2-RX')]),
    ], out, W=2.6)


def balun_matrix(out):
    # johanson-5400bl15b0050001e-datasheet p.1; tdk-hhm1907b1-datasheet p.2-3; docs/par-03-choices.md (balun)
    matrix(['Passband', 'Amplitude balance', 'Insertion loss', 'Footprint', 'Stock'], [
        ('Johanson 5400BL15B0050001E\n(2-RX, as schematic)', [('p', '4900-5875 MHz'), ('y', '2 dB max'), ('y', '1.0 dB max'),
                                                             ('y', '0805, 5 pads, as today'), ('p', 'not at JLC;\nDigiKey 6860')]),
        ('TDK HHM1907B1\n(1-RX)', [('y', '4900-5950 MHz'), ('p', '2.5 dB max'), ('y', '0.8 dB max'),
                                   ('p', '0402, 4 pads:\nnew footprint'), ('y', 'JLC 7754, $0.10')]),
    ], out, W=2.3, L=3.2, H=0.95)


def adc_matrix(out):
    # analysis/01_parts/build/choice_adc.csv (par-03, JLC and DigiKey 2026-11-21/22); analysis/03_sourcing (par-09)
    matrix(['Board change', 'JLC stock', 'DigiKey', 'Temperature'], [
        ('LTC2292IUP#PBF\n(chosen, 2-RX)', [('y', 'none'), ('n', '0'), ('y', '334, $51.64,\n13 wk'), ('y', '-40 to 85 °C')]),
        ('LTC2292CUP#PBF', [('y', 'none'), ('n', '0'), ('n', '34, $43.73,\n52 wk'), ('p', '0 to 70 °C')]),
        ('LTC2298IUP\n(14-bit, same pins)', [('y', 'none (FPGA reads\nthe top 12 bits)'), ('n', '0'),
                                             ('p', '125, $140.36,\n13 wk'), ('y', '-40 to 85 °C')]),
        ('ADS7863ARGET', [('n', 'redesign: SAR,\nserial, firmware'), ('y', '250'), ('y', '370, $20.81'), ('?', 'not compared')]),
        ('AD7356BRUZ', [('n', 'redesign: 2.5 V,\nserial, firmware'), ('y', '370'), ('n', '0'), ('?', 'not compared')]),
        ('ADS4229IRGCT', [('n', 'redesign: 1.8 V,\n250 MSPS'), ('n', '8'), ('y', '443, $108.53'), ('?', 'not compared')]),
    ], out, W=2.7, H=0.78)


def fb4_matrix(out):
    # analysis/01_parts/build/choice_fb4.csv (Murata table, murata-blm18pg181sn1d-datasheet); par-14 snapshot 2026-11-25
    matrix(['Rated current\n85 / 125 °C', 'DC resistance', 'Impedance\nat 100 MHz', 'Footprint', 'JLC stock'], [
        ('BLM18KG221SN1D\n(chosen)', [('y', '2.2 / 1.5 A'), ('y', '0.05 ohm typ'), ('p', '220 ohm (new curve:\nsim-01 must check)'),
                                      ('y', '0603, same'), ('y', '45326')]),
        ('BLM18PG181SN1D\n(original, fallback)', [('p', '1.5 / 1.0 A'), ('p', '0.09 ohm typ'), ('y', '180 ohm'),
                                                  ('y', '0603'), ('y', '235541')]),
    ], out, W=2.4, L=3.0, H=0.95)


def pa_matrix(out):
    # analysis/02_pa/build/comparison.csv (par-07, JLC and DigiKey 2026-11-21)
    cols = ['Covers\n5.60-5.90 GHz', 'Gain / P1dB\n(typ)', 'Fits today\'s U14\nfootprint and supply', 'JLC stock\n(need 3)',
            'Still made']
    rows = [
        ('QPA9501TR13 (chosen)', [('y', '4.9-5.9 GHz'), ('y', '32 dB / 33 dBm'), ('y', 'same pins and enable'),
                                  ('y', '20'), ('y', 'active')]),
        ('TQP5525 (original)', [('y', '4.9-5.925 GHz'), ('y', '32 dB / 32 dBm'), ('y', 'no change'), ('y', '100 left'),
                                ('n', 'discontinued')]),
        ('SE5004L-R', [('p', 'to 5.85 GHz only'), ('y', '32 dB / 34 dBm'), ('p', 'enable pin needs\na schematic change'),
                       ('y', '1181'), ('?', 'not checked')]),
        ('SE5023L-R', [('p', 'to 5.85 GHz only'), ('y', '32 dB / 34 dBm'), ('p', 'layout and\nschematic change'),
                       ('n', '0 (DigiKey only)'), ('?', 'not checked')]),
        ('AWL9924', [('n', 'gap 5.85-5.90 GHz'), ('n', '29 dB / 27 dBm'), ('n', '3.3 V part,\nnew footprint'),
                     ('n', 'none'), ('n', 'broker stock only')]),
    ]
    C = {'y': ('#d8eed8', GREEN, 'Yes'), 'p': ('#fff0c7', AMBER, 'Partly'), 'n': ('#f6d0d0', RED, 'No'),
         '?': ('#eeeeee', GREY, '?')}
    fig, ax = plt.subplots(figsize=(12.6, 4.8))
    W, H, L = 2.2, 0.82, 2.6
    for j, c in enumerate(cols):
        ax.text(L + j * W + W / 2, 0.15, c, ha='center', va='bottom', fontsize=10, fontweight='bold', color='#333333')
    for i, (name, cells) in enumerate(rows):
        y = -(i + 1) * H
        chosen = 'chosen' in name
        ax.text(0.05, y + H / 2, name, va='center', fontsize=10.5, fontweight='bold' if chosen else 'normal',
                color=NAVY if chosen else '#333333')
        for j, (k, t) in enumerate(cells):
            fc, ec, word = C[k]
            ax.add_patch(FancyBboxPatch((L + j * W + 0.06, y + 0.06), W - 0.12, H - 0.12,
                                        boxstyle='round,pad=0,rounding_size=0.08', fc=fc, ec='none'))
            ax.text(L + j * W + W / 2, y + H / 2, t, ha='center', va='center', fontsize=9.5, color='#222222')
        if chosen:
            ax.add_patch(Rectangle((0, y + 0.02), L + len(cols) * W, H - 0.04, fill=False, ec=NAVY, lw=1.8))
    ax.set_xlim(0, L + len(cols) * W)
    ax.set_ylim(-(len(rows) + 0.1) * H, 0.9)
    ax.axis('off')
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)


if __name__ == '__main__':
    fpga_options(OUT / 'fpga_options.png')
    pa_budget(OUT / 'pa_budget.png')
    pa_matrix(OUT / 'pa_matrix.png')
    atten_matrix(OUT / 'atten_matrix.png')
    y2_matrix(OUT / 'y2_matrix.png')
    y2_path(OUT / 'y2_path.png')
    inductor_peaks(OUT / 'inductor_peaks.png')
    inductor_options(OUT / 'inductor_options.png')
    ldo_matrix(OUT / 'ldo_matrix.png')
    ldo_fit(OUT / 'ldo_fit.png')
    board_locator('U30', 'FPGA', OUT / 'board_U30.png')
    board_locator('U14', 'Power amplifier', OUT / 'board_U14.png', zoom=10)
    board_locator('U12', '3 dB attenuator', OUT / 'board_U12.png', zoom=6, extra=('R11', 'C300'))
    board_locator(['Y2', 'R19'], '40 MHz oscillator', OUT / 'board_Y2.png', zoom=7)
    board_locator(['L5', 'L6', 'L7'], 'Buck inductors', OUT / 'board_L5.png', zoom=12, callout=(10, 12))
    board_locator('U21', '10 V LDO', OUT / 'board_U21.png', zoom=7, extra=('C85', 'C102'))
    schematic_figure('fpga.kicad_sch', 'U30', ['U30', 'IO_L1'], OUT / 'sch_U30.png', whole=True,
                     title="Sheet 'fpga': U30 is drawn as 7 symbol units (red boxes)")
    schematic_figure('tx.kicad_sch', 'U14', ['U14', 'PA_EN'], OUT / 'sch_U14.png', margin=45,
                     title="Sheet 'tx' around U14, as drawn today (still labelled TQP5525)")
    schematic_figure('tx.kicad_sch', 'U12', ['U12', 'PA_EN'], OUT / 'sch_U12.png', margin=30,
                     title="Sheet 'tx' around U12, as drawn today (still labelled PAT1220-3dB)")
    schematic_figure('clock.kicad_sch', ['Y2', 'R19'], ['Y2', 'R19'], OUT / 'sch_Y2.png', margin=25,
                     title="Sheet 'clock' around Y2 and R19, as drawn today (ECS part, R19 = 0 ohm)")
    schematic_figure('power.kicad_sch', ['U17', 'U18', 'U19', 'L5', 'L6', 'L7'], ['L5', 'U21'], OUT / 'sch_L5.png',
                     margin=8,
                     title="Sheet 'power': the three bucks and L5-L7, as drawn today (SRR6040A)")
    schematic_figure('power.kicad_sch', 'U21', ['L5', 'U21'], OUT / 'sch_U21.png', margin=25,
                     title="Sheet 'power' around U21, as drawn today (LP2985A-10)")
    # items 7-12
    sma_matrix(OUT / 'sma_matrix.png')
    mixer_matrix(OUT / 'mixer_matrix.png')
    lmr_matrix(OUT / 'lmr_matrix.png')
    tgrade_matrix(OUT / 'tgrade_matrix.png')
    opamp_matrix(OUT / 'opamp_matrix.png')
    balun_matrix(OUT / 'balun_matrix.png')
    board_locator(['P1', 'P2', 'U15'], 'SMA connectors', OUT / 'board_SMA.png', zoom=14, callout=(-60, -12))
    board_locator('U29', 'Mixer', OUT / 'board_U29.png', zoom=9)
    board_groups([('U17-U19 bucks', ['U17', 'U18', 'U19'], (0, -9)),
                  ('U22-U24 LDOs', ['U22', 'U23', 'U24'], (0, 12)),
                  ('U25 3.3 V LDO', ['U25'], (-12, 10)),
                  ('U10 VCO', ['U10'], (0, -9)),
                  ('U3 6 dB attenuator', ['U3'], (-8, -9)),
                  ('D1-D7 LEDs', ['D1', 'D2', 'D3', 'D5', 'D6', 'D7'], (14, 8)),
                  ('CON2 DC jack', ['CON2'], (-4, 12)),
                  ('J2 2x8 header', ['J2'], (10, 8)),
                  ('J1 USB-C', ['J1'], (14, 0))], OUT / 'board_place.png',
                 title='Item 9 parts on the 2-RX board (same places on the 1-RX)')
    board_locator('U6', 'Clock generator', OUT / 'board_U6.png', zoom=7)
    board_locator('U45', 'IF op-amp', OUT / 'board_U45.png', zoom=9)
    board_locator(['U26', 'U27', 'U28'], 'Mixer input baluns', OUT / 'board_U26.png', zoom=10)
    schematic_figure('rx.kicad_sch', 'P1', [], OUT / 'sch_P1.png', margin=30, page=10,
                     title="Sheet 'rx' (receive chain 1) around P1")
    schematic_figure('tx.kicad_sch', 'U15', ['U15'], OUT / 'sch_U15.png', margin=30, page=9,
                     title="Sheet 'tx' around U15 (TX output)")
    schematic_figure('mixer.kicad_sch', 'U29', ['U29', 'U26'], OUT / 'sch_U29.png', margin=15,
                     title="Sheet 'mixer' around U29")
    schematic_figure('clock.kicad_sch', 'U6', ['Y2', 'R19'], OUT / 'sch_U6.png', margin=25,
                     title="Sheet 'clock' around U6 (value: PL133-37, no grade)")
    schematic_figure('opamp_amp.kicad_sch', 'U45', ['U45'], OUT / 'sch_U45.png', margin=12,
                     title="Sheet 'opamp_amp': the four amplifiers of U45 (red boxes)")
    schematic_figure('mixer.kicad_sch', ['U26', 'U27', 'U28'], ['U29', 'U26'], OUT / 'sch_U26.png', margin=12,
                     title="Sheet 'mixer': baluns U26-U28 feeding the mixer")
    # items 13-18
    adc_matrix(OUT / 'adc_matrix.png')
    fb4_matrix(OUT / 'fb4_matrix.png')
    board_locator('U8', 'ADC', OUT / 'board_U8.png', zoom=10)
    board_locator(['U39', 'U24', 'U23'], 'ADC supply and the LDOs it enables', OUT / 'board_seq.png', zoom=30,
                  callout=(-40, -8))
    board_locator('FB4', 'PA supply bead', OUT / 'board_FB4.png', zoom=6)
    schematic_figure('adc.kicad_sch', 'U8', ['AINA', 'U39'], OUT / 'sch_U8.png', margin=12,
                     title="Sheet 'adc' around U8, as drawn today (LTC2292, the 2-RX part)")
    schematic_figure('power.kicad_sch', ['U24', 'U23'], ['U23', 'U24'], OUT / 'sch_seq.png', margin=12,
                     title="Sheet 'power': U24 (3V3A) and U23 (1V8), whose enables move from 3V8 to 3V0")
    schematic_figure('tx.kicad_sch', 'FB4', ['U14', 'PA_EN'], OUT / 'sch_FB4.png', margin=40,
                     title="Sheet 'tx' around FB4, the 5 V feed to the PA (still labelled BLM18PG181SN1D)")
    import csv as _csv
    nf, rm = [], []
    for x in _csv.DictReader(open(REPO / 'parts/final_parts.csv')):
        if x['board'] == '1rx' and x['change'] == 'design' and x['chosen_mpn'].startswith('(not fitted)'):
            nf += x['refs'].split(';')
        if x['board'] == '1rx' and x['chosen_mpn'].startswith('(removed)'):
            rm += x['refs'].split(';')
    board_dnp(nf, rm, OUT / 'board_rx2.png', REPO / 'kicad-1rx/fmcw3_1rx.kicad_pcb',
              title='1-RX board: parts left off for receive chain 2 and the unused op-amp halves')
    # follow-up close-ups with previews of the new parts
    b = pcbnew.LoadBoard(str(BOARD))
    p = {x.GetNumber(): x.GetPosition() for x in b.FindFootprintByReference('U12').Pads()}
    ucx, ucy = mm((p['1'].x + p['2'].x) // 2), mm((p['1'].y + p['3'].y) // 2)
    board_closeup('U12', OUT / 'fu_U12.png', 4.0, extra=('R11', 'C300'), overlays=mc1630_overlay(ucx, ucy),
                  title='U12 today (red), R11 and C300 (amber), YAT-3A+ pads from the MC1630 drawing (blue, preview)')
    ov = []
    for ref in ('L5', 'L6', 'L7'):
        x0, y0, x1, y1 = fp_box(b.FindFootprintByReference(ref))
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        ov.append((cx - 3.3, cy - 3.85, 6.6, 7.7, '#1565c0', '--', 'APS0650 body'))
        ov.append((cx - 3.55, cy - 4.1, 7.1, 8.2, '#1565c0', ':', ''))
    board_closeup(['L5', 'L6', 'L7'], OUT / 'fu_L5.png', 22.0, overlays=ov, size=(11.5, 5.0),
                  title='L5-L7 today (red) with the APS0650 body, 6.6 x 7.7 mm max (blue dashed, preview) '
                        'and a 0.25 mm courtyard (dotted)')
    x0, y0, x1, y1 = fp_box(b.FindFootprintByReference('U21'))
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    board_closeup('U21', OUT / 'fu_U21.png', 6.0, extra=('C85', 'C102', 'C88', 'C89', 'C95', 'C98'),
                  overlays=[(cx - 2.9, cy - 1.55, 5.8, 3.1, '#1565c0', '--', 'leads along X'),
                            (cx - 1.55, cy - 2.9, 3.1, 5.8, '#6a1b9a', ':', 'leads along Y')],
                  title='U21 today (red), neighbours par-12 checks (amber), TPS7A4901 outline both ways (preview)')
    print('done')
