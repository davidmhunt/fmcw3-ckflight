"""Shared loaders and helpers for `analysis/digital_io/models/` (pure, read-only)."""
from __future__ import annotations

import functools
import pathlib
import re
import sys
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import handover as HO  # noqa: E402

PKG_PATH = ROOT / "datasheets" / "files" / "amd" / "xc7a100tftg256pkg.txt"
FW_DIR = ROOT / "spec" / "firmware" / "digital_io"
XDC_PATH = FW_DIR / "pinout.xdc"
ADC_VHD_PATH = FW_DIR / "adc.vhd"
TOP_VHD_PATH = FW_DIR / "top_module.vhd"
CONTROL_VHD_PATH = FW_DIR / "control.vhd"
USB_VHD_PATH = FW_DIR / "usb_sync.vhd"

HEADLINE_CASE = "ambient"


def load_package_file(path: pathlib.Path = PKG_PATH) -> dict[str, dict[str, str]]:
    """Parse `xc7a100tftg256pkg.txt` into `{pin: {pin_name, mem_byte, bank, io_type}}`."""
    pins: dict[str, dict[str, str]] = {}
    for line in path.read_text().splitlines():
        parts = line.split()
        if len(parts) >= 4 and parts[0][0] in "ABCDEFGHJKLMNPRT" and parts[0][1:].isdigit():
            pins[parts[0]] = {
                "pin_name": parts[1],
                "mem_byte": parts[2],
                "bank": parts[3],
                "io_type": parts[4] if len(parts) > 4 else "",
            }
    return pins


_XDC_RE = re.compile(
    r"^(?P<comment>#*)\s*set_property\s+-dict\s+\{\s*PACKAGE_PIN\s+(?P<pin>[A-Z]\d+)\s+IOSTANDARD\s+(?P<std>\w+)\s*\}\s+\[get_ports\s+\{\s*(?P<port>[^}\s]+)\s*\}\]",
)


def parse_xdc(path: pathlib.Path = XDC_PATH) -> dict[str, dict[str, Any]]:
    """Parse `spec/firmware/digital_io/pinout.xdc` into `{pin: {port, iostandard, line, commented}}`."""
    out: dict[str, dict[str, Any]] = {}
    for lineno, raw in enumerate(path.read_text().splitlines(), start=1):
        m = _XDC_RE.match(raw.strip())
        if not m:
            continue
        out[m.group("pin")] = {
            "port": m.group("port"),
            "iostandard": m.group("std"),
            "line": lineno,
            "commented": bool(m.group("comment")),
            "source": f"spec/firmware/digital_io/pinout.xdc:{lineno}",
        }
    return out


def load_power_rails() -> tuple[dict[str, dict[str, Any]], dict[tuple[str, str], dict[str, Any]]]:
    """Read `power.yaml` rail setpoints and `(part, rail)` pin voltages."""
    setpoints, _ = HO.get_quantity("power", "rail_setpoints")
    pin_rows, _ = HO.get_quantity("power", "rail_voltage_at_pin")
    by_part_rail: dict[tuple[str, str], dict[str, Any]] = {}
    for row in pin_rows:
        key = (row["part"], row["rail"])
        if key not in by_part_rail:
            by_part_rail[key] = row
        else:
            # Keep worst-case envelope across multiple pin groups on the same rail
            cur = dict(by_part_rail[key])
            cur["min_v"] = min(cur["min_v"], row["min_v"])
            cur["max_v"] = max(cur["max_v"], row["max_v"])
            by_part_rail[key] = cur
    return setpoints, by_part_rail


def rail_voltage_bounds(
    setpoints: dict[str, dict[str, Any]],
    pin_map: dict[tuple[str, str], dict[str, Any]],
    part: str,
    rail: str,
    case: str = HEADLINE_CASE,
) -> dict[str, float]:
    """Return `{typ_v, min_v, max_v, rb_min_v, rb_max_v}` for `(part, rail)` from `power.yaml`."""
    sp = setpoints[rail]["cases"]
    amb = sp[case]
    rb = sp["rated_bound"]
    pr = pin_map.get((part, rail))
    # Include bead drop on min_v if power.yaml reports a lower pin_min than rail_min
    drop_v = (pr["drop_max_mv"] / 1000.0) if pr and pr.get("drop_max_mv") else 0.0
    return {
        "typ_v": float(pr["typ_v"] if pr else amb["nom_v"]),
        "min_v": float(amb["min_v"] - drop_v),
        "max_v": float(amb["max_v"]),
        "rb_min_v": float(pr["min_v"] if pr else rb["min_v"]),
        "rb_max_v": float(pr["max_v"] if pr else rb["max_v"]),
    }


