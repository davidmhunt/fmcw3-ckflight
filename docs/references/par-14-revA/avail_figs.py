"""Figures and data for parts_availability_ppt_revA (mockup). Writes reports/temp/avail_build/.

Run from the repo root:  ./run --native python3 -I docs/references/par-14-revA/avail_figs.py SNAPSHOT_DIR [PREVIOUS_DIR]
SNAPSHOT_DIR is a parts/availability_report.py output folder (lines.csv, summary.json).
"""
import csv
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
OUT = REPO / 'reports/temp/avail_build'
OUT.mkdir(parents=True, exist_ok=True)
NAVY, GREY = '#012169', '#8a8f98'
plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 11, 'axes.edgecolor': '#999999',
                     'axes.spines.top': False, 'axes.spines.right': False})

# Plain-language status, worst first. Colour pairs match the deck.
STATUS = {
    'Cannot build 3': '#c62828',
    'No spare': '#ef6c00',
    'Low margin': '#f9a825',
    'No stock data': '#7e57c2',
    'In stock': '#2e7d32',
}
BOUGHT = {'jlc-stock': 'JLC stock', 'jlc-library': 'JLC stock (pre-bought)', 'jlc-sourcing': 'JLC global sourcing',
          'hand-solder': 'DigiKey, hand-solder'}
BOARD = {'2rx': '2-RX', '1rx': '1-RX'}

# What par-13 step 2 records (the user bought 3 LT6232CGN on 2026-11-30, parts/inventory.csv): until
# final_parts.csv says so, the snapshot still treats 2-RX U45 as plain JLC stock.
OVERRIDE = {('2rx', 'U45'): {'route': 'jlc-library', 'inventory': '3', 'inventory_used': '3'}}


def num(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def load(folder):
    rows = []
    for r in csv.DictReader(open(Path(folder) / 'lines.csv')):
        if r['status'] == 'no part':
            continue
        r.update(OVERRIDE.get((r['board'], r['refs']), {}))
        r['per_board'], r['boards'], r['need'] = num(r['per_board']), num(r['boards']), num(r['need'])
        r['build'] = r['per_board'] * r['boards']
        inv = num(r['inventory_used']) or 0
        if r['route'] in ('jlc-sourcing', 'hand-solder'):
            r['stock'] = num(r['dk_stock'])
            r['where'] = 'DigiKey'
        else:
            jlc = num(r['jlc_stock'])
            r['stock'] = None if jlc is None and not inv else (jlc or 0) + inv
            r['where'] = 'bought + JLC' if inv else 'JLC'
        r['bought_qty'] = inv
        s = r['stock']
        if s is None:
            r['state'] = 'No stock data'
        elif s < r['build']:
            r['state'] = 'Cannot build 3'
        elif s < r['need']:
            r['state'] = 'No spare'
        elif s - r['need'] < 3 * r['need']:
            r['state'] = 'Low margin'
        else:
            r['state'] = 'In stock'
        r['ratio'] = None if s is None else s / r['need']
        r['how'] = BOUGHT.get(r['route'], r['route'])
        rows.append(r)
    return rows


def margin_chart(rows, out):
    """Every line: stock divided by need, sorted, one panel per board. Log scale."""
    fig, axes = plt.subplots(2, 1, figsize=(12.5, 6.2), sharey=True)
    for ax, b in zip(axes, ('2rx', '1rx')):
        rs = sorted([r for r in rows if r['board'] == b and r['ratio'] is not None], key=lambda r: r['ratio'])
        xs = range(len(rs))
        base = 0.1
        ax.bar(xs, [max(r['ratio'], 0.15) - base for r in rs], bottom=base, color=[STATUS[r['state']] for r in rs],
               width=0.8)
        ax.set_yscale('log')
        ax.set_ylim(base, 3e7)
        ax.axhline(1, color='#333333', lw=1)
        ax.axhline(4, color='#333333', lw=0.8, ls='--')
        ax.text(len(rs) + 0.5, 1, ' need', va='center', fontsize=9)
        ax.text(len(rs) + 0.5, 4, ' 4 x need', va='bottom', fontsize=9)
        low = [(i, r) for i, r in enumerate(rs) if r['state'] != 'In stock' or r['ratio'] < 5]
        for k, (i, r) in enumerate(low):
            lab = f"{r['refs'].replace(';', ', ')} ({r['ratio']:.1f} x)"
            ax.annotate(lab, (i, max(r['ratio'], 0.15)), xytext=(4 + 16 * k, 2e5),
                        fontsize=9.5, color=STATUS[r['state']], fontweight='bold',
                        arrowprops=dict(arrowstyle='-', color=STATUS[r['state']], lw=0.9))
        ax.set_xlim(-1, len(rs) + 6)
        ax.set_xticks([])
        ax.set_ylabel('stock / need')
        n_bad = sum(r['state'] != 'In stock' for r in rs)
        ax.set_title(f"{BOARD[b]} board: {len(rs)} lines with stock data, {n_bad} below 4 x need",
                     fontsize=11, loc='left', color='#333333')
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in STATUS.values()]
    fig.legend(handles, STATUS.keys(), loc='upper right', ncol=5, frameon=False, fontsize=9.5)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(out, dpi=200)
    plt.close(fig)


