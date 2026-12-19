#!/usr/bin/env python3
"""Breadth assembler for `analysis/if_adc/` (`brd-05`: IFA-01 to IFA-09).

Runs the pure models under `models/`, hands their results to `views.py` and writes `sim/survey.json`, the file `coverage.yaml` reads.
No physics here and no hand-typed result. LTspice results are read from the cache `sim/ltspice/` (never run here: LTspice runs in the
`fmcw3-sim` image, `./run --sim-batch python3 analysis/if_adc/sim/<script>.py --run`).

    ./run uv run python analysis/if_adc/survey.py             # write sim/survey.json
    ./run uv run python analysis/if_adc/survey.py --check     # recompute in memory, compare, write nothing
    ./run uv run python analysis/if_adc/survey.py --show      # print the committed survey, write nothing
    ./run uv run python analysis/if_adc/survey.py --coverage  # rewrite coverage.yaml from views.META
"""
from __future__ import annotations

import argparse
import json
import math
import os
import pathlib
import sys
from typing import Any

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import whatif  # noqa: E402

from analysis._shared import netlist as NL  # noqa: E402
from analysis.if_adc import inputs as IN  # noqa: E402
from analysis.if_adc import views  # noqa: E402

SURVEY_JSON = HERE / "sim" / "survey.json"


def analyses() -> dict[str, Any]:
    from analysis.if_adc.models import if_network
    from analysis.if_adc.models import decimator
    from analysis.if_adc.models import noise
    out = {"if_network": if_network.analyse(), "decimator": decimator_analysis(decimator), "noise": noise_analysis(noise, decimator, if_network)}
    from analysis.if_adc.models import headroom
    h = headroom.analyse()
    if not h["missing"]:                                   # LTspice runs are stored by sim/leakage_step.py; with none stored the rows are not built
        out["headroom"] = headroom.summary(h)
    from analysis.if_adc.models import u45_adc
    u = u45_adc.analyse()
    if not u["missing"]:
        out["u45_adc"] = {"loop": u45_adc.loop_summary(u), "settle": u45_adc.settle_summary(u), "cm": u["cm"]}
    from analysis.if_adc.models import range as RG
    from analysis.if_adc.models import harmonics as HM
    out["range"] = range_analysis(RG, out["noise"])
    out["harmonics"] = harmonics_analysis(HM, RG, out["noise"])
    from analysis.if_adc.models import adc_pins, matching
    out["adc_pins"] = adc_pins_analysis(adc_pins)
    out["matching"] = matching_analysis(matching, if_network)
    return out


CASE_OF = {"typ": "vented", "worst": "worst_hot"}            # the noise cases that stand for the typical and the worst column


def range_analysis(RG, N) -> dict[str, Any]:
    """IFA-07: the planning chirp of spec/targets.yaml, TX power from rf_chain, the floor curves of IFA-02, both cases and both channels."""
    bw, dur = IN.target("chirp_bandwidth_hz"), IN.target("chirp_duration_s")
    f0 = (IN.target("freq_min_ghz") + IN.target("freq_max_ghz")) / 2 * 1e9
    g = IN.target("antenna_gain_dbi")
    tx = IN.tx_power()
    win = RG.window_losses_db()
    loss = win["enbw_db"] + win["scallop_db"]
    slope = bw / dur
    out: dict[str, Any] = {"slope_hz_s": slope, "ramp_s": dur, "bandwidth_hz": bw, "f_carrier_hz": f0, "gain_dbi": g, "max_range_m": IN.target("max_range_m"), "tx": tx, "window": win, "loss_db": loss,
                           "rcs_m2": RG.TARGET_RCS_M2, "snr_db": RG.DETECT_SNR_DB, "f_hz": N["f_eval_hz"], "f_lo_hz": N["f_lo_hz"], "cases": {}}
    for col, case in CASE_OF.items():
        pt = tx["typ_dbm"] if col == "typ" else tx["low_dbm"]
        res = {"pt_dbm": pt, "channels": {}}
        for ch in IN.CHANNELS:
            cs = N["channels"][ch]["cases"][case]
            res["channels"][ch] = {k: RG.thermal_range(N["f_eval_hz"], cs[key], slope_hz_s=slope, ramp_s=dur, pt_dbm=pt, g_dbi=g, f_carrier_hz=f0, loss_db=loss)
                                   for k, key in (("as_built", "floor_curve_dbm_hz"), ("ideal", "floor_curve_ideal_dbm_hz"))}
        out["cases"][col] = res
    f_max = IN.target("max_range_m")
    out["allowed_floor_dbm_hz"] = {col: RG.floor_allowed_dbm_hz(c["pt_dbm"], g, f0, RG.TARGET_RCS_M2, f_max, dur, loss, RG.DETECT_SNR_DB) for col, c in out["cases"].items()}
    # the register's formula applies at the range of the beat frequency considered: R(f) = c f / (2 S); the 100 kHz rows are judged at that range, not at R_max
    f_ref = 1e5
    r_ref = float(RG.range_of_beat(f_ref, slope))
    out["ref_beat_hz"], out["ref_range_m"] = f_ref, r_ref
    out["allowed_floor_at_ref_dbm_hz"] = {col: RG.floor_allowed_dbm_hz(c["pt_dbm"], g, f0, RG.TARGET_RCS_M2, r_ref, dur, loss, RG.DETECT_SNR_DB) for col, c in out["cases"].items()}
    out["beat_at_max_range_hz"] = float(RG.beat_hz(f_max, slope))
    out["alias_range_m"] = {"as_built_nyquist": float(RG.range_of_beat(N["nyquist_hz"], slope)), "5msps": float(RG.range_of_beat(2.5e6, slope)), "if_max": float(RG.range_of_beat(IN.target("if_max_hz"), slope))}
    return out


