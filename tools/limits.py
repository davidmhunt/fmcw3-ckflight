#!/usr/bin/env python3
"""Load the derived limits of spec/limits.yaml and recompute each from a target set.

Every analysis states its pass limit by reading this file, never by typing a number. A limit has an
id, a unit, a status, a formula written out in words, a source and the directives that verify it:

  derived   follows from set requirements and physical constants (value, and value_goal where the
            requirement has a goal variant: the 3 MHz stretch, the -40 / 85 C ambient goal)
  set       an engineering allowance the user has confirmed (carries `date`; the allowance is a named
            constant below, quoted in the formula)
  proposed  an allowance the agent proposes and the user has not yet confirmed (none today)
  open      the user has not settled what it depends on (range, antennas, the chirp, the spur
            criterion); `settles` says what settles it; it has no value and is reported on the
            board parameter sheet (docs/board-parameters.md) instead of being guessed

load() recomputes every non-open limit from the target set and fails when the stored value of
limits.yaml differs, so a requirement cannot change without the limits following.

usage: limits.py [--targets NAME] [--table]   (check the file against the set; --table prints it)
API:   load(targets="default") -> {id: entry with 'value', 'value_goal' recomputed}; value(lims, id);
       compute(ts) -> {id: (value, value_goal or None)}; if_trade(ts, f_if_hz, ...) -> dict;
       format_table(lims) -> markdown.
"""
from __future__ import annotations

import math
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import targets as tg  # noqa: E402
import whatif  # noqa: E402  (one-run overrides of a limit, `--set supply_min_v=11`)

LIMITS_PATH = tg.TARGETS_DIR / "limits.yaml"
C_M_S = tg.C_M_S
K_B = 1.380649e-23            # J/K, CODATA 2019 (exact in the 2019 SI)
T0_K = 290.0                  # the reference temperature of noise figure (IEEE)
ADC_CLOCK_HZ = tg.ADC_CLOCK_HZ  # ADC sample clock; decimation is by an integer (docs/firmware-asbuilt.md section 3)
GAP_S = 10e-6                 # the as-built ramp delay between chirps (docs/firmware-asbuilt.md section 2)
# allowances the user confirmed on 2026-12-08 (each is quoted in its limit's formula)
NF_ALLOWANCE_DB = 0.5         # noise-figure cost the folded-in alias bands may add
FLATNESS_DB = 1.0             # IF passband flatness, plus or minus
USE_CASE_RANGE_M = 2000.0     # the user's use case behind the IF limits (2 km at about 0.5 m): NOT a requirement

STATUSES = ("derived", "set", "proposed", "open")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
REQUIRED_KEYS = ("id", "name", "unit", "status", "formula", "source", "verifies")


class LimitError(ValueError):
    pass


# ======================================================================================================
# arithmetic (each function has a hand-worked test in tests/test_limits.py)
# ======================================================================================================
def centre_hz(ts: dict) -> float:
    return 0.5 * (tg.value(ts, "freq_min_ghz") + tg.value(ts, "freq_max_ghz")) * 1e9


def wavelength_m(ts: dict) -> float:
    return C_M_S / centre_hz(ts)


def rx_wavelength_mm(ts: dict) -> float:
    """Free-space wavelength in mm at rx_match_freq_ghz (5.8 GHz, REQ-12 and REQ-13): c / f."""
    return C_M_S / (tg.value(ts, "rx_match_freq_ghz") * 1e9) * 1e3


def rx_pitch_band_mm(ts: dict) -> tuple[float, float]:
    """RX1 to RX2 connector pitch limits: lambda x fraction x (1 -/+ tolerance), REQ-12."""
    nom = rx_wavelength_mm(ts) * tg.value(ts, "rx_pitch_lambda_fraction")
    tol = tg.value(ts, "rx_pitch_tolerance_pct") / 100.0
    return nom * (1 - tol), nom * (1 + tol)


def noise_density_dbm_hz() -> float:
    """kT0 in dBm/Hz: 10 log10(k T0 / 1 mW)."""
    return 10 * math.log10(K_B * T0_K / 1e-3)


def decimation_ratio_max(fs_min_hz: float) -> int:
    """Largest integer decimation of the 40 MSPS ADC clock whose output rate is still at least fs_min."""
    return int(math.floor(ADC_CLOCK_HZ / fs_min_hz + 1e-9))


def alias_rejection_db(m: int, allowance_db: float = NF_ALLOWANCE_DB) -> float:
    """Stop-band attenuation A so that the m - 1 image bands that fold onto the output band, each with the
    same noise density as the wanted band and each attenuated by A, add no more than `allowance_db` to the
    noise figure: (m - 1) 10^(-A/10) = 10^(allowance/10) - 1."""
    return 10 * math.log10((m - 1) / (10 ** (allowance_db / 10) - 1))


