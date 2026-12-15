"""Pure netlist walker & supply-pin voltage evaluator for all 39 `(rail, part, pin_group)` rows."""
from __future__ import annotations

import re
from collections import deque
from typing import Any

from analysis._shared import netlist as NL
from analysis._shared.parts import consumers as CONS
from analysis._shared.parts import passives as PAS
from .common import ALL_CASES, HEADLINE_CASE, RAIL_NETS, res_scale_bounds

SERIES_BEAD_PREFIX = "FB"
SERIES_CHOKE_REFS = {"L1", "L2", "L3", "L4"}
SERIES_RES_REFS = {"R22", "R23", "R302"}  # R22/R23 (100 ohm U11/U16 V_ENABLE); R302 (27 ohm U14 VCC1 stage-1 bias)

# Finding ownership map for Rule 9 flagged rows (verified against spec/findings.yaml)
PIN_FINDINGS: dict[tuple[str, str, str], str] = {
    ("1V0", "U30", "vccint"): "P1",
    ("5V6", "U22", "in"): "P10",
    ("5V", "U29", "vpos"): "P14",
    ("5V", "U1", "vp"): "P14",
    ("5V", "U14", "vcc"): "T3",
    ("3V3A", "U1", "avdd"): "P15",
    ("3V3A", "U45", "vplus"): "P15",
    ("1V8", "U30", "vccaux"): "P16",
    ("3V3D", "U8", "ovdd"): "I13",
    ("3V0", "U9", "vcc"): "P17",
    ("3V0", "U13", "vcc"): "P17",
    ("3V0", "U11", "vcc"): "P17",
    ("3V0", "U16", "vcc"): "P17",
}


def walk_rail_consumers(nl: NL.Netlist, rail_name: str, rail_net: str) -> dict[str, dict[str, Any]]:
    """Walk the live netlist from `rail_net` through series `FB*`, `L1..L4`, `R22/R23/R302` to powered ICs,
    tracking series beads & resistors per individual pin so distinct pin groups on one IC never cross-contaminate.
    """
    visited_nets: set[str] = {rail_net}
    queue: deque[tuple[str, tuple[str, ...], tuple[str, ...]]] = deque([(rail_net, (), ())])
    found: dict[str, dict[str, Any]] = {}
    stop_nets = (set(RAIL_NETS.values()) - {rail_net}) | {"GND"}

    while queue:
        net, beads, sres = queue.popleft()
        for ref, pin in nl.nets.get(net, []):
            if (rail_name, ref) in CONS.CONSUMER_PIN_SPECS:
                rec = found.setdefault(ref, {"pin_paths": {}, "nets": set()})
                pp = rec["pin_paths"].setdefault(pin, {"beads": set(), "series_r": set(), "nets": set()})
                pp["beads"].update(beads)
                pp["series_r"].update(sres)
                pp["nets"].add(net)
                rec["nets"].add(net)
            is_bead = ref.startswith(SERIES_BEAD_PREFIX) and ref != "FB11"
            is_choke = ref in SERIES_CHOKE_REFS
            is_sres = ref in SERIES_RES_REFS
            if is_bead or is_choke or is_sres:
                for op, onet in nl.byref[ref].items():
                    if op == pin or onet in stop_nets or onet in visited_nets:
                        continue
                    visited_nets.add(onet)
                    queue.append((onet, beads + ((ref,) if is_bead else ()), sres + ((ref,) if is_sres else ())))
    out: dict[str, dict[str, Any]] = {}
    for ref, info in sorted(found.items()):
        p_paths = {
            p: {
                "beads": sorted(d["beads"]),
                "series_r": sorted(d["series_r"]),
                "nets": sorted(d["nets"]),
            }
            for p, d in sorted(info["pin_paths"].items(), key=lambda kv: (len(kv[0]), kv[0]))
        }
        out[ref] = {
            "pins": list(p_paths),
            "pin_paths": p_paths,
            "beads": sorted({b for d in p_paths.values() for b in d["beads"]}),
            "series_r": sorted({r for d in p_paths.values() for r in d["series_r"]}),
            "nets": sorted(info["nets"]),
        }
    return out


