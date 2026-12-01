"""Mockup: parts_availability_ppt_revA on the CPSL@Duke template, in the par-13 Rev A style.
Writes reports/temp/parts_availability_ppt_revA.pptx.

Run from the repo root, after avail_figs.py (and the par-13 revA_figs.py for the board maps):
    ./run --native uv run python -I docs/references/par-14-revA/build_avail_revA.py
The slide helpers are taken from build_revA.py so both decks look the same.
"""
import json
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

HERE = Path(__file__).resolve().parents[1] / 'par-13-revA'   # the par-13 Rev A mockup holds the shared helpers
src = (HERE / 'build_revA.py').read_text()
ns = {'__file__': str(HERE / 'build_revA.py')}
exec(src[:src.index('# ------------------------------------------------------------------------------------------ deck')], ns)
REPO, OUT, TEMPLATE = ns['REPO'], ns['OUT'], ns['TEMPLATE']
FIG, MAP = OUT / 'avail_build', OUT / 'revA_build'
for k in ('NAVY', 'RED', 'INK', 'GREY', 'LIGHT', 'RULE', 'WHITE', 'CHIP', 'text', 'rect', 'chip', 'badge', 'picture',
          'sources', 'caption'):
    globals()[k] = ns[k]

prs = Presentation(str(TEMPLATE))
ids = prs.slides._sldIdLst
for sld in list(ids)[1:]:
    prs.part.drop_rel(sld.rId)
    ids.remove(sld)
ns['prs'] = prs
# table and follow-up helpers from build_revA.py, bound to this deck
for name in ('def set_text', 'def summary_slide', 'def figure_slide', 'AMBER_FILL =', 'def followup_slide',
             'def table_slide', 'GOOD, WARN, BAD, NEUTRAL', 'def paged_table', 'def word_fill', 'def figure_bullets'):
    i = src.index(name)
    j = min(k for k in (src.find('\ndef ', i + 5), src.find('\n# ', i + 5), src.find('\nsummary_slide(', i + 5),
                        src.find('\nfigure_slide(', i + 5), src.find('\nGOOD', i + 5), src.find('\nAMBER', i + 5),
                        src.find('\nset_text(', i + 5), src.find('\nfollowup_slide(', i + 5),
                        src.find('\ns = ', i + 5), src.find('\npaged_table(', i + 5), src.find('\ntable_slide(', i + 5))
            if k > 0)
    exec(src[i:j], ns)
for k in ('set_text', 'summary_slide', 'figure_slide', 'followup_slide', 'table_slide', 'paged_table', 'word_fill',
          'figure_bullets', 'GOOD', 'WARN', 'BAD', 'NEUTRAL'):
    globals()[k] = ns[k]


def body_slide(_prs, title):
    s = prs.slides.add_slide(prs.slide_layouts[1])
    s.shapes.title.text = title
    return s


ns['body_slide'] = body_slide

ST = {'Cannot build 3': (RGBColor(0xC6, 0x28, 0x28), WHITE), 'No spare': (RGBColor(0xEF, 0x6C, 0x00), WHITE),
      'Low margin': (RGBColor(0xF9, 0xA8, 0x25), RGBColor(0x22, 0x22, 0x22)),
      'No stock data': (RGBColor(0x7E, 0x57, 0xC2), WHITE), 'In stock': (RGBColor(0x2E, 0x7D, 0x32), WHITE)}
CHIP.update(ST)
CELL = {'cannot': RGBColor(0xF6, 0xD0, 0xD0), 'no spare': RGBColor(0xFC, 0xE1, 0xC8), 'low': RGBColor(0xFF, 0xF0, 0xC7),
        'no stock': RGBColor(0xE6, 0xDD, 0xF5), 'in stock': RGBColor(0xD8, 0xEE, 0xD8)}

d = json.load(open(FIG / 'data.json'))
rows, summ = d['rows'], d['summary']
SNAP, DB, PREV = Path(d['snapshot']).name, summ['jlc_database_date'], d['previous_date']
BOARD = {'2rx': '2-RX', '1rx': '1-RX'}
SRC_SNAP = f'parts/availability_report.py snapshot {SNAP} (lines.csv, summary.json); JLC database {DB}; DigiKey live {SNAP}'


