"""Mockup: power tree and power order slides for the rx1-05 report, in the Rev A style.
Writes reports/temp/rx1_power_order_mock.pptx. Run after rx1_power_figs.py:
    ./run --native uv run python -I docs/references/rx1-05-revA/build_rx1_power_mock.py
"""
import csv
import json
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor

HERE = Path(__file__).resolve().parents[1] / 'par-13-revA'
src = (HERE / 'build_revA.py').read_text()
ns = {'__file__': str(HERE / 'build_revA.py')}
exec(src[:src.index('# ------------------------------------------------------------------------------------------ deck')], ns)
REPO, OUT, TEMPLATE = ns['REPO'], ns['OUT'], ns['TEMPLATE']
FIG = OUT / 'rx1_power_build'
prs = Presentation(str(TEMPLATE))
ids = prs.slides._sldIdLst
for sld in list(ids)[1:]:
    prs.part.drop_rel(sld.rId)
    ids.remove(sld)
ns['prs'] = prs
for name in ('def set_text', 'def figure_slide', 'def paged_table', 'def word_fill'):
    i = src.index(name)
    j = min(k for k in (src.find('\ndef ', i + 5), src.find('\n# ', i + 5), src.find('\nset_text(', i + 5),
                        src.find('\nfigure_slide(', i + 5), src.find('\nGOOD', i + 5), src.find('\nAMBER', i + 5),
                        src.find('\npaged_table(', i + 5), src.find('\ns = ', i + 5)) if k > 0)
    exec(src[i:j], ns)
exec(src[src.index('GOOD, WARN, BAD, NEUTRAL'):src.index('\n\n\ndef paged_table')], ns)
set_text, figure_slide, paged_table, word_fill = ns['set_text'], ns['figure_slide'], ns['paged_table'], ns['word_fill']
GOOD, WARN, BAD = ns['GOOD'], ns['WARN'], ns['BAD']
st = json.load(open(FIG / 'stats.json'))


def r(a, n=1):
    return f'{a[0]:.{n}f} to {a[1]:.{n}f} ms'


boxes = [sh for sh in prs.slides[0].shapes if sh.has_text_frame]
set_text(boxes[0], '1-RX power order (mockup slides for rx1-05)')
set_text(boxes[1], 'What powers what, what turns each rail on, and the order the ADC and FPGA need', size=22)

SIM = 'rx1-05 simulation (analysis/15_rx1_powerup/sim/powerup.json, 16 corners)'
NET = 'kicad-1rx/fmcw3_1rx.kicad_sch netlist; EN of U23/U24 from 3V0 is the rx1-seq A design (applied in rx1-03)'

figure_slide('', 'Power tree: what feeds and what enables each rail', FIG / 'power_tree.png', [
    'The 12 V regulators all start together. Only two links set an order: 3V0 (ADC) enables U24 and U23, and '
    'U23\'s power-good enables U25. Nothing links 1V0 to the rest (red).',
], NET, w=12.3, x=0.5)

figure_slide('', 'Power-up, step by step', FIG / 'timeline_up.png', [
    f"12 V comes up; the three bucks and U21 start together ({r(st['1V0']['start'])}); 1V0, 3V8 and 5V6 reach 90 % "
    f"at {r(st['1V0']['up90'])}.",
    f"U39 follows 3V8, so 3V0 (ADC) rises first of the ADC rails. When it passes the LD39200 enable level "
    f"({r(st['en'])}), U24 (3V3A) and U23 (1V8) start; U23's power-good then starts U25 (3V3D).",
    f"1V0 is on its own: 1V8 can reach 90 % at {st['1V8']['up90'][0]:.1f} ms while 1V0 is as late as "
    f"{st['1V0']['up90'][1]:.1f} ms. The FPGA wants 1V0 first (choice F1).",
], SIM, w=10.2, x=1.55)

figure_slide('', 'Power-down when 12 V is pulled, step by step', FIG / 'timeline_down.png', [
    'No enable or power-good can set a power-off order: a rail falls when its regulator loses input and its '
    'capacitors drain into its load.',
    f"Of the ADC and FPGA rails, 3V0 (ADC AVDD) is gone first, by {st['3V0']['fall10'][1]:.1f} ms; 1V8 and 3V3D (FPGA, ADC outputs, clock) stay "
    f"up until {st['1V8']['fall10'][1]:.1f} and {st['3V3D']['fall10'][1]:.1f} ms. Pins driven from them sit above "
    f"AVDD for a few ms: the 12 V removal failures (F2, F4).",
], SIM, w=10.2, x=1.55)

