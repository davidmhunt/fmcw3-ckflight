#!/usr/bin/env python3
"""rf-02 step 4: impedance and loss of every RF segment, from the extract (step 1), the formulas (step 2) and
the stackups (step 3).

    ./run uv run python analysis/18_impedance/impedance.py

Reads `data/extract_2rx.json` and `data/extract_1rx.json` (run `extract.py` first), the two board files (to find
the next ground plane under a void), `stackups.yaml`, and, for the launch and via checks, `data/sim_geometry.json`,
`data/sim_launch.json` and `data/sim_via.json` when they exist (`sim_geometry.py`, `sim_launch.py`, `sim_via.py`;
the last two run in `fmcw3-sim`). Writes `data/impedance_<2rx|1rx>.csv` (one row per segment or piece of a
segment), `data/pad_necks_<2rx|1rx>.csv` and `data/impedance_summary.json` (per net, the flagged segments, the
pad necks, the checks and the recommendation). Deterministic, no timestamps. About 40 s.

How one segment is read, in order:
  1. Per side of the track the measured median gap to same-layer ground copper picks the model: grounded
     coplanar waveguide when the gap is below 0.25 mm (the gaps JLC's calculator treats as coupled; it gives
     the same width, 0.1494 mm, at 0.25, 0.30 and 0.50 mm, which is also its microstrip width within 0.002 mm),
     microstrip otherwise or when there is no ground in range. The segment's impedance is the mean of its two
     sides.
  2. JLC06161H-3313 reading (`z_jlc`, the one the fab-facing numbers use): zcalc on the track width plus the
     offset that makes zcalc agree with JLC's calculator rows (`stackups.crosscheck`: 0.034 mm for microstrip,
     0.064 mm for coplanar), so the 50 ohm rows of JLC are reproduced. At other impedances the offset is an
     extrapolation (flagged in the report); JLC's TDR coupon is the final check.
  3. `z_zcalc` is zcalc alone on the JLC stackup (no offset), `z_board_file` the same on the board file's
     KiCad-default stackup (Er 4.5, 0.1107 mm), for comparison; `z_jlc_min_gap` reads the nearest ground copper
     instead of the median.
  4. Reference plane: where the adjacent plane (In1 under F.Cu, In4 under B.Cu) is not ground copper under the
     strip, the segment is split there. The void pieces are read over the first further plane that is ground
     (kind "track", reference "plane k"), or are "via region" (inside a via's antipad: no plane around the
     barrel; judged by the via simulation, not by a formula) or "no plane".
  5. A segment drawn over a pad of its own net for 90 percent or more of its length is the pad (the SMA
     launch): the pad's width across the track is used, over L5 (L2 to L4 are void under it).
Loss: zcalc conductor plus dielectric loss at 5.8 GHz for the track as drawn on the JLC stackup (loss tangent
0.02, assumed, JLC publishes none). Length as a fraction of the guided wavelength from the effective
permittivity. A flag means outside target +-10 percent, or a reference that is not the adjacent plane; the
target is 50 ohm, or 25 ohm per leg on the balanced nets (the baluns' 50 ohm balanced ports and the mixer LO and
RF inputs). A flagged piece shorter than 0.01 wavelength is marked negligible (a stub of a few hundredths of a
millimetre at a pad end), not dropped.
"""
from __future__ import annotations

import csv
import json
import math
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))

import stackups  # noqa: E402
import zcalc  # noqa: E402

FREQ = 5.8e9
TOL = 0.10
GAP_MS = 0.25            # below this the same-layer ground is treated as coupled (coplanar model)
GAP_FLOOR = 0.10         # a gap below this (ground copper touching the track) is read as this; JLC's rows start at 0.15
SHORT_LAMBDA = 0.01      # a flagged segment shorter than this fraction of a wavelength is electrically negligible
STITCH_LAMBDA = 1 / 20   # ground-via spacing along the track should not exceed this fraction of a wavelength
BALANCED_NET = re.compile(r"^Net-\((U(26|27|28)-OUT[PN]|U29-(LOI|RF1|RF2)[PN+-])\)$")
LAYOUT_NETS = {  # nets whose segments the pending layouts change: net -> boards
    "Net-(U12-RF-IN)": ("2rx", "1rx"), "Net-(U12-RF-OUT)": ("2rx", "1rx"),
    "Net-(U26-OUTP)": ("1rx",), "Net-(U26-OUTN)": ("1rx",),
    "Net-(U27-OUTP)": ("1rx",), "Net-(U27-OUTN)": ("1rx",),
}
U12_LABEL = ("changes in layout: U12 MC1630 pads (YAT-3A+, par-04); layout target: 0.15 mm track with 0.25 mm or "
             "more to same-layer ground (or 0.142 mm with 0.20 mm gap), ground vias at 1.5 mm or closer")