def harmonics_analysis(HM, RG, N) -> dict[str, Any]:
    """IFA-08: the beat of the leakage over the as-built chirp (rf_chain hand-over), its 2nd and 3rd harmonic from U45 and from the converter against the noise in the bin."""
    from analysis._shared.parts import ltc2292 as ADC
    lk = IN.leakage()
    ch = IN.chirp()["main"]
    slope, ramp = ch["slope_hz_per_s"], ch["ramp_s"]
    lo = N["f_lo_hz"]
    out: dict[str, Any] = {"slope_hz_s": slope, "ramp_s": ramp, "f_lo_hz": lo, "enbw_db": RG.window_losses_db()["enbw_db"], "carrier_dbfs": 0.0, "cases": {}}
    for col, case in CASE_OF.items():
        fb = lk["beat_hz"][col]
        sfdr = ADC.SFDR_5MHZ_DB if col == "typ" else ADC.SFDR_20MHZ_MIN_DB
        ents = {}
        for k in (2, 3):
            f = k * fb
            floor = min(HM.interp_curve(N["f_eval_hz"], N["channels"][c]["cases"][case]["dbfs_hz_curve"], f) for c in IN.CHANNELS)
            nb = HM.bin_floor_dbfs(floor, ramp)
            u45 = HM.u45_harmonic_dbfs(0.0, k, col)
            u8 = HM.u8_harmonic_dbfs(0.0, sfdr)
            ents[str(k)] = {"f_hz": f, "in_band": f >= lo, "floor_dbfs_hz": floor, "bin_floor_dbfs": nb, "u45_dbfs": u45, "u8_dbfs": u8, "u45_snr_db": u45 - nb, "u8_snr_db": u8 - nb,
                            "range_m": HM.false_target(fb, k, slope)["range_m"], "leak_range_m": HM.false_target(fb, k, slope)["leak_range_m"],
                            "u45_carrier_for_detect_dbfs": HM.u45_carrier_for(RG.DETECT_SNR_DB, nb, k, col), "u8_carrier_for_detect_dbfs": HM.u8_carrier_for(RG.DETECT_SNR_DB, nb, sfdr)}
        slope_plan = IN.target("chirp_bandwidth_hz") / IN.target("chirp_duration_s")
        out["cases"][col] = {"f_b_hz": fb, "sfdr_db": sfdr, "planning_beat_hz": slope_plan * lk["delay_s"][col], "detect_snr_db": RG.DETECT_SNR_DB, "harmonics": ents, "hd_ref_dbc": HM.HD_REF_DBC[col]}
    return out