PLAIN = {'on-3V0-3V3A': '3V0 before 3V3A', 'on-3V0-1V8': '3V0 before 1V8', 'on-3V0-3V3D': '3V0 before 3V3D',
         'on-VCCINT-VCCBRAM': 'VCCINT with VCCBRAM', 'on-VCCINT-VCCAUX': '1V0 before 1V8',
         'on-VCCINT-VCCO': '1V0 before 3V3D', 'on-VCCAUX-VCCO': '1V8 before 3V3D',
         'on-VCCO-minus-VCCAUX': '3V3D never > 1V8 + 2.625 V'}
WHO = {'on-3V0-3V3A': 'ADC inputs (VIN) from the IF op-amp', 'on-3V0-1V8': 'ADC PDWN, OE driven by the FPGA',
       'on-3V0-3V3D': 'ADC CLK from U6; DRVDD', 'on-VCCINT-VCCBRAM': 'FPGA',
       'on-VCCINT-VCCAUX': 'FPGA (AMD DS181)', 'on-VCCINT-VCCO': 'FPGA (AMD DS181)',
       'on-VCCAUX-VCCO': 'FPGA (AMD DS181)', 'on-VCCO-minus-VCCAUX': 'FPGA I/O reliability'}
BY = {'on-3V0-3V3A': 'EN chain: 3V0 enables U24', 'on-3V0-1V8': 'EN chain: 3V0 enables U23',
      'on-3V0-3V3D': 'EN + PG: 3V0 -> U23 -> U25', 'on-VCCINT-VCCBRAM': 'same rail',
      'on-VCCINT-VCCAUX': 'nothing: two bucks race', 'on-VCCINT-VCCO': 'nothing: two bucks race',
      'on-VCCAUX-VCCO': 'PG chain: U23 enables U25', 'on-VCCO-minus-VCCAUX': 'PG chain holds 3V3D until 1V8 is up'}
ADC_SRC = 'AD9237 p.7: pin ≤ AVDD + 0.3 V'
FPGA_SRC = 'DS181 p.8 recommended order'
SRC = {'on-3V0-3V3A': ADC_SRC, 'on-3V0-1V8': ADC_SRC, 'on-3V0-3V3D': ADC_SRC, 'on-VCCINT-VCCBRAM': FPGA_SRC,
       'on-VCCINT-VCCAUX': FPGA_SRC, 'on-VCCINT-VCCO': FPGA_SRC, 'on-VCCAUX-VCCO': FPGA_SRC,
       'on-VCCO-minus-VCCAUX': 'DS181 p.8-9: 3V3D - 1V8 ≤ 2.625 V'}
KIND = {ADC_SRC: 'Damage limit', FPGA_SRC: 'Recommendation'}
BASIS_ON = {'on-3V0-3V3A': 'Simulation (pins pass)', 'on-3V0-1V8': 'Simulation (pins pass)',
            'on-3V0-3V3D': 'Simulation (pins pass)', 'on-VCCINT-VCCBRAM': 'Schematic',
            'on-VCCINT-VCCAUX': 'Datasheet min/max times', 'on-VCCINT-VCCO': 'Datasheet min/max times',
            'on-VCCAUX-VCCO': 'Datasheet min/max times', 'on-VCCO-minus-VCCAUX': 'Datasheet PG threshold'}
rows = []
seq = list(csv.DictReader(open(REPO / 'analysis/15_rx1_powerup/sequence.csv')))
for x in seq:
    if x['direction'] != 'on':
        continue
    cls = 'Design' if x['class_rx1'] == 'design' else 'Timing only'
    m = x['margin_worst_ms']
    fx = x['fixes'].replace(';', ', ')
    res = cls + (f", worst {float(m):+.1f} ms" if m else '') + (' (F1)' if fx else '')
    s = SRC[x['id']]
    rows.append([PLAIN[x['id']], WHO[x['id']], f"{s}\n{KIND.get(s, 'Reliability limit')}", BY[x['id']], res,
                 BASIS_ON[x['id']]])
KFILL = {'damage': BAD, 'recommend': WARN, 'reliab': WARN}


def fill_on(row, i, v):
    if i == 4:
        lv = v.lower()
        return GOOD if lv.startswith(('design', 'holds')) else (BAD if lv.startswith('wrong') else WARN)
    if i == 2:
        k = v.split('\n')[-1].lower()
        return next((c for w, c in KFILL.items() if k.startswith(w)), None)
    return None