BALUN_LABEL = ("changes in layout: 1-RX TDK HHM1907B1 pair at {u} (rx1-067/068); layout target: legs 0.45 to 0.50 mm "
               "(25 ohm each), 0.25 mm or more to ground, 0.3 mm or more apart")
BALUN_INPUT_LABEL = ("changes in layout: 1-RX TDK HHM1907B1 at {u}, input track into pad 1; layout target: 0.15 mm "
                     "(50 ohm)")
LAYOUT_PADS_1RX = ("U26.1", "U27.1")   # the 50 ohm input track into pad 1 of the 1-RX baluns
SMA_PAD = re.compile(r"^(U15|P1|P2)\.1$")   # the signal pads of the three SMA edge launches
PLANE_ORDER = {"F.Cu": ["In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu"], "B.Cu": ["In4.Cu", "In3.Cu", "In2.Cu", "In1.Cu"]}


# ----------------------------------------------------------------------------- stackups and calibration

def _mix(layers: list[dict]) -> tuple[float, float]:
    """Total thickness and thickness-weighted permittivity of `layers`; a copper layer in between is voided, so it
    is resin, counted with the first dielectric's permittivity."""
    er_ref = next(l["er"] for l in layers if l.get("er"))
    h = sum(l["thickness"] for l in layers)
    er = sum(l["thickness"] * (l.get("er") or er_ref) for l in layers) / h
    return h, er


def make_stacks() -> dict:
    s = stackups.load()
    out = {}
    for key, name, calibrated in (("jlc", "jlc06161h_3313", True), ("board", "board_file", False)):
        st = s[name]
        g = st["rf_outer"]
        lay = st["layers"]   # outer copper, dielectric, plane 1, dielectric, plane 2, ... (11 entries, symmetric)
        # height and permittivity from the outer track to plane k (k = 1 the adjacent one: In1 or In4); both
        # stackups are symmetric, so F.Cu and B.Cu share them
        hk, erk = {}, {}
        for k in (1, 2, 3, 4):
            hk[k], erk[k] = _mix(lay[1:2 * k])
        out[key] = {"name": name, "h": g["h"], "er": g["er"], "t": g["t_outer"], "tand": g["tand"],
                    "h_k": hk, "er_k": erk, "calibrated": calibrated}
    return out


_rows = stackups.crosscheck()
OFF_MS = float(np.mean([r["difference_mm"] for r in _rows if r["type"] == "microstrip"]))
_cp = sorted((r["gap_mm"], r["difference_mm"]) for r in _rows if r["type"] == "coplanar" and r["gap_mm"] <= GAP_MS)
OFF_CPW_GAPS = [g for g, _ in _cp]
OFF_CPW_DIFF = [d for _, d in _cp]


def cpw_offset(gap: float) -> float:
    return float(np.interp(gap, OFF_CPW_GAPS, OFF_CPW_DIFF))


def line(w: float, gap: float | None, st: dict, k: int = 1, calibrate: bool = False):
    """One zcalc analysis for a track of width w over plane k (1: adjacent) with a same-layer ground gap on one
    side (None: microstrip). Returns (Line, model name). With `calibrate` the width gets JLC's offset (the JLC
    reading). Over a plane further than the adjacent one the same-layer ground is far in comparison: microstrip."""
    h, er = st["h_k"][k], st["er_k"][k]
    if gap is None or gap >= GAP_MS or k != 1:
        wm = w + (OFF_MS if calibrate else 0.0)
        return zcalc.microstrip(wm, h, er, st["t"], FREQ, st["tand"]), "microstrip"
    wm = w + (cpw_offset(gap) if calibrate else 0.0)
    return zcalc.cpw(wm, gap, h, er, st["t"], FREQ, st["tand"]), "coplanar"


def z_segment(w: float, gaps: tuple, st: dict, k: int = 1, calibrate: bool = False):
    """Mean of the two sides' impedance and the model name."""
    zs, models = [], []
    for g in gaps:
        ln, m = line(w, g, st, k, calibrate)
        zs.append(ln.z0)
        models.append(m)
    return float(np.mean(zs)), "+".join(sorted(set(models)))


# ----------------------------------------------------------------------------- helpers

def net_target(net: str) -> tuple[float, str]:
    if BALANCED_NET.match(net):
        return 25.0, "25 ohm per leg of a 50 ohm balanced pair"
    return 50.0, "50 ohm"


def clamp_gap(g):
    return None if g is None else max(g, GAP_FLOOR)


def pad_geometry(seg: dict, pad: dict) -> dict:
    """Pad extents across and along the segment's direction (mm)."""
    (x0, y0), (x1, y1) = seg["start"], seg["end"]
    n = math.hypot(x1 - x0, y1 - y0) or 1.0
    d = ((x1 - x0) / n, (y1 - y0) / n)
    a = math.radians(pad["angle"])
    u1 = (math.cos(a), -math.sin(a))
    u2 = (math.sin(a), math.cos(a))
    w, h = pad["size_mm"]
    nv = (-d[1], d[0])
    across = w * abs(nv[0] * u1[0] + nv[1] * u1[1]) + h * abs(nv[0] * u2[0] + nv[1] * u2[1])
    along = w * abs(d[0] * u1[0] + d[1] * u1[1]) + h * abs(d[0] * u2[0] + d[1] * u2[1])
    return {"across": round(across, 3), "along": round(along, 3)}