def adc_pins_analysis(AP) -> dict[str, Any]:
    """IFA-06: the netlist checks of `models/adc_pins.py` with the hand-over levels they are compared with."""
    rails = {r["rail"]: r for r in IN.rail_at_pin("U8")}
    pl = IN._ho("clocks")["probe_levels"]
    c = pl["value"]["clock_outputs"]["u6_clk2_at_adc_u8"]
    io = {r["signal"]: r for r in IN._ho("digital_io")["enable_reset_pg_polarity"]["value"]}
    volts = [io[s]["config_voltage_v"] for s in ("/fpga/ADC_OE1", "/fpga/ADC_OE2", "/fpga/ADC_SHDN1", "/fpga/ADC_SHDN2")]
    margins = [io[s]["margin_mv"] for s in ("/fpga/ADC_OE1", "/fpga/ADC_OE2", "/fpga/ADC_SHDN1", "/fpga/ADC_SHDN2")]
    return {"pins": AP.analyse(), "rails": rails,
            "clk_level": {"min": c["high_v"]["min"], "typ": c["high_v"]["typ"], "max": c["high_v"]["max"], "limit_min": c["limit_min_v"], "margin_worst_v": c["margin_v"]["worst"],
                          "margin_typ_v": c["margin_v"]["typ"], "placeholder": bool(pl["placeholder"])},
            "oe_shdn": {"typ": rails["3V3D"]["typ_v"], "max": max(volts), "margin_mv": min(margins)}}


def matching_analysis(MT, N) -> dict[str, Any]:
    """IFA-09: the nodal tolerance search of `models/matching.py` and the sheet's channel-match figures."""
    r_fb = next(e["value"] for e in N.build("RX1")["elements"] if e["name"] == "R39")
    return {"match": MT.analyse(), "adc_match": MT.adc_match(), "u45_match": MT.u45_match(r_fb), "r_fb": r_fb}


RF_CASES = {"vented": "vented", "still": "headline", "hot": "hot", "worst_hot": "hot"}      # rf_chain case -> thermal temperature of the local parts


