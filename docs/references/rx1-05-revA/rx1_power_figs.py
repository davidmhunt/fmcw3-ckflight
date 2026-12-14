"""Mockup figures: the 1-RX power tree and the power-up / power-down timelines (rx1-05 order map).
Reads analysis/15_rx1_powerup/sim/powerup.json; writes reports/temp/rx1_power_build/.

    ./run --native python3 -I docs/references/rx1-05-revA/rx1_power_figs.py
"""
import json
from pathlib import Path

import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
OUT = REPO / 'reports/temp/rx1_power_build'
OUT.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 10})

NAVY, RED, GREEN, GREY = '#012169', '#c62828', '#2e7d32', '#8a8f98'
ROLE = {'fpga': '#fde0c5', 'adc': '#d6e6fb', 'rf': '#e8e8e8', 'in': '#ffffff'}
EDGE = {'fpga': '#c86b00', 'adc': '#1565c0', 'rf': '#777777', 'in': '#333333'}


def box(ax, x, y, w, h, title, sub, role):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0.02,rounding_size=0.12',
                                fc=ROLE[role], ec=EDGE[role], lw=1.6))
    ax.text(x + 0.12, y + h - 0.12, title, ha='left', va='top', fontsize=10.5, fontweight='bold', color='#222222')
    ax.text(x + 0.12, y + 0.1, sub, ha='left', va='bottom', fontsize=8.6, color='#444444')


def arrow(ax, p, q, color, ls='-', lw=1.4, rad=0.0, text=None, tpos=0.5, tcol=None, toff=(0, 0.12), fs=8.5):
    a = FancyArrowPatch(p, q, arrowstyle='-|>', mutation_scale=11, color=color, lw=lw, ls=ls,
                        connectionstyle=f'arc3,rad={rad}', zorder=3)
    ax.add_patch(a)
    if text:
        x = p[0] + (q[0] - p[0]) * tpos + toff[0]
        y = p[1] + (q[1] - p[1]) * tpos + toff[1]
        ax.text(x, y, text, fontsize=fs, color=tcol or color, ha='center', va='bottom',
                bbox=dict(boxstyle='round,pad=0.12', fc='white', ec='none', alpha=0.9), zorder=4)