def range_for_beat_m(f_hz: float, bw_hz: float, t_s: float) -> float:
    """Range whose beat frequency is f_hz: c T f / (2 B)."""
    return C_M_S * t_s * f_hz / (2 * bw_hz)


def doppler_prf_min_hz(speed_ms: float, wavelength: float, beam_deg: float = 180.0) -> float:
    """Smallest pulse repetition rate that samples the platform's Doppler bandwidth without aliasing,
    4 v sin(theta / 2) / lambda for a full beamwidth theta (180 degrees: any beam)."""
    return 4 * speed_ms * math.sin(math.radians(beam_deg) / 2) / wavelength


def if_trade(ts: dict, f_if_hz: float, range_m: float = USE_CASE_RANGE_M, gap_s: float = GAP_S) -> dict:
    """What an IF limit costs for the use case (range_m, the user's 2 km: not a requirement): the shortest ramp
    time T = 2 R B / (c f_IF), the repetition rate 1 / (T + gap), the widest antenna beam whose Doppler
    bandwidth that rate samples, and the sample rate (2.5 x f_IF, and the integer decimation of the 40 MSPS clock
    that delivers it: fs_actual_hz) and the host stream at that actual rate."""
    bw = tg.value(ts, "chirp_bandwidth_hz")
    t = 2 * range_m * bw / (C_M_S * f_if_hz)
    prf = 1.0 / (t + gap_s)
    lam = wavelength_m(ts)
    v = tg.value(ts, "platform_speed_ms")
    s = prf * lam / (4 * v)
    beam = 180.0 if s >= 1 else 2 * math.degrees(math.asin(s))
    fs = tg.OVERSAMPLE * f_if_hz
    m = decimation_ratio_max(fs)
    fs_actual = ADC_CLOCK_HZ / m
    return dict(f_if_hz=f_if_hz, t_s=t, prf_hz=prf, beam_deg=beam, any_beam=s >= 1, fs_hz=fs, fs_actual_hz=fs_actual,
                stream_mbyte_s=tg.BYTES_PER_SAMPLE_PAIR * fs_actual / 1e6)


def _pair(f, ts):
    """(value, goal value) of a limit whose goal variant is the 3 MHz stretch."""
    return f(tg.value(ts, "if_max_hz")), f(tg.value(ts, "if_max_stretch_hz"))


def _fs_min(ts):
    """Smallest output rate per channel: 2.5 x the IF maximum, rounded up to an integer decimation of the
    40 MSPS clock (5 MSPS for 2 MHz; 7.5 MSPS becomes 8 MSPS for the 3 MHz goal)."""
    return _pair(lambda f: tg.output_rate_hz(tg.OVERSAMPLE * f), ts)


def _m(ts):
    a, b = _pair(lambda f: tg.OVERSAMPLE * f, ts)
    return decimation_ratio_max(a), decimation_ratio_max(b)


def compute(ts: dict) -> dict:
    """Value and goal value of every limit that has one, from the target set."""
    v = lambda k: tg.value(ts, k)  # noqa: E731
    m1, m2 = _m(ts)
    fs1, fs2 = (ADC_CLOCK_HZ / m1, ADC_CLOCK_HZ / m2)
    lam = wavelength_m(ts)
    bw = v("chirp_bandwidth_hz")
    nd = noise_density_dbm_hz()
    lo = v("if_min_hz")
    sup = {d[0]: d[1] for d in tg.derived(ts)}
    return {
        "adc_sample_rate_min_hz": _fs_min(ts),
        "decimation_ratio_max": (m1, m2),
        "output_rate_hz": (fs1, fs2),
        "host_stream_min_mbyte_s": _pair(lambda f: tg.BYTES_PER_SAMPLE_PAIR * tg.output_rate_hz(tg.OVERSAMPLE * f) / 1e6, ts),
        "alias_stopband_edge_hz": (fs1 - v("if_max_hz"), fs2 - v("if_max_stretch_hz")),
        "alias_rejection_db": (alias_rejection_db(m1), alias_rejection_db(m2)),
        "if_flatness_db": (FLATNESS_DB, None),
        "noise_density_dbm_hz": (nd, None),
        "if_band_noise_dbm_at_nf_0": (nd + 10 * math.log10(v("if_max_hz") - lo), nd + 10 * math.log10(v("if_max_stretch_hz") - lo)),
        "range_per_ms_at_if_max_m": _pair(lambda f: range_for_beat_m(f, bw, 1e-3), ts),
        "range_per_ms_at_if_min_m": (range_for_beat_m(lo, bw, 1e-3), None),
        "prf_min_any_beam_hz": (doppler_prf_min_hz(v("platform_speed_ms"), lam), None),
        "supply_min_v": (sup["supply_min_v"], None),
        "supply_max_v": (sup["supply_max_v"], None),
        "input_power_goal_w": (v("supply_current_goal_a") * sup["supply_min_v"], None),
        "input_power_report_w": (v("supply_current_report_a") * sup["supply_min_v"], None),
        "rx_pitch_min_mm": (rx_pitch_band_mm(ts)[0], None),
        "rx_pitch_max_mm": (rx_pitch_band_mm(ts)[1], None),
        "rx_phase_match_max_deg": (v("rx_phase_match_deg"), None),
        "tx_power_min_dbm": (v("tx_power_dbm"), None),
        "ambient_hot_c": (v("ambient_max_c"), v("ambient_goal_max_c")),
        "ambient_cold_c": (v("ambient_min_c"), v("ambient_goal_min_c")),
    }


