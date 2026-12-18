"""Coverage rows for `analysis/clocks/` (CLK-01 to CLK-09): the numbers `coverage.yaml` reads from `sim/survey.json`.

Every value is read from a model's own output (`models/*.py`); nothing is typed here except the limits that are not already
a constant of a model, and those carry their sheet page or requirement in `limit_kind`. The as-built 40 MHz PFD (`main`) is
the main case; every PLL row has a `_40` row and a `_20` row beside it, the 20 MHz row being the special case and never the
board as built. `META` is the human-facing text of each row (what it is, which parts it covers, which evaluation it answers);
`coverage.yaml` copies it and a test keeps the two equal.
"""
from __future__ import annotations

import math
from typing import Any

from analysis.clocks.models import chirp, loop, phase_noise, pll_spurs, reference, registers, tree  # noqa: F401

LABEL = {"40": "40 MHz PFD as built", "20": "20 MHz PFD, special case (not the board as built)"}
CASE = {"40": "main", "20": "special"}
LOOP_PARTS = ["C14", "C10", "R4", "R2", "R5", "R6", "R7", "R1", "U7"]
_A = ", every corner = "


def _row(rows: list[dict], case: str, key: str) -> dict:
    return next(x for x in rows if x["case"] == case and x["id"] == key)


def _typ_corner(cc: dict) -> dict:
    """The same typical corner as `chirp._typ`: VCO at 25 C on the sensitivity curve, nominal gain, ideal compliance, SW1 open."""
    return next(x for x in cc["corners"] if x["corner"]["t_c"] == 25.0 and x["corner"]["kv"] == "sens" and x["corner"]["gain"] == "nominal"
                and x["corner"]["compliance"] == "ideal" and not x["corner"]["sw1_delay"])


def _r(x: float | None, n: int = 9) -> float | None:
    if x is None:
        return None
    return float(f"{float(x):.{n}g}") if math.isfinite(float(x)) else None


def _judge(unit: str, margin: float, limit: float, role: str, ltype: str) -> tuple[str, bool, float | None]:
    """Status, flagged and relative margin as `tools/coverage.py` judges them (3 dB for a dB unit, else 10 % of the limit)."""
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


