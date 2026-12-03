"""rf-01 step 5: findings ranked by risk, and the open decisions with their recommendations.

Findings say what the level plan found (numbers from the model through rfdata.Data, each with its source);
recommendations are kept apart, in `decisions`, and every one is labelled as a recommendation: the choice is
the user's (CLAUDE.md, division of labour). Nothing here changes a schematic or a layout.

Risk rule (stated on the assumptions slide and in the report):
  high    a limit of a datasheet is exceeded (a fail) in an ordinary operating mode
  medium  a margin under 3 dB, or a result that depends on an assumed target or an unconfirmed firmware fact
  low     a model gap, a stand-in model or a labelling difference; nothing is exceeded
"""
from __future__ import annotations

import math

from rfdata import BOARD_NAME, Data, d1, d2


RISK_ORDER = {"high": 0, "medium": 1, "low": 2}


def _rx(d: Data, board: str) -> dict:
    return next(iter(d.b[board]["rx"].values()))


def findings(d: Data) -> list[dict]:
    b2, b1 = d.b["2rx"], d.b["1rx"]
    pfd = b2["pll_pfd"]
    opt = pfd["option_r_counter"]
    lo, tx, beat = b2["lo"], b2["tx"], b2["beat"]
    r2, r1 = _rx(d, "2rx"), _rx(d, "1rx")
    c2 = r2["compression"]
    ifb = b2["if_band"]
    t = d.t
    out = []

    def risk(bad: bool, base: str = "medium") -> str:
        """The finding's risk when its check is not a pass; low when the check passes under this target set."""
        return base if bad else "low"

    out.append(dict(
        id="pfd", risk=risk(pfd["status"] == "fail", "high"), boards="Both",
        title="ADF4158 phase detector runs over its limit",
        what=(f"Firmware sets the phase detector to {pfd['pfd_hz'] / 1e6:g} MHz (reference {pfd['ref_hz'] / 1e6:g} MHz, R counter "
              f"{pfd['r_counter']}); the datasheet maximum is {pfd['limit_hz'] / 1e6:g} MHz, so it is {pfd['over_by_hz'] / 1e6:g} MHz "
              f"over (a code comment in the firmware also says {pfd['code_comment_limit_hz'] / 1e6:g} MHz). The sigma-delta circuit "
              "cannot be relied on above the limit."),
        where="U1 ADF4158 and its 40 MHz reference, sheet tx; firmware FREQ_PFD",
        source="adi-adf4158-datasheet p4 Table 1, p25; firmware survey (docs/surveys/upstream-survey.md); level_plan.json pll_pfd"))

    out.append(dict(
        id="lo_off", risk=risk(lo["off"]["status"] == "fail", "high"), boards="Both",
        title="No usable LO drive when the PA is off",
        what=(f"The LO is the coupled port of the PA output (Z1, 15 dB, then pad U3). With the PA disabled it is at most "
              f"{d1(lo['off']['p_mixer_pins_dbm'])} dBm at the ADL5802 LO pins against the {lo['limits']['min_dbm']:g} dBm minimum "
              f"({d1(-lo['off']['margin_low_db'])} dB short, an upper bound with the PA passing 0 dB). The receiver works only while "
              "the PA is enabled. Whether the firmware ever disables it is not known."),
        where="U14 (/PA_EN), Z1, U3 on sheet tx; U26 and U29 on sheet mixer",
        source="adi-adl5802-datasheet p3 Table 1 (LO range); level_plan.json lo.off; levels.csv lo_pa_off_bound"))

    range_status = d.ts["performance"]["max_range_m"]["status"]
    out.append(dict(
        id="range", risk=risk(beat["status"] != "pass"), boards="Both",
        title=f"IF band supports about {beat['range_at_output_nyquist_m']:.0f} m against the {t['max_range_m']:g} m target",
        what=(f"A {t['max_range_m']:g} m target at {t['chirp_bandwidth_hz'] / 1e6:g} MHz in {t['chirp_duration_s'] * 1e3:g} ms gives a "
              f"{beat['target_max_range']['beat_hz'] / 1e6:.2f} MHz beat. The {ifb['output_rate_hz'] / 1e6:g} MSPS output "
              f"carries {ifb['output_nyquist_hz'] / 1e6:g} MHz ({d1(beat['range_at_output_nyquist_m'])} m), the analog IF falls 3 dB at "
              f"{ifb['analog']['high_3db_hz'] / 1e3:.0f} kHz ({d1(beat['range_at_analog_3db_m'])} m) and the firmware 400 kHz "
              f"high-pass starts at {d1(beat['range_at_fw_hpf_m'])} m. {beat['status'].capitalize()} against the target; "
              f"the range target is {range_status}" + (", not set." if range_status == "assumed" else ".")),
        where="L12, L13, C13, C9, C16, U45 (LT6232) on sheet opamp_amp; firmware decimation by 20",
        source="level_plan.json beat, if_band; firmware survey (40 MSPS, decimate 20, 400 kHz high-pass)"))

    out.append(dict(
        id="compress", risk=risk(c2["status"] != "pass"), boards="Both",
        title="Gain block U9 (U13): margin on TX leakage",
        what=(f"At the target-set isolation of {c2['isolation_db']:g} dB the leakage is {d2(r2['leakage']['p_antenna_dbm'])} dBm at the "
              f"antenna port and the gain block U9 (U13 on 2-RX chain 2) has {d2(r2['leakage']['worst']['margin_db'])} dB to its 1 dB "
              f"point ({c2['status']}; the LNA U11 has {d2(d.row('2rx', 'rx_p1_leakage', 'p1_lna')['margin_p1db_db'])} dB). Isolation of "
              f"{d2(c2['isolation_for_3db_margin_db'])} dB gives 3 dB. A 20 dBsm target nearer than {d1(c2['strong_min_range_m'])} m "
              f"compresses U9 on its own. The note on sheet rx1 gives U9 an IP1dB of -3 dBm; this plan reads -0.5 dBm from the datasheet graph "
              f"(+-0.5 dB), and at -3 dBm the margin would be {d2(-3.0 - d.row('2rx', 'rx_p1_leakage', 'p1_gain')['p_in_dbm'])} dB. "
              "Isolation is an assumed value."),
        where="U9 and U11 on sheet rx1 (U13, U16 on rx2)",
        source="ti-trf37a73-datasheet (OP1dB, gain); levels.csv rx_p1_leakage; level_plan.json rx_p1.compression"))

    out.append(dict(
        id="tx_power", risk=risk(not tx["reaches_target"] or tx["status_pa"] != "pass"), boards="Both",
        title=f"TX power against {tx['target_dbm']:g} dBm, and a wide spread",
        what=(f"Typical {d2(tx['typ_sma_dbm'])} dBm at the SMA, {d2(abs(tx['shortfall_db']))} dB "
              f"{'under' if tx['shortfall_db'] > 0 else 'over'} the {tx['target_dbm']:g} dBm target. "
              f"The datasheet corners give {d2(tx['low_sma_dbm'])} to {d2(tx['high_sma_dbm'])} dBm; at the high corner the PA has "
              f"{d2(tx['pa_margin_p1db_db']['high'])} dB to its 1 dB point ({tx['status_pa']})."),
        where="U12 pad, C300, U14 PA, Z1 coupler, U15 SMA on sheet tx",
        source="qorvo-qpa9501-datasheet p2 (gain 29.5 to 36 dB, P1dB); adi-hmc431lp4-datasheet p1; level_plan.json tx"))

    sa, si = r2["sensitivity"]["as_built"], r2["sensitivity"]["ideal_filter"]
    sa1 = r1["sensitivity"]["as_built"]
    out.append(dict(
        id="sens", risk="medium", boards="Both",
        title="Noise folding costs most of the sensitivity",
        what=(f"RF noise figure to the mixer input is {d2(r2['nf']['to_mixer_input_db'])} dB, but with the IF amplifier and ADC the "
              f"{BOARD_NAME['2rx']} reaches {d1(si['nf_db'])} dB with an ideal decimation filter and {d1(sa['nf_db'])} dB if the "
              f"firmware's 121-tap FIR is the only filter (it folds the ADC noise about {d1(b2['if_band']['folds']['adc'])}"
              f" times into the output band). Range for 1 m2 at {d.assumed['snr_detect_db']['value']:g} dB SNR: {sa['max_range_m']:.0f} m as "
              f"built, {si['max_range_m']:.0f} m ideal ({BOARD_NAME['1rx']}: {sa1['max_range_m']:.0f} m as built). Depends on whether another "
              "filter exists in the FPGA design (not in the survey)."),
        where="U29, U45 and U8 (sheets mixer, opamp_amp, fpga/adc); FPGA decimation filter",
        source="level_plan.json rx_p1.nf, sensitivity, if_band.folds; adi-ad9238-datasheet p4 (SNR)"))

    out.append(dict(
        id="adc_fs", risk=risk(r2["strong"]["adc_status"] != "pass"), boards="Both",
        title="ADC headroom on a strong target",
        what=(f"A {d.assumed['rcs_strong_m2']['value']:g} m2 reflector at {d.assumed['range_strong_m']['value']:g} m drives the ADC to "
              f"{r2['strong']['adc_peak_v']:.3f} V peak of {r2['strong']['adc_fs_peak_v']:.1f} V ({d2(r2['strong']['adc_margin_db'])} dB, "
              f"{r2['strong']['adc_status']}; {BOARD_NAME['1rx']}: {d2(r1['strong']['adc_margin_db'])} dB). The RF chain itself has "
              f"{d1(r2['strong']['worst']['margin_db'])} dB. The leakage alone uses {r2['leakage']['adc_peak_v']:.3f} V "
              f"({d1(r2['leakage']['adc_margin_db'])} dB margin)."),
        where="U45 (LT6232) and R97 to R100 on the way to U8, sheets opamp_amp and fpga/adc",
        source="level_plan.json rx_p1.strong; adi-ad9238-datasheet (full scale), adi-ad9237 for 1-RX"))

    out.append(dict(
        id="drive", risk=risk(lo["status"] != "pass" or b2["pll"]["status"] != "pass"), boards="Both",
        title="LO and PLL drive margins at the corners (PA on)",
        what=(f"LO at the ADL5802 pins: {d2(lo['on']['typ']['p_mixer_pins_dbm'])} dBm typical, {d2(lo['on']['high']['p_mixer_pins_dbm'])} "
              f"dBm at the high corner ({d2(lo['on']['high']['margin_db'])} dB inside the {lo['limits']['min_dbm']:g} to "
              f"{lo['limits']['max_dbm']:g} dBm range, {lo['on']['high']['status']}), "
              f"{d2(lo['on']['low']['p_mixer_pins_dbm'])} dBm at the low corner ({lo['on']['low']['status']}). ADF4158 RFIN: "
              f"{d2(b2['pll']['corners']['typ']['rfin_dbm'])} dBm typical and {d2(b2['pll']['corners']['low']['rfin_dbm'])} dBm at the low "
              f"corner ({d2(b2['pll']['corners']['low']['margin_db'])} dB inside the {b2['pll']['limits']['min_dbm']:g} to "
              f"{b2['pll']['limits']['max_dbm']:g} dBm range, {b2['pll']['corners']['low']['status']})."),
        where="U3 pad and U26 balun (LO); R12, C11 and C8 into U1 (PLL); sheets tx and mixer",
        source="adi-adl5802-datasheet p3; adi-adf4158-datasheet p4; levels.csv lo_pa_on_*, pll_*"))

    p = d.passives
    c_eff = 1 / (2 * math.pi * 5.8e9 * -float(p["sh05"]["z_im_ohm"])) * 1e12
    out.append(dict(
        id="passives", risk="low", boards="Both",
        title="Passive checks rest on stand-in models",
        what=(f"The 18 pF and 10 pF DC blocks have no vendor file; the stand-in gives {abs(float(p['dc18']['s21_db'])):.3f} dB and "
              f"{abs(float(p['dc10']['s21_db'])):.3f} dB at 5.8 GHz, inductive above a {p['dc18']['srf_ghz']} GHz series resonance "
              f"({p['dc18']['status']}). The 0.5 pF LNA shunt is effectively {c_eff:.2f} pF ({100 * (c_eff / 0.5 - 1):+.0f}%) at 5.8 GHz; "
              "its effect on the SKY65404 match needs the vendor S-parameter file, not on file. "
              f"The 9.9 nH choke, the splitter and both pads: {', '.join(sorted({p[i]['status'] for i in ('chk99', 'split', 'pad3', 'pad6')}))}."),
        where="C42, C46, C52, C55, C300, C109 to C114, C11 (blocks); C48, C57 (shunts); L1, L3 (chokes)",
        source="passives.csv, passives.json; Murata 0402 C0G files; skyworks sky65404-31 datasheet p5"))
    out.append(dict(
        id="labels", risk="low", boards="Both",
        title="Labels and assumed values",
        what=("U14's Value field reads TQP5525 while its MPN is QPA9501TR13 (the chain follows the MPN). The 1-RX baluns U26 and U27 carry "
              "the TDK datasheet maximum loss (no S-parameter file). The DC-block loss (0.1 dB each), the 15 dB coupling and 0.5 dB output "
              "loss of Z1 and the PA off-state isolation are assumed or unpublished (stages.csv)."),
        where="U14 (sheet tx); U26, U27 (1-RX, sheet mixer); Z1 (sheet tx)",
        source="stages.csv data_basis column; chain.yaml pa_status"))

    out.sort(key=lambda f: RISK_ORDER[f["risk"]])        # stable: high, medium, low, each in the order written
    for i, f in enumerate(out, 1):
        f["rank"] = i
    return out