def fmt(n):
    return '—' if n is None else f'{n:,}'


def row(board, refs):
    return next(r for r in rows if r['board'] == board and r['refs'] == refs)


# ---------------------------------------------------------------- title
boxes = [sh for sh in prs.slides[0].shapes if sh.has_text_frame]
set_text(boxes[0], f'Parts availability for the FMCW3 radar boards (Rev A)')
set_text(boxes[1], f'Snapshot {SNAP}: stock against what 3 boards of each type need, both boards', size=22)

# ---------------------------------------------------------------- at a glance
s = body_slide(prs, f'At a glance: snapshot {SNAP}')
facts = [('Snapshot', SNAP), ('JLC stock', f'database of {DB} (daily; can lag the JLC site)'),
         ('DigiKey stock', f'live on {SNAP}'), ('Boards', '3 of each type'),
         ('Spares', '2 per line, except JLC Basic parts'),
         ('Lines checked', f"{sum(r['board'] == '2rx' for r in rows)} on the 2-RX, {sum(r['board'] == '1rx' for r in rows)} on the 1-RX")]
y = 1.3
for lab, val in facts:
    text(s, 0.4, y, 1.6, 0.3, lab, 11, True, NAVY)
    text(s, 2.0, y - 0.02, 3.6, 0.5, val, 12.5)
    y += 0.5
    rect(s, 0.4, y - 0.12, 5.2, 0.01, RULE)
picture(s, FIG / 'how_bought.png', 0.3, y + 0.05, w=5.4)
for bi, b in enumerate(('2rx', '1rx')):
    x = 6.1 + bi * 3.55
    text(s, x, 1.25, 3.3, 0.35, f'{BOARD[b]} board', 15, True, NAVY, PP_ALIGN.CENTER)
    yy = 1.7
    for st, (fill, fg) in ST.items():
        n = sum(r['board'] == b and r['state'] == st for r in rows)
        box = rect(s, x, yy, 3.3, 0.88, fill if n else RGBColor(0xEE, 0xEE, 0xEE), MSO_SHAPE.ROUNDED_RECTANGLE)
        box.adjustments[0] = 0.15
        text(s, x + 0.15, yy, 1.0, 0.88, str(n), 28, True, fg if n else GREY, anchor=MSO_ANCHOR.MIDDLE)
        text(s, x + 1.1, yy, 2.1, 0.88, st, 13, True, fg if n else GREY, anchor=MSO_ANCHOR.MIDDLE)
        yy += 0.98
caption(s, 6.1, 6.6, 6.9, 'Nothing stops a 3-board build of either board today. Four lines need a decision.')
sources(s, SRC_SNAP)

# ---------------------------------------------------------------- how a line is checked
s = body_slide(prs, 'How each line is checked')
steps = [('1. Need', ['Parts per board × 3 boards', '+ 2 spares (not for JLC Basic parts)',
                      'Example: 1 mixer per board → 3 + 2 = 5']),
         ('2. What can be had', ['JLC stock: JLC\'s own stock', 'JLC stock (pre-bought): parts bought into the JLC '
                                 'library first, then JLC stock', 'JLC global sourcing, DigiKey hand-solder: DigiKey stock']),
         ('3. Status', ['Compare the two (next row)', 'JLC database is daily: check red, orange and amber lines on '
                        'the JLC page; pre-order is not in the database'])]
for i, (h, lines) in enumerate(steps):
    x = 0.4 + i * 4.25
    box = rect(s, x, 1.3, 3.9, 2.6, ns['LIGHT'], MSO_SHAPE.ROUNDED_RECTANGLE)
    box.adjustments[0] = 0.08
    text(s, x + 0.2, 1.4, 3.5, 0.4, h, 16, True, NAVY)
    text(s, x + 0.2, 1.9, 3.5, 2.0, [[('•  ', True, NAVY, 13), (t, False, INK, 13)] for t in lines])
    if i < 2:
        a = rect(s, x + 3.95, 2.4, 0.25, 0.4, NAVY, MSO_SHAPE.RIGHT_ARROW)