def noise_analysis(Z, D, N) -> dict[str, Any]:
    """IFA-02: per channel and case, the noise at the antenna port as built and against the ideal brick wall, with the parts that make it."""
    from analysis._shared.parts import lt6232 as OPA
    from analysis._shared.parts import ltc2292 as ADC
    dec = IN.decimator()["items"]
    v = lambda k: dec[k]["value"]  # noqa: E731
    fs_in = float(v("input_sample_rate_mhz")) * 1e6
    fs_out = fs_in / int(v("decimation_rate"))
    h = D.quantise(D.read_coe(ROOT / IN.decimator()["coefficient_file_local"]), int(v("coefficient_fractional_bits")), int(v("coefficient_width_bits")))
    words = D.words(h, int(v("accumulator_width_bits")), int(v("output_width_bits")), int(v("coefficient_fractional_bits")), int(v("data_width_bits")),
                    int(v("data_fractional_bits")), int(v("adc_word_bits")), float(np.abs(D.response(h, [1e6], fs_in))[0]))
    f_eval = np.linspace(IN.target("if_min_hz"), fs_out / 2, 99)
    f_ideal5 = np.linspace(IN.target("if_min_hz"), 2.5e6, 249)
    lo, nyq = IN.target("if_min_hz"), fs_out / 2
    temps_c = {ref: IN.local_temp(ref) for ref in ("U29", "U45", "U8")}
    jit = IN.jitter()
    out: dict[str, Any] = {"f_eval_hz": [float(x) for x in f_eval], "fs_out_hz": fs_out, "f_lo_hz": lo, "nyquist_hz": nyq, "band_ideal5_hz": 2.5e6, "words": words, "images_included": Z.IMAGES_MAX,
                           "adc_noise_from_snr_lsb_typ": Z.adc_noise_from_snr_lsb(ADC.SNR_5MHZ_DB), "adc_noise_from_snr_lsb_worst": Z.adc_noise_from_snr_lsb(ADC.SNR_20MHZ_MIN_DB), "adc_noise_floor_lsb": Z.adc_noise_floor_lsb(),
                           "adc_noise_lsb_typ": Z.adc_noise_lsb_rms(ADC.SNR_5MHZ_DB), "adc_noise_lsb_worst": Z.adc_noise_lsb_rms(ADC.SNR_20MHZ_MIN_DB),
                           "adc_transition_lsb": ADC.TRANSITION_NOISE_LSB, "jitter": {"clock_s_rms": jit["clock_s_rms"], "total_s_rms": jit["total_s_rms"],
                           "snr_clock_1mhz_db": Z.jitter_snr_db(1e6, jit["clock_s_rms"]), "snr_clock_2mhz_db": Z.jitter_snr_db(2e6, jit["clock_s_rms"]),
                           "snr_handover_2mhz_with_clock_db": jit["snr_db"]["2MHz"]["with_clock"]}, "channels": {}}
    for ch in IN.CHANNELS:
        circ = N.build(ch)
        ex = N.search(circ)["extremes"]
        pars = {"typ": N.typical_params(), "worst": ex["g_1m"]["min"][1]}
        smp = {k: Z.sampled(circ, P) for k, P in pars.items()}
        res: dict[str, Any] = {"worst_params": N.describe(pars["worst"]), "cases": {}}
        for case, tkey in RF_CASES.items():
            worst = case == "worst_hot"
            fe = IN.front_end(ch, case)
            tc = {ref: (temps_c[ref][{"vented": "vented_c", "headline": "headline_c", "hot": "hot_c"}[tkey]]) for ref in temps_c}
            tk = {"pull_ups": tc["U29"], "loss": tc["U45"], "input_r": tc["U45"], "feedback_r": tc["U45"], "series_r": tc["U8"]}
            tk = {k: x + 273.15 for k, x in tk.items()}
            cs = {"g_fe_db": fe["gain_db"], "nf_db": fe["nf_db"], "temps_k": tk, "en_v": (OPA.EN_MAX_NV if worst else OPA.EN_TYP_NV) * 1e-9, "in_a": OPA.IN_UNBAL_PA * 1e-12,
                  "snr_db": ADC.SNR_20MHZ_MIN_DB if worst else ADC.SNR_5MHZ_DB}
            s = smp["worst" if worst else "typ"]
            r = Z.chain(s, cs, h, fs_out, f_eval, words, int(v("decimation_rate")))
            i100 = int(np.argmin(np.abs(f_eval - 1e5)))
            ab, idl = r["as_built_total_w_hz"], r["ideal_total_w_hz"]
            id5 = Z.ideal_at(s, cs, f_ideal5)
            gp100 = float(10 ** (r["gain_signal_db"][i100] / 10))
            bd = {k: float(r["as_built_w_hz"][k][i100] / ab[i100]) for k in r["as_built_w_hz"]}
            bdi = {k: float(r["ideal_w_hz"][k][i100] / idl[i100]) for k in r["ideal_w_hz"]}
            res["cases"][case] = {
                "front_end": {"gain_db": fe["gain_db"], "nf_db": fe["nf_db"]}, "temps_c": {k: x - 273.15 for k, x in tk.items()}, "en_nv": cs["en_v"] * 1e9, "snr_db": cs["snr_db"],
                "nf_100k_as_built_db": float(Z.nf_db(ab)[i100]), "nf_100k_ideal_db": float(Z.nf_db(idl)[i100]),
                "nf_band_as_built_db": Z.band_nf_db(f_eval, ab, lo, nyq), "nf_band_ideal_db": Z.band_nf_db(f_eval, idl, lo, nyq),
                "nf_band_ideal_5msps_db": Z.band_nf_db(f_ideal5, id5["total_w_hz"], lo, 2.5e6),
                "floor_100k_as_built_dbm_hz": float(Z.dbm_hz(ab)[i100]), "floor_100k_ideal_dbm_hz": float(Z.dbm_hz(idl)[i100]),
                "floor_band_as_built_dbm": Z.band_floor_dbm(f_eval, ab, lo, nyq), "floor_band_ideal_dbm": Z.band_floor_dbm(f_eval, idl, lo, nyq),
                "floor_band_ideal_5msps_dbm": Z.band_floor_dbm(f_ideal5, id5["total_w_hz"], lo, 2.5e6),
                "dbfs_hz_100k_as_built": float(10 * np.log10(ab[i100] * gp100 / Z.FS_SINE_POWER_V2)), "dbfs_hz_100k_ideal": float(10 * np.log10(idl[i100] * gp100 / Z.FS_SINE_POWER_V2)),
                "share_100k_as_built": bd, "share_100k_ideal": bdi, "gain_signal_100k_db": float(r["gain_signal_db"][i100]), "h_signal_100k_db": float(r["h_signal_db"][i100]),
                "front_end_only_nf_db": fe["nf_db"], "floor_curve_dbm_hz": [float(x) for x in Z.dbm_hz(ab)], "floor_curve_ideal_dbm_hz": [float(x) for x in Z.dbm_hz(idl)],
                "dbfs_hz_curve": [float(10 * np.log10(ab[i] * 10 ** (r["gain_signal_db"][i] / 10) / Z.FS_SINE_POWER_V2)) for i in range(len(f_eval))]}
        res["first_image_share"] = {k: float(x) for k, x in smp["typ"]["first_image_share"].items()}
        out["channels"][ch] = res
    return out