def how_chart(rows, out):
    """How the lines on each board are bought (count of lines)."""
    order = list(BOUGHT.values())
    col = {'JLC stock': '#9ccc9c', 'JLC stock (pre-bought)': '#5a9e5a', 'JLC global sourcing': '#f0a868',
           'DigiKey, hand-solder': '#b48ad0'}
    fig, ax = plt.subplots(figsize=(6.2, 3.2))
    for i, b in enumerate(('2rx', '1rx')):
        left = 0
        for h in order:
            n = sum(r['board'] == b and r['how'] == h for r in rows)
            if n:
                ax.barh(i, n, left=left, color=col[h], edgecolor='white')
                ax.text(left + n / 2, i, str(n), ha='center', va='center', fontsize=10,
                        color='white' if h != 'JLC stock' else '#222222', fontweight='bold')
                left += n
    ax.set_yticks([0, 1], ['2-RX', '1-RX'])
    ax.invert_yaxis()
    ax.set_xlabel('parts lines')
    handles = [plt.Rectangle((0, 0), 1, 1, color=col[h]) for h in order]
    ax.legend(handles, order, loc='upper center', bbox_to_anchor=(0.5, -0.32), ncol=2, frameon=False, fontsize=9)
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)


def stock_bar(r, out):
    """Need (build + spares) against what is on hand or orderable, for one line."""
    fig, ax = plt.subplots(figsize=(5.6, 2.6))
    ax.barh(1, r['build'], color='#9fa8b8', label='3 boards')
    ax.barh(1, r['need'] - r['build'], left=r['build'], color='#d0d5dd', label='spares')
    ax.text(r['need'] + 0.1, 1, f" need {r['need']}", va='center', fontsize=10)
    inv = r['bought_qty']
    rest = (r['stock'] or 0) - inv
    if inv:
        ax.barh(0, inv, color='#5a9e5a', label='bought, in JLC library')
    if rest:
        ax.barh(0, rest, left=inv, color='#9ccc9c', label=f"{r['where'].split(' + ')[-1]} stock")
    ax.text((r['stock'] or 0) + 0.1, 0, f" have {r['stock'] if r['stock'] is not None else 'no data'}",
            va='center', fontsize=10, color=STATUS[r['state']], fontweight='bold')
    ax.axvline(r['build'], color='#333333', lw=1, ls=':')
    top = max(r['need'], r['stock'] or 0)
    ax.set_xlim(0, top * 1.35 + 1)
    ax.set_yticks([0, 1], ['have', 'need'])
    ax.set_xlabel('parts')
    ax.legend(loc='upper center', bbox_to_anchor=(0.5, -0.32), ncol=2, frameon=False, fontsize=9)
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)


def changes(rows, prev_rows):
    """Lines whose stock moved by at least 20 % or whose status changed since the previous snapshot."""
    old = {(r['board'], r['refs']): r for r in prev_rows}
    out = []
    for r in rows:
        o = old.get((r['board'], r['refs']))
        if not o or o['stock'] is None or r['stock'] is None:
            continue
        rel = (r['stock'] - o['stock']) / max(o['stock'], 1)
        if o['state'] != r['state'] or (abs(rel) >= 0.2 and min(o['stock'], r['stock']) < 100 * r['need']):
            out.append(dict(board=BOARD[r['board']], refs=r['refs'].replace(';', ', '), part=r['chosen_mpn'],
                            old=o['stock'], new=r['stock'], need=r['need'], old_state=o['state'], state=r['state']))
    out.sort(key=lambda c: (c['old_state'] == c['state'], c['new'] - c['old']))
    big = sum(1 for r in rows if (o := old.get((r['board'], r['refs']))) and o['stock'] and r['stock'] is not None
              and abs(r['stock'] - o['stock']) / o['stock'] >= 0.2) - len(out)
    return out, big


def change_chart(ch, out):
    ch = sorted(ch, key=lambda c: c['new'] / max(c['old'], 1))
    fig, ax = plt.subplots(figsize=(12.5, max(2.5, 0.36 * len(ch) + 1)))
    for i, c in enumerate(ch):
        up = c['new'] >= c['old']
        ax.annotate('', xy=(max(c['new'], 0.8), i), xytext=(max(c['old'], 0.8), i),
                    arrowprops=dict(arrowstyle='->', color='#2e7d32' if up else '#c62828', lw=1.8))
        ax.plot([c['need']], [i], marker='|', color='#333333', ms=12)
    ax.set_yticks(range(len(ch)), [f"{c['board']} {c['refs']}  {c['part'][:24]}" for c in ch], fontsize=9)
    ax.set_xscale('log')
    ax.set_xlabel('stock (log scale); black tick = need for 3 boards plus spares')
    ax.set_ylim(-0.6, len(ch) - 0.4)
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)


if __name__ == '__main__':
    snap = Path(sys.argv[1])
    rows = load(snap)
    prev = Path(sys.argv[2]) if len(sys.argv) > 2 else REPO / 'parts/out/availability/2026-11-25'
    prev_rows = load(prev)
    margin_chart(rows, OUT / 'margin_all.png')
    how_chart(rows, OUT / 'how_bought.png')
    for r in rows:
        if r['state'] != 'In stock':
            stock_bar(r, OUT / f"stock_{r['board']}_{r['refs'].replace(';', '_')}.png")
    ch, other_moves = changes(rows, prev_rows)
    if ch:
        change_chart(ch, OUT / 'changes.png')
    summ = json.load(open(snap / 'summary.json'))
    json.dump(dict(rows=rows, changes=ch, other_moves=other_moves, summary=summ, snapshot=str(snap), previous=str(prev),
                   previous_date=prev.name), open(OUT / 'data.json', 'w'), indent=1, default=str)
    print(len(rows), 'lines;', len(ch), 'changes;', {s: sum(r['state'] == s for r in rows) for s in STATUS})
