"""Coverage rows for `analysis/if_adc/` (`brd-05`: IFA-01 to IFA-09).

Every number comes from a model's own output (`models/*.py`); nothing is typed here except limits that no model owns, each with its sheet
page or requirement in `limit_kind`. `META` is the human-facing text of each row; `coverage_yaml()` writes `coverage.yaml` from it
(`survey.py --coverage`) and a test keeps the committed file equal to it.

A row is flagged (`needs_depth`) when its margin is under 3 dB (dB units) or 10 % of the limit (other units), when it is out of range,
or when no model backs it; a flagged row carries a finding from `spec/findings.yaml`.
"""
from __future__ import annotations

import math
import re
from typing import Any

from analysis.if_adc import inputs as IN


def _r(x, n: int = 9):
    return None if x is None else float(f"{float(x):.{n}g}")


def _judge(unit: str, margin: float, limit: float, role: str, ltype: str):
    """`limit` is the value the margin is a share of: the limit itself, or the width of a band."""
    db = unit.startswith("dB")
    rel = None if db or not limit else 100.0 * margin / abs(limit)
    if role == "reference":
        if ltype == "min":
            return ("Below reference minimum" if margin < 0 else "Above reference minimum"), margin < 0, rel
        return ("Above reference floor" if margin < 0 else "Below reference floor"), margin < 0, rel
    if margin < 0:
        return "Gap", True, rel
    tight = margin < 3.0 if db else (rel is not None and rel < 10.0)
    return ("Marginal" if tight else "Meets"), tight, rel


class Rows:
    """Collects the survey rows and the coverage META of one build."""

    def __init__(self) -> None:
        self.rows: dict[str, dict[str, Any]] = {}
        self.meta: list[dict[str, Any]] = []
        self.claimed: set[str] = set()

    def add(self, rid, ev, what, unit, typ, worst, corner, *, parts=(), nets=(), also=None, limit=None, ltype="max", kind="", role="limit", finding="",
            digits=2, method="calculated", reason="", ood="", info="", note="", uses=(), placeholder=False):
        worst = typ if worst is None else worst
        dup = [x for x in parts if x in self.claimed]            # a part or net is the primary subject of one row; later rows name it under `also`
        parts = [x for x in parts if x not in self.claimed]
        self.claimed.update(parts)
        dupn = [x for x in nets if ("net", x) in self.claimed]
        nets = [x for x in nets if ("net", x) not in self.claimed]
        self.claimed.update(("net", x) for x in nets)
        if dup:
            also = {**(also or {}), "parts": sorted(set((also or {}).get("parts", [])) | set(dup))}
        if dupn:
            also = {**(also or {}), "nets": sorted(set((also or {}).get("nets", [])) | set(dupn))}
        if not parts and not nets and not also:                  # a row names something of the subject: the evaluation's own parts
            also = {"parts": ["U30"] if ev == "IFA-03" else ["U45", "U8"]}
        lim_hi = None
        if ltype == "band":
            limit, lim_hi = limit
        row = {"id": rid, "typ": _r(typ), "worst": _r(worst), "corner": corner, "unit": unit, "limit": _r(limit), "limit_hi": _r(lim_hi), "limit_type": ltype if limit is not None else "",
               "limit_role": role, "limit_kind": kind, "margin": None, "status": info or "Information", "needs_depth": False, "finding": finding, "note": note,
               "out_of_range": ood, "reason": reason, "method": method, "uses_handover": list(uses), "placeholder": placeholder}
        if limit is not None and typ is not None:
            if ltype == "band":
                margin = min(float(worst) - float(limit), float(lim_hi) - float(worst))
            else:
                margin = (float(worst) - float(limit)) if ltype == "min" else (float(limit) - float(worst))
            status, flagged, _ = _judge(unit, margin, float(lim_hi) - float(limit) if ltype == "band" else float(limit), role, ltype)
            row.update(margin=_r(margin), status=status, needs_depth=flagged or bool(ood))
        elif ood:
            row["needs_depth"] = True
        if (row["needs_depth"] or method == "not evaluated") and not finding:
            raise ValueError(f"{rid}: flagged with no finding")
        self.rows[rid] = row
        self.meta.append({"id": rid, "answers": ev, "what": what, "parts": list(parts), "nets": list(nets), "also": also or {}, "unit": unit, "digits": digits,
                          "limit_type": ltype if limit is not None else "", "limit_role": role, "limit_kind": kind, "finding": finding, "method": method,
                          "info": info, "out_of_range": ood, "reason": reason, "has_result": typ is not None})


def build_summary(rows: dict[str, dict[str, Any]]) -> dict[str, Any]:
    return {"total_rows": len(rows), "flagged_rows": sum(1 for r in rows.values() if r["needs_depth"]),
            "by_status": {s: sum(1 for r in rows.values() if r["status"] == s) for s in sorted({r["status"] for r in rows.values()})}}


