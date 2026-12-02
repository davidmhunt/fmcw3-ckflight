"""Room and routes for the chosen set of rx1-05 (the user, 2026-12-01), on the real footprints. Read only.

Run: ./run --native python3 analysis/15_rx1_powerup/chosen_space.py [--board PCB] [--pair-only]
(--pair-only: only the U50 + U51 at once sweep, place_edge_pair.csv; the full run also does it after the sweep)

Parts (KiCad library footprints and courtyards, as fix_space.py after 2ad356d):
- SUP1  TPS3808G09DBVR, SOT-23-6 (ti-tps3808-datasheet p.4 Fig 5-1: 1 RESET, 2 GND, 3 MR, 4 CT, 5 SENSE,
        6 VDD). RESET to the U23 EN node, SENSE on /1V0, VDD on /3V8, GND; MR and CT open. Searched twice,
        as alternatives (they do not block each other): bottom side within 12 mm of U23 pin 6 (the old
        spot of place_fix.csv) and top side within 30 mm of U23 pin 6. The EN and SENSE lines are DC.
- D_VIN BAT54C,215 (nexperia-bat54-datasheet p.1 Table 2: 1 A1, 2 A2, 3 K1/K2 common cathode), SOT-23:
        anodes on VIN+ and VIN-, cathode on 3V0 at the AVDD decoupling.
- D_CLK BAT54C: anodes on CLK and PDWN, cathode on 3V0.
- R_CLK 680 ohm 0402, CLK node to GND, at the CLK pin.
The AD9237 is not on kicad-1rx/ until rx1-03 (U8 is still the LTC2292), so its pins are taken at the
LTC2292 pads and the nets of the same signals: VIN+ and VIN- at R97 / R99 pad 1 (the pin side), CLK
at R15 pad 1 (net /ADC_CLK), PDWN at U8 pad 59, the 3V0 decoupling at C24, C27, C223, C224, C222,
C249. The real pins sit within a few mm of those (the AD9237 is a 5 x 5 mm LFCSP-32 at the same centre).

Grid (rx1-05 review fix): the supervisors U50 and U51 (SUP1_*, U51_*, both sweeps) are searched on one
board-fixed 0.05 mm grid (x and y multiples of 0.05 mm from the board origin, SUP_GRID), the same points for
both parts; the grid anchored at each part's own pad (0.1 mm) stepped over spots whose window at the edge is
about 0.05 mm wide (U51 at 97.95, 69.009). The other parts (R_CLK, D_CLK, D_VIN) keep the 0.1 mm grid
anchored at their pad, so their rows do not move.
Sweeps: --edge-only (place_edge.csv), --pair-only (place_edge_pair.csv, both orders at every ext), --exts and
--out-dir split a sweep over processes.
A part is placed on the grid point nearest its anchor, four orientations, every pad at least 1.0 mm inside
the board outline (EDGE_CL), pads plus 0.15 mm clear of
every pad, track, via and keepout, courtyard clear of every courtyard on its side (fix_space.py and
place_space.py); each pad is then routed with the grid router of analysis/11_board_1rx/route_space.py
(trace 0.15 mm, clearance 0.15 mm, cost length + 2 mm per via; each pad routed on its own, the
routes of one part do not block each other). For SUP1 the candidate spots are taken in order of
distance (at least 2 mm apart) until all four pads route; the nearest spot and the first spot that
routes are both reported. Writes place_chosen.csv (one row per pad) and route_chosen.csv.
"""
import argparse
import csv
import math
import os
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', '11_board_1rx'))
import fix_space as fs  # noqa: E402
import place_space as ps  # noqa: E402
import route_space as rs  # noqa: E402

mm = pcbnew.ToMM
OUT_PLACE = os.path.join(HERE, 'place_chosen.csv')
OUT_ROUTE = os.path.join(HERE, 'route_chosen.csv')
PNG_DIR = os.path.join(HERE, 'build')
MAX_TRY = 8
SPACING = 2.0
EDGE_CL = 1.0  # mm, pad to board outline (the grid router keeps 0.5 mm from the outline; this is the part's own)
DECOUPLING = ['C24', 'C27', 'C223', 'C224', 'C222', 'C249']
SOT = 'Package_TO_SOT_SMD'
SUP_GRID = 0.05  # mm, board-fixed grid of the supervisor searches (U50, U51)