rule = [('Cannot build 3', 'have less than the 3 boards need', 'Change the part or source it elsewhere before the order'),
        ('No spare', 'enough for 3 boards, not for the 2 spares', 'Accept, or buy spares'),
        ('Low margin', 'covers the need, but less than 4 × need on hand', 'Check on the JLC page before ordering'),
        ('No stock data', 'part not named yet, or no answer', 'Name the part; rerun'),
        ('In stock', '4 × need or more', 'Nothing')]
y = 4.2
text(s, 0.4, y, 2.4, 0.3, 'Status', 11, True, GREY)
text(s, 2.9, y, 4.8, 0.3, 'Means', 11, True, GREY)
text(s, 7.8, y, 5.2, 0.3, 'Action', 11, True, GREY)
y += 0.32
rect(s, 0.4, y, 12.6, 0.02, NAVY)
y += 0.06
for st, means, act in rule:
    chip(s, 0.45, y + 0.04, 2.2, st, h=0.3, size=11)
    text(s, 2.9, y, 4.8, 0.38, means, 12.5, anchor=MSO_ANCHOR.MIDDLE)
    text(s, 7.8, y, 5.2, 0.38, act, 12.5, False, GREY, anchor=MSO_ANCHOR.MIDDLE)
    y += 0.44
sources(s, 'parts/availability_report.py (par-14); need and status rules as in the par-14 directive; '
           'the four-state split of "short" (cannot build / no spare) is new in Rev A')

# ---------------------------------------------------------------- outline
u29, u45, r19a, r19b = row('1rx', 'U29'), row('2rx', 'U45'), row('1rx', 'R19'), row('2rx', 'R19')
ITEMS = [
    ('Mixer (U29) on the 1-RX', '3 bought, none at JLC: covers 3 boards, no spare', '1-RX', 'JLC stock (pre-bought)',
     u29['state'], 'Accept no spare, or buy 2'),
    ('IF op-amp (U45) on the 2-RX', '3 bought 2026-11-30, plus 2 at JLC: exactly the need', '2-RX',
     'JLC stock (pre-bought)', u45['state'], 'Record the purchase; watch the JLC 2'),
    ('Clock coupling capacitor (R19)', '10 nF 0402 part not named yet, so no stock to check', 'Both', 'JLC stock',
     r19a['state'], 'Name the part (par-12, rx1-03)'),
    ('VCO (U10), both boards together', f"JLC has {row('1rx', 'U10')['stock']}; the two boards need 10 between them",
     'Both', 'JLC stock', 'Low margin', 'Check the JLC page; consider buying 10 ahead'),
]
u10 = row('1rx', 'U10')
COLX, COLW = [0.3, 0.85, 6.25, 7.5, 9.5, 11.2], [0.45, 5.3, 1.2, 1.95, 1.65, 2.0]
s = body_slide(prs, 'Outline: lines that need a decision')
heads = ('#', 'Line', 'Boards', 'How it is bought', 'Status', 'Action')
for i, h in enumerate(heads):
    text(s, COLX[i], 1.2, COLW[i], 0.28, h, 11.5, True, GREY, PP_ALIGN.LEFT if i in (1, 5) else PP_ALIGN.CENTER)
rect(s, 0.3, 1.5, 12.9, 0.02, NAVY)
y = 1.56
for n, (t, why, boards, how, st, act) in enumerate(ITEMS, 1):
    rh = 0.66
    if n % 2:
        rect(s, 0.3, y, 12.9, rh, LIGHT)
    badge(s, COLX[0] + 0.06, y + (rh - 0.36) / 2, 0.36, str(n))
    text(s, COLX[1], y + 0.04, COLW[1], rh, [[(t, True, INK, 14)], [(why, False, GREY, 11)]])
    for c, v in ((2, boards), (3, how), (4, st)):
        chip(s, COLX[c] + 0.05, y + (rh - 0.27) / 2, COLW[c] - 0.1, v)
    text(s, COLX[5], y, COLW[5], rh, act, 11.5, anchor=MSO_ANCHOR.MIDDLE)
    y += rh
