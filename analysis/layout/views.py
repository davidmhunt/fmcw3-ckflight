"""The numbers of `coverage.yaml` and the tables of `cards.yaml`, assembled from this domain's models.

Pure presentation: every number below is read from a model result (`models/*.py`, the stored EM runs in
`sim/em/`); nothing is computed twice and nothing is taken from another domain. `survey.py` calls `build_rows`
for the numbers a coverage row reads (`sim/survey.json#rows.<id>`), then `build_tables` for the tables the cards show.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

FREQ_GHZ = 5.8


def r(x, n: int = 3):
    return None if x is None else round(float(x), n)


def slug(net: str) -> str:
    """A coverage row id from a net name: `Net-(U29-RF1+)` -> `u29_rf1p`, `/RF1` -> `rf1`."""
    s = net.replace("Net-(", "")
    s = s[:-1] if net.startswith("Net-(") and s.endswith(")") else s
    s = s.replace("+", "_p").replace("/", "_")
    s = re.sub(r"-$", "_n", s).replace("-", "_")
    s = re.sub(r"[^a-zA-Z0-9]+", "_", s).strip("_").lower()
    return s


def rf_row_id(net: str) -> str:
    return "rf_" + slug(net)


# --------------------------------------------------------------------------------------------------------- LAY-01
def geometry_row(checks: list, nogeo: dict) -> dict:
    """Netlist parts only are counted; a footprint on the board with no netlist part of its reference is listed apart."""
    netlist = [c for c in checks if c.status != "extra_on_board"]
    extra = sorted(c.ref for c in checks if c.status == "extra_on_board")
    n = len(netlist)
    note = ("on the board, not in the netlist: " + ", ".join(extra)) if extra else "no part on the board lacks a netlist part"
    return {"typ": len(nogeo), "corner": f"{len(nogeo)} of {n} netlist parts have no geometry yet",
            "parts_total": n, "parts_screened": n - len(nogeo), "parts_no_geometry": len(nogeo),
            "board_only": extra, "board_only_note": note}


# --------------------------------------------------------------------------------------------------------- LAY-02
def _is_em(piece: dict) -> bool:
    return "in the plane void of" in (piece.get("note") or "")


def rf_rows(ln: dict) -> dict[str, dict]:
    """One row per RF net: the JLC reading (decides) of its line pieces, the pieces in a plane void of an SMA launch
    or an RF via left to the EM runs (LAY-03), and the formula reading beside it."""
    by_net: dict[str, list[dict]] = {}
    for p in ln["rows"]:
        by_net.setdefault(p["net"], []).append(p)
    out = {}
    for net, s in sorted(ln["nets"].items()):
        tgt = s["target_ohm"]
        pcs = by_net[net]
        line = [p for p in pcs if p["mask"] != "pad" and not _is_em(p)]
        em = [p for p in pcs if p["mask"] != "pad" and _is_em(p)]
        row = {"net": net, "target_ohm": tgt, "lo_ohm": r(0.9 * tgt, 2), "hi_ohm": r(1.1 * tgt, 2),
               "routed_length_mm": r(s["routed_length_mm"]), "loss_db": r(s["loss_db"], 4), "phase_deg": r(s["phase_deg"], 1),
               "pieces": len(pcs), "line_pieces": len(line), "em_pieces": len(em),
               "em_length_mm": r(sum(p["length_mm"] for p in em)),
               "uncertain_pieces": sum(1 for p in pcs if p["uncertain"] and (p["mask"] == "uncertain" or not p["reference_certain"])),
               "model_verdict": s["verdict"], "no_geometry": sorted(s["no_geometry"])}
        if line:
            ltot = sum(p["length_mm"] for p in line)
            mean = sum(p["z_jlc"] * p["length_mm"] for p in line) / ltot
            fmean = sum(p["z_formula"] * p["length_mm"] for p in line) / ltot
            w = max(line, key=lambda p: abs(p["z_jlc"] - tgt))
            fw = max(line, key=lambda p: abs(p["z_formula"] - tgt))
            row.update({
                "typ_ohm": r(mean, 2), "worst_ohm": r(w["z_jlc"], 2),
                "unc_ohm": r((w["z_jlc_band"][1] - w["z_jlc_band"][0]) / 2, 2),
                "formula_typ_ohm": r(fmean, 2), "formula_worst_ohm": r(fw["z_formula"], 2),
                "corner": (f"track {w['track']} on {w['layer']}, {w['width_mm']} mm wide, {w['length_mm']:.2f} mm long, "
                           f"mask {w['mask']}, reference {w['reference']}"
                           + (f"; {len(em)} more piece(s), {sum(p['length_mm'] for p in em):.2f} mm, sit in a plane void and are "
                              "judged by the EM runs (LAY-03)" if em else "")),
            })
        else:
            row["corner"] = "no line piece: every piece is on a pad or in a plane void (judged by LAY-03)"
        out[rf_row_id(net)] = row
    return out


def stackup_row(ln: dict) -> dict:
    m = ln["stackup_mismatch"]
    imp = next(i for i in m["impact"] if abs(i["width_mm"] - 0.17) < 1e-6)
    return {"typ_ohm": r(imp["z_jlc_stack"], 2), "worst_ohm": r(imp["z_board_file"], 2),
            "lo_ohm": 45.0, "hi_ohm": 55.0, "matches": m["matches"],
            "layers_differing": sum(1 for x in m["layers"] if x["differs"]), "layers": len(m["layers"]),
            "corner": "0.17 mm microstrip on the first prepreg, formula reading, with the board file's own stackup "
                      "(0.1107 mm, er 4.5)"}


# --------------------------------------------------------------------------------------------------------- LAY-03
def em_rows(launches: list[dict], vias: list[dict]) -> dict[str, dict]:
    out = {}
    for s in launches + vias:
        ref = s["members"][0]
        kind = "launch" if s["kind"] == "sma_launch" else "via"
        out[f"em_{ref.lower()}"] = {
            "ref": ref, "kind": kind, "view": s["view"], "typ_db": s["s11_db"], "s11_db": s["s11_db"],
            "s11_db_band_worst": s["s11_db_band_worst"], "s21_db": s["s21_db"], "d_s11_lin": s["d_s11_lin"],
            "d_s21_db": s["d_s21_db"], "mesh_settled": s["mesh_settled"]}
    allr = launches + vias
    worst = max(allr, key=lambda s: s["d_s11_lin"])
    out["em_mesh"] = {"worst": worst["d_s11_lin"], "limit": worst["tolerance"]["s11_lin"], "ref": worst["members"][0],
                      "s21_worst": max(s["d_s21_db"] for s in allr), "s21_limit": worst["tolerance"]["s21_db"],
                      "n": len(allr), "corner": f"{worst['members'][0]}: {worst['meshes'][1]} against {worst['meshes'][0]} mesh (check against answer)"}
    return out


# --------------------------------------------------------------------------------------------------------- LAY-04
def v12_row(ind: dict) -> dict:
    pr = next(x for x in ind["rows"] if x["id"] == "IN-U21")
    return {"typ_nh": r(pr["l_nh"], 3), "worst_nh": r(pr["high_nh"], 3), "low_nh": r(pr["low_nh"], 3),
            "path_mm": r(pr["path_mm"], 1), "pairs": len(ind["rows"]),
            "corner": f"IN to U21, high end of the stated range; U21's pads are those of the SOT-23-5 on the board, "
                      f"not the netlist's HVSSOP-8 ({', '.join(sorted(ind['no_geometry']))} has no geometry yet)"}


# --------------------------------------------------------------------------------------------------------- LAY-05
def rules_rows(rl: dict) -> dict[str, dict]:
    types, errs, rules = rl["join"]["types"], rl["join"]["errors"], rl["rules"]
    weaker = [x for x in rules if x["verdict"] == "weaker"]
    flagged = [x for x in rules if x["flagged"]]
    vias = rl["board"]["vias"]
    tw = next(x for x in rules if x["label"] == "Min. track width and spacing (1 oz)" and x["rule"] == "min_track_width")
    vd = next(x for x in rules if x["label"] == "Via note 3 (cost)")
    smallest = min(vias["rows"], key=lambda v: v["size"])
    return {
        "erc_drc_types": {"typ": len(types), "undisposed": len(rl["join"]["undisposed_types"]),
                          "n_fix": sum(1 for t in types if t["action"] == "fix"),
                          "n_exclude": sum(1 for t in types if t["action"] == "exclude"),
                          "n_accept": sum(1 for t in types if t["action"] == "accept"),
                          "n_per_error": sum(1 for t in types if t["action"] == "per_error")},
        "erc_drc_errors": {"typ": len(errs), "undisposed": len(rl["join"]["undisposed_errors"]),
                           "n_fix": sum(1 for e in errs if e["action"] == "fix"),
                           "n_exclude": sum(1 for e in errs if e["action"] == "exclude")},
        "jlc_track_width": {"typ": r(rl["board"]["min_track_width"], 4), "limit": tw["limit"],
                            "corner": "narrowest track of the board file (the project's rule is the same 0.1016 mm)"},
        "jlc_via_size": {"typ": r(smallest["size"], 3), "limit": vd["limit"], "n_vias": vias["n_vias"],
                         "n_smallest": sum(v["n"] for v in vias["rows"] if v["size"] == smallest["size"]),
                         "n_extra_cost": vias["n_extra_cost"],
                         "corner": f"smallest via land of the board file ({smallest['size']} mm, hole {smallest['drill']} mm), "
                                   "JLC charges extra under 0.45 mm for a 0.2 or 0.25 mm hole"},
        "jlc_rules": {"typ": len(rules), "worst": len(weaker), "n_flagged": len(flagged), "n_weaker": len(weaker),
                      "corner": f"{len(weaker)} of {len(rules)} JLC limits are looser in the project than JLC's"},
    }


# --------------------------------------------------------------------------------------------------------- LAY-06
def _window_max(row: dict, lo_uf: float, hi_uf) -> float:
    vals = [c["uf"] for c in row["within"] if c["uf"] >= lo_uf * 0.999 and (hi_uf is None or c["uf"] <= hi_uf * 1.001)]
    return max(vals, default=0.0)


def dec_rows(dec: dict) -> dict[str, dict]:
    rows = dec["rows"]
    out = {}
    for ref in ("U17", "U18", "U19"):
        x = next(p for p in rows if p["ref"] == ref and p["verdict"] == "differs")
        win = x["limits"]["need"][1]
        out[f"dec_{ref.lower()}_vin"] = {
            "worst": r(_window_max(x, win[0], win[1]), 4), "limit": win[0], "ref": ref, "pin": x["pin"],
            "total_uf": r(x["total_uf"], 3), "nearest": x["nearest"]["ref"], "nearest_uf": x["nearest"]["uf"],
            "corner": f"{ref} pin {x['pin']} (VIN): largest capacitor of 0.05 to 0.5 uF within {dec['radius_mm']:g} mm"}
    pins = [p for p in rows if p["ref"] == "U29" and p["verdict"] == "differs"]
    out["dec_u29_vpos"] = {
        "worst": max((_window_max(p, 5e-6, 2e-5) * 1e6 for p in pins), default=0.0), "limit": 5.0, "ref": "U29",
        "pins": sorted(p["pin"] for p in pins),
        "corner": f"U29 pins {', '.join(sorted(p['pin'] for p in pins))} (VPOS): largest capacitor of 5 to 20 pF "
                  f"within {dec['radius_mm']:g} mm"}
    by = dec["by_verdict"]
    out["dec_met"] = {"typ": by.get("meets", 0), "corner": "pins whose datasheet requirement the board meets"}
    out["dec_no_limit"] = {"typ": by.get("no_limit", 0), "corner": "pins whose datasheet gives no value or distance"}
    out["dec_no_geometry"] = {"typ": by.get("no_geometry", 0), "corner": "pins of parts with no geometry yet"}
    return out


# --------------------------------------------------------------------------------------------------------- LAY-07
def pad_rows(pd: dict) -> dict[str, dict]:
    def item(ref, name):
        return next(x for x in pd["rows"] if x["ref"] == ref and x["item"] == name)

    c, d, v1, v2 = item("U1", "ep_clear"), item("U1", "via_drill"), item("U14", "via_count"), item("U40", "via_count")
    by = pd["by_verdict"]
    return {
        "ep_u1_clearance": {"worst": r(c["board"], 3), "limit": c["datasheet"], "corner": "U1 ADF4158: pad-pattern edge to thermal pad"},
        "ep_u1_via_drill": {"worst": r(d["board"], 3), "lo": d["datasheet"], "hi": d["hi"], "corner": "U1 ADF4158: via hole"},
        "ep_u14_via_count": {"worst": v1["board"], "limit": v1["datasheet"], "corner": "U14 QPA9501: vias in the exposed pad"},
        "ep_u40_via_count": {"worst": v2["board"], "limit": v2["datasheet"], "corner": "U40 W25Q128JV: vias in the exposed pad"},
        "ep_differs": {"typ": by.get("differs", 0), "corner": "land-pattern dimensions more than the tolerance from the datasheet's"},
        "ep_met": {"typ": by.get("meets", 0) + by.get("no_limit", 0), "n_meets": by.get("meets", 0),
                   "n_no_limit": by.get("no_limit", 0), "corner": "items inside the tolerance, or with no datasheet value"},
    }


# --------------------------------------------------------------------------------------------------------- LAY-08
def switch_rows(pl: dict) -> dict[str, dict]:
    out = {}
    for s in pl["switch_nodes"]:
        out[f"sw_{s['ref'].lower()}"] = {
            "typ": r(s["area_mm2"], 1), "reach_mm": r(s["reach_mm"], 1), "vias": s["vias"],
            "nearest_rf_mm": r(s["gaps"]["RF"]["nearest_plan"]["plan_mm"], 1), "nearest_if_mm": r(s["gaps"]["IF"]["nearest_plan"]["plan_mm"], 1)}
    near_rf = min(pl["switch_nodes"], key=lambda s: s["gaps"]["RF"]["nearest_plan"]["plan_mm"])
    near_if = min(pl["switch_nodes"], key=lambda s: s["gaps"]["IF"]["nearest_plan"]["plan_mm"])
    out["sw_to_rf"] = {"typ": r(near_rf["gaps"]["RF"]["nearest_plan"]["plan_mm"], 1), "ref": near_rf["ref"],
                       "net": near_rf["gaps"]["RF"]["nearest_plan"]["net"]}
    out["sw_to_if"] = {"typ": r(near_if["gaps"]["IF"]["nearest_plan"]["plan_mm"], 1), "ref": near_if["ref"],
                       "net": near_if["gaps"]["IF"]["nearest_plan"]["net"]}
    g = pl["ground"]
    for kind in ("RF", "IF"):
        rows = [x for x in g["rows"] if x["kind"] == kind]
        br = [b for b in g["breaks"] if b["kind"] == kind]
        out[f"ground_{kind.lower()}"] = {
            "typ": r(sum(x["void_mm"] for x in rows), 2), "worst": r(sum(b["length_mm"] for b in br if b["verdict"] != "explained"), 2),
            "nets": len(rows), "nets_with_break": sum(1 for x in rows if x["void_mm"] > 0 or x["partial_mm"] > 0),
            "breaks": len(br), "explained": sum(1 for b in br if b["verdict"] == "explained"),
            "partial_mm": r(sum(x["partial_mm"] for x in rows), 2)}
    return out


# --------------------------------------------------------------------------------------------------------- LAY-09
def _limits():
    """tools/limits.py: the user's RX array limits (REQ-12, REQ-13), never typed here."""
    tools = str(Path(__file__).resolve().parents[2] / "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    import limits as LM
    return LM.load("default")


def rx_rows(geo: dict) -> dict[str, dict]:
    m = geo["match"]
    sp = {x["pair"]: x for x in geo["spacing"]["rows"]}
    rxrx = sp["P1-P2"]
    nearest = min(geo["spacing"]["rows"], key=lambda x: x["pitch_mm"])
    lims = _limits()
    return {
        "rx_match": {"typ": r(abs(m["delta_phase_deg"]), 3), "limit_deg": lims["rx_phase_match_max_deg"]["value"], "delta_length_mm": r(m["delta_length_mm"], 4),
                     "delta_delay_ps": r(abs(m["delta_delay_ps"]), 3), "aoa_error_deg": r(m["aoa_error_deg"], 3),
                     "rx1_length_mm": r(m["rx1_length_mm"], 3), "rx2_length_mm": r(m["rx2_length_mm"], 3),
                     "corner": "copper length of the RX1 chain against RX2, from the SMA to the mixer legs; in-part delays not counted"},
        "connector_pitch": {"typ": r(rxrx["pitch_mm"], 2), "nearest_mm": r(nearest["pitch_mm"], 2),
                            "lo_mm": lims["rx_pitch_min_mm"]["value"], "hi_mm": lims["rx_pitch_max_mm"]["value"],
                            "corner": f"RX1 to RX2 pitch ({rxrx['pitch_wavelengths']:.3f} wavelengths at 5.8 GHz)",
                            "copper_gap_mm": r(rxrx["copper_gap_mm"], 2), "body_gap_mm": r(rxrx["body_gap_mm"], 2)},
    }


# --------------------------------------------------------------------------------------------------------- tables
def f(x, n: int = 2) -> str:
    return "-" if x is None else f"{x:.{n}f}"


def build_tables(m: dict, rows: dict, status: dict[str, str]) -> dict[str, list[dict]]:
    ln, ind, pl, rl, dec, pd, geo = m["lines"], m["inductance"], m["placement"], m["rules"], m["decoupling"], m["pads"], m["geometry"]
    T: dict[str, list[dict]] = {}
    T["no_geometry"] = [{"ref": k, "reason": v, "affects": m["no_geometry_affects"].get(k, "LAY-06 and any evaluation that needs its pads")}
                        for k, v in sorted(m["no_geometry"].items())]
    rf = []
    for net, s in sorted(ln["nets"].items()):
        rid = rf_row_id(net)
        row = rows[rid]
        rf.append({"net": net, "target": f"{s['target_ohm']:.0f}", "jlc": f"{f(row.get('typ_ohm'))} ({f(row.get('worst_ohm'))})",
                   "formula": f"{f(row.get('formula_typ_ohm'))} ({f(row.get('formula_worst_ohm'))})",
                   "length": f(s["routed_length_mm"]), "loss": f(s["loss_db"], 3), "phase": f(s["phase_deg"], 0),
                   "status": status.get(rid, "")})
    T["rf_nets"] = rf
    ports = {"/LO", "/RF1", "/RF2"}
    T["rf_nets_ports"] = [x for x in rf if x["net"] in ports]
    T["rf_nets_balun"] = [x for x in rf if x["target"] == "25"]
    T["rf_nets_chain"] = [x for x in rf if x["net"] not in ports and x["target"] != "25"]
    T["rf_nets_balun_a"] = [x for x in T["rf_nets_balun"] if "U29" not in x["net"]]
    T["rf_nets_balun_b"] = [x for x in T["rf_nets_balun"] if "U29" in x["net"]]
    T["rf_nets_chain_a"] = T["rf_nets_chain"][:7]
    T["rf_nets_chain_b"] = T["rf_nets_chain"][7:13]
    T["rf_nets_chain_c"] = T["rf_nets_chain"][13:]
    T["rf_uncertain"] = [{"net": u["net"], "track": str(u["track"]), "length": f(u["length_mm"], 2), "mask": u["mask"],
                          "reference": u["reference"], "why": "; ".join(u["why"])} for u in ln["uncertain"]]
    mm = ln["stackup_mismatch"]
    T["stackup"] = [{"board": x["board"], "jlc": x["jlc"], "board_mm": f(x["board_mm"], 4), "jlc_mm": f(x["jlc_mm"], 4),
                     "board_er": f(x["board_er"], 1) if x["board_er"] else "-", "jlc_er": f(x["jlc_er"], 2) if x["jlc_er"] else "-",
                     "differs": "yes" if x["differs"] else "no"} for x in mm["layers"]]
    T["stackup_impact"] = [{"width": f(i["width_mm"], 3), "board_file": f(i["z_board_file"]), "jlc": f(i["z_jlc_stack"]),
                            "delta": f(i["z_board_file"] - i["z_jlc_stack"])} for i in mm["impact"]]
    T["calibration"] = [{"kind": c["type"], "mask": c["mask"], "gap": f(c["gap_mm"], 2) if c["gap_mm"] is not None else "-",
                         "jlc_ohm": f(c["z_ohm"]), "jlc_w": f(c["width_jlc_mm"], 4), "model_w": f(c["width_model_mm"], 4),
                         "dz": f(c["dz_ohm"], 2)} for c in ln["calibration"]["rows"]]
    T["em"] = [{"ref": k.replace("em_", "").upper(), "kind": v["kind"], "s11": f(v["s11_db"], 1), "s11w": f(v["s11_db_band_worst"], 1),
                "s21": f(v["s21_db"], 3), "ds11": f(v["d_s11_lin"], 4), "ds21": f(v["d_s21_db"], 3),
                "settled": "yes" if v["mesh_settled"] else "no"} for k, v in rows.items() if k.startswith("em_") and k != "em_mesh"]
    T["v12"] = [{"pair": x["id"], "l": f(x["l_nh"], 3), "range": f"{x['low_nh']:.3f} to {x['high_nh']:.3f}", "path": f(x["path_mm"], 1),
                 "per_mm": f(x["nh_per_mm"], 4), "mesh": f"{100 * x['mesh_change']:.1f} %" if x["mesh_change"] is not None else "-"}
                for x in ind["rows"]]
    T["erc_drc_types"] = [{"check": t["check"].upper(), "type": t["type"], "count": str(t["count"]), "action": t["action"],
                           "reason": t["reason"]} for t in rl["join"]["types"]]
    T["erc_drc_errors"] = [{"id": e["id"], "type": e["type"], "action": e["action"], "what": "; ".join(e["items"]),
                            "reason": e["reason"]} for e in rl["join"]["errors"]]
    labels = [x["label"] for x in rl["rules"]]
    T["jlc_rules"] = [{"rule": x["label"] + (f" ({x['rule'].replace('min_', '').replace('_', ' ')})" if labels.count(x["label"]) > 1 and x["rule"] else ""),
                       "jlc": f(x["limit"], 3) if x["limit"] is not None else "-",
                       "project": f(x["project"], 4) if x["project"] is not None else "not set", "verdict": x["verdict"],
                       "mark": x["mark"]} for x in rl["rules"]]
    T["vias"] = [{"land": f(v["size"], 3), "hole": f(v["drill"], 3), "n": str(v["n"]), "ring": f(v["ring"], 3),
                  "extra_cost": "yes" if v["extra_cost"] else "no"} for v in rl["board"]["vias"]["rows"]]
    T["dec_pins"] = [{"pin": f"{x['ref']} {x['pin']} {x['group']}", "net": x["net"], "verdict": x["verdict"],
                      "nearest": f"{x['nearest']['ref']} {x['nearest']['value']} {x['nearest']['distance_mm']:.1f} mm" if x["nearest"] else "-",
                      "total": f(x["total_uf"], 3) if x["total_uf"] is not None else "-", "page": f"{x['src']} p{x['page']}"}
                     for x in dec["rows"] if x["verdict"] in ("differs", "meets")]
    T["pad_items"] = [{"part": x["ref"], "item": x["item"], "board": f(x["board"], 3), "datasheet": f(x["datasheet"], 3),
                       "verdict": x["verdict"], "delta": x["delta_text"], "page": f"{x['src']} p{x['page']}"}
                      for x in pd["rows"] if x["verdict"] in ("flag", "differs")]
    T["switch"] = [{"ref": s["ref"], "net": s["net"], "area": f(s["area_mm2"], 1), "reach": f(s["reach_mm"], 1), "vias": str(s["vias"]),
                    "rf": f"{s['gaps']['RF']['nearest_plan']['plan_mm']:.1f} ({s['gaps']['RF']['nearest_plan']['net']})",
                    "if": f"{s['gaps']['IF']['nearest_plan']['plan_mm']:.1f} ({s['gaps']['IF']['nearest_plan']['net']})"}
                   for s in pl["switch_nodes"]]
    T["ground"] = [{"net": x["net"], "kind": x["kind"], "length": f(x["length_mm"], 1), "void": f(x["void_mm"], 2),
                    "partial": f(x["partial_mm"], 2), "breaks": str(x["breaks"])}
                   for x in pl["ground"]["rows"] if x["void_mm"] > 0 or x["partial_mm"] > 0]
    T["rx"] = [{"pair": x["pair"], "kind": x["kind"], "pitch": f(x["pitch_mm"], 2), "wl": f(x["pitch_wavelengths"], 3),
                "gap": f(x["copper_gap_mm"], 2), "body": f(x["body_gap_mm"], 2)} for x in geo["spacing"]["rows"]]
    return T

