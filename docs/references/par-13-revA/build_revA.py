"""Mockup: parts_final_ppt_revA on the CPSL@Duke template. Writes reports/temp/parts_final_ppt_revA.pptx.

Run from the repo root, after reports/temp/revA_figs.py:
    ./run --native uv run python -I reports/temp/build_revA.py
"""
from pathlib import Path

import yaml
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

REPO = Path(__file__).resolve().parents[3]
OUT = REPO / 'reports/temp'
FIG = OUT / 'revA_build'
TEMPLATE = REPO / 'reports/templates/CPSL@Duke_Template.pptx'

NAVY = RGBColor(0x01, 0x21, 0x69)
RED = RGBColor(0xC0, 0x00, 0x00)
INK = RGBColor(0x22, 0x22, 0x22)
GREY = RGBColor(0x59, 0x59, 0x59)
LIGHT = RGBColor(0xF2, 0xF4, 0xF8)
RULE = RGBColor(0xD0, 0xD5, 0xDD)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)

GREYCHIP = (RGBColor(0xE3, 0xE7, 0xEE), INK)
CHIP = {  # label: (fill, text)
    'Both': (NAVY, WHITE), '2-RX': (RGBColor(0x00, 0x7A, 0x87), WHITE), '1-RX': (RGBColor(0xC8, 0x6B, 0x00), WHITE),
    'Part number only': GREYCHIP, 'No board change': GREYCHIP, 'Not bought': GREYCHIP,
    'New footprint': (RGBColor(0xFF, 0xE2, 0x9A), INK),
    'Circuit change': (RGBColor(0xF6, 0xC6, 0xC6), INK), 'Footprint + circuit': (RGBColor(0xF6, 0xC6, 0xC6), INK),
    'New board variant': (RGBColor(0xF6, 0xC6, 0xC6), INK), 'Not fitted': (RGBColor(0xC9, 0xC9, 0xC9), INK),
    'JLC stock': (RGBColor(0xD8, 0xEE, 0xD8), INK), 'JLC stock (pre-bought)': (RGBColor(0xD8, 0xEE, 0xD8), INK),
    'JLC stock (pre-order)': (RGBColor(0xFC, 0xE1, 0xC8), INK),
    'JLC global sourcing': (RGBColor(0xFC, 0xE1, 0xC8), INK), 'DigiKey, hand-solder': (RGBColor(0xEE, 0xDD, 0xF3), INK),
}