y += 0.25
text(s, 0.85, y, 12, 0.3, [[('Also in this report', True, NAVY, 12.5)]])
y += 0.34
for i, (t, where) in enumerate([('Stock margin of every line, both boards', 'slide 4'),
                                ('Closest calls: in stock, but with the least to spare', 'next after the items'),
                                ('Both boards drawing on the same JLC stock', ''),
                                ('Parts bought outside JLC stock: pre-bought, JLC global sourcing, hand-solder', ''),
                                (f'What changed since the previous snapshot ({PREV})', ''),
                                ('How to rerun the check', ''),
                                ('Appendix: every line on each board', '')]):
    if i % 2 == 0:
        rect(s, 0.85, y, 12.35, 0.31, LIGHT)
    text(s, 0.95, y, 11, 0.31, t, 12, anchor=MSO_ANCHOR.MIDDLE)
    y += 0.31
sources(s, SRC_SNAP)

# ---------------------------------------------------------------- every line
figure_slide('', 'Stock margin of every line', FIG / 'margin_all.png', [
    'Each bar is one line: what can be had divided by what 3 boards and spares need. Above the dashed line is 4 × need.',
    'Most lines have thousands of times what they need. The few bars at the left are the decisions in this report.',
], SRC_SNAP)
prs.slides[-1].shapes.title.text = 'Stock margin of every line'


# ---------------------------------------------------------------- items
def item_summary(num, title, facts, png, note, src):
    s = summary_slide(num, title, facts, png, note, src)
    return s


item_summary(1, 'Mixer (U29) on the 1-RX: no spare', [
    ('Part', 'ADL5802ACPZ-R7 (LCSC C657785), both receive chains'),
    ('Need', f"{u29['build']} for 3 boards + 2 spares = {u29['need']}"),
    ('Have', f"{u29['bought_qty']} bought into the JLC library on 2026-11-22; JLC stock {fmt(u29['stock'] - u29['bought_qty'])}"),
    ('Status', 'No spare: the 3 boards are covered; a damaged part at assembly has no replacement.'),
    ('Fallback', 'None recorded. The ADL5801 was declined (par-03).'),
    ('2-RX', 'Bought by JLC global sourcing (DigiKey 1,470); not short.'),
], MAP / 'board_U29.png', 'Same position on the 1-RX board.',
    SRC_SNAP + '; parts/inventory.csv; parts/final_parts.csv')
figure_bullets(1, 'Mixer: need against stock', FIG / 'stock_1rx_U29.png', [
    'The 3 bought parts cover exactly the 3 boards.',
    'JLC has none to add. The 2-RX order buys ADL5802 through JLC global sourcing; 2 more on that order would give '
    'the 1-RX its spares.',
    'Same follow-up as item 8 of the final parts deck.',
], SRC_SNAP, fig_w=7.2)
followup_slide(1, 'Mixer: follow-up, no 1-RX spare', [
    ('Issue', 'The 1-RX has 3 mixers for 3 boards and no spare.'),
    ('Why it matters', 'A part lost at assembly or bring-up means a board without a receiver until more are bought.'),
    ('What is known', f"JLC stock {fmt(u29['stock'] - u29['bought_qty'])} on {DB}; DigiKey {fmt(row('2rx', 'U29')['stock'])}. "
                      'The 2-RX buys the same part through JLC global sourcing.'),
    ('Ways to close it', 'Add 2 to the 2-RX JLC sourcing order and move them to the JLC library, or accept no spare.'),
    ('Where it closes', 'The 2-RX sourcing order (par-09 plan), before the 1-RX order.'),
    ('Decision needed', 'Buy 2 spares, or accept none.'),
], SRC_SNAP + '; docs/par-03-choices.md (mixer)')

item_summary(2, 'IF op-amp (U45) on the 2-RX: exactly the need', [
    ('Part', 'LT6232CGN#PBF (LCSC C673022), quad op-amp'),
    ('Need', f"{u45['build']} for 3 boards + 2 spares = {u45['need']}"),
    ('Have', f"3 bought 2026-11-30 (JLC library) + {fmt(u45['stock'] - 3)} JLC stock = {u45['stock']}"),
    ('Status', 'Low margin: covered with the 2 at JLC; the bought 3 cover the boards on their own.'),
    ('Record', 'parts/final_parts.csv still lists it as plain JLC stock; par-13 changes it to pre-bought.'),
    ('Fallback', 'LT6232CGN#PBF on JLC global sourcing (DigiKey 611), or the I grade (DigiKey 63); same footprint.'),
], MAP / 'board_U45.png', '2-RX board. The 1-RX uses the LT6231 dual (JLC stock, not short).',
    SRC_SNAP + '; parts/inventory.csv (2026-11-30); parts/final_parts.csv')
