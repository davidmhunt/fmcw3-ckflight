"""Headless 2-RX board geometry, footprint positions, and component metadata.

Reads `kicad/fmcw3.kicad_pcb` directly as S-expression text (no `pcbnew` dependency; works in
both native Python/uv and Docker) and joins each footprint with `analysis/_shared/netlist.py`
for value, MPN, LCSC, sheet, and netlist footprint name. Read-only: never modifies `kicad/`.

API:
  read_pcb(pcb=PCB)         -> dict[ref, dict(x_mm, y_mm, rot_deg, layer, bottom, footprint)]
  board_parts(sch=SCH, pcb=PCB) -> dict[ref, dict(value, mpn, lcsc, fp, sheet, placed, x_mm, y_mm, rot_deg, layer)]
  part_position(ref)        -> (x_mm, y_mm) or None if unplaced on the PCB
"""
from __future__ import annotations

import functools
import pathlib
import re
from typing import Any

from . import netlist as NL

ROOT = pathlib.Path(__file__).resolve().parents[2]
PCB = ROOT / "kicad" / "fmcw3.kicad_pcb"

_FP_START_RE = re.compile(r'^\t\(footprint\s+"([^"]+)"', re.M)
_LAYER_RE = re.compile(r'\(layer\s+"([^"]+)"\)')
_AT_RE = re.compile(r'\(at\s+([-+]?\d+(?:\.\d+)?)\s+([-+]?\d+(?:\.\d+)?)(?:\s+([-+]?\d+(?:\.\d+)?))?\)')
_REF_PROP_RE = re.compile(r'\(property\s+"Reference"\s+"([^"]+)"')
_REF_TEXT_RE = re.compile(r'\(fp_text\s+reference\s+"([^"]+)"')


def _parse_pcb_footprints(text: str) -> dict[str, dict[str, Any]]:
    """Extract footprint placement records from a KiCad 8/9/10 `.kicad_pcb` file."""
    matches = list(_FP_START_RE.finditer(text))
    out: dict[str, dict[str, Any]] = {}
    for i, m in enumerate(matches):
        start = m.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        block = text[start:end]
        # Header before the first pad/fp_line/property block holds the footprint's own layer & at
        head = block[:400]
        rm = _REF_PROP_RE.search(block) or _REF_TEXT_RE.search(block)
        if not rm:
            continue
        ref = rm.group(1)
        lm = _LAYER_RE.search(head)
        am = _AT_RE.search(head)
        layer = lm.group(1) if lm else "F.Cu"
        x_mm = float(am.group(1)) if am else None
        y_mm = float(am.group(2)) if am else None
        rot_deg = float(am.group(3)) if (am and am.group(3) is not None) else 0.0
        out[ref] = {
            "footprint": m.group(1),
            "layer": layer,
            "bottom": layer.startswith("B."),
            "x_mm": x_mm,
            "y_mm": y_mm,
            "rot_deg": rot_deg,
        }
    return out


@functools.lru_cache(maxsize=None)
def read_pcb(pcb: pathlib.Path = PCB) -> dict[str, dict[str, Any]]:
    """Return `{ref: {footprint, layer, bottom, x_mm, y_mm, rot_deg}}` for all footprints on `pcb`."""
    p = pathlib.Path(pcb).resolve()
    return _parse_pcb_footprints(p.read_text())


@functools.lru_cache(maxsize=None)
def board_parts(sch: pathlib.Path = NL.SCH, pcb: pathlib.Path = PCB) -> dict[str, dict[str, Any]]:
    """Join schematic netlist components with PCB placements (note: newly added schematic parts may be unplaced)."""
    nl = NL.read(sch)
    fps = read_pcb(pcb)
    out: dict[str, dict[str, Any]] = {}
    for ref, comp in nl.comps.items():
        fp = fps.get(ref)
        out[ref] = {
            **comp,
            "placed": fp is not None and fp["x_mm"] is not None,
            "x_mm": fp["x_mm"] if fp else None,
            "y_mm": fp["y_mm"] if fp else None,
            "rot_deg": fp["rot_deg"] if fp else None,
            "layer": fp["layer"] if fp else None,
            "bottom": fp["bottom"] if fp else None,
            "pcb_footprint": fp["footprint"] if fp else None,
        }
    return out


def part_position(ref: str, pcb: pathlib.Path = PCB) -> tuple[float, float] | None:
    """Return `(x_mm, y_mm)` on the PCB or `None` when the part is not yet placed."""
    fp = read_pcb(pcb).get(ref)
    if fp is None or fp["x_mm"] is None:
        return None
    return (fp["x_mm"], fp["y_mm"])