def build_rows(a: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """`(rows by id, META)` from the analyses `a` (keys registers, loop, chirp, phase_noise, pll_spurs, tree, reference)."""
    rg, lp, ch, pn, sp, tr, rf = (a[k] for k in ("registers", "loop", "chirp", "phase_noise", "pll_spurs", "tree", "reference"))
    rows: dict[str, dict[str, Any]] = {}
    meta: list[dict[str, Any]] = []

    def add(rid: str, ev: str, what: str, unit: str, typ, worst, corner: str, *, limit=None, ltype: str = "max", kind: str = "",
            role: str = "limit", finding: str = "", parts: list[str] | None = None, also: list[str] | None = None,
            digits: int = 2, note: str = "", info: str = "") -> None:
        """One row. `info` = 'Decision needed' for a row with no limit that waits on a decision (written to the survey, not computed)."""
        worst = typ if worst is None else worst
        row: dict[str, Any] = {"id": rid, "typ": _r(typ), "worst": _r(worst), "corner": corner, "unit": unit, "limit": _r(limit),
                               "limit_type": ltype if limit is not None else "", "limit_role": role, "limit_kind": kind,
                               "margin": None, "margin_rel_pct": None, "status": info or "Information", "needs_depth": False, "finding": "", "note": note}
        if limit is not None:
            margin = (float(worst) - float(limit)) if ltype == "min" else (float(limit) - float(worst))
            status, flagged, rel = _judge(unit, margin, float(limit), role, ltype)
            row.update(margin=_r(margin), margin_rel_pct=None if rel is None else _r(rel, 4), status=status, needs_depth=flagged,
                       finding=finding if flagged else "")
            if flagged and not finding:
                raise ValueError(f"{rid}: flagged ({status}) with no finding")
        rows[rid] = row
        meta.append({"id": rid, "answers": ev, "what": what, "parts": parts or [], "also": also or [], "unit": unit, "digits": digits,
                     "limit_type": ltype if limit is not None else "", "limit_role": role, "limit_kind": kind, "finding": finding, "info": info})

    first: dict[str, bool] = {}

    def own(key: str, parts: list[str]) -> tuple[list[str], list[str]]:
        """A part belongs to one row only: the first row of a group takes the parts, the others list them as `also`."""
        if first.get(key):
            return [], parts
        first[key] = True
        return parts, []

    # ------------------------------------------------------------------------------------------------ CLK-01: loop stability
    for s in ("40", "20"):
        for span, tag, desc in (("band", "band", "the required 5.60 to 5.90 GHz band"), ("asbuilt", "span", "the as-built 5.20 to 6.00 GHz sweep")):
            case = f"{span}@{CASE[s]}"
            pm, gm, fc = _row(lp["rows"], case, "pm"), _row(lp["rows"], case, "gm"), _row(lp["rows"], case, "fc")
            p, al = own("loop", LOOP_PARTS)
            add(f"clk01_gm_{tag}_{s}", "CLK-01", f"Loop gain margin, SW1 open, over {desc}; {LABEL[s]}", "dB", gm["typ"], gm["worst"], gm["corner"],
                limit=0.0, ltype="min", kind="stability: gain margin above 0 dB (Nyquist); neither the ADF4158 sheet nor a requirement sets more",
                finding="R2", parts=p, also=al if not p else [], digits=1,
                note=f"loop.py {case} gm: typical = nominal parts at 25 C, worst = the least over every tolerance and VCO corner")
            add(f"clk01_pm_{tag}_{s}", "CLK-01", f"Loop phase margin, SW1 open, over {desc}; {LABEL[s]}", "deg", pm["typ"], pm["worst"], pm["corner"],
                limit=45.0, ltype="min", role="reference", kind="45 deg is a design convention: neither the ADF4158 sheet nor a requirement sets a phase margin",
                finding="R2", also=LOOP_PARTS[:3], digits=1, note=f"loop.py {case} pm; the 45 deg reference is not a limit")
    for s in ("40", "20"):
        fc = _row(lp["rows"], f"band@{CASE[s]}", "fc")
        add(f"clk01_fc_band_{s}", "CLK-01", f"Loop crossover over the required band; {LABEL[s]}", "kHz", fc["typ"], fc["worst"], fc["corner"], also=LOOP_PARTS[:3], digits=0,
            note="loop.py band fc: no sheet or requirement limits the crossover (information)")

    # ------------------------------------------------------------------------------------------------ CLK-02: programming
    for s in ("40", "20"):
        case = f"asbuilt@{CASE[s]}"
        pf, ic = _row(rg["rows"], case, "pfd"), _row(rg["rows"], case, "icp")
        p, al = own("u1", ["U1"])
        add(f"clk02_pfd_{s}", "CLK-02", f"PFD frequency the firmware's words give (R counter {'1' if s == '40' else '2'}); {LABEL[s]}", "MHz", pf["value"], pf["value"],
            "the words as the code computes them (no board read back)", limit=registers.PFD_MAX_MHZ, kind="ADF4158 Table 1, Phase Detector Frequency max 32 MHz (adi-adf4158-datasheet p.4; p.25 'cannot be operated above 32 MHz')",
            finding="N2", parts=p, also=al, digits=1, note=f"registers.py {case} pfd")
        add(f"clk02_icp_{s}", "CLK-02", f"Charge-pump current of code 14 with RSET R1 5.49 k; {LABEL[s]}", "mA", ic["value"], ic["value"],
            "the words as the code computes them (no board read back)", limit=registers.ICP_HIGH_MA, kind="ADF4158 ICP high value 5 mA at RSET 5.1 k (adi-adf4158-datasheet p.4)",
            finding="CK4", also=["R1"], digits=2, note=f"registers.py {case} icp; code 14 against cycle slip reduction's 'minimum' (csr_icp) is CK4")

    # ------------------------------------------------------------------------------------------------ CLK-03: tuning, chirp
    for s in ("40", "20"):
        key = f"asbuilt@{CASE[s]}"
        cc, tun = ch["cases"][key], ch["tuning"][key]
        inp = cc["inputs"]
        vb, vt, vcp = _row(ch["rows"], key, "vco_band"), _row(ch["rows"], key, "vtune"), _row(ch["rows"], key, "vcp")
        ld, rs, rp = _row(ch["rows"], key, "lock_detect"), _row(ch["rows"], key, "ramp_settle"), _row(ch["rows"], key, "repetition")
        p, al = own("u10", ["U10"])
        add(f"clk03_vco_band_{s}", "CLK-03", f"Start of the as-built sweep against the HMC431LP4 band; {LABEL[s]}", "GHz", vb["typ"], vb["worst"], vb["corner"],
            limit=chirp.HMC_F_MIN_GHZ, ltype="min", kind="HMC431LP4 Frequency Range 5.5 to 6.1 GHz (hittite-hmc431lp4-datasheet p.1)", finding="N1",
            parts=p, also=al, digits=3, note=f"chirp.py {key} vco_band: 5.20 GHz start, 300 MHz under the band (typical curve only reaches it)")
        add(f"clk03_vcp_{s}", "CLK-03", f"Charge-pump voltage over the as-built sweep, -40 to 85 C; {LABEL[s]}", "V", vcp["typ"], vcp["worst"], vcp["corner"],
            limit=tun["cp_range"][0], ltype="min", kind="ADF4158 charge pump specified from 0.5 V (adi-adf4158-datasheet p.4)", finding="N1", also=["R7"], digits=3,
            note=f"chirp.py {key} vcp: VCP = VTUNE / 2 through U7's gain of 2")
        add(f"clk03_vtune_{s}", "CLK-03", f"U7 output (VTUNE) over the as-built sweep, -40 to 85 C; {LABEL[s]}", "V", vt["typ"], vt["worst"], vt["corner"],
            limit=tun["u7_out"][0], ltype="min", kind="TLV172 output swing from the rail at its lowest 10V rail, 0.095 V, a typical value not a guarantee (ti-tlv172-datasheet p.9)", finding="N1", also=["U7"], digits=3,
            note=f"chirp.py {key} vtune: the lowest tuning voltage, at 5.20 GHz and -40 C; the 0.095 V limit is the TLV172 typical output swing (p9), not a guaranteed minimum")
        t = _typ_corner(cc)
        errs = [abs(x["m"]["fb_err_end_hz"]) for x in cc["corners"]]
        wi = max(range(len(errs)), key=lambda i: errs[i])
        add(f"clk03_flyback_{s}", "CLK-03", f"Frequency error left at the next ramp start after the flyback; {LABEL[s]}", "kHz", abs(t["m"]["fb_err_end_hz"]) / 1e3, errs[wi] / 1e3,
            cc["corners"][wi]["corner"]["label"], limit=inp["step_hz"] / 1e3, kind="settled to one ramp step within the 10 us ramp delay (ADF4158 p.29 'delay between ramps'; one ramp step, 200 kHz at 40 MHz and 400 kHz at 20 MHz, model tolerance A-TOL)",
            finding="CK2", also=["U1"], digits=0, note=f"chirp.py {key}: |error| at the end of the delay, typical corner and the worst of {len(errs)} corners")
        add(f"clk03_lock_{s}", "CLK-03", f"Digital lock detect after the flyback (information); {LABEL[s]}", "us", ld["typ"], ld["worst"], ld["corner"],
            finding="CK2", also=["U1"], digits=2,
            note=f"chirp.py {key} lock_detect: the on-chip detector looks at phase only (24 PFD cycles under 15 ns), and the PFD's one-cycle wrap (A-PFDW) lets a slipping loop "
                 "pass it, so it can assert while the frequency is still off; no limit is judged here, the flyback row (clk03_flyback) carries CK2")
        lnr = _row(ch["rows"], key, "linearity")
        add(f"clk03_linearity_{s}", "CLK-03", f"Chirp linearity, peak deviation from a straight line over the whole ramp (information); {LABEL[s]}", "kHz", lnr["typ"], lnr["worst"], lnr["corner"],
            finding="N1", also=["U1"], digits=1,
            note=f"chirp.py {key} linearity: no sheet or requirement sets a linearity limit (the chirp is the user's); the deviation is set by the start of the ramp, while the loop settles from the flyback")
        add(f"clk03_repetition_{s}", "CLK-03", f"Repetition rate of the as-built chirp against the requirement; {LABEL[s]}", "Hz", rp["typ"], rp["worst"], rp["corner"],
            limit=ch["prf_min_hz"], ltype="min", kind="REQ-08 minimum repetition rate (spec/limits.yaml prf_min_any_beam_hz)", also=["U1"], digits=1, note=f"chirp.py {key} repetition")
        add(f"clk03_ramp_settle_{s}", "CLK-03", f"Settling after the ramp start (information); {LABEL[s]}", "us", rs["typ"], rs["worst"], rs["corner"], also=["U1"], digits=2,
            note=f"chirp.py {key} ramp_settle: no sheet or requirement sets the usable part of the ramp")

    # ------------------------------------------------------------------------------------------------ CLK-04: phase noise
    for s in ("40", "20"):
        case = f"band@{CASE[s]}"
        fl, p1, ji = _row(pn["rows"], "band5.75@" + CASE[s], "adf_floor_vs_pfd_limit"), _row(pn["rows"], "band5.75@" + CASE[s], "pn_100000"), _row(pn["rows"], "band5.75@" + CASE[s], "jitter_int")
        add(f"clk04_floor_{s}", "CLK-04", f"PFD rate at which the ADF4158 noise floor is used, against the PFD the floor is quoted to; {LABEL[s]}", "MHz", fl["typ"], fl["worst"], fl["corner"],
            limit=registers.PFD_MAX_MHZ, kind="ADF4158 normalised floor -216 dBc/Hz is quoted up to the 32 MHz PFD (adi-adf4158-datasheet p.5)", finding="N2", also=["U1"], digits=1,
            note=f"phase_noise.py {case}: at 40 MHz the floor is extrapolated past its sheet range")
        add(f"clk04_pn100k_{s}", "CLK-04", f"Phase noise at 100 kHz offset, 5.75 GHz carrier (information); {LABEL[s]}", "dBc/Hz", p1["typ"], p1["worst"], p1["corner"], also=["U10"], digits=1,
            note="phase_noise.py: no requirement or sheet limit; the receive floor it sets is brd-06's")
        add(f"clk04_jitter_{s}", "CLK-04", f"Integrated phase jitter, 5.75 GHz carrier (information); {LABEL[s]}", "deg rms", ji["typ"], ji["worst"], ji["corner"], also=["U10"], digits=2,
            note="phase_noise.py jitter_int over the stated band; no requirement")

    # ------------------------------------------------------------------------------------------------ CLK-05: clock tree
    lv = tr["levels"]
    p, al = own("tree_fpga", ["R13", "U30"])
    add("clk05_fpga_abs", "CLK-05", "CLK0 at the FPGA's N11 pin against its absolute maximum, through R13", "V", lv["fpga"]["high_typ"], lv["fpga"]["high_max"], _row(tr["rows"], "tree@fpga", "level_abs")["corner"],
        limit=lv["fpga"]["limit_min"], kind="XC7A100T VIN max VCCO + 0.55 V (amd-ds181-artix7-datasheet p.1)", parts=p, also=al, digits=3, note="tree.py tree@fpga level_abs")
    add("clk05_adc_abs", "CLK-05", "CLK2 at the LTC2292's clock pins against VDD + 0.3 V, through R15 with R21 to MUX", "V", lv["adc"]["high_typ"], lv["adc"]["high_max"], _row(tr["rows"], "tree@adc", "level_abs")["corner"],
        limit=lv["adc"]["limit_min"], kind="LTC2292 digital input absolute maximum VDD + 0.3 V (adi-ltc2293-2292-2291-datasheet p.2)", finding="N4", parts=["R15", "R21", "U8"], digits=3,
        note="tree.py tree@adc level_abs: 3V0 is 2.94 V at its minimum, so the limit is 3.24 V")
    add("clk05_refin_abs", "CLK-05", "CLK1 at the ADF4158's REFIN against VDD + 0.3 V, through R16", "V", lv["refin"]["high_typ"], lv["refin"]["high_max"], _row(tr["rows"], "tree@refin", "level_abs")["corner"],
        limit=lv["refin"]["limit_min"], kind="ADF4158 REFIN absolute maximum VDD + 0.3 V (adi-adf4158-datasheet p.7)", finding="N4", parts=["R16"], digits=3,
        note="tree.py tree@refin level_abs: 74 mV left at the worst corner")
    for k_, nm_, rs_parts in (("fpga", "FPGA N11", ["R13"]), ("adc", "LTC2292 clock pins", ["R15"]), ("refin", "ADF4158 REFIN", ["R16"])):
        e_ = tr["edges"][k_]
        half_ns = 0.5 / tree.F_CLK_HZ * 1e9
        add(f"clk05_edge_{k_}", "CLK-05", f"CLK edge at the {nm_}: 10 to 90 % rise time through {rs_parts[0]}", "ns", e_["tr_typ_ns"], e_["tr_max_ns"], "U6 slowest edge (max rise time), lumped RC",
            limit=half_ns, role="reference", kind="a clock edge has to reach 90 % within the 12.5 ns half period of 40 MHz; derived, no sheet limit on the edge (A-LINE)",
            also=rs_parts, digits=2, note=f"tree.py tree@{k_} edge: (U6 driver + series R) x pin C x 2.2, lumped, no trace")
    ra = _row(tr["rows"], "tree@adc", "level_vih")
    add("clk05_adc_vih", "CLK-05", "CLK2 high level at the LTC2292 against its input threshold", "V", ra["typ"], ra["worst"], ra["corner"], limit=lv["adc"]["vih"], ltype="min",
        kind="LTC2292 logic input VIH 2 V min at VDD = 3 V (adi-ltc2293-2292-2291-datasheet p.4)", also=["R15"], digits=3, note="tree.py tree@adc level_vih")
    rs_ = _row(tr["rows"], "tree@refin", "level_swing")
    add("clk05_refin_swing", "CLK-05", "CLK1 swing at REFIN against the ADF4158's input sensitivity", "Vpp", rs_["typ"], rs_["worst"], rs_["corner"], limit=tree.REFIN_SENS_VPP, ltype="min",
        kind="ADF4158 REFIN input sensitivity 0.4 Vpp min (adi-adf4158-datasheet p.4)", also=["R16"], digits=2, note="tree.py tree@refin level_swing")
    sm_ = _row(tr["rows"], "tree@refin", "level_swing_max")
    add("clk05_refin_swing_max", "CLK-05", "CLK1 swing at REFIN against the top of the ADF4158's input sensitivity range (AVDD), through R16", "Vpp", sm_["typ"], sm_["worst"], sm_["corner"],
        limit=lv["refin"]["rail"]["min"], kind="ADF4158 REFIN input sensitivity 0.4 Vpp min to AVDD max, AVDD at its rated minimum (adi-adf4158-datasheet p.4; power.yaml rail_voltage_at_pin)",
        finding="N4", also=["R16"], digits=3, note="tree.py tree@refin level_swing_max: the 0.4 Vpp minimum is judged by clk05_refin_swing, the upper end here")
    fa = _row(tr["rows"], "tree@y2_u6", "fin_amp")
    add("clk05_y2_fin", "CLK-05", "Y2's output amplitude against U6's FIN minimum", "Vpp", fa["typ"], fa["worst"], fa["corner"], limit=tree.U6_FIN_MIN_VPP, ltype="min",
        kind="PL133-37 FIN amplitude 0.1 Vpp min below 50 MHz at 3.3 V (microchip-pl133-37-datasheet p.3)", parts=["U6"], digits=2, note="tree.py tree@y2_u6 fin_amp")
    cc_ = _row(tr["rows"], "tree@y2_u6", "c308_dc_cut")
    add("clk05_c308", "CLK-05", "C308 DC-cut capacitor against the TCXO sheet's minimum Cc", "nF", cc_["typ"], cc_["worst"], cc_["corner"], limit=tree.Y2_CC_MIN_F * 1e9, ltype="min",
        kind="TG2520SMN output load Cc 0.01 uF min (epson-tg2520smn-datasheet p.1)", finding="CK3", parts=["C308"], digits=2, note="tree.py tree@y2_u6 c308_dc_cut")

    # ------------------------------------------------------------------------------------------------ CLK-06: jitter against the ADC SNR
    j = tr["jitter"]
    for f_mhz in (2, 3):
        r_ = _row(tr["rows"], "jitter@adc", f"snr_{f_mhz}mhz")
        add(f"clk06_snr_{f_mhz}mhz", "CLK-06", f"Clock-jitter-limited SNR at {f_mhz} MHz input against the ADC's own SNR", "dB", r_["typ"], r_["worst"], r_["corner"],
            limit=tree.ADC_SNR_5MHZ_DB, ltype="min", kind="the ADC's own SNR 71.4 dB typ at 5 MHz (adi-ltc2293-2292-2291-datasheet p.3); the clock must not be the limit",
            also=["R15"], digits=1, note="tree.py jitter@adc: Y2 and U6 jitter summed with the ADC's 0.2 ps")
    jr = _row(tr["rows"], "jitter@adc", "clock_jitter")
    add("clk06_jitter", "CLK-06", "Y2 and U6 clock jitter at the ADC (information)", "fs rms", jr["typ"], jr["worst"], jr["corner"], also=["R15"], digits=0,
        note="tree.py jitter@adc clock_jitter; the sheet gives the 80 fs U6 figure at 100 MHz and Y2 only as a 26 MHz phase-noise table (assumed)")

    # ------------------------------------------------------------------------------------------------ CLK-07: spur positions
    for s in ("40", "20"):
        key = f"asbuilt@{CASE[s]}"
        pf, ib, rp_ = _row(sp["rows"], key, "pfd_spur"), _row(sp["rows"], key, "ib_share"), _row(sp["rows"], key, "ripple")
        add(f"clk07_pfd_spur_{s}", "CLK-07", f"PFD spur offset from the carrier over the as-built sweep; {LABEL[s]}", "MHz", pf["typ"], pf["worst"], pf["corner"], info="Decision needed",
            also=["U1"], digits=1, note="pll_spurs.py pfd_spur: position only; no sheet level, and the spur criterion is the user's (spec/limits.yaml spur_limit_dbm is open)")
        add(f"clk07_ib_share_{s}", "CLK-07", f"Share of the ramp inside an integer-boundary spur's loop bandwidth; {LABEL[s]}", "%", ib["typ"], ib["worst"], ib["corner"], info="Decision needed",
            also=["U1"], digits=1, note="pll_spurs.py ib_share: typical = inside the loop bandwidth, worst = inside five times it")
        add(f"clk07_ripple_{s}", "CLK-07", f"Sideband per microamp of charge-pump ripple at the PFD rate; {LABEL[s]}", "dBc/uA", rp_["typ"], rp_["worst"], rp_["corner"], info="Decision needed",
            also=["U1"], digits=1, note="pll_spurs.py ripple: the ripple current is not in the sheet (A-LEVEL)")

    # ------------------------------------------------------------------------------------------------ CLK-08: TCXO
    r1500 = _row(rf["rows"], "ref@y2", "range_scale_1500")
    add("clk08_range_scale", "CLK-08", "Y2's 10-year frequency error as a range-scale error at 1500 m", "mm", r1500["typ"], r1500["worst"], r1500["corner"],
        limit=rf["y2"]["resolution_m"] * 1e3, kind="one range resolution cell c / 2B at REQ-01's bandwidth (spec/targets.yaml)", parts=["Y2"], digits=2,
        note="reference.py ref@y2 range_scale_1500: the range reads x ppm short when Y2 is x ppm fast")
    fs = _row(rf["rows"], "ref@y2", "y2_vs_adc_fs")
    add("clk08_y2_vs_adc_fs", "CLK-08", "Y2's highest frequency after ten years against the ADC's 40 MHz maximum sample rate", "MHz", fs["typ"], fs["worst"], fs["corner"],
        limit=reference.ADC_FS_MAX_HZ / 1e6, kind="LTC2292 fs max 40 MHz (adi-ltc2293-2292-2291-datasheet p.5), no stated margin", finding="CK3", also=["Y2"], digits=6,
        note="reference.py ref@y2 y2_vs_adc_fs: +5.7 ppm is 228 Hz above the sheet's maximum")

    # ------------------------------------------------------------------------------------------------ CLK-09: USB crystal
    tol, lc, tr_ = _row(rf["rows"], "ref@y1", "tolerance"), _row(rf["rows"], "ref@y1", "load_cap"), _row(rf["rows"], "ref@y1", "temp_range")
    add("clk09_tolerance", "CLK-09", "Y1's frequency tolerance (20 + 30 + 5 ppm) against the FT2232H's input limit", "ppm", tol["typ"], tol["worst"], tol["corner"],
        limit=reference.FT_FIN_PPM, kind="FT2232H OSCI input FIn 12 MHz +-30 ppm (ftdi-ft2232h-datasheet p.54, Table 6.1)", finding="CK1", parts=["Y1"], digits=0,
        note="reference.py ref@y1 tolerance: the ABM10 sheet's -167 option is not decoded, so the standard column is used")
    add("clk09_load_cap", "CLK-09", "Series load of C208 and C209 against the crystal's CL", "pF", lc["typ"], lc["worst"], lc["corner"], limit=reference.Y1_CL_F * 1e12, ltype="min",
        kind="ABM10 load capacitance CL 10 pF standard (abracon-abm10-datasheet p.1)", finding="CK1", parts=["C208", "C209", "U33"], digits=2,
        note="reference.py ref@y1 load_cap: typical assumes 3 pF of stray (A-STRAY, unsourced, range 2 to 5 pF); the worst corner takes none, so the Gap rating does not depend on it, the typical value does")
    dr, st = _row(rf["rows"], "ref@y1", "drive"), _row(rf["rows"], "ref@y1", "startup")
    add("clk09_drive", "CLK-09", "Y1 drive level: the swing across the crystal at which it reaches its 100 uW maximum (information)", "Vpp", dr["value"], dr["value"],
        "ESR and C0 at maximum, CL 10 pF", finding="CK1", also=["Y1"], digits=2,
        note="reference.py ref@y1 drive: the FT2232H's oscillator swing is not on its sheet (A-OSC), so the drive level cannot be judged; the row gives the swing that would reach the 100 uW limit")
    add("clk09_startup", "CLK-09", "Y1 start-up: the oscillator transconductance the crystal needs (information)", "mS", st["typ"], st["worst"], st["corner"],
        finding="CK1", also=["Y1"], digits=2,
        note="reference.py ref@y1 startup: the FT2232H's oscillator gm is not on its sheet (A-OSC), so no margin is computed; the row gives gm_crit")
    add("clk09_temp_range", "CLK-09", "The 70 C ambient maximum against the ABM10 standard option's operating range", "C", tr_["typ"], tr_["worst"], tr_["corner"],
        limit=reference.Y1_TOP_MAX_C, kind="ABM10 operating temperature -10 to +60 C, standard option (abracon-abm10-datasheet p.1)", finding="CK1", also=["Y1"], digits=0,
        note="reference.py ref@y1 temp_range: the sheet's own temperature column stops 10 K under REQ-05")
    return rows, meta


def build_summary(rows: dict[str, dict[str, Any]]) -> dict[str, Any]:
    flagged = [k for k, v in rows.items() if v["needs_depth"]]
    return {"total_rows": len(rows), "flagged_rows": len(flagged), "flagged_ids": flagged,
            "meets": sum(1 for v in rows.values() if v["status"] == "Meets"),
            "information": sum(1 for v in rows.values() if v["status"] in ("Information", "Decision needed")),
            "pfd_cases": {"main": "40 MHz as built", "special": "20 MHz, not the board as built"}}