figure_bullets(2, 'IF op-amp: need against stock', FIG / 'stock_2rx_U45.png', [
    'Computed as par-13 will record it: the 3 bought count first, then JLC stock.',
    'Today\'s snapshot still reads it as JLC stock only, and shows it short (2 of 5).',
    'The 2 at JLC are the spares; if they sell, the 2-RX still builds.',
], SRC_SNAP + '; parts/inventory.csv', fig_w=7.2)
followup_slide(2, 'IF op-amp: follow-up, record the purchase', [
    ('Issue', 'The 3 LT6232CGN bought on 2026-11-30 are in parts/inventory.csv but not yet in parts/final_parts.csv, '
              'so the check still counts JLC stock only.'),
    ('Why it matters', 'The report shows the line short until the record changes.'),
    ('What is known', 'Bought 3, quoted lead under 1 week. JLC stock 2 on ' + DB + '.'),
    ('Ways to close it', 'par-13 step 2 sets the route to pre-bought. The 2 spares: take the 2 at JLC, or none.'),
    ('Where it closes', 'par-13 (running now); the next snapshot after it.'),
    ('Decision needed', 'Whether to buy the 2 JLC parts as spares.'),
], SRC_SNAP + '; parts/inventory.csv; docs/par-03-choices.md')

item_summary(3, 'Clock coupling capacitor (R19): part not named', [
    ('Part', '10 nF 0402 capacitor in place of the 0 ohm R19 (Y2 output, DC cut)'),
    ('Need', f"{r19a['build']} per board type + 2 spares = {r19a['need']} each"),
    ('Have', 'No LCSC number yet, so no stock to check.'),
    ('Status', 'No stock data on both boards.'),
    ('Named by', 'par-12 (2-RX) and rx1-03 (1-RX), with the schematic change.'),
    ('Note', '10 nF 0402 capacitors are common. One is already on the board: CL05B103KB5NNNC (C28 and others), '
             f"JLC stock {fmt(row('2rx', 'C28;C95;C179;C206')['stock'])}."),
], MAP / 'board_Y2.png', 'Same position on the 1-RX board. R19 sits at the Y2 oscillator output.',
    SRC_SNAP + '; parts/final_parts.csv (R19); docs/par-03-choices.md (Y2)')
figure_slide(3, 'Clock coupling capacitor: schematic', MAP / 'sch_Y2.png',
             'R19 is drawn as a 0 ohm link today. The Epson oscillator\'s clipped-sine output needs a DC-cut capacitor there.',
             'kicad/clock.kicad_sch (read headless); epson-tg2520smn-datasheet p.1')
followup_slide(3, 'Clock coupling capacitor: follow-up, name the part', [
    ('Issue', 'R19 has no part number, so its stock cannot be checked.'),
    ('Why it matters', 'Every placed line needs an LCSC number for the JLC order.'),
    ('What is known', '10 nF, 0402, DC cut for a 40 MHz clipped sine. The board already uses CL05B103KB5NNNC, 10 nF 0402 '
                      'X7R 50 V (JLC Basic).'),
    ('Ways to close it', 'Use the same CL05B103KB5NNNC (no new line, no spares), or name another 10 nF 0402.'),
    ('Where it closes', 'par-12 (2-RX) and rx1-03 (1-RX).'),
    ('Decision needed', 'Which 10 nF part R19 uses.'),
], SRC_SNAP + '; parts/final_parts.csv')

