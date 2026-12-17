"""brd-02 step 1: the inputs of `analysis/thermal/`, read and never recomputed.

Dissipation per part comes only from `analysis/_shared/handover/power.yaml` (`dissipation_per_part`); the two film
coefficients and the FPGA junction bound from `analysis/_shared/corners.yaml`; the ambient from `spec/targets.yaml`
(REQ-05); part positions from `analysis/_shared/board.py`; the copper layers from `analysis/_shared/stackup.yaml`.

Every part of the netlist gets one record with a `heat` class that says where its dissipation stands:

  published        a row in power.yaml: typical and maximum dissipation in W
  flagged_no_row   makes heat (IC, oscillator, inductor, bead, diode, RF attenuator or coupler) and power.yaml has no
                   row: dissipation is None, never zero, and the part is a flagged row (Step 1 of brd-02)
  flagged_unknown  a power.yaml row that says the dissipation could not be computed (basis "not computed"): the row's
                   zero is "unknown", not "none", so the part is flagged
  passive_no_row   a resistor or capacitor with no row (no DC current path published, or ripple loss unmodelled):
                   dissipation None; it still gets a local temperature, as a part riding on the plate
  no_heat          connector, jumper, switch, via or test pad: no dissipation, local temperature still reported
  non_part         a layout object that is not a component (solder pad, RF via)

Pure functions over dictionaries; `load()` reads the files, `build()` takes them as arguments so tests can pass fakes.
"""
from __future__ import annotations

import itertools
import pathlib
import sys

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[3]
SHARED = ROOT / "analysis" / "_shared"
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import handover as HO  # noqa: E402
import targets as TG  # noqa: E402

from analysis._shared import board as BD  # noqa: E402

CORNERS = SHARED / "corners.yaml"
STACKUP = SHARED / "stackup.yaml"

# Refdes prefix of parts that make heat when they carry current or RF, with no row published.
HEAT_PREFIXES = ("U", "Y", "L", "FB", "D", "Z", "Q")
PASSIVE_PREFIXES = ("R", "C")
NO_HEAT_PREFIXES = ("JP", "P", "SW", "CON", "J", "F")
NON_PART_FOOTPRINTS = ("SolderPad", "RF_via")
# U15 is an SMA connector; it carries RF, not heat.
NO_HEAT_REFS = ("U15",)

# The four ambient cases of Step 3: 0, 25 and 70 C and the -40 and 85 C goal; keys are the case ids.
AMBIENT_CASES = (
    ("req_min", "ambient_min_c", "0 C, required minimum (REQ-05)"),
    ("typ", None, "25 C, typical"),
    ("req_max", "ambient_max_c", "70 C, required maximum (REQ-05)"),
    ("goal_min", "ambient_goal_min_c", "-40 C, goal minimum (REQ-05)"),
    ("goal_max", "ambient_goal_max_c", "85 C, goal maximum (REQ-05)"),
)


def prefix(ref: str) -> str:
    """Leading letters of a reference designator (`FB12` -> `FB`)."""
    return "".join(itertools.takewhile(str.isalpha, ref))


def classify(ref: str, part: dict, row: dict | None) -> tuple[str, str]:
    """Return `(heat class, reason)` of one netlist part given its power.yaml row, if any."""
    fp = str(part.get("fp") or "") + " " + str(part.get("pcb_footprint") or "")
    if any(s in fp for s in NON_PART_FOOTPRINTS):
        return "non_part", "solder pad or RF via: a layout object, not a component"
    if row is not None:
        if row.get("typ_w") == 0 and row.get("max_w") == 0 and str(row.get("basis", "")).startswith("not computed"):
            return "flagged_unknown", f"power.yaml row is zero because it is not computed: {row['basis']}"
        return "published", "dissipation from power.yaml dissipation_per_part"
    p = prefix(ref)
    if ref in NO_HEAT_REFS or p in NO_HEAT_PREFIXES:
        return "no_heat", "connector, jumper, switch or via: no dissipation of its own"
    if p in HEAT_PREFIXES:
        return "flagged_no_row", "makes heat and power.yaml has no dissipation row for it"
    if p in PASSIVE_PREFIXES:
        return "passive_no_row", "resistor or capacitor with no power.yaml row: no dissipation published, not zero"
    return "flagged_no_row", f"refdes class {p!r} is not classified and power.yaml has no row for it"


def ambient(ts: dict, corners: dict) -> dict:
    """Ambient cases in degC from spec/targets.yaml (REQ-05); the typical 25 C is from corners.yaml."""
    out = {}
    for case, key, label in AMBIENT_CASES:
        t = corners["ambient"]["typ_c"] if key is None else TG.value(ts, key)
        out[case] = {"t_c": float(t), "label": label}
    return out