# ======================================================================================================
# file
# ======================================================================================================
def _read(path: Path = LIMITS_PATH) -> dict:
    data = yaml.safe_load(path.read_text())
    if not isinstance(data, dict) or not isinstance(data.get("limits"), list):
        raise LimitError(f"{path.name}: needs a 'limits' list")
    return data


def validate(data: dict) -> list[str]:
    errs, seen = [], set()
    for e in data["limits"]:
        i = e.get("id", "?")
        for k in REQUIRED_KEYS:
            if not e.get(k):
                errs.append(f"{i}: missing {k}")
        if i in seen:
            errs.append(f"{i}: duplicate id")
        seen.add(i)
        st = e.get("status")
        if st not in STATUSES:
            errs.append(f"{i}: status must be one of {STATUSES}, got {st!r}")
        if st == "open":
            if not e.get("settles"):
                errs.append(f"{i}: open limit needs settles")
            if "value" in e:
                errs.append(f"{i}: open limit has no value (reported on the parameter sheet, not guessed)")
        elif "value" not in e:
            errs.append(f"{i}: {st} limit needs a stored value")
        if st == "set" and not _DATE.match(str(e.get("date", ""))):
            errs.append(f"{i}: a set limit needs the date the user set it (YYYY-MM-DD)")
        if not isinstance(e.get("verifies", []), list):
            errs.append(f"{i}: verifies must be a list of directive ids")
    return errs


def load(targets: str = "default", path: Path = LIMITS_PATH) -> dict:
    """{id: entry} with value / value_goal recomputed from the named target set. For the default set the
    stored values must agree with the recomputed ones."""
    data = _read(path)
    errs = validate(data)
    ts = tg.load(targets)
    calc = compute(ts)
    out = {}
    for e in data["limits"]:
        e = dict(e)
        i = e["id"]
        if e["status"] != "open":
            if i not in calc:
                errs.append(f"{i}: no formula is implemented for this limit")
            else:
                val, goal = calc[i]
                if targets == "default" and not whatif.active():
                    for key, got in (("value", val), ("value_goal", goal)):
                        stored = e.get(key)
                        if (stored is None) != (got is None) or (got is not None and not math.isclose(stored, got, rel_tol=1e-6, abs_tol=1e-9)):
                            errs.append(f"{i}: stored {key} {stored!r} differs from the recomputed {got!r}")
                e["value"], e["value_goal"] = val, goal
        elif i in calc:
            errs.append(f"{i}: is open in the file but has a formula")
        out[i] = e
    extra = set(calc) - set(out)
    if extra:
        errs.append(f"formulas without a limits.yaml entry: {sorted(extra)}")
    if errs:
        raise LimitError("; ".join(errs))
    return out


def value(lims: dict, i: str, goal: bool = False) -> float:
    e = lims[i]
    if e["status"] == "open":
        raise LimitError(f"limit {i} is open: {e['settles']}")
    ov = whatif.limit_override(i, goal)
    if ov is not None:
        return ov
    v = e["value_goal"] if goal else e["value"]
    if v is None:
        raise LimitError(f"limit {i} has no goal value")
    return v


def _fmt(x) -> str:
    return "" if x is None else f"{x:,.6g}"


def format_table(lims: dict) -> str:
    lines = ["| Limit | Unit | Value | Goal / stretch | Status | Formula | Verified by |", "|---|---|---|---|---|---|---|"]
    for i, e in lims.items():
        val = "open" if e["status"] == "open" else _fmt(e["value"])
        goal = "" if e["status"] == "open" else _fmt(e["value_goal"])
        lines.append(f"| {i} | {e['unit']} | {val} | {goal} | {e['status']} | {e['formula']} | {', '.join(e['verifies'])} |")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    name = argv[argv.index("--targets") + 1] if "--targets" in argv else "default"
    try:
        lims = load(name)
    except (LimitError, tg.TargetError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    n_open = sum(e["status"] == "open" for e in lims.values())
    print(f"{len(lims)} limits for target set '{name}': {len(lims) - n_open} with a value, {n_open} open")
    if "--table" in argv:
        print(format_table(lims))
    return 0


if __name__ == "__main__":
    sys.exit(main())