item_summary(4, 'VCO (U10): low margin across both boards', [
    ('Part', 'HMC431LP4E (Analog Devices), the 5.8 GHz VCO'),
    ('Need', '3 boards + 2 spares = 5 per board type; 10 for both'),
    ('Have', f"JLC stock {u10['stock']} on {DB}"),
    ('Status', f"In stock for each board alone ({u10['stock'] / u10['need']:.1f} × need), "
               f"low margin for both ({u10['stock'] / 10:.1f} ×)."),
    ('Order', 'The 1-RX order comes first; the 2-RX order follows in late December or early January.'),
    ('Fallback', 'None recorded in parts/final_parts.csv.'),
], MAP / 'board_U10.png', 'Same position on the 1-RX board.', SRC_SNAP + '; parts/final_parts.csv')
followup_slide(4, 'VCO: follow-up, stock for the 2-RX', [
    ('Issue', f"JLC has {u10['stock']} HMC431LP4E; the 1-RX order takes 5 of them (3 placed, 2 spare)."),
    ('Why it matters', 'The VCO is the TX and LO source; there is no drop-in alternative recorded. If the stock '
                       'falls under 5 before the 2-RX order, that board waits.'),
    ('What is known', f"JLC stock {u10['stock']} on {DB}. DigiKey stock not checked (JLC-stock line)."),
    ('Ways to close it', 'Buy 5 more into the JLC library with the 1-RX order (pre-bought, like the PA), or add it to '
                         'the stock watch and buy later.'),
    ('Where it closes', 'With the 1-RX order (rx1-04), or par-10 stock watch.'),
    ('Decision needed', 'Buy the 2-RX VCOs now, or watch.'),
], SRC_SNAP + '; parts/watch.csv')

# ---------------------------------------------------------------- closest calls
ok = sorted([r for r in rows if r['state'] == 'In stock' and r['ratio'] is not None], key=lambda r: r['ratio'])[:12]
paged_table('', 'Closest calls: in stock, with the least to spare', [
    'Board', 'Refs', 'Part', 'How it is bought', 'Need', 'Stock', 'Stock / need'],
    [[BOARD[r['board']], r['refs'].replace(';', ', '), r['chosen_mpn'], r['how'], str(r['need']), fmt(r['stock']),
      f"{r['ratio']:.0f} ×"] for r in ok],
    [0.8, 1.8, 3.0, 3.0, 0.8, 1.2, 1.5], SRC_SNAP,
    note='The 12 lowest stock-to-need ratios among lines that are in stock. All have at least 4 × need; '
         'these are the ones to look at first on the JLC page before ordering.', size=11)
prs.slides[-1].shapes.title.text = 'Closest calls: in stock, with the least to spare'

# ---------------------------------------------------------------- shared stock
from collections import defaultdict  # noqa: E402
grp = defaultdict(list)
for r in rows:
    if r['route'] in ('jlc-stock', 'jlc-library') and r['stock'] is not None:
        grp[r['chosen_mpn'].split(' (')[0]].append(r)
shared = []
for mpn, rs in grp.items():
    if len({r['board'] for r in rs}) < 2:
        continue
    need = sum(r['need'] for r in rs)
    stock = max(r['stock'] for r in rs)
    if stock / need < 10:
        shared.append([mpn, ' / '.join(f"{BOARD[r['board']]} {r['refs'].replace(';', ', ')}" for r in rs),
                       ' + '.join(str(r['need']) for r in rs) + f' = {need}', fmt(stock), f'{stock / need:.1f} ×',
                       'Low margin' if stock - need < 3 * need else 'In stock'])
shared.sort(key=lambda x: float(x[4].split()[0]))
paged_table('', 'Both boards draw on the same JLC stock', [
    'Part', 'Where', 'Need, both boards', 'JLC stock', 'Stock / need', 'Status, both boards'],
    shared, [2.6, 3.4, 2.0, 1.3, 1.4, 2.0], SRC_SNAP, fill=word_fill({5: CELL}), size=12,
    note='The check above looks at each board alone. Parts on both boards that come from JLC stock share it: these '
         'have under 10 × the combined need. The 2-RX order comes later (late December), so the 1-RX order uses the '
         'stock first.')
SHARED_ROW = shared[0] if shared else None

