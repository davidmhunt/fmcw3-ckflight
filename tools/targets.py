#!/usr/bin/env python3
"""Load and validate a named system target set from spec/targets.yaml (or spec/NAME.yaml).

A set has two groups: `design` (required, printed first everywhere) and `performance`
(optional extras, printed after: the user's own link-budget items, kept so older analyses still
run). Range resolution is derived from the chirp bandwidth (c / 2B), never set.

Each parameter has a `value`, a `unit` and a `status`:
  set      the user's answer; carries `date` (YYYY-MM-DD) and may carry `reconfirmed`
  derived  follows from set values by a stated rule; carries `derived_from` and `date`
  open     the user has not settled it (for example range, antennas: their link budget);
           carries `settles` (what settles it); `value` is a placeholder that older analyses
           read, not a requirement
  assumed  a guess (no longer used by the default set)
An optional `bound` (min, max) says the value is a lower or upper bound (printed as >= or <=).

usage: targets.py [NAME]   (prints the set, default "default")
API:   load(name) -> {'name', 'description', 'design': {...}, 'performance': {...}};
       params(ts) -> design then performance as one ordered dict; value(ts, key);
       range_resolution_m(ts); describe(ts) -> one-line summary;
       rows(ts) -> [[group, parameter, value, unit, status], ...] (header first);
       derived(ts) -> [(name, value, unit, rule), ...]; format_table(ts) -> markdown table.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import whatif  # noqa: E402

TARGETS_DIR = Path(__file__).resolve().parent.parent / "spec"
C_M_S = 299792458.0

# key -> unit, per group
DESIGN = {
    "freq_min_ghz": "GHz",
    "freq_max_ghz": "GHz",
    "chirp_bandwidth_hz": "Hz",
    "if_min_hz": "Hz",
    "if_max_hz": "Hz",
    "if_max_stretch_hz": "Hz",
    "sample_rate_hz": "Hz",
    "tx_power_dbm": "dBm",
    "ambient_min_c": "degC",
    "ambient_max_c": "degC",
    "ambient_goal_min_c": "degC",
    "ambient_goal_max_c": "degC",
    "supply_nominal_v": "V",
    "supply_tolerance_pct": "%",
    "supply_current_goal_a": "A",
    "supply_current_report_a": "A",
    "board_growth_mm": "mm",
    "platform_speed_ms": "m/s",
    "board_quantity": "boards",
    "rx_match_freq_ghz": "GHz",
    "rx_pitch_lambda_fraction": "lambda",
    "rx_pitch_tolerance_pct": "%",
    "rx_phase_match_deg": "deg",
}
PERFORMANCE = {
    "max_range_m": "m",
    "chirp_duration_s": "s",
    "antenna_gain_dbi": "dBi",
    "tx_rx_isolation_db": "dB",
}
GROUPS = {"design": DESIGN, "performance": PERFORMANCE}
STATUSES = ("assumed", "set", "derived", "open")
BOUNDS = ("min", "max")
NEGATIVE_OK = {"tx_power_dbm", "antenna_gain_dbi", "ambient_min_c", "ambient_max_c",
               "ambient_goal_min_c", "ambient_goal_max_c"}
OVERSAMPLE = 2.5           # sample rate over the largest IF frequency (the user, 2026-12-08)
BYTES_PER_SAMPLE_PAIR = 4  # both channels, 16 bit each (docs/firmware-asbuilt.md section 5)
ADC_CLOCK_HZ = 40e6        # ADC sample clock; the output rate is this over an integer decimation (docs/firmware-asbuilt.md section 3)


def output_rate_hz(fs_min_hz: float) -> float:
    """Smallest output rate at or above fs_min_hz that an integer decimation of the ADC clock gives:
    40 MSPS / floor(40 MSPS / fs_min). 5 MSPS gives 5 MSPS (N = 8); 7.5 MSPS gives 8 MSPS (N = 5)."""
    return ADC_CLOCK_HZ / int(ADC_CLOCK_HZ / fs_min_hz + 1e-9)



_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class TargetError(ValueError):
    pass


def _check_group(group: str, spec: dict, section, required: bool, label: str) -> list[str]:
    errs: list[str] = []
    if section is None:
        return [f"{label}: missing '{group}' group"] if required else []
    if not isinstance(section, dict):
        return [f"{label}: '{group}' must be a mapping"]
    for key, unit in spec.items():
        p = section.get(key)
        if p is None:
            if required:
                errs.append(f"{label}: missing parameter {key} in {group}")
            continue
        if not isinstance(p, dict):
            errs.append(f"{label}: {key} must be a mapping")
            continue
        v = p.get("value")
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            errs.append(f"{label}: {key}.value must be a number, got {v!r}")
        elif v <= 0 and key not in NEGATIVE_OK:
            errs.append(f"{label}: {key}.value must be positive, got {v}")
        if p.get("unit") != unit:
            errs.append(f"{label}: {key}.unit must be {unit!r}, got {p.get('unit')!r}")
        st = p.get("status")
        if st not in STATUSES:
            errs.append(f"{label}: {key}.status must be one of {STATUSES}, got {st!r}")
        if st in ("set", "derived") and not _DATE.match(str(p.get("date", ""))):
            errs.append(f"{label}: {key} is {st} and needs a date (YYYY-MM-DD), got {p.get('date')!r}")
        if st == "derived" and not p.get("derived_from"):
            errs.append(f"{label}: {key} is derived and needs derived_from")
        if st == "open" and not p.get("settles"):
            errs.append(f"{label}: {key} is open and needs settles (what settles it)")
        if "bound" in p and p["bound"] not in BOUNDS:
            errs.append(f"{label}: {key}.bound must be one of {BOUNDS}, got {p['bound']!r}")
    for key in section:
        if key not in spec:
            errs.append(f"{label}: unknown parameter {key} in {group}")
    return errs


def validate(data, label: str = "targets") -> list[str]:
    errs: list[str] = []
    if not isinstance(data, dict):
        return [f"{label}: top level must be a mapping"]
    if not isinstance(data.get("name"), str) or not data["name"]:
        errs.append(f"{label}: missing 'name'")
    for key in data:
        if key not in ("name", "description", *GROUPS):
            errs.append(f"{label}: unknown top-level key {key}")
    errs += _check_group("design", DESIGN, data.get("design"), True, label)
    errs += _check_group("performance", PERFORMANCE, data.get("performance"), False, label)
    if errs:
        return errs
    d = data["design"]
    v = lambda k: d[k]["value"]  # noqa: E731
    fmin, fmax = v("freq_min_ghz"), v("freq_max_ghz")
    if fmin >= fmax:
        errs.append(f"{label}: freq_min_ghz ({fmin}) must be below freq_max_ghz ({fmax})")
    else:
        span_hz = (fmax - fmin) * 1e9
        bw = v("chirp_bandwidth_hz")
        # GHz edges are inexact in binary floating point; allow 1 Hz of slack so a
        # bandwidth equal to the band is accepted.
        if bw > span_hz + 1.0:
            errs.append(f"{label}: chirp_bandwidth_hz ({bw:g}) exceeds freq_max_ghz - freq_min_ghz "
                        f"({span_hz:g} Hz)")
    if not v("if_min_hz") < v("if_max_hz") <= v("if_max_stretch_hz"):
        errs.append(f"{label}: need if_min_hz < if_max_hz <= if_max_stretch_hz")
    fs = d["sample_rate_hz"]
    if fs["status"] == "derived":
        if abs(fs["value"] - OVERSAMPLE * v("if_max_hz")) > 1.0:
            errs.append(f"{label}: derived sample_rate_hz ({fs['value']:g}) must be {OVERSAMPLE} x if_max_hz")
    elif fs["value"] < 2 * v("if_max_hz"):
        errs.append(f"{label}: sample_rate_hz ({fs['value']:g}) is below the Nyquist rate of if_max_hz")
    if not v("ambient_goal_min_c") <= v("ambient_min_c") < v("ambient_max_c") <= v("ambient_goal_max_c"):
        errs.append(f"{label}: the required ambient range must lie inside the goal range")
    if v("supply_current_goal_a") > v("supply_current_report_a"):
        errs.append(f"{label}: supply_current_goal_a must not exceed supply_current_report_a")
    return errs


def _target_path(name: str) -> Path:
    p = TARGETS_DIR / f"{name}.yaml"
    if not p.is_file() and name == "default":
        alt = TARGETS_DIR / "targets.yaml"
        if alt.is_file():
            return alt
    return p


def load(name: str = "default") -> dict:
    """Return the validated target set."""
    if not name or "/" in name or name.startswith("."):
        raise TargetError(f"bad target set name {name!r}")
    path = _target_path(name)
    if not path.is_file():
        avail = ", ".join(sorted(p.stem for p in TARGETS_DIR.glob("*.yaml"))) or "none"
        raise TargetError(f"target set {name!r} not found (available: {avail})")
    data = yaml.safe_load(path.read_text())
    errs = validate(data, path.name)
    if errs:
        raise TargetError("; ".join(errs))
    data.setdefault("performance", {})
    return whatif.apply_targets(data)       # `--set tx_power_dbm=20` for one run; a no-op otherwise


def params(ts: dict) -> dict:
    """Design parameters first, then performance, as one ordered mapping."""
    return {**ts["design"], **ts.get("performance", {})}


def value(ts: dict, key: str) -> float:
    return params(ts)[key]["value"]


def range_resolution_m(ts: dict) -> float:
    """Derived range resolution c / (2 B) in metres."""
    return C_M_S / (2 * value(ts, "chirp_bandwidth_hz"))


def derived(ts: dict) -> list[tuple[str, float, str, str]]:
    """Quantities that follow from set values: (name, value, unit, rule); range resolution is last."""
    d = ts["design"]
    v0, tol = d["supply_nominal_v"]["value"], d["supply_tolerance_pct"]["value"]
    fs_stretch = output_rate_hz(OVERSAMPLE * d["if_max_stretch_hz"]["value"])
    return [
        ("supply_min_v", v0 * (1 - tol / 100), "V", "nominal x (1 - tolerance)"),
        ("supply_max_v", v0 * (1 + tol / 100), "V", "nominal x (1 + tolerance)"),
        ("sample_rate_stretch_hz", fs_stretch, "Hz",
         f"40 MHz / floor(40 MHz / ({OVERSAMPLE:g} x if_max_stretch_hz)): integer decimation, 8 MSPS"),
        ("host_stream_mbyte_s", BYTES_PER_SAMPLE_PAIR * d["sample_rate_hz"]["value"] / 1e6, "MB/s",
         f"{BYTES_PER_SAMPLE_PAIR} bytes (both channels) x sample_rate_hz"),
        ("host_stream_stretch_mbyte_s", BYTES_PER_SAMPLE_PAIR * fs_stretch / 1e6, "MB/s",
         f"{BYTES_PER_SAMPLE_PAIR} bytes x sample_rate_stretch_hz"),
        ("range_resolution_m", round(range_resolution_m(ts), 4), "m", "c / 2B"),
    ]


def describe(ts: dict) -> str:
    p = params(ts)
    c = {s: sum(v["status"] == s for v in p.values()) for s in STATUSES}
    extra = "".join(f", {c[s]} {s}" for s in ("open", "derived") if c[s])
    return f"target set '{ts['name']}' ({c['assumed']} of {len(p)} values assumed{extra})"


def _fmt(v: float) -> str:
    return f"{v:,.10g}"


def rows(ts: dict, groups: tuple[str, ...] = ("design", "performance", "derived")) -> list[list[str]]:
    """Header plus one row per target: design first, performance next, derived last.

    `groups` selects which of design, performance and derived to include. A bound parameter
    is printed with >= or <=."""
    out = [["Group", "Parameter", "Value", "Unit", "Status"]]
    for group in ("design", "performance"):
        if group in groups:
            for k, p in ts.get(group, {}).items():
                pre = {"min": ">= ", "max": "<= "}.get(p.get("bound"), "")
                out.append([group, k, pre + _fmt(p["value"]), p["unit"], p["status"]])
    if "derived" in groups:
        for name, val, unit, rule in derived(ts):
            out.append(["derived", name, _fmt(val), unit, f"derived: {rule}"])
    return out


def format_table(ts: dict) -> str:
    r = rows(ts)
    esc = lambda c: c.replace("|", "\\|")  # noqa: E731
    lines = ["| " + " | ".join(r[0]) + " |", "|" + "---|" * len(r[0])]
    lines += ["| " + " | ".join(esc(c) for c in row) + " |" for row in r[1:]]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        ts = load(argv[0] if argv else "default")
    except TargetError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(describe(ts))
    print(format_table(ts))
    return 0


if __name__ == "__main__":
    sys.exit(main())
