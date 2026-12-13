#!/usr/bin/env python3
"""ana-03 step 3 (finding R6): the coupler Z1 and the /LO path, from the recorded openEMS run and the board data.

The run itself is `coupler_sim.py` (openEMS in `fmcw3-sim`; ~5 to 10 minutes a case, cached) on the geometry of
`coupler_geometry.py`. This file reads its result (`data/coupler_sim.json`), adds the line loss that the lossless
model leaves out, adds the loss of the board route from the coupled port to the mixer, and writes `coupler.json`:

    ./run uv run python analysis/33_rf_chain/coupler.py [--show [CASE]] [--check] [--set NAME=VALUE ...]

Per case (bare, mask_thin, mask_thick, and the mesh-sensitivity cases) at 5.60, 5.80 and 5.90 GHz:
  coupling       -S31 (dB, positive): the coupled power relative to the input, port 3 the pad on the input end
  isolation      -S41; directivity = isolation - coupling (dB): how much better the coupler rejects the reverse wave
  through loss   -S21 of the lossless model, and with the line loss of the 7.9 mm line added (analysis 18's loss per mm
                 of the 0.17 mm F.Cu track at 5.8 GHz: the model has no dielectric or copper loss)
  the as-built case is `bare`: the board draws 0.85 mm wide mask openings over the whole coupler (R7); `mask_*` is the
  state with the openings closed (JLC's impedance assumption).
The /LO path loss is the sum of the tracks' loss of analysis 18 (`data/impedance_2rx.csv`, JLC stackup) on the nets
Net-(U3-Pad2) (coupler to the 6 dB pad) and /LO (pad to the balun), plus the two layer-change vias of the openEMS run of
analysis 18 (`data/sim_via.json`, S21 at 5.8 GHz).

--set: `case=NAME` (the case the printed headline uses; default bare), `loss_per_mm=DB` (the line loss), `via_loss=DB`
(each via). `--check` compares with the committed file and never writes. The committed numbers are recorded with
`friday result write ana-03` (metrics and file hashes) and are not rerun by Verify.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
IMP = ROOT / "analysis" / "18_impedance" / "data"
OUT = HERE / "coupler.json"
SPOTS_GHZ = (5.6, 5.8, 5.9)
HEADLINE_CASE = "bare"
AUDIT_CASES = ("cu35", "cu35_pour")   # ana-03 audit: 35 um copper (the coupling of record, sim/coupler_lines.json record_5p8)
LO_NETS = ("Net-(U3-Pad2)", "/LO")
LOSS_ROW = {"layer": "F.Cu", "width_mm": "0.17", "model": "microstrip"}   # the track type of the coupler line


def loss_per_mm() -> tuple[float, int]:
    """dB/mm of the 0.17 mm F.Cu microstrip track on JLC06161H-3313 (analysis 18), the median over the 2-RX tracks."""
    rows = [r for r in csv.DictReader(open(IMP / "impedance_2rx.csv")) if r["board"] == "2rx"
            and all(r[k] == v for k, v in LOSS_ROW.items()) and r["loss_jlc_db"] and float(r["length_mm"]) > 0.3]
    v = [float(r["loss_jlc_db"]) / float(r["length_mm"]) for r in rows]
    return float(np.median(v)), len(v)


def lo_path(via_loss_override: float | None = None) -> dict:
    rows = [r for r in csv.DictReader(open(IMP / "impedance_2rx.csv")) if r["board"] == "2rx" and r["net"] in LO_NETS]
    tracks = {n: {"length_mm": 0.0, "loss_jlc_db": 0.0, "loss_board_file_db": 0.0, "segments": 0} for n in LO_NETS}
    for r in rows:
        if r["kind"] != "track":
            continue
        t = tracks[r["net"]]
        t["length_mm"] += float(r["length_mm"])
        t["loss_jlc_db"] += float(r["loss_jlc_db"] or 0)
        t["loss_board_file_db"] += float(r["loss_board_file_db"] or 0)
        t["segments"] += 1
    via = json.loads((IMP / "sim_via.json").read_text())
    vias = {k: -float(via[k]["summary"]["s21_db_at_5p8GHz"]) for k in ("F1", "F2")}
    if via_loss_override is not None:
        vias = {k: via_loss_override for k in vias}
    track_db = sum(t["loss_jlc_db"] for t in tracks.values())
    return {"nets": {n: {k: round(v, 4) if isinstance(v, float) else v for k, v in t.items()} for n, t in tracks.items()},
            "via_loss_db": {k: round(v, 4) for k, v in vias.items()},
            "track_loss_db": round(track_db, 3), "via_total_db": round(sum(vias.values()), 3),
            "total_db": round(track_db + sum(vias.values()), 2),
            "total_board_file_db": round(sum(t["loss_board_file_db"] for t in tracks.values()) + sum(vias.values()), 2),
            "source": "analysis/18_impedance/data/impedance_2rx.csv (loss_jlc_db of the track rows of the nets "
                      f"{', '.join(LO_NETS)}, JLC06161H-3313) and data/sim_via.json (S21 of F1 and F2 at 5.8 GHz, openEMS)"}


def compute(sets: dict) -> dict:
    sim = json.loads((HERE / "data" / "coupler_sim.json").read_text())
    geo = json.loads((HERE / "data" / "coupler_geometry.json").read_text())
    lpm, n_rows = loss_per_mm()
    if "loss_per_mm" in sets:
        lpm = float(sets["loss_per_mm"])
    length = geo["extent_x_mm"][1] - geo["extent_x_mm"][0]
    line_db = lpm * length
    cases = {}
    for name, r in sim["cases"].items():
        if name in AUDIT_CASES:      # the thick-copper runs of the audit: coupler_lines.py and the survey cascade read them
            continue
        f = np.array(r["f_hz"]) / 1e9
        d = {k: np.array(v) for k, v in r["db"].items()}
        rows = {}
        for fg in SPOTS_GHZ:
            cpl = -float(np.interp(fg, f, d["s31"]))
            iso = -float(np.interp(fg, f, d["s41"]))
            thr0 = -float(np.interp(fg, f, d["s21"]))
            rows[f"{fg:.2f}"] = {
                "coupling_db": round(cpl, 2), "isolation_db": round(iso, 2), "directivity_db": round(iso - cpl, 2),
                "through_loss_lossless_db": round(thr0, 3), "through_loss_db": round(thr0 + line_db, 2),
                "return_loss_db": round(-float(np.interp(fg, f, d["s11"])), 1),
                "power_left_pct": round(float(np.interp(fg, f, np.array(r["power_left_pct"]))), 2),
                # a backward coupled wave travels on average the line length (couples at x, goes 2x): the line loss on it
                "coupling_with_line_loss_db": round(cpl + line_db, 2)}
        band = (f >= 5.6 - 1e-6) & (f <= 5.9 + 1e-6)
        cases[name] = {"spots": rows, "z_port_ohm": [round(z, 1) for z in r["z_port_ohm"]],
                       "coupling_band_5p6_5p9_db": [round(float(-d["s31"][band].max()), 2), round(float(-d["s31"][band].min()), 2)],
                       "setup": r["setup"]}
    # uncertainty: mesh (bare at three steps) and mask (the three physical cases)
    spot = "5.80"
    mesh = [cases[c]["spots"][spot]["coupling_db"] for c in ("bare_coarse", "bare", "bare_fine") if c in cases]
    dmesh = [cases[c]["spots"][spot]["directivity_db"] for c in ("bare_coarse", "bare", "bare_fine") if c in cases]
    phys = [cases[c]["spots"][spot]["coupling_db"] for c in ("bare", "mask_thin", "mask_thick") if c in cases]
    head = sets.get("case", HEADLINE_CASE)
    h = cases[head]["spots"]
    lo = lo_path(float(sets["via_loss"]) if "via_loss" in sets else None)
    res = {
        "version": 1,
        "headline_case": head, "as_built_case": "bare",
        "as_built_reason": f"the board draws F.Mask openings 0.85 mm wide over {geo['mask_openings_over_coupler']['share_of_copper_under_an_opening']:.0%} "
                           "of the coupler copper (finding R7)",
        "nominal_coupling_db": 15.0, "nominal_source": "footprint name Directional_Coupler_15dB_0.169mm_v2",
        "line_loss": {"db_per_mm": round(lpm, 4), "rows_used": n_rows, "length_mm": round(length, 2), "db": round(line_db, 2),
                      "source": "analysis/18_impedance/data/impedance_2rx.csv: median loss_jlc_db / length_mm of the 0.17 mm F.Cu microstrip rows"},
        "cases": cases,
        "uncertainty": {
            "mesh_spread_coupling_db_5p8": round(max(mesh) - min(mesh), 2) if mesh else None,
            "mask_spread_coupling_db_5p8": round(max(phys) - min(phys), 2) if phys else None,
            "mesh_spread_directivity_db_5p8": round(max(dmesh) - min(dmesh), 2) if dmesh else None,
            "mesh_trend_db": mesh,
            "mesh_trend": "coupling at 5.8 GHz of the bare case at the mesh steps 0.18, 0.12 and 0.09 mm (mesh_trend_db, in that "
                          "order): the headline is the 0.12 mm run and the finest run lies within the stated spread",
            "frequency_spread_coupling_db_as_built": round(max(h[k]["coupling_db"] for k in h) - min(h[k]["coupling_db"] for k in h), 2),
            "note": "mesh: bare at 0.18, 0.12 and 0.09 mm; mask: bare, 15 um and 30 um of mask; the line loss is analysis 18's "
                    "estimate (JLC stackup, lossy FR4 tan delta of that analysis); its uncertainty is not stated there",
        },
        "lo_path": lo,
        "limits_of_validity": "5.0 to 6.5 GHz on JLC06161H-3313 with the dielectric constants of analysis 18; ground pour, board edge "
                              "and SMA launch not modelled; no copper thickness; lossless in the field solve",
        "anchors": "no measured S-parameters of Z1 exist; the closed-form figure of the reviewer (about 19 dB) and the "
                   "15 dB of the footprint name are the comparison (finding R6); a VNA on the first board settles it",
        "model": sim["model"],
    }
    # the LO drive: the power lost from the PA output to the balun input in the coupler and the board routes (U3 and U26 not included)
    res["lo_drop_from_pa_output_db"] = {
        k: round(v["coupling_with_line_loss_db"] + lo["total_db"], 1) for k, v in h.items()}
    res["lo_drop_note"] = ("coupling (with line loss) plus the route loss of the nets Net-(U3-Pad2) and /LO and the two vias; "
                           "the 6 dB pad U3, the balun U26 and the DC blocks are separate stages of the level plan")
    return res


def show(res: dict, which: str | None) -> None:
    names = [which] if which else list(res["cases"])
    print(f"{'case':12s} {'f GHz':>6s} {'coupling':>9s} {'+line':>7s} {'isolation':>10s} {'directivity':>12s} {'through':>8s} {'+line':>7s} {'RL':>6s}")
    for n in names:
        for f, r in res["cases"][n]["spots"].items():
            print(f"{n:12s} {f:>6s} {r['coupling_db']:9.2f} {r['coupling_with_line_loss_db']:7.2f} {r['isolation_db']:10.2f} "
                  f"{r['directivity_db']:12.2f} {r['through_loss_lossless_db']:8.3f} {r['through_loss_db']:7.2f} {r['return_loss_db']:6.1f}")
    lo = res["lo_path"]
    print(f"/LO route: tracks {lo['track_loss_db']} dB, vias {lo['via_total_db']} dB, total {lo['total_db']} dB "
          f"(board-file stackup {lo['total_board_file_db']} dB)")
    print("uncertainty:", json.dumps(res["uncertainty"]))
    print("coupler to the pad U3 input, from the PA output:", json.dumps(res["lo_drop_from_pa_output_db"]), "dB at 5.6/5.8/5.9 GHz")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__.split("\n", 1)[1])
    ap.add_argument("--show", nargs="?", const="", metavar="CASE", help="print the table (of one case) and write nothing")
    ap.add_argument("--check", action="store_true", help="compare with the committed coupler.json, never write")
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="override for this run only")
    a = ap.parse_args(argv)
    sets = {}
    for s in a.set:
        k, _, v = s.partition("=")
        if k not in ("case", "loss_per_mm", "via_loss"):
            raise SystemExit(f"--set: unknown name {k!r} (case, loss_per_mm, via_loss)")
        sets[k] = v
    if sets.get("case") and sets["case"] not in json.loads((HERE / "data" / "coupler_sim.json").read_text())["cases"]:
        raise SystemExit(f"--set case={sets['case']}: no such case in data/coupler_sim.json")
    res = compute(sets)
    committed = json.loads(OUT.read_text()) if OUT.exists() else None
    if a.check:
        ok = committed == json.loads(json.dumps(res))
        print("coupler.json is current" if ok else "coupler.json is missing or stale: run coupler.py")
        return 0 if ok else 1
    if a.show is not None or sets:
        show(res, a.show or None)
        if committed and sets:
            for k, v in res["lo_drop_from_pa_output_db"].items():
                print(f"what changed: {k} GHz drop {committed['lo_drop_from_pa_output_db'][k]} -> {v} dB")
        return 0
    OUT.write_text(json.dumps(res, indent=1, sort_keys=True) + "\n")
    show(res, None)
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