def trace_far_end(nl: Any, start_net: str, exclude_ref: str = "U30") -> list[tuple[str, str, str]]:
    """Trace a signal net from U30 through passive 2-pin series elements (R, JP) to far-end IC/connector pins.

    Returns list of `(ref, pin, via_note)`.
    """
    if start_net.startswith("unconnected-") or start_net in ("GND", "/3V3D", "/1V8", "/1V0"):
        return []
    found: list[tuple[str, str, str]] = []
    visited_nets = {start_net}
    queue: list[tuple[str, str]] = [(start_net, "")]
    while queue:
        net, via = queue.pop(0)
        for ref, pin in nl.nets.get(net, []):
            if ref == exclude_ref:
                continue
            comp = nl.comps[ref]
            val = comp["value"]
            if val.upper() == "DNP":
                continue
            # Follow through 2-pin series resistors (<= 100 ohm) or bridged solder jumpers
            is_series_r = ref.startswith("R") and len(nl.byref[ref]) == 2 and val in ("0", "33")
            is_jumper = ref.startswith("JP") and len(nl.byref[ref]) == 2
            if is_series_r or is_jumper:
                other_nets = [n for p, n in nl.byref[ref].items() if p != pin and n not in visited_nets]
                for nxt in other_nets:
                    if nxt in ("GND", "/3V3D", "/1V8", "/1V0"):
                        found.append((ref, pin, via))
                    else:
                        visited_nets.add(nxt)
                        step = f"{ref}({val})" if is_series_r else ref
                        queue.append((nxt, f"{via}+{step}" if via else step))
            else:
                found.append((ref, pin, via))
    return found


def rule9_status(
    *,
    margin: float,
    rel_pct: float,
    out_of_range: bool = False,
    unmodeled: bool = False,
) -> tuple[str, bool]:
    """Classify a row under PLAN.md Rule 9 (< 10% margin or out of range -> flagged)."""
    if unmodeled:
        return "Unmodeled", True
    if out_of_range or margin < 0.0:
        return "Gap", True
    if rel_pct < 10.0:
        return "Marginal", True
    return "Meets", False


_PCB = pathlib.Path(__file__).resolve().parents[3] / "kicad" / "fmcw3.kicad_pcb"

_TRACK_RE = re.compile(
    r'\((segment|arc)\s+\(start\s+(\S+)\s+(\S+)\)(?:\s+\(mid\s+(\S+)\s+(\S+)\))?\s+\(end\s+(\S+)\s+(\S+)\)'
    r'.*?\(net\s+"([^"]*)"\)', re.S)


@functools.lru_cache(maxsize=4)
def net_track_lengths(pcb: pathlib.Path = _PCB) -> dict[str, float]:
    """Routed copper length per net name in mm: sum of `segment` lengths and `arc` lengths (all layers; vias add none). Read from the board file headless; kept here (not in analysis/_shared/board.py) so other domains' freshness is untouched."""
    import math
    out: dict[str, float] = {}
    for m in _TRACK_RE.finditer(pcb.read_text()):
        kind, sx, sy, mx, my, ex, ey, net = m.groups()
        s, e = (float(sx), float(sy)), (float(ex), float(ey))
        if kind == "segment":
            ln = math.dist(s, e)
        else:
            mid = (float(mx), float(my))
            a, b, c = math.dist(s, mid), math.dist(mid, e), math.dist(s, e)
            area2 = abs((mid[0] - s[0]) * (e[1] - s[1]) - (e[0] - s[0]) * (mid[1] - s[1]))
            if area2 < 1e-9:
                ln = c
            else:
                r = a * b * c / (2.0 * area2)
                ln = 2.0 * r * math.asin(min(1.0, c / (2.0 * r)))
        out[net] = out.get(net, 0.0) + ln
    return out