def _dist_point_segment(p, a, b) -> float:
    ax, ay, bx, by = a[0], a[1], b[0], b[1]
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L2))
    return math.hypot(p[0] - (ax + t * dx), p[1] - (ay + t * dy))


def stitch_check(run: dict | None, lam_mm: float) -> tuple[float | None, float | None, str]:
    """Largest via spacing along the run on each side, and whether both stay within lambda/20."""
    if run is None:
        return None, None, ""
    lim = lam_mm * STITCH_LAMBDA
    out = [run[side]["max_spacing_mm"] if run[side]["count"] else None for side in ("left", "right")]
    ok = all(v is not None and v <= lim for v in out)
    return out[0], out[1], "ok" if ok else "over"


def pieces(board, s: dict, via_points: list) -> list[dict]:
    """Split a segment where its adjacent reference plane is void: covered pieces read over plane 1, void pieces
    over the first further plane that is ground copper under them (k = 2, 3, 4), or `via` when they lie within
    0.9 mm of a layer-change via (the antipad: no plane around the barrel), or `no plane`. Arcs are not split."""
    import extract as ex
    L = s["length_mm"]
    unc = s["reference"][0]["uncovered_mm"]
    if s["arc"] or not unc:
        return [{"a": 0.0, "b": L, "k": 1, "status": "unbroken"}]
    step = 0.05
    voids: list[list[float]] = []
    for a, b in unc:                       # sample positions are about 0.1 mm apart: pad by half a step
        a, b = max(a - step, 0.0), min(b + step, L)
        if voids and a <= voids[-1][1] + 0.02:
            voids[-1][1] = max(voids[-1][1], b)
        else:
            voids.append([a, b])
    cuts, cur = [], 0.0
    for a, b in voids:
        if a > cur + 0.005:
            cuts.append({"a": cur, "b": a, "k": 1, "status": "unbroken"})
        cuts.append({"a": a, "b": b, "k": None, "status": "void"})
        cur = b
    if cur < L - 0.005:
        cuts.append({"a": cur, "b": L, "k": 1, "status": "unbroken"})
    (x0, y0), (x1, y1) = s["start"], s["end"]
    for c in cuts:
        if c["status"] != "void":
            continue
        n = max(int((c["b"] - c["a"]) / 0.05), 2)
        ts = np.linspace(c["a"], c["b"], n) / (L or 1.0)
        P = np.column_stack([x0 + ts * (x1 - x0), y0 + ts * (y1 - y0)])
        mid = P.mean(axis=0)
        c["k"] = None
        for k, layer in enumerate(PLANE_ORDER[s["layer"]][1:], start=2):
            if float(ex.covered(board, layer, P).mean()) >= 0.9:
                c["k"] = k
                break
        if any(math.hypot(mid[0] - v[0], mid[1] - v[1]) < 0.9 for v in via_points):
            c["status"] = "via"
        elif c["k"] is None:
            c["status"] = "no plane"
    return cuts


def split_on_pad(pcs: list[dict], intervals: list) -> list[dict]:
    """Cut the void pieces of a segment that runs onto an SMA signal pad at the pad's edges: the part inside the
    pad (the launch: the pad over the void) and the track beyond it that the void also reaches."""
    out = []
    for pc in pcs:
        if pc["status"] != "void":
            out.append(pc)
            continue
        edges = sorted({pc["a"], pc["b"], *[e for iv in intervals for e in iv if pc["a"] < e < pc["b"]]})
        for a, b in zip(edges, edges[1:]):
            mid = (a + b) / 2
            out.append({**pc, "a": a, "b": b, "on_pad": any(lo <= mid <= hi for lo, hi in intervals)})
    return out


# ----------------------------------------------------------------------------- the board