def decimator_analysis(D) -> dict[str, Any]:
    """IFA-03: the as-built filter (the firmware's .coe through the core's coefficient quantisation) and its references."""
    d = IN.decimator()["items"]
    v = lambda k: d[k]["value"]  # noqa: E731
    fs_in = float(v("input_sample_rate_mhz")) * 1e6
    m = int(v("decimation_rate"))
    fs_out = fs_in / m
    raw = D.read_coe(ROOT / IN.decimator()["coefficient_file_local"])
    h = D.quantise(raw, int(v("coefficient_fractional_bits")), int(v("coefficient_width_bits")))
    if len(raw) != int(v("taps")):
        raise ValueError(f"the coefficient file has {len(raw)} taps, decimator.yaml says {v('taps')}")
    f_lo, f_hi, f_goal = IN.target("if_min_hz"), IN.target("if_max_hz"), IN.target("if_max_stretch_hz")
    nyq_out = fs_out / 2
    freqs = np.geomspace(1e3, fs_in / 2, 4000)
    out: dict[str, Any] = {"fs_in_hz": fs_in, "m": m, "fs_out_hz": fs_out, "taps": len(h), "sum_quantised": float(h.sum()), "max_quantised": float(np.abs(h).max()),
                           "quantisation_peak_db": float(np.max(np.abs(20 * np.log10(np.abs(D.response(h, freqs, fs_in)) / np.abs(D.response(raw, freqs, fs_in)))))),
                           "f_lo_hz": f_lo, "if_max_hz": f_hi, "if_goal_hz": f_goal, "nyquist_out_hz": nyq_out}
    out["passband"] = D.passband(h, fs_in, f_lo, nyq_out)
    out["passband_gain"] = out["passband"]["peak_db"]
    out["alias_as_built"] = D.alias_rejection_db(h, fs_in, fs_out, nyq_out, f_lo)
    out["alias_at_if_max"] = D.alias_rejection_db(h, fs_in, fs_out, min(f_hi, nyq_out), f_lo)
    # references: the brick wall at the output Nyquist frequency at the as-built 2 MSPS and at the 5 MSPS of REQ-03
    out["ideal"] = {"2msps": D.ideal_reference(fs_out, f_hi, f_goal), "5msps": D.ideal_reference(5e6, f_hi, f_goal)}
    out["required_db_as_built_m"] = D.required_rejection_db(m)
    out["required_db_limit"] = IN.limit("alias_rejection_db")
    out["required_db_goal"] = IN.limit("alias_rejection_db", goal=True)
    out["words"] = D.words(h, int(v("accumulator_width_bits")), int(v("output_width_bits")), int(v("coefficient_fractional_bits")), int(v("data_width_bits")),
                           int(v("data_fractional_bits")), int(v("adc_word_bits")), 10 ** (out["passband_gain"] / 20))
    for fk, fr in (("f_100k", 1e5), ("f_300k", 3e5), ("f_900k", 9e5)):
        ff = np.array([fr])
        g = float(D.folded_gain(h, ff, fs_in, fs_out)[0])
        hh = float(abs(D.response(h, ff, fs_in)[0]) ** 2)
        out[fk] = {"f_hz": fr, "folded_gain_db": 10 * math.log10(g), "signal_gain_db": 10 * math.log10(hh), "penalty_db": 10 * math.log10(g / hh)}
    return out


RAILS_SHARED = {"GND", "/3V3D", "/3V3A", "/mixer/5VF"}          # rails other domains own; the parts on them are counted where a row reads their level