def power_tree(out):
    fig, ax = plt.subplots(figsize=(14.5, 6.4))
    W, H = 2.55, 0.78
    # inputs and first stage (all on 12 V, enable tied to 12 V)
    LX = 10.7   # loads column
    box(ax, 0.0, 4.0, 1.7, 1.0, '12 V in', 'CON2 barrel jack', 'in')
    first = {'U17': (2.6, 8.9, 'U17 buck -> 1V0', 'EN = 12 V', 'fpga'),
             'U18': (2.6, 4.9, 'U18 buck -> 3V8', 'EN = 12 V', 'in'),
             'U19': (2.6, 1.55, 'U19 buck -> 5V6', 'EN = 12 V', 'rf'),
             'U21': (2.6, 0.25, 'U21 LDO -> 10V', 'ON = 12 V', 'rf')}
    for k, (x, y, t, s, r) in first.items():
        box(ax, x, y, W, H, t, s, r)
        arrow(ax, (1.7, 4.5), (x, y + H / 2), '#555555')
    # second stage
    sec = {'U39': (6.6, 7.65, 'U39 LDO -> 3V0 (ADC)', 'EN = 3V8 (starts with its input)', 'adc'),
           'U24': (6.6, 6.5, 'U24 LDO -> 3V3A', 'EN = 3V0 ADC rail (R993)', 'adc'),
           'U23': (6.6, 5.35, 'U23 LDO -> 1V8', 'EN = 3V0 ADC rail (R996)', 'fpga'),
           'U25': (6.6, 4.2, 'U25 LDO -> 3V3D', 'EN = U23 power-good', 'fpga'),
           'U20': (6.6, 2.9, 'U20 LDO -> 3V0 (RF)', 'EN = 3V8', 'rf'),
           'U22': (6.6, 1.55, 'U22 LDO -> 5V', 'EN = 5V6', 'rf')}
    for k, (x, y, t, s, r) in sec.items():
        box(ax, x, y, W + 0.35, H, t, s, r)
    # feeds (grey)
    for k in ('U39', 'U24', 'U23', 'U25', 'U20'):
        x, y = sec[k][:2]
        arrow(ax, (2.6 + W, 4.9 + H / 2), (x, y + H / 2), '#9aa0a6', lw=1.0)
    arrow(ax, (2.6 + W, 1.55 + H / 2), (6.6, 1.55 + H / 2), '#9aa0a6', lw=1.0)
    # enable chain (navy dashed) and power-good (green), bulging right of the LDO column
    xr = 6.6 + W + 0.35
    arrow(ax, (xr, 7.65 + 0.2), (xr, 6.5 + H - 0.1), NAVY, ls='--', rad=-0.6, lw=1.6)
    arrow(ax, (xr, 7.65 + 0.1), (xr, 5.35 + H - 0.1), NAVY, ls='--', rad=-0.55, lw=1.6)
    ax.text(xr + 0.62, 7.25, 'EN', color=NAVY, fontsize=9.5, fontweight='bold')
    arrow(ax, (xr, 5.35 + 0.15), (xr, 4.2 + H - 0.1), GREEN, ls='--', rad=-0.6, lw=1.6)
    ax.text(xr + 0.42, 4.85, 'PG', color=GREEN, fontsize=9.5, fontweight='bold')
    # missing link: 1V0 must lead 1V8 and 3V3D, nothing enforces it
    arrow(ax, (2.6 + W * 0.6, 8.9), (6.6, 5.35 + 0.55), RED, ls=':', lw=2.0, rad=0.25)
    ax.text(3.85, 7.3, 'needed, not wired:\n1V0 before 1V8 and 3V3D\n(FPGA; holds by timing\nonly today, choice F1)',
            color=RED, fontsize=8.8, ha='center', va='center',
            bbox=dict(boxstyle='round,pad=0.25', fc='white', ec=RED, lw=0.8))
    # loads
    loads = [(8.9, '1V0 -> FPGA VCCINT, VCCBRAM (U30)', 'fpga', True),
             (7.65, 'ADC AVDD (U8 AD9237)', 'adc', False),
             (6.5, 'PLL U1 (ADF4158), IF op-amp U45', 'adc', False),
             (5.35, 'FPGA VCCAUX (U30)', 'fpga', False),
             (4.2, 'FPGA VCCO, ADC DRVDD, clock U6,\nUSB U33, flash U40, EEPROM U32, SD, J2', 'fpga', False),
             (2.9, 'VCO U10, LO amp U9, RF amp U11', 'rf', False),
             (1.55, 'PA U14 (via FB4), mixer U29,\nPLL charge pump U1', 'rf', False),
             (0.25, 'op-amp U7 (TLV172)', 'rf', True)]
    for y, t, r, from_first in loads:
        x0 = 2.6 + W if from_first else 6.6 + W + 0.35
        arrow(ax, (x0, y + H / 2), (LX - 0.05, y + H / 2), '#9aa0a6', lw=1.0)
        ax.text(LX, y + H / 2, t, va='center', fontsize=9.5, color=EDGE[r], fontweight='bold')
    # legend
    lx, ly = 0.0, 10.55
    for i, (lab, col, ls) in enumerate([('feeds power', '#9aa0a6', '-'), ('enable (EN) chain', NAVY, '--'),
                                        ('power-good (PG) chain', GREEN, '--'), ('order needed, not wired', RED, ':')]):
        ax.plot([lx + i * 3.1, lx + i * 3.1 + 0.5], [ly, ly], color=col, ls=ls, lw=2)
        ax.text(lx + i * 3.1 + 0.6, ly, lab, va='center', fontsize=9)
    for i, (lab, r) in enumerate([('FPGA rails', 'fpga'), ('ADC and its analog front end', 'adc'),
                                  ('RF and other, no order needed', 'rf')]):
        ax.add_patch(FancyBboxPatch((lx + i * 3.6, ly - 0.5), 0.35, 0.25, boxstyle='round,pad=0.01',
                                    fc=ROLE[r], ec=EDGE[r]))
        ax.text(lx + i * 3.6 + 0.45, ly - 0.38, lab, va='center', fontsize=9)
    ax.set_xlim(-0.1, 14.3)
    ax.set_ylim(0.1, 10.8)
    ax.axis('off')
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)