def analyse(tag: str, stacks: dict, sims: dict) -> dict:
    import extract as ex
    data = json.loads((HERE / "data" / f"extract_{tag}.json").read_text())
    board = ex.Board(ROOT / data["board"])
    sma = sims.get("launch", {}).get("as_built", {}).get("summary", {})
    rows, nets_out, necks = [], [], []
    for net in data["nets"]:
        name = net["net"]
        target, target_text = net_target(name)
        fitted = net["status"] == "fitted"
        label = ""
        if tag in LAYOUT_NETS.get(name, ()):
            label = U12_LABEL if "U12" in name else BALUN_LABEL.format(u=name[5:8])
        via_points = [v["at"] for v in net["vias"]]
        net_rows = []
        for i, s in enumerate(net["segments"]):
            run = net["runs"][s["run"]] if s.get("run") is not None else None
            w = s["width_mm"]
            gl, gr = s["gap"]["left"], s["gap"]["right"]
            on_pad = s["on_own_pad"]
            nlab = label
            if tag == "1rx" and any(p in LAYOUT_PADS_1RX for p in on_pad["pads"]) and name in ("/RF1", "/LO"):
                u = [p for p in on_pad["pads"] if p in LAYOUT_PADS_1RX][0].split(".")[0]
                nlab = BALUN_INPUT_LABEL.format(u=u)
            pcs = pieces(board, s, via_points)
            if any(SMA_PAD.match(p) for p in on_pad["pads"]):
                pcs = split_on_pad(pcs, on_pad["inside_mm"])
            for part, pc in enumerate(pcs):
                Lp = pc["b"] - pc["a"]
                if Lp <= 0.0:
                    continue
                gaps = tuple(clamp_gap(g["median_mm"]) for g in (gl, gr))
                gaps_min = tuple(clamp_gap(g["min_mm"]) for g in (gl, gr))
                kind, w_eff, k = "track", w, pc["k"]
                # the part of the segment drawn over an SMA signal pad (U15, P1, P2), over the void under it
                launch_pads = [p for p in on_pad["pads"] if SMA_PAD.match(p)]
                pad_launch = bool(pc.get("on_pad"))
                if pad_launch:
                    kind, k, gaps, gaps_min = "pad (SMA launch)", pc["k"], (None, None), (None, None)
                    pad = next(p for p in net["pads"] if f"{p['ref']}.{p['pad']}" in launch_pads)
                    w_eff = pad_geometry(s, pad)["across"]
                elif pc["status"] in ("via", "no plane"):
                    kind = "via region" if pc["status"] == "via" else "no plane"
                notes = []
                if any(g["min_mm"] is not None and g["min_mm"] <= 0 for g in (gl, gr)):
                    notes.append(f"ground copper touches the track edge (minimum gap read as {GAP_FLOOR} mm)")
                if s["arc"]:
                    notes.append("arc")
                if pc["status"] == "via":
                    notes.append("inside the antipad of the layer-change via: no plane around the barrel; "
                                 "judged by the via simulation")
                elif pc["status"] == "no plane":
                    notes.append("no ground plane found under this piece on any layer")
                elif pc["status"] == "void" and not pad_launch:
                    notes.append(f"adjacent plane void here: read over plane {k} "
                                 f"({stacks['jlc']['h_k'][k]:.3f} mm below)")
                if on_pad["share"] > 0 and kind == "track":
                    notes.append(f"{on_pad['share']:.0%} of the segment lies on pad(s) {','.join(on_pad['pads'])}")
                if pad_launch and sma:
                    notes.append(f"openEMS of U15 (same footprint and voids on P1 and P2, sim_geometry.json): pad line "
                                 f"{sma['z_port2_ohm']:.1f} ohm with the ground pads beside it, S11 "
                                 f"{sma['s11_db_at_5p8GHz']:.1f} dB at 5.8 GHz against the 0.17 mm track")
                z = {"jlc": None, "board": None, "zcalc": None, "jlc_min_gap": None}
                er_eff = lam = None
                alpha = alpha_b = 0.0
                dev = in_tol = None
                flag = False                  # a via region is judged by the via simulation, not by a formula
                model = "-"
                ref_name = "none (via antipad)" if pc["status"] == "via" else "none"
                if k is not None:
                    for key in ("jlc", "board"):
                        z[key], model = z_segment(w_eff, gaps, stacks[key], k, calibrate=(key == "jlc"))
                    z["zcalc"], _ = z_segment(w_eff, gaps, stacks["jlc"], k, calibrate=False)
                    z["jlc_min_gap"], _ = z_segment(w_eff, gaps_min, stacks["jlc"], k, calibrate=True)
                    lns = [line(w_eff, g, stacks["jlc"], k)[0] for g in gaps]
                    alpha = float(np.mean([x.alpha_db_m for x in lns]))
                    er_eff = float(np.mean([x.er_eff for x in lns]))
                    lam = zcalc.C0 / (FREQ * math.sqrt(er_eff)) * 1e3
                    alpha_b = float(np.mean([line(w_eff, g, stacks["board"], k)[0].alpha_db_m for g in gaps]))
                    dev = z["jlc"] / target - 1
                    in_tol = abs(dev) <= TOL
                    flag = fitted and (not in_tol or pc["status"] != "unbroken")
                    ref_name = PLANE_ORDER[s["layer"]][k - 1]
                    if k != 1:
                        ref_name += " (L5; L2 to L4 void)" if pad_launch else f" (plane {k}; adjacent plane void)"
                sl, sr, sok = stitch_check(run, lam or 29.0)
                if pad_launch:
                    sl, sr, sok = None, None, ""     # the launch pad has its own 12 ground vias (sim_geometry.json)
                rows.append({
                    "board": tag, "net": name, "board_net": net["board_net"], "status": net["status"],
                    "stages": "+".join(net["stages"]), "seg": i, "part": part, "kind": kind, "layer": s["layer"],
                    "width_mm": w, "width_eff_mm": w_eff, "length_mm": round(Lp, 3),
                    "gap_left_med_mm": gl["median_mm"], "gap_right_med_mm": gr["median_mm"],
                    "gap_left_min_mm": gl["min_mm"], "gap_right_min_mm": gr["min_mm"],
                    "model": model, "reference": ref_name, "ref_status": pc["status"],
                    "target_ohm": target,
                    "z_jlc_ohm": None if z["jlc"] is None else round(z["jlc"], 2),
                    "dev_pct": None if dev is None else round(100 * dev, 1),
                    "in_tolerance": in_tol, "flag": flag,
                    "z_jlc_min_gap_ohm": None if z["jlc_min_gap"] is None else round(z["jlc_min_gap"], 2),
                    "z_zcalc_ohm": None if z["zcalc"] is None else round(z["zcalc"], 2),
                    "z_board_file_ohm": None if z["board"] is None else round(z["board"], 2),
                    "z_sim_ohm": round(sma["z_port2_ohm"], 1) if pad_launch and sma else None,
                    "er_eff": None if er_eff is None else round(er_eff, 3),
                    "lambda_g_mm": None if lam is None else round(lam, 2),
                    "lambda_fraction": None if lam is None else round(Lp / lam, 4),
                    "negligible": lam is not None and Lp / lam < SHORT_LAMBDA,
                    "loss_jlc_db": round(alpha * Lp * 1e-3, 4), "loss_board_file_db": round(alpha_b * Lp * 1e-3, 4),
                    "stitch_left_max_mm": sl, "stitch_right_max_mm": sr, "stitch_lambda20": sok,
                    "layout_label": nlab, "note": "; ".join(notes),
                })
                net_rows.append(rows[-1])
        necks += pad_necks(tag, net, stacks, name, fitted)
        nets_out.append(net_summary(net, net_rows, target, target_text, label))
    return {"rows": rows, "nets": nets_out, "necks": necks, "data": data}