def subject() -> tuple[list[str], list[str]]:
    """The parts and nets of the domain from the netlist: the IF network of both channels, U45, U8, the mixer U29 (its IF source), and every part on a signal or
    private-rail net of U45 and U8 (the converter's references, VCM, straps, clock, 3V0 supply and its bypass), with U8's supply regulator and the parts that drive it."""
    from analysis.if_adc.models import if_network as N
    nl = NL.read()
    chan = {r for spec in N.CHANNELS.values() for refs in spec["parts"].values() for r in refs}
    nets: set[str] = set()
    parts = set(chan) | {"U45", "U8", "U29", "U39", "U30", "U6", "U25"}
    for ref in ("U8", "U45"):
        for net in nl.byref[ref].values():
            if net in RAILS_SHARED or net.startswith("unconnected-"):
                continue
            nets.add(net)
            parts.update(r for r, _ in nl.nets[net])
    for ref in chan:
        nets.update(n for n in nl.byref[ref].values() if n not in RAILS_SHARED)
    stubs = N.probe_stubs(nl)["stubs"]                     # the bridged probe jumpers on the IF nets and their pads
    parts |= {r for s in stubs for r in (s["jumper"], s["pad"])}
    nets |= {s["stub_net"] for s in stubs}
    parts = {r for r in parts if not r.startswith(("SW", "TP"))}
    key = lambda s: (s[0], int("".join(c for c in s if c.isdigit()) or 0))  # noqa: E731
    keep = {r for r in parts if r in chan or r in {"U45", "U8", "U29", "U39", "U30", "U6", "U25"} or r[0] in "CRL" or r in {x for s in stubs for x in (s["jumper"], s["pad"])}}
    # a part that only sits on an adjacent net of a shared device (an FPGA pin, the clock buffer's other nets) is the subject only where a row names it
    nets |= {"GND", "/3V3D"}                  # the converter's ground pins and the OVDD rail, each read by a row of IFA-06
    return sorted(keep, key=key), sorted(nets)


def compute() -> dict[str, Any]:
    a = analyses()
    rows, _ = views.build_rows(a)
    return {"domain": "if_adc", "stage": "breadth", "schematic_hash": NL.schematic_hash(),
            "headline_case": "vented typical case (25 C ambient), 40 MHz ADC clock, as-built decimator (firmware cb7f097); parts beyond their sheet's range read at its edge and flagged",
            "consumed_handovers": ["power", "thermal", "clocks", "rf_chain"], "summary": views.build_summary(rows), "rows": rows}


def render(data: dict[str, Any]) -> str:
    return json.dumps(data, indent=2, default=float) + "\n"


def _show(data: dict[str, Any]) -> None:
    s = data["summary"]
    print(f"=== if_adc breadth survey ({data['headline_case']}; {s['total_rows']} rows, {s['flagged_rows']} flagged) ===")
    for rid, r in data["rows"].items():
        lim = "-" if r["limit"] is None else f"{r['limit_type']} {r['limit']}"
        print(f"  {rid:24s} typ={r['typ']!s:>10.10} worst={r['worst']!s:>10.10} {r['unit']:6s} lim={lim:>12s} {r['status']:22s} {r['finding']:4s} {r['method']}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="if_adc breadth survey.")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--show", action="store_true")
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="what-if netlist override (R29=12k); print the rows, write nothing")
    ap.add_argument("--coverage", action="store_true", help="rewrite coverage.yaml from views")
    args = ap.parse_args(argv)
    if args.set:
        prev = os.environ.get(whatif.ENV)
        try:
            os.environ[whatif.ENV] = whatif.env_for(HERE, whatif.sets_from(args.set), direct=True)[whatif.ENV]
            NL.read.cache_clear()
            _show(compute())
        finally:
            if prev is None:
                os.environ.pop(whatif.ENV, None)
            else:
                os.environ[whatif.ENV] = prev
            NL.read.cache_clear()
        return 0
    if args.show:
        _show(json.loads(SURVEY_JSON.read_text()))
        return 0
    if args.coverage:
        a = analyses()
        _, meta = views.build_rows(a)
        parts, nets = subject()
        (HERE / "coverage.yaml").write_text(views.coverage_yaml(meta, parts, nets, views.EXCLUDED, mode="normal"))
        print("wrote coverage.yaml")
        return 0
    text = render(compute())
    if args.check:
        if not SURVEY_JSON.is_file() or SURVEY_JSON.read_text() != text:
            print("[if_adc/survey] sim/survey.json is missing or differs from the live recomputation; re-run survey.py", file=sys.stderr)
            return 1
        print("[if_adc/survey] check OK")
        return 0
    SURVEY_JSON.parent.mkdir(parents=True, exist_ok=True)
    if not SURVEY_JSON.is_file() or SURVEY_JSON.read_text() != text:
        SURVEY_JSON.write_text(text)
    d = json.loads(text)
    print(f"wrote {SURVEY_JSON.relative_to(ROOT)} ({d['summary']['total_rows']} rows, {d['summary']['flagged_rows']} flagged)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