def build_rows(a: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """The rows of every model present in `a` (a model that is not built yet adds none)."""
    R = Rows()
    if "if_network" in a:
        _if_network(R, a["if_network"])
        _probe_stubs(R, a["if_network"])
    if "decimator" in a:
        _decimator(R, a["decimator"])
    if "noise" in a:
        _noise(R, a["noise"], a.get("range"))
    if "headroom" in a:
        _headroom(R, a["headroom"])
    if "u45_adc" in a:
        _u45_adc(R, a["u45_adc"])
    if "range" in a:
        _range(R, a["range"])
    if "harmonics" in a:
        _harmonics(R, a["harmonics"])
    if "adc_pins" in a:
        _adc_pins(R, a["adc_pins"])
    if "matching" in a:
        global IN_PHASE_REF
        IN_PHASE_REF = IN.limit("rx_phase_match_max_deg")
        _matching(R, a["matching"])
    return R.rows, R.meta


def _if_network(R: Rows, n: dict[str, Any]) -> None:
    """IFA-01: the gain, corners and flatness of each channel's IF network and U45, typical and over the tolerance corners."""
    from analysis.if_adc.models import if_network as N
    lim = IN.limit("if_flatness_db")
    kind = "REQ-02 spec/limits.yaml if_flatness_db (+-1 dB, 2 dB peak to peak); the sheet's 20 kHz to 2 MHz band, the goal band reaches 3 MHz"
    for ch, c in n["channels"].items():
        circ = N.CHANNELS[ch]
        ex = c["extremes"]
        lc = ch.lower()
        parts = sorted({r for refs in circ["parts"].values() for r in refs} | {"U45"})
        nets = list(circ["mixer"]) + list(circ["adc"])
        corner_note = f"{c['n_combinations']} corners: " + "; ".join(f"{j['names'][0]} = {j['corner']}" for j in c["jobs"][1:2])
        sp = c.get("spice_typ")
        base = (f"Nodal model against LTspice (LT6231 subcircuit): LTspice typical {sp['span_2m_db'] / 2:.2f} dB flatness, "
                f"{sp['g_2m']:.2f} dB at 2 MHz; the nodal model's single-pole U45 is {c['typ']['g_2m'] - sp['g_2m']:+.2f} dB from it at 2 MHz. " if sp else
                "LTspice run not cached; the nodal model stands alone. ")
        ood = ("U45 local temperature 114.8 C in the still case against its rating of 85 C (69.2 C vented); op-amp values are 25 C sheet values and the passives drift "
               "under 0.1 dB over that span (C0G 30 ppm/C, resistors 100 ppm/C)")
        what_net = f"{ch}: IF network (pull-ups, 2.2 uH inductors, 2.2 nF, 10 nF coupling) and U45 gain stage, mixer IF pins to the converter pins"
        R.add(f"ifa01_{lc}_flat_2m", "IFA-01", f"{what_net}: flatness (half the spread of the gain, dB) over 20 kHz to 2 MHz", "dB",
              c["typ"]["span_2m_db"] / 2, ex["span_2m_db"]["max"][0] / 2, N.describe(ex["span_2m_db"]["max"][1]), parts=parts, nets=nets, limit=lim, ltype="max", kind=kind,
              finding="N3", ood=ood, method="simulated", digits=2, uses=["thermal"],
              note=base + "Mixer output resistance has no sheet value at the IF (240 ohm differential at 200 MHz only): swept 120 ohm to open. Corner: " + corner_note)
        R.add(f"ifa01_{lc}_flat_3m", "IFA-01", f"{ch}: flatness over 20 kHz to the goal band edge of 3 MHz", "dB", c["typ"]["span_3m_db"] / 2, ex["span_3m_db"]["max"][0] / 2,
              N.describe(ex["span_3m_db"]["max"][1]), limit=lim, ltype="max", kind=kind, finding="N3", method="simulated", digits=2)
        for k, f, nm in (("g_100k", "100 kHz", "100 kHz"), ("g_1m", "1 MHz", "1 MHz"), ("g_2m", "2 MHz", "2 MHz"), ("g_3m", "3 MHz", "3 MHz")):
            R.add(f"ifa01_{lc}_gain_{k[2:]}", "IFA-01", f"{ch}: IF gain at {nm}, converter-pin differential voltage over the voltage into the mixer's 200 ohm sheet load", "dB",
                  c["typ"][k], ex[k]["min"][0], N.describe(ex[k]["min"][1]), method="simulated", info="Information", digits=1,
                  note=f"Highest over the corners {ex[k]['max'][0]:.1f} dB; the worst column is the lowest gain.")
        R.add(f"ifa01_{lc}_corner_lo", "IFA-01", f"{ch}: lower -3 dB corner (AC coupling, 1 kohm with 10 nF)", "kHz", c["typ"]["f_lo_hz"] / 1e3, ex["f_lo_hz"]["max"][0] / 1e3,
              N.describe(ex["f_lo_hz"]["max"][1]), method="simulated", info="Information", digits=1, note="Worst is the highest corner; the band starts at 20 kHz.")
        R.add(f"ifa01_{lc}_corner_hi", "IFA-01", f"{ch}: upper -3 dB corner (alias inductors and capacitors with U45's feedback pole)", "kHz", c["typ"]["f_hi_hz"] / 1e3,
              ex["f_hi_hz"]["min"][0] / 1e3, N.describe(ex["f_hi_hz"]["min"][1]), method="simulated", info="Information", digits=0, note="Worst is the lowest corner; REQ-02 asks 2 MHz.")


def _probe_stubs(R: Rows, n: dict[str, Any]) -> None:
    """IFA-01: the eight bridged solder jumpers from the IF and converter-input nets to probe pads, as shunt capacitance."""
    ps = n["probe_stubs"]
    st = ps["stubs"]
    R.add("ifa01_probe_stubs", "IFA-01", "Probe stubs on the IF nets: eight bridged solder jumpers (JP5 to JP12) tie a 1 mm probe pad to the mixer IF pins and the converter's input nets; shunt capacitance of the largest stub", "pF",
          ps["c_max_pf"], ps["c_max_pf"], f"{len(st)} stubs, pad box plus jumper box {st[0]['area_mm2']:.2f} mm^2 over the {ps['h_mm']:.4f} mm L1-L2 prepreg (er {ps['er']:g}), track to the pad not included",
          parts=[r for s in st for r in (s["jumper"], s["pad"])], nets=[s["stub_net"] for s in st], limit=ps["ref_c_pf"], ltype="max", role="reference",
          kind=ps["ref_what"] + f" ({ps['ref_c_pf']:g} pF)", method="calculated", info="Information", digits=2, uses=[],
          note=("A bridged jumper joins its pad to the net at DC, so the stub is shunt capacitance only, "
                + "; ".join(f"{s['jumper']} / {s['pad']} on {s['net']}" for s in st) + f". All eight together {ps['c_total_pf']:.1f} pF, but they sit on eight different nodes; each is "
                f"{100 * ps['c_max_pf'] / ps['ref_c_pf']:.0f} % of the tolerance of one 100 pF converter-pin capacitor, so the IF response and the noise of IFA-01 and IFA-02 do not change. On the mixer side the stub meets 2.2 nF and the "
                "pull-ups; on the converter side the 49.9 ohm resistor and U45's output. Pad boxes are read from the board file (the 1 mm circle fills 79 % of its box: an upper bound)."))


def _decimator(R: Rows, d: dict[str, Any]) -> None:
    """IFA-03: the as-built decimator against the limits, with the ideal brick wall at 2 and 5 MSPS as the reference."""
    lim_alias, lim_rate, lim_m, lim_flat = IN.limit("alias_rejection_db"), IN.limit("output_rate_hz"), IN.limit("decimation_ratio_max"), IN.limit("if_flatness_db")
    fw = "firmware cb7f097, spec/firmware/decimator.yaml and fir_hpf_400khz_gain16.coe (quantised to 16 bits with 11 fractional bits, direct DFT)"
    ia = d["ideal"]
    ref = (f"Ideal reference: a brick wall at the output Nyquist frequency has no folding and no rounding, so unbounded rejection and a folded-noise gain of 0 dB; it keeps "
           f"{ia['2msps']['nyquist_hz'] / 1e6:g} MHz at 2 MSPS and {ia['5msps']['nyquist_hz'] / 1e6:g} MHz at 5 MSPS. ")
    a = d["alias_as_built"]
    parts = ["U30"]
    R.add("ifa03_alias_rejection", "IFA-03", "As-built decimator: rejection of the image bands (everything from the output Nyquist frequency to 20 MHz folds onto 0 to 1 MHz) against the passband peak",
          "dB", a["rejection_db"], a["rejection_db"], f"image peak {a['image_peak_db']:.1f} dB at {a['image_peak_hz'] / 1e6:.3f} MHz against the passband peak {a['passband_peak_db']:.1f} dB at {a['passband_peak_hz'] / 1e6:.3f} MHz",
          parts=parts, limit=lim_alias, ltype="min", kind="spec/limits.yaml alias_rejection_db (REQ-02, 0.5 dB noise-figure allowance, M = 8)", finding="I1", method="calculated", digits=1,
          note=ref + f"At the as-built decimation of {d['m']} the limit's formula gives {d['required_db_as_built_m']:.1f} dB; the goal case (8 MSPS) {d['required_db_goal']:.1f} dB. {fw}.")
    R.add("ifa03_hp_corner", "IFA-03", "As-built decimator: lower -3 dB corner of the high-pass response against the lowest IF frequency of REQ-02", "kHz", d["passband"]["corner_hz"] / 1e3,
          d["passband"]["corner_hz"] / 1e3, "-3 dB below the passband peak", limit=d["f_lo_hz"] / 1e3, ltype="max", kind="spec/targets.yaml if_min_hz (REQ-02); the firmware's high-pass sets the working cut", finding="I1",
          method="calculated", digits=0, note=fw)
    R.add("ifa03_ripple", "IFA-03", "As-built decimator: passband ripple (half the spread) from 20 kHz to the output Nyquist frequency", "dB", d["passband"]["ripple_db"] / 2, d["passband"]["ripple_db"] / 2,
          "20 kHz to 1 MHz", limit=lim_flat, ltype="max", kind="spec/limits.yaml if_flatness_db (REQ-02, +-1 dB)", finding="I1", method="calculated", digits=1,
          note=f"Gain {d['passband']['gain_lo_edge_db']:.1f} dB at 20 kHz, {d['passband']['peak_db']:.1f} dB at its peak; the filter is a high-pass, not a low-pass.")
    R.add("ifa03_output_rate", "IFA-03", "As-built output sample rate per channel (40 MSPS / 20) against the rate REQ-03 needs", "MSPS", d["fs_out_hz"] / 1e6, d["fs_out_hz"] / 1e6, "decimation rate 20",
          limit=lim_rate / 1e6, ltype="min", kind="spec/limits.yaml output_rate_hz (REQ-03)", finding="I1", method="calculated", digits=1,
          note=ref + f"The goal case needs {IN.limit('output_rate_hz', goal=True) / 1e6:g} MSPS.")
    R.add("ifa03_decimation_ratio", "IFA-03", "As-built decimation ratio against the most the 40 MSPS converter clock may use for 5 MSPS out", "ratio", d["m"], d["m"], "Decimation_Rate 20",
          limit=lim_m, ltype="max", kind="spec/limits.yaml decimation_ratio_max (REQ-03)", finding="I1", method="calculated", digits=0)
    R.add("ifa03_if_band_kept", "IFA-03", "Highest IF frequency the as-built output rate keeps (output Nyquist) against the 2 MHz of REQ-02", "MHz", d["nyquist_out_hz"] / 1e6, d["nyquist_out_hz"] / 1e6,
          "2 MSPS output", limit=d["if_max_hz"] / 1e6, ltype="min", kind="spec/targets.yaml if_max_hz (REQ-02)", finding="I1", method="calculated", digits=2,
          note="Above it the IF signal itself folds onto lower frequencies. " + f"At 5 MSPS the Nyquist frequency is 2.5 MHz, short of the 3 MHz goal; 8 MSPS gives 4 MHz.")
    pen = d["f_100k"]
    R.add("ifa03_noise_penalty_100k", "IFA-03", "As-built decimator: folded white-noise gain over the signal gain at 100 kHz, against the brick wall (0 dB)", "dB", pen["penalty_db"], pen["penalty_db"],
          "white input noise, 20 images", finding="I1", method="calculated", info="Information", digits=1,
          note=f"Noise gain {pen['folded_gain_db']:.1f} dB, signal gain {pen['signal_gain_db']:.1f} dB at 100 kHz; at 300 kHz the penalty is {d['f_300k']['penalty_db']:.1f} dB, at 900 kHz {d['f_900k']['penalty_db']:.1f} dB.")
    w = d["words"]
    R.add("ifa03_output_step", "IFA-03", "As-built decimator: output step (the top 16 of 32 accumulator bits are kept, assumption A-OUTPUT-BITS), in converter codes at unity coefficient gain", "conv. codes", w["step_input_codes"], w["step_input_codes"],
          f"Output_Width 16, accumulator 32, 11 coefficient fraction bits: the output step is 2^16 accumulator LSBs of 2^-11 converter code each = {w['step_input_codes']:g} converter codes at unity coefficient gain, which is {1 / w['output_codes_per_input_code']:.2f} converter LSB at the passband gain of 16", finding="I14", method="calculated", info="Information", digits=0,
          note="The .xci gives the two widths and the rounding mode, not which bits are kept; the FIR Compiler product guide is not on file. Passband gain 16 (24.1 dB): the 32-code step at unity gain is 2 converter LSB of input at gain 16, one output code per two converter codes.")
    R.add("ifa03_rounding_noise", "IFA-03", "As-built decimator: rounding noise referred to the converter input (convergent rounding of the dropped bits)", "LSB rms", w["rounding_rms_input_referred_codes"],
          w["rounding_rms_input_referred_codes"], "step / (passband gain x sqrt 12)", finding="I14", method="calculated", info="Information", digits=2)
    R.add("ifa03_output_headroom", "IFA-03", "As-built decimator: output word headroom for a full-scale converter sine at the passband gain", "dB", w["output_headroom_db"], w["output_headroom_db"],
          "30 dB of the 16-bit word unused", finding="I14", method="calculated", info="Information", digits=1,
          note=f"The accumulator itself has {w['accumulator_headroom_db']:.1f} dB of headroom against the worst-case sum of coefficient magnitudes.")


RF_NF_CAVEAT = ("Caveat on an input owned by rf_chain (not changed here): its receive cascade takes the mixer's single-sideband noise figure in a plain Friis cascade; a real-IF "
                "homodyne mixer also converts the LNA's output noise at the image sideband, so the front-end noise figure read from the hand-over is probably about 3 dB optimistic, and every "
                "figure that rests on it here is too.")


def _noise(R: Rows, z: dict[str, Any], g: dict[str, Any] | None = None) -> None:
    """IFA-02: board noise figure and floor, antenna port to decimated samples, as built and against the ideal brick wall; typical = vented, worst = worst_hot."""
    from analysis.if_adc.models import if_network as N
    lo, nyq = z["f_lo_hz"] / 1e3, z["nyquist_hz"] / 1e6
    nm = {"nf_100k": "noise figure at 100 kHz", "nf_band": f"noise figure over {lo:g} kHz to {nyq:g} MHz (integrated noise over kT0)"}
    ood = ("U45, U8 and U29 local temperatures of 69 C vented, 115 C still and 221 C hot against ratings of 85 C (U45, U8) and the mixer's; thermal noise is read at the local "
           "temperature, the amplifier's noise at its 25 C sheet values")
    no_limit = ("rx_noise_floor_max_dbm (spec/limits.yaml, REQ-11) is open: the user's link budget sets it. The reference limit of the floor rows is the register's formula at the "
                "placeholders of IFA-07 (the target size 1 m^2, the detection SNR 13 dB, the antenna gain 18 dBi; TX power at its low figure), evaluated at the range of the beat frequency of the row, "
                "R(f) = c f / (2 S): 100 kHz is 50 m on the planning chirp. It is not a requirement. " + RF_NF_CAVEAT)
    allowed = None if g is None else min(g["allowed_floor_at_ref_dbm_hz"].values())     # the register's formula at the range of 100 kHz (50 m on the planning chirp), low TX power
    band_hz = z["nyquist_hz"] - z["f_lo_hz"]
    lim_kind = ("spec/limits.yaml rx_noise_floor_max_dbm (REQ-11, status open: the user's link budget; reference value = the register's formula at 50 m, the range of the 100 kHz beat on the "
                "planning chirp, for the IFA-07 placeholders (1 m^2, 13 dB, 18 dBi), not a requirement)")
    lim_d = {"limit": allowed, "ltype": "max", "role": "reference", "kind": lim_kind} if allowed is not None else {}
    lim_b = {}     # no limit on the band rows: the allowed density rises 40 dB per decade with the beat frequency (R^-4 at R = c f / 2S), so one density does not bound a band integral
    for ch, c in z["channels"].items():
        lc = ch.lower()
        cs = c["cases"]
        parts = sorted({r for refs in N.CHANNELS[ch]["parts"].values() for r in refs} | {"U45", "U8", "U29"})
        cornertxt = "vented typical (25 C ambient) / worst_hot: sheet-limit front end, hot corner, U45 voltage noise maximum, converter SNR minimum, " + c["worst_params"]

        def pair(key):
            return cs["vented"][key], cs["worst_hot"][key]

        def others(key, unit="dB"):
            return f"Still {cs['still'][key]:.2f} {unit}, hot {cs['hot'][key]:.2f} {unit}. "
        sh = cs["vented"]["share_100k_as_built"]
        shi = cs["vented"]["share_100k_ideal"]
        top = lambda d: ", ".join(f"{k.replace('_', ' ')} {100 * v:.0f} %" for k, v in sorted(d.items(), key=lambda kv: -kv[1])[:4])  # noqa: E731
        for key, label in (("nf_100k", nm["nf_100k"]), ("nf_band", nm["nf_band"])):
            ab, ab_w = pair(f"{key}_as_built_db")
            id_, id_w = pair(f"{key}_ideal_db")
            first = key == "nf_100k"
            R.add(f"ifa02_{lc}_{key}_as_built", "IFA-02", f"{ch}: board {label}, antenna port to the decimated samples, as-built decimator", "dB", ab, ab_w, cornertxt, parts=parts if first else (),
                  finding="I3", method="calculated", info="Information", digits=1, ood=ood if first else "", uses=["thermal", "rf_chain"], placeholder=True,
                  note=RF_NF_CAVEAT + " " + others(f"{key}_as_built_db") + (f"Share of the noise at 100 kHz (vented): {top(sh)}." if first else ""))
            R.add(f"ifa02_{lc}_{key}_ideal", "IFA-02", f"{ch}: board {label}, antenna port to the samples of an ideal brick-wall decimator at the output Nyquist frequency", "dB", id_, id_w, cornertxt,
                  finding="I3", method="calculated", info="Information", digits=1, uses=["thermal", "rf_chain"], placeholder=True,
                  note=RF_NF_CAVEAT + " " + others(f"{key}_ideal_db") + (f"Share of the noise at 100 kHz (vented): {top(shi)}." if first else "") + f" The front end alone is {cs['vented']['front_end_only_nf_db']:.2f} dB (worst {cs['worst_hot']['front_end_only_nf_db']:.2f} dB).")
            R.add(f"ifa02_{lc}_{key}_firmware_share", "IFA-02", f"{ch}: the firmware's share of the {label} (as built minus ideal)", "dB", ab - id_, ab_w - id_w, cornertxt,
                  finding="I3", method="calculated", info="Information", digits=1, uses=["thermal", "rf_chain"], placeholder=True,
                  note="Folded images of the whole 0 to 20 MHz density through a filter with no low-pass, the high-pass attenuation of the signal itself, and the output rounding.")
        fl_ab, fl_ab_w = pair("floor_100k_as_built_dbm_hz")
        fl_id, fl_id_w = pair("floor_100k_ideal_dbm_hz")
        R.add(f"ifa02_{lc}_floor_100k_as_built", "IFA-02", f"{ch}: noise floor at the antenna port at 100 kHz IF, as-built decimator", "dBm/Hz", fl_ab, fl_ab_w, cornertxt, finding="I3", method="calculated",
              info="Information", digits=1, uses=["thermal", "rf_chain"], placeholder=True, **lim_d, note=f"kT0 is -174.0 dBm/Hz. In dBFS/Hz at the converter input (signal-referred): {cs['vented']['dbfs_hz_100k_as_built']:.1f} as built, {cs['vented']['dbfs_hz_100k_ideal']:.1f} ideal. " + no_limit)
        R.add(f"ifa02_{lc}_floor_100k_ideal", "IFA-02", f"{ch}: noise floor at the antenna port at 100 kHz IF, ideal decimator", "dBm/Hz", fl_id, fl_id_w, cornertxt, finding="I3", method="calculated",
              info="Information", digits=1, uses=["thermal", "rf_chain"], placeholder=True, **lim_d, note=RF_NF_CAVEAT)
        b_ab, b_ab_w = pair("floor_band_as_built_dbm")
        b_id, b_id_w = pair("floor_band_ideal_dbm")
        R.add(f"ifa02_{lc}_floor_band_as_built", "IFA-02", f"{ch}: integrated noise floor at the antenna port over {lo:g} kHz to {nyq:g} MHz, as-built decimator", "dBm", b_ab, b_ab_w, cornertxt,
              finding="I3", method="calculated", info="Information", digits=1, uses=["thermal", "rf_chain"], placeholder=True, **lim_b, note=no_limit + f" The band rows carry no limit: the density the radar equation allows rises 40 dB per decade with the beat frequency, so no single density bounds a band integral; the 100 kHz density rows carry it.")
        R.add(f"ifa02_{lc}_floor_band_ideal", "IFA-02", f"{ch}: integrated noise floor at the antenna port over {lo:g} kHz to {nyq:g} MHz, ideal decimator at 2 MSPS", "dBm", b_id, b_id_w, cornertxt,
              finding="I3", method="calculated", info="Information", digits=1, uses=["thermal", "rf_chain"], placeholder=True, **lim_b, note=RF_NF_CAVEAT)
        n5, n5w = pair("nf_band_ideal_5msps_db")
        R.add(f"ifa02_{lc}_nf_band_ideal_5msps", "IFA-02", f"{ch}: board noise figure over {lo:g} kHz to 2.5 MHz, ideal decimator at 5 MSPS (the rate REQ-03 asks)", "dB", n5, n5w, cornertxt,
              finding="I3", method="calculated", info="Information", digits=1, uses=["thermal", "rf_chain"], placeholder=True,
              note=RF_NF_CAVEAT + f" Integrated floor {cs['vented']['floor_band_ideal_5msps_dbm']:.1f} dBm vented, {cs['worst_hot']['floor_band_ideal_5msps_dbm']:.1f} dBm worst_hot: the wider band costs bandwidth and the IF response falls over it.")
    R.add("ifa02_converter_noise", "IFA-02", "Converter's own noise: the sheet SNR (71.4 dB typical at 5 MHz, -1 dBFS; 69.6 dB minimum at 20 MHz) on the +-1 V range, not below the floor of ideal quantisation plus the 0.25 LSB transition noise", "LSB rms",
          z["adc_noise_lsb_typ"], z["adc_noise_lsb_worst"], "SNR 71.4 dB / 69.6 dB", parts=["U8"], finding="I3", method="datasheet", info="Information", digits=2,
          note=f"Typical 71.4 dB read literally at -1 dBFS gives {z['adc_noise_from_snr_lsb_typ']:.3f} LSB rms, under the {z['adc_noise_floor_lsb']:.3f} LSB the sheet's own p2 figures imply (ideal quantisation {1 / 12 ** 0.5:.3f} LSB and transition noise {z['adc_transition_lsb']} LSB rms in quadrature), so the typical case uses the floor; the minimum 69.6 dB (20 MHz only) gives {z['adc_noise_from_snr_lsb_worst']:.3f} LSB and is used for the worst case.")
    j = z["jitter"]
    R.add("ifa02_jitter_snr", "IFA-02", "SNR a full-scale 1 MHz tone is limited to by the board's clock jitter (clocks hand-over, 2.18e-13 s rms; the converter's 0.2 ps aperture jitter is in its sheet SNR)", "dB",
          j["snr_clock_1mhz_db"], j["snr_clock_2mhz_db"], "1 MHz / 2 MHz tone", finding="I3", method="calculated", info="Information", digits=1, uses=["clocks"], placeholder=True,
          note=f"-20 log10(2 pi f sigma); against the converter's 71.4 dB it costs under 0.001 dB (clocks hand-over: {j['snr_handover_2mhz_with_clock_db']:.1f} dB with the clock at 2 MHz). Not a floor: it scales with the signal.")


def _headroom(R: Rows, h: dict[str, Any]) -> None:
    """IFA-04: the TX leakage over 100 ramps of the as-built chirp (LTspice, LT6231 for U45) against full scale and the pin limit; typical = the rf_chain typical level at the placeholder isolation."""
    from analysis.if_adc.models import headroom as H
    from analysis._shared.parts import ltc2292 as ADC
    typ, cl = h["typ"], h["class"]
    pw, ps, pm, po = h["peak_worst"], h["step_worst"], h["pin_max_worst"], h["overdrive_worst"]
    fs = ADC.VIN_MAX_V
    lin = h["linear"]
    ood = ("the isolation, the leakage delay and the mixer's IF output resistance are placeholders or unpublished (rf_chain hand-over, `placeholder: true`); the as-built chirp is used (100 us ramp, 10 us gap, "
           "PA off in the gap)")
    runs = (f"Typical: {H.describe_run(typ)}. The worst column is the largest over the {len(cl)} runs at the 40 dB isolation (levels typical and high, beats 8 and 80 kHz, phases, R_out, rails, both channels). ")
    settle = (f"Settling: ramp-to-ramp difference of the pin voltage under half a converter LSB ({H.SETTLE_TOL_V * 1e3:.3f} mV) for the last {H.SETTLE_RAMPS} of {H.N_RAMPS} ramps, "
              f"run at least {H.SETTLE_TAUS:g} coupling time constants ({h['tau_s'] * 1e6:.1f} us) past it; typical run settled from ramp {typ['settling']['first_settled_ramp']}. ")
    pks = {"parts": ["U45", "U8"], "nets": list(H.N.CHANNELS["RX1"]["adc"]) + list(H.N.CHANNELS["RX2"]["adc"])}
    R.add("ifa04_headroom_fs", "IFA-04", "Headroom of the last ramp's peak differential voltage at the converter pins to the +-1 V full scale (SENSE on 3V0), TX leakage at the placeholder 40 dB isolation",
          "dB", typ["headroom_db"], pw["headroom_db"], H.describe_run(pw), parts=pks["parts"], nets=pks["nets"], limit=0.0, ltype="min", kind="ltc2292 p3 Analog Input Range +-1 V (SENSE tied to 3V0): headroom of at least 0 dB",
          finding="I7", method="simulated", digits=1, uses=["rf_chain", "clocks"], placeholder=True, ood=ood,
          note=runs + settle + f"U45 clips at its rails (3V3A {typ['supply_v']} V): the peak is the rail, not the signal; the unclipped equivalents are in the next rows.")
    R.add("ifa04_lin_peak", "IFA-04", "Peak the leakage would reach at the converter without U45 clipping (scaled 20 dB per decade from unclipped runs at 60 dB isolation), against full scale", "dBFS",
          lin["typ"]["lin_peak_typ_ref_dbfs"], lin["high"]["lin_peak_40db_dbfs"], f"typical: {lin['typ']['level_dbm']:.1f} dBm at {lin['typ']['beat_hz'] / 1e3:.1f} kHz, phase 0, R_out 240 ohm / worst: high {lin['high']['level_dbm']:.1f} dBm at {lin['high']['beat_hz'] / 1e3:.1f} kHz, least favourable phase, R_out and channel",
          limit=0.0, ltype="max", kind="ltc2292 p3 Analog Input Range +-1 V: 0 dBFS", finding="I9", method="simulated", digits=1, uses=["rf_chain", "clocks"], placeholder=True,
          note=("Reference runs: " + "; ".join(f"{k}: typical reference {lin[k]['ref_typ_name']} {lin[k]['ref_typ_peak_v']:.3f} V, worst reference {lin[k]['ref_name']} {lin[k]['ref_peak_v']:.3f} V (at {lin[k]['ref_level_dbm']:.1f} dBm)" for k in ("typ", "high"))
                + f". Linearity of the references: all {len(h['refs_linear'])} reference runs keep U45's outputs 0.3 V inside the rails ({all(h['refs_linear'].values())}); the 60 dB and 70 dB runs differ by {20 * __import__('math').log10(h['iso_sweep'][60.0]['peak_v'] / h['iso_sweep'][70.0]['peak_v']):.2f} dB for 10 dB of level."))
    R.add("ifa04_step", "IFA-04", "Step at the ramp start: largest excursion of the differential pin voltage in the first microsecond after the PA turns on, against full scale", "V", typ["step_v"], ps["step_v"],
          H.describe_run(ps), limit=fs, ltype="max", kind="ltc2292 p3 Analog Input Range +-1 V", finding="I9", method="simulated", digits=2, uses=["rf_chain", "clocks"], placeholder=True,
          note=runs + (f"Settling of the worst run ({'+'.join(ps['names'])}): " + (f"meets the half-LSB ramp-to-ramp criterion from ramp {ps['settling']['first_settled_ramp']}. " if ps["settling"]["first_settled_ramp"] is not None else
                       f"it never meets the half-LSB ramp-to-ramp criterion within {H.N_RAMPS} ramps, so the step of its last ramp rests on the fallback that the peak is constant to under half an LSB over the last ten ramps ({'holds' if ps['settling']['peak_settled'] else 'does NOT hold'}) and not on a settled waveform. ")) + "The step is the value at 1 us less the value at the end of the gap: it depends on the tone's phase at the ramp start (a quarter-cycle phase gives 25 mV, the half-cycle phases 3.1 V) and on how far U45 has been pushed.")
    R.add("ifa04_iso_full_scale", "IFA-04", "TX-RX isolation at which the unclipped peak of the leakage equals full scale (below it the converter clips), against the 40 dB placeholder", "dB",
          lin["typ"]["iso_full_scale_typ_db"], lin["high"]["iso_full_scale_db"], "typical: typical level, 8 kHz beat, phase 0, R_out 240 ohm / worst: high level, 80 kHz beat, the least favourable phase, R_out and channel of the reference runs",
          limit=li_iso(h), ltype="max", role="reference", kind="rf_chain placeholder isolation (spec/targets.yaml tx_rx_isolation_db, open: the user's antennas)", finding="I9", method="simulated",
          digits=1, uses=["rf_chain", "clocks"], placeholder=True, note="Isolation is the placeholder the user's antennas settle; the row reports what the converter needs, not a limit. I9 is mandatory depth: screened here, not closed.")
    R.add("ifa04_pin_overdrive", "IFA-04", "Overdrive of an ADC analog pin above VDD + 0.3 V on 3V0 (absolute maximum, ltc2292 p2), U45 clipped at its 3V3A rail", "V", typ["overdrive_v"], po["overdrive_v"], H.describe_run(po),
          parts=["U8"], limit=0.0, ltype="max", kind=f"ltc2292 p2 Analog Input Voltage -0.3 V to VDD + 0.3 V; p5 Note 3: clamped by internal diodes, over {ADC.AIN_LATCHUP_MA:g} mA without latchup", finding="I12",
          method="simulated", digits=3, uses=["rf_chain", "power"], placeholder=True,
          note=(f"Typical rails 3V3A {H.RAILS['typ']['v3v3a']} V, 3V0 {H.RAILS['typ']['vdd']} V (limit {typ['pin_limit_v']:.2f} V); worst rails 3V3A {H.RAILS['worst']['v3v3a']} V (power.yaml), 3V0 {H.RAILS['worst']['vdd']} V "
                f"(limit {H.RAILS['worst']['vdd'] + ADC.AIN_ABS_OVER_V:.2f} V), VCM {H.RAILS['worst']['vcm']} V. Clamp current bound (the pin's excess over VDD across R98 to R100, 49.9 ohm, a zero-volt diode knee): {(typ['pin_max_v'] - H.RAILS['typ']['vdd']) / 49.9 * 1e3:.1f} mA typical, "
                f"{(po['pin_max_v'] - H.RAILS[po['spec']['rails']]['vdd']) / 49.9 * 1e3:.1f} mA worst, far under the sheet's 100 mA latch-up figure; no continuous clamp current is rated and no model of the pin is on file. In the isolation sweep (typical level, typical rails) the pins overdrive at "
                f"{h['overdrive_onset_db'][0]:g} dB and below and do not at {h['overdrive_onset_db'][1]:g} dB and above."))
    R.add("ifa04_pin_low", "IFA-04", "Lowest analog-pin voltage in the last ramp against the lower absolute limit of -0.3 V (U45 swings to its negative rail, ground)", "V", typ["pin_min_v"], h["pin_min_worst"]["pin_min_v"],
          H.describe_run(h["pin_min_worst"]), limit=-ADC.AIN_ABS_OVER_V, ltype="min", kind="ltc2292 p2 Analog Input Voltage -0.3 V to VDD + 0.3 V", finding="I12", method="simulated", digits=3,
          uses=["rf_chain"], placeholder=True)
    nv = h["never_settled"]
    lr = h["long_runs"]
    long_txt = ("; ".join(f"{k} repeated over {v['n_ramps']} ramps: {v['diff_min_mv']:.2f} to {v['diff_max_mv']:.2f} mV over its last 100 ramps, " + ("never meets" if v["first_settled"] is None else f"settled from ramp {v['first_settled']} under") +
                          f" the half-LSB criterion, peak spread {v['peak_spread_uv']:.1f} uV over its last ten ramps" for k, v in lr.items()))
    R.add("ifa04_settle_ramps", "IFA-04", "Ramps until the ramp-to-ramp waveform has settled (pin difference under half an LSB for the rest of 100 ramps), from the DC operating point", "ramps",
          typ["settling"]["first_settled_ramp"], H.N_RAMPS if nv else h["settle_ramps_max"],
          (f"worst: at least {H.N_RAMPS} (the length of the run), because {' and '.join(nv)} never meet the half-LSB criterion; the other runs settle by ramp {h['settle_ramps_max']} (linear runs by ramp {h['settle_ramps_linear_max']})" if nv
           else f"linear runs settle by ramp {h['settle_ramps_linear_max']}; clipped runs up to ramp {h['settle_ramps_max']}"),
          finding="I9", method="simulated", info="Information", digits=0, uses=["rf_chain", "clocks"], placeholder=True,
          ood=(f"worst column is a lower bound: {' and '.join(nv)} not settled to half an LSB within {H.N_RAMPS} ramps" if nv else ""),
          note=settle + (f"Not settled: {' and '.join(nv)}, the two hard-clipped 80 kHz runs, keep a ramp-to-ramp difference of 0.2 to 0.5 mV that does not decay; {long_txt}. A longer run does not settle them: the difference sits at a floor above half an LSB "
                         f"while the peak, the quantity read, is constant (its cause, a solver floor or a limit cycle at the rail, is not isolated here); peaks are constant to under half an LSB over the last ten ramps in every run" +
                         (f" except {', '.join(h['peak_unsettled'])}" if h["peak_unsettled"] else "") + ". " if nv else "") +
              "A clipped run that does settle walks the AC-coupling capacitors' charge ramp after ramp (the clipped half-cycles carry a mean); the peak in a clipped run is the rail whatever the settling.")
    R.add("ifa04_mean_pin", "IFA-04", "Mean of the differential pin voltage over the last ramp period: what the AC coupling leaves of the leakage's DC part", "mV", abs(typ["mean_diff_v"]) * 1e3, h["mean_abs_worst_mv"],
          "typical run / the largest over the 40 dB runs", finding="I7", method="simulated", info="Information", digits=1, uses=["rf_chain"], placeholder=True,
          note="Unclipped runs give 0.00 mV (charge balance of the coupling capacitors); only a clipped, asymmetric run leaves a mean. Full scale is 1000 mV.")


def _adc_pins(R: Rows, p: dict[str, Any]) -> None:
    """IFA-06: U8's supply, references, VCM outputs and every strap, from the netlist against the LTC2292 sheet."""
    from analysis._shared.parts import ltc2292 as ADC
    from analysis._shared.parts import lt6232 as OPA
    from analysis.if_adc.models import adc_pins as AP
    a, rails = p["pins"], p["rails"]
    vdd, ovdd = rails["ADC_3V0"], rails["3V3D"]
    ok_vdd = vdd["min_v"] >= ADC.VDD_MIN_V and vdd["max_v"] <= ADC.VDD_MAX_V
    R.add("ifa06_vdd", "IFA-06", "VDD of the converter (pins 7, 10, 18, 63, net 3V0) over the rail's tolerance against the recommended 2.7 to 3.4 V", "V", vdd["typ_v"], vdd["min_v"],
          f"{vdd['min_v']} to {vdd['max_v']} V at the pins (power.yaml)", parts=["U8", "U39"] + a["vdd_cap_refs"], nets=a["vdd_net"],
          limit=(ADC.VDD_MIN_V, ADC.VDD_MAX_V), ltype="band", kind="ltc2292 p5 VDD Supply Voltage recommended 2.7 to 3.4 V", finding="" if ok_vdd else "I13", method="calculated", digits=3, uses=["power"],
          note=f"Recommended range {ADC.VDD_MIN_V} to {ADC.VDD_MAX_V} V (ltc2292 p5): margin {1e3 * (vdd['min_v'] - ADC.VDD_MIN_V):.0f} mV at the low end, {1e3 * (ADC.VDD_MAX_V - vdd['max_v']):.0f} mV at the high end (the hand-over gives {vdd['margin_mv']:.0f} mV). "
               f"Bypass: {a['vdd_100n_caps']} capacitors of 0.1 uF on the net and {len(a['vdd_other_caps_f'])} larger ones (sheet p11: 0.1 uF at the VDD pins).")
    R.add("ifa06_ovdd", "IFA-06", "OVDD of the converter (pins 32, 49, net 3V3D) over U25's tolerance against its 3.6 V maximum (recommended 0.5 to 3.6 V)", "V", ovdd["typ_v"], ovdd["max_v"],
          f"{ovdd['min_v']} to {ovdd['max_v']} V at the pins (power.yaml)", parts=["U25"], nets=a["ovdd_net"], limit=ADC.OVDD_MAX_V, ltype="max", kind="ltc2292 p5 OVDD Output Supply Voltage max 3.6 V",
          finding="I13", method="calculated", digits=3, uses=["power"], note=f"OVDD pins bypassed by {a['ovdd_100n_or_more_caps']} capacitors of 0.1 uF or more on the net (sheet p12: 0.1 uF).")
    sA, sB = a["sense"]["A"], a["sense"]["B"]
    ok_sense = sA["to_vdd"] and sB["to_vdd"] and sA["value_ohm"] == 0 and sB["value_ohm"] == 0
    R.add("ifa06_sense", "IFA-06", "Input range the SENSEA and SENSEB straps select (R93 and R20, 0 ohm to the 3V0 rail of VDD): the sheet gives +-1 V for SENSE at VDD", "V", ADC.VIN_MAX_V, ADC.VIN_MAX_V,
          "SENSEA and SENSEB at VDD", parts=["R93", "R20"], nets=[sA["sense_net"], sB["sense_net"]], info="Information", ood="" if ok_sense else "a SENSE strap is not 0 ohm to VDD", finding="" if ok_sense else "I9", method="calculated", digits=2,
          note="ltc2292 p12 (SENSE pin): VDD selects the internal reference and a +-1 V input range; SENSE at VCM would select +-0.5 V. The straps are 0 ohm to the VDD net, so the +-1 V range of every full-scale row holds.")
    m = a["mode"]
    ok_mode = m["nearest"] == "2/3 VDD" and m["to_vdd"]
    R.add("ifa06_mode", "IFA-06", "MODE pin level over VDD (R91 4.7 k to VDD, R92 10 k to ground): the sheet's 2/3 VDD selects 2's complement with the duty cycle stabiliser on", "ratio", m["ratio"], m["ratio_high"],
          f"R91 and R92 at 1 % in opposite directions: {m['ratio_low']:.4f} to {m['ratio_high']:.4f}", parts=["R91", "R92"], nets=[m["mode_net"]], limit=(2 / 3 + 1.0) / 2, ltype="max", role="reference",
          kind="mid-point between the sheet's 2/3 VDD and VDD states (the sheet gives the four states, p12, and no threshold)", finding="" if ok_mode else "I9", method="calculated", digits=4,
          ood="" if ok_mode else "MODE is not at the sheet's 2/3 VDD", note=f"The ratio is {m['ratio']:.4f} against 2/3 = {2 / 3:.4f}; the lower neighbour (1/3 VDD, offset binary) is {m['ratio_low'] - 0.5:+.3f} from its mid-point. The sheet gives no thresholds, so the mid-points are a reference only.")
    cr = AP.vcm_cross(a)
    R.add("ifa06_vcm_cross", "IFA-06", "U45's + inputs are biased from the other converter channel's VCM output (VCMA feeds U45 C and D, which drive channel B; VCMB feeds U45 A and B, which drive channel A): "
          "the largest difference between the two VCM voltages the sheet allows", "V", 0.0, cr["max_diff_v"], f"{cr['n_crossed']} of 4 amplifiers cross-connected; VCM {ADC.VCM_OUT_MIN_V} to {ADC.VCM_OUT_MAX_V} V on each pin (p4)",
          parts=["U45"], nets=[a["vcm"]["A"]["net"], a["vcm"]["B"]["net"]],
          finding="I11", method="calculated", digits=3, info="Information",
          note="Both pins have the same sheet window (1.475 to 1.525 V, p4), so the voltages are the same to 50 mV; the sheet says not to connect VCMA to VCMB, which the board keeps (two nets, 2.2 uF each). "
               "The cross-connection is a design remark, not a decision: each converter channel's common mode follows the other channel's VCM, so the pin common mode differs from its own VCM by up to the window width.")
    R.add("ifa06_vcm_load", "IFA-06", "Current each VCM output supplies: the two U45 + inputs it biases at the sheet's maximum bias current, against the +-1 mA of the VCM output specification", "uA", OPA.IB_TYP_UA * 2, AP.vcm_load_ua(a),
          "two + inputs at IB max", parts=[c for ch in ("A", "B") for c in a["vcm"][ch]["cap_refs"]], nets=[a["vcm"]["A"]["net"], a["vcm"]["B"]["net"]], limit=1000.0, ltype="max", kind="ltc2292 p4 VCM Output Voltage: -1 mA < IOUT < 1 mA, output resistance 4 ohm", finding="I11", method="calculated", digits=1,
          note="The 4 ohm output resistance gives an extra 0.08 mV at 20 uA; the 2.2 uF bypass is present on both nets (sheet p12).")
    refs_ok = all(r["pairs_shorted"] and r["has_100n"] and r["has_2u2"] and r["has_1u_each"] for r in a["ref"].values())
    R.add("ifa06_refs", "IFA-06", "REFHA/REFLA and REFHB/REFLB networks against the sheet's pin text (pins shorted in pairs; 0.1 uF and 2.2 uF between them; 1 uF from each to ground)", "networks", 2, 2,
          "both channels", parts=["C217", "C218", "C220", "C221", "C19", "C20", "C22", "C23"], nets=[a["ref"]["A"]["high_net"], a["ref"]["A"]["low_net"], a["ref"]["B"]["high_net"], a["ref"]["B"]["low_net"]],
          info="Information", ood="" if refs_ok else "a reference network differs from the sheet", finding="" if refs_ok else "I11", method="calculated", digits=0, note="ltc2292 p11 (REFH, REFL pins). Each channel: " + "; ".join(
              f"{ch}: between {', '.join(f'{c * 1e6:g} uF' for c in r['between_f'])}, to ground {', '.join(f'{c * 1e6:g} uF' for c in r['high_to_gnd_f'] + r['low_to_gnd_f'])}" for ch, r in a["ref"].items()))
    ck = a["clock"]
    ok_clk = ck["same_net_ab"] and ck["mux_to_clock_ohm"] is not None
    R.add("ifa06_clk_mux", "IFA-06", "CLKA, CLKB and MUX tied together (MUX through R21, 33 ohm) as the sheet's one-bus multiplexed mode requires", "ties", 3, 3, "CLKA = CLKB = ADC_CLK; MUX through 33 ohm",
          parts=["R21", "R15"], nets=[ck["clka"], ck["mux"]], info="Information", ood="" if ok_clk else "the CLKA, CLKB and MUX ties differ from the sheet", finding="" if ok_clk else "I11", method="calculated", digits=0,
          note="ltc2292 p12 (MUX pin): to multiplex both channels onto a single output bus, connect MUX, CLKA and CLKB together. The DB bus is then unused (its pins are not connected) and OEB, SHDNB come from the FPGA.")
    cl = p["clk_level"]
    R.add("ifa06_clk_level", "IFA-06", "Clock high level at U8 (U6 CLK2 on 3V3D) against VDD + 0.3 V on the converter's 3V0 (absolute maximum of a digital input)", "V", cl["typ"], cl["max"], f"{cl['min']} to {cl['max']} V (clocks.yaml probe_levels)",
          parts=["U6"], nets=[ck["clka"]], limit=cl["limit_min"], ltype="max", kind="ltc2292 p2 Digital Input Voltage max VDD + 0.3 V at VDD = 2.94 V", finding="N4", method="calculated", digits=3, uses=["clocks", "power"],
          placeholder=True, note="The hand-over's own margin is " + f"{cl['margin_worst_v']:+.3f} V worst, {cl['margin_typ_v']:+.4f} V typical; the quantity is the clocks domain's, read here and not recomputed.")
    oe = p["oe_shdn"]
    lim = ADC.VDD_MIN_V * 0 + vdd["min_v"] + ADC.AIN_ABS_OVER_V
    R.add("ifa06_oe_shdn", "IFA-06", "FPGA level on OEA, OEB, SHDNA, SHDNB (U30 bank VCCO on 3V3D) against VDD + 0.3 V on the converter's 3V0", "V", oe["typ"], oe["max"], f"bank VCCO {oe['max']} V at the maximum, VDD {vdd['min_v']} V at the minimum",
          parts=["U30"], nets=sorted(a["oe_shdn"].values()), limit=lim, ltype="max", kind="ltc2292 p2 Digital Input Voltage max VDD + 0.3 V", finding="IO1", method="calculated", digits=3, uses=["digital_io", "power"],
          note=f"Same figure as the digital_io hand-over: {oe['margin_mv']:+.0f} mV there; here {1e3 * (lim - oe['max']):+.0f} mV. The pins are driven low or high by the FPGA; the SHDN/OE states of the sheet (p12) are set by firmware, not by a strap.")
    nc_ok = all(n.startswith("unconnected-") for n in a["nc_nets"].values())
    gnd_ok = a["gnd_nets"] == ["GND"]
    R.add("ifa06_nc_gnd", "IFA-06", "NC pins 24, 25, 41, 42 left unconnected and every ground pin (17, 31, 50, 64, exposed pad 65) on GND", "checks", 2, 2, "all as the sheet", parts=[], nets=["GND"],
          info="Information", ood="" if nc_ok and gnd_ok else "an NC or ground pin differs from the sheet", finding="" if nc_ok and gnd_ok else "I11", method="calculated", digits=0, note="ltc2292 p12: NC pins are not to be connected; the exposed pad is the analog ground and is to be soldered to ground.")


def _matching(R: Rows, m: dict[str, Any]) -> None:
    """IFA-09: gain and phase match of RX1 and RX2 from component tolerances, and U45's and U8's channel match and crosstalk."""
    from analysis._shared.parts import lt6232 as OPA
    from analysis._shared.parts import ltc2292 as ADC
    from analysis.if_adc.models import matching as MT
    st = m["match"]["states"]
    lab = {"100000": "100 kHz", "1000000": "1 MHz", "2000000": "2 MHz"}
    for fk, fl in lab.items():
        tag = {"100000": "100k", "1000000": "1m", "2000000": "2m"}[fk]
        per = {r: s["freqs"][fk] for r, s in st.items()}
        worst_g_state = max(per, key=lambda r: abs(per[r]["gain_solved_db"]) + abs(per[r]["gbw_gain_db"]))
        worst_p_state = max(per, key=lambda r: abs(per[r]["phase_solved_deg"]) + abs(per[r]["gbw_phase_deg"]))
        g, p = per[worst_g_state], per[worst_p_state]
        gtyp = round(max(abs(s["nominal_db"][list(lab).index(fk)]) for s in st.values()), 6)
        ptyp = round(max(abs(s["nominal_deg"][list(lab).index(fk)]) for s in st.values()), 6)
        rs = lambda r: "open collector" if float(r) > 1e6 else f"{float(r):g} ohm"  # noqa: E731
        R.add(f"ifa09_gain_match_{tag}", "IFA-09", f"Gain difference RX1 - RX2 at {fl} from every part's own tolerance (36 parts, each its own sign) and the amplifier gain-bandwidth of one channel at the sheet minimum", "dB",
              gtyp, abs(g["gain_solved_db"]) + abs(g["gbw_gain_db"]), f"mixer R_out {rs(worst_g_state)}: parts {abs(g['gain_solved_db']):.2f} dB (linear sum {g['gain_linear_db']:.2f}, RSS {g['gain_rss_db']:.2f}) plus gain-bandwidth {abs(g['gbw_gain_db']):.2f} dB",
              parts=["U45", "U29"] if tag == "100k" else [], finding="I11", method="calculated", digits=2, info="Information",
              note="Parts: the extreme of the solved circuit with each part at its tolerance in the direction the sensitivity gives (RX1 against RX2), for the three states of the mixer's unpublished IF output resistance (common to both channels). No requirement on the gain match of the IF is on file; the single-channel flatness (+-1 dB) is the only reference.")
        R.add(f"ifa09_phase_match_{tag}", "IFA-09", f"Phase difference RX1 - RX2 at {fl}, same tolerance search", "deg", ptyp, abs(p["phase_solved_deg"]) + abs(p["gbw_phase_deg"]),
              f"mixer R_out {rs(worst_p_state)}: parts {abs(p['phase_solved_deg']):.2f} deg (linear sum {p['phase_linear_deg']:.2f}, RSS {p['phase_rss_deg']:.2f}) plus gain-bandwidth {abs(p['gbw_phase_deg']):.2f} deg",
              limit=IN_PHASE_REF, ltype="max", role="reference", kind="rx_phase_match_max_deg (REQ-13): 2 degrees at 5.8 GHz for the RF copper; no IF phase match is required, so this is a reference only",
              finding="I11", method="calculated", digits=2, note="The 2 degrees of REQ-13 apply to the RF copper from the SMA to the mixer legs with in-part delays calibrated out; it is shown as a scale, not as a limit of the IF. A host calibration per channel removes a fixed phase difference.")
    a = m["adc_match"]
    R.add("ifa09_u8_gain", "IFA-09", "Converter channel gain match (sheet typical, no maximum)", "dB", a["gain_db"], a["gain_db"], f"+-{a['gain_pct_fs']} %FS typical (ltc2292 p2)", parts=[], finding="I11", method="calculated", digits=3, info="Information",
          note="ltc2292 p2 Gain Matching, external reference: +-0.3 %FS typical, no maximum; the sheet's gain-error maximum (+-2.5 %FS) bounds each channel against the ideal one but not their match.")
    R.add("ifa09_u8_offset", "IFA-09", "Converter channel offset match (sheet typical, no maximum)", "mV", a["offset_mv"], a["offset_mv"], f"+-2 mV typical = {a['offset_lsb']:.1f} LSB (ltc2292 p2)", finding="I11", method="calculated", digits=2, info="Information",
          note="The offset is a DC term; the decimator's high-pass at 535 kHz removes it in the output.")
    R.add("ifa09_u8_xtalk", "IFA-09", "Converter crosstalk between channels at the Nyquist frequency (sheet typical)", "dB", a["crosstalk_db"], a["crosstalk_db"], "typical, fIN = Nyquist (ltc2292 p3)",
          finding="I11", method="calculated", digits=1, info="Information", note="Typical value at 20 MHz; the sheet's crosstalk curve (p6) is flat at about -110 dB to 100 MHz.")
    u = m["u45_match"]
    R.add("ifa09_u45_offset", "IFA-09", "U45 channel-to-channel differential DC offset at the converter pins from the offset-voltage and bias-current match (the AC coupling leaves the DC noise gain at 1)", "mV", u["typ_mv"], u["max_mv"],
          f"typical {OPA.VOS_MATCH_TYP_UV:g} uV and {OPA.IB_MATCH_TYP_UA:g} uA match / maximum {OPA.VOS_MATCH_MAX_UV:g} uV and {OPA.IB_MATCH_MAX_UA:g} uA through {m['r_fb']:g} ohm", parts=[],
          limit=ADC.OFFSET_ERR_MAX_MV, ltype="max", role="reference", kind="ltc2292 p2 Offset Error max +-12 mV (the converter's own offset, the scale of the amplifier's offset)", finding="I11", method="calculated", digits=2,
          note="The sheet's match figures are typical or maximum for a pair in the same package; the larger maximum is 8 times its typical.")
    sep = MT.SEPARATION_DB
    R.add("ifa09_u45_xtalk", "IFA-09", "U45 channel separation (crosstalk between its amplifiers) at 1 MHz, read from the sheet's curve", "dB", sep[1e6], sep[1e5], f"typical at 1 MHz; {sep[1e5]:.0f} dB at 100 kHz, {sep[2e6]:.0f} dB at 2 MHz (adi-lt6232-datasheet p12 G24, AV = 1, VS = +-5 V, 25 C, read from the curve to +-3 dB)",
          parts=[], limit=ADC.CROSSTALK_DB, ltype="max", role="reference", kind="ltc2292 p3 converter crosstalk -110 dB typical (the scale the amplifier's is compared with)", finding="I11", method="calculated", digits=1,
          note="Measured at a gain of 1 and +-5 V supplies, not the board's gain of 10 on 3.3 V: a curve reading, conditions differ, no minimum or maximum is on the sheet. The crosstalk of 85 dB below the aggressor is 56 uV per volt of the neighbouring amplifier's output swing.")


def _range(R: Rows, g: dict[str, Any]) -> None:
    """IFA-07: the thermal-noise range of the planning chirp (spec/targets.yaml) from IFA-02's floor and the radar equation."""
    c, ct, cw = g, g["cases"]["typ"]["channels"], g["cases"]["worst"]["channels"]
    pick = lambda d, k: min(d[ch][k]["range_m"] for ch in d)   # noqa: E731
    snr_nq = lambda d, k: min(d[ch][k]["snr_at_nyq_db"] for ch in d)   # noqa: E731
    ood = ("the target's cross-section and the detection SNR are not in spec/targets.yaml (the register's I10 states 1 m^2 and 13 dB), the antenna gain and the 1500 m range are open placeholders, "
           "and rf_chain's TX power is the typical and the hot-corner low figure; each is the user's link budget")
    base = (f"Planning chirp of spec/targets.yaml: {c['bandwidth_hz'] / 1e6:g} MHz in {c['ramp_s'] * 1e3:g} ms (slope {c['slope_hz_s']:.3g} Hz/s), carrier {c['f_carrier_hz'] / 1e9:g} GHz, antennas {c['gain_dbi']:g} dBi, "
            f"target {c['rcs_m2']:g} m^2, detection SNR {c['snr_db']:g} dB, losses {c['loss_db']:.2f} dB (Hann noise bandwidth {c['window']['enbw_db']:.2f} dB, worst scalloping {c['window']['scallop_db']:.2f} dB, computed from the window), "
            f"TX {c['tx']['typ_dbm']:.1f} dBm typical, {c['tx']['low_dbm']:.1f} dBm low (rf_chain, at the SMA, no cable loss); the floor of IFA-02 at the beat frequency over one {1 / c['ramp_s']:.0f} Hz bin. " + RF_NF_CAVEAT + " ")
    cap = lambda d, k: " (capped by the alias limit)" if all(d[ch][k]["capped_by_alias"] for ch in d) else ""   # noqa: E731
    R.add("ifa07_range_thermal", "IFA-07", "Thermal-noise range of the planning chirp, as-built decimator and floor: the range at which the echo falls to the detection SNR (worse channel)", "m",
          pick(ct, "as_built"), pick(cw, "as_built"), "typical: vented, typical TX power / worst: hot, tolerance corner, local temperatures, low TX power" + cap(ct, "as_built"),
          parts=["U45", "U8"], limit=c["max_range_m"], ltype="min", role="reference", kind="spec/targets.yaml performance.max_range_m 1500 m (open, placeholder)", finding="I10", method="calculated", digits=0,
          uses=["rf_chain", "clocks", "thermal"], placeholder=True, ood=ood, note=base + f"The range is searched out from the lowest IF edge ({c['f_lo_hz'] / 1e3:g} kHz), over the as-built output band up to its Nyquist frequency; beyond it the as-built decimator aliases.")
    R.add("ifa07_range_ideal", "IFA-07", "Same, with the floor of an ideal brick-wall decimator at the as-built 2 MSPS", "m", pick(ct, "ideal"), pick(cw, "ideal"),
          "typical / worst as above" + cap(ct, "ideal"), limit=c["max_range_m"], ltype="min", role="reference", kind="spec/targets.yaml performance.max_range_m 1500 m (open, placeholder)", finding="I10", method="calculated", digits=0,
          uses=["rf_chain", "clocks", "thermal"], placeholder=True, ood=ood, note=base + "The difference from the row above is the firmware's share (finding I3).")
    al = c["alias_range_m"]
    R.add("ifa07_alias_range", "IFA-07", "Alias limit of the range: the beat frequency equal to the as-built output Nyquist frequency (1 MHz at 2 MSPS)", "m", al["as_built_nyquist"], al["as_built_nyquist"],
          f"at 5 MSPS (2.5 MHz) {al['5msps']:.0f} m; at the 2 MHz IF maximum {al['if_max']:.0f} m", limit=c["max_range_m"], ltype="min", role="reference", kind="spec/targets.yaml performance.max_range_m 1500 m (open, placeholder)",
          finding="I10", method="calculated", digits=0, uses=["clocks"], placeholder=True, ood=ood,
          note=f"c f / (2 S) with the planning slope; the placeholder 1500 m beats at {c['beat_at_max_range_hz'] / 1e6:.2f} MHz, over the 2 MHz IF maximum and the 2.5 MHz of 5 MSPS.")
    R.add("ifa07_snr_at_alias", "IFA-07", "Echo SNR at the alias-limit range, as-built floor (worse channel), against the detection SNR", "dB", snr_nq(ct, "as_built"), snr_nq(cw, "as_built"),
          "typical / worst as above", limit=c["snr_db"], ltype="min", role="reference", kind="detection SNR placeholder (the register's I10 states 13 dB; spec/targets.yaml has none)", finding="I10", method="calculated", digits=1,
          uses=["rf_chain", "clocks", "thermal"], placeholder=True, ood=ood, note=base)


def _harmonics(R: Rows, h: dict[str, Any]) -> None:
    """IFA-08: harmonics of the leakage beat in U45 and the converter against the noise in their bin."""
    ct, cw = h["cases"]["typ"], h["cases"]["worst"]
    mx = lambda c, key: max(e[key] for e in c["harmonics"].values())   # noqa: E731
    mn = lambda c, key: min(e[key] for e in c["harmonics"].values())   # noqa: E731
    ood = ("the leakage level, delay and isolation are rf_chain placeholders; the distortion of U45 is read from a curve at +-2.5 V, a gain of 2 and 1 k, not at the board's 3.3 V and gain of 10; the detection SNR is a placeholder")
    base = (f"As-built chirp ({h['slope_hz_s']:.4g} Hz/s, {h['ramp_s'] * 1e6:g} us ramp); beat {ct['f_b_hz'] / 1e3:.2f} kHz typical, {cw['f_b_hz'] / 1e3:.2f} kHz worst; carrier at full scale (0 dBFS), the largest it can be without clipping U45 (IFA-04: it needs "
            f"52 dB isolation typical, 71 dB worst; at the placeholder 40 dB U45 clips and no distortion figure applies). Bin floor: IFA-02's density at the harmonic frequency (ADC-referred, dBFS per hertz) plus the {1 / h['ramp_s'] / 1e3:g} kHz bin and the Hann noise bandwidth {h['enbw_db']:.2f} dB. "
            f"On the planning chirp the beat is {ct['planning_beat_hz']:.0f} Hz typical and {cw['planning_beat_hz'] / 1e3:.1f} kHz worst, under the {h['f_lo_hz'] / 1e3:g} kHz lower IF edge, so its low harmonics are outside the band. ")
    for key, lab, per in (("u45", "U45", "U45 distortion (lt6232 p13, dBc against the carrier, scaled with level)"), ("u8", "the converter", "converter SFDR (ltc2292 p3: 90 dB typical, 74 dB minimum, as dBc)")):
        R.add(f"ifa08_harm_{key}_snr", "IFA-08", f"Largest of the 2nd and 3rd harmonic of the leakage beat made in {lab}, over the noise in its bin, for a carrier at full scale", "dB",
              mx(ct, f"{key}_snr_db"), mx(cw, f"{key}_snr_db"), f"typical: {ct['f_b_hz'] / 1e3:.2f} kHz beat / worst: {cw['f_b_hz'] / 1e3:.1f} kHz beat; harmonics at " + ", ".join(f"{e['f_hz'] / 1e3:.1f} kHz" for e in cw["harmonics"].values()) + " (worst)",
              parts=["U45", "U8"] if key == "u45" else [], limit=h["cases"]["typ"]["detect_snr_db"], ltype="max", role="reference", kind="detection SNR placeholder (the register's I10 states 13 dB)", finding="I9", method="calculated", digits=1,
              uses=["rf_chain", "clocks"], placeholder=True, ood=ood, note=base + "Source of the harmonic level: " + per + ".")
        R.add(f"ifa08_harm_{key}_carrier", "IFA-08", f"Carrier level at which the larger of {lab}'s 2nd and 3rd harmonic reaches the detection SNR over its bin floor (the converter clips above 0 dBFS)", "dBFS",
              mn(ct, f"{key}_carrier_for_detect_dbfs"), mn(cw, f"{key}_carrier_for_detect_dbfs"), "typical / worst as above", limit=0.0, ltype="min", kind="ltc2292 p3 Analog Input Range +-1 V (full scale, 0 dBFS)",
              finding="I9", method="calculated", digits=1, uses=["rf_chain", "clocks"], placeholder=True, ood=ood, note=base)
    e2t, e2w = ct["harmonics"]["2"], cw["harmonics"]["2"]
    R.add("ifa08_false_range", "IFA-08", "Range of the false target the 2nd harmonic of the leakage makes (twice the leakage's range) on the as-built chirp", "m", e2t["range_m"], e2w["range_m"],
          f"typical: leakage at {e2t['leak_range_m']:.2f} m / worst: {e2w['leak_range_m']:.2f} m; 3rd harmonic at {ct['harmonics']['3']['range_m']:.2f} and {cw['harmonics']['3']['range_m']:.2f} m", finding="I9", method="calculated", info="Information",
          digits=2, uses=["rf_chain", "clocks"], placeholder=True, note="k times c f_b / (2 S). A false target near the antennas, not in the far range; the leakage itself is the stronger return there.")


IN_PHASE_REF = None            # set from spec/limits.yaml by `build_rows`


def li_iso(h: dict[str, Any]) -> float:
    return h["inputs"]["isolation_db"]


def _u45_adc(R: Rows, u: dict[str, Any]) -> None:
    """IFA-05: U45's loop into the converter's input, the common mode at the converter, and the settling of the track phase (LTspice, LT6231 for U45)."""
    import math
    from analysis.if_adc.models import u45_adc as U
    from analysis._shared.parts import ltc2292 as ADC
    from analysis._shared.parts import lt6232 as OPA
    L, S, cm = u["loop"], u["settle"], u["cm"]
    parts = ["U45", "U8", "R98", "R99", "R97", "R100", "C163", "C164", "C165", "C166", "C167", "C168"]
    nets = [n for ch in ("RX1", "RX2") for n in U.N.CHANNELS[ch]["adc"]]
    model = ("LTspice with the LT6231 subcircuit of LTC2.lib (U45 is the quad LT6232 of the same die; the model has no gain-bandwidth spread and no supply dependence of the poles, so the rail and "
             "tolerance corners move the phase margin by degrees only). The converter's input is Figure 2 of its sheet (15 ohm and 1 pF per input, 4 pF behind the switch while CLK is low), the switch's "
             "own resistance is on no sheet. ")
    ood_sw = ("the sampling switch's own resistance is on no sheet: Figure 2 (ltc2292 p16) gives 15 ohm in series with each input as a typical with no minimum or maximum; the row sweeps the switch "
              "0 to 100 ohm on top of it (an assumed range)")
    R.add("ifa05_loop_pm", "IFA-05", "Phase margin of U45's feedback loop (each amplifier, differential drive) into R98/R100, the pin capacitors and the converter's input", "deg", L["typ_pm_deg"], L["worst_pm_deg"],
          U.describe_loop(L["worst"]["spec"]),
          parts=parts, nets=nets, limit=U.PM_LIMIT_DEG, ltype="min", role="reference", kind="45 degrees: the usual lowest phase margin of a design review (no sheet or requirement gives one)", finding="I6", method="simulated", digits=1,
          uses=["power"], note=model + f"The converter input's unknown switch resistance moves it by under 0.1 degree (switch 100 ohm: {L['ron100_pm_deg']:.2f} degrees). Over {L['n_corners']} corners (every sign of Rin, Rfb, Cfb, Radc, Cadc against U45's 3V3A at {U.RAILS_3V3A[0]}, {U.RAILS_3V3A[1]} and {U.RAILS_3V3A[2]} V) the least is {L['worst_pm_deg']:.1f} degrees; "
          f"common-mode drive {L['cm_pm_deg']:.1f}, converter in the hold state {L['hold_pm_deg']:.1f}, switch 100 ohm {L['ron100_pm_deg']:.1f}, mixer R_out 120 ohm {L['rout120_pm_deg']:.1f}, open {L['rout_open_pm_deg']:.1f} degrees. "
          "Middlebrook voltage injection in series with the feedback path of each amplifier; the amplifier's output impedance against the 10 kohm feedback network makes the injection error about 0.2 %.")
    R.add("ifa05_loop_gm", "IFA-05", "Gain margin of U45's feedback loop (where its phase reaches -180 degrees)", "dB", min(x["gm_db"] for x in L["typ"]["amps"].values()), L["min_gm_db"], "least over the corners and drives",
          limit=6.0, ltype="min", role="reference", kind="6 dB: the usual lowest gain margin of a design review (no sheet or requirement gives one)", finding="I6", method="simulated", digits=1, uses=["power"])
    R.add("ifa05_loop_fc", "IFA-05", "Unity-gain frequency of U45's loop (differential drive); the signal band ends at 2 MHz", "MHz", L["fc_typ_hz"] / 1e6, L["fc_worst_hz"] / 1e6, "highest over the corners", finding="I6", method="simulated",
          info="Information", digits=1, note=f"The loop gain at 1 kHz is {min(x['dc_db'] for x in L['typ']['amps'].values()):.0f} dB (the sheet's open-loop gain of 90 to 175 V/mV is 99 to 105 dB; the noise gain of the AC-coupled stage is 1 below 16 kHz and 11 above).")
    R.add("ifa05_cm_high", "IFA-05", "Common mode at the converter pins, highest: VCM output at its maximum plus U45's bias current through the 10 kohm feedback resistor and its offset voltage", "V", cm["typ_v"] + cm["typ_shift_v"], cm["worst_hi_v"],
          "VCM 1.525 V, IB 10 uA, VOS 350 uV", parts=["U8"], limit=cm["adc_cm_range_v"][1], ltype="max", kind="ltc2292 p3 Analog Input Common Mode, differential input, max 1.9 V", finding="I6", method="datasheet", digits=3, uses=["power"],
          note=f"VCM output 1.475 to 1.525 V (p4); U45's input bias current (lt6232 p3, 5 uA typical and 10 uA maximum; the sign is not on the sheet, both are bounded) through R39 to R40 gives {cm['typ_shift_v'] * 1e3:.0f} mV typical, "
               f"{OPA.IB_MAX_UA * 1e-6 * cm['r_fb_ohm'] * 1e3:.0f} mV maximum. LTspice's operating point: 1.550 V (VCM plus the model's 5 uA). Dynamic common mode over the track and hold phases of the settling runs: 1.548 to 1.551 V.")
    R.add("ifa05_cm_low", "IFA-05", "Common mode at the converter pins, lowest: VCM output at its minimum minus the same bias-current and offset terms", "V", cm["typ_v"] - cm["typ_shift_v"], cm["worst_lo_v"], "VCM 1.475 V, IB 10 uA, VOS 350 uV",
          limit=cm["adc_cm_range_v"][0], ltype="min", kind="ltc2292 p3 Analog Input Common Mode, differential input, min 1 V", finding="I6", method="datasheet", digits=3, uses=["power"])
    R.add("ifa05_cm_amp_input", "IFA-05", "Common mode at U45's inputs (the converter's VCM output on the non-inverting pins) against U45's input range at 3.3 V", "V", cm["typ_v"], cm["amp_input_v_lo"], "VCM output at its minimum, 1.475 V",
          parts=["U45"], limit=cm["amp_cm_range_v"][0], ltype="min", kind="lt6232 p3 Input Voltage Range, guaranteed by CMRR, VS = 3.3 V, 0 V: 1.15 V to 2.65 V", finding="I6", method="datasheet", digits=3, uses=["power"],
          note=f"At the highest VCM, 1.525 V, the upper end 2.65 V is {cm['amp_cm_range_v'][1] - cm['amp_input_v_hi']:.2f} V away. The range is given at VS = 3.3 V; at U45's lowest rail (3.14 V) it is not on the sheet.")
    R.add("ifa05_offset", "IFA-05", "Differential DC offset at the pins from U45's channel-to-channel bias-current match and offset-voltage match (the AC coupling blocks everything ahead of U45)", "mV", cm["diff_offset_typ_v"] * 1e3,
          cm["diff_offset_max_v"] * 1e3, "IB match 0.9 uA, VOS match 600 uV, 10 kohm feedback", finding="I6", method="datasheet", info="Information", digits=1,
          note=f"The converter's own offset error is up to {cm['adc_offset_max_v'] * 1e3:.0f} mV (ltc2292 p2); {cm['diff_offset_max_v'] * 1e3:.1f} mV is {cm['diff_offset_max_v'] / U.LSB_V:.0f} converter LSBs, under the firmware high-pass.")
    lsb = U.LSB_V * 1e3
    R.add("ifa05_settle_2m", "IFA-05", "Settling residual at the end of the track phase after the largest sample-to-sample step of a full-scale 2 MHz tone, in converter LSBs", "LSB", S["typ_lsb"], S["worst_lsb"],
          U.describe_settle(S["worst"]["spec"]),
          parts=["U8"], limit=U.SETTLE_TOL_LSB, ltype="max", kind="half an LSB of the converter (ltc2292 p3 +-1 V, 12 bits: 0.488 mV per LSB)", finding="I6", method="simulated", digits=2, ood=ood_sw, uses=["power", "clocks"], placeholder=True,
          note=f"The previous sample's charge on the 4 pF sampling capacitors is shared into the pin's 100 pF network and recovers through R98 and U45 with the clock low for {U.TL_TRACK_NS:g} ns: the board's MODE strap turns the duty cycle stabilizer on, which holds a constant 50 % internal duty cycle (half a 40 MHz period, ltc2292 p21; the table's tL is 12.5 ns typical). The 11.8 ns minimum of ltc2292 p5 is for the stabilizer off and does not apply; the 5 ns stabilizer-on minimum is the least low time the clock input may have, not the track time, and the sheet gives no tolerance on the internal 50 %. "
               f"A step of {S['dv_typ']:.3f} V (2 sin(pi 2 MHz / 40 MHz) of the 1 V peak) leaves {abs(S['typ']['residual_v'][-1]) * 1e3:.2f} mV; the residual is {S['kappa_typ'] * 100:.3f} % of the step at every step size ({S['kappa_1v'] * 100:.3f} % at 1 V, "
               f"{S['kappa_fs'] * 100:.3f} % at 2 V): a linear memory term, not distortion, unless the switch resistance moves with the signal (no model). Periodic state reached in every run: {S['all_steady']}.")
    R.add("ifa05_settle_3m", "IFA-05", "Settling residual after the largest sample-to-sample step of a full-scale 3 MHz tone (the stretch goal), in converter LSBs", "LSB", S["dv_3m_lsb"], S["dv_3m_worst_lsb"],
          U.describe_settle(S["worst_3m_spec"]), limit=U.SETTLE_TOL_LSB, ltype="max", kind="half an LSB of the converter (ltc2292 p3 +-1 V, 12 bits)", finding="I6", method="simulated", digits=2, ood=ood_sw, uses=["power", "clocks"], placeholder=True)
    R.add("ifa05_settle_fs", "IFA-05", "Settling residual after a full-scale to full-scale step (2 V differential, the bound of the sweep), in converter LSBs", "LSB", S["fs_typ_lsb"], S["fs_worst_lsb"],
          U.describe_settle(S["fs_worst"]["spec"]), finding="I6", method="simulated", info="Information", digits=1, uses=["clocks"], placeholder=True,
          note="Residual against the switch resistance (0, 15, 30, 60, 100 ohm): " + ", ".join(f"{k:g} ohm {v:.1f} LSB" for k, v in S["ron_sweep"].items()) + ". The unknown switch resistance moves it by "
               f"{100 * (max(S['ron_sweep'].values()) / min(S['ron_sweep'].values()) - 1):.0f} %: the residual is set by the pin network and U45, not by the switch.")
    w = 2 * math.pi * 2e6 / U.IN.adc_clock()["adc_sample_rate_hz"]
    ph_deg = math.degrees(S["kappa_typ"] * math.sin(w))
    gain_db = 20 * math.log10(1 + S["kappa_typ"] * (1 - math.cos(w)))
    R.add("ifa05_memory_phase", "IFA-05", "The residual as a linear memory term on a 2 MHz tone: phase shift of the sampled tone (the same in both channels)", "deg", ph_deg, ph_deg * S["worst_lsb"] / S["typ_lsb"], "kappa (1 - exp(-j w T)) with the typical and worst residual ratio",
          finding="I6", method="calculated", info="Information", digits=2, uses=["clocks"], placeholder=True, note=f"Gain change {gain_db:.4f} dB at 2 MHz. kappa = {S['kappa_typ']:.5f} of the previous sample's step; equal in RX1 and RX2 so it does not enter their match (IFA-09).")


EXCLUDED = {"parts": "Every part of the subject is the primary subject of a row.",
            "nets": [(r"/fpga/(D\d+|OF[AB])", "The converter's digital data and overflow outputs to the FPGA: their levels and timing against the FPGA's inputs are digital_io's (DIO-02, DIO-03); this domain reads the sampled values"),
                     (r"/ADC[12][+-]|Net-\(.*", "Interior nets of the IF network between its parts (pull-ups, inductors, coupling capacitors, U45's feedback and inverting-input nodes, U45's outputs): "
                      "they are inside the nodal and LTspice solutions of IFA-01, IFA-02, IFA-04 and IFA-05, which reach the mixer pins and the converter pins named by the rows")]}


def coverage_yaml(meta: list[dict], parts_all: list[str], nets_all: list[str], excluded: dict, mode: str = "draft") -> str:
    """The text of `coverage.yaml`: the subject, the exclusions and one row per META entry."""
    used_p = {p for m in meta for p in m["parts"]}
    used_n = {n for m in meta for n in m["nets"]}

    def q(s):
        return '"' + str(s).replace("\\", "\\\\").replace('"', "'") + '"'
    L = ["# Netlist-driven coverage of the if_adc domain (brd-05): IFA-01 to IFA-09.",
         "# Generated by `survey.py --coverage` from views.py META; a test keeps the two equal. Numbers come from sim/survey.json.",
         f"survey: {mode}", "kicad: kicad", "subject:", '  title: "The IF path of the 2-RX board, from the mixer U29 IF pins through the network and the amplifier U45 to the converter U8 and its supply and straps"',
         "  parts:", f"    - {{ref: {q('(' + '|'.join(sorted(parts_all)) + ')')}}}", "  nets:"]
    for n in nets_all:
        L.append(f"    - {{net: {q(re.escape(n))}}}")
    ex_p = sorted(set(parts_all) - used_p)
    ex_n = sorted(set(nets_all) - used_n)
    L.append("excluded:")
    if ex_p:
        L += [f"  - parts: [{{ref: {q('(' + '|'.join(ex_p) + ')')}}}]", f"    reason: {q(excluded['parts'])}"]
    rest = list(ex_n)
    for pat, why in excluded["nets"]:
        hit = [n for n in rest if re.fullmatch(pat, n)]
        rest = [n for n in rest if n not in hit]
        if hit:
            L += [f"  - nets: [{{net: {q('(' + '|'.join(re.escape(n) for n in hit) + ')')}}}]", f"    reason: {q(why)}"]
    if rest:
        raise ValueError(f"nets of the subject with no row and no exclusion reason: {rest}")
    L.append("rows:")
    for m in meta:
        i = m["id"]
        L += [f"  - id: {i}", f"    answers: [{m['answers']}]", f"    what: {q(m['what'])}", "    kind: " + ("interface" if m["nets"] else "part"),
              *([f"    parts: [{', '.join(m['parts'])}]"] if m["parts"] else []), *([f"    nets: [{', '.join(q(n) for n in m['nets'])}]"] if m["nets"] else [])]
        if m["also"]:
            L.append("    also: {" + ", ".join(f"{k}: [{', '.join(q(x) if k == 'nets' else x for x in v)}]" for k, v in m["also"].items()) + "}")
        L += [f"    method: {m['method']}", "    evaluation: survey.py"]
        if m["method"] == "not evaluated":
            L += [f"    reason: {q(m['reason'])}"]
        else:
            L += ["    result:", f"      typ: {{data: sim/survey.json#rows.{i}.typ}}", f"      worst: {{data: sim/survey.json#rows.{i}.worst}}", f"      corner: {{data: sim/survey.json#rows.{i}.corner}}"]
        if m["limit_type"]:
            role = f", role: {m['limit_role']}" if m["limit_role"] != "limit" else ""
            if m["limit_type"] == "band":
                L.append(f"    limit: {{lo: {{data: sim/survey.json#rows.{i}.limit}}, hi: {{data: sim/survey.json#rows.{i}.limit_hi}}, type: band{role}, kind: {q(m['limit_kind'])}}}")
            else:
                L.append(f"    limit: {{data: sim/survey.json#rows.{i}.limit, type: {m['limit_type']}{role}, kind: {q(m['limit_kind'])}}}")
        elif m["info"] == "Decision needed":
            L.append(f"    status: {m['info']}")
        L.append(f"    unit: {q(m['unit'])}")
        L.append(f"    digits: {m['digits']}")
        if m["finding"]:
            L.append(f"    finding: {m['finding']}")
        if m["out_of_range"]:
            L.append(f"    out_of_range: {q(m['out_of_range'])}")
    return "\n".join(L) + "\n"