def net_summary(net: dict, rows: list[dict], target: float, target_text: str, label: str) -> dict:
    zr = [r for r in rows if r["z_jlc_ohm"] is not None]
    Lz = sum(r["length_mm"] for r in zr) or 1.0
    flagged = [r for r in rows if r["flag"]]
    return {
        "net": net["net"], "board_net": net["board_net"], "status": net["status"], "stages": net["stages"],
        "paths": net["paths"], "target_ohm": target, "target": target_text, "layout_label": label,
        "rows": len(rows), "segments": net["segment_count"], "length_mm": round(sum(r["length_mm"] for r in rows), 3),
        "length_by_layer_mm": {k: round(v, 3) for k, v in net["length_by_layer_mm"].items()},
        "z_jlc_min_ohm": min(r["z_jlc_ohm"] for r in zr), "z_jlc_max_ohm": max(r["z_jlc_ohm"] for r in zr),
        "z_jlc_length_weighted_ohm": round(sum(r["z_jlc_ohm"] * r["length_mm"] for r in zr) / Lz, 2),
        "loss_jlc_db": round(sum(r["loss_jlc_db"] for r in rows), 4),
        "loss_board_file_db": round(sum(r["loss_board_file_db"] for r in rows), 4),
        "flagged_rows": len(flagged), "flagged_length_mm": round(sum(r["length_mm"] for r in flagged), 3),
        "flagged_not_negligible": sum(1 for r in flagged if not r["negligible"]),
        "flagged_by_reason": {
            "z_out_of_tolerance": sum(1 for r in flagged if not r["in_tolerance"]),
            "reference_not_adjacent": sum(1 for r in flagged if r["ref_status"] != "unbroken"),
        },
    }


