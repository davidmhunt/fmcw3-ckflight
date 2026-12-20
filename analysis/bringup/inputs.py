#!/usr/bin/env python3
"""Inputs of `analysis/bringup/` (`brd-12` step 1): the four hand-overs, the live netlist and the board file, read and never recomputed.

    ./run uv run python analysis/bringup/inputs.py     # what each source gives

  rail_setpoints() / rail_loads() / regulator_inputs()   power.yaml `rail_setpoints`, `rail_load_current`
  safe_powered_states()                                  sequencing.yaml `safe_powered_states` (verdict per powered state)
  polarity_table() / configuration_and_jtag()            digital_io.yaml `enable_reset_pg_polarity`, `configuration_and_jtag`
  clock_frequencies() / probe_levels()                   clocks.yaml `clock_frequencies`, `probe_levels`
  netlist() / netlist_pins()                             analysis/_shared/netlist.py (kicad-cli export of kicad/fmcw3.kicad_sch); the pin function and type of each pin
  board_pads() / board_footprints()                      kicad/fmcw3.kicad_pcb read as text, never written: every pad with net, position, side
  findings()                                             spec/findings.yaml (read for the bench measurements the open findings ask for)
  rf_net_names()                                         analysis/_shared/rf_nets.yaml (the RF and IF nets of rf_chain)
  ground_reach_mm()                                      the screening distance for "a ground pad nearby" (what-if `ground_reach_mm=`)

A value no hand-over publishes is returned as a gap by the model that needs it, never estimated here.
"""
from __future__ import annotations

import functools
import math
import pathlib
import re
import sys
from typing import Any

import yaml

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import whatif  # noqa: E402
from analysis._shared import board_geometry as BG  # noqa: E402
from analysis._shared import netlist as NL  # noqa: E402

HO = ROOT / "analysis" / "_shared" / "handover"
PCB = ROOT / "kicad" / "fmcw3.kicad_pcb"
RF_NETS = ROOT / "analysis" / "_shared" / "rf_nets.yaml"
CONSUMED = ("power", "sequencing", "clocks", "digital_io")

# PLAN.md Rule 9 asks for "a test point with a ground pad nearby" and gives no distance. This is the screening criterion of this
# analysis (about the reach of a probe's ground spring or a short ground lead); the user sets it. It is not a hand-over value.
GROUND_REACH_MM_DEFAULT = 5.0


def _load(path: pathlib.Path) -> Any:
    return yaml.load(path.read_text(), Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))


@functools.lru_cache(maxsize=None)
def _doc(name: str) -> dict:
    if name not in CONSUMED:
        raise KeyError(f"{name} is not a hand-over bringup consumes ({', '.join(CONSUMED)})")
    return _load(HO / f"{name}.yaml")


def _ho(name: str) -> dict:
    return _doc(name)["quantities"]


def handover_placeholder(owner: str, quantity: str | None = None) -> bool:
    if quantity is None:
        return bool(_doc(owner).get("placeholder", False))
    return bool(_doc(owner).get("placeholder", False) or _ho(owner)[quantity].get("placeholder", False))   # file-level or quantity-level (tools/handover.py Rule 3)


def ground_reach_mm() -> float:
    return whatif.number("ground_reach_mm", GROUND_REACH_MM_DEFAULT)


# ----------------------------------------------------------------------------------------------------------------------- power
def rail_setpoints() -> dict[str, dict[str, Any]]:
    """power.yaml rail_setpoints: rail -> {net, source, cases{typ, ambient, rated_bound}}."""
    return {k: dict(v) for k, v in _ho("power")["rail_setpoints"]["value"].items()}


def rail_loads() -> dict[str, dict[str, Any]]:
    """power.yaml rail_load_current.rails: rail -> {typ_a, max_a, limit_a, ...}."""
    return {k: dict(v) for k, v in _ho("power")["rail_load_current"]["value"]["rails"].items()}


def load_items() -> list[dict[str, Any]]:
    return [dict(x) for x in _ho("power")["rail_load_current"]["value"]["loads"]]


