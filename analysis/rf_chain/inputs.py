#!/usr/bin/env python3
"""Inputs of `analysis/rf_chain/` (`brd-04` step 2): read from the hand-overs and specs, never recomputed.

    ./run uv run python analysis/rf_chain/inputs.py          # what was found for every RF part and net, and what is missing

  rail_at_pin(ref)       power.yaml  `rail_voltage_at_pin` rows of the part (typ, min, max volt at its supply pins)
  local_temp(ref)        thermal.yaml `local_temperature_per_part`: {case_key: degC} and the headline case
  line_segment(net)      layout.yaml `rf_line_segments`: length, loss, phase, impedance range, verdict of the net, or None
  chirp()                spec/chirp.yaml bandwidth and ramp of the as-built and main chirps and the slope they give
                         (`asbuilt`, `host250`, `planning`: the slope is bandwidth over ramp; `clocks.yaml` publishes the same number, which `slope_check()` compares)
  isolation_placeholder() spec/targets.yaml `tx_rx_isolation_db` (a placeholder: status open) and `tx_power_dbm` (REQ-04)
  rf_nets()              analysis/_shared/rf_nets.yaml (step 1)

`missing()` lists what an RF part or net has no entry for, so the models say "not on file" instead of inventing a number.
"""
from __future__ import annotations

import functools
import pathlib
import sys

import yaml

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

HO = ROOT / "analysis" / "_shared" / "handover"
HEADLINE_CASE = "still/typ/typ/none"          # still air, typical dissipation, 25 C ambient, no radiation (thermal.yaml headline)
CORNER_CASES = ("still/max/req_max/none", "vented/typ/req_min/none")   # hottest and coldest of the required 0 to 70 C span

# RF parts whose supply pins the rail table must cover (reference -> note)
SUPPLIED = {"U10": "VCO", "U14": "PA", "U11": "RX1 LNA", "U16": "RX2 LNA", "U9": "RX1 gain block", "U13": "RX2 gain block",
            "U29": "mixer", "U1": "PLL"}


def _load(path: pathlib.Path):
    return yaml.load(path.read_text(), Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))


@functools.lru_cache(maxsize=None)
def _ho(name: str) -> dict:
    return _load(HO / f"{name}.yaml")["quantities"]


@functools.lru_cache(maxsize=None)
def rf_nets() -> dict:
    return yaml.safe_load((ROOT / "analysis" / "_shared" / "rf_nets.yaml").read_text())


def rail_at_pin(ref: str) -> list[dict]:
    return [dict(r) for r in _ho("power")["rail_voltage_at_pin"]["value"] if r["part"] == ref]


def local_temp(ref: str) -> dict | None:
    t = _ho("thermal")["local_temperature_per_part"]["value"]
    series = t["t_local_c"].get(ref)
    if series is None:
        return None
    by_case = dict(zip(t["case_order"], series))
    return {"by_case": by_case, "headline_c": by_case[HEADLINE_CASE],
            "hot_c": by_case[CORNER_CASES[0]], "cold_c": by_case[CORNER_CASES[1]],
            "headline_case": HEADLINE_CASE, "hot_case": CORNER_CASES[0], "cold_case": CORNER_CASES[1]}


def line_segment(net: str) -> dict | None:
    return _ho("layout")["rf_line_segments"]["value"].get(net)


def chirp() -> dict:
    c = _load(ROOT / "spec" / "chirp.yaml")["chirps"]
    out = {}
    for name, row in c.items():
        if "bandwidth_mhz" not in row or "ramp_us" not in row:
            continue
        bw, ramp = float(row["bandwidth_mhz"]["value"]), float(row["ramp_us"]["value"])
        out[name] = {"start_ghz": float(row["start_ghz"]["value"]), "bandwidth_mhz": bw, "ramp_us": ramp,
                     "slope_hz_per_s": bw * 1e6 / (ramp * 1e-6), "status": row.get("status")}
    return out


def slope_check() -> dict:
    """The slope clocks.yaml publishes for the as-built chirp, next to the one `chirp()` gets from the spec."""
    pub = sorted({round(v, -3) for v in _find_all(_ho("clocks"), "slope_hz_per_s")})
    return {"published_hz_per_s": pub, "spec_hz_per_s": chirp()["asbuilt"]["slope_hz_per_s"]}


def _find_all(node, key):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == key and isinstance(v, (int, float)):
                yield float(v)
            else:
                yield from _find_all(v, key)
    elif isinstance(node, list):
        for v in node:
            yield from _find_all(v, key)


def isolation_placeholder() -> dict:
    t = _load(ROOT / "spec" / "targets.yaml")
    pick = lambda k: next(sec[k] for sec in t.values() if isinstance(sec, dict) and k in sec)
    return {"tx_rx_isolation_db": pick("tx_rx_isolation_db"), "tx_power_dbm": pick("tx_power_dbm"),
            "freq_min_ghz": pick("freq_min_ghz"), "freq_max_ghz": pick("freq_max_ghz")}


def missing() -> dict[str, list[str]]:
    """What no hand-over carries: RF nets with no layout segment, supplied parts with no rail row, parts with no local temperature."""
    nets = rf_nets()
    out = {"nets_without_layout_segment": [n for n in nets["nets"] if line_segment(n) is None],
           "supplied_parts_without_rail_row": [r for r in SUPPLIED if not rail_at_pin(r)],
           "rf_parts_without_local_temperature": [r for r, p in nets["parts"].items() if r[0] == "U" and local_temp(r) is None]}
    return out


def main() -> int:
    nets = rf_nets()
    print(f"RF nets {nets['count']}; parts {len(nets['parts'])}")
    for ref, note in SUPPLIED.items():
        for r in rail_at_pin(ref):
            print(f"  rail {ref:4s} {note:15s} {r['rail']:5s} {r['pin_group']:34s} typ {r['typ_v']:.3f} min {r['min_v']:.3f} max {r['max_v']:.3f} V  {r['status']}")
    for ref in nets["parts"]:
        if ref[0] == "U":
            t = local_temp(ref)
            print(f"  temp {ref:4s} " + ("none" if t is None else f"{t['headline_c']:.1f} C headline, {t['cold_c']:.1f} to {t['hot_c']:.1f} C over the required span"))
    for n in nets["nets"]:
        s = line_segment(n)
        print(f"  layout {n:22s} " + ("none" if s is None else f"{s['routed_length_mm']:.2f} mm {s['loss_db']:.3f} dB {s['phase_deg']:.1f} deg {s['verdict']}"))
    print("chirp", chirp())
    print("slope", slope_check())
    print("isolation", isolation_placeholder())
    print("missing", missing())
    return 0


if __name__ == "__main__":
    sys.exit(main())