def pad_necks(tag: str, net: dict, stacks: dict, name: str, fitted: bool) -> list[dict]:
    """Each pad of the net where a track meets it: pad width across the track against the track, and the excess
    shunt capacitance of the pad section over the line it ends (a shunt C at 5.8 GHz, |S11| = w C Z0 / 2 for a
    small C). The pad is read as microstrip of its width over the adjacent plane (no ground beside it)."""
    out = []
    st = stacks["jlc"]
    for pad in net["pads"]:
        if pad["layer"] not in ("F.Cu", "B.Cu"):
            continue
        best = None
        for s in net["segments"]:
            if s["arc"] or s["layer"] != pad["layer"]:
                continue
            d = _dist_point_segment(pad["at"], s["start"], s["end"])
            if best is None or d < best[0]:
                best = (d, s)
        if best is None or best[0] > max(pad["size_mm"]) / 2 + 0.05:
            continue
        s = best[1]
        pg = pad_geometry(s, pad)
        gaps = (clamp_gap(s["gap"]["left"]["median_mm"]), clamp_gap(s["gap"]["right"]["median_mm"]))
        z_t, _ = z_segment(s["width_mm"], gaps, st, 1, calibrate=True)
        z_p, _ = z_segment(pg["across"], (None, None), st, 1, calibrate=True)
        ln_t = [line(s["width_mm"], g, st)[0] for g in gaps]
        er_t = float(np.mean([x.er_eff for x in ln_t]))
        er_p = line(pg["across"], None, st)[0].er_eff
        lam = zcalc.C0 / (FREQ * math.sqrt(er_p)) * 1e3
        c_pad = pg["along"] * 1e-3 * math.sqrt(er_p) / (zcalc.C0 * z_p)
        c_trk = pg["along"] * 1e-3 * math.sqrt(er_t) / (zcalc.C0 * z_t)
        dc = c_pad - c_trk
        refl = 2 * math.pi * FREQ * abs(dc) * 50 / 2
        out.append({
            "board": tag, "net": name, "fitted": fitted, "pad": f"{pad['ref']}.{pad['pad']}", "layer": pad["layer"],
            "track_width_mm": s["width_mm"], "pad_across_mm": pg["across"], "pad_along_mm": pg["along"],
            "z_track_ohm": round(z_t, 1), "z_pad_section_ohm": round(z_p, 1),
            "excess_c_ff": round(dc * 1e15, 1), "s11_db_estimate": round(20 * math.log10(max(refl, 1e-6)), 1),
            "pad_length_lambda": round(pg["along"] / lam, 4),
        })
    return out


# ----------------------------------------------------------------------------- recommendation and checks

def recommendation(stacks: dict) -> dict:
    st = stacks["jlc"]
    jlc = {(r["type"], r["target_ohm"], r["gap_mm"]): r["jlc_width_mm"] for r in _rows}
    z_today, _ = z_segment(0.17, (None, None), st, calibrate=True)
    z_015, _ = z_segment(0.15, (None, None), st, calibrate=True)
    w25_ms = zcalc.microstrip_width(25.0, st["h"], st["er"], st["t"], FREQ, tand=st["tand"]) - OFF_MS
    w25_cpw = zcalc.cpw_width(25.0, 0.20, st["h"], st["er"], st["t"], FREQ, tand=st["tand"]) - cpw_offset(0.20)
    z04, _ = z_segment(0.40, (None, None), st, calibrate=True)
    # Mini-Circuits' test board: CPW 0.28 / 0.20 mm on RO4350B 0.1676 mm (Dk 3.66 assumed, 1/2 oz copper)
    mc = zcalc.cpw(0.28, 0.20, 0.1676, 3.66, 0.0175, FREQ, 0.0037)
    on_cal, _ = line(0.28, 0.20, st, calibrate=True)
    on_raw, _ = line(0.28, 0.20, st, calibrate=False)
    z030, _ = z_segment(0.30, (None, None), st, calibrate=True)
    return {
        "targets_for_the_layouts": {
            "single_ended_50_ohm": {"width_mm": 0.15, "min_gap_to_same_layer_ground_mm": 0.25,
                                    "stitching_via_spacing_max_mm": "lambda_g / 20, about 1.5 mm (5.8 GHz, eps_eff 2.7 to 3.3)"},
            "u12_yat3a_pads": {
                "track_in_and_out_mm": 0.15, "min_gap_mm": 0.25,
                "or_coplanar_like_minicircuits": {"width_mm": 0.142, "gap_mm": 0.20,
                                                  "why": "JLC's coplanar row at 0.20 mm gap on 3313; Mini-Circuits' "
                                                         "0.28 / 0.20 mm is for RO4350B 0.1676 mm and reads 36 ohm here"},
                "pad_section_0.30_wide_ohm": round(z030, 1),
                "note": "the 0.30 mm MC1630 pad is a short wide section on the 0.15 mm line; keep the track straight "
                        "into the pad, ground vias along both sides at 1.5 mm or closer, none within 0.25 mm"},
            "tdk_hhm1907b1_pair_1rx": {
                "input_track_into_pad1_mm": 0.15, "balanced_legs_width_mm": "0.45 to 0.50",
                "balanced_legs_gap_to_ground_mm": 0.25,
                "note": "balanced port nominal 50 ohm (tdk-hhm1907b1-datasheet p.3), 25 ohm per leg; pads 0.30 x 0.35 at "
                        "0.80 x 0.55 mm pitch (p.2); the width is for one leg read alone; zcalc.py has no coupled-line "
                        "model, so the odd-mode value at the layout's spacing is not computed: keep the legs at "
                        "least three dielectric heights (0.3 mm) apart so that the coupling stays weak and re-read "
                        "the pair after the layout"},
        },
        "stackup": "JLC06161H-3313 (6 layers, 1.6 mm, 1 oz outer), L1 over L2 and L6 over L5, prepreg 3313 0.0994 mm, Er 4.1",
        "jlc_widths_50_ohm_mm": {
            "microstrip": jlc[("microstrip", 50, None)],
            "coplanar_gap_0.15": jlc[("coplanar", 50, 0.15)], "coplanar_gap_0.20": jlc[("coplanar", 50, 0.20)],
            "coplanar_gap_0.25_and_wider": jlc[("coplanar", 50, 0.25)]},
        "track_017_reads_ohm": round(z_today, 2), "track_015_reads_ohm": round(z_015, 2),
        "track_040_reads_ohm": round(z04, 2),
        "single_ended_rule": "0.15 mm track with 0.25 mm or more to same-layer ground (JLC 0.1509 mm microstrip, "
                             "0.1494 mm coplanar); 0.135 mm at 0.15 mm gap, 0.142 mm at 0.20 mm gap; today's "
                             "0.17 mm reads 47 ohm, inside plus or minus 10 percent",
        "balanced_leg_25_ohm_width_mm": {"gap_0.25_or_more_microstrip": round(w25_ms, 3),
                                         "coplanar_gap_0.20": round(w25_cpw, 3)},
        "balanced_leg_note": "zcalc plus JLC's offset; an extrapolation, JLC publishes no 25 ohm row; each leg read "
                             "alone (the coupling between the two legs lowers the odd-mode impedance a little)",
        "minicircuits_test_board": {"geometry": "RO4350B 0.1676 mm (0.0066 in), CPW track 0.28 mm, gap 0.20 mm, 1/2 oz",
                                    "dk_assumed": 3.66, "z0_ohm_zcalc": round(mc.z0, 1),
                                    "same_geometry_on_jlc_3313_ohm": round(on_cal.z0, 1),
                                    "same_geometry_on_jlc_3313_zcalc_ohm": round(on_raw.z0, 1)},
    }