paged_table('', 'Power-up orders: who needs them, what holds them', [
    'Order', 'Needed by', 'Where the requirement comes from', 'Enforced by', 'Result (worst corner)',
    'How solid'], rows,
    [1.9, 2.15, 2.75, 2.25, 2.0, 1.65], 'analysis/15_rx1_powerup/sequence.csv; AD9237 datasheet p.7; AMD DS181 p.8-9',
    fill=fill_on, size=10, max_h=5.6,
    note='Damage limit: may harm the part. Recommendation: AMD\'s preferred order, not a stated damage limit. '
         'For the 3V0 rows the ADC pins are checked in the simulation and pass.')

OFF = {'off-3V3A-3V0': ('3V3A off before 3V0', 'ADC VIN (IF op-amp)', ADC_SRC),
       'off-1V8-3V0': ('1V8 off before 3V0', 'ADC PDWN, OE (FPGA)', ADC_SRC),
       'off-3V3D-3V0': ('3V3D off before 3V0', 'ADC CLK (U6), DRVDD', ADC_SRC),
       'off-VCCO-VCCAUX': ('3V3D off before 1V8', 'FPGA', 'DS181 p.8 recommended order'),
       'off-VCCAUX-VCCINT': ('1V8 off before 1V0', 'FPGA', 'DS181 p.8 recommended order'),
       'off-VCCO-VCCINT': ('3V3D off before 1V0', 'FPGA', 'DS181 p.8 recommended order'),
       'off-VCCO-minus-VCCAUX': ('3V3D - 1V8 ≤ 2.625 V', 'FPGA I/O reliability',
                                 'DS181 p.8-9: 3V3D - 1V8 ≤ 2.625 V')}
rows = []
offres = list(csv.DictReader(open(REPO / 'analysis/15_rx1_powerup/build/order_off.csv')))
for x, oc in zip([y for y in seq if y['direction'] == 'off'], offres):
    o, who, s = OFF[x['id']]
    kind = KIND.get(s, 'Recommendation' if 'recommended' in s else 'Reliability limit')
    rows.append([o, who, f'{s}\n{kind}', 'nothing can: no circuit forces an off order',
                 ('Holds' if oc['All 8 corners'] == 'yes' else 'Wrong way') + ', ' + oc['Margin ms, worst to best'].split(' to ')[0].replace('max ', 'peak ') + (' ms' if 'V' not in oc['Margin ms, worst to best'] else ''),
                 'Simulation only (assumed models)'])
paged_table('', 'Power-down orders at 12 V removal', [
    'Order', 'Needed by', 'Where the requirement comes from', 'Enforced by', 'Result', 'How solid'], rows,
    [1.9, 2.15, 2.75, 2.25, 2.0, 1.65], 'analysis/15_rx1_powerup/sequence.csv; AD9237 datasheet p.7; AMD DS181 p.8-9',
    fill=fill_on, size=10.5, max_h=5.6,
    note='No regulator datasheet gives how fast its output decays, so every power-down result rests on the simulation: '
         'the stored charge on each rail against its load, the U39 model and the ADC clamp diode model. The 3V0 rows '
         'pins fail in all 16 cases even where the 90 % order holds, because 3V0 decays to 0 V first (5 to 27 mA into CLK, '
         'depending on the U39 model). Margins are 90 % points, worst corner. Bring-up (lay-03) is the real check.')

# ---------------------------------------------------------------- F1c chosen (the user, 2026-12-01)
text, rect, picture, sources, caption = ns['text'], ns['rect'], ns['picture'], ns['sources'], ns['caption']
NAVY, RULE, INK = ns['NAVY'], ns['RULE'], ns['INK']
TI = 'TI TPS3808 datasheet (SBVS050N): p.3 thresholds, p.4 pins, p.5-7 electrical and timing, p.11 CT delay'
s = ns['body_slide'](prs, 'F1c: a supervisor makes 1V8 wait for 1V0')
facts = [('Part', 'TI TPS3808G09DBVR, SOT-23-6 (LCSC C24584, JLC Extended, 558 in stock, $0.48)'),
         ('Watches', '1V0 on SENSE; threshold 0.84 V (±1.5 %: 0.827 to 0.853 V)'),
         ('Does', 'Open-drain RESET pulls U23 EN low until 1V0 is above 0.84 V, then releases after the delay'),
         ('Delay', 'CT open: 20 ms (12 to 28 ms). CT = 130 pF: 1.25 ms (0.75 to 1.75 ms)'),
         ('Wiring', 'RESET to U23 EN (R996 10k to 3V0 is the pull-up, 10k to 1M allowed); VDD from 3V8; MR open '
                    '(90 kΩ internal pull-up); GND'),
         ('Low supply', 'RESET held low from VDD 0.8 V (VPOR); VDD 1.7 to 6.5 V'),
         ('Both boards', 'Same part and wiring on the 2-RX (U23 EN moves there too)')]