def sot6(first='OUT'):
    return fs.sot23_5({'1': first, '2': 'GND', '5': 'SENSE', '6': 'VDD'}, SOT, 'SOT-23-6'), \
        fs.lib_court(SOT, 'SOT-23-6')


def sot3(roles):
    return fs.sot23_5(roles, SOT, 'SOT-23'), fs.lib_court(SOT, 'SOT-23')


def pad_xy(b, ref, num):
    fp = b.FindFootprintByReference(ref)
    p = [p for p in fp.Pads() if p.GetNumber() == num][0]
    return mm(p.GetPosition().x), mm(p.GetPosition().y)


TOP_BAND = 75.0  # mm: outline points with y below this are the top edge and its two corner arcs


def outline_segments(b, ext=0.0):
    """Segments (mm) of the board outline, the largest one, as board_geom.py reads it. With ext > 0 the top
    edge (KiCad y grows downward, so the top edge is the minimum y, today the line y = 66.8 mm) and its two
    corner arcs are moved up by ext mm in the computed outline only; the board file is not changed."""
    poly = pcbnew.SHAPE_POLY_SET()
    b.GetBoardPolygonOutlines(poly, True)
    best = []
    for i in range(poly.OutlineCount()):
        o = poly.Outline(i)
        pts = [(mm(o.CPoint(j).x), mm(o.CPoint(j).y)) for j in range(o.PointCount())]
        if len(pts) > len(best):
            best = pts
    best = [(x, y - ext) if y < TOP_BAND else (x, y) for x, y in best]
    return list(zip(best, best[1:] + best[:1])), best


def _seg_dist(px, py, a, b_):
    dx, dy = b_[0] - a[0], b_[1] - a[1]
    t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((px - a[0]) * dx + (py - a[1]) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (a[0] + t * dx), py - (a[1] + t * dy))


def edge_clear(segs, outline, pp, edge_cl=None):
    """True when every pad (corners and edge midpoints) is inside the outline and at least edge_cl mm from it."""
    edge_cl = EDGE_CL if edge_cl is None else edge_cl
    for _, _, px, py, w, h in pp:
        for sx in (-1, 0, 1):
            for sy in (-1, 0, 1):
                x, y = px + sx * w / 2, py + sy * h / 2
                if min(_seg_dist(x, y, a, c) for a, c in segs) < edge_cl or not _inside(x, y, outline):
                    return False
    return True