def checks(rows: dict, necks: dict, geometry: dict, sims: dict, stacks: dict) -> dict:
    """The named checks of step 4, from the rows of both boards."""
    def seg(tag, nets, **kw):
        return [r for r in rows[tag] if r["net"] in nets and r["status"] == "fitted"
                and all(r[k] == v for k, v in kw.items())]

    def stats(rs):
        rs = [r for r in rs if r["z_jlc_ohm"] is not None]
        if not rs:
            return {}
        L = sum(r["length_mm"] for r in rs)
        return {"rows": len(rs), "length_mm": round(L, 2), "widths_mm": sorted({r["width_mm"] for r in rs}),
                "z_min": min(r["z_jlc_ohm"] for r in rs), "z_max": max(r["z_jlc_ohm"] for r in rs),
                "z_length_weighted": round(sum(r["z_jlc_ohm"] * r["length_mm"] for r in rs) / L, 1)}

    out = {}
    out["balun_to_mixer_legs"] = {
        tag: {u: stats(seg(tag, [f"Net-({u}-OUTP)", f"Net-({u}-OUTN)"])) for u in ("U26", "U27", "U28")}
        for tag in ("2rx", "1rx")}
    out["balun_input_track_pad1"] = {
        tag: {u: stats([r for r in rows[tag] if r["net"] in ("/LO", "/RF1", "/RF2") and r["kind"] == "track"
                        and f"{u}.1" in r["note"]]) for u in ("U26", "U27", "U28")} for tag in ("2rx", "1rx")}
    out["u12"] = {tag: {"in": stats(seg(tag, ["Net-(U12-RF-IN)"], kind="track")),
                        "out": stats(seg(tag, ["Net-(U12-RF-OUT)"], kind="track")),
                        "stitching": [{k: r[k] for k in ("net", "seg", "length_mm", "stitch_left_max_mm",
                                                          "stitch_right_max_mm", "stitch_lambda20")}
                                      for r in seg(tag, ["Net-(U12-RF-IN)", "Net-(U12-RF-OUT)"], kind="track")]}
                  for tag in ("2rx", "1rx")}
    out["u12_necks"] = {tag: [n for n in necks[tag] if n["net"].startswith("Net-(U12")] for tag in ("2rx", "1rx")}
    lo = {}
    for tag in ("2rx", "1rx"):
        lo[tag] = {"layers": sorted({r["layer"] for r in rows[tag] if r["net"] == "/LO"}),
                   "b_cu": stats([r for r in rows[tag] if r["net"] == "/LO" and r["layer"] == "B.Cu"
                                  and r["kind"] == "track"]),
                   "f_cu": stats([r for r in rows[tag] if r["net"] == "/LO" and r["layer"] == "F.Cu"
                                  and r["kind"] == "track"])}
    out["lo_layer_change"] = {
        "tracks": lo, "geometry": geometry["boards"]["2rx"]["lo_vias"],
        "not_fitted_balun_1rx": "U28 (receive chain 2) is not fitted on the 1-RX board and has no entry there",
        "boards_match": geometry["boards_match"]["lo_vias"],
        "simulation": {k: v["summary"] for k, v in sims.get("via", {}).items() if isinstance(v, dict) and "summary" in v}}
    out["sma_launch"] = {
        "pad_rows": [r for r in rows["2rx"] if r["kind"].startswith("pad (SMA")],
        "geometry": geometry["boards"]["2rx"]["sma_launch_U15"], "boards_match": geometry["boards_match"]["sma_launch_U15"],
        "simulation": {k: v["summary"] for k, v in sims.get("launch", {}).items() if isinstance(v, dict) and "summary" in v}}
    return out


