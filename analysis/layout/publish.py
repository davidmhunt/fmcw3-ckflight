#!/usr/bin/env python3
"""Publish `analysis/_shared/handover/layout.yaml` (the one file `analysis/layout/` owns, PLAN.md Rule 2).

Every quantity below is read from this domain's own models and stored EM results; nothing is taken from another
domain or computed twice (one owner per quantity). The board file is read-only.

    ./run uv run python analysis/layout/publish.py            # write the hand-over
    ./run uv run python analysis/layout/publish.py --check    # recompute, compare, write nothing
    ./run uv run python analysis/layout/publish.py --show     # print a one-screen summary

Quantities (what a consumer reads, and where its number comes from):
  rf_line_segments       per RF net and per piece of its copper: impedance (JLC reading, which decides, and the
                         formula reading), effective permittivity, loss, phase, mask state, reference plane (LAY-02)
  rf_stackup_mismatch    the board file's own stackup against JLC06161H-3313 and what it does to a 0.17 mm line (LAY-02)
  rf_transitions         SMA launches and RF vias: S11 and S21 at 5.8 GHz from the openEMS runs, mesh check (LAY-03)
  rf_via_loss            insertion loss of each distinct RF via, dB at 5.8 GHz (LAY-03)
  v12_trace_inductance   inductance of the /power/12V copper between the bucks and U21, nH (LAY-04)
  rx_phase_match         RX1 against RX2 copper length and phase, TX and RX connector spacing (LAY-09)
  buck_switch_nodes      area, reach and distance to RF and IF copper of each buck switch node (LAY-08)
  ground_plane_breaks    RF and IF nets whose reference plane has a break or void (LAY-08)
  no_geometry_parts      parts the board file cannot yet screen (LAY-01), the reason, and what depends on them
  datasheet_screens      verdict counts of the decoupling, exposed-pad and ERC/DRC screens (LAY-05 to LAY-07)
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import handover as HO  # noqa: E402
from analysis._shared import netlist as NL  # noqa: E402
from analysis.layout.models import decoupling, extract as EX, geometry, inductance, lines, pads, placement, rules  # noqa: E402
from analysis.layout.sim import rf_via, sma_launch  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
PRODUCER = "analysis/layout/publish.py"
VALIDITY = "kicad/fmcw3.kicad_pcb as it is today (2-RX), JLC06161H-3313, 5.8 GHz (band 5.725 to 5.875 GHz)"
NO_GEOMETRY_USERS = {
    "U21": "LAY-04 (the 12 V path ends at its SOT-23-5 pads, not at the TPS7A4901's), LAY-06",
    "U12": "LAY-02 (nets Net-(C300-Pad1), Net-(R11-Pad1), Net-(R11-Pad2) end at its pads), LAY-06",
    "L5": "LAY-08 (switch node of U17: inductor footprint differs)", "L6": "LAY-08 (switch node of U18)",
    "L7": "LAY-08 (switch node of U19)",
}


def r(x, n: int = 3):
    return None if x is None else round(float(x), n)


def _producer_files() -> list[pathlib.Path]:
    out = [ROOT / "kicad" / "fmcw3.kicad_pcb", ROOT / "analysis" / "_shared" / "stackup.yaml", HERE / "dispositions.yaml"]
    out += sorted((HERE / "models").glob("*.py")) + sorted((HERE / "sim").glob("*.py")) + [pathlib.Path(__file__)]
    out += sorted((HERE / "sim" / "em").glob("*.json")) + sorted((HERE / "build" / "rules").glob("*.json"))
    return out


def _piece(x: dict) -> dict:
    return {
        "track": x["track"], "kind": x["kind"], "layer": x["layer"], "width_mm": r(x["width_mm"], 4),
        "length_mm": r(x["length_mm"], 4), "mask": x["mask"], "reference": x["reference"],
        "reference_certain": bool(x["reference_certain"]), "z_jlc_ohm": r(x["z_jlc"], 2),
        "z_jlc_band_ohm": [r(x["z_jlc_band"][0], 2), r(x["z_jlc_band"][1], 2)], "z_formula_ohm": r(x["z_formula"], 2),
        "er_eff": r(x["er_eff_jlc"], 3), "loss_db": r(x["loss_db"], 4), "phase_deg": r(x["phase_deg"], 2),
        "verdict": x["verdict"],
    }


def _segments(ln: dict) -> dict:
    by_net: dict[str, list[dict]] = {}
    for x in ln["rows"]:
        by_net.setdefault(x["net"], []).append(x)
    out = {}
    for net, s in sorted(ln["nets"].items()):
        out[net] = {
            "target_ohm": s["target_ohm"], "routed_length_mm": r(s["routed_length_mm"], 3),
            "pieces_length_mm": r(s["pieces_length_mm"], 3), "loss_db": r(s["loss_db"], 4),
            "phase_deg": r(s["phase_deg"], 2), "z_jlc_range_ohm": [r(v, 2) for v in s["z_jlc_range"]],
            "z_formula_range_ohm": [r(v, 2) for v in s["z_formula_range"]], "verdict": s["verdict"],
            "length_by_mask_mm": {k: r(v, 3) for k, v in s["length_by_mask_mm"].items()},
            "no_geometry": sorted(s["no_geometry"]),
            "pieces": [_piece(x) for x in by_net.get(net, [])],
        }
    return out


def _mismatch(ln: dict) -> dict:
    m = ln["stackup_mismatch"]
    return {
        "matches": m["matches"], "board_thickness_mm": m["board_thickness_mm"], "jlc_thickness_mm": m["jlc_thickness_mm"],
        "layers": [{k: x[k] for k in ("board", "jlc", "board_mm", "jlc_mm", "board_er", "jlc_er")} for x in m["layers"]],
        "impact_ohm": [{"width_mm": i["width_mm"], "board_file": r(i["z_board_file"], 2), "jlc_stack": r(i["z_jlc_stack"], 2)}
                       for i in m["impact"]],
    }


def _structs(mod, label: str) -> tuple[list[dict], dict]:
    res = mod.results()
    view = res["view"]
    rows, loss = [], {}
    for s in res["structures"]:
        sm = s["runs"]["fine"]["summary"]
        mc = s["mesh_check"]
        row = {
            "kind": label, "members": s["members"], "view": view, "meshes": mc["meshes"],
            "s11_db": r(sm[f"s11_{view}_db_at_spot"], 2), "s11_db_band_worst": r(sm[f"s11_{view}_db_band_worst"], 2),
            "s21_db": r(sm[f"s21_{view}_db_at_spot"], 3), "power_left_pct": r(sm[f"power_left_{view}_pct_at_spot"], 3),
            "mesh_settled": bool(mc["settled"]), "d_s11_lin": mc["d_s11_lin"], "d_s21_db": mc["d_s21_db"],
            "tolerance": dict(mc["tolerance"]),
        }
        rows.append(row)
        if label == "rf_via":
            loss[",".join(s["members"])] = {"s21_db": row["s21_db"], "s11_db": row["s11_db"], "view": view,
                                            "mesh_settled": row["mesh_settled"]}
    return rows, loss


def _inductance(ind: dict) -> dict:
    return {
        "net": ind["net"], "limit": ind["limit"],
        "pairs": {x["id"]: {"from": x["from"], "to": x["to"], "l_nh": r(x["l_nh"], 3), "low_nh": r(x["low_nh"], 3),
                            "high_nh": r(x["high_nh"], 3), "shortest_path_mm": r(x["path_mm"], 1),
                            "nh_per_mm": r(x["nh_per_mm"], 4), "mesh_settled": bool(x["mesh_settled"])}
                  for x in ind["rows"]},
        "no_geometry": sorted(ind["no_geometry"]),
    }


def _switch(pl: dict) -> dict:
    out = {}
    for s in pl["switch_nodes"]:
        g = s["gaps"]
        out[s["ref"]] = {
            "net": s["net"], "area_mm2": r(s["area_mm2"], 1), "reach_mm": r(s["reach_mm"], 1), "vias": s["vias"],
            "datasheet_minimum_area_mm2": r(s["minimum_area_mm2"], 2), "ratio_to_minimum": r(s["ratio_to_minimum"], 2),
            "nearest_rf_mm": r(g["RF"]["nearest_plan"]["plan_mm"], 1), "nearest_rf_net": g["RF"]["nearest_plan"]["net"],
            "nearest_if_mm": r(g["IF"]["nearest_plan"]["plan_mm"], 1), "nearest_if_net": g["IF"]["nearest_plan"]["net"],
            "verdict": s["verdict"],
        }
    return out


def _breaks(pl: dict) -> dict:
    rows = pl["ground"]["rows"]
    return {x["net"]: {"kind": x["kind"], "length_mm": r(x["length_mm"], 2), "void_mm": r(x["void_mm"], 2),
                       "partial_mm": r(x["partial_mm"], 2), "breaks": x["breaks"]}
            for x in rows if x["void_mm"] > 0 or x["partial_mm"] > 0}


def _screens(dec: dict, pd: dict, rl: dict) -> dict:
    types = rl["join"]["types"]
    by_action: dict[str, int] = {}
    for t in types:
        by_action[t["action"]] = by_action.get(t["action"], 0) + 1
    return {
        "decoupling_pins_by_verdict": dict(sorted(dec["by_verdict"].items())),
        "decoupling_differs": sorted({f"{x['ref']}.{x['pin']}" for x in dec["rows"] if x["verdict"] == "differs"}),
        "exposed_pad_rows_by_verdict": dict(sorted(pd["by_verdict"].items())),
        "exposed_pad_flags": sorted({f"{x['ref']} {x['item']}" for x in pd["rows"] if x["verdict"] == "flag"}),
        "erc_drc_types": len(types), "erc_drc_types_by_action": dict(sorted(by_action.items())),
        "erc_drc_errors_judged": len(rl["join"]["errors"]),
        "erc_drc_undisposed": len(rl["join"]["undisposed_types"]) + len(rl["join"]["undisposed_errors"]),
        "note": "counts of types and rows, never of DRC warnings: solder_mask_bridge jitters by one between runs",
    }


def quantities() -> dict[str, dict]:
    ln = lines.analyse()
    board = EX.read_board()
    checks = EX.compare(board, NL.read())
    nogeo = EX.no_geometry(checks)
    ind = inductance.analyse()
    geo = geometry.analyse()
    pl = placement.analyse()
    dec = decoupling.analyse()
    pd = pads.analyse()
    rl = rules.analyse()
    launches, _ = _structs(sma_launch, "sma_launch")
    vias, via_loss = _structs(rf_via, "rf_via")
    m = geo["match"]
    sp = {x["pair"]: {k: r(x[k], 3) for k in ("pitch_mm", "pitch_wavelengths", "copper_gap_mm", "body_gap_mm")}
          for x in geo["spacing"]["rows"]}

    def q(value, unit, case, deps=None, validity=VALIDITY):
        return {"value": value, "unit": unit, "case": case, "validity_range": validity, "placeholder": False,
                "depends_on": deps or []}

    return {
        "rf_line_segments": q(_segments(ln), "ohm, dB, mm, deg per piece", "jlc_reading (decides) | formula_reading"),
        "rf_stackup_mismatch": q(_mismatch(ln), "mm, ohm", "board_file_stackup | JLC06161H-3313"),
        "rf_transitions": q(launches + vias, "dB", "openEMS, zero-thickness copper, no mask, connector body not modelled",
                            validity=VALIDITY + "; S11 of the board side only"),
        "rf_via_loss": q(via_loss, "dB", "openEMS RF via, each port at its line's impedance (view line)"),
        "v12_trace_inductance": q(_inductance(ind), "nH", "pour as sheet inductance on the JLC stack, 0.2 mm cell"),
        "rx_phase_match": q({
            "rx1_length_mm": r(m["rx1_length_mm"], 3), "rx2_length_mm": r(m["rx2_length_mm"], 3),
            "delta_length_mm": r(m["delta_length_mm"], 3), "delta_phase_deg": r(m["delta_phase_deg"], 2),
            "delta_delay_ps": r(m["delta_delay_ps"], 3), "aoa_error_deg": r(m["aoa_error_deg"], 3),
            "spacing": sp, "limit": m["limit"]}, "mm, deg, ps", "copper only; in-part delays not counted"),
        "buck_switch_nodes": q(_switch(pl), "mm2, mm", "copper to copper on the board plan"),
        "ground_plane_breaks": q(_breaks(pl), "mm", "plane next to the track's layer, filled zones as stored in the file"),
        "no_geometry_parts": q({k: {"reason": v, "affects": NO_GEOMETRY_USERS.get(k, "LAY-06 and any evaluation that needs its pads")}
                                for k, v in sorted(nogeo.items())}, "-", "board file against the netlist"),
        "datasheet_screens": q(_screens(dec, pd, rl), "count", "datasheet pages named per row in coverage"),
    }


def build() -> tuple[dict, str]:
    qs = quantities()
    return qs, HO.producer_hash(_producer_files())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Publish analysis/_shared/handover/layout.yaml")
    ap.add_argument("--check", action="store_true", help="recompute and compare with the committed file")
    ap.add_argument("--show", action="store_true", help="print a summary, write nothing")
    args = ap.parse_args(argv)
    qs, phash = build()
    if args.show:
        print(json.dumps({k: (list(v["value"]) if isinstance(v["value"], dict) else len(v["value"])) for k, v in qs.items()},
                         indent=1, default=str)[:3000])
        return 0
    hp = HO.handover_path("layout")
    if args.check:
        if not hp.is_file():
            print(f"[layout/publish] missing {hp.relative_to(ROOT)}", file=sys.stderr)
            return 1
        doc = yaml.safe_load(hp.read_text()) or {}
        if doc.get("quantities") != json.loads(json.dumps(qs)):
            print(f"[layout/publish] {hp.relative_to(ROOT)} differs from live recomputation; re-run publish.py", file=sys.stderr)
            return 1
        print(f"[layout/publish] check OK ({len(qs)} quantities)")
        return 0
    out = HO.write_handover("layout", producer=PRODUCER, producer_hash_val=phash, quantities=qs, consumes=[])
    print(f"wrote {out.relative_to(ROOT)} ({len(qs)} quantities)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