def _inside(x, y, poly):
    n, c = len(poly), False
    for i in range(n):
        (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    return c


def court_clear(segs, outline, cy, edge_cl):
    """True when the courtyard rectangle cy is inside the outline and at least edge_cl mm from it."""
    x0, y0, x1, y1 = cy
    for x in (x0, (x0 + x1) / 2, x1):
        for y in (y0, (y0 + y1) / 2, y1):
            if min(_seg_dist(x, y, a, c) for a, c in segs) < edge_cl or not _inside(x, y, outline):
                return False
    return True


def candidates(b, g, obs, zones, courts, limit, spacing=SPACING):
    """Free placements of part g in order of distance from its anchor, thinned to `spacing` mm.
    Every pad stays EDGE_CL mm inside the board outline (rx1-05 review: the first search ignored it)."""
    segs, outline = outline_segments(b, g.get('ext', 0.0))
    edge_cl = g.get('edge_cl', EDGE_CL)
    ax, ay = pad_xy(b, *g['anchor'])
    if g.get('grid'):
        # board-fixed grid (rx1-05 review fix): x and y are multiples of g['grid'] mm from the board origin, the
        # same points for every part, so two supervisors with different anchors see the same spots. The grid
        # anchored at each part's own pad stepped over windows only ~0.05 mm wide at the board edge.
        st, r = g['grid'], g['radius']
        k0x, k1x = math.ceil((ax - r) / st), math.floor((ax + r) / st)
        k0y, k1y = math.ceil((ay - r) / st), math.floor((ay + r) / st)
        grid = sorted((math.hypot(kx * st - ax, ky * st - ay), kx * st - ax, ky * st - ay)
                      for kx in range(k0x, k1x + 1) for ky in range(k0y, k1y + 1)
                      if math.hypot(kx * st - ax, ky * st - ay) <= r)
        nd = 2
    else:
        n = int(g['radius'] * 10)
        grid = sorted(((math.hypot(ix, iy) * 0.1, ix * 0.1, iy * 0.1) for ix in range(-n, n + 1)
                       for iy in range(-n, n + 1) if math.hypot(ix, iy) * 0.1 <= g['radius']))
        nd = 1
    out = []
    for side in g['sides']:
        got = []
        for d, ix, iy in grid:
            x, y = ax + ix, ay + iy
            if any(math.hypot(x - c[2], y - c[3]) < spacing for c in got):
                continue
            for rot in (0, 90, 180, 270):
                pp = fs.place(g['pads'], x, y, rot, side)
                rects = [(px - w / 2 - ps.CL, py - h / 2 - ps.CL, px + w / 2 + ps.CL, py + h / 2 + ps.CL)
                         for _, _, px, py, w, h in pp]
                body = (min(r[0] for r in rects), min(r[1] for r in rects),
                        max(r[2] for r in rects), max(r[3] for r in rects))
                cy = fs.place_court(g['court'], x, y, rot, side)
                if any(ps.hit(cy, c) for c in courts[side]):
                    continue
                if not edge_clear(segs, outline, pp, edge_cl):
                    continue
                if 'court_cl' in g and not court_clear(segs, outline, cy, g['court_cl']):
                    continue
                if ps.free(body, side, obs, zones) and all(ps.free(r, side, obs, zones) for r in rects):
                    got.append((d, side, round(x, nd), round(y, nd), rot, body, pp, cy))
                    break
            if len(got) >= limit:
                break
        out += got
    return out


def route_pads(b, g, cand, png_stem=None):
    """Route every connected pad of a placed part; returns the rows and whether all pads routed."""
    d, side, x, y, rot, body, pp, cy = cand
    rows, ok = [], True
    for role, num, px, py, w, h in pp:
        conn = g['conn'].get(role)
        if conn is None:
            continue
        ch = dict(conn)
        ch.update(at=(px, py, side), ref=g['part'], pad=role, old=ch.get('old', ''))
        r = rs.route(b, ch)
        ok &= r['found']
        rows.append(dict(part=g['part'], pad=num, role=role, side=side, x=round(px, 2), y=round(py, 2),
                         target=conn.get('new') or '.'.join(conn['to_pad']), found=r['found'],
                         length_mm=r.get('length_mm', ''), straight_mm=r.get('straight_mm', ''),
                         vias=r.get('vias', ''), layers=r.get('layers', ''), note=r.get('why', '')))
        if r['found'] and png_stem:
            os.makedirs(PNG_DIR, exist_ok=True)
            rs.plot(r, '%s pad %s %s' % (g['part'], num, role), os.path.join(PNG_DIR, '%s_%s.png' % (png_stem, role)))
    return rows, ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--board', default='kicad-1rx/fmcw3_1rx.kicad_pcb')
    ap.add_argument('--skip', default='', help='part names to skip (quick iteration; the CSVs then lack them)')
    ap.add_argument('--sweep-only', action='store_true', help='only the top-edge sweep (place_edge.csv); leaves the other CSVs')
    ap.add_argument('--no-sweep', action='store_true', help='skip the top-edge sweep')
    ap.add_argument('--pair-only', action='store_true', help='only the U50 + U51 together sweep (place_edge_pair.csv)')
    ap.add_argument('--edge-only', action='store_true', help='only the one-supervisor top-edge sweep (place_edge.csv)')
    ap.add_argument('--exts', default='0,1,2,3', help='top-edge extensions (mm) of the sweeps, to split a run over processes')
    ap.add_argument('--out-dir', default=HERE, help='where the sweep CSVs are written (default: next to this file)')
    a = ap.parse_args()
    a.sweep_only = a.sweep_only or a.pair_only or a.edge_only
    exts = tuple(int(e) for e in a.exts.split(','))
    b = pcbnew.LoadBoard(a.board)
    obs, zones = ps.obstacles(b)
    courts = fs.courtyards(b)
    import csv as _csv
    with open('analysis/11_board_1rx/place_space.csv') as fh:  # R993 / R996 spots stay blocked
        for r in _csv.DictReader(fh):
            if r['found'] != 'True':
                continue
            s = 'F' if r['side'] == 'top' else 'B'
            x, y, rot = float(r['x']), float(r['y']), int(r['rot'])
            hx, hy = ((0.9 + 0.4) / 2, 0.3) if rot == 0 else (0.3, (0.9 + 0.4) / 2)
            obs[s].append((x - hx - ps.CL, y - hy - ps.CL, x + hx + ps.CL, y + hy + ps.CL))
            courts[s].append(fs.place_court(fs.two_pad_court(0.4, 0.6, 0.9), x, y, rot, s))

    pads6, court6 = sot6()
    padsA, courtA = sot3({'1': 'VINP', '2': 'VINN', '3': '3V0'})
    padsB, courtB = sot3({'1': 'CLK', '2': 'PDWN', '3': '3V0'})
    v3v0 = dict(new='/fpga/adc/3V0', reach=12.0)
    # PDWN: the stub from U8 pad 59 to the via at (146.07, 95.13) is the pin side once rx1-03 puts R992
    # in that line; pad 59 itself is boxed in by its neighbours, so the stub copper is the target.
    sup_conn = {'OUT': dict(to_pad=('U23', '6'), cut=('U23', '6', '/3V8')),
                'SENSE': dict(new='/1V0', reach=45.0),
                'VDD': dict(new='/3V8', reach=45.0),
                'GND': dict(new='GND', reach=15.0)}
    # F1d, U51 TPS3808G18DBVR (same SOT-23-6 pinout): RESET on the U25 EN node (Net-(U23-PG): R104.2, U23.5, U25.5),
    # SENSE on 1V8, VDD on 3V8, GND; MR and CT open
    pads51, court51 = sot6('RESET')
    u51_conn = {'RESET': dict(new='Net-(U23-PG)', reach=45.0),
                'SENSE': dict(new='/1V8', reach=45.0),
                'VDD': dict(new='/3V8', reach=45.0),
                'GND': dict(new='GND', reach=15.0)}
    # placed one after another, each blocking the next (SUP1 spots are alternatives: not blocking)
    parts = [
        dict(part='R_CLK', what='680 ohm 0402, CLK node to GND (F3a)', anchor=('R15', '1'), radius=8.0,
             sides='FB', pads=fs.two_pad(0.4, 0.6, 0.9, ('CLK', 'GND')), court=fs.two_pad_court(0.4, 0.6, 0.9),
             conn={'CLK': dict(new='/ADC_CLK', reach=10.0), 'GND': dict(new='GND', reach=10.0)}, block=True),
        dict(part='D_CLK', what='BAT54C: anodes CLK, PDWN; cathode 3V0 (F4e)', anchor=('U8', '8'), radius=10.0,
             sides='FB', pads=padsB, court=courtB,
             conn={'CLK': dict(new='/ADC_CLK', reach=10.0), 'PDWN': dict(new='/fpga/ADC_SHDN1', reach=7.0), '3V0': v3v0},
             block=True),
        dict(part='D_VIN', what='BAT54C: anodes VIN+, VIN-; cathode 3V0 (F4e)', anchor=('R97', '1'), radius=10.0,
             sides='FB', pads=padsA, court=courtA,
             conn={'VINP': dict(new='Net-(U8-AINA+)', reach=10.0), 'VINN': dict(new='Net-(U8-AINA-)', reach=10.0),
                   '3V0': v3v0}, block=True),
        dict(part='SUP1_bottom', what='TPS3808G09 SOT-23-6, bottom side within 12 mm of U23.6', anchor=('U23', '6'),
             radius=12.0, sides='B', pads=pads6, court=court6, conn=sup_conn, block=False, grid=SUP_GRID),
        dict(part='SUP1_top', what='TPS3808G09 SOT-23-6, top side within 30 mm of U23.6', anchor=('U23', '6'),
             radius=30.0, sides='F', pads=pads6, court=court6, conn=sup_conn, block=False, grid=SUP_GRID),
        dict(part='SUP1_top_edge05', what='TPS3808G09 SOT-23-6, top side within 30 mm of U23.6, pads 0.5 mm from the edge',
             anchor=('U23', '6'), radius=30.0, sides='F', pads=pads6, court=court6, conn=sup_conn, block=False,
             edge_cl=0.5, grid=SUP_GRID),
        dict(part='U51_bottom', what='F1d TPS3808G18 SOT-23-6, bottom side within 12 mm of U25.5', anchor=('U25', '5'),
             radius=12.0, sides='B', pads=pads51, court=court51, conn=u51_conn, block=False,
             grid=SUP_GRID),
        dict(part='U51_top', what='F1d TPS3808G18 SOT-23-6, top side within 30 mm of U25.5', anchor=('U25', '5'),
             radius=30.0, sides='F', pads=pads51, court=court51, conn=u51_conn, block=False,
             grid=SUP_GRID),
        dict(part='U51_top_edge05', what='F1d TPS3808G18 SOT-23-6, top side within 30 mm of U25.5, pads 0.5 mm from the edge',
             anchor=('U25', '5'), radius=30.0, sides='F', pads=pads51, court=court51, conn=u51_conn, block=False,
             edge_cl=0.5, grid=SUP_GRID),
    ]
    prow, rrow = [], []
    for g in parts:
        if g['part'] in a.skip.split(',') or (a.sweep_only and not g['block']):
            continue
        cands = candidates(b, g, obs, zones, courts, MAX_TRY)
        if not cands:
            print('no room', g['part'])
            prow.append(dict(part=g['part'], what=g['what'], found=False, anchor='.'.join(g['anchor'])))
            continue
        tried, first, nearest = [], None, None
        for i, c in enumerate(cands):
            rows, ok = route_pads(b, g, c)
            tried.append((c, rows, ok))
            print(g['part'], 'spot', i, c[1], c[2], c[3], 'rot', c[4], 'at %.1f mm' % c[0], 'routes ok' if ok else 'a pad fails')
            if i == 0:
                nearest = (c, rows, ok)
            if ok:
                first = (c, rows, ok)
                break
        pick = first or nearest
        c, rows, ok = pick
        route_pads(b, g, c, png_stem=g['part'].lower())  # figures for the reported spot
        d, side, x, y, rot, body, pp, cy = c
        if g['block']:
            obs[side].append(body)
            courts[side].append(cy)
        for role, num, px, py, w, h in pp:
            if role in g['conn']:
                prow.append(dict(part=g['part'], what=g['what'], role=role, pad=num, found=True,
                                 anchor='.'.join(g['anchor']), side=side, x=round(px, 2), y=round(py, 2),
                                 part_x=x, part_y=y, rot=rot, dist_from_anchor_mm=round(d, 1),
                                 spot='first routable' if first else 'nearest (no spot routes)',
                                 spots_tried=len(tried), nearest_routes=tried[0][2]))
        for r in rows:
            r.update(part_x=x, part_y=y, rot=rot, dist_from_anchor_mm=round(d, 1),
                     all_pads_route=ok, spots_tried=len(tried))
            rrow.append(r)
        if tried[0][0] is not c:
            # the nearest spot too, so the report can say why it was passed over
            c0, rows0, ok0 = tried[0]
            for r in rows0:
                rrow.append(dict(r, part=g['part'] + ' (nearest spot)', part_x=c0[2], part_y=c0[3], rot=c0[4],
                                 dist_from_anchor_mm=round(c0[0], 1), all_pads_route=ok0, spots_tried=len(tried)))
        if g['part'].startswith('D_'):
            k = [r for r in pp if r[0] == '3V0'][0]
            near = min(((math.hypot(k[2] - pad_xy(b, ref, n)[0], k[3] - pad_xy(b, ref, n)[1]), ref)
                        for ref in DECOUPLING for n in ('1', '2')
                        if b.FindFootprintByReference(ref).FindPadByNumber(n).GetNetname() == '/fpga/adc/3V0'))
            print('  cathode to nearest AVDD decoupling pad: %.1f mm (%s)' % near)
            for r in prow:
                if r.get('part') == g['part'] and r.get('role') == '3V0':
                    r['cathode_to_decoupling_mm'] = round(near[0], 1)
                    r['decoupling_cap'] = near[1]
    keys = ['part', 'what', 'role', 'pad', 'found', 'anchor', 'side', 'x', 'y', 'part_x', 'part_y', 'rot',
            'dist_from_anchor_mm', 'spot', 'spots_tried', 'nearest_routes', 'cathode_to_decoupling_mm',
            'decoupling_cap']
    if not a.sweep_only:
        with open(OUT_PLACE, 'w', newline='') as fh:
            w = csv.DictWriter(fh, fieldnames=keys)
            w.writeheader()
            w.writerows(prow)
        rkeys = ['part', 'pad', 'role', 'side', 'x', 'y', 'target', 'found', 'length_mm', 'straight_mm', 'vias',
                 'layers', 'note', 'part_x', 'part_y', 'rot', 'dist_from_anchor_mm', 'all_pads_route', 'spots_tried']
        with open(OUT_ROUTE, 'w', newline='') as fh:
            w = csv.DictWriter(fh, fieldnames=rkeys)
            w.writeheader()
            w.writerows(rrow)
    sups = [('U50', 'TPS3808G09 on 1V0, RESET on the U23 EN node', ('U23', '6'), pads6, court6, sup_conn),
            ('U51', 'TPS3808G18 on 1V8, RESET on the U25 EN node', ('U25', '5'), pads51, court51, u51_conn)]
    if a.pair_only:
        pair_sweep(b, obs, zones, courts, sups, exts, a.out_dir)
    elif a.edge_only:
        sweep(b, obs, zones, courts, sups, exts, a.out_dir)
    elif not a.no_sweep:
        sweep(b, obs, zones, courts, sups, exts, a.out_dir)
        pair_sweep(b, obs, zones, courts, sups, exts, a.out_dir)


OUT_PAIR = os.path.join(HERE, 'place_edge_pair.csv')


def pair_sweep(b, obs, zones, courts, sups, exts=(0, 1, 2, 3), out_dir=HERE):
    """Both top-side supervisors at once: U50 takes its first routable spot, its body and courtyard then block
    the search for U51, and the reverse order too (both orders at every ext), at top edge +0, 1, 2 and 3 mm. Writes
    place_edge_pair.csv, one row per placed part and order tried."""
    old_top = min(y for _, y in outline_segments(b)[1])
    rows = []
    for ext in exts:
        eb = ExtBoard(b, ext)
        gs = []
        for ref, what, anchor, pads, court, conn in sups:
            gs.append(dict(part=ref, what=what, anchor=anchor, radius=30.0, sides='F', pads=pads, court=court,
                           conn=conn, block=False, edge_cl=SWEEP_EDGE, court_cl=SWEEP_EDGE, ext=float(ext),
                           grid=SUP_GRID))
        for order in ((0, 1), (1, 0)):
            ob = {s: list(v) for s, v in obs.items()}
            co = {s: list(v) for s, v in courts.items()}
            placed = []
            for k in order:
                g = gs[k]
                first = None
                for c in candidates(b, g, ob, zones, co, SWEEP_TRY):
                    r, ok = route_pads(eb, g, c)
                    if ok:
                        first = (c, r)
                        break
                if first is None:
                    placed.append((g['part'], None, None))
                    break
                c, r = first
                ob[c[1]].append(c[5])
                co[c[1]].append(c[7])
                placed.append((g['part'], c, r))
            print('pair ext', ext, 'order', [g['part'] for g in (gs[order[0]], gs[order[1]])],
                  [(p, None if c is None else (c[2], c[3], c[4], round(c[0], 1))) for p, c, _ in placed])
            for pos, (ref, c, r) in enumerate(placed):
                base = dict(ext_mm=ext, top_edge_y=round(old_top - ext, 2), order='%s then %s' % tuple(
                    gs[k]['part'] for k in order), part=ref, position=pos + 1)
                if c is None:
                    rows.append(dict(base, found=False))
                    continue
                d, side, x, y, rot, body, pp, cy = c
                rows.append(dict(base, found=True, part_x=x, part_y=y, rot=rot, dist_from_anchor_mm=round(d, 1),
                                 length_mm='; '.join('%s %s' % (q['role'], q['length_mm']) for q in r),
                                 vias=sum(int(q['vias'] or 0) for q in r)))
    keys = ['ext_mm', 'top_edge_y', 'order', 'part', 'position', 'found', 'part_x', 'part_y', 'rot',
            'dist_from_anchor_mm', 'length_mm', 'vias']
    with open(os.path.join(out_dir, os.path.basename(OUT_PAIR)), 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


class ExtBoard:
    """Read-only view of a board whose top edge is ext mm higher (router window only; the file is not touched)."""

    def __init__(self, b, ext):
        self._b, self._ext = b, ext

    def __getattr__(self, k):
        return getattr(self._b, k)

    def GetBoardEdgesBoundingBox(self):
        k = self._b.GetBoardEdgesBoundingBox()
        d = pcbnew.FromMM(self._ext)
        return pcbnew.BOX2I(pcbnew.VECTOR2I(k.GetLeft(), k.GetTop() - d), pcbnew.VECTOR2I(k.GetWidth(), k.GetHeight() + d))


SWEEP_TRY = 12
SWEEP_EDGE = 0.3  # mm, pads and courtyard inside Edge.Cuts
OUT_EDGE = os.path.join(HERE, 'place_edge.csv')


def sweep(b, obs, zones, courts, sups, exts=(0, 1, 2, 3), out_dir=HERE):
    """Top-side supervisor spots (30 mm from the anchor) with pads and courtyard at least SWEEP_EDGE mm inside
    Edge.Cuts, on today's outline and with the top edge (minimum y) moved up 1, 2 and 3 mm. U50 and U51 are
    searched on their own (alternatives, not blocking each other). Writes place_edge.csv, one row per pad."""
    old_top = min(y for _, y in outline_segments(b)[1])
    rows = []
    for ext in exts:
        eb = ExtBoard(b, ext)
        for ref, what, anchor, pads, court, conn in sups:
            g = dict(part=ref, what=what, anchor=anchor, radius=30.0, sides='F', pads=pads, court=court, conn=conn,
                     block=False, edge_cl=SWEEP_EDGE, court_cl=SWEEP_EDGE, ext=float(ext), grid=SUP_GRID)
            cands = candidates(b, g, obs, zones, courts, SWEEP_TRY)
            base = dict(part=ref, what=what, ext_mm=ext, anchor='.'.join(anchor), top_edge_y=round(old_top - ext, 2))
            if not cands:
                print('sweep', ref, 'ext', ext, 'no room')
                rows.append(dict(base, found=False, result='no free spot'))
                continue
            tried, first = [], None
            for i, c in enumerate(cands):
                r, ok = route_pads(eb, g, c)
                tried.append((c, r, ok))
                print('sweep', ref, 'ext', ext, 'spot', i, c[2], c[3], 'rot', c[4], 'at %.1f mm' % c[0],
                      'routes ok' if ok else 'a pad fails')
                if ok:
                    first = tried[-1]
                    break
            c, r, ok = first or tried[0]
            d, side, x, y, rot, body, pp, cy = c
            for rr in r:
                rows.append(dict(base, found=True, result='first routable spot' if first else 'nearest spot, a pad fails',
                                 all_pads_route=ok, spots_tried=len(tried), part_x=x, part_y=y, rot=rot,
                                 dist_from_anchor_mm=round(d, 1), in_extension=min(p[3] - p[5] / 2 for p in pp) < old_top,
                                 pad_edge_min_mm=round(min(min(_seg_dist(p[2] + sx * p[4] / 2, p[3] + sy * p[5] / 2, s0, s1)
                                                               for s0, s1 in outline_segments(b, ext)[0])
                                                           for p in pp for sx in (-1, 1) for sy in (-1, 1)), 2),
                                 **{k: rr[k] for k in ('pad', 'role', 'side', 'x', 'y', 'target', 'length_mm', 'straight_mm',
                                                       'vias', 'layers', 'note')}))
    keys = ['part', 'what', 'ext_mm', 'top_edge_y', 'found', 'result', 'anchor', 'all_pads_route', 'spots_tried',
            'part_x', 'part_y', 'rot', 'dist_from_anchor_mm', 'in_extension', 'pad_edge_min_mm', 'pad', 'role', 'side',
            'x', 'y', 'target', 'length_mm', 'straight_mm', 'vias', 'layers', 'note']
    with open(os.path.join(out_dir, os.path.basename(OUT_EDGE)), 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


if __name__ == '__main__':
    main()
