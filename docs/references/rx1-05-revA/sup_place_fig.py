"""Mockup figure: where the F1c supervisor (TPS3808G09, SOT-23-6) goes on the 1-RX board.
Position from analysis/15_rx1_powerup/place_fix.csv (rx1-05 fix_space.py, bottom side), pads redrawn as SOT-23-6.

    ./run --native python3 docs/references/rx1-05-revA/sup_place_fig.py
"""
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "par-13-revA"))
import revA_figs as F  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

plt, pcbnew = F.plt, F.pcbnew
REPO = F.REPO
OUT = REPO / 'reports/temp/rx1_power_build'
BOARD1 = REPO / 'kicad-1rx/fmcw3_1rx.kicad_pcb'

rows = [r for r in csv.DictReader(open(REPO / 'analysis/15_rx1_powerup/place_fix.csv')) if r['part'] == 'SUP1']
cx, cy = float(rows[0]['part_x']), float(rows[0]['part_y'])
# SOT-23-6 (DBV) in the orientation fix_space used: pins 1-3 along +y, pin 1 at +x
PADS = {1: ('RESET -> U23 EN', 0.95, 1.1), 2: ('GND', 0.0, 1.1), 3: ('MR (open)', -0.95, 1.1),
        4: ('CT', -0.95, -1.1), 5: ('SENSE <- 1V0', 0.0, -1.1), 6: ('VDD <- 3V8', 0.95, -1.1)}

b = pcbnew.LoadBoard(str(BOARD1))
fig, (a1, a2) = plt.subplots(1, 2, figsize=(13.0, 5.6), gridspec_kw=dict(width_ratios=[1.35, 1]))
F.draw_board(a1, b, ['U23', 'U17'], labels=True)
a1.add_patch(Rectangle((cx - 2, cy - 2), 4, 4, fill=False, ec='#1565c0', lw=2))
a1.annotate('TPS3808G09 (bottom side)', xy=(cx + 2, cy), xytext=(cx + 18, cy + 14), color='#1565c0', fontsize=11,
            fontweight='bold', arrowprops=dict(arrowstyle='-', color='#1565c0', lw=1.4),
            bbox=dict(boxstyle='round,pad=0.2', fc='white', ec='#1565c0'))
a1.set_title('1-RX board, top view (bottom-side pads pale); U23 and U17 in red', fontsize=11, color='#333333')
half = 9
F.draw_board(a2, b, ['U23'], (cx - half, cx + half * 1.2), (cy - half, cy + half * 0.9), labels=False,
             ref_labels=True)
a2.add_patch(Rectangle((cx - 0.8, cy - 1.45), 1.6, 2.9, fc='#bbdefb', ec='#1565c0', lw=1.5, zorder=8, alpha=0.9))
for n, (lab, dx, dy) in PADS.items():
    a2.add_patch(Rectangle((cx + dx - 0.3, cy + dy - 0.5), 0.6, 1.0, fc='#1565c0', ec='none', zorder=9))
    a2.text(cx + dx, cy + dy + (0.75 if dy > 0 else -0.75), str(n), ha='center', va='center', fontsize=8,
            color='#0d47a1', zorder=10, fontweight='bold')
a2.text(0.02, 0.03, '\n'.join(f'{n}  {lab}' for n, (lab, _, _) in PADS.items()), fontsize=9, transform=a2.transAxes,
        color='#0d47a1', va='bottom', zorder=10, bbox=dict(boxstyle='round,pad=0.3', fc='white', ec='#1565c0'))
a2.set_title(f'Close-up: SOT-23-6 at ({cx}, {cy}) mm, bottom side,\n7.7 mm from U23 EN (pin 6)', fontsize=11,
             color='#333333')
fig.tight_layout()
fig.savefig(OUT / 'sup_place.png', dpi=200)
print('wrote', OUT / 'sup_place.png')