def load_json(name: str) -> dict:
    p = HERE / "data" / f"{name}.json"
    return json.loads(p.read_text()) if p.exists() else {}


# ----------------------------------------------------------------------------- output

COLS = ["board", "net", "board_net", "status", "stages", "seg", "part", "kind", "layer", "width_mm", "width_eff_mm",
        "length_mm", "gap_left_med_mm", "gap_right_med_mm", "gap_left_min_mm", "gap_right_min_mm", "model",
        "reference", "ref_status", "target_ohm", "z_jlc_ohm", "dev_pct", "in_tolerance", "flag",
        "z_jlc_min_gap_ohm", "z_zcalc_ohm", "z_board_file_ohm", "z_sim_ohm", "er_eff", "lambda_g_mm",
        "lambda_fraction", "negligible", "loss_jlc_db", "loss_board_file_db", "stitch_left_max_mm",
        "stitch_right_max_mm", "stitch_lambda20", "layout_label", "note"]


def main() -> None:
    stacks = make_stacks()
    sims = {"launch": load_json("sim_launch"), "via": load_json("sim_via")}
    geometry = load_json("sim_geometry")
    summary = {
        "frequency_hz": FREQ, "tolerance": TOL,
        "stackups": {k: {kk: vv for kk, vv in v.items() if kk != "h_k" and kk != "er_k"} |
                     {"height_to_plane_k_mm": {str(a): round(b, 4) for a, b in v["h_k"].items()},
                      "er_to_plane_k": {str(a): round(b, 3) for a, b in v["er_k"].items()}}
                     for k, v in stacks.items()},
        "calibration": {"microstrip_offset_mm": round(OFF_MS, 4),
                        "coplanar_offset_mm_by_gap": {str(a): b for a, b in zip(OFF_CPW_GAPS, OFF_CPW_DIFF)},
                        "rule": "JLC reading = zcalc on (track width + offset); coplanar below 0.25 mm gap, else microstrip"},
        "recommendation": recommendation(stacks),
        "boards": {},
    }
    (HERE / "data").mkdir(exist_ok=True)
    all_rows, all_necks = {}, {}
    for tag in ("2rx", "1rx"):
        res = analyse(tag, stacks, sims)
        all_rows[tag], all_necks[tag] = res["rows"], res["necks"]
        with open(HERE / "data" / f"impedance_{tag}.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLS)
            w.writeheader()
            w.writerows(res["rows"])
        with open(HERE / "data" / f"pad_necks_{tag}.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(res["necks"][0]))
            w.writeheader()
            w.writerows(res["necks"])
        fitted = [r for r in res["rows"] if r["status"] == "fitted"]
        flagged = [r for r in fitted if r["flag"]]
        summary["boards"][tag] = {
            "board": res["data"]["board"], "nets": res["nets"], "necks": res["necks"],
            "rows_fitted": len(fitted), "rows_not_fitted": len(res["rows"]) - len(fitted),
            "flagged": [{k: r[k] for k in ("net", "seg", "part", "kind", "layer", "width_mm", "length_mm", "z_jlc_ohm",
                                           "target_ohm", "dev_pct", "ref_status", "lambda_fraction", "negligible",
                                           "layout_label", "note")} for r in flagged],
            "not_fitted_nets": [n["net"] for n in res["nets"] if n["status"] != "fitted"],
        }
        print(f"{tag}: {len(fitted)} fitted rows, {len(flagged)} flagged "
              f"({sum(1 for r in flagged if not r['negligible'])} longer than {SHORT_LAMBDA} lambda), "
              f"{len(res['rows']) - len(fitted)} rows on nets not fitted")
    if geometry:
        summary["checks"] = checks(all_rows, all_necks, geometry, sims, stacks)
    (HERE / "data" / "impedance_summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    rec = summary["recommendation"]
    print("recommendation:", rec["single_ended_rule"])
    print("0.17 mm reads", rec["track_017_reads_ohm"], "ohm, 0.15 mm", rec["track_015_reads_ohm"],
          "ohm, 0.40 mm", rec["track_040_reads_ohm"], "ohm on JLC 3313")


if __name__ == "__main__":
    main()
