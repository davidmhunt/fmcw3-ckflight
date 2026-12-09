"""The Methods section of the sequencing deck (ana-02 audit, deck part): one group of slides per evaluation.

Called by figures.py (`build(C, pos)`, C the namespace of figures.py, `pos` the slide numbers of the item slides as
placeholders). A group is: what was done (the summary layout with a schematic crop of the parts, drawn by
tools/pictures.py), the model (a block diagram of the calculation with the values used, drawn by the block diagram of
analysis/31_power/methods.py, or the table of where each part's model comes from), the results (the evaluation's own chart
or table) and how to run it (steps). Every number is a fact of sim/facts.json; nothing here computes a result.

Six evaluations, named as on the Purpose slide: Start-up, Timing, Whole tree, Fixes, Bypass options, Added checks.
"""
import csv

EVALS = [("Start-up", "how fast each regulator's output rises, with the bypass capacitor of the adjustable ones"),
         ("Timing", "the supervisor delays and thresholds, by hand, against the simulated tree"),
         ("Whole tree", "every rail, enable and driven ADC pin through power-up and 12 V removal, at every corner"),
         ("Fixes", "the clock divider, the clamp diodes and the enables from 3V0, alone and together"),
         ("Bypass options", "a smaller bypass capacitor on each adjustable regulator"),
         ("Added checks", "USB back-power, the ADC output supply, brown-out, plug-in current and the side effects of the fixes")]
TEST = "./run uv run pytest tests/test_sequencing.py -q"


def tag(n):
    return f"Method {n}: {EVALS[n - 1][0]}"


def what(n, title, rows, figure, caption, sources):
    return {"layout": "summary", "title": title, "tag": tag(n), "rows": rows, "size": 11, "val_w": 5.6, "fig_h": 4.8,
            "figure": figure, "caption": caption, "sources": sources}


def fig_slide(n, title, figure, bullets, sources, width=None):
    s = {"layout": "figure", "title": title, "tag": tag(n), "figure": figure, "bullets": bullets, "sources": sources}
    if width:
        s["width"] = width
    return s


def steps(n, title, items, sources):
    return {"layout": "steps", "title": title, "tag": tag(n), "steps": [dict(n=i + 1, **s) for i, s in enumerate(items)], "sources": sources}


def write_csv(path, head, rows):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(head)
        w.writerows(rows)


def crops(C):
    import pictures as pic
    sch = C.REPO / "kicad" / "fmcw3.kicad_sch"
    cache = C.BUILD / "geom" / "pdf_2rx"
    out = {}
    for key, refs, title in (
            ("m1", ["U23", "R45", "R46", "C97"], "Power sheet, boxed: U23 (the 1V8 regulator), its divider R45, R46 and its bypass capacitor C97"),
            ("m2", ["U50", "R104", "R308"], "Power sheet, boxed: the 1V0 supervisor U50 and the enable pull-ups R308 (U23) and R104 (U25)"),
            ("m4", ["U8", "U39"], "ADC sheet, boxed: the ADC U8 and its supply regulator U39 (the clamp diodes would sit at its pins)"),
            ("m5", ["U22", "U23", "U24", "C96", "C97", "C99"], "Power sheet, boxed: the three adjustable regulators and their bypass capacitors"),
            ("m6", ["U33"], "USB sheet, boxed: the USB bridge U33, whose input the divider R82, R83 feeds from the USB supply")):
        out[key] = pic.sch_crop(sch, refs, C.BUILD / f"m_sch_{key}.png", cache, title=title)
    # the enable chain sits far apart on the power sheet: one crop per part, tiled, so each refdes stays legible on the slide
    out["m3"] = tiled_crop(pic, sch, cache, C.BUILD / "m_sch_m3.png", [
        ("U50", "U50: 1V0 supervisor, enables U23"), ("U23", "U23: the 1V8 regulator (VCCAUX)"),
        ("U51", "U51: 1V8 supervisor, enables U25"), ("U25", "U25: the 3V3D regulator (VCCO)")])
    return out


TILE_PT = 12                  # the label of each tile: 12 pt on the slide (the tiled figure is drawn at the slide's figure box)