RAILS = [('12V', '12 V in', 'in'), ('1V0', '1V0  FPGA core (U17)', 'fpga'), ('3V8', '3V8  LDO input (U18)', 'in'),
         ('5V6', '5V6  RF input (U19)', 'rf'), ('3V0', '3V0  ADC AVDD (U39)', 'adc'),
         ('3V3A', '3V3A  PLL, IF op-amp (U24)', 'adc'), ('1V8', '1V8  FPGA VCCAUX (U23)', 'fpga'),
         ('3V3D', '3V3D  FPGA I/O, ADC DRVDD, clock (U25)', 'fpga')]


def timeline(cases, out, down=False):
    fig, ax = plt.subplots(figsize=(12.0, 5.0))
    for i, (k, lab, r) in enumerate(RAILS):
        y = len(RAILS) - 1 - i
        if down:
            a = [c['falls'][k]['t_fall90_ms'] for c in cases]
            b = [c['falls'][k]['t_fall10_ms'] for c in cases]
        else:
            a = [c['rails'][k]['t_start_ms'] for c in cases]
            b = [c['rails'][k]['t_up90_ms'] for c in cases]
        if any(v is None for v in b):     # 12 V input holds above 10 % past the end of the run
            ax.barh(y, 30 - min(a), left=min(a), height=0.55, color='#eeeeee', ec=EDGE[r], lw=1.2)
            ax.text(min(a) + 0.3, y, 'falls slowly (bulk capacitors, no load once the regulators stop)', va='center',
                    fontsize=8.5, color='#444444')
            continue
        lo, hi = min(a), max(b)
        ax.barh(y, hi - lo, left=lo, height=0.55, color=ROLE[r] if r != 'in' else '#eeeeee', ec=EDGE[r], lw=1.2)
        ax.plot([min(b), max(b)], [y, y], color=EDGE[r], lw=4, solid_capstyle='butt')
        ax.text(hi + 0.08, y, f"{min(a):.1f} to {max(b):.1f} ms", va='center', fontsize=8.5, color='#444444')
    ax.set_yticks(range(len(RAILS)), [lab for _, lab, _ in RAILS][::-1])
    if down:
        ax.set_xlabel('ms after power-up start; 12 V removed at 14 ms. Bar: 90 % to 10 % in any corner; dark: 10 % point spread')
        ax.axvline(14, color=RED, ls='--', lw=1)
        ax.text(14.02, len(RAILS) - 0.4, '12 V removed', color=RED, fontsize=9)
        ax.set_xlim(13.8, max(c['falls'][k]['t_fall10_ms'] for c in cases for k, _, _ in RAILS[1:]) + 2.5)
    else:
        en = [c['t_3v0_en_ms'] for c in cases]
        ax.axvspan(min(en), max(en), color='#d6e6fb', alpha=0.45, lw=0, zorder=0)
        ax.text((min(en) + max(en)) / 2, len(RAILS) - 0.45, '3V0 enables\nU23, U24', ha='center', fontsize=8.5,
                color=NAVY)
        ax.set_xlabel('ms after 12 V starts to rise. Bar: start to 90 % across all 16 corners; dark: spread of the 90 % point')
        ax.set_xlim(0, max(c['rails']['3V3D']['t_up90_ms'] for c in cases) + 2.2)
    ax.spines[['top', 'right']].set_visible(False)
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)


if __name__ == '__main__':
    d = json.load(open(REPO / 'analysis/15_rx1_powerup/sim/powerup.json'))
    cases = list(d['cases'].values())
    power_tree(OUT / 'power_tree.png')
    timeline(cases, OUT / 'timeline_up.png')
    timeline(cases, OUT / 'timeline_down.png', down=True)
    stats = {}
    for k, _, _ in RAILS:
        stats[k] = dict(start=[min(c['rails'][k]['t_start_ms'] for c in cases), max(c['rails'][k]['t_start_ms'] for c in cases)],
                        up90=[min(c['rails'][k]['t_up90_ms'] for c in cases), max(c['rails'][k]['t_up90_ms'] for c in cases)],
                        fall90=[min(c['falls'][k]['t_fall90_ms'] for c in cases), max(c['falls'][k]['t_fall90_ms'] for c in cases)],
                        fall10=[min((c['falls'][k]['t_fall10_ms'] or 99) for c in cases),
                                max((c['falls'][k]['t_fall10_ms'] or 99) for c in cases)])
    stats['en'] = [min(c['t_3v0_en_ms'] for c in cases), max(c['t_3v0_en_ms'] for c in cases)]
    json.dump(stats, open(OUT / 'stats.json', 'w'), indent=1)
    for k, v in stats.items():
        print(k, v)
