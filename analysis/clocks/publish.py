#!/usr/bin/env python3
"""Publish `analysis/_shared/handover/clocks.yaml` (the one file `analysis/clocks/` owns, PLAN.md Rule 2).

Every number is read from this domain's own models (`analysis/clocks/models/`), the firmware record
(`docs/firmware-asbuilt.md`) or an FT2232H sheet page; nothing is taken from another domain except the rail voltages of
`power.yaml`, which the models already read. The as-built 40 MHz PFD (`main`) is the main case and 20 MHz (`special`) a
special case: every PLL quantity carries both, and no 20 MHz value is presented as the board as built.

    ./run uv run python analysis/clocks/publish.py            # write the hand-over
    ./run uv run python analysis/clocks/publish.py --check    # recompute, compare, write nothing
    ./run uv run python analysis/clocks/publish.py --show     # print a one-screen summary

Quantities (what a consumer reads; `if_adc`, `spurs`, `supply_noise`, `bringup`, `system`):
  clock_frequencies          Y2, U6 outputs, FPGA 40 and 100 MHz, ADC rate and output rate, ADF4158 REFIN, Y1, FT2232H (CLK-05, 09)
  pfd_rate                   PFD rate per case, R counter, the sheet's limit and the verdict (CLK-02)
  chirp_timing               slope, ramp, delay, repetition, settling, flyback per as-built chirp and PFD case (CLK-03)
  chirp_timing_planning      the same for the planning chirp, a placeholder until the link budget settles it (CLK-03)
  vco_tuning                 VTUNE and Kv against frequency, three temperatures, both curves read from the HMC431LP4 (CLK-01, 03)
  loop_margins               phase margin, crossover, gain margin typ and worst, SW1 open and closed (CLK-01)
  loop_transfer              open, closed, VCO-to-output and tune-line-to-output transfer at 5.2 to 6.0 GHz, nominal parts (CLK-01)
  phase_noise                intrinsic phase noise at the VCO output, total and by source, and its integrated jitter (CLK-04)
  clock_jitter_adc           Y2 and U6 jitter, the ADC's own, and the SNR at 2 and 3 MHz (CLK-06)
  pll_spur_positions         PFD, reference and integer-boundary spur positions per as-built chirp and PFD case (CLK-07)
  pll_spur_positions_planning  the same for the planning chirp (placeholder)
  reference_accuracy         Y2 tolerance, drift and ageing as a range-scale error; Y1 load, tolerance and drive (CLK-08, 09)
  probe_levels               each clock output's levels at its load, VTUNE and VCP at the band edges, MUXOUT (CLK-02, 03, 05)
  missing_quantities         what a consumer may ask for and this domain cannot give, and why
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import sys

import numpy as np
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import handover as HO  # noqa: E402
from analysis.clocks.models import chirp, loop, phase_noise, pll_spurs, reference, registers, tree  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
PRODUCER = "analysis/clocks/publish.py"
VALIDITY = ("kicad/fmcw3.kicad_sch as it is today (2-RX), nominal parts at 25 C unless a row says worst case; firmware commit cb7f097 "
            "(no board read back); as-built PFD 40 MHz 'main', 20 MHz 'special'")
F_TRANSFER_GHZ = (5.20, 5.60, 5.75, 5.90, 6.00)
F_BAND_GHZ = (5.60, 5.75, 5.90)
N_TRANSFER = 61         # log-spaced points per transfer curve
PN_STEP = 10            # every 10th of the 501 offsets of phase_noise.offsets: 100 Hz to 10 MHz in 51 points
PFD_LABEL = {"main": "40 MHz as built", "special": "20 MHz special (not the board as built)"}
FPGA_DOC = "docs/firmware-asbuilt.md section 5"
FT_SHEET = "ftdi-ft2232h-datasheet"


def r(x, n: int = 4):
    if x is None:
        return None
    x = float(x)
    return round(x, n) if math.isfinite(x) else None


def clean(x, n: int = 6):
    """Plain Python, rounded, with a non-finite number as None (YAML-safe, comparable after a round trip)."""
    if isinstance(x, dict):
        return {(k if isinstance(k, (str, int, float, bool)) else str(k)): clean(v, n) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v, n) for v in x]
    if isinstance(x, np.ndarray):
        return [clean(v, n) for v in x.tolist()]
    if isinstance(x, (np.floating, float)):
        return None if not math.isfinite(float(x)) else float(f"{float(x):.{n}g}")
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, np.bool_):
        return bool(x)
    return x


def _producer_files() -> list[pathlib.Path]:
    out = [ROOT / "spec" / "chirp.yaml", ROOT / "spec" / "firmware" / "firmware_chirp_registers.csv",
           ROOT / "analysis" / "_shared" / "handover" / "power.yaml", pathlib.Path(__file__)]
    out += sorted((HERE / "models").glob("*.py"))
    return out


def _row(rows: list[dict], case: str, key: str) -> dict:
    return next(x for x in rows if x["case"] == case and x["id"] == key)


def _decimate(a, step: int):
    return [float(v) for v in np.asarray(a)[::step]]


# ------------------------------------------------------------------------------------------------ quantities
def clock_frequencies(tr: dict, ref: dict, rg: dict) -> dict:
    f40 = tree.F_CLK_HZ   # Y2 40 MHz TCXO; U6 PL133-37 outputs 1:1 (tree.F_CLK_HZ)
    rows = [
        ("y2", f40, "Hz", "TG2520SMN 40 MHz TCXO, nominal (tolerance in reference_accuracy)", "docs/firmware-asbuilt.md section 5; netlist Y2", "as_built"),
        ("u6_clk0", f40, "Hz", "to the FPGA through R13 (U30 N11)", "tree.py, netlist", "as_built"),
        ("u6_clk1", f40, "Hz", "to U1 REFIN through R16", "tree.py, netlist", "as_built"),
        ("u6_clk2", f40, "Hz", "to the ADC U8 through R15 and R21", "tree.py, netlist", "as_built"),
        ("fpga_clock_in", f40, "Hz", "FPGA input clock", FPGA_DOC + ": clk_wiz_0.xci lines 35, 87, 90", "as_built"),
        ("fpga_logic_adc_clock", f40, "Hz", "MMCM output: logic and ADC clock", FPGA_DOC + ": clk_wiz_0.xci", "as_built"),
        ("fpga_microblaze_clock", 100e6, "Hz", "MMCM output: Microblaze", FPGA_DOC + ": clk_wiz_0.xci", "as_built"),
        ("adc_sample_rate", f40, "sample/s per channel", "the two channels share one 12-bit bus, A on the rising edge, B on the falling edge",
         FPGA_DOC + ": adc.vhd lines 52-66", "as_built"),
        ("adc_output_rate", 2e6, "sample/s per channel", "after the decimate-by-20 FIR (Nyquist 1 MHz)", FPGA_DOC + ": fir_compiler_0.xci", "as_built"),
        ("adf4158_refin", f40, "Hz", "REFIN of U1", FPGA_DOC + " section 4: FREQ_REF, helloworld.c line 107", "as_built"),
        ("adf4158_pfd_main", _row(rg["rows"], "asbuilt@main", "pfd")["value"] * 1e6, "Hz", "R counter 1, 40 MHz as built; above the 32 MHz limit (see pfd_rate)", "helloworld.c lines 107-108, 603", "as_built"),
        ("adf4158_pfd_special", _row(rg["rows"], "asbuilt@special", "pfd")["value"] * 1e6, "Hz", "R counter 2, the special case (commit fa60e8b); not the board as built", "helloworld.c, history row", "special"),
        ("usb_crystal_y1", ref["y1"]["clocks"]["y1_hz"], "Hz", "Y1 ABM10-167-12.000MHZ at U33 XTIN/XTOUT", "netlist; ABM10 sheet", "as_built"),
        ("ft2232h_internal_pll", 480e6, "Hz", "12 MHz to 480 MHz PLL inside U33 (sheet p1, p26)", FT_SHEET + " p1, p26", "datasheet"),
        ("ft2232h_clkout", 60e6, "Hz",
         "CLKOUT in the FT245 synchronous FIFO mode (period 16.67 ns); whether the board's EEPROM selects that mode is not read back, "
         "usb_sync.vhd is the firmware's USB side", FT_SHEET + " p31 Table 4.1 t1", "datasheet, mode assumed"),
    ]
    return {x[0]: {"hz": x[1], "unit": x[2], "what": x[3], "source": x[4], "status": x[5]} for x in rows}


def pfd_rate(rg: dict) -> dict:
    out = {}
    for pname in ("main", "special"):
        key = f"asbuilt@{pname}"
        pf, rc = _row(rg["rows"], key, "pfd"), _row(rg["rows"], key, "rcounter")
        out[pname] = {"pfd_hz": pf["value"] * 1e6, "r_counter": rc["value"], "limit": pf["limit"], "page": pf["page"], "status": pf["status"],
                      "note": pf["note"], "label": PFD_LABEL[pname], "basis": "as the code computes, no board read back"}
    return out


def _chirp_case(cc: dict, rows: list[dict], key: str) -> dict:
    inp = cc["inputs"]
    ramp, delay = inp["ramp_s"], inp["delay_s"]
    row = {x["id"]: x for x in rows if x["case"] == key}
    fb = [m["m"]["fb_settle_s"] for m in cc["corners"]]
    rs = [m["m"]["ramp_settle_s"] for m in cc["corners"]]
    fin = [x for x in fb if x is not None and math.isfinite(x)]
    rfin = [x for x in rs if x is not None and math.isfinite(x)]
    return {
        "chirp_status": cc["chirp_status"], "pfd_status": cc["pfd_status"], "label": PFD_LABEL[inp["pfd_case"]],
        "start_hz": inp["start_hz"], "stop_hz": inp["stop_hz"], "sweep_hz": inp["sweep_hz"], "ramp_s": ramp, "delay_s": delay,
        "slope_hz_per_s": inp["sweep_hz"] / ramp, "repetition_hz": 1.0 / (ramp + delay), "steps": inp["steps"], "step_hz": inp["step_hz"],
        "icp_a": cc["icp_a"], "corners": len(cc["corners"]),
        "ramp_settle_s": {"typ": row["ramp_settle"]["typ"] * 1e-6, "worst": row["ramp_settle"]["worst"] * 1e-6,
                          "corners_not_settled": len(rs) - len(rfin), "worst_corner": row["ramp_settle"]["corner"]},
        "ramp_settle_fraction_of_ramp_worst": r(row["ramp_settle"]["worst"] * 1e-6 / ramp, 4),
        "flyback_settle_s": {"corners_settled": len(fin), "of": len(fb), "min": min(fin) if fin else None, "max": max(fin) if fin else None},
        "tracking_error_hz": {"typ": row["tracking"]["typ"] * 1e3, "worst": row["tracking"]["worst"] * 1e3, "worst_corner": row["tracking"]["corner"]},
        "vtune_v": {"min": row["vtune"]["worst"], "max_typ": row["vtune"]["typ"], "span": row["vtune"]["value"]},
        "vcp_v": {"min": row["vcp"]["worst"], "span": row["vcp"]["value"], "status": row["vcp"]["status"]},
        "undershoot_min_ghz": row["undershoot"]["worst"], "linear_region_flags": row["linear_region"]["worst"],
        "repetition_vs_req08": {"value_hz": row["repetition"]["value"], "status": row["repetition"]["status"], "limit": row["repetition"]["limit"]},
        "verdicts": {k: row[k]["status"] for k in ("vco_band", "req_band", "vtune", "vcp", "ramp_settle", "tracking", "linearity", "undershoot",
                                                   "repetition", "flyback", "lock_detect")},
        "linear_model_holds": {"ramp_s": cc["linear_ramp_s"], "flyback_s": cc["linear_flyback_s"],
                               "note": "None = the linear settling time is not claimed (the model leaves its linear region); see the verdicts"},
    }


def chirp_timing(ch: dict, planning: bool) -> dict:
    out = {}
    for key, cc in ch["cases"].items():
        name, pname = key.split("@")
        if (name == "planning") != planning:
            continue
        out[key] = _chirp_case(cc, ch["rows"], key)
    return out


def vco_tuning() -> dict:
    f = np.round(np.arange(5.20, 6.2001, 0.05), 3)
    out = {"f_ghz": [float(x) for x in f], "vtune_v": {}, "kv_hz_per_v": {}, "kv_slope_hz_per_v": {}}
    for t in (-40.0, 25.0, 85.0):
        v = loop.vtune_at(f, t)
        out["vtune_v"][f"{t:g}C"] = [r(x, 4) for x in v]
        out["kv_hz_per_v"][f"{t:g}C"] = [r(loop.kv_sens(x), 0) if math.isfinite(x) else None for x in v]
        out["kv_slope_hz_per_v"][f"{t:g}C"] = [r(loop.kv_slope(x), 0) if math.isfinite(x) else None for x in v]
    out["note"] = ("HMC431LP4 tuning curve at 25 C (sheet), the sensitivity curve and the slope of the frequency curve as two readings of Kv; "
                   "-40 and 85 C use the sheet's temperature curves; None = outside the curve")
    return out


def loop_margins(lp: dict) -> dict:
    out = {}
    for key, c in lp["cases"].items():
        t, w = c["typ"], c["worst"]
        out[key] = {"label": PFD_LABEL[c["pfd_case"]], "pfd_status": c["status"], "pfd_hz": c["pfd_hz"], "span_ghz": list(c["span_ghz"]),
                    "sw1_closed": c["sw1"], "cp_code": c["code"], "icp_a": c["icp_a"], "gains_searched": c["n_gains"],
                    "pm_deg": {"typ": t["pm"], "worst": w["pm"], "worst_at": loop.corner_text(w)},
                    "crossover_hz": {"typ": t["fc"], "typ_range": list(t["fc_range"]), "worst_range": list(w["fc_range"])},
                    "gm_db": {"typ": t["gm"], "worst": w["gm_min"]}}
    return out


def _log_index(n_total: int, f: np.ndarray) -> np.ndarray:
    target = np.geomspace(f[0], f[-1], N_TRANSFER)
    return np.unique(np.searchsorted(f, target).clip(0, n_total - 1))


def loop_transfer() -> dict:
    out = {}
    for pname in ("main", "special"):
        for fg in F_TRANSFER_GHZ:
            try:
                t = loop.transfers(pname, fg, 25.0)
            except Exception:  # noqa: BLE001 - outside the tuning curve
                out[f"{fg:.2f}@{pname}"] = None
                continue
            idx = _log_index(len(t["f"]), t["f"])
            entry = {"label": PFD_LABEL[pname], "f_ghz": fg, "n": t["n"], "vtune_v": t["vtune"], "kv_hz_per_v": t["kv"], "loop_gain_k": t["k"],
                     "offset_hz": [float(t["f"][i]) for i in idx]}
            for nm, key in (("open", "open"), ("closed", "closed"), ("vco_to_out", "vco"), ("tune_to_out_rad_per_v", "tune")):
                h = np.asarray(t[key])[idx]
                entry[nm + "_mag_db"] = [r(20 * math.log10(abs(x)), 2) for x in h]
                entry[nm + "_phase_deg"] = [r(math.degrees(math.atan2(x.imag, x.real)), 1) for x in h]
            pm, fc = _margin(t["f"], t["open"])
            entry["linear_loop_stable"] = bool(pm is not None and pm > 0)
            entry["pm_deg_nominal"] = r(pm, 1)
            entry["crossover_hz_nominal"] = r(fc, 0)
            out[f"{fg:.2f}@{pname}"] = entry
    return out


def _margin(f, t) -> tuple[float | None, float | None]:
    """Phase margin (deg) and crossover (Hz) of an open-loop curve: the last crossing of |T| = 1 and 180 deg plus the unwrapped phase there."""
    f, t = np.asarray(f), np.asarray(t)
    mag = np.abs(t)
    above = np.nonzero(mag >= 1.0)[0]
    if not len(above) or above[-1] >= len(f) - 1:
        return None, None
    i = above[-1]
    w = (mag[i] - 1.0) / (mag[i] - mag[i + 1])
    ph = np.unwrap(np.angle(t))
    return float(180.0 + math.degrees(ph[i] + w * (ph[i + 1] - ph[i]))), float(f[i] + w * (f[i + 1] - f[i]))


def pn_spectrum(pn: dict) -> dict:
    out = {}
    offs = _decimate(pn["offsets"], PN_STEP)
    for key, s in pn["spectra"].items():
        f, pname = key.split("@")
        tt = loop.transfers(pname, float(f), 25.0)
        pm, _ = _margin(tt["f"], tt["open"])
        ok = pm is not None and pm > 0
        j = s["jitter"]
        out[key] = {"label": PFD_LABEL[pname], "f_ghz": float(f), "n": s["meta"]["n"], "kv_hz_per_v": s["meta"]["kv"],
                    "linear_loop_stable": bool(ok), "offset_hz": offs,
                    "total_dbc_hz": [r(x, 2) for x in s["total"][::PN_STEP]],
                    "by_source_dbc_hz": {nm: [r(x, 2) for x in s[nm][::PN_STEP]] for nm in s["meta"]["names"]},
                    "vco_free_running_dbc_hz": [r(x, 2) for x in s["vco_free"][::PN_STEP]],
                    "integrated": {"deg_rms": r(j["deg"], 3), "rad_rms": r(j["rad"], 5), "fs_rms": r(j["fs"], 1), "dbc": r(j["dbc"], 2),
                                   "band_hz": list(j["band"])}}
    return out


def clock_jitter(tr: dict) -> dict:
    j = tr["jitter"]
    return {"y2_s_rms": j["y2_s"], "y2_to_5mhz_s_rms": j["y2_5mhz_s"], "u6_s_rms": j["u6_s"], "clock_s_rms": j["clock_s"],
            "adc_aperture_s_rms": j["adc_s"], "total_s_rms": j["total_s"],
            "snr_db": {f"{int(f / 1e6)}MHz": v for f, v in j["snr"].items()},
            "basis": "Y2 phase noise is the 26 MHz sheet figure assumed for the 40 MHz unit (flagged in CLK-04); the floor above 5 MHz is extrapolated",
            "adc_mode": tr["adc_mode"]["text"]}


def spurs(sp: dict, planning: bool) -> dict:
    out = {}
    for key, c in sp["cases"].items():
        name, pname = key.split("@")
        if (name == "planning") != planning:
            continue
        pos, bd, rp = c["positions"], c["boundary"], c["ripple"]
        row = {x["id"]: x for x in sp["rows"] if x["case"] == key}
        out[key] = {
            "label": PFD_LABEL[pname], "chirp_status": c["inputs"]["chirp_status"], "pfd_hz": pos["pfd_hz"], "loop_fc_hz": c["fc_hz"],
            "carrier_ghz": list(pos["carrier_ghz"]), "pfd_sidebands_ghz": {k: list(v) for k, v in pos["sidebands_ghz"].items()},
            "ref_hz": pos["ref_hz"], "ref_is_pfd_multiple": bool(pos["ref_is_pfd_multiple"]),
            "integer_boundary": {"crossings": bd["n_cross"], "inner_crossings": bd["n_inner"], "at_ramp_start": bd["at_start"],
                                 "at_ramp_end": bd["at_end"], "dwell_us_per_crossing": bd["dwell_us"], "share_of_ramp_within_fc": bd["share_in_fc"],
                                 "share_of_ramp_within_5fc": bd["share_in_5fc"], "first_ghz": bd["first_hz"] / 1e9, "last_ghz": bd["last_hz"] / 1e9},
            "charge_pump_ripple_dbc_per_ua": rp["dbc_per_ua"], "pfd_attenuation_db": c["attenuation_db"],
            "level_dbc": {"reference_feedthrough_bound": sp["ref_spur_bound_dbc"],
                          "basis": "the ADF4158 sheet gives a -90 dBc bound on reference feedthrough only; no level is claimed for the PFD or integer-boundary spurs "
                                   "(a level would need the board's measured leakage: spur levels are brd-10)"},
            "verdicts": {k: row[k]["status"] for k in ("pfd_spur", "ref_spur", "ib_cross", "ib_share", "ripple")},
        }
    return out


def reference_accuracy(ref: dict) -> dict:
    b = ref["y2"]["budget"]
    row = {x["id"]: x for x in ref["rows"]}
    y1 = ref["y1"]
    return {
        "y2": {"budget_ppm": {k: {"linear": b[k]["linear_ppm"], "rss": r(b[k]["rss_ppm"], 3)} for k in ("start", "year1", "year10")},
               "range_scale_error": "-x at every range: slope ~ fref^2 and fs ~ fref, so the range reads x ppm short when Y2 is x ppm fast",
               "error_mm_at_1500m_year10": r(row["range_scale_1500"]["worst"], 2) if row["range_scale_1500"].get("worst") is not None else row["range_scale_1500"]["value"],
               "range_resolution_m": r(ref["y2"]["resolution_m"], 4),
               "above_adc_fs_max_hz_at_year10": row["y2_vs_adc_fs"]["value"], "verdicts": {k: row[k]["status"] for k in
                                                                                         ("y2_ppm_start", "y2_ppm_year1", "y2_ppm_year10", "range_scale_1500", "range_scale_2000", "y2_vs_adc_fs")}},
        "y1": {"hz": y1["clocks"]["y1_hz"], "load_cap_pf": r(y1["cl0"] * 1e12, 2), "load_cap_range_pf": [r(y1["cl_lo"] * 1e12, 3), r(y1["cl_hi"] * 1e12, 3)],
               "stray_needed_pf": r(y1["stray_needed"] * 1e12, 2), "tolerance_linear_ppm": y1["tol_linear_ppm"], "tolerance_rss_ppm": r(y1["tol_rss_ppm"], 1),
               "gm_crit_ms": r(y1["gm_crit_s"] * 1e3, 3), "swing_100uw_vpp": r(y1["swing_100uw_vpp"], 3),
               "verdicts": {k: row[k]["status"] for k in ("load_cap", "tolerance", "temp_range", "drive", "startup", "pull")}},
    }


def probe_levels(tr: dict, lp: dict, ch: dict, rg: dict) -> dict:
    lv = {}
    for k, name in (("fpga", "u6_clk0_at_fpga_n11"), ("refin", "u6_clk1_at_u1_refin"), ("adc", "u6_clk2_at_adc_u8")):
        x = tr["levels"][k]
        lv[name] = {"load": x["load"], "high_v": {"min": r(x["high_min"], 4), "typ": r(x["high_typ"], 4), "max": r(x["high_max"], 4)}, "low_v": x["low"],
                    "limit_typ_v": r(x["limit_typ"], 4), "limit_min_v": r(x["limit_min"], 4), "margin_v": {"typ": r(x["margin_typ"], 4), "worst": r(x["margin_worst"], 4)},
                    "rail": x["rail"]["rail"], "edge": dict(tr["edges"][k])}
    ops = {}
    for span, pts in lp["operating_points"].items():
        ops[span] = [{k: (r(v, 4) if isinstance(v, float) else v) for k, v in o.items()} for o in pts]
    vt = {}
    for key in ("asbuilt@main", "planning@main"):
        rowv = {x["id"]: x for x in ch["rows"] if x["case"] == key}
        vt[key.split("@")[0]] = {"vtune_min_v": rowv["vtune"]["worst"], "vtune_span_v": rowv["vtune"]["value"], "vcp_span_v": rowv["vcp"]["value"],
                                 "at": rowv["vtune"]["corner"]}
    mux = _row(rg["rows"], "asbuilt@main", "muxout")
    return {"clock_outputs": lv, "y2_output_vpp": {"min": _row(tr["rows"], "tree@y2_u6", "fin_amp")["value"], "source": "TG2520SMN p1 (minimum, into 10 kohm // 10 pF)"},
            "vtune_vcp_at_edges": ops, "vtune_over_chirp": vt,
            "muxout": {"r0_code_and_readback": mux["value"], "status": mux["status"], "note": mux["note"],
                       "use": "the FPGA reads the ramp status on MUXOUT (docs/firmware-asbuilt.md); no level was measured or modelled"}}


def missing_quantities() -> dict:
    return {
        "status": "missing",
        "items": {
            "pll_spur_levels_pfd_and_integer_boundary": "no sheet level; needs the leakage and a measured spectrum (brd-10 and Step 5)",
            "fpga_mmcm_added_jitter": "the XC7A100T sheet gives MMCM jitter only for its own outputs, not read in this directive; the ADC clock path is Y2 -> U6, not the MMCM",
            "u6_additive_phase_noise_by_offset": "PL133-37 gives cycle jitter only (80 fs rms assumed from the sheet figure), no spectrum",
            "y2_phase_noise_40mhz": "TG2520SMN gives phase noise for the 26 MHz unit only; the 40 MHz value is an assumption (CLK-04)",
            "cycle_slip_behaviour": "time-domain cycle-slip simulation is Step 5 (out of scope of brd-08)",
            "measured_leakage_phase_noise_floor": "the receive floor from phase noise on the leakage is brd-06 / system",
            "supply_ripple_as_jitter": "clock-supply folding is brd-06",
        },
    }


def quantities() -> dict[str, dict]:
    rg, lp, ch = registers.analyse(), loop.analyse(), chirp.analyse()
    pn, sp, tr, rf = phase_noise.analyse(), pll_spurs.analyse(), tree.analyse(), reference.analyse()
    planning_note = "planning chirp: the 1 ms ramp, 10 us delay and sawtooth are placeholders until the user's link budget settles them (spec/chirp.yaml)"

    def q(value, unit, case, deps=None, validity=VALIDITY, placeholder=False):
        return {"value": clean(value), "unit": unit, "case": case, "validity_range": validity, "placeholder": placeholder, "depends_on": deps or []}

    pw = ["power.rail_voltage_at_pin"]
    return {
        "clock_frequencies": q(clock_frequencies(tr, rf, rg), "Hz", "nominal; each row names its source and whether it is as built, a datasheet value or an assumed mode"),
        "pfd_rate": q(pfd_rate(rg), "Hz", "40 MHz main (as built, over the 32 MHz limit) | 20 MHz special"),
        "chirp_timing": q(chirp_timing(ch, False), "s, Hz, Hz/s", "as-built host chirp (5.20 GHz, 800 MHz, 100 us) and its 250 us test chirp x PFD case; 72 corners each", pw),
        "chirp_timing_planning": q(chirp_timing(ch, True), "s, Hz, Hz/s", planning_note, pw, validity=VALIDITY + "; " + planning_note, placeholder=True),
        "vco_tuning": q(vco_tuning(), "V, Hz/V", "HMC431LP4 curves at -40, 25 and 85 C, 5.20 to 6.20 GHz"),
        "loop_margins": q(loop_margins(lp), "deg, Hz, dB", "typ = nominal parts at 25 C; worst = every corner (Kv both readings, ICP, part tolerances, temperature); SW1 open and closed", pw),
        "loop_transfer": q(loop_transfer(), "dB, deg", "nominal parts, 25 C, SW1 open; one curve per frequency and PFD case; the 5.20 GHz curve at 40 MHz is unstable (flagged)", pw),
        "phase_noise": q(pn_spectrum(pn), "dBc/Hz", "nominal parts, 25 C; Y2 phase noise is the 26 MHz sheet figure assumed for 40 MHz; invalid where the loop is unstable"),
        "clock_jitter_adc": q(clock_jitter(tr), "s rms, dB", "Y2 and U6 jitter against the ADC's SNR at 2 and 3 MHz input", pw),
        "pll_spur_positions": q(spurs(sp, False), "GHz, Hz, dBc", "as-built host chirps x PFD case; level only where the ADF4158 sheet gives one"),
        "pll_spur_positions_planning": q(spurs(sp, True), "GHz, Hz, dBc", planning_note, validity=VALIDITY + "; " + planning_note, placeholder=True),
        "reference_accuracy": q(reference_accuracy(rf), "ppm, mm, pF", "Y2 over its start, 1 year and 10 year limits at 0 to 70 C ambient; Y1 as fitted"),
        "probe_levels": q(probe_levels(tr, lp, ch, rg), "V", "ambient rails of power.yaml (min, typ, max); VTUNE and VCP over -40, 25 and 85 C VCO", pw),
        "missing_quantities": q(missing_quantities(), "-", "quantities a consumer may look for that this domain does not give"),
    }


def build() -> tuple[dict, str]:
    return quantities(), HO.producer_hash(_producer_files())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Publish analysis/_shared/handover/clocks.yaml")
    ap.add_argument("--check", action="store_true", help="recompute and compare with the committed file")
    ap.add_argument("--show", action="store_true", help="print a summary, write nothing")
    args = ap.parse_args(argv)
    qs, phash = build()
    if args.show:
        print(json.dumps({k: (list(v["value"]) if isinstance(v["value"], dict) else len(v["value"])) for k, v in qs.items()}, indent=1, default=str)[:3500])
        return 0
    hp = HO.handover_path("clocks")
    if args.check:
        if not hp.is_file():
            print(f"[clocks/publish] missing {hp.relative_to(ROOT)}", file=sys.stderr)
            return 1
        doc = yaml.safe_load(hp.read_text()) or {}
        if doc.get("quantities") != json.loads(json.dumps(qs)):
            print(f"[clocks/publish] {hp.relative_to(ROOT)} differs from live recomputation; re-run publish.py", file=sys.stderr)
            return 1
        print(f"[clocks/publish] check OK ({len(qs)} quantities)")
        return 0
    out = HO.write_handover("clocks", producer=PRODUCER, producer_hash_val=phash, quantities=qs, consumes=["power"])
    print(f"wrote {out.relative_to(ROOT)} ({len(qs)} quantities)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