# ---------------------------------------------------------------- bought outside JLC stock
out = [r for r in rows if r['route'] != 'jlc-stock']
out.sort(key=lambda r: (list(ns['CHIP']).index(r['how']) if r['how'] in ns['CHIP'] else 0, r['board']))
paged_table('', 'Parts bought outside JLC stock', [
    'Board', 'Refs', 'Part', 'How it is bought', 'Need', 'Have', 'From', 'Status'],
    [[BOARD[r['board']], r['refs'].replace(';', ', '), r['chosen_mpn'], r['how'], str(r['need']), fmt(r['stock']),
      r['where'], r['state']] for r in out],
    [0.75, 1.45, 2.2, 2.7, 0.65, 0.85, 1.75, 1.75], SRC_SNAP + '; parts/inventory.csv',
    fill=word_fill({3: {'jlc stock (pre': RGBColor(0xD8, 0xEE, 0xD8), 'jlc global': RGBColor(0xFC, 0xE1, 0xC8),
                        'digikey': RGBColor(0xEE, 0xDD, 0xF3)}, 7: CELL}),
    note='Pre-bought: parts bought ahead into the JLC library. JLC global sourcing and hand-solder lines are '
         'checked against DigiKey stock.', size=11)
prs.slides[-1].shapes.title.text = 'Parts bought outside JLC stock'

# ---------------------------------------------------------------- changes
ch = d['changes']
paged_table('', f'What changed since {PREV}', [
    'Board', 'Refs', 'Part', f'Stock {PREV}', f'Stock {SNAP}', 'Need', f'Status {PREV}', f'Status {SNAP}'],
    [[c['board'], c['refs'], c['part'], fmt(c['old']), fmt(c['new']), str(c['need']), c['old_state'], c['state']]
     for c in ch],
    [0.8, 1.3, 2.6, 1.5, 1.5, 0.8, 2.0, 2.0], SRC_SNAP + f'; previous snapshot parts/out/availability/{PREV}/lines.csv',
    fill=word_fill({6: CELL, 7: CELL}), size=12,
    note=f'Lines whose status changed, or whose stock moved by 20 % or more while under 100 × need. '
         f'The QPA9501 PA restocked at JLC (12 to 192), so both boards move from low margin to in stock. '
         f"{d['other_moves']} more lines moved by 20 % or more, all with over 100 × need.")

# ---------------------------------------------------------------- rerun
s = body_slide(prs, 'How to rerun the check')
steps = [('1', 'Take a new snapshot', './run parts/availability_report.py --refresh',
          'Downloads today\'s JLC database and asks DigiKey; writes parts/out/availability/<date>/ and never overwrites one.'),
         ('2', 'Rebuild this report', './run tools/build_report.py analysis/14_parts_availability',
          'Builds from the latest snapshot and compares it with the one before.'),
         ('3', 'Check the flagged lines by hand', 'JLC and DigiKey part pages',
          'The JLC database is daily and has no pre-order status; check every red, orange and amber line on the JLC page.')]
y = 1.4
for n, h, cmd, why in steps:
    badge(s, 0.5, y + 0.05, 0.5, n, size=16)
    text(s, 1.2, y, 11.5, 0.4, h, 16, True, NAVY)
    box = rect(s, 1.2, y + 0.45, 11.5, 0.42, RGBColor(0xF2, 0xF4, 0xF8))
    text(s, 1.35, y + 0.45, 11.3, 0.42, cmd, 13, False, INK, anchor=MSO_ANCHOR.MIDDLE)
    text(s, 1.2, y + 0.95, 11.5, 0.5, why, 12.5, False, GREY)
    y += 1.75
sources(s, 'MANUAL.md (parts availability); parts/README.md')

# ---------------------------------------------------------------- appendix
order = list(ST)
for b in ('2rx', '1rx'):
    rs = sorted([r for r in rows if r['board'] == b], key=lambda r: (order.index(r['state']), r['refs']))
    paged_table('', f'Appendix: every line on the {BOARD[b]}', [
        'Refs', 'Part', 'How it is bought', 'Need', 'Have', 'Status'],
        [[r['refs'].replace(';', ', '), r['chosen_mpn'], r['how'], str(r['need']), fmt(r['stock']), r['state']]
         for r in rs],
        [3.6, 3.6, 2.3, 0.8, 1.3, 1.6], SRC_SNAP, fill=word_fill({5: CELL}), size=9.5, max_h=5.1)
for sl in prs.slides:  # paged_table titles start with '. ' when num is ''
    t = sl.shapes.title
    if t is not None and t.text.startswith('. '):
        t.text = t.text[2:]

prs.save(OUT / 'parts_availability_ppt_revA.pptx')
print(len(prs.slides), 'slides')