# ------------------------------------------------------------------------------------------ helpers
def text(slide, x, y, w, h, s, size=14, bold=False, color=INK, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP):
    """s: a string, or a list of paragraphs; a paragraph is a string or a list of (text, bold, color, size) runs."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    for m in ('margin_left', 'margin_right', 'margin_top', 'margin_bottom'):
        setattr(tf, m, Inches(0.02))
    for i, line in enumerate(s if isinstance(s, list) else [s]):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        for t, b, c, sz in (line if isinstance(line, list) else [(line, bold, color, size)]):
            r = p.add_run()
            r.text = t
            r.font.size = Pt(sz)
            r.font.bold = b
            r.font.color.rgb = c
            r.font.name = 'Arial'
    return tb


def rect(slide, x, y, w, h, fill, shape=MSO_SHAPE.RECTANGLE):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    s.fill.solid()
    s.fill.fore_color.rgb = fill
    s.line.fill.background()
    st = s._element.find(qn('p:style'))   # the template theme adds a shadow through the shape style
    if st is not None:
        s._element.remove(st)
    return s


def chip(slide, x, y, w, label, h=0.27, size=10.5):
    key = label.split(': ', 1)[-1]
    fill, fg = CHIP[key]
    s = rect(slide, x, y, w, h, fill, MSO_SHAPE.ROUNDED_RECTANGLE)
    s.adjustments[0] = 0.5
    tf = s.text_frame
    for m in ('margin_left', 'margin_right', 'margin_top', 'margin_bottom'):
        setattr(tf, m, Inches(0.03))
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = label
    r.font.size = Pt(size)
    r.font.color.rgb = fg
    r.font.name = 'Arial'
    r.font.bold = label in ('Both', '2-RX', '1-RX')


def badge(slide, x, y, d, label, fill=NAVY, size=12):
    c = rect(slide, x, y, d, d, fill, MSO_SHAPE.OVAL)
    tf = c.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = label
    r.font.size = Pt(size)
    r.font.bold = True
    r.font.color.rgb = WHITE


def body_slide(prs, title):
    s = prs.slides.add_slide(prs.slide_layouts[1])  # Body slide Type 1: title, red rule, Duke logo
    s.shapes.title.text = title
    return s


def picture(slide, path, x, y, w=None, h=None):
    kw = {}
    if w:
        kw['width'] = Inches(w)
    if h:
        kw['height'] = Inches(h)
    return slide.shapes.add_picture(str(path), Inches(x), Inches(y), **kw)


def sources(slide, s):
    text(slide, 0.3, 7.05, 12.8, 0.35, [[('Sources: ', True, GREY, 10), (s, False, GREY, 10)]])


def caption(slide, x, y, w, s, size=11.5):
    text(slide, x, y, w, 0.6, s, size, False, GREY)


# ------------------------------------------------------------------------------------------ deck
prs = Presentation(str(TEMPLATE))
ids = prs.slides._sldIdLst
for sld in list(ids)[1:]:          # keep the template's title slide, drop its body and ending samples
    prs.part.drop_rel(sld.rId)
    ids.remove(sld)
boxes = [sh for sh in prs.slides[0].shapes if sh.has_text_frame]


def set_text(shape, s, size=None):
    p = shape.text_frame.paragraphs[0]
    if p.runs:
        p.runs[0].text = s
        for r in p.runs[1:]:
            r._r.getparent().remove(r._r)
        if size:
            p.runs[0].font.size = Pt(size)
    for extra in shape.text_frame.paragraphs[1:]:
        extra._p.getparent().remove(extra._p)


set_text(boxes[0], 'Final parts for the FMCW3 radar boards (Rev A)')
set_text(boxes[1], '2-RX board (LTC2292 ADC) and 1-RX board (AD9237 ADC): parts changed for availability, and why',
         size=22)

# ---------------------------------------------------------------- design targets
tg = yaml.safe_load(open(REPO / 'analysis/targets/default.yaml'))
LABEL = {
    'freq_min_ghz': ('Lowest chirp frequency', lambda v: f'{v:.2f} GHz'),
    'freq_max_ghz': ('Highest chirp frequency', lambda v: f'{v:.2f} GHz'),
    'chirp_bandwidth_hz': ('Chirp bandwidth', lambda v: f'{v / 1e6:.0f} MHz'),
    'sample_rate_hz': ('ADC sample rate', lambda v: f'{v / 1e6:g} MS/s'),
    'tx_power_dbm': ('Transmit power', lambda v: f'{v:g} dBm ({10 ** (v / 10):.0f} mW)'),
    'tx_rx_isolation_db': ('TX-to-RX antenna isolation', lambda v: f'{v:g} dB'),
    'board_quantity': ('Boards to build', lambda v: f'{v} of each board'),
    'max_range_m': ('Maximum detection range', lambda v: f'{v / 1000:g} km'),
    'chirp_duration_s': ('Chirp duration', lambda v: f'{v * 1e3:g} ms'),
    'antenna_gain_dbi': ('Antenna gain', lambda v: f'{v:g} dBi'),
}
rows = []
for grp, head in (('design', 'Required: what the board must do'), ('performance', 'Optional: performance goals')):
    rows.append(('section', head))
    for k, d in tg[grp].items():
        lab, fmt = LABEL[k]
        rows.append((lab, fmt(d['value']), k))
    if grp == 'design':
        bw = tg['design']['chirp_bandwidth_hz']['value']
        rows.append(('Range resolution', f'{3e8 / (2 * bw):.2f} m', 'derived: c / (2 x bandwidth)'))

s = body_slide(prs, 'Design targets')
X, W = [1.2, 6.0, 9.0], [4.8, 3.0, 3.2]
y = 1.3
for i, h in enumerate(['Target', 'Value', 'Parameter name']):
    text(s, X[i], y, W[i], 0.32, h, 12, True, GREY)
y += 0.34
rect(s, 1.2, y, 11.0, 0.02, NAVY)
y += 0.06
for r in rows:
    if r[0] == 'section':
        text(s, 1.2, y + 0.04, 11, 0.34, r[1], 13, True, NAVY)
        y += 0.38
        continue
    lab, val, key = r
    text(s, X[0], y, W[0], 0.4, lab, 15, False, INK, anchor=MSO_ANCHOR.MIDDLE)
    text(s, X[1], y, W[1], 0.4, val, 15, True, INK, anchor=MSO_ANCHOR.MIDDLE)
    text(s, X[2], y, W[2], 0.4, key, 11, False, GREY, anchor=MSO_ANCHOR.MIDDLE)
    y += 0.4
    rect(s, 1.2, y, 11.0, 0.01, RULE)

# ---------------------------------------------------------------- outline
# (title, why, boards, board change, how bought); a list in the last three = one value per board
BOTH = [
    ('FPGA (U30): industrial grade instead of commercial',
     'JLC stocks no commercial-grade XC7A100T; the industrial part has the same package and pins',
     'Both', 'Part number only', 'JLC stock'),
    ('Power amplifier (U14): QPA9501 replaces the TQP5525',
     'The TQP5525 is discontinued; the QPA9501 has the same pinout. 8 bought ahead of the order',
     'Both', 'Part number only', 'JLC stock (pre-bought)'),
    ('TX 3 dB attenuator (U12): Mini-Circuits YAT-3A+',
     'Both PAT1220 3 dB options went out of stock at JLC. 10 bought ahead of the order',
     'Both', 'New footprint', 'JLC stock (pre-bought)'),
    ('40 MHz oscillator (Y2): Epson part, R19 becomes a capacitor',
     'Original did not fit its footprint (JLC had 24); the Epson part fits and needs a 10 nF DC block',
     'Both', 'Circuit change', 'JLC stock'),
    ('Buck inductors (L5-L7): APS0650M330A',
     'JLC had 3 of the 9 needed, and their current rating was below the regulator current limit',
     'Both', 'New footprint', 'JLC stock'),
    ('10 V LDO for the IF op-amp (U21): TPS7A4901',
     'JLC does not carry the LP2985A-10; the adjustable TPS7A4901 needs a feedback divider',
     'Both', 'Circuit change', 'JLC stock'),
    ('SMA connectors (P1, P2, U15): bought from DigiKey',
     'Not in the JLC catalogue; hand-soldered after assembly',
     'Both', 'No board change', 'DigiKey, hand-solder'),
    ('Mixer (U29): keep the ADL5802',
     'ADL5801 declined. 3 bought ahead for the 1-RX; 3 more come through sourcing for the 2-RX',
     'Both', 'No board change', ['1-RX: JLC stock (pre-bought)', '2-RX: JLC global sourcing']),
    ('Placeholder values made orderable',
     'LDOs U22-U25, lead-free VCO U10, 6 dB attenuator U3, LEDs, DC jack, 2x8 header',
     'Both', 'Part number only', 'JLC stock'),
]
SPLIT = [
    ('section', 'Same part on both boards, but each board buys or fits it differently'),
    ('Clock generator (U6): grade differs by board',
     '2-RX: industrial grade (not at JLC). 1-RX: commercial grade, which JLC stocks',
     'Both', 'Part number only', ['2-RX: JLC global sourcing', '1-RX: JLC stock']),
    ('IF op-amp (U45): only 2 quads in stock',
     '2-RX: keep the LT6232 quad (3 bought 2026-11-30). 1-RX: LT6231 dual, since only amps A and B are used',
     'Both', ['2-RX: Part number only', '1-RX: New footprint'], ['2-RX: JLC stock (pre-bought)', '1-RX: JLC stock']),
    ('Mixer input baluns (U26-U28)',
     '2-RX: keep the Johanson part (not at JLC). 1-RX: TDK HHM1907B1 from stock',
     'Both', ['2-RX: No board change', '1-RX: New footprint'], ['2-RX: JLC global sourcing', '1-RX: JLC stock']),
    ('section', '2-RX only'),
    ('ADC (U8): LTC2292 through JLC global sourcing',
     'JLC has none of the LTC229x family; on hand late December or early January',
     '2-RX', 'Part number only', 'JLC global sourcing'),
    ('section', '1-RX only: a second board that can be ordered now from JLC stock'),
    ('Build the 1-RX board',
     'The LTC2292 takes weeks to arrive; a one-receiver board from JLC stock can be ordered by 2026-11-27',
     '1-RX', 'New board variant', 'JLC stock'),
    ('ADC (U8): AD9237 replaces the LTC2292',
     'Single channel, in JLC stock: new footprint, straps, reference caps, bias, PDWN resistor',
     '1-RX', 'Footprint + circuit', 'JLC stock'),
    ('Receive chain 2 not fitted',
     '48 parts left off: the second RF front end, IF filter and ADC input, and unused op-amp parts',
     '1-RX', 'Not fitted', 'Not bought'),
    ('Power-up order for the AD9237',
     'U24 and U23 now start from the ADC supply (3V0), so nothing drives the ADC unpowered',
     '1-RX', 'Circuit change', 'JLC stock'),
]
OTHER = [
    ('section', 'Changed for margin, not availability'),
    ('PA supply bead (FB4): BLM18KG221SN1D',
     'Higher current rating (2.2 A against 1.5 A) for the QPA9501 at full power; same 0603 footprint',
     'Both', 'Part number only', 'JLC stock'),
]
FOLLOW = [  # follow-up, from item, where it is closed
    ('TX output 0.7 to 1.7 dB under 25 dBm', '2', 'rf-01 level plan, then bench'),
    ('U12 land pattern is 2.70 mm where 2.56 mm is free: R11 or C300 moves about 0.2 mm', '3', 'par-12 fit check'),
    ('Y2: check that the Epson pads land on the existing footprint', '4', 'par-12 fit check'),
    ('L5-L7: check that the larger body fits at each position', '5', 'par-12 fit check'),
    ('U21: about 3.6 x 5.7 mm free for 3.1 x 5.8 mm; C85 or C102 may move about 1 mm', '6', 'par-12, rx1-03'),
    ('1-RX mixer: 3 on hand for 3 boards, no spares; JLC stock 0', '8', 'par-14 stock check'),
    ('U3 6 dB attenuator is rated to 3 GHz but carries the 5.8 GHz LO', '9', 'rf-01 level plan'),
    ('Through-hole CON2 and J2: confirm JLC places them', '9', 'JLC order tool'),
    ('2-RX op-amp: 3 bought for 3 boards, no spare', '11', 'par-14 stock check'),
    ('Baluns: no TDK S-parameters; Johanson rated only to 5.875 GHz', '12', 'rf-01'),
    ('2-RX sourcing order: 4 lines to place; parts on hand late December or early January', '13', 'JLC Parts Manager'),
    ('1V0 before 1V8 (FPGA order) holds only by timing: choose F1c or F1b', '17', 'rx1-05 review'),
    ('12 V removal: CLK and VIN drive current into the AD9237 clamps', '17', 'rx1-05 review'),
    ('CLK high level sits at the AD9237 limit: take F3a or accept', '17', 'rx1-05 review'),
    ('FB4 bead in the 5 V branch simulation before it is final', '18', 'sim-01'),
]

COLX = [0.3, 0.85, 7.6, 8.95, 10.95]
COLW = [0.45, 6.6, 1.25, 1.9, 2.25]


def outline_header(s, y, heads=('#', 'Decision', 'Boards', 'Board change', 'How it is bought')):
    for i, h in enumerate(heads):
        text(s, COLX[i], y, COLW[i], 0.28, h, 11.5, True, GREY, PP_ALIGN.CENTER if i != 1 else PP_ALIGN.LEFT)
    y += 0.3
    rect(s, 0.3, y, 12.9, 0.02, NAVY)
    return y + 0.05


def outline_rows(s, items, y, n, rh):
    for it in items:
        if it[0] == 'section':
            text(s, 0.85, y + 0.03, 12, 0.3, it[1], 12.5, True, NAVY)
            y += 0.32
            continue
        title_, why, boards, change, bought = it
        if n % 2 == 0:
            rect(s, 0.3, y, 12.9, rh, LIGHT)
        badge(s, COLX[0] + 0.06, y + (rh - 0.36) / 2, 0.36, str(n))
        text(s, COLX[1], y + 0.02, COLW[1], rh - 0.02, [[(title_, True, INK, 14)], [(why, False, GREY, 11)]])
        for col, val in ((2, boards), (3, change), (4, bought)):
            vals = val if isinstance(val, list) else [val]
            if len(vals) == 1:
                chip(s, COLX[col] + 0.05, y + (rh - 0.27) / 2, COLW[col] - 0.1, vals[0])
            else:
                for k, v in enumerate(vals):
                    chip(s, COLX[col] + 0.05, y + (rh - 0.52) / 2 + k * 0.28, COLW[col] - 0.1, v, h=0.24, size=9.5)
        y += rh
        n += 1
    return y, n


s = body_slide(prs, 'Outline (1 of 3): same change on both boards')
_, n = outline_rows(s, BOTH, outline_header(s, 1.18), 1, 0.6)
s = body_slide(prs, 'Outline (2 of 3): decisions that differ by board')
_, n = outline_rows(s, SPLIT, outline_header(s, 1.18), n, 0.55)
s = body_slide(prs, 'Outline (3 of 3): other changes, and follow-ups')
y, n = outline_rows(s, OTHER, outline_header(s, 1.18), n, 0.6)
y += 0.2
text(s, 0.85, y, 12, 0.3, [[('Follow-ups that come out of these decisions', True, NAVY, 12.5),
                            ('   (each has its own slide at the end of its item\'s section)', False, GREY, 11)]])
y += 0.34
for i, h in enumerate(['Follow-up', 'From item', 'Where it is closed']):
    text(s, [0.85, 8.6, 10.0][i], y, [7.6, 1.3, 3.2][i], 0.26, h, 11, True, GREY)
y += 0.28
rect(s, 0.85, y, 12.35, 0.015, NAVY)
y += 0.04
FRH = min(0.33, (7.1 - y) / len(FOLLOW))
for i, (what, frm, where) in enumerate(FOLLOW):
    if i % 2 == 0:
        rect(s, 0.85, y, 12.35, FRH, LIGHT)
    text(s, 0.9, y, 7.9, FRH, what, 10.5, anchor=MSO_ANCHOR.MIDDLE)
    badge(s, 9.08, y + (FRH - 0.25) / 2, 0.25, frm, fill=GREY, size=8.5)
    text(s, 10.0, y, 3.2, FRH, where, 10.5, False, GREY, anchor=MSO_ANCHOR.MIDDLE)
    y += FRH


# ---------------------------------------------------------------- item pages
def summary_slide(num, title, facts, board_png, board_note, src):
    """Left: the decision in plain words. Right: where the part is on the board."""
    s = body_slide(prs, f'{num}. {title}')
    y = 1.3
    for lab, val in facts:
        text(s, 0.4, y, 1.55, 0.3, lab, 11, True, NAVY)
        tb = text(s, 1.95, y - 0.02, 3.65, 1.0, val, 12.5)
        lines = max(1, sum(len(p) // 34 + 1 for p in (val if isinstance(val, list) else [val])))
        y += 0.22 * lines + 0.24
        rect(s, 0.4, y - 0.12, 5.2, 0.01, RULE)
    picture(s, board_png, 5.75, 1.45, w=7.4)
    caption(s, 5.85, 4.85, 7.2, board_note)
    sources(s, src)
    return s


def figure_slide(num, title, png, note, src, w=12.3, x=0.5, y=1.25, note_y=None):
    s = body_slide(prs, f'{num}. {title}')
    pic = picture(s, png, x, y, w=w)
    if pic.height > Inches(5.2):                # keep the note on the slide
        r = Inches(5.2) / pic.height
        pic.width, pic.height = int(pic.width * r), int(pic.height * r)
        pic.left = int((prs.slide_width - pic.width) / 2)
    ny = note_y or (y + pic.height / 914400 + 0.1)
    if isinstance(note, list):
        text(s, 0.6, ny, 12.1, 7.0 - ny, [[('•  ', True, NAVY, 13), (t, False, INK, 13)] for t in note])
    else:
        caption(s, 0.6, ny, 12.1, note)
    sources(s, src)
    return s


AMBER_FILL = RGBColor(0xFF, 0xF0, 0xC7)


def followup_slide(num, title, fields, src, png=None, fig_w=5.6):
    """An open follow-up, laid out so it can be worked from directly: issue, why, what is known, how it closes."""
    s = body_slide(prs, f'{num}. {title}')
    chip_box = rect(s, 0.4, 1.2, 2.3, 0.32, AMBER_FILL, MSO_SHAPE.ROUNDED_RECTANGLE)
    chip_box.adjustments[0] = 0.5
    tf = chip_box.text_frame
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    r = tf.paragraphs[0].add_run()
    r.text = 'Open follow-up'
    r.font.size, r.font.bold, r.font.color.rgb, r.font.name = Pt(12), True, RGBColor(0x8A, 0x5A, 0x00), 'Arial'
    tf.paragraphs[0].alignment = PP_ALIGN.CENTER
    tw = 12.5 - (fig_w + 0.3 if png else 0)
    y = 1.7
    for lab, val in fields:
        text(s, 0.4, y, 1.8, 0.3, lab, 11.5, True, NAVY)
        text(s, 2.2, y - 0.02, tw - 1.8, 1.2, val, 12.5)
        lines = max(1, sum(len(p) // int((tw - 1.8) * 9.5) + 1 for p in (val if isinstance(val, list) else [val])))
        y += 0.22 * lines + 0.24
        rect(s, 0.4, y - 0.12, tw, 0.01, RULE)
    if png:
        pic = picture(s, png, 13.0 - fig_w, 1.3, w=fig_w)
        if pic.height > Inches(5.6):
            k = Inches(5.6) / pic.height
            pic.width, pic.height = int(pic.width * k), int(pic.height * k)
            pic.left = int(Inches(13.0) - pic.width)
    sources(s, src)
    return s


def figure_pair(num, title, png1, png2, note, src):
    s = body_slide(prs, f'{num}. {title}')
    a = picture(s, png1, 0.4, 1.3, w=6.15)
    picture(s, png2, 6.75, 1.3, w=6.15)
    caption(s, 0.6, 1.4 + a.height / 914400, 12.1, note)
    sources(s, src)
    return s


def table_slide(num, title, head, rows, widths, src, note=None, size=11):
    s = body_slide(prs, f'{num}. {title}')
    xs = [0.35]
    for w in widths[:-1]:
        xs.append(xs[-1] + w)
    y = 1.25
    for i, h in enumerate(head):
        text(s, xs[i], y, widths[i], 0.3, h, 11, True, GREY)
    y += 0.32
    rect(s, 0.35, y, sum(widths), 0.02, NAVY)
    y += 0.05
    rh = min(0.55, (6.6 - y) / len(rows))
    for k, row in enumerate(rows):
        if k % 2 == 0:
            rect(s, 0.35, y, sum(widths), rh, LIGHT)
        for i, v in enumerate(row):
            text(s, xs[i] + 0.04, y, widths[i] - 0.08, rh, v, size, i == 0, INK, anchor=MSO_ANCHOR.MIDDLE)
        y += rh
    if note:
        caption(s, 0.4, y + 0.08, 12.5, note, 11)
    sources(s, src)
    return s


GOOD, WARN, BAD, NEUTRAL = (RGBColor(0xD8, 0xEE, 0xD8), RGBColor(0xFF, 0xF0, 0xC7), RGBColor(0xF6, 0xD0, 0xD0),
                            RGBColor(0xEE, 0xEE, 0xEE))


def paged_table(num, title, head, rows, widths, src, note=None, size=11, fill=None, max_h=5.3, bold_first=True):
    """Native table, split across slides as needed. fill(row, col, value) -> RGBColor or None colours a cell.
    Row heights follow the longest cell (about 9.5 characters per inch at 11 pt)."""
    cpi = 9.5 * 11 / size

    def height(row):
        lines = max(sum(len(p) // max(1, int((w - 0.1) * cpi)) + 1 for p in str(v).split('\n'))
                    for v, w in zip(row, widths))
        return 0.1 + lines * size / 72 * 1.25

    pages, cur, h = [], [], 0
    for r in rows:
        rh = height(r)
        if cur and h + rh > max_h:
            pages.append(cur)
            cur, h = [], 0
        cur.append((r, rh))
        h += rh
    pages.append(cur)
    xs = [0.35]
    for w in widths[:-1]:
        xs.append(xs[-1] + w)
    for pi, page in enumerate(pages):
        t = title if len(pages) == 1 else f'{title} ({pi + 1} of {len(pages)})'
        s = body_slide(prs, f'{num}. {t}')
        y = 1.22
        for i, hd in enumerate(head):
            text(s, xs[i], y, widths[i], 0.45, hd, 10.5, True, GREY, anchor=MSO_ANCHOR.BOTTOM)
        y += 0.48
        rect(s, 0.35, y, sum(widths), 0.02, NAVY)
        y += 0.04
        for k, (row, rh) in enumerate(page):
            if k % 2 == 0:
                rect(s, 0.35, y, sum(widths), rh, LIGHT)
            for i, v in enumerate(row):
                c = fill(row, i, v) if fill else None
                if c is not None:
                    box = rect(s, xs[i] + 0.03, y + 0.03, widths[i] - 0.06, rh - 0.06, c, MSO_SHAPE.ROUNDED_RECTANGLE)
                    box.adjustments[0] = 0.15
                text(s, xs[i] + 0.06, y, widths[i] - 0.12, rh, str(v), size, bold_first and i == 0, INK,
                     anchor=MSO_ANCHOR.MIDDLE)
            y += rh
        if note and pi == len(pages) - 1:
            caption(s, 0.4, y + 0.08, 12.5, note, 11)
        sources(s, src)


def read_rows(path):
    import csv as c_
    return list(c_.DictReader(open(path)))


def word_fill(colmap):
    """Colour a cell by its leading word: colmap = {col index: {word: colour}}."""
    def f(row, i, v):
        m = colmap.get(i)
        if not m:
            return None
        s = str(v).strip().lower()
        for w, c in m.items():
            if s.startswith(w):
                return c
        return None
    return f


def sign_fill(cols, bad_if_positive=True):
    """Colour numeric cells: over the limit (positive) red, inside (negative) green."""
    def f(row, i, v):
        if i not in cols:
            return None
        try:
            x = float(str(v).split()[0])
        except ValueError:
            return None
        return (BAD if x > 0.0005 else GOOD) if bad_if_positive else (GOOD if x > 0 else BAD)
    return f


# 1. FPGA ---------------------------------------------------------------------------
summary_slide(1, 'FPGA (U30): industrial grade instead of commercial', [
    ('Change', 'XC7A100T-1FTG256C  →  XC7A100T-1FTG256I (LCSC C1521781)'),
    ('Why', 'JLC does not stock the commercial (C) grade. DigiKey had 16 with a 52-week lead time.'),
    ('Board impact', 'None. Same die, package and all 256 pins; only the part number changes.'),
    ('Side benefit', 'Wider temperature range: -40 to 100 °C junction, against 0 to 85 °C.'),
    ('Stock and cost', '59 at JLC for 3 boards; $123.59 each.'),
    ('Boards', '2-RX and 1-RX, placed by JLC.'),
    ('Status', 'Decided 2026-11-24 (par-03). par-04 writes the part number into both schematics.'),
], FIG / 'board_U30.png', 'Same position on the 1-RX board. The close-up shows the 256-ball footprint, which is unchanged.',
    'par-03 parts report (reports/01_parts.pdf, choice 1); AMD DS180 p.15 Table 12; JLC and DigiKey checked 2026-11-21')
figure_slide(1, 'FPGA: schematic', FIG / 'sch_U30.png',
             'No wiring changes. The grade is only in the value field of the symbol; par-04 writes the new part number.',
             'kicad/fpga.kicad_sch (read headless)')
figure_slide(1, 'FPGA: options', FIG / 'fpga_options.png', [
    'Only the 100T industrial grade is both in JLC stock and the same device the board and firmware use today.',
    'The 35T is cheaper and in stock, and all 256 pins match, but it has a third of the logic and block RAM and needs '
    'a separate 35T firmware build; whether the firmware fits was not checked.',
    'Also in JLC stock but not chosen: XC7A100T-2FTG256I, a faster speed grade at a higher price.',
], 'par-03 parts report (reports/01_parts.pdf, choice 1, pin check 256 of 256); AMD DS180 p.3 Table 4, p.15 Table 12; '
   'JLC and DigiKey 2026-11-21')

# 2. PA -----------------------------------------------------------------------------
summary_slide(2, 'Power amplifier (U14): QPA9501 replaces TQP5525', [
    ('Change', 'TQP5525  →  QPA9501TR13 (Qorvo, LCSC C2911573)'),
    ('Why', 'The TQP5525 is discontinued (Qorvo product page, 2026-11-21).'),
    ('Board impact', 'None. Same footprint, pinout and 1.8 V enable; pin 1 is unused on the QPA9501.'),
    ('Performance', '4.9 to 5.9 GHz; 32 dB gain and 33 dBm P1dB typical at 5.8 GHz.'),
    ('Stock and cost', 'JLC had 20. 8 bought into the JLC parts library on 2026-11-24 (6 needed, 2 spare).'),
    ('Watch', 'TX about 0.7 dB under 25 dBm. Current at full power is not in the datasheet, so FB4 is upgraded (item 18).'),
    ('Status', 'Decided (par-07, par-03). par-04 writes the part number.'),
], FIG / 'board_U14.png', 'Same position on the 1-RX board. The PA sits beside the TX SMA connector.',
    'par-07 PA report (reports/02_pa.pdf); Qorvo QPA9501 datasheet Rev J p.1, 2, 4; docs/par-03-choices.md')
figure_slide(2, 'Power amplifier: schematic', FIG / 'sch_U14.png',
             'The schematic still shows the TQP5525 and the PAT1220 attenuator (U12); par-04 and par-12 write the new parts. '
             'FB4 (top left) is the supply bead of item 18.',
             'kicad/tx.kicad_sch (read headless)')
figure_slide(2, 'Power amplifier: power budget', FIG / 'pa_budget.png', [
    'The PA has to bring about -7 dBm at its input up to about 25.5 dBm, so the board needs about 32.7 dB of gain.',
    'Every candidate gives about 32 dB typical, so all of them land about 0.7 dB under the 25 dBm target.',
    'Supply: 5 V through FB4; enable from the FPGA (pin T2), high at 1.8 V or more.',
], 'par-07 PA report (reports/02_pa.pdf, requirements); HMC431LP4 datasheet p.1; QPA9501 datasheet p.2; '
   'the 0.5 dB output loss is an assumption')
figure_slide(2, 'Power amplifier: options', FIG / 'pa_matrix.png', [
    'QPA9501: the only active part that covers the whole band and drops into the existing footprint.',
    'Fallback: the remaining TQP5525 stock at JLC (100, a finite supply of a discontinued part).',
    'The Skyworks parts stop at 5.85 GHz and need schematic changes; the AWL9924 is a 3.3 V part with a different footprint.',
], 'par-07 PA report (reports/02_pa.pdf, comparison); the five datasheets listed there; JLC and DigiKey 2026-11-21')
figure_slide(2, 'Power amplifier: gain across the band', REPO / 'analysis/02_pa/build/qpa9501_s21.png', [
    'The datasheet gives gain at 4.9, 5.2 and 5.8 GHz only; this curve is from Qorvo\'s S-parameter file.',
    'The file is a 2015 measurement with the bias not stated: read it as the shape across the band, not a guarantee.',
], 'par-07 PA report (reports/02_pa.pdf); qorvo-qpa9501-sparams; Qorvo QPA9501 datasheet p.2', w=9.0, x=2.15)
followup_slide(2, 'Power amplifier: follow-up, TX power', [
    ('Issue', 'TX output is about 0.7 dB under 25 dBm at typical PA gain (32 dB), and about 1.7 dB under with the '
              'measured QPA9501 gain (about 31 dB across 5.60-5.90 GHz).'),
    ('Why it matters', '25 dBm at the SMA is a set design target. The shortfall is in the original design, not new '
                       'with the QPA9501.'),
    ('What is known', 'The PA input sees about -7.2 dBm: VCO +2 dBm, splitter 6.1 dB, U12 3 dB, C300 0.1 dB. The board '
                      'needs about 32.7 dB of gain. The PA current at 25.5 dBm is not in its datasheet.'),
    ('Ways to close it', 'A smaller pad at U12 (it sits before the PA): the YAT-A family comes in 0 to 10 dB in 1 dB '
                         'steps in the same 2 x 2 mm package (YAT-3A+ datasheet p.1); stock not checked. Or accept '
                         'about 24 dBm.'),
    ('Where it closes', 'rf-01 (RF level plan) checks the pads in the TX path and the drive level; then the bring-up '
                        'measurement (lay-03).'),
    ('Decision needed', 'Keep U12 at 3 dB, or choose a smaller value before the order.'),
], 'docs/board-changes.md (open findings); par-07 PA report (reports/02_pa.pdf); YAT-3A+ datasheet p.1')

def figure_bullets(num, title, png, bullets, src, fig_w=5.4):
    """Figure on the left, bullets on the right."""
    s = body_slide(prs, f'{num}. {title}')
    pic = picture(s, png, 0.4, 1.3, w=fig_w)
    if pic.height > Inches(5.6):
        r = Inches(5.6) / pic.height
        pic.width, pic.height = int(pic.width * r), int(pic.height * r)
    x = 0.4 + pic.width / 914400 + 0.3
    text(s, x, 1.4, 13.0 - x, 5.5, [[('•  ', True, NAVY, 14), (t, False, INK, 14)] for t in bullets])
    sources(s, src)
    return s


# 3. TX attenuator -------------------------------------------------------------------
summary_slide(3, 'TX 3 dB attenuator (U12): Mini-Circuits YAT-3A+', [
    ('Change', 'PAT1220 3 dB  →  YAT-3A+ (Mini-Circuits, LCSC C5205332)'),
    ('Why', 'The PAT1220-C-3DB-T5 went out of JLC stock on 2026-11-24; the 0603 PAT0816 went to pre-order.'),
    ('Board impact', 'New 2 x 2 mm land pattern: 2.70 mm long where 2.56 mm is free, so R11 or C300 moves about 0.2 mm.'),
    ('Side benefit', 'Rated DC to 18 GHz and 2 W; the PAT1220 is rated only to 3 GHz.'),
    ('Performance', '2.92 dB typical at 5.8 GHz (2.5 to 3.5 dB spec); VSWR 1.20 typical.'),
    ('Stock and cost', '10 bought into the JLC parts library on 2026-11-24 (6 needed, 4 spare); $3.40 each.'),
    ('Status', 'Decided 2026-11-24 (par-03). par-12 and rx1-03 add the footprint.'),
], FIG / 'board_U12.png', 'Amber: R11 and C300, the two parts the new land pattern sits between. Same position on '
                          'the 1-RX board.',
    'docs/par-03-choices.md (atten); Mini-Circuits YAT-3A+ datasheet p.2, p.4; MC1630 case drawing; '
    'PAT attenuator datasheet p.1')
figure_slide(3, 'TX attenuator: schematic', FIG / 'sch_U12.png',
             'U12 sits between the resistive splitter (R9, R11, R12) and the PA input (C300). Pin 2 is RF in, pin 5 RF out, '
             'and the other pins and the centre pad go to ground on the YAT-3A+.',
             'kicad/tx.kicad_sch (read headless); Mini-Circuits YAT-3A+ datasheet p.2')
figure_slide(3, 'TX attenuator: options', FIG / 'atten_matrix.png', [
    'Both PAT1220 options were lost to stock on the day of the choice; the YAT-3A+ was in stock and was bought ahead.',
    'The YAT-3A+ is the only option rated at 5.8 GHz with a loss spec there; the original PAT1220 is rated to 3 GHz.',
    'Backups on record, not taken: the PAT0816 (0603) and a T pad of three Basic 0402 resistors.',
], 'docs/par-03-choices.md (atten); analysis/01_parts (choice atten); PAT attenuator datasheet p.1; '
   'YAT-3A+ datasheet p.2, p.4; JLC 2026-11-21 and 2026-11-24')
followup_slide(3, 'TX attenuator: follow-up, land pattern fit', [
    ('Issue', 'The YAT-3A+ pads are 2.70 mm long along the signal path; about 2.56 mm is free between the R11 and '
              'C300 courtyards.'),
    ('What is known', 'Pads from the MC1630 drawing: two rows of three 0.80 x 0.30 mm pads at 0.65 mm pitch, rows '
                      '1.90 mm apart, centre pad 0.65 x 1.25 mm. RF in faces R11, RF out faces C300.'),
    ('Ways to close it', 'Move R11 or C300 about 0.2 mm outward. Ground vias in and around the centre pad, as the '
                         'datasheet layout shows.'),
    ('Where it closes', 'par-12 adds the footprint and reports the clearance to R11 and C300 (2-RX); rx1-03 for the '
                        '1-RX. Placing the parts is a layout task.'),
    ('Decision needed', 'Which neighbour moves: R11 or C300.'),
], 'docs/par-03-choices.md (atten); par-12 directive step 2 and 5; MC1630 case drawing; YAT-3A+ datasheet p.3',
    png=FIG / 'fu_U12.png', fig_w=5.4)

# 4. 40 MHz oscillator ----------------------------------------------------------------
summary_slide(4, '40 MHz oscillator (Y2): Epson TG2520SMN', [
    ('Change', 'ECS-TXO-32CSMV-400  →  Epson X1G0054210307 (TG2520SMN, LCSC C3007519)'),
    ('Why', 'The ECS part is 3.2 x 2.5 mm but its footprint is 2.5 x 2.0 mm, so it cannot be placed. JLC had 24.'),
    ('Board impact', 'Footprint kept. R19 changes from a 0 ohm link to a 10 nF capacitor, which the Epson output needs.'),
    ('Performance', '40 MHz clipped sine; +/-0.5 ppm from -40 to 85 °C; 2.66 to 3.465 V supply (3.3 V here).'),
    ('Stock', 'JLC 4775 (2026-11-25).'),
    ('Status', 'Decided 2026-11-23 (par-03). par-12 checks the Epson pads against the footprint and applies it.'),
], FIG / 'board_Y2.png', 'Y2 and R19 sit next to U6, the clock generator they feed. Same position on the 1-RX board.',
    'docs/par-03-choices.md (y2); Epson TG2520SMN datasheet p.1; ECS-TXO-32CSMV datasheet p.1')
figure_slide(4, '40 MHz oscillator: schematic', FIG / 'sch_Y2.png',
             'The upstream note on the sheet already says a DC-removing capacitor may be needed for a clipped-sine part. '
             'R19 is that spot.',
             'kicad/clock.kicad_sch (read headless)')
figure_slide(4, '40 MHz oscillator: why R19 changes', FIG / 'y2_path.png', [
    'A clipped-sine TCXO has a DC offset on its output; Epson asks for an external DC-cut capacitor of at least 0.01 uF.',
    'R19 already sits in series between Y2 and U6, so a 10 nF 0402 capacitor replaces the 0 ohm link on the same pads.',
    'No simulation covers the clock path yet; it is planned with the other spur and signal-chain simulations.',
], 'Epson TG2520SMN datasheet p.1 (DC-cut capacitor note); docs/par-03-choices.md (y2)', w=11.5, x=0.9)
figure_slide(4, '40 MHz oscillator: options', FIG / 'y2_matrix.png', [
    'The ECS part on the schematic would need a new, larger footprint; the Epson part keeps the existing one.',
    'Fallback on record: the ECS part on a new 3.2 x 2.5 mm footprint, a board change.',
], 'analysis/01_parts (choice y2); Epson TG2520SMN datasheet p.1; JLC 2026-11-21 and par-14 snapshot 2026-11-25')
followup_slide(4, '40 MHz oscillator: follow-up, pad check', [
    ('Issue', 'The footprint was drawn for an ECS 2520 part. The Epson part has the same 2.5 x 2.0 mm body, but its '
              'pads have not been checked against the existing ones.'),
    ('What is known', 'Epson recommends 0.8 x 1.0 mm pads (datasheet p.14). The pins on the board: 1 and 2 GND, '
                      '3 OUT, 4 VDD.'),
    ('Where it closes', 'par-12 step 5 compares the Epson land pattern and terminal positions with the existing pads '
                        'and reports whether every terminal lands fully on its pad.'),
    ('If it fails', 'A new footprint at the same place; a layout task.'),
    ('Also open', 'No simulation covers the clock path yet (spur and signal-chain simulations, planned).'),
], 'par-12 directive step 5; Epson TG2520SMN datasheet p.1, p.14', png=FIG / 'board_Y2.png', fig_w=5.6)

# 5. Buck inductors ---------------------------------------------------------------------
summary_slide(5, 'Buck inductors (L5-L7): APS0650M330A', [
    ('Change', 'SRR6040A-330M  →  Coilank APS0650M330A (33 uH, LCSC C47327223), on all three bucks'),
    ('Why', 'JLC had 3 of the 9 needed, and its rating (about 1.0 A) is below the peak current the rails draw.'),
    ('Board impact', 'New footprint: 7.7 x 6.6 mm body. par-12 checks the fit at each position.'),
    ('Analysis', 'par-11 load check passes on every rail of both boards: worst-case peak 1.28 A against a 3.53 A '
                 'saturation current (36 %).'),
    ('Residual risk', 'In a short circuit the regulator limit (up to 5.1 A) can exceed the saturation current.'),
    ('Stock', 'JLC 16114 (2026-11-25).'),
    ('Status', 'Decided 2026-11-23 (par-03). par-12 and rx1-03 apply it.'),
], FIG / 'board_L5.png', 'L5 (1V0), L6 (3V8) and L7 (5V6) sit beside their regulators U17-U19. Same positions on '
                         'the 1-RX board.',
    'docs/par-03-choices.md (inductor); par-11 rail loads report (reports/12_rail_loads.pdf); '
    'TI LMR51420 datasheet p.5, p.18; Coilank APS datasheet p.6')
figure_slide(5, 'Buck inductors: schematic', FIG / 'sch_L5.png',
             'Only the inductor part changes; the regulators, feedback dividers and capacitors stay as they are.',
             'kicad/power.kicad_sch (read headless)')
figure_slide(5, 'Buck inductors: load check (par-11)', FIG / 'inductor_peaks.png', [
    'Peak current is the worst-case DC load plus half the ripple, per rail, from the par-11 load budget.',
    'The new part keeps every rail under the 60 % mark; the original part (about 1.0 A) would saturate on 3V8 and 5V6.',
], 'par-11 rail loads report (reports/12_rail_loads.pdf, summary table); Coilank APS datasheet p.6')
figure_slide(5, 'Buck inductors: options', FIG / 'inductor_options.png', [
    'TI asks for a saturation current above the regulator current limit (3.5 A typical); only the two APS parts reach it.',
    'The APS1040 has the most margin but an 11 x 10 mm body; the APS0650 is close to the original size.',
    'Not costed: a lower-value inductor with a higher rating (it changes the regulator design).',
], 'analysis/01_parts (choice inductor); TI LMR51420 datasheet p.5, p.18; JLC 2026-11-21 and par-14 snapshot 2026-11-25')
followup_slide(5, 'Buck inductors: follow-up, fit check', [
    ('Issue', 'The APS0650 body is up to 6.6 x 7.7 mm; the fit at L5, L6 and L7 has not been checked on the board.'),
    ('What is known', 'Land pattern from the APS series sheet: F 8.4, G 3.5, H 3.6 mm. Pads along Y with pad 1 at -Y, '
                      'as the current footprint, so the update keeps the orientation.'),
    ('Where it closes', 'par-12 step 4 adds the footprint; step 5 places it at each position and reports the clearance '
                        'to the board edge, every neighbouring courtyard and the copper.'),
    ('Also open', 'In a short circuit the regulator limit (up to 5.1 A) can exceed the 3.53 A saturation current.'),
], 'par-12 directive step 4 and 5; Coilank APS datasheet p.1, p.6; TI LMR51420 datasheet p.5',
    png=FIG / 'fu_L5.png', fig_w=6.6)

# 6. 10 V LDO -------------------------------------------------------------------------------
summary_slide(6, '10 V LDO for the IF op-amp (U21): TPS7A4901', [
    ('Change', 'LP2985A-10DBVR  →  TI TPS7A4901DGNR (LCSC C16430)'),
    ('Why', 'JLC does not carry the LP2985A-10; DigiKey quoted a 26-week lead time.'),
    ('Board impact', 'Circuit change: an adjustable 8-pin part, so two resistors set 10 V and a 10 nF capacitor is added.'),
    ('Noise', '21 uVrms against 30 uVrms for the LP2985, so no new noise simulation.'),
    ('Fit', 'Tight: about 3.6 x 5.7 mm free for 3.1 x 5.8 mm; C85 or C102 may move about 1 mm.'),
    ('Stock and cost', 'JLC 11192 at the choice; about $1.67 each.'),
    ('Status', 'Decided 2026-11-24 (par-03). par-12 checks the fit first.'),
], FIG / 'board_U21.png', 'Amber: C85 and C102, the capacitors that may move. Same position on the 1-RX board.',
    'docs/par-03-choices.md (ldo); TI TPS7A49 datasheet p.5-6, p.14, p.19, p.34; TI LP2985 datasheet p.4')
figure_slide(6, '10 V LDO: schematic', FIG / 'sch_U21.png',
             'Today: a fixed 10 V part with a bypass capacitor (C95). With the TPS7A4901, C95 becomes the noise-reduction '
             'capacitor, EN ties to 12 V and a feedback divider sets 10 V.',
             'kicad/power.kicad_sch (read headless); TI TPS7A49 datasheet p.4')
figure_bullets(6, '10 V LDO: new circuit and fit', FIG / 'ldo_fit.png', [
    'Pins: 1 OUT, 2 FB, 3 NC, 4 GND, 5 EN, 6 NR/SS, 7 DNC, 8 IN, and a thermal pad to ground.',
    'Divider from OUT to FB to GND sets 10 V from the 1.185 V reference, for example 165 k and 22.1 k (10.03 V).',
    'A 10 nF feed-forward capacitor from OUT to FB; C95 (10 nF) moves to NR/SS.',
    'TI wants these parts on the same side as the regulator, close, with no vias.',
    'Fallback if it does not fit: the 2-RX keeps the LP2985A-10 through sourcing; the 1-RX takes the TPS7A2401 '
    '(same 5-pin footprint) with a divider and a noise check.',
], 'par-12 directive step 2 and 5; TI TPS7A49 datasheet p.4-6, p.14-15, p.19; docs/par-03-choices.md (ldo)')
figure_slide(6, '10 V LDO: options', FIG / 'ldo_matrix.png', [
    'The TPS7A4901 is the only JLC-stocked option whose noise is on the datasheet and no worse than the original.',
    'The TPS7A2401 keeps the 5-pin footprint but its noise was not compared; it is the fallback.',
], 'analysis/01_parts (choice ldo); docs/par-03-choices.md (ldo); TI TPS7A49 datasheet p.6; JLC 2026-11-21')
followup_slide(6, '10 V LDO: follow-up, fit at U21', [
    ('Issue', 'About 3.6 x 5.7 mm is free for a part about 3.1 x 5.8 mm, plus three 0402s (divider and CFF) that TI '
              'wants on the same side, close, with no vias.'),
    ('What is known', 'Neighbours today: C85, C88, C89, C95, C98, C102, U7 and U24. C85 or C102 may move about 1 mm.'),
    ('Where it closes', 'par-12 step 5 places the HVSSOP-8 at U21 in both orientations and reports the clearance to '
                        'each neighbour and the room for the three 0402s. If more than passives must move, par-12 stops.'),
    ('Fallback', '2-RX keeps the LP2985A-10 through the sourcing order. 1-RX takes the TPS7A2401 (same 5-pin footprint) '
                 'with a divider, a CFF and a noise check.'),
    ('Decision needed', 'Only if par-12 stops: the fallback above.'),
], 'par-12 directive step 5; docs/par-03-choices.md (ldo); TI TPS7A49 datasheet p.19', png=FIG / 'fu_U21.png',
    fig_w=5.4)

# 7. SMA connectors ------------------------------------------------------------------------
summary_slide(7, 'SMA connectors (P1, P2, U15): bought from DigiKey', [
    ('Change', 'No part change: TE/Linx CONSMA003.062, as on the schematic'),
    ('Why', 'Not in the JLC catalogue. Edge-launch jacks straddle the board edge, so they are usually hand-soldered.'),
    ('Board impact', 'None.'),
    ('Assembly', 'Left out of the JLC order files and hand-soldered after assembly.'),
    ('Quantity', '15 for both boards (2-RX: 3 per board; 1-RX: P1 and U15), plus spares. DigiKey 5353, $4.35 each.'),
    ('Status', 'Decided 2026-11-24 (par-03). The 1-RX six must arrive with the 1-RX boards.'),
], FIG / 'board_SMA.png', 'P1 and P2 are the two receive inputs, U15 the TX output. On the 1-RX, P2 is not fitted.',
    'docs/par-03-choices.md (sma); par-14 snapshot 2026-11-25')
figure_pair(7, 'SMA connectors: schematic', FIG / 'sch_P1.png', FIG / 'sch_U15.png',
            'P2 is the same circuit in the second instance of the rx sheet (receive chain 2).',
            'kicad/rx.kicad_sch and kicad/tx.kicad_sch (read headless)')
figure_slide(7, 'SMA connectors: options', FIG / 'sma_matrix.png', [
    'The JLC-stocked Bat Wireless part turned out to be a vertical through-hole jack, not an edge launch, rated to 6 GHz.',
    'Amphenol 132134 and Cinch 142-0701-201 are JLC-stocked edge launches, not checked against the footprint: '
    'the route to try if hand-soldering becomes a problem.',
], 'docs/par-03-choices.md (sma); analysis/01_parts (choice sma); Bat Wireless BWSMA-KE-P001 datasheet p.4-6')

# 8. Mixer -----------------------------------------------------------------------------------
summary_slide(8, 'Mixer (U29): keep the ADL5802', [
    ('Change', 'No part change: ADL5802ACPZ-R7 on both boards'),
    ('Why a decision', 'JLC stock went to 0. The single-channel ADL5801 was considered for the 1-RX and declined.'),
    ('Board impact', 'None.'),
    ('Buying', '1-RX: 3 bought into the JLC parts library on 2026-11-22. 2-RX: 3 on the JLC sourcing order '
               '(DigiKey 1470, $24.93).'),
    ('Why not ADL5801', 'About 2.2 dB more noise figure at 5.5 GHz, lower gain, and every signal pin moves.'),
    ('Status', 'Decided 2026-11-24.'),
], FIG / 'board_U29.png', 'Same position on the 1-RX board, where only one of its two channels is used.',
    'docs/par-03-choices.md (mixer); ADL5801 datasheet p.4; ADL5802 datasheet p.4, p.6')
figure_slide(8, 'Mixer: schematic', FIG / 'sch_U29.png',
             'RF1 and RF2 come from the baluns (item 12); OP1 and OP2 go to the IF op-amp (item 11).',
             'kicad/mixer.kicad_sch (read headless)')
figure_slide(8, 'Mixer: options', FIG / 'mixer_matrix.png', [
    'Keeping the ADL5802 means no board change and no new IF simulations on either board.',
    'The ADL5801 would move LO from pins 9/10 to 3/4, RF from 22/23 to 15/16 and IF from 3/4 to 20/21.',
], 'docs/par-03-choices.md (mixer); ADL5801 datasheet p.4; ADL5802 datasheet p.4, p.6')
followup_slide(8, 'Mixer: follow-up, no 1-RX spares', [
    ('Issue', '3 are on hand for 3 1-RX boards: no spare for assembly loss or rework. JLC stock is 0.'),
    ('Why it matters', 'The 1-RX takes JLC stock only (no consignment), so a lost part cannot be replaced from DigiKey '
                       'through the JLC order.'),
    ('What is known', 'par-14 counts the need as 5 (3 plus 2 spares) and reports the line short by the 2 spares.'),
    ('Ways to close it', 'Accept no spares; or buy 2 more into the JLC parts library if JLC restocks before the order.'),
    ('Where it closes', 'par-14 stock check before the order (rx1-04).'),
    ('Decision needed', 'Accept no spares, or wait and watch for a restock.'),
], 'par-14 snapshot 2026-11-25 (parts/out/availability); docs/par-03-choices.md (mixer)')

# 9. Placeholder values made orderable ---------------------------------------------------------
figure_slide(9, 'Placeholder values made orderable', FIG / 'board_place.png', [
    'These parts had a generic value or a code that cannot be ordered. Each now has an exact part number.',
    'Nothing on the board changes. par-04 writes the part numbers into both schematics.',
], 'docs/par-03-choices.md; parts/final_parts.csv', w=10.0, x=1.65)
table_slide(9, 'Placeholder values: each part', ['Refs', 'Role', 'On the schematic', 'Ordered part (LCSC)',
                                                  'JLC stock', 'Note'], [
    ('U17-U19', 'Buck regulators', 'LMR51420', 'LMR51420YFDDCR (C7296200)', '8823', '1.1 MHz, fixed frequency'),
    ('U22-U24', 'Adjustable LDOs', 'LD3920', 'LD39200DPUR (C880590)', '2020', 'Value was not an orderable code'),
    ('U25', '3.3 V LDO', 'LD3920_33', 'LD39200PU33R (C222192)', '2257', 'As above'),
    ('U10', 'VCO', 'HMC431LP4', 'HMC431LP4E (C661863)', '25', 'Lead-free for JLC reflow; 10 needed for both boards'),
    ('U3', 'LO 6 dB attenuator', 'PAT1220-6dB', 'PAT1220-C-6DB-T5 (C32951947)', '363', 'Rated to 3 GHz: see follow-up'),
    ('D1-D3, D5-D7', 'Status LEDs', 'LED', 'KT-0603R (C2286)', '8.66 M', 'Red 0603; resistors unchanged'),
    ('CON2', 'DC power jack', 'BARREL_JACK', 'PJ-102AH (C3096093)', '1430', '5 A, 24 V; pins match; through-hole'),
    ('J2', '2 x 8 header', 'Connector_02x08', '2.54-2*8PPin (C68234)', '15892', 'Pads are 2.54 mm; through-hole'),
    ('J1', 'USB-C', 'USB_C_Receptacle', 'USB4105-GF-A (C3020560)', '3736', 'Base code; suffixes are shell stakes'),
], [1.45, 1.8, 1.9, 2.9, 1.1, 3.45], 'docs/par-03-choices.md; parts/final_parts.csv; par-14 snapshot 2026-11-25',
    note='CON2 fallback on record: PJ-102A (2.5 A). The DC-005-A200 was dropped because its two datasheet copies '
         'disagree on the rating (3 A against 0.5 A).', size=10.5)
figure_slide(9, 'Placeholder values: buck regulator variant', FIG / 'lmr_matrix.png', [
    'The schematic said only "LMR51420"; the variant sets switching frequency and light-load mode.',
    'Fixed frequency keeps light-load burst tones out of the IF band; the 1.1 MHz tone sits above the 1 MHz decimated '
    'band but inside the 1.26 MHz analog IF response (sim-01 measures its level).',
], 'analysis/01_parts (choice lmr); TI LMR51420 datasheet p.3, p.26; docs/par-03-choices.md (lmr)')
followup_slide(9, 'Placeholder values: follow-up, U3 frequency rating', [
    ('Issue', 'U3, the 6 dB attenuator on the LO path, is a PAT1220. Its datasheet rates the PAT1220 from DC to 3 GHz; '
              'on this board it carries the 5.6-5.9 GHz LO.'),
    ('Why it matters', 'Above its rating the loss and match are not specified, so the LO level at the mixer is '
                       'uncertain. The same issue applied to U12, which item 3 replaced with a part rated to 18 GHz.'),
    ('What is known', 'U3 was a drop-in part-number fix with no availability problem, so it was not compared. '
                      'The YAT-A family has a 6 dB part in a 2 x 2 mm package (YAT-3A+ datasheet p.1): a footprint change.'),
    ('Where it closes', 'rf-01 (RF level plan) checks the LO level; the bring-up measurement (lay-03).'),
    ('Decision needed', 'Keep U3, or look at a part rated at 5.8 GHz.'),
], 'PAT attenuator datasheet p.1; YAT-3A+ datasheet p.1; docs/par-03-choices.md (atten)')
followup_slide(9, 'Placeholder values: follow-up, through-hole parts', [
    ('Issue', 'CON2 (DC jack) and J2 (2 x 8 header) are through-hole. Whether JLC places them is not confirmed.'),
    ('What is known', 'The plan: JLC places everything except the SMA connectors, and CON2 and J2 too if JLC\'s '
                      'through-hole service is taken. Otherwise they are hand-soldered.'),
    ('Where it closes', 'In the JLC order tool, while preparing the order files (par-05 for the 2-RX, rx1-04 for the '
                        '1-RX).'),
    ('Decision needed', 'Use JLC\'s through-hole service, or hand-solder CON2 and J2.'),
], 'docs/par-03-choices.md (assembly: route, CON2, J2)')

# 10. Clock generator ---------------------------------------------------------------------------
summary_slide(10, 'Clock generator (U6): grade differs by board', [
    ('Change', 'PL133-37 (no grade)  →  2-RX: PL133-37TI-R (industrial). 1-RX: PL133-37TC-R (commercial, C626278)'),
    ('Why', 'JLC stocks only the commercial grade. The 2-RX keeps industrial grade like its other parts; the 1-RX '
            'uses JLC stock only.'),
    ('Board impact', 'None: both are SOT23-6 on the same footprint.'),
    ('Temperature', 'Commercial 0 to 70 °C; industrial -40 to 85 °C.'),
    ('Buying', '2-RX: on the JLC sourcing order with the LTC2292. 1-RX: JLC stock, 99 at $1.03.'),
    ('Status', 'Decided 2026-11-23 (par-03).'),
], FIG / 'board_U6.png', 'U6 sits beside Y2 (item 4), which feeds it. Same position on the 1-RX board.',
    'docs/par-03-choices.md (tgrade); analysis/01_parts (choice tgrade); PL133-37 datasheet p.5')
figure_slide(10, 'Clock generator: schematic', FIG / 'sch_U6.png',
             'U6 takes the 40 MHz from Y2 through R19 and drives the ADC clock (CLK2, R15) and the other clock outputs.',
             'kicad/clock.kicad_sch (read headless)')
figure_slide(10, 'Clock generator: options', FIG / 'tgrade_matrix.png', [
    'Same part and package in both grades; only the tested temperature range and the buying route differ.',
], 'analysis/01_parts (choice tgrade); PL133-37 datasheet p.5; JLC 2026-11-21')

# 11. IF op-amp --------------------------------------------------------------------------------
summary_slide(11, 'IF op-amp (U45): only 2 quads in stock', [
    ('Change', '2-RX: LT6232IGN  →  LT6232CGN#PBF (C673022), the same quad. 1-RX: LT6231CS8#TRPBF dual (C4369556).'),
    ('Why', 'JLC lists only the C grade of the LT6232. 3 were bought into the JLC parts library on 2026-11-30. The '
            '1-RX uses only amps A and B.'),
    ('Board impact', '2-RX: none. 1-RX: new SO-8 footprint in the same outline; amp B, V+ and V- are rerouted.'),
    ('Temperature', 'C grade: guaranteed 0 to 70 °C, works -40 to 85 °C; same die as the I grade.'),
    ('Analysis', 'rx1-02 simulated the 1-RX IF chain with the LT6231 model: identical in band.'),
    ('Status', 'Decided 2026-11-23 (par-03) and 2026-11-25 (rx1-02).'),
], FIG / 'board_U45.png', 'Same position on the 1-RX board, where a dual SO-8 replaces the quad SSOP-16.',
    'docs/par-03-choices.md (opamp); LT6232 datasheet p.2, p.9, p.22; rx1-02 report (reports/11_board_1rx.pdf)')
figure_slide(11, 'IF op-amp: schematic', FIG / 'sch_U45.png',
             'Amps A and B serve receive chain 1, C and D receive chain 2. The 1-RX keeps A and B only.',
             'kicad/opamp_amp.kicad_sch (read headless)')
figure_slide(11, 'IF op-amp: 1-RX IF response (rx1-02)', REPO / 'analysis/11_board_1rx/build/if_response.png', [
    'LTspice with the vendor LT6231 model, the AD9237 input load and the 1 k bias divider: identical to today in band, '
    '0.056 dB apart at 20 MHz.',
], 'rx1-02 report (reports/11_board_1rx.pdf, input simulation); LT6231 LTspice model', w=9.0, x=2.15)
figure_slide(11, 'IF op-amp: options', FIG / 'opamp_matrix.png', [
    'Keeping the LT6232 on the 2-RX needs no board change; the stock was short, so 3 were bought ahead (2026-11-30).',
    'The 1-RX does not need amps C and D, so one dual from stock is enough.',
], 'analysis/01_parts (choice opamp); docs/par-03-choices.md (opamp); LT6232 datasheet p.2-4, p.9; JLC 2026-11-22')
followup_slide(11, 'IF op-amp: follow-up, no 2-RX spare', [
    ('Issue', '3 LT6232CGN were bought on 2026-11-30 for 3 2-RX boards: no spare for assembly loss or rework.'),
    ('What is known', 'JLC showed 2, pre-order only, on 2026-11-24. On 2026-11-30 the JLC quote came back with a lead '
                      'under one week, and 3 were bought into the JLC parts library. The earlier plan (all three on '
                      'the sourcing order) is closed.'),
    ('Fallback', 'A replacement through the JLC sourcing order: LT6232CGN#PBF (DigiKey 611, $12.63) or the IGN (63).'),
    ('Where it closes', 'par-14 stock check before the 2-RX order.'),
    ('Decision needed', 'Accept no spare, or buy one more.'),
], 'docs/par-03-choices.md (opamp, LT6232CGN 2026-11-30); parts/inventory.csv')

# 12. Mixer input baluns ---------------------------------------------------------------------
summary_slide(12, 'Mixer input baluns (U26-U28)', [
    ('Change', '2-RX: Johanson 5400BL15B0050001E, as on the schematic. 1-RX: TDK HHM1907B1 (C531388) at U26, U27.'),
    ('Why', 'The Johanson part is not in the JLC database, and no JLC-stocked 50:50 balun fits its 0805 5-pad footprint.'),
    ('Board impact', '2-RX: none. 1-RX: new 0402 4-pad footprint; the balanced pair is rerouted. U28 is not fitted.'),
    ('Buying', '2-RX: 9 on the JLC sourcing order (DigiKey 6860, $1.09). 1-RX: JLC stock 7754, $0.10.'),
    ('Status', 'Decided 2026-11-24 (par-03, rx1-02).'),
], FIG / 'board_U26.png', 'U26 feeds the LO, U27 and U28 the two RF inputs of the mixer.',
    'docs/par-03-choices.md (balun); TDK HHM1907B1 datasheet p.2-3; Johanson datasheet p.1')
figure_slide(12, 'Mixer input baluns: schematic', FIG / 'sch_U26.png',
             'The TDK part needs no DC feed: the ADL5802 inputs are internally matched and AC-coupled.',
             'kicad/mixer.kicad_sch (read headless); docs/par-03-choices.md (balun)')
figure_slide(12, 'Mixer input baluns: options', FIG / 'balun_matrix.png', [
    'The TDK part covers the whole band but its amplitude balance is looser (2.5 dB against 2 dB).',
    'The Johanson part is rated only to 5875 MHz, under the 5.90 GHz top of the chirp.',
], 'Johanson 5400BL15B0050001E datasheet p.1; TDK HHM1907B1 datasheet p.2-3; JLC 2026-11-21')
followup_slide(12, 'Baluns: follow-up, simulation coverage', [
    ('Issue', 'No simulation covers either balun across the band.'),
    ('1-RX (TDK)', 'No S-parameter file is on file, so its effect on the mixer inputs is not simulated. Amplitude '
                   'balance up to 2.5 dB.'),
    ('2-RX (Johanson)', 'Rated 4900-5875 MHz; the chirp runs to 5.90 GHz, 25 MHz past the rating. Its S-parameter file '
                        '(5400bl15b050.s3p) is on file.'),
    ('Where it closes', 'rf-01 (RF level plan) with the Johanson file; the TDK file has to be obtained first. Then the '
                        'bring-up measurement (lay-03).'),
    ('Decision needed', 'Whether the top 25 MHz matters, or the chirp stops at 5.875 GHz.'),
], 'Johanson datasheet p.1; TDK HHM1907B1 datasheet p.3; docs/par-03-choices.md (balun)')

RX1B = REPO / 'analysis/11_board_1rx/build'
PUB = REPO / 'analysis/15_rx1_powerup/build'

# 13. 2-RX ADC -----------------------------------------------------------------------------------
summary_slide(13, 'ADC (U8): LTC2292 through JLC global sourcing', [
    ('Change', 'LTC2292 (no grade)  →  LTC2292IUP#PBF (industrial)'),
    ('Why', 'JLC has none of the LTC2290-LTC2299 family in either grade, so the 2-RX buys it through JLC global '
            'sourcing.'),
    ('Board impact', 'None.'),
    ('Grade', 'Industrial (-40 to 85 °C) to match the other RF parts; $7.91 more per part than commercial.'),
    ('Stock and cost', 'DigiKey 334, $51.64, 13 weeks. JLC confirms the price in its Parts Manager.'),
    ('Timing', 'On hand late December or early January: the reason for the 1-RX board (item 14).'),
    ('Status', 'Decided 2026-11-24 (par-03). 2-RX only.'),
], FIG / 'board_U8.png', 'The 1-RX places the AD9237 here instead (item 15).',
    'docs/par-03-choices.md (adc); analysis/01_parts (choice adc); par-09 sourcing report (reports/03_sourcing.pdf)')
figure_slide(13, 'ADC: schematic', FIG / 'sch_U8.png',
             'No change on the 2-RX: only the grade goes into the value field (par-04).',
             'kicad/adc.kicad_sch (read headless)')
figure_slide(13, 'ADC: options', FIG / 'adc_matrix.png', [
    'Only the LTC2292 and the pin-compatible 14-bit LTC2298 avoid a redesign; neither is at JLC.',
    'The JLC-stocked ADCs need a new interface, new firmware and, for the ADS4229, a 1.8 V bank.',
], 'analysis/01_parts (choice adc); par-09 sourcing report (reports/03_sourcing.pdf); JLC and DigiKey 2026-11-21')
table_slide(13, 'ADC: the 2-RX JLC sourcing order', ['Refs', 'Part', 'Qty (3 boards)', 'DigiKey reference', 'Item'], [
    ('U8', 'LTC2292IUP#PBF', '3', '334 in stock, $51.64', '13 (this item)'),
    ('U6', 'PL133-37TI-R', '3', '2245 in stock', '10, clock generator'),
    ('U26-U28', '5400BL15B0050001E', '9', '6860 in stock, $1.09', '12, baluns'),
    ('U29', 'ADL5802ACPZ-R7', '3', '1470 in stock, $24.93', '8, mixer'),
], [1.4, 3.2, 1.7, 3.0, 3.3], 'docs/par-03-choices.md; par-09 sourcing report (reports/03_sourcing.pdf); JLC global '
                             'sourcing how-to page', note='JLC picks the supplier and shows the unit price only in '
   'Parts Manager. Lead time 9 to 20 business days after a 1 to 3 day review. Quantities are without spares. The '
   'LT6232 (U45) left this order: 3 were bought on 2026-11-30.', size=12)
followup_slide(13, 'ADC: follow-up, place the sourcing order', [
    ('Issue', 'The 2-RX cannot be assembled until the four sourced lines arrive.'),
    ('What is known', 'Lead time 9 to 20 business days after review; on hand late December or early January. JLC '
                      'picks the supplier, so the price is known only in Parts Manager. A customs fee for the '
                      'baluns is not stated on the JLC page.'),
    ('Where it closes', 'JLC Parts Manager, then par-05 (2-RX order files).'),
    ('Decision needed', 'When to place the order.'),
], 'docs/par-03-choices.md; par-09 sourcing report (reports/03_sourcing.pdf)')

# 14. The 1-RX board ------------------------------------------------------------------------------
s = body_slide(prs, '14. Build the 1-RX board')
text(s, 0.6, 1.4, 12.1, 4.5, [[('•  ', True, NAVY, 16), (t, False, INK, 16)] for t in [
    'Why: the 2-RX ADC is not at JLC and arrives late December or early January. A one-receiver board built only '
    'from JLC stock can be ordered by 2026-11-27.',
    'What changes: the AD9237 ADC (item 15), receive chain 2 left off (item 16), JLC-stocked substitutes (items 10-12) '
    'and the power-up order (item 17). Everything else is the same as the 2-RX.',
    'Record: 97 rows in parts/rx1_changes.csv. rx1-03 applies them to kicad-1rx/; rx1-04 builds the JLC order.',
    'Quantity: 3 boards. Decided 2026-11-22.',
]])
sources(s, 'docs/goals/parts.md (amended 2026-11-22); parts/rx1_changes.csv')
paged_table(14, '1-RX board: the changes by group',
            ['Change group', 'Rows', 'Status at rx1-02', 'Covered by'],
            [(r['Change group'], r['Rows in parts/rx1_changes.csv'], r['Status'], r['Covering check'])
             for r in read_rows(RX1B / 'change_summary.csv')],
            [4.6, 1.0, 2.6, 4.4], 'rx1-02 report (reports/11_board_1rx.pdf, change summary); parts/rx1_changes.csv',
            note='"Option" rows applied only once the named rx1- choice was made; every choice is now made (items 1-17).',
            size=12, fill=word_fill({2: {'decided': GOOD, 'proposed': WARN, 'option': NEUTRAL}}))
figure_slide(14, '1-RX board: what it gives up', RX1B / 'rail_snr.png', [
    'One receive chain instead of two.',
    'SNR 67.0 dBFS against 71.4 for the LTC2292 (4.4 dB lower); dynamic range 3.3 dB lower over 20 MHz, 1.8 dB lower '
    'after decimation by 20.',
    'The 3V0 load drops from 78.5 to 47.2 mA of the LP5907\'s 250 mA.',
], 'rx1-02 report (reports/11_board_1rx.pdf, 3V0 rail, SNR and dynamic range); AD9237 and LTC2292 datasheets', w=10.5,
    x=1.4)
_final1 = {x['refs'].replace(';', ', '): x['chosen_mpn'] for x in read_rows(REPO / 'parts/final_parts.csv')
           if x['board'] == '1rx'}
_item = {'U30': '1', 'U26, U27': '12', 'U45': '11', 'U21': '6', 'P1, U15': '7', 'L5, L6, L7': '5', 'U3': '9',
         'U12': '3', 'CON2': '9', 'J2': '9', 'U29': '8'}


def _final_for(refs):
    key = refs.replace(' ', '').replace(',', ', ')
    for k, v in _final1.items():
        if k.replace(' ', '') == refs.replace(' ', ''):
            return v
    return _final1.get(key, '')


_rows = []
for r in read_rows(RX1B / 'stock_lines.csv'):
    refs = r['Refs']
    item = _item.get(refs, '9' if refs.startswith('D1') else '')
    chosen = _final_for(refs) or _final_for(refs.replace('D7', 'D7'))
    _rows.append((refs, r['Line'], r['Stock / need'], chosen or 'see item', item))
paged_table(14, '1-RX board: every line from JLC stock', ['Refs', 'At rx1-02', 'JLC stock / need then',
                                                          'Final part', 'Item'],
            _rows, [2.0, 1.4, 2.6, 5.2, 1.0],
            'rx1-02 report (reports/11_board_1rx.pdf, stock-only lines); parts/final_parts.csv; par-14 snapshot 2026-11-25',
            note='At rx1-02 (2026-11-22) 68 of 87 lines passed at 3 times the need; these were the rest. par-14 '
                 '(2026-11-25): 86 ok, 1 thin (PA, covered by parts bought), 1 short (mixer spares, item 8).',
            size=11.5, fill=word_fill({1: {'fail': BAD, 'thin': WARN}}))
figure_slide(14, '1-RX board: data path', RX1B / 'data_path.png', [
    'Decimated streaming needs 4 to 8 MB/s and works with no hardware change; raw 40 MS/s would need a faster USB '
    'bridge than the FT2232H.',
], 'rx1-02 report (reports/11_board_1rx.pdf, data path); FT2232H datasheet; AMD DS180 p.3', w=10.5, x=1.4)

# 15. AD9237 ------------------------------------------------------------------------------------
summary_slide(15, 'ADC (U8, 1-RX): AD9237 replaces the LTC2292', [
    ('Change', 'LTC2292 (2 channels, QFN-64)  →  AD9237BCPZ-40 (1 channel, LFCSP-32, LCSC C514275)'),
    ('Why', 'A single-channel 12-bit ADC that JLC stocks: 200 for 3 boards.'),
    ('Board impact', 'New footprint and pin map; straps, reference and supply capacitors, a 1.5 V bias divider and a '
                     'PDWN resistor.'),
    ('Analysis', 'rx1-02 input simulation: same IF response in band; settling 0.53 LSB at 1 MHz.'),
    ('Cost', 'SNR 4.4 dB lower than the LTC2292 (item 14).'),
    ('Status', 'Chosen 2026-11-22; details decided 2026-11-25 (rx1-02). rx1-03 applies them.'),
], FIG / 'board_U8.png', 'The AD9237 goes where the LTC2292 is; its 5 x 5 mm package is smaller.',
    'rx1-02 report (reports/11_board_1rx.pdf); AD9237 datasheet; parts/rx1_changes.csv')
figure_slide(15, 'AD9237: schematic', FIG / 'sch_U8.png',
             'Drawn today with the LTC2292 (the 2-RX part); rx1-03 redraws U8 as the AD9237 in kicad-1rx/. The pin map '
             'on the next slides is what it will connect.', 'kicad/adc.kicad_sch (read headless)')
paged_table(15, 'AD9237: pin map', ['LTC2292 net (its pins)', 'AD9237 pin', 'Strap or action', 'Datasheet'],
            [(r['U8 net (LTC2292 pins)'], r['AD9237 pin'], r['Strap or action'], r['Source'].replace('adi-ad9237-datasheet ', 'AD9237 '))
             for r in read_rows(RX1B / 'pin_map.csv')],
            [2.9, 2.2, 5.0, 2.5], 'rx1-02 report (reports/11_board_1rx.pdf, pin map); AD9237 datasheet p.8, p.20-21',
            note='RX1 (P1) ends on AINA. SENSE to ground keeps the 2 V p-p span; MODE sets twos complement with the '
                 'duty-cycle stabiliser on (R91 and R92 now 5.1k and 12k).', size=10.5, max_h=5.2)
figure_slide(15, 'AD9237: input swing and common mode', RX1B / 'swing_cm.png', [
    'Full scale 1.04 to 2.05 V on a 0.35 to 2.90 V op-amp swing; the input clips 9.6 dB over the span, so the '
    'over-range flag trips first.',
], 'rx1-02 report (reports/11_board_1rx.pdf, peak swing); LT6232 datasheet p.4', w=10.5, x=1.4)
figure_slide(15, 'AD9237: settling within half a 40 MHz period', RX1B / 'settling.png', [
    '0.53 LSB at 1 MHz (0.43 today) and 0.11 LSB at 200 kHz; almost all of it a 46 ps delay.',
], 'rx1-02 report (reports/11_board_1rx.pdf, settling)', w=10.5, x=1.4)
table_slide(15, 'AD9237: the detail decisions (rx1-02, 2026-11-25)', ['Decision', 'Chosen', 'Why', 'Key'], [
    ('SENSE strap (R93)', '0 ohm to ground', '1.0 V reference, 2 V p-p span, as today', '-'),
    ('MODE strap (R91, R92)', 'C: 5.1k / 12k', '0.668 AVDD: twos complement, DCS on; both parts on the BOM', 'rx1-mode'),
    ('Bias for the op-amp inputs (R990, R991)', '1k / 1k from 3V0', '1.5 V on /ADC_VCMB: the AD9237 has no VCM pin',
     'rx1-02'),
    ('Reference capacitors (C217, C218, C220, C992)', '100n, 100n, 10u, 100n', 'AD9237 Figure 39', 'rx1-02'),
    ('Supply decoupling (C993-C995)', '10 uF 0805', 'Fits on the bottom side behind the pins', 'rx1-02'),
    ('PDWN from the FPGA (R992)', 'B: 10k in series', 'FPGA pull-ups stay within the AVDD + 0.3 V limit', 'rx1-pdwn'),
    ('/ADC_VCMA leftovers (C63, C216, C219)', 'C: removed with the net', 'No source or load left', 'rx1-vcma'),
    ('Rail order (U24, U23 enables)', 'A: from 3V0', 'Item 17', 'rx1-seq'),
], [3.6, 2.4, 5.0, 1.6], 'parts/choices.json (rx1- keys); parts/rx1_changes.csv; rx1-02 report (reports/11_board_1rx.pdf)',
    size=11)

# 16. Receive chain 2 not fitted -------------------------------------------------------------------
import csv as _csv  # noqa: E402
from collections import OrderedDict  # noqa: E402
groups = OrderedDict()
for x in _csv.DictReader(open(REPO / 'parts/final_parts.csv')):
    if x['board'] == '1rx' and x['change'] == 'design' and x['chosen_mpn'].startswith('(not fitted)'):
        g = x['role'].replace('not fitted: ', '')
        groups.setdefault(g, []).extend(x['refs'].split(';'))
figure_slide(16, 'Receive chain 2 not fitted (1-RX)', FIG / 'board_rx2.png', [
    '48 parts are left off: 43 for receive chain 2, 4 for the unused op-amp halves and R21 (the AD9237 has no MUX pin).',
    'The shared parts stay: the dual mixer, the LO split and R51, R52 (the mixer\'s IF1 pull-ups).',
], 'parts/final_parts.csv; rx1-02 report (reports/11_board_1rx.pdf, RX2 not fitted)', w=10.0, x=1.65)
table_slide(16, 'Receive chain 2: what is left off', ['Where', 'Refs', 'Count'],
            [(g, ', '.join(r), str(len(r))) for g, r in groups.items()],
            [4.6, 7.0, 1.0], 'parts/final_parts.csv', size=10.5)

# 17. Power-up order -------------------------------------------------------------------------------
summary_slide(17, 'Power-up order for the AD9237 (1-RX)', [
    ('Change', 'U24 (3V3A) and U23 (1V8) enables move from 3V8 to 3V0, the ADC supply; a 10k (R993, R996) at the '
               '3V0 end of each.'),
    ('Why', 'AD9237 inputs must stay within AVDD + 0.3 V. With every enable on 3V8, only timing kept them in order.'),
    ('Board impact', 'Two net changes and two 0402s on the BOM; routes 29.8 and 42.3 mm with 1 via each.'),
    ('Analysis', 'rx1-05: power-up passes 16 of 16 cases; 3V3A, 1V8 and 3V3D start after 3V0 every time.'),
    ('Still open', 'Three choices: the FPGA order, pulling 12 V, and the CLK level. Each has a follow-up.'),
    ('Status', 'Rail order decided 2026-11-25 (rx1-seq A); rx1-05 awaits review.'),
], FIG / 'board_seq.png', 'U39 makes 3V0. U24 and U23 start from it through R993 and R996, placed near U39.',
    'rx1-05 report (reports/15_rx1_powerup_ppt.pdf); analysis/11_board_1rx route_space and place_space; '
    'LD39200 datasheet p.7')
figure_slide(17, 'Power-up order: schematic', FIG / 'sch_seq.png',
             'Each LD39200 EN pin (6) moves from 3V8 to 3V0 through a 10k. U22 (between them) is unchanged.',
             'kicad/power.kicad_sch (read headless); LD39200 datasheet p.7')
_ofill = lambda row, i, v: (word_fill({2: {'design': GOOD, 'timing': WARN}, 3: {'design': GOOD, 'timing': WARN},  # noqa: E731
                                        5: {'yes': GOOD, 'no': BAD}})(row, i, v))
for when, f in (('power-up', 'order_on.csv'), ('power-off', 'order_off.csv')):
    paged_table(17, f'Power-up order: order map at {when}', ['Ordering', 'Set by (1-RX)', 'Today', '1-RX',
                                                             'Margin (ms), worst to best', 'All 8 corners', 'Fix'],
                [(r['Ordering'], r['Set by'], r['Today'], r['1-RX'], r['Margin ms, worst to best'], r['All 8 corners'],
                  r['Fix']) for r in read_rows(PUB / f)],
                [2.2, 2.4, 0.95, 0.95, 1.35, 1.0, 3.75],
                'rx1-05 report (reports/15_rx1_powerup_ppt.pdf, order map); AMD DS181 p.8',
                note='Design: an enable or power-good chain forces the order. Timing: it holds only because one regulator '
                     'is faster. A negative margin means the order is the wrong way round in that corner.',
                size=10.5, fill=_ofill, max_h=5.35)
figure_slide(17, 'Power-up order: rails and pins at power-up', PUB / 'powerup.png',
             'Fast and slow corners; CLK and PDWN stay 13 mV inside the limit; VCCO - VCCAUX peaks at 1.50 V against 2.625 V.',
             'rx1-05 report (reports/15_rx1_powerup_ppt.pdf)', w=10.5, x=1.4)
paged_table(17, 'Power-up order: pin voltage, every case',
            ['Case: U17, U18 soft start, LDO start, IF', 'Up: CLK', 'Up: PDWN', 'Up: VIN', 'Off: CLK V (mA)',
             'Off: PDWN V (mA)', 'Off: VIN V (mA)'],
            [(r['Case (soft start, LDO, IF)'], r['Up: CLK'], r['Up: PDWN'], r['Up: VIN'], r['Off: CLK V (mA)'],
              r['Off: PDWN V (mA)'], r['Off: VIN V (mA)']) for r in read_rows(PUB / 'pins.csv')],
            [4.0, 1.1, 1.1, 1.1, 1.75, 1.75, 1.75], 'rx1-05 report (reports/15_rx1_powerup_ppt.pdf, pins table)',
            note='Volts over AVDD + 0.3 V at the worst instant: negative is inside the limit (green), positive is over '
                 '(red), clamp current in brackets. Power-up passes in all 16 cases; pulling 12 V fails in all 16.',
            size=10.5, fill=sign_fill({1, 2, 3, 4, 5, 6}), bold_first=False, max_h=4.6)
figure_slide(17, 'Power-up order: pulling 12 V', PUB / 'removal.png',
             'Worst case: CLK 0.58 V over the limit with 27.4 mA into its clamp; VIN 11.8 mA; PDWN 0.09 mA.',
             'rx1-05 report (reports/15_rx1_powerup_ppt.pdf)', w=10.5, x=1.4)
paged_table(17, 'Power-up order: CLK in steady state',
            ['Condition', '3V3D (V)', '3V0 (V)', 'Limit (V)', 'CLK peak (V)', 'CLK over (V)', 'Clamp peak mA (mean uA)',
             'Duty', 'Rise (ns)'],
            [(r['Condition'], r['3V3D V'], r['3V0 V'], r['Limit V'], r['CLK peak V'], r['CLK over V'],
              r['Clamp peak mA (mean uA)'], r['Duty'], r['Rise ns']) for r in read_rows(PUB / 'steady.csv')],
            [3.6, 0.95, 0.95, 0.95, 1.1, 1.1, 1.75, 0.9, 0.9], 'rx1-05 report (reports/15_rx1_powerup_ppt.pdf, CLK '
                                                               'steady state); LD39200 p.7, LP5907 p.5 (tolerances)',
            note='The limit is AVDD + 0.3 V. The +/-2 % rows are the datasheet tolerances; +/-5 % is an assumption. '
                 'The F3a rows are the proposed divider (R15 68 ohm, 680 ohm to ground).',
            size=10.5, fill=sign_fill({5}), bold_first=False)
paged_table(17, 'Power-up order: fixes, cost and room', ['Fix', 'Kind', 'What', 'Result', 'Room on today\'s board'], [
    ('F1a', 'rejected', 'U23 enable straight from 1V0', '1.008 V is below the 1.2 V enable threshold', 'not needed'),
    ('F1b', 'timing', '4.7 uF from the U23 enable to ground', '1V0 before 1V8 by at least +5.74 ms (simulated)',
     'fits 2.6 mm from U23'),
    ('F1c', 'design', 'Supervisor on 1V0 holds the U23 enable low', '1V0 before 1V8 by at least +0.14 ms, guaranteed',
     'fits 7.7 mm from U23'),
    ('F1d', 'rejected', 'Enable divider on U18 from 12 V', 'Depends on the 12 V ramp, which is not on file', 'not needed'),
    ('F1e', 'rejected', 'Power-good chain from U17', 'The LMR51420 has no power-good pin', 'not needed'),
    ('F2a', 'timing', 'Second 10 uF on 3V0 (hold-up)', 'Does not make the power-off orders right', 'fits 4.8 mm from U39'),
    ('F2b', 'timing', 'Bleeder resistor on 3V3D', 'Does not make the power-off orders right', 'fits 3.3 mm from U25'),
    ('F2c', 'none', 'Any circuit to force the power-off order', 'None exists for a sudden 12 V removal', '-'),
    ('F3a', 'design', 'R15 68 ohm and 680 ohm from CLK to ground', 'CLK 2.98 to 3.07 V; rise 0.85 ns; duty 50.1 %',
     'fits 1.0 mm from R15'),
    ('F4a', 'design', 'R97, R99 200 or 499 ohm', 'VIN clamp 4.1 or 1.8 mA, still 0.38 V over; gain -0.6 or -2.8 dB',
     'value change only'),
    ('F4b', 'design', 'Schottky from each VIN to 3V0', 'No VIN current into the AD9237; VIN 0.12 V over (TI model)',
     'fits 0.2 and 2.6 mm from R97, R99'),
], [0.7, 1.2, 3.7, 4.3, 2.7], 'rx1-05 report (reports/15_rx1_powerup_ppt.pdf, fixes); analysis/15_rx1_powerup/fixes.csv',
    size=10.5,
    fill=word_fill({1: {'design': GOOD, 'timing': WARN, 'rejected': BAD, 'none': NEUTRAL}}))
followup_slide(17, 'Power-up order: follow-up, FPGA order', [
    ('Issue', '1V0 (U17) and 3V8 (U18) both start from 12 V, so 1V0 before 1V8 holds only by timing: simulated '
              '-2.94 to +0.55 ms, so 1V0 is last in some corners.'),
    ('Why it matters', 'AMD DS181 recommends VCCINT (1V0) before VCCAUX (1V8) and VCCO (3V3D).'),
    ('F1c', 'A supervisor on 1V0 holds the U23 enable low until 1V0 is above 0.9 V: guaranteed, at least +0.14 ms '
            'in every corner. One SOT-23-5 part, to be chosen; room found 7.7 mm from U23.'),
    ('F1b', 'A 4.7 uF capacitor on the U23 enable delays 1V8: +5.74 ms simulated, still timing. One part.'),
    ('Where it closes', 'rx1-05 review; the chosen fix becomes a row in parts/rx1_changes.csv for rx1-03.'),
    ('Decision needed', 'F1c or F1b.'),
], 'rx1-05 report (reports/15_rx1_powerup_ppt.pdf); AMD DS181 p.8')
followup_slide(17, 'Power-up order: follow-up, pulling 12 V', [
    ('Issue', 'When 12 V is pulled, 3V0 falls before the clock and input drivers: CLK goes 0.58 V over the limit with '
              '4.8 to 27.4 mA into its clamp (depending on the U39 model); VIN 11.8 mA.'),
    ('Why it matters', 'The AD9237 datasheet gives no clamp current it tolerates (the LTC2292 takes over 100 mA).'),
    ('What is known', 'No tried fix passes every case. F4b (Schottky from each VIN to 3V0) takes the VIN current but not '
                      'CLK; F4a (larger R97, R99) costs IF gain and settling.'),
    ('Where it closes', 'rx1-05 review; bring-up measures it (lay-03).'),
    ('Decision needed', 'Accept the clamp current, or choose a fix to simulate.'),
], 'rx1-05 report (reports/15_rx1_powerup_ppt.pdf); AD9237 datasheet p.7, p.10')
followup_slide(17, 'Power-up order: follow-up, CLK level', [
    ('Issue', 'U6 drives CLK from 3V3D: its 3.3 V high equals AVDD + 0.3 V and is 0.126 V over at the supply '
              'tolerances.'),
    ('F3a', 'R15 68 ohm (was 33) and a new 680 ohm 0402 from the CLK node to ground: 2.98 to 3.07 V, rise 0.85 ns, '
            'duty 50.1 % at 40 MHz. Room found 1.0 mm from R15.'),
    ('Not proposed', 'R15 at 100 ohm alone does not lower the pin voltage.'),
    ('Where it closes', 'rx1-05 review; then rx1-03.'),
    ('Decision needed', 'Take F3a, or accept the level.'),
], 'rx1-05 report (reports/15_rx1_powerup_ppt.pdf, CLK steady state)')

# 18. FB4 -------------------------------------------------------------------------------------------
summary_slide(18, 'PA supply bead (FB4): BLM18KG221SN1D', [
    ('Change', 'BLM18PG181SN1D  →  BLM18KG221SN1D (Murata, LCSC C88980)'),
    ('Why', 'The QPA9501 current at full power is not in its datasheet (650 mA max at 22 dBm). The new bead has more '
            'margin and less drop.'),
    ('Board impact', 'None: same 0603 footprint.'),
    ('Rating', '2.2 A / 1.5 A at 85 / 125 °C and 0.05 ohm, against 1.5 A / 1.0 A and 0.09 ohm.'),
    ('Stock', 'JLC 45326 (2026-11-25).'),
    ('Status', 'Decided 2026-11-24 (par-03); final after sim-01. Fallback: the original part.'),
], FIG / 'board_FB4.png', 'FB4 sits between the 5 V rail and the PA (U14). Same position on the 1-RX board.',
    'docs/par-03-choices.md (fb4); Murata BLM18 datasheet table; QPA9501 datasheet')
figure_slide(18, 'PA supply bead: schematic', FIG / 'sch_FB4.png',
             'FB4 feeds VCC1-VCC3 of U14 with its decoupling (C301-C304).', 'kicad/tx.kicad_sch (read headless)')
figure_slide(18, 'PA supply bead: options', FIG / 'fb4_matrix.png', [
    'The new bead has a different impedance curve, so the 5 V branch has to be simulated with its model before it is final.',
], 'analysis/01_parts (choice fb4); Murata BLM18 datasheet table; par-14 snapshot 2026-11-25')
followup_slide(18, 'PA supply bead: follow-up, sim-01', [
    ('Issue', 'The BLM18KG221SN1D has a different impedance curve from the original; it could resonate with the PA '
              'decoupling.'),
    ('What is known', 'Its Murata model was fetched by par-08 and is on file.'),
    ('Where it closes', 'sim-01, the 5 V branch with the new bead\'s model.'),
    ('If it fails', 'Go back to the BLM18PG181SN1D (C82850).'),
    ('Decision needed', 'Only if sim-01 shows a new resonance.'),
], 'docs/par-03-choices.md (fb4); docs/board-changes.md (FB4 row)')

prs.save(OUT / 'parts_final_ppt_revA.pptx')
print('wrote', OUT / 'parts_final_ppt_revA.pptx', len(prs.slides._sldIdLst), 'slides')