def tiled_crop(pic, sch, cache, out, items, cols=2):
    """One schematic crop per (refdes, label) of `items` (tools/pictures.sch_crop, the part boxed in red), tiled `cols` across
    into one picture sized for the figure box of a summary slide; each tile carries its label."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import re
    rows = -(-len(items) // cols)
    parts = []
    # Ghostscript's txtwrite runs the GND label beside U51 into its reference ("GNDU51"), which the printed-check of
    # sch_geom (no letter before the reference) refuses; for these crops a reference run into a GND label counts as printed
    sg = pic.sch_geom()
    orig = sg.Project.printed
    sg.Project.printed = lambda self, ref, page: orig(self, ref, page) or re.search(
        rf"GND{re.escape(ref)}(?![0-9])", self.page_text()[page - 1]) is not None
    try:
        for ref, label in items:
            p = out.with_name(f"{out.stem}_{ref}.png")
            parts.append((pic.sch_crop(sch, [ref], p, cache, margin=6.0, title=" "), p, label))
    finally:
        sg.Project.printed = orig
    fig, axs = plt.subplots(rows, cols, figsize=(6.4, 4.9))
    for ax in axs.flat:
        ax.axis("off")
    for ax, (_, p, label) in zip(axs.flat, parts):
        ax.imshow(plt.imread(str(p)))
        ax.set_title(label, fontsize=TILE_PT, color="#333333")
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)
    return {"tiles": [d for d, _, _ in parts], "out": str(out)}


def group_startup(C, pos):
    S, f = C.S, C.f
    n = 1
    out = [what(n, "Start-up: what was done", [
        ["Question", "How long does each rail take to rise, with the bypass capacitor from output to ADJ on the adjustable regulators?"],
        ["Method", "The rise by hand (the capacitor charges through the upper divider resistor), then each regulator alone in LTspice; the same model run for the LD39200's Figure 24."],
        ["Parts included", "U23, the 1V8 regulator (boxed), with R45, R46 and C97; U22 (5V) and U24 (3V3A) with C96, C99; U25 (3V3D, fixed output); U21 (10V) with its soft-start capacitor."],
        ["Inputs", "The netlist's values; capacitor tolerance, class and a bounded DC-bias loss; the local temperature of each part from the power analysis."],
        ["Conditions", f"Fast, typical and slow corner over every sign of the resistors, the reference and the ADJ current; C97 {f('c97_min_nF', 0)} to {f('c97_max_nF', 0)} nF."],
        ["Limits of the model", f"The LD39200 start-up is one typical curve (no spread is published); no DC-bias curve for the bypass capacitor, so the fast end is a bound; the ADJ current is {f('asm_iadj_na', 0)} nA typical, no maximum."]],
        "m_sch_m1.png", "The 1V8 regulator and the parts that set its rise.",
        "analysis/32_sequencing/startup.py; sim/startup.json, startup_inputs.json; st-ld39200-datasheet p.6, p.13")]
    h = lambda reg, c: f(f"hand_base_{reg}_t90_{c}_ms", 1)       # noqa: E731
    C.block_diagram(C.BUILD / "m_calc_startup.png", [
        ("Inputs", [f"C97 {f('hand_base_u23_c_fast_nf', 0)} / {f('hand_base_u23_c_typ_nf', 0)} / {f('hand_base_u23_c_slow_nf', 0)} nF at the fast, typical and slow corner",
                    f"R45 {f('hand_base_u23_rtop_ohm', 0)} ohm, the upper divider resistor; the reference VADJ and the ADJ current",
                    f"Figure 23 of the LD39200: a fixed part's start-up, {f('ld_fig23_t90_ms', 2)} ms to 90 %, one typical curve",
                    "Local temperature of each capacitor and resistor (the power analysis)"]),
        ("Equations", ["The loop holds ADJ at VADJ, so the capacitor charges through R45: tau = R45 x C97",
                       "Final value Vf = VADJ (1 + R45 / R46) + IADJ R45",
                       "Time to 90 % = tau ln((Vf - VADJ) / (Vf - 0.9 Vout))",
                       "U25 has no ADJ pin: its start-up is the Figure 23 fit"]),
        ("Values used", [f"U23 (1V8): tau {f('hand_base_u23_tau_typ_ms', 1)} ms typical; 90 % at {h('u23', 'fast')} / {h('u23', 'typ')} / {h('u23', 'slow')} ms",
                         f"U22 (5V): 90 % at {h('u22', 'fast')} / {h('u22', 'typ')} / {h('u22', 'slow')} ms",
                         f"U24 (3V3A): 90 % at {h('u24', 'fast')} / {h('u24', 'typ')} / {h('u24', 'slow')} ms",
                         f"Figure 24 on the model: {f('fig24_model_ms', 1)} ms against {f('fig24_figure_ms', 1)} ms read from the figure"])])
    out.append(fig_slide(n, "Start-up: the calculation", "m_calc_startup.png", [
        "The same equation sets the fast, typical and slow corner; LTspice runs each regulator alone with the board's parts and confirms the hand time."],
        "analysis/32_sequencing/startup.py; sim/ldo_u23.cir, ldo_u22.cir, ldo_u24.cir, ldo_fig24.cir"))
    out.append(fig_slide(n, "Start-up: 1V8 at the three corners", "rise.png", [
        f"The slow corner reaches 90 % after the {f('lim_ramp_hi_ms', 0)} ms limit: the item on slide {pos['ramp']}. The model of Figure 24 is the anchor on slide {pos['anchor']}."],
        "analysis/32_sequencing/sim/startup.json (board.U23); st-ld39200-datasheet Figure 24", width=10.4))
    out.append(steps(n, "Start-up: how to run it and view the results", [
        {"head": "Rerun the start-up runs", "cmd": "./run --sim-batch python3 -u analysis/32_sequencing/startup.py",
         "why": "Each regulator alone in LTspice; writes sim/startup.json. After a netlist change run startup.py --inputs first (kicad-cli)."},
        {"head": "Open the circuit", "cmd": "./run --sim-gui ltspice analysis/32_sequencing/sim/ldo_u23.asc",
         "why": "The 1V8 regulator with R45, R46 and C97 as on the board; probe the output: 90 % of the rail comes at the hand time."},
        {"head": "Check the headline", "cmd": f"{TEST} -k \"figure_24 or by_hand\"",
         "why": "The time constants and the Figure 24 time are worked again in the test from the datasheet values."}],
        "analysis/32_sequencing/README.md; tests/test_sequencing.py"))
    return out


def group_timing(C, pos):
    S, f = C.S, C.f
    n = 2
    out = [what(n, "Timing: what was done", [
        ["Question", "When do the supervisors release, does U51 release at the lowest final 1V8, and how long is the 3V3D ramp, by hand?"],
        ["Method", "The datasheet equations of each event, an analytic engine run before the simulator; its times are compared with the tree model's."],
        ["Parts included", "U50 (supervisor on 1V0, boxed) and U51 (supervisor on 1V8), with the pull-ups R308 and R104 (boxed); U23 and U25, the regulators they enable."],
        ["Inputs", "Threshold, hysteresis and delay of the TPS3808; the final 1V8 over every tolerance sign; the 12 V edge; the adapter's capacitance (assumed)."],
        ["Conditions", f"Delay {f('sup_td_lo_ms', 0)} / {f('sup_td_typ_ms', 0)} / {f('sup_td_hi_ms', 0)} ms; threshold +-{f('sup_vit_tol_pct', 1)} %; hysteresis 0 to {f('sup_hys_max_pct', 1)} %; three board conditions."],
        ["Limits of the model", "Events are taken one at a time: loading between rails is the tree model's (Method 3); the ADJ current has no maximum, so the U51 margin carries its uncertainty."]],
        "m_sch_m2.png", "The 1V0 supervisor U50 and the enable pull-ups; U51 sits on the same sheet off this view.",
        "analysis/32_sequencing/timing.py; sim/timing.json; ti-tps3808-datasheet p.3, p.6, p.7")]
    C.block_diagram(C.BUILD / "m_calc_timing.png", [
        ("Inputs", [f"U50 threshold {f('sup_vit_u50_v', 2)} V, U51 {f('sup_vit_u51_v', 2)} V, each +-{f('sup_vit_tol_pct', 1)} %",
                    f"Hysteresis up to {f('sup_hys_max_pct', 1)} %; delay {f('sup_td_lo_ms', 0)} to {f('sup_td_hi_ms', 0)} ms",
                    f"Lowest final 1V8: {f('v1v8_final_min_local_worst_v', 3)} V on the worst board",
                    f"12 V rises in {f('asm_tr12_ms', 1)} ms (assumed); adapter {f('asm_adapter_uf', 0)} uF (assumed)"]),
        ("Equations", ["Release = the time the rail crosses the threshold plus the delay",
                       "U51 releases at most at threshold x (1 + tolerance) x (1 + hysteresis)",
                       "Margin = lowest final 1V8 minus that release level",
                       "3V3D ramp = the LD39200 start-up with no bypass capacitor"]),
        ("Values used", [f"U50 releases {f('u50_release_none_lo_ms', 1)} to {f('u50_release_none_hi_ms', 1)} ms into the run",
                         f"U51 release level up to {f('u51_release_max_v', 3)} V",
                         f"U51 margin {f('u51_margin_local_worst_mv', 1)} mV, {f('u51_margin_local_worst_no_iadj_mv', 1)} mV with the ADJ current zero",
                         f"Analytic against simulated 90 % times: 1V0 {f('agree_t90_1v0_ms', 2)}, 1V8 {f('agree_t90_1v8_ms', 2)}, 3V3D {f('agree_t90_3v3d_ms', 2)} ms apart at most"])])
    out.append(fig_slide(n, "Timing: the calculation", "m_calc_timing.png", [
        "The engine is printed before every simulated case (run.py --show), so a what-if gets an answer in a second and LTspice confirms it."],
        "analysis/32_sequencing/timing.py; sim/timing.json"))
    out.append(fig_slide(n, "Timing: U51's release margin on each board condition", "u51.png", [
        f"The margin changes sign with the ADJ current, whose maximum is not published: the item on slide {pos['u51']}."],
        "analysis/32_sequencing/sim/timing.json (u51_margin)", width=6.6))
    out.append(steps(n, "Timing: how to run it and view the results", [
        {"head": "Print the analytic times", "cmd": "./run --native python3 analysis/32_sequencing/timing.py --show",
         "why": "Supervisor release, the U51 margin, the 3V3D ramp and the 12 V fall by hand; no simulator."},
        {"head": "Compare with the tree model", "cmd": "./run --native python3 analysis/32_sequencing/timing.py",
         "why": "Writes sim/timing.json with the agreement against the stored runs; --check compares with the committed file."},
        {"head": "Check the headline", "cmd": f"{TEST} -k \"u51 or supervisor\"",
         "why": "The release level and the margins are worked again in the test from the datasheet figures."}],
        "analysis/32_sequencing/README.md; tests/test_sequencing.py"))
    return out


def group_tree(C, pos):
    S, f = C.S, C.f
    n = 3
    out = [what(n, "Whole tree: what was done", [
        ["Question", "In what order and how fast do the rails come up and go down, and what do the ADC's pins see while its supply is down?"],
        ["Method", f"One LTspice transient of the whole tree per case, 12 V applied at zero and removed at once at {f('asm_t_off_ms', 0)} ms; {f('n_cases_main', 0)} cases as built."],
        ["Parts included", "The three bucks, the seven regulators, the two supervisors (pictured: the enable chain U50, U23, U51, U25), the IF amplifier U45, the clock buffer U6 and the eleven driven pins of the ADC U8."],
        ["Inputs", "The netlist (every rail, enable and pull-up); the load of each rail from the power analysis; the ADC's limits; the clamp diodes (assumed)."],
        ["Conditions", f"{f('n_power_corners', 0)} power corners x IF off and at full scale x U39 able or not to sink, and {f('n_sup_ends', 0)} supervisor ends at the fast and slow corner (slide {pos['corners']})."],
        ["Limits of the model", "The bucks and the LD39200 are behavioural (no vendor model); the ADC's clamp diodes are assumed, so the current is bracketed, not known; one 12 V level; typical loads."]],
        "m_sch_m3.png", "The enable chain, one crop of the power sheet per part: U50 enables U23 (1V8), U51 enables U25 (3V3D).",
        "analysis/32_sequencing/powerup.py; sim/powerup.json; sim/powerup_asbuilt.cir")]
    rows = [["U17, U18, U19 buck converters", "behavioural: soft start and input level; the vendor model is encrypted",
             f"soft start {f('lmr_tss_lo_ms', 1)} to {f('lmr_tss_hi_ms', 1)} ms; starts at {f('lmr_uvlo_lo_v', 2)} to {f('lmr_uvlo_hi_v', 2)} V input"],
            ["U22 to U25 LD39200 regulators", "behavioural: no vendor model; start-up fitted to Figure 23, bypass capacitor as on the board",
             f"enable {f('ld_en_lo_v', 1)} to {f('ld_en_hi_v', 1)} V; start-up {f('ld_t90_tree_ms', 2)} ms to 90 % at every corner (Figure 23 typical; no spread published)"],
            ["U20, U39 LP5907 regulators", "the vendor's transient model", f"turn-on {f('lp_ton_lo_us', 0)} to {f('lp_ton_hi_us', 0)} us"],
            ["U21 TPS7A49 regulator", "behavioural: equation 1 of its datasheet", f"soft start {f('tps_ss_per_nf_ms', 1)} ms per nF, typical only"],
            ["U50, U51 TPS3808 supervisors", "behavioural: threshold, hysteresis, delay, power-on level",
             f"delay {f('sup_td_lo_ms', 0)} to {f('sup_td_hi_ms', 0)} ms; threshold +-{f('sup_vit_tol_pct', 1)} %"],
            ["U8 ADC pins", "capacitance and clamp diodes to VDD and ground (assumed weak, typical, strong)", f"{f('asm_n_diode_models', 0)} diode models; limit VDD + {f('lim_pin_over_v', 1)} V"],
            ["U45 IF amplifier, U6 clock buffer", "the vendor's op-amp model; the buffer as a source behind its output resistance", f"buffer {f('ro_u6_ohm', 0)} ohm (assumed)"],
            ["12 V input", "a ramp at plug-in, disconnected at once at removal", f"{f('asm_v12_v', 0)} V, rises in {f('asm_tr12_ms', 1)} ms (assumed)"]]
    write_csv(C.BUILD / "m_models.csv", ["Part", "Model and where it comes from", "Values used"], rows)
    out.append({"layout": "table", "title": "Whole tree: where each part's model comes from", "tag": tag(n), "size": 11, "max_h": 5.0,
                "table": "m_models.csv", "widths": [3.0, 5.4, 4.2],
                "note": "The circuit is drawn on the system picture (slide %s); the netlist and the LTspice schematic of the as-built tree are committed side by side." % pos["system"],
                "sources": "analysis/32_sequencing/powerup.py, powerup_sim.py, seqdata.py; sim/powerup_asbuilt.cir and .asc; datasheets per part"})
    out.append(fig_slide(n, "Whole tree: when each FPGA rail reaches 90 %", "order.png", [
        f"1V0, then 1V8, then 3V3D in {f('order_up_ok_none', 0)} of the {f('n_all_up_none', 0)} cases where every rail came up; in the other {f('never_up_none', 0)} 3V3D never comes up "
        f"(slide {pos['u51']}). The timing diagrams are slides {pos['timing_up']} and {pos['timing_down']}; the worst case of each result is on slide {pos['worst']}."],
        "analysis/32_sequencing/sim/powerup.json (main)", width=10.4))
    out.append(steps(n, "Whole tree: how to run it and view the results", [
        {"head": "Run the review set or one case", "cmd": "./run --sim-batch python3 analysis/32_sequencing/run.py --review",
         "why": "Two extreme corners, IF off, in seconds; --case u17s_u18s_ldos --set C97=100n runs one what-if into build/whatif/, never into sim/."},
        {"head": "Run the corner set", "cmd": "./run --sim-batch python3 -u analysis/32_sequencing/powerup.py --jobs 3",
         "why": "Every case (cached by the netlist's hash); writes sim/powerup.json; verdicts.py prints the worst case of each check."},
        {"head": "Open the circuit", "cmd": "./run --sim-gui ltspice analysis/32_sequencing/sim/powerup_asbuilt.asc",
         "why": f"The as-built tree; run.py --case NAME --show prints a stored case beside its analytic times. Test: {TEST} -k tree"}],
        "analysis/32_sequencing/README.md; tests/test_sequencing.py"))
    return out


def group_fixes(C, pos):
    S, f = C.S, C.f
    n = 4
    out = [what(n, "Fixes: what was done", [
        ["Question", "What does each fix of the single-receiver board leave at the ADC's pins on this board, alone and together?"],
        ["Method", "The whole-tree model of Method 3 with each fix added to the netlist; the steady clock level at the supply tolerance bands."],
        ["Parts included", "The ADC U8 and its regulator U39 (boxed); the clock divider R15 and R309; the clamp diodes D8 to D12; the enable resistors R308, R310."],
        ["Inputs", "The as-built netlist plus each fix's parts; the clamp diode fitted to its datasheet (weak, typical, strong); the clock buffer U6."],
        ["Conditions", f"{f('n_cases_port_none', 0)} cases per fix set: {f('n_port_if0', 0)} with the IF off, {f('n_port_iffs', 0)} at full scale; the enable fix adds {f('n_port_sup', 0)} supervisor-end cases."],
        ["Limits of the model", "The ADC's own clamp diodes are assumed; the clamp diode's model spans its datasheet's spread, which sets the uncertainty of what is left (slide %s)." % pos["leftover"]]],
        "m_sch_m4.png", "The ADC and its supply regulator, where the clamps would connect.",
        "analysis/32_sequencing/port.py; sim/port.json; port_rows.csv; nexperia-bat54-datasheet")]
    rows = []
    for vn, lab in C.VARIANT_NAMES:
        rows.append([lab] + [f"{S[f'port_{vn}_{g}_{ph}_margin_v']:+.2f}" for g in ("analog", "clock", "control") for ph in ("up", "down")]
                    + [f"{max(S[f'port_{vn}_bat_up_ma'], S[f'port_{vn}_bat_down_ma']):.0f}"])
    write_csv(C.BUILD / "m_fixes.csv", ["Fix set", "Analog, up (V)", "Analog, removal (V)", "Clock, up (V)", "Clock, removal (V)",
                                         "Enable, up (V)", "Enable, removal (V)", "Clamp diode (mA)"], rows)
    out.append({"layout": "table", "title": "Fixes: margin inside the pin limit for each fix set", "tag": tag(n), "size": 11, "max_h": 4.6,
                "table": "m_fixes.csv", "widths": [2.6, 1.4, 1.5, 1.3, 1.5, 1.4, 1.5, 1.4],
                "note": f"Worst case over each set; below zero is over VDD + {f('lim_pin_over_v', 1)} V. No set brings the removal columns of the analog and clock pins above zero: the item on slide {pos['leftover']}.",
                "sources": "analysis/32_sequencing/sim/port.json"})
    out.append(fig_slide(n, "Fixes: the margins per fix set, power-up and removal", "pins.png", [
        f"The enable fix closes power-up; the clamp diodes take the current at removal and leave a diode drop (slides {pos['en']}, {pos['f4e']}, {pos['leftover']})."],
        "analysis/32_sequencing/sim/port.json", width=9.6))
    out.append(steps(n, "Fixes: how to run it and view the results", [
        {"head": "Run the fix sets", "cmd": "./run --sim-batch python3 -u analysis/32_sequencing/port.py --jobs 3",
         "why": "Every fix set on its cases and the clock steady state; writes sim/port.json. port.py --print prints the tables without the simulator."},
        {"head": "One fix as a what-if", "cmd": "./run --sim-batch python3 analysis/32_sequencing/run.py --case u17s_u18s_ldos --set fix=all",
         "why": "Writes build/whatif/ only; sim/port_all_case.asc opens the tree with all three fixes in the LTspice GUI."},
        {"head": "Check the headline", "cmd": f"{TEST} -k \"port or clamp\"",
         "why": "The divider level, the diode current and the change-list rows against hand values in the test."}],
        "analysis/32_sequencing/README.md; tests/test_sequencing.py"))
    return out


def group_options(C, pos):
    S, f = C.S, C.f
    n = 5
    out = [what(n, "Bypass options: what was done", [
        ["Question", "Which bypass capacitor value brings the 1V8 ramp inside its window, and what else changes?"],
        ["Method", "The hand time of each network, then the whole tree with each option at every power corner."],
        ["Parts included", "U22 (5V), U23 (1V8) and U24 (3V3A), the adjustable regulators, with their bypass capacitors C96, C97, C99 (boxed)."],
        ["Inputs", f"The option value, {f('opt_c_nf', 0)} nF, with the same tolerance and DC-bias bound as the fitted part; the divider of each regulator."],
        ["Conditions", f"{f('n_cases_opt', 0)} cases per option (the power corners and the supervisor ends); the hand time at three corners."],
        ["Limits of the model", "The output noise the capacitor filters is not simulated here: the corner frequency is given, the supply-noise analysis judges it."]],
        "m_sch_m5.png", "The adjustable regulators and their bypass capacitors.",
        "analysis/32_sequencing/options.py; sim/options.json")]
    C.block_diagram(C.BUILD / "m_calc_options.png", [
        ("Inputs", [f"C97 as built {f('hand_base_u23_c_typ_nf', 0)} nF; option {f('opt_c_nf', 0)} nF",
                    f"R45 {f('hand_c97_u23_rtop_ohm', 0)} ohm (upper divider)",
                    "The same corners as Method 1"]),
        ("Equations", ["tau = R45 x C97; time to 90 % as in Method 1",
                       "Noise corner of the reference filter = 1 / (2 pi R45 C97)",
                       "The whole tree then gives the ramp and the order"]),
        ("Values used", [f"90 % at {f('hand_c97_u23_t90_fast_ms', 1)} / {f('hand_c97_u23_t90_typ_ms', 1)} / {f('hand_c97_u23_t90_slow_ms', 1)} ms with the option",
                         f"Noise corner {f('noise_corner_base_hz', 1)} Hz as built, {f('noise_corner_c97_hz', 1)} Hz with the option",
                         f"Ramp in the tree {f('opt_c97_ramp_1v8_lo_ms', 1)} to {f('opt_c97_ramp_1v8_hi_ms', 1)} ms"])])
    out.append(fig_slide(n, "Bypass options: the calculation", "m_calc_options.png", [
        "Only C97 sets a rail with a ramp limit (1V8); C96 and C99 change the 5V and 3V3A rise, which have none."],
        "analysis/32_sequencing/options.py; sim/options.json (hand)"))
    out.append(fig_slide(n, "Bypass options: the 1V8 ramp for each option", "options.png", [
        f"The C97 option brings the ramp inside the window with {f('margin_ramp_1v8_c97_ms', 0)} ms to spare: decision on slide {pos['ramp']}."],
        "analysis/32_sequencing/sim/options.json", width=6.6))
    out.append(steps(n, "Bypass options: how to run it and view the results", [
        {"head": "Print the options", "cmd": "./run --native python3 analysis/32_sequencing/options.py --print",
         "why": "The hand times and the stored tree results of each option; no simulator."},
        {"head": "Rerun the options", "cmd": "./run --sim-batch python3 -u analysis/32_sequencing/options.py --jobs 3",
         "why": "Writes sim/options.json; another value is a what-if: run.py --case u17s_u18s_ldos --set C97=150n."},
        {"head": "Check the headline", "cmd": f"{TEST} -k option",
         "why": "The option's hand times against the stored runs."}],
        "analysis/32_sequencing/README.md; tests/test_sequencing.py"))
    return out


def group_added(C, pos):
    S, f = C.S, C.f
    n = 6
    out = [what(n, "Added checks: what was done", [
        ["Question", "What else can stress a part when a rail is absent: USB back-power, the ADC's output supply, a brown-out, the plug-in current, and the fixes' side effects?"],
        ["Method", f"Hand calculations from the datasheets and the netlist, and the tree model for the ADC's output supply ({f('n_cases_uncovered', 0)} cases)."],
        ["Parts included", "The USB bridge U33 (boxed) and the divider R82, R83 that feeds it; the ADC's output supply; the jack CON2 and the 12 V input capacitors; the clamp diodes."],
        ["Inputs", "The netlist; the USB supply range (assumed); the input capacitors' charge from the power analysis; the clamp diode's capacitance and leakage."],
        ["Conditions", "The as-built board and each fix set; three adapter lead inductances (assumed)."],
        ["Limits of the model", "Several answers need a figure the datasheets do not give (a clamp inside U33, the ADC's output supply above VDD, pulse ratings): those stay open."]],
        "m_sch_m6.png", "The USB bridge and the divider from the USB supply.",
        "analysis/32_sequencing/uncovered.py; sim/uncovered.json")]
    rows = [["USB back-power into 3V3D", f"at most {f('usb_i_ma', 1)} mA through {f('usb_rth_kohm', 1)} kohm", f"3V3D passes the VCCO limit only below {f('usb_load_lo_ma', 2)} to {f('usb_load_hi_ma', 2)} mA of load"],
            ["ADC output supply above VDD at removal", f"up to {f('ovdd_dn_max_v', 2)} V, over half a volt for {f('ovdd_dn_ms', 1)} ms", "no rating in either direction"],
            ["Brown-out of 1V0 or 1V8", f"supervisors trip at {f('bo_u50_vit_min_v', 2)} and {f('bo_u51_vit_min_v', 2)} V", f"above the FPGA's data-retention levels {f('bo_vdrint_v', 2)} and {f('bo_vdri_v', 2)} V"],
            ["Configuration flash ready", f"{f('flash_ready_ms', 2)} ms after 3V3D starts", f"{f('flash_margin_ms', 1)} ms inside the power-on reset"],
            ["PA enable during configuration", f"at most {f('pa_en_v', 2)} V", "held low"],
            ["Plug-in current, no loss", f"{f('inrush_0p5uh_a', 0)} / {f('inrush_1p0uh_a', 0)} / {f('inrush_2p0uh_a', 0)} A at three lead inductances", f"jack rated {f('inrush_con2_a', 0)} A continuous, no pulse rating"],
            ["Clamp diodes on the IF inputs", f"input pole {f('bat_fdm_mhz', 2)} to {f('bat_fdm_with_mhz', 2)} MHz; leakage offset {f('bat_leak85_mv', 1)} mV hot", "inside the IF band"],
            ["U39 back-powered by the clamps", f"3V0 stays {f('u39_back_v', 2)} V inside its limit", "never"]]
    write_csv(C.BUILD / "m_added.csv", ["Check", "Result", "Against"], rows)
    out.append({"layout": "table", "title": "Added checks: the results", "tag": tag(n), "size": 11, "max_h": 5.0, "table": "m_added.csv",
                "widths": [3.6, 4.6, 4.4],
                "note": f"The open ones are on slide {pos['notyet']}; the rest are in the table on slide {pos['rest']}.",
                "sources": "analysis/32_sequencing/uncovered.py; sim/uncovered.json; ftdi-ft2232h p.47-48; adi-ltc2293-2292-2291-datasheet p.2"})
    C.block_diagram(C.BUILD / "m_calc_added.png", [
        ("Inputs", [f"USB supply through R82, R83: {f('usb_vth_lo_v', 2)} to {f('usb_vth_hi_v', 2)} V behind {f('usb_rth_kohm', 1)} kohm",
                    f"Input charge to the highest 12 V: {f('inrush_mj', 2)} mJ",
                    "The ADC's VDD and output supply from the tree model"]),
        ("Equations", ["Back-power current = (Thevenin voltage - 3V3D) / Thevenin resistance",
                       "Lossless plug-in peak = sqrt(2 x energy / lead inductance)",
                       "Supervisor trip = lowest threshold, against the retention level"]),
        ("Values used", [f"At most {f('usb_i_ma', 1)} mA into 3V3D",
                         f"{f('inrush_1p0uh_a', 0)} A at the middle lead inductance",
                         f"Output supply up to {f('ovdd_dn_max_v', 2)} V above VDD"])])
    out.append(fig_slide(n, "Added checks: the calculations", "m_calc_added.png", [
        "Each is a bound: a measurement at bring-up or a vendor figure settles the open ones."],
        "analysis/32_sequencing/uncovered.py"))
    out.append(steps(n, "Added checks: how to run it and view the results", [
        {"head": "Print the hand items", "cmd": "./run --native python3 analysis/32_sequencing/uncovered.py",
         "why": "USB, brown-out, flash, PA enable, plug-in current and the clamp side effects, each printed with its basis."},
        {"head": "Rerun the tree checks", "cmd": "./run --sim-batch python3 -u analysis/32_sequencing/uncovered.py --runs --jobs 3",
         "why": "The ADC's output supply against VDD on every fix set; writes sim/uncovered.json."},
        {"head": "Check the headline", "cmd": f"{TEST} -k uncovered",
         "why": "Each hand item against its equation in the test."}],
        "analysis/32_sequencing/README.md; tests/test_sequencing.py"))
    return out


def build(C, pos):
    crops(C)
    slides = [{"layout": "bullet", "title": "Methods", "bullets": [
        "One group per evaluation: what was done and with which parts, the model, the results, and how to run it."]}]
    for g in (group_startup, group_timing, group_tree, group_fixes, group_options, group_added):
        slides += g(C, pos)
    return slides