def regulator_inputs() -> dict[str, dict[str, Any]]:
    """power.yaml rail_load_current.regulator_inputs: regulator ref -> {rail_in, rail_out, typ_a, max_a}."""
    return {x["ref"]: dict(x) for x in _ho("power")["rail_load_current"]["value"]["regulator_inputs"]}


def input_12v() -> dict[str, Any]:
    return dict(_ho("power")["rail_load_current"]["value"]["input_12v"])


# ----------------------------------------------------------------------------------------------------------------------- sequencing
def safe_powered_states() -> dict[str, Any]:
    """sequencing.yaml safe_powered_states.value: states, counts, groups, note (a verdict per powered state)."""
    return dict(_ho("sequencing")["safe_powered_states"]["value"])


def sequencing_row_findings() -> dict[str, str]:
    """row id -> finding id, as sequencing.yaml names them on its rows (`finding:` of power_up_ramps, supervisor_margins, power_down,
    cross_rail_compliance, dip_and_restart): what `judged_from` rows of a state point at."""
    out: dict[str, str] = {}
    for q in ("power_up_ramps", "supervisor_margins", "power_down", "cross_rail_compliance", "dip_and_restart"):
        for rid, row in (_ho("sequencing")[q]["value"].get("rows") or {}).items():
            if isinstance(row, dict) and row.get("finding"):
                out[rid] = str(row["finding"])
    return out


def removal_cross_rail_rows() -> dict[str, dict[str, Any]]:
    """sequencing.yaml cross_rail_compliance rows `seq04_<check id>_down` (the removal side of a cross-rail check): check id -> {row, status, finding}.
    A state's `judged_from.sit.checks` names the checks that apply to its rails; their `_down` rows are what a 12 V removal does to the same pin."""
    out = {}
    for rid, row in _ho("sequencing")["cross_rail_compliance"]["value"]["rows"].items():
        if rid.startswith("seq04_") and rid.endswith("_down"):
            out[rid[len("seq04_"):-len("_down")]] = {"row": rid, "status": row["status"], "finding": row.get("finding") or ""}
    return out


def finding_severities() -> dict[str, str]:
    """finding id -> severity letter, from spec/findings.yaml."""
    return {f["id"]: f["severity"] for f in findings()}


# ----------------------------------------------------------------------------------------------------------------------- digital_io
def polarity_table() -> list[dict[str, Any]]:
    """digital_io.yaml enable_reset_pg_polarity: the enable, reset and power-good signals of U30 and U33."""
    return [dict(x) for x in _ho("digital_io")["enable_reset_pg_polarity"]["value"]]


def configuration_and_jtag() -> dict[str, Any]:
    return dict(_ho("digital_io")["configuration_and_jtag"]["value"])


# ----------------------------------------------------------------------------------------------------------------------- clocks
def clock_frequencies() -> dict[str, dict[str, Any]]:
    return {k: dict(v) for k, v in _ho("clocks")["clock_frequencies"]["value"].items()}


def probe_levels() -> dict[str, Any]:
    return dict(_ho("clocks")["probe_levels"]["value"])


# ----------------------------------------------------------------------------------------------------------------------- netlist
def netlist():
    """The netlist of kicad/fmcw3.kicad_sch (analysis/_shared/netlist.py applies the part-value what-ifs `--set REF=VALUE`)."""
    return NL.read()


@functools.lru_cache(maxsize=None)
def netlist_pins() -> dict[tuple[str, str], tuple[str, str]]:
    """(ref, pin) -> (pin function, pin type) of the kicad-cli netlist export (`pinfunction`, `pintype` of each node); the shared parser
    keeps only (ref, pin), so the same export text is read again here for the electrical type of each pin (power_in, power_out, ...)."""
    NL.export(NL.SCH)    # fills the cache file of the export when it is not there
    cache = NL._cache_dir() / f"{NL.schematic_hash(NL.SCH)[:24]}.net"
    text = cache.read_text() if cache.is_file() else None
    if text is None:
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            out = pathlib.Path(d) / "n.net"
            subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr", "-o", str(out), str(NL.SCH)], check=True, capture_output=True)
            text = out.read_text()
    out_: dict[tuple[str, str], tuple[str, str]] = {}
    for m in re.finditer(r'\(node\s+\(ref "([^"]+)"\)\s+\(pin "([^"]+)"\)(?:\s+\(pinfunction "([^"]*)"\))?(?:\s+\(pintype "([^"]*)"\))?', text):
        out_[(m.group(1), m.group(2))] = (m.group(3) or "", m.group(4) or "")
    return out_