y = 1.25
for lab, val in facts:
    text(s, 0.4, y, 1.4, 0.3, lab, 11, True, NAVY)
    text(s, 1.8, y - 0.02, 4.2, 0.9, val, 11.5)
    y += 0.2 * max(1, len(val) // 40 + 1) + 0.25
    rect(s, 0.4, y - 0.12, 5.6, 0.01, RULE)
caption(s, 6.3, 1.4, 6.7, 'Placement: next slide. Position from the rx1-05 room search (fix_space.py, a SOT-23-5 body, bottom side). The '
        'TPS3808 is SOT-23-6, the same body with a sixth pad, and SENSE moves to the far side: the room and the 1V0 '
        'route are re-checked with the real footprint in the rx1-05 revision.')
sources(s, TI + '; analysis/15_rx1_powerup/place_fix.csv; JLC database 2026-12-01')
figure_slide('', 'F1c: where the supervisor goes (1-RX, bottom side)', FIG / 'sup_place.png',
             'Blue: the TPS3808G09 pads (SOT-23-6) at the spot the rx1-05 room search found, 7.7 mm from U23 EN. Red: U23 '
             '(1V8 LDO) and U17 (1V0 buck). Pale pads are on the bottom side. Routing is yours.',
             'analysis/15_rx1_powerup/place_fix.csv; kicad-1rx/fmcw3_1rx.kicad_pcb (read headless)', w=12.3, x=0.5)

rows = [['TPS3808G09DBVR (TI)', 'C24584', '0.84 V fixed', 'SOT-23-6', '558', '0.48', 'Chosen: fixed 0.9 V-rail '
         'threshold, 1 part, RESET held from 0.8 V'],
        ['TPS3808G09DBVR-TP (MCC)', 'C54195068', '0.84 V fixed', 'SOT-23-6', '2,335', '0.34',
         'Second source, same pinout; datasheet not on file'],
        ['TPS3808G01 (TI WSON, XBLW SOT-23-6)', 'C477447, C54796672', '0.405 V + divider', 'WSON-6 / SOT-23-6',
         '3,000 / 711', '0.97 / 0.20', 'Adjustable: 2 more resistors'],
        ['TPS3840, TLV840, TLV803 families', '—', 'watch their own VDD', 'SOT-23', 'many', '—',
         'No separate SENSE pin at 0.9 V: would need VDD = 1V0 (TPS3840 needs 1.5 V)'],
        ['F1b: 4.7 µF on U23 EN', '—', 'RC delay', '0805', 'Basic', '—', 'Not chosen: still timing']]
paged_table('', 'F1c: supervisor options in JLC stock', [
    'Part', 'LCSC', 'Threshold', 'Package', 'JLC stock', 'USD', 'Why'], rows,
    [2.6, 1.6, 1.5, 1.4, 1.1, 0.9, 3.6], 'JLC database 2026-12-01 (Supervisor and Reset ICs, open drain); ' + TI,
    fill=word_fill({6: {'chosen': GOOD, 'second': GOOD, 'adjust': WARN, 'no ': BAD, 'not': BAD}}), size=11)

rows = [['1V0 before 1V8', 'Supervisor: U23 EN held until 1V0 > 0.84 V, plus 20 ms', 'Design'],
        ['1V0 before 3V3D', 'Follows: U25 starts on U23 power-good', 'Design'],
        ['1V8 before 3V3D', 'U23 power-good to U25 EN (unchanged)', 'Design'],
        ['VCCINT with VCCBRAM', 'Same rail', 'Design'],
        ['3V3D - 1V8 ≤ 2.625 V', 'U25 starts only with 1V8 above 92 %', 'Design'],
        ['3V0 before 3V3A, 1V8, 3V3D (ADC)', 'Unchanged; 1V8 and 3V3D now also wait for 1V0 (later, not earlier)',
         'Design']]
paged_table('', 'FPGA power-up with F1c: held by design', [
    'Order', 'What holds it', 'Result'], rows, [3.4, 7.0, 2.3], 'rx1-05 sequence.csv with F1c; ' + TI,
    fill=word_fill({2: {'design': GOOD}}), size=12.5,
    note='Held by design, as long as the supervisor has a valid supply when U23 could first start: U23 needs 3V0 '
         'above 1.2 V on its EN, and by then 3V8 is above 1.2 V, past the 0.8 V where the TPS3808 holds RESET low. '
         'The rx1-05 revision reruns the power-up simulation with the supervisor to confirm.')

for sl in prs.slides:
    t = sl.shapes.title
    if t is not None and t.text.startswith('. '):
        t.text = t.text[2:]
prs.save(OUT / 'rx1_power_order_mock.pptx')
print(len(prs.slides), 'slides')