def decisions(d: Data) -> list[dict]:
    """Open decisions. `options` are facts; `rec` is the recommendation, labelled, and not a decision."""
    pfd = d.b["2rx"]["pll_pfd"]
    opt = pfd["option_r_counter"]
    c = d.b["2rx"]["rx"]["rx_p1"]["compression"]
    beat = d.b["2rx"]["beat"]
    return [
        dict(n=1, what="ADF4158 phase detector over its limit", boards="Both", finding="pfd",
             options=(f"Keep 40 MHz (outside the datasheet); R counter {opt['r_counter']} for {opt['pfd_hz'] / 1e6:g} MHz "
                      f"(N {pfd['n_now']:.0f} to {opt['n']:.0f}, in-band phase noise {opt['inband_phase_noise_delta_db']:+.1f} dB, loop gain "
                      f"x{opt['loop_gain_ratio']:g}; the charge pump would need {opt['icp_needed_for_same_loop_gain_ma']:.1f} mA against "
                      f"{opt['icp_max_ma']:g} mA maximum, so the loop filter changes)"),
             rec="R counter 2 with the loop filter reworked in sim-03; firmware changes FREQ_PFD and the R field together.",
             closes="sim-03 (loop filter); firmware repo"),
        dict(n=2, what="LO with the PA off", boards="Both", finding="lo_off",
             options=("Accept: the PA stays enabled whenever the receiver is used; or bring the LO from a path that does not "
                      "depend on the PA (a schematic change, out of scope here)"),
             rec="Accept, and state in the firmware notes that /PA_EN must stay high while receiving; revisit if a TX-off mode is wanted.",
             closes="firmware notes; a later schematic change if wanted"),
        dict(n=3, what="Isolation and receive compression", boards="Both", finding="compress",
             options=(f"Reach {c['isolation_for_3db_margin_db']:.1f} dB of TX to RX isolation (antenna spacing, shielding); lower the gain "
                      f"ahead of U9; or accept {d2(d.b['2rx']['rx']['rx_p1']['leakage']['worst']['margin_db'])} dB of margin"),
             rec=(f"Measure the real isolation first; the margin is {d2(c['isolation_for_3db_margin_db'] - c['isolation_db'])} dB of "
                  f"isolation short of 3 dB at the assumed {c['isolation_db']:g} dB."),
             closes="bench measurement; antenna layout"),
        dict(n=4, what="Maximum range target and IF band", boards="Both", finding="range",
             options=(f"Lower the range target to about {beat['range_at_analog_3db_m']:.0f} m; or lengthen the chirp (a 2 ms chirp halves the "
                      "beat frequency); or raise the output rate; and decide the 400 kHz firmware high-pass against near targets"),
             rec="Set the range target before changing hardware: the performance targets are assumed values.",
             closes="target set (analysis/targets); firmware"),
        dict(n=5, what="Firmware decimation filter", boards="Both", finding="sens",
             options="Confirm whether any filter besides the 121-tap FIR precedes the decimation by 20",
             rec="Read the FPGA design for it; if none, an anti-alias filter ahead of the decimator recovers the sensitivity.",
             closes="firmware repo"),
        dict(n=6, what="TX power target", boards="Both", finding="tx_power",
             options=(f"Accept {d2(d.b['2rx']['tx']['typ_sma_dbm'])} dBm typical; set the target to 24 dBm; or reduce the 3 dB pad U12 "
                      "(a schematic change that also raises the PA drive toward its 1 dB point at the high corner)"),
             rec="Accept and measure; do not remove the pad on the typical result alone.",
             closes="bench measurement"),
        dict(n=7, what="Vendor files for the stand-in models", boards="Both", finding="passives",
             options="Fetch the SKY65404, ADL5802, PAT1220 and TDK HHM1907B1 S-parameter files and a Murata 18 pF file (docs/user-fetch.md)",
             rec="Fetch the SKY65404 file first: it settles the 0.5 pF shunt question.",
             closes="par-02 manifest; rerun analysis/17_rf_chain"),
    ]