def film(corners: dict) -> dict:
    th = corners["thermal"]
    return {
        "still": {"h_w_m2k": float(th["h_still_w_m2k"]), "label": "still air, pessimistic"},
        "vented": {"h_w_m2k": float(th["h_vented_w_m2k"]), "label": "vented, the likely drone case"},
        "fpga_tj_max_c": float(th["fpga_tj_max_c"]),
        "source": th["source"],
    }


def copper(stackup: dict) -> list[dict]:
    """Copper layers top to bottom with thickness in metres."""
    return [{"name": ly["name"], "thickness_m": ly["thickness_mm"] * 1e-3, "material": ly["material"]}
            for ly in stackup["layers"] if ly["kind"] == "copper"]


def dissipation(value: list[dict], meta: dict) -> dict[str, dict]:
    """power.yaml `dissipation_per_part` rows keyed by ref, each carrying the quantity's placeholder flag."""
    out = {}
    for r in value:
        out[r["ref"]] = {**r, "placeholder": bool(meta.get("is_placeholder", False))}
    return out


def parts(bom: dict[str, dict], rows: dict[str, dict]) -> dict[str, dict]:
    """One record per netlist part: position, face, heat class, dissipation in W (None when unpublished)."""
    out = {}
    for ref, p in sorted(bom.items()):
        row = rows.get(ref)
        heat, reason = classify(ref, p, row)
        placed = bool(p.get("placed"))
        rec = {
            "ref": ref, "value": p.get("value"), "mpn": p.get("mpn"), "sheet": p.get("sheet"),
            "footprint": p.get("pcb_footprint") or p.get("fp"),
            "placed": placed, "x_mm": p.get("x_mm"), "y_mm": p.get("y_mm"), "layer": p.get("layer"),
            "bottom": bool(p.get("bottom")) if placed else None,
            "heat": heat, "heat_reason": reason,
            "typ_w": None, "max_w": None, "kind": None, "rail": None, "basis": None,
            "assumed": False, "finding": None, "placeholder": False,
            "position_flag": None if placed else "not on the board file (netlist part with no footprint): no local temperature until placed",
        }
        if row is not None and heat == "published":
            rec.update({k: row[k] for k in ("typ_w", "max_w", "kind", "rail", "basis", "assumed", "finding", "placeholder")})
        elif row is not None:
            rec.update({k: row[k] for k in ("kind", "rail", "basis", "assumed", "finding", "placeholder")})
        if p.get("value") and p.get("mpn") and heat != "non_part" and str(p["value"]) != str(p["mpn"]) and ref.startswith("U"):
            rec["value_mpn_differ"] = True
        out[ref] = rec
    return out


def board_extent(recs: dict[str, dict]) -> dict:
    """Bounding box of the placed parts, mm, and the count on each face."""
    pts = [(r["x_mm"], r["y_mm"]) for r in recs.values() if r["placed"] and r["heat"] != "non_part"]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    placed = [r for r in recs.values() if r["placed"] and r["heat"] != "non_part"]
    return {"x_min_mm": min(xs), "x_max_mm": max(xs), "y_min_mm": min(ys), "y_max_mm": max(ys),
            "n_top": sum(1 for r in placed if not r["bottom"]), "n_bottom": sum(1 for r in placed if r["bottom"])}


def build(*, ts: dict, corners: dict, stackup: dict, dissipation_value: list[dict], dissipation_meta: dict,
          bom: dict[str, dict]) -> dict:
    """Assemble every input from already-read files (tests pass fakes here)."""
    rows = dissipation(dissipation_value, dissipation_meta)
    recs = parts(bom, rows)
    unmatched = sorted(set(rows) - set(recs))
    return {
        "ambient": ambient(ts, corners),
        "film": film(corners),
        "copper": copper(stackup),
        "stackup_id": stackup["stackup_id"],
        "parts": recs,
        "power_rows_without_part": unmatched,
        "extent": board_extent(recs),
        "power_validity_range": dissipation_meta.get("validity_range"),
        "power_placeholder": bool(dissipation_meta.get("is_placeholder", False)),
    }


def load() -> dict:
    """Read the shared files and the power hand-over, and build the inputs."""
    value, meta = HO.get_quantity("power", "dissipation_per_part")
    return build(
        ts=TG.load("default"),
        corners=yaml.safe_load(CORNERS.read_text()),
        stackup=yaml.safe_load(STACKUP.read_text()),
        dissipation_value=value, dissipation_meta=meta,
        bom=BD.board_parts(),
    )


def flagged(inp: dict) -> list[dict]:
    """The flagged rows: heat-making parts with no usable dissipation, and parts with no position."""
    return [r for r in inp["parts"].values()
            if r["heat"] in ("flagged_no_row", "flagged_unknown") or (r["heat"] != "non_part" and not r["placed"])]