def rf_net_names() -> dict[str, dict[str, Any]]:
    """analysis/_shared/rf_nets.yaml nets: net -> {chain, order, parts, kind} (TX, PLL, LO, RX1, RX2 and the IF chain)."""
    return dict(_load(RF_NETS)["nets"])


def rf_chain_parts() -> set[str]:
    return set(_load(RF_NETS)["parts"])


# ----------------------------------------------------------------------------------------------------------------------- findings register
def findings() -> list[dict[str, Any]]:
    """spec/findings.yaml: the register read for the bench measurements the open findings ask for (never written)."""
    return [dict(f) for f in _load(ROOT / "spec" / "findings.yaml")["findings"]]


# ----------------------------------------------------------------------------------------------------------------------- board file
def _rot(px: float, py: float, ang_deg: float) -> tuple[float, float]:
    t = math.radians(ang_deg)
    c, s = math.cos(t), math.sin(t)
    return px * c + py * s, -px * s + py * c


def _num(node: list, i: int, default: float = 0.0) -> float:
    return float(node[i]) if len(node) > i else default


@functools.lru_cache(maxsize=1)
def _board() -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """The footprints and pads of the board file, opened read-only as text (never saved)."""
    tree = BG.parse(PCB.read_text())
    fps: dict[str, dict[str, Any]] = {}
    pads: list[dict[str, Any]] = []
    for fp in BG._kids(tree, "footprint"):
        ref = next((p[2] for p in BG._kids(fp, "property") if p[1] == "Reference"), None)
        if ref is None:
            continue
        at = BG._kid(fp, "at")
        fx, fy, fang = float(at[1]), float(at[2]), _num(at, 3)
        layer = BG._kid(fp, "layer")[1]
        fps[ref] = {"ref": ref, "footprint": fp[1], "x": fx, "y": fy, "rot": fang, "layer": layer}
        for pad in BG._kids(fp, "pad"):
            pat, size = BG._kid(pad, "at"), BG._kid(pad, "size")
            lays = [str(x) for x in BG._kid(pad, "layers")[1:]]
            net = BG._kid(pad, "net")
            dx, dy = _rot(float(pat[1]), float(pat[2]), fang)
            pads.append({
                "ref": ref, "pad": str(pad[1]), "type": str(pad[2]), "shape": str(pad[3]), "net": net[1] if net else "",
                "x": round(fx + dx, 4), "y": round(fy + dy, 4), "w": float(size[1]), "h": float(size[2]),
                "layers": lays, "footprint": fp[1], "fp_layer": layer,
            })
    return fps, pads


def board_footprints() -> dict[str, dict[str, Any]]:
    return {k: dict(v) for k, v in _board()[0].items()}


def board_pads() -> list[dict[str, Any]]:
    return [dict(p) for p in _board()[1]]


def main() -> int:
    ps = rail_setpoints()
    st = safe_powered_states()
    nl = netlist()
    fps, pads = _board()
    print(f"rails: {', '.join(ps)}")
    print(f"sequencing states: {st['n_states']} {st['counts']}")
    print(f"polarity signals: {len(polarity_table())}; clock entries: {len(clock_frequencies())}")
    print(f"netlist: {len(nl.comps)} parts, {len(nl.nets)} nets; board file: {len(fps)} footprints, {len(pads)} pads")
    print(f"ground reach criterion: {ground_reach_mm()} mm (screening criterion, not a hand-over value)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