def _spec_pin_subset(spec: CONS.PinLimitSpec, cinfo: dict[str, Any]) -> tuple[list[str], list[str], list[str]]:
    """Return `(pins, beads, series_r)` scoped strictly to the pins belonging to `spec`."""
    m = re.search(r"pins?\s+([0-9,\s]+)", spec.pin_group, re.I)
    if m:
        wanted = {tok.strip() for tok in m.group(1).split(",") if tok.strip()}
        matched = [p for p in cinfo["pins"] if p in wanted]
        if matched:
            p_paths = cinfo["pin_paths"]
            return (
                matched,
                sorted({b for p in matched for b in p_paths[p]["beads"]}),
                sorted({r for p in matched for r in p_paths[p]["series_r"]}),
            )
    return cinfo["pins"], cinfo["beads"], cinfo["series_r"]


def evaluate(
    nl: NL.Netlist,
    rails: dict[str, dict[str, Any]],
    *,
    amb_min_c: float,
) -> list[dict[str, Any]]:
    """Evaluate every `(rail, part, pin_group)` supply pin discovered from the live netlist."""
    pin_rows: list[dict[str, Any]] = []
    seen_spec_keys: set[tuple[str, str]] = set()

    for rail_name, rail_net in RAIL_NETS.items():
        r_info = rails[rail_name]
        consumers = walk_rail_consumers(nl, rail_name, rail_net)
        for ref, cinfo in consumers.items():
            seen_spec_keys.add((rail_name, ref))
            for spec in CONS.CONSUMER_PIN_SPECS[(rail_name, ref)]:
                spec_pins, spec_beads, spec_sres = _spec_pin_subset(spec, cinfo)
                has_fb4 = "FB4" in spec_beads
                has_r302 = "R302" in spec_sres
                has_blm = any(b != "FB4" for b in spec_beads)
                bead_drop_typ = (spec.i_bead_typ_a * PAS.BLM18PG_DCR_INIT_MAX_OHM) if has_blm else 0.0
                bead_drop_max = (spec.i_bead_max_a * PAS.BLM18PG_DCR_POST_MAX_OHM) if has_blm else 0.0

                sres_drop_typ = 0.0
                sres_drop_max = 0.0
                sres_note = ""
                if spec.row_key == "ven" and spec_sres:
                    sr_ref = spec_sres[0]
                    sr_nom = nl.r(sr_ref)
                    _, sr_hi_s = res_scale_bounds(PAS.R0402_TOL, PAS.R0402_TCR_PPM_C, amb_min_c, PAS.R0402_T_MAX_C)
                    sres_drop_typ = 0.0023 * sr_nom
                    sres_drop_max = 0.0030 * sr_nom * sr_hi_s
                    sres_note = f"{sr_ref} ({sr_nom:g} ohm): {sres_drop_max*1000:.0f} mV max drop at 3.0 mA"
                elif has_r302:
                    r302_nom = nl.r("R302")
                    sres_note = f"R302 ({r302_nom:g} ohm) feeds VCC1 pin 20; QPA9501 sheet gives total Icc only (no per-stage VCC1 current split; P12)"

                drop_typ = bead_drop_typ + sres_drop_typ
                drop_max = bead_drop_max + sres_drop_max
                half_rip = r_info["ripple_pp_v"] / 2.0

                p_cases: dict[str, Any] = {}
                for cname in ALL_CASES:
                    rc = r_info["cases"][cname]
                    p_lo = (rc["nom"] - drop_typ) if cname == "typ" else (rc["min"] - half_rip - drop_max)
                    p_hi = rc["nom"] if cname == "typ" else (rc["max"] + half_rip)
                    m_lo = p_lo - spec.rec_min_v
                    m_hi = spec.rec_max_v - p_hi
                    m_abs = (spec.abs_max_v - p_hi) if spec.abs_max_v is not None else None
                    p_cases[cname] = {
                        "pin_min_v": round(p_lo, 6),
                        "pin_max_v": round(p_hi, 6),
                        "margin_lo_v": round(m_lo, 6),
                        "margin_hi_v": round(m_hi, 6),
                        "margin_v": round(min(m_lo, m_hi), 6),
                        "abs_margin_v": round(m_abs, 6) if m_abs is not None else None,
                    }

                hw = p_cases[HEADLINE_CASE]
                typ_v = round(p_cases["typ"]["pin_min_v"], 6)
                m_lo, m_hi = hw["margin_lo_v"], hw["margin_hi_v"]
                if m_lo <= m_hi:
                    worst_v, governing, margin_v = hw["pin_min_v"], "low", m_lo
                else:
                    worst_v, governing, margin_v = hw["pin_max_v"], "high", m_hi

                band_w = spec.rec_max_v - spec.rec_min_v
                margin_rel = 100.0 * margin_v / band_w
                out_of_range = has_fb4
                status = "Gap" if margin_v < 0 else ("Marginal" if margin_rel < 10.0 else "Meets")
                needs_depth = (status in ("Gap", "Marginal")) or out_of_range
                fid = PIN_FINDINGS.get((rail_name, ref, spec.row_key))

                corner_bits = [f"{HEADLINE_CASE} ({governing} end)"]
                if bead_drop_max > 0:
                    corner_bits.append(f"bead -{bead_drop_max*1000:.1f} mV")
                if sres_drop_max > 0:
                    corner_bits.append(f"series R -{sres_drop_max*1000:.0f} mV")
                if has_fb4:
                    corner_bits.append("FB4 drop 0 mV (missing sheet T3)")

                val_note = r_info["validity_range"]
                if sres_note:
                    val_note += f"; {sres_note}"
                if spec.note:
                    val_note += f"; {spec.note}"

                pin_rows.append({
                    "id": f"pin_{rail_name.lower()}_{ref.lower()}_{spec.row_key}",
                    "rail": rail_name,
                    "net": rail_net,
                    "ref": ref,
                    "mpn": nl.comps[ref]["mpn"],
                    "pin_group": spec.pin_group,
                    "pins": spec_pins,
                    "beads": spec_beads,
                    "series_r": spec_sres,
                    "bead_drop_max_mv": round(bead_drop_max * 1000.0, 1),
                    "series_r_drop_max_mv": round(sres_drop_max * 1000.0, 1),
                    "total_drop_max_mv": round(drop_max * 1000.0, 1),
                    "rec_min_v": spec.rec_min_v,
                    "rec_max_v": spec.rec_max_v,
                    "abs_max_v": spec.abs_max_v,
                    "limit_type": spec.limit_type,
                    "sheet": spec.sheet,
                    "rec_page": spec.rec_page,
                    "abs_page": spec.abs_page,
                    "typ": typ_v,
                    "worst": worst_v,
                    "pin_min_v": hw["pin_min_v"],
                    "pin_max_v": hw["pin_max_v"],
                    "governing": governing,
                    "unit": "V",
                    "margin": round(margin_v, 6),
                    "margin_mv": round(margin_v * 1000.0, 1),
                    "margin_lo_mv": round(m_lo * 1000.0, 1),
                    "margin_hi_mv": round(m_hi * 1000.0, 1),
                    "abs_margin_mv": round(hw["abs_margin_v"] * 1000.0, 1) if hw["abs_margin_v"] is not None else None,
                    "margin_rel_pct": round(margin_rel, 2),
                    "corner": ", ".join(corner_bits),
                    "validity_range": val_note,
                    "out_of_range": (
                        "FB4 (BLM18KG221SN1D) datasheet missing (T3) & R302 (27 ohm) VCC1 current split unstated (P12); 0 mV drop assumed"
                        if (has_fb4 and has_r302)
                        else ("FB4 (BLM18KG221SN1D) datasheet missing (T3); 0 mV drop assumed" if has_fb4 else False)
                    ),
                    "status": status,
                    "needs_depth": needs_depth,
                    "finding": fid if (needs_depth or fid) else None,
                    "uses_handover": ["thermal.local_temperature"] if r_info["uses_thermal_handover"] else [],
                    "placeholder": r_info["placeholder"],
                    "cases": p_cases,
                })

    missing_walk = sorted(set(CONS.CONSUMER_PIN_SPECS) - seen_spec_keys)
    if missing_walk:
        raise RuntimeError(f"netlist walk did not reach expected consumers: {missing_walk}")
    return pin_rows
