"""The Methods section of the RF chain deck (ana-03 step 7): one group of slides per evaluation.

Called by figures.py (`build(C, pos)`: C is the namespace of figures.py with the stored model results, `pos` the slide numbers
of the item slides) after the models have run: nothing here computes a result of the analysis. The pictures are drawn with
tools/pictures.py (schematic crop, board picture), the block diagrams show each calculation with the values the model used (read
from the committed JSON and CSV files, never typed in), and the charts are the method view of an evaluation (corners, sweeps,
field-solve curves); a result an item slide shows is referenced by its slide number, not drawn again.

Six groups, each slide tagged "Method N: name": stage table, splitter, coupler, receive path, overload, TX. A group is: what was
done (summary layout, with the picture of the parts), the model (a block diagram, or the field-solve geometry), the results, how
to run it and view the results (steps layout).
"""
import csv
import importlib.util
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Polygon  # noqa: E402

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
NAVY, TEAL, RED, AMBER, GREEN, GREY = "#012169", "#007a87", "#c0392b", "#f9a825", "#2e7d32", "#7f8c8d"
TEST = "./run uv run pytest tests/test_rf_chain.py -q"
RUN = "./run --native uv run python analysis/33_rf_chain"
NAMES = ["Stage table", "Splitter", "Coupler", "Receive path", "Overload", "TX"]


def _power_methods():
    """block_diagram of analysis/31_power/methods.py, loaded under its own name (both folders have a methods.py)."""
    spec = importlib.util.spec_from_file_location("power_methods", REPO / "analysis" / "31_power" / "methods.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


block_diagram = _power_methods().block_diagram


def tag(n):
    return f"Method {n}: {NAMES[n - 1]}"


def style(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(labelsize=10)


def save(fig, path):
    fig.tight_layout()
    fig.savefig(path, dpi=170)
    plt.close(fig)


def write_csv(path, head, rows):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(head)
        w.writerows(rows)


def steps(t, title, items, sources):
    return {"layout": "steps", "title": title, "tag": t, "steps": [dict(n=i + 1, **s) for i, s in enumerate(items)], "sources": sources}


def what(t, title, rows, figure, caption, sources):
    return {"layout": "summary", "title": title, "tag": t, "rows": rows, "size": 11, "val_w": 5.0, "fig_h": 4.95, "figure": figure,
            "caption": caption, "sources": sources}


def fig_slide(t, title, figure, bullets, sources, width=None):
    s = {"layout": "figure", "title": title, "tag": t, "figure": figure, "bullets": bullets, "sources": sources}
    if width:
        s["width"] = width
    return s


def d1(x):
    return f"{float(x):.1f}"


# ===================================================================================== pictures
SCH = {
    "m1": ("tx", ["U10", "R9", "R11", "R12", "U12", "C300", "U14", "Z1", "U3", "U15", "U1", "C11"],
           "TX sheet, boxed: VCO U10, splitter R9 R11 R12, pad U12, PA U14, coupler Z1, LO pad U3, PLL U1"),
    "m2": ("tx", ["R9", "R11", "R12", "U12"],
           "TX sheet, boxed: the star R9 R11 R12 and the TX arm to the pad U12 (the PLL arm runs left to U1)"),
    "m4": ("rx1", ["P1", "C48", "U11", "C46", "U9", "C42"], "Receive sheet 1, boxed: antenna port P1 and its 0.5 pF shunt C48, LNA U11, gain block U9"),
    "m4b": ("mixer", ["U27", "U29", "R49", "R51", "R52", "R53", "R54"],
            "Mixer sheet, boxed: RF balun U27, mixer U29, VSET resistor R49, IF pull-ups R51 to R54"),
    # the parts the six LTspice benches of passives.py stand for (sim/passives.asc), by the sheet they are on
    "p1": ("tx", ["R9", "R11", "R12", "U12", "C300", "U3", "C11"],
           "TX sheet, boxed: splitter R9 R11 R12 (bench split), pad U12 (pad3), C300 and C11 (dc10), LO pad U3 (pad6)"),
    "p2": ("rx1", ["C48", "L1", "L2", "C46", "C42"],
           "Receive sheet 1, boxed: C48 (bench sh05), L1 (chk99), L2 (ind06), C46 and C42 (dc18)"),
    "p3": ("mixer", ["C109", "C110", "C111", "C112"],
           "Mixer sheet, boxed: the 10 pF DC blocks C109 to C112 (bench dc10)"),
    "m6": ("tx", ["U12", "C300", "U14", "C306", "C307", "R302", "R305", "FB4", "Z1", "U15"],
           "TX sheet, boxed: pad U12, PA U14 with its pin-9 network C306 C307 R305, supply FB4 and R302, coupler Z1, SMA U15"),
}


def make_pictures(C):
    import pictures as pic
    sch = C.REPO / "kicad" / "fmcw3.kicad_sch"
    pcb = C.REPO / "kicad" / "fmcw3.kicad_pcb"
    cache = C.BUILD / "geom" / "pdf_2rx"
    out = {}
    for key, (_sheet, refs, title) in SCH.items():
        out[key] = pic.sch_crop(sch, refs, C.BUILD / f"m_sch_{key}.png", cache, title=title)
    out["m3"] = pic.board_picture(pcb, ["Z1", "U3", "R17", "U14", "U15"], C.BUILD / "m_board_z1.png", C.BUILD / "geom",
                                  title="Top view of the 2-RX board, red: coupler Z1, LO pad U3, termination R17, PA U14, SMA U15", zoom=7.0)
    out["m5"] = pic.board_picture(pcb, ["P1", "P2", "U15", "U11", "U16", "U14"], C.BUILD / "m_board_ports.png", C.BUILD / "geom",
                                  title="Top view, red: the antenna ports P1, P2 (receive) and U15 (TX), the LNAs U11 and U16, the PA U14")
    return out


# ===================================================================================== charts of the method views
def chart_levels(C):
    """The level at every node of the TX and LO paths, typical and over the corners and the splitter bound (levels.csv)."""
    tx = ["split_tx", "pad_tx", "dcblock_pa", "pa", "coupler"]
    lo = ["coupler", "pad_lo", "lo_vias", "balun_lo", "dcblock_lo"]      # in the LO scenarios the coupler row is the coupled port
    fig, axs = plt.subplots(1, 2, figsize=(12.4, 4.7), sharey=False)
    for ax, ids, base, title in ((axs[0], tx, "tx", "TX path: VCO to the SMA"), (axs[1], lo, "lo_pa_on", "LO path: coupled port to the mixer")):
        rows = {s: C.lv(f"{base}_{s}") for s in ("typ", "low", "low_local", "high", "high_cold", "bound_low_local", "bound_high_cold")}
        labels = [C.ST[i]["refdes"] if i in C.ST else i for i in ids]
        x = list(range(len(ids)))
        get = lambda sc: [float(rows[sc][i]["p_out_dbm"]) for i in ids]  # noqa: E731
        ax.fill_between(x, get("bound_low_local"), get("bound_high_cold"), color=AMBER, alpha=0.18, label="with the splitter bound, every extreme at once (linear: the top is past the PA's 1 dB point)")
        ax.fill_between(x, [min(a, b) for a, b in zip(get("low"), get("low_local"))], [max(a, b) for a, b in zip(get("high"), get("high_cold"))], color=TEAL, alpha=0.30, label="minimum and maximum, 25 C to local temperature")
        ax.plot(x, get("typ"), "o-", color=NAVY, lw=2, label="typical")
        for xi, v in zip(x, get("typ")):
            ax.annotate(f"{v:.1f}", (xi, v), textcoords="offset points", xytext=(0, 7), ha="center", fontsize=9.5, color=NAVY)
        ax.set_xticks(x, labels, fontsize=10)
        ax.set_title(title, fontsize=11, color="#333333")
        ax.set_ylabel("Level at the stage output (dBm)", fontsize=10)
        style(ax)
        ax.grid(alpha=0.25)
    lim = C.LP["lo"]["limits"]
    axs[1].axhline(lim["min_dbm"], color=RED, lw=1.2, ls="--")
    axs[1].text(len(lo) - 1, lim["min_dbm"] - 0.6, f"mixer LO minimum {lim['min_dbm']:g} dBm", color=RED, ha="right", va="top", fontsize=9.5)
    axs[0].legend(loc="lower right", fontsize=9, frameon=False)
    save(fig, C.BUILD / "m_levels.png")


def chart_splitter(C):
    """What each reflection does to the two arms of the star (splitter.json contributions)."""
    cs = C.SPJ["contributions"]
    fig, axs = plt.subplots(1, 2, figsize=(12.4, 4.4), sharey=True)
    names = [c["case"].replace(" only", "").replace(" (pad U12, PA U14)", "\n(pad U12, PA U14)") for c in cs]
    y = list(range(len(cs)))
    for ax, k, title in ((axs[0], "tx", "TX arm gain (dB)"), (axs[1], "pll", "PLL arm gain (dB)")):
        for yi, c in zip(y, cs):
            lo, hi = c[f"{k}_min_db"], c[f"{k}_max_db"]
            col = RED if c["case"] == "all together" else NAVY
            ax.plot([lo, hi], [yi, yi], color=col, lw=7, solid_capstyle="butt")
            ax.text(hi + 0.3, yi, f"{lo:.1f} to {hi:.1f}", va="center", fontsize=9.5)
        ax.axvline(C.SPJ["typical"][f"{k}_db"], color=GREY, ls=":", lw=1.2)
        ax.set_title(title + f"; matched {C.SPJ['typical'][k + '_db']:.2f}", fontsize=10.5, color="#333333")
        style(ax)
        ax.grid(axis="x", alpha=0.25)
        ax.set_xlim(-16.5, 4.5)
    axs[0].set_yticks(y, names, fontsize=9.5)
    axs[0].invert_yaxis()
    save(fig, C.BUILD / "m_splitter.png")


def chart_coupler_geometry(C):
    """The coupler copper as read from the board file, with the four ports and the mesh step (data/coupler_geometry.json)."""
    g = json.loads((C.HERE / "data" / "coupler_geometry.json").read_text())
    setup = C.CPJ["cases"][C.CPJ["headline_case"]]["setup"]
    fig, ax = plt.subplots(figsize=(12.4, 4.4))
    for poly in g["polys_fcu"]:
        ax.add_patch(Polygon([(x, -y) for x, y in poly], closed=True, fc="#c58b2a", ec="#7a5310", lw=0.8))
    for num, t in g["tracks_at_pads"].items():
        pad = next(p for p in g["pads"] if p["num"] == num)
        x, y = pad["at"]
        tx, ty = t["toward_mm"]
        ax.plot([x, tx], [-y, -ty], color="#c58b2a", lw=4, alpha=0.6)
        ax.annotate(f"port {num}: {g['ports'][num]}", (tx, -ty), textcoords="offset points",
                    xytext=(0, -16 if ty > 0 else 10), ha="center", fontsize=9.5, color=NAVY, weight="bold")
    step = setup["mesh_step_mm"]
    x0, x1 = g["extent_x_mm"]
    for k in range(int((x1 - x0) / step) + 1):
        if k % 4 == 0:
            ax.axvline(x0 + k * step, color=GREY, lw=0.3, alpha=0.5)
    ax.set_aspect("equal")
    ax.set_xlim(x0 - 1.0, x1 + 1.0)
    ax.set_ylim(-1.8, 0.9)
    ax.set_xlabel("mm (footprint frame)", fontsize=10)
    ax.set_title(f"Z1 copper on layer 1 over {setup['substrate_mm']} mm of prepreg (Er {setup['substrate_er']}) and the solid layer-2 plane; "
                 f"grey lines every 4th mesh line of {step} mm", fontsize=10, color="#333333")
    style(ax)
    save(fig, C.BUILD / "m_coupler_geom.png")


def chart_coupler_curves(C):
    """Coupling (S31) against frequency for every field-solve case (data/coupler_sim.json), the band shaded."""
    sim = json.loads((C.HERE / "data" / "coupler_sim.json").read_text())
    fig, ax = plt.subplots(figsize=(12.4, 4.5))
    cols = {"bare": NAVY, "bare_coarse": "#7986cb", "bare_fine": "#283593", "mask_thin": TEAL, "mask_thick": GREEN}
    words = {"bare": "bare (as built), 0.12 mm mesh", "bare_coarse": "bare, 0.18 mm mesh", "bare_fine": "bare, 0.09 mm mesh",
             "mask_thin": "15 um of mask", "mask_thick": "30 um of mask"}
    for case, d in sim["cases"].items():
        f = [x / 1e9 for x in d["f_hz"]]
        ax.plot(f, [-v for v in d["db"]["s31"]], color=cols.get(case, GREY), lw=2.2 if case == "bare" else 1.3,
                ls="-" if case.startswith("bare") else "--", label=words.get(case, case))
    lo, hi = C.LPJ["targets"]["freq_min_ghz"], C.LPJ["targets"]["freq_max_ghz"]
    ax.axvspan(lo, hi, color=AMBER, alpha=0.15)
    ax.text((lo + hi) / 2, ax.get_ylim()[1] if False else 17.2, "the band", ha="center", fontsize=9.5, color="#8a6d00")
    ax.axhline(C.CPJ["nominal_coupling_db"], color=RED, ls=":", lw=1.3)
    ax.text(4.55, C.CPJ["nominal_coupling_db"] + 0.3, f"{C.CPJ['nominal_coupling_db']:g} dB of the footprint name", color=RED, fontsize=9.5)
    ax.set_ylim(14, 26)
    ax.invert_yaxis()
    ax.set_xlabel("Frequency (GHz)", fontsize=10)
    ax.set_ylabel("Coupling, port 1 to port 3 (dB)", fontsize=10)
    ax.legend(fontsize=9, frameon=False, loc="lower right", ncol=2)
    ax.grid(alpha=0.25)
    style(ax)
    save(fig, C.BUILD / "m_coupler_s.png")


def chart_rx(C):
    """Gain and noise figure to the mixer output in every case of the receive model (rx_path.json paths.rx_p1)."""
    p = C.RXJ["paths"]["rx_p1"]
    cases = ["typ", "tol_low", "tol_high", "temp_low", "temp_high"]
    words = ["typical", "low, 0 to 70 C", "high, 0 to 70 C", "low, local\ntemperature", "high, local\ntemperature"]
    fig, axs = plt.subplots(1, 2, figsize=(12.4, 4.3))
    for ax, key, title, col in ((axs[0], "gain_to_mixer_output_db", "Gain, antenna to mixer output (dB)", NAVY),
                                (axs[1], "nf_both_sidebands_db", "Noise figure to the mixer output, both sidebands (dB)", TEAL)):
        v = [p[c][key] for c in cases]
        ax.bar(range(len(cases)), v, color=col, width=0.6)
        for i, x in enumerate(v):
            ax.text(i, x + 0.3, f"{x:.1f}", ha="center", fontsize=10)
        ax.set_xticks(range(len(cases)), words, fontsize=9)
        ax.set_title(title, fontsize=10.5, color="#333333")
        style(ax)
    single = [p[c]["nf_single_count_db"] for c in cases]
    axs[1].plot(range(len(cases)), single, "D", color=RED, ms=6, label="front-end noise counted once")
    axs[1].set_ylim(0, max(p[c]["nf_both_sidebands_db"] for c in cases) * 1.3)      # room for the legend above the bars
    axs[1].legend(fontsize=9, frameon=False, loc="upper left")
    save(fig, C.BUILD / "m_rx.png")


def chart_overload(C):
    """Margin of each receive stage to its 1 dB point at the target set's isolation, by case (overload.json rx.rx_p1)."""
    rx = C.OVJ["rx"]["rx_p1"]
    cases = [c for c in ("typ", "tol_high", "temp_high") if c in rx]
    words = {"typ": "typical", "tol_high": "worst, 0 to 70 C", "temp_high": "worst, local temperature"}
    stages = [s for s in rx["typ"]["stages"] if s.get("margin_p1db_db") is not None]
    refs = [s["refdes"] for s in stages]
    fig, ax = plt.subplots(figsize=(12.4, 4.4))
    w = 0.8 / len(cases)
    for k, c in enumerate(cases):
        by = {s["refdes"]: s for s in rx[c]["stages"]}
        v = [by[r]["margin_p1db_db"] for r in refs]
        ax.bar([i + (k - (len(cases) - 1) / 2) * w for i in range(len(refs))], v, width=w * 0.95,
               color=[NAVY, RED, "#8e2a1f"][k], label=words[c])
        for i, x in enumerate(v):
            ax.text(i + (k - (len(cases) - 1) / 2) * w, x + (0.4 if x >= 0 else -1.2), f"{x:.1f}", ha="center", fontsize=9)
    ax.axhline(0, color="#222222", lw=1)
    ax.axhline(C.OVJ["inputs"]["margin_db"], color=AMBER, lw=1.3, ls="--")
    ax.text(len(refs) - 0.5, C.OVJ["inputs"]["margin_db"] + 0.3, f"{C.OVJ['inputs']['margin_db']:g} dB margin asked", color="#8a6d00", ha="right", fontsize=9.5)
    kind = {"U11": "LNA", "U16": "LNA", "U9": "gain block", "U13": "gain block", "U29": "mixer, RF input"}
    ax.set_xticks(range(len(refs)), [f"{r}\n{kind.get(r, '')}" for r in refs], fontsize=9.5)
    ax.set_ylabel("Margin to the input 1 dB point (dB)", fontsize=10)
    ax.set_title(f"TX leakage at {C.OVJ['inputs']['isolation_db']:g} dB of TX-to-RX isolation (the target set's placeholder)", fontsize=10.5, color="#333333")
    ax.legend(fontsize=9, frameon=False, loc="upper right")
    style(ax)
    save(fig, C.BUILD / "m_overload.png")


def chart_harmonics(C):
    """The VCO-sourced harmonic ceiling at the SMA against candidate limits (tx.json harmonics, filter)."""
    h = C.TXJ["harmonics"]
    fig, ax = plt.subplots(figsize=(12.4, 4.3))
    names = ["second (2 f0)", "third (3 f0)"]
    for i, k in enumerate(("h2", "h3")):
        ax.bar(i - 0.17, h[k]["no_rolloff_dbc"], width=0.32, color=GREY, label="limiting case: the VCO's own level" if i == 0 else None)
        ax.bar(i + 0.17, h[k]["ceiling_dbc"], width=0.32, color=NAVY, label="ceiling through the published roll-off" if i == 0 else None)
        ax.text(i - 0.17, h[k]["no_rolloff_dbc"] - 2.5, f"{h[k]['no_rolloff_dbc']:.0f}", ha="center", color="white", fontsize=10)
        ax.text(i + 0.17, h[k]["ceiling_dbc"] - 2.5, f"{h[k]['ceiling_dbc']:.0f}", ha="center", color="white", fontsize=10)
    for lim in sorted(float(x) for x in C.TXJ["filter"]["needs"]):
        ax.axhline(lim, color=RED if lim == C.TXJ["inputs"]["harmonic_limit_dbc"] else AMBER, lw=0.9, ls="--")
        ax.text(1.55, lim, f"{lim:g} dBc", va="center", fontsize=9, color="#555555")
    ax.set_xticks([0, 1], names)
    ax.set_xlim(-0.6, 1.8)
    ax.set_ylim(-65, 0)
    ax.set_ylabel("Level at the SMA (dBc)", fontsize=10)
    ax.set_title("VCO harmonics at the SMA; the PA's own harmonics are unpublished and not in these bars", fontsize=10.5, color="#333333")
    ax.legend(fontsize=9, frameon=False, loc="upper right")
    style(ax)
    save(fig, C.BUILD / "m_harmonics.png")


# ===================================================================================== the groups
def group_stage_table(C, pos):
    t = tag(1)
    F = C.F
    out = [what(t, "Stage table: what was done", [
        ["Question", "What level reaches each node of the TX, LO, PLL and receive paths, typical and at the datasheet minimum and maximum, against which limit?"],
        ["Method", "A stage table (typical, minimum, maximum of each gain, noise figure and 1 dB point, with datasheet page); a dB cascade node by node (level_plan.py); Friis for noise."],
        ["Parts included", "VCO U10, splitter R9 R11 R12, pad U12, DC block C300, PA U14, coupler Z1, LO pad U3, LO balun U26, PLL U1 (boxed); the receive stages of methods 4 and 5."],
        ["Inputs", "The netlist; datasheets and vendor S-parameter files; the splitter bound (method 2); Z1 from the field solve (method 3); the target set."],
        ["Conditions", f"Typical at 25 C; every stage at its datasheet minimum and maximum at 25 C; the minima at {F['t_hot']} C and at the local temperature clamped at {F['tx_clamp']} C (the VCO and PA curves of tx.py); the maxima at {F['t_cold']} C; each again with the splitter bound."],
        ["Limits of the model", "Matched 50 ohm stages except at the splitter; corners stack every extreme at once (bounds, not a distribution); the VCO's maximum power is unpublished, so the high corner keeps the typical VCO."]],
        "m_sch_m1.png", "The TX, PLL and LO parts on the TX sheet of the schematic.",
        "analysis/33_rf_chain/build_stages.py, level_plan.py; stages.csv, levels.csv, level_plan.json")]
    block_diagram(C.BUILD / "m_calc_stages.png", [
        ("Inputs", [f"VCO U10 {C.ST['vco']['out_level_dbm']} dBm typical ({C.ST['vco']['out_level_min_dbm']} minimum, maximum unpublished)",
                    f"PA U14 gain {C.ST['pa']['gain_db']} dB ({C.ST['pa']['gain_min_db']} to {C.ST['pa']['gain_max_db']}); vendor file {C.ST['pa']['vendor_gain_db']} dB",
                    f"Pad U12 {C.ST['pad_tx']['gain_db']} dB ({C.ST['pad_tx']['gain_min_db']} to {C.ST['pad_tx']['gain_max_db']}); LO pad U3 {C.ST['pad_lo']['gain_db']} dB",
                    f"Splitter arm {F['split_typ']} dB (bound {F['split_tx_lo']} to {F['split_tx_hi']}); Z1 coupled {F['z1_cpl_stage']} dB"]),
        ("Calculation", ["Level out = level in + gain, node by node, for each corner",
                         "Margin = input 1 dB point (or maximum input) - level in; Meets at 3 dB or more",
                         "Noise: Friis over the receive stages (method 4 adds the mixer's both sidebands)",
                         "LO = PA output + Z1 coupled port + route and vias + pad + balun + DC blocks"]),
        ("Values used", [f"TX at the SMA (level model): {F['lp_tx_typ']} dBm typical, {F['lp_tx_low']} to {F['lp_tx_high']} dBm at the corners",
                         f"LO at the mixer: {F['lo_typ']} dBm typical, {F['lo_low_local']} to {F['lo_high_cold']} dBm over the cases; {F['lo_worst']} to {F['lo_bound_high_cold']} dBm with the splitter bound (the top {F['lo_high_label']})",
                         f"PLL input: {F['rfin_typ']} dBm typical, {F['rfin_low_local']} to {F['rfin_high']} dBm over the cases; {F['rfin_worst']} to {F['rfin_bound_high']} dBm with the bound",
                         f"Limits: mixer LO {F['lo_min']} to +{F['lo_max']} dBm, PLL input {F['rfin_min']} to {F['rfin_max']} dBm"])])
    out.append(fig_slide(t, "Stage table: the calculation", "m_calc_stages.png", [
        "Every input is a row of the stage table with its datasheet page and condition; the corners are read from its minimum and maximum columns, never typed in the model."],
        "analysis/33_rf_chain/stages.csv (gain_min_db, gain_max_db, minmax_src); level_plan.json"))
    chart_levels(C)
    out.append(fig_slide(t, "Stage table: the level at every node and corner", "m_levels.png", [
        f"The datasheet corners at 25 C span about {float(F['lp_tx_high']) - float(F['lp_tx_low']):.0f} dB at the SMA; the splitter bound widens it further. The LO's lower edge is under the mixer minimum (item on slide {pos['lo']}); TX power is the item on slide {pos['tx']}."],
        "analysis/33_rf_chain/levels.csv (scenarios tx_*, lo_pa_on_*)", width=12.0))
    out.append(steps(t, "Stage table: how to run it and view the results", [
        {"head": "Rebuild the stage table and the levels", "cmd": "./run --native python3 analysis/33_rf_chain/run.py --from build_stages",
         "why": "build_stages.py reads the netlist, the datasheet constants and the vendor files; level_plan.py the table; iterated with passives.py to a fixed point. Writes stages.csv, levels.csv, level_plan.json."},
        {"head": "View the results", "cmd": f"{RUN}/level_plan.py --show",
         "why": "Prints every scenario's node table; levels.csv opens in a spreadsheet (one row per scenario and stage, margins negative past the point)."},
        {"head": "Check the headline", "cmd": f"{TEST} -k \"corners or bounds\"",
         "why": "Minimum, typical and maximum against the datasheet pages and a nodal second method; tests/test_level_plan.py works the cascade, the LO and the PLL input by hand."}],
        "analysis/33_rf_chain/README.md; tests/test_rf_chain.py; tests/test_level_plan.py"))
    return out


def group_splitter(C, pos):
    t = tag(2)
    F, sp = C.F, C.SPJ
    inp = sp["inputs"]
    out = [what(t, "Splitter: what was done", [
        ["Question", "The PLL arm of the resistive splitter ends at a pin of unknown impedance: how far can that move the TX arm and the level at the PLL input?"],
        ["Method", "A complex nodal solve of the three-resistor star with a reflection at each port, every phase in 15 degree steps; the extremes over all phases and magnitudes (splitter.py)."],
        ["Parts included", "VCO U10, the star R9, R11, R12 (16.9 ohm each), the PLL arm C11 to U1, the TX arm to the pad U12 and the PA U14 (boxed)."],
        ["Inputs", f"Any passive load at the PLL pin (|Gamma| up to {inp['gamma_load']:g}; the datasheet gives no input impedance); pad VSWR and PA S11 (|Gamma| {inp['gamma_tx']:.2f}); VCO return loss (|Gamma| {inp['gamma_vco']:.2f}); 1 % resistors."],
        ["Conditions", "Each reflection alone, then all together at their worst phases; the option of a 51 ohm shunt at the pin for pin impedances from 0 to 500 ohm."],
        ["Limits of the model", "Lumped resistors, no pad parasitics; the PLL level is a generator level referred to 50 ohm, as the datasheet states its limits."]],
        "m_sch_m2.png", "The splitter and the PLL arm on the TX sheet.",
        "analysis/33_rf_chain/splitter.py; splitter.json, splitter_cases.csv")]
    block_diagram(C.BUILD / "m_calc_splitter.png", [
        ("Inputs", [f"Arms {', '.join(f'{a:g}' for a in inp['arms_ohm'])} ohm, 1 % tolerance", f"PLL pin: |Gamma| <= {inp['gamma_load']:g}, any phase",
                    f"TX arm |Gamma| {inp['gamma_tx']:.2f} (pad VSWR 1.7 max, PA S11 {inp['pa_s11_db']:.1f} dB)", f"VCO |Gamma| {inp['gamma_vco']:.2f} (6 dB return loss)"]),
        ("Calculation", ["Nodal solve of the star, 50 ohm generator at the VCO, each port terminated by its reflection",
                         "TX arm gain = the incident wave toward the pad, |b2|^2: the pad's and PA's 50 ohm gains already hold their own mismatch",
                         "PLL level = the generator level its arm delivers into 50 ohm",
                         "Scan magnitudes and phases; keep the minimum and maximum"]),
        ("Values used", [f"TX arm {F['split_tx_lo']} to {F['split_tx_hi']} dB (matched {F['split_typ']})", f"PLL arm {F['split_pll_lo']} to {F['split_pll_hi']} dB",
                         f"With a 51 ohm shunt and a pin of 100 ohm or more: TX arm spread {F['term_spread_100']} dB against {F['bare_spread_100']} dB bare",
                         f"The shunt costs {F['term_drive_db']} dB of PLL drive: input {F['rfin_term_typ']} dBm typical"])])
    out.append(fig_slide(t, "Splitter: the calculation", "m_calc_splitter.png", [
        "The solver is checked against modified nodal analysis and the closed form of an ideal star; the scan against a finer independent scan.",
        "The TX arm is the wave toward the pad, not the power the arm absorbs: a TX-arm reflection alone leaves it at the matched split (tested), so its mismatch is not counted twice."],
        "analysis/33_rf_chain/splitter.json (inputs, tx, pll, termination)"))
    chart_splitter(C)
    rows = [[f"{r['pin_min_ohm']:g}", r["termination"], f"{r['tx_min_db']:.1f} to {r['tx_max_db']:.1f}", f"{r['spread_db']:.1f}"]
            for r in sp["termination"] if r["pin_min_ohm"] in (0.0, 50.0, 100.0, 500.0)]
    write_csv(C.BUILD / "m_termination.csv", ["Pin impedance at least (ohm)", "Termination", "TX arm (dB)", "Spread (dB)"], rows)
    out.append(fig_slide(t, "Splitter: each reflection and all together", "m_splitter.png", [
        f"The PLL pin's reflection dominates the TX arm; together the arm spans {F['split_tx_lo']} to {F['split_tx_hi']} dB. What it does to TX, LO and the PLL input is the item on slide {pos['split']}."],
        "analysis/33_rf_chain/splitter.json (contributions)", width=12.0))
    out.append({"layout": "table", "title": "Splitter: the shunt termination option", "tag": t, "size": 12, "max_h": 4.0, "table": "m_termination.csv",
                "widths": [3.2, 3.0, 3.2, 3.0],
                "note": f"A 51 ohm shunt narrows the TX arm only when the pin is well above 50 ohm, and it takes {F['term_drive_db']} dB off the PLL drive (slide {pos['split']}).",
                "sources": "analysis/33_rf_chain/splitter.json (termination); splitter_cases.csv"})
    out.append(steps(t, "Splitter: how to run it and view the results", [
        {"head": "Rerun the splitter bound", "cmd": f"{RUN}/splitter.py",
         "why": "Writes splitter.json and splitter_cases.csv and prints the bound; then run.py --from build_stages carries it into the levels."},
        {"head": "What if the pin reflects less", "cmd": "./run --native python3 analysis/33_rf_chain/run.py --set gamma_load=0.5",
         "why": "Runs splitter.py alone in build/whatif/ and prints what changes beside the committed values; nothing committed is written."},
        {"head": "Check the headline", "cmd": f"{TEST} -k \"splitter or star or termination\"",
         "why": "The bound against an independent nodal solve and the closed form of an ideal star; the termination divider by hand."}],
        "analysis/33_rf_chain/README.md; tests/test_rf_chain.py"))
    return out


def group_coupler(C, pos):
    t = tag(3)
    F, cp = C.F, C.CPJ
    s = cp["cases"][cp["headline_case"]]["setup"]
    out = [what(t, "Coupler: what was done", [
        ["Question", "What do the printed coupler Z1 and the route to the mixer take from the PA output to the LO, and what does Z1 cost the TX power?"],
        ["Method", f"An openEMS field solve (FDTD) of Z1's copper as placed on the board, four ports, 4.5 to 7.5 GHz; five cases: bare at three mesh steps, and 15 and 30 um of mask."],
        ["Parts included", "Coupler Z1 between the PA U14 and the SMA U15, its coupled port to the LO pad U3 and its isolated port to the termination R17 (red)."],
        ["Inputs", f"Footprint copper from the board file; stackup JLC06161H-3313 ({s['substrate_mm']} mm prepreg, Er {s['substrate_er']}) of the impedance analysis; its line loss per mm and via loss for the route."],
        ["Conditions", f"Mesh {s['mesh_step_mm']} mm (0.18 and 0.09 mm for the spread); ports of the board's {s['track_mm']} mm track, port 1 driven; PML at the x ends, Mur elsewhere; -40 dB energy end criterion."],
        ["Limits of the model", "Zero-thickness lossless copper (line loss added after); ground pour, board edge and the SMA launch not modelled; no measurement exists (a network analyser on the first board settles it)."]],
        "m_board_z1.png", "Z1 and its neighbours on the board.",
        "analysis/33_rf_chain/coupler_geometry.py, coupler_sim.py, coupler.py; data/coupler_sim.json; coupler.json")]
    chart_coupler_geometry(C)
    out.append(fig_slide(t, "Coupler: the field-solve model, its ports and mesh", "m_coupler_geom.png", [
        f"Port 1 is the PA output (driven), port 2 the SMA, port 3 the coupled pad toward the LO pad U3, port 4 the isolated pad at R17; each port is a {s['track_mm']} mm microstrip of the board.",
        f"{s['cells'][0]} x {s['cells'][1]} x {s['cells'][2]} cells; the domain floor is the layer-2 plane, which covers all of the coupler."],
        "analysis/33_rf_chain/data/coupler_geometry.json; coupler.json (cases.*.setup)", width=12.0))
    chart_coupler_curves(C)
    rows = []
    for case in ("bare", "bare_coarse", "bare_fine", "mask_thin", "mask_thick"):
        sp = cp["cases"][case]["spots"]["5.80"]
        # directivity to whole dB: its mesh spread is over 1 dB (coupler.json uncertainty.mesh_spread_directivity_db_5p8)
        rows.append([case.replace("_", " "), f"{cp['cases'][case]['setup']['mesh_step_mm']:g}", d1(sp["coupling_db"]), f"{sp['directivity_db']:.0f}",
                     f"{sp['through_loss_db']:.2f}"])
    write_csv(C.BUILD / "m_coupler.csv", ["Case", "Mesh (mm)", "Coupling at 5.8 GHz (dB)", "Directivity (dB)", "Through loss with line (dB)"], rows)
    out.append(fig_slide(t, "Coupler: coupling against frequency, every case", "m_coupler_s.png", [
        f"Bare (as built: the board opens the mask over Z1) {F['z1_cpl']} dB at 5.8 GHz, {F['z1_band_lo']} to {F['z1_band_hi']} dB over the band, {F['z1_mesh']} dB of mesh spread; under mask {F['z1_mask_thick']} dB. The LO result is the item on slide {pos['lo']}."],
        "analysis/33_rf_chain/data/coupler_sim.json (s31); coupler.json (cases, uncertainty)", width=12.0))
    out.append({"layout": "table", "title": "Coupler: the five field-solve cases at 5.8 GHz", "tag": t, "size": 12, "max_h": 3.6, "table": "m_coupler.csv",
                "widths": [2.6, 1.8, 2.9, 2.4, 2.9],
                "note": f"The coupled power reaches the LO pad {F['z1_drop']} dB below the PA output (coupling with its line loss, then {F['lo_route']} dB of route and vias).",
                "sources": "analysis/33_rf_chain/coupler.json (cases.*.spots, lo_path, lo_drop_from_pa_output_db)"})
    out.append(steps(t, "Coupler: how to run it and view the results", [
        {"head": "Read the board, then run the field solve", "cmd": "./run --sim-batch python3 analysis/33_rf_chain/coupler_sim.py",
         "why": "After coupler_geometry.py (./run --native). At most 4 jobs in parallel, each case cached by its geometry, mask, frequencies and mesh; writes data/coupler_sim.json and sim/coupler_<case>.xml (open in AppCSXCAD)."},
        {"head": "Reduce and view", "cmd": f"{RUN}/coupler.py --show",
         "why": "Writes coupler.json: coupling, directivity and through loss at 5.6, 5.8 and 5.9 GHz per case, the line and route loss; --set case=mask_thick is the what-if of a closed mask."},
        {"head": "Check the headline", "cmd": f"{TEST} -k \"coupler or quarter_wave or lo_route\"",
         "why": "Power conservation, the quarter-wave law against a closed form, the ideal through loss, the line loss and the route by a second method."}],
        "analysis/33_rf_chain/README.md; tests/test_rf_chain.py; friday result ana-03 (the recorded run)"))
    return out


def group_receive(C, pos):
    t = tag(4)
    F, rx = C.F, C.RXJ
    typ = rx["paths"]["rx_p1"]["typ"]
    out = [what(t, "Receive path: what was done", [
        ["Question", "What gain and noise figure does the receive path have to the mixer output, and where does the mixer sit with its outputs biased through 49.9 ohm?"],
        ["Method", "A cascade of the datasheet figures per case, the front-end noise at both sidebands of the mixer, the mixer's DC point by Ohm's law and its Thevenin source (rx_path.py)."],
        ["Parts included", "Antenna port and 0.5 pF shunt C48, LNA U11, gain block U9 (boxed here), RF balun U27, mixer U29, its VSET resistor R49 and the pull-ups R51 to R54; chain 2 is the same."],
        ["Inputs", "Datasheet curves of the gain block (supply and temperature) and the mixer (VSET, temperature), each with its page; the 3.0 V and 5 V rails of the power analysis."],
        ["Conditions", f"Typical; low and high over the sheets' minimum and maximum and {F['t_cold']} to {F['t_hot']} C; the same at the local temperature clamped at the rating; mixer VSET over the plotted 2 to 5 V."],
        ["Limits of the model", f"Mixer figures are bounds from curves (outputs under 4.75 V, VSET unknown) at LO {F['rx_lo_assumed']} dBm: unspecified at the worst-case LO, "
                                f"{F['lo_worst']} dBm ({F['rx_lo_worst_nb']} without the bound; slide {pos['lo']})."]],
        "m_sch_m4.png", "The receive front end on receive sheet 1.",
        "analysis/33_rf_chain/rx_path.py, rxdata.py; rx_path.json")]
    block_diagram(C.BUILD / "m_calc_rx.png", [
        ("Inputs", [f"Front end (LNA, gain block, balun, DC blocks): gain {typ['g_pre_db']:.1f} dB, noise figure {typ['nf_fe_db']:.1f} dB typical",
                    f"Mixer core gain {typ['g_core_db']:.1f} dB, single-sideband noise figure {typ['nf_core_ssb_db']:.1f} dB (VSET 4.8 V, LO {F['rx_lo_assumed']} dBm, 25 C)",
                    f"Pull-ups {rx['dc']['r_pull_ohm']:g} ohm to 5VF ({rx['dc']['pin_5vf_v']['min']:.2f} to {rx['dc']['pin_5vf_v']['max']:.2f} V); {rx['dc']['leg_current_ma']:g} mA per leg",
                    "Gain-block supply 2.93 to 3.06 V at the pin"]),
        ("Equations", ["Gain = front end + mixer core", "F = 2 F(front end) + (F(mixer) - 2) / G(front end): the image sideband's front-end noise counts too",
                       "Output DC = 5VF - leg current x (pull-up parallel with the mixer's 100 ohm)", "Thevenin source = pull-ups parallel with the mixer's output resistance"]),
        ("Values used", [f"Gain to the mixer output {F['rx_gain_typ']} dB typical, {F['rx_gain_lo']} to {F['rx_gain_hi']} dB",
                         f"Noise figure {F['rx_nf_typ']} dB typical ({F['rx_nf_single']} dB counted once), up to {F['rx_nf_hi']} dB",
                         f"Output DC {F['mix_dc_typ']} V typical against {F['mix_dc_min']} V minimum",
                         f"Thevenin {F['thev_ohm']} ohm differential"])])
    out.append(fig_slide(t, "Receive path: the calculation", "m_calc_rx.png", [
        "The both-sideband formula is checked against a direct noise count in the test; the DC point is Ohm's law on the netlist values."],
        "analysis/33_rf_chain/rx_path.json (paths, dc, thevenin)"))
    chart_rx(C)
    out.append(fig_slide(t, "Receive path: gain and noise figure in every case", "m_rx.png", [
        f"Counting the image sideband's front-end noise adds {F['rx_bsb_add']} dB typical; the mixer's bias is the item on slide {pos['mixer']}.",
        f"Every case takes the mixer at LO {F['rx_lo_assumed']} dBm (its datasheet): valid for an LO within {F['lo_min']} to +{F['lo_max']} dBm, unspecified at the worst-case LO of slide {pos['lo']}."],
        "analysis/33_rf_chain/rx_path.json (paths.rx_p1)", width=12.0))
    out.append(steps(t, "Receive path: how to run it and view the results", [
        {"head": "Rerun the receive model", "cmd": f"{RUN}/rx_path.py --show",
         "why": "Writes rx_path.json and rx_path.csv; the handover block is what the IF analysis and the phase-noise analysis read."},
        {"head": "What if VSET is measured", "cmd": "./run --native python3 analysis/33_rf_chain/run.py --set vset=3.5",
         "why": "Runs rx_path.py and overload.py alone in build/whatif/ with the mixer at VSET 3.5 V and prints what changes."},
        {"head": "Check the headline", "cmd": f"{TEST} -k \"sidebands or dc_point or thevenin\"",
         "why": "Both-sideband noise by a direct count, the DC point by Ohm's law, the Thevenin source by hand, the mixer bounds against the sheet's curves."}],
        "analysis/33_rf_chain/README.md; tests/test_rf_chain.py"))
    return out


def group_overload(C, pos):
    t = tag(5)
    F, ov = C.F, C.OVJ
    out = [what(t, "Overload: what was done", [
        ["Question", "Which receive stage compresses first on the TX leakage, what TX-to-RX isolation keeps a 3 dB margin, and what protects the antenna ports?"],
        ["Method", "The TX power at the SMA less the isolation, carried through the receive gains to each stage's input 1 dB point and absolute maximum; ESD as what-ifs on the standard network (overload.py)."],
        ["Parts included", "The antenna ports P1, P2 (receive) and U15 (TX), LNAs U11 and U16, gain blocks U9 and U13, baluns, mixer U29 (red on the board)."],
        ["Inputs", f"TX power per case (method 6); isolation {F['iso_placeholder']} dB, the target set's placeholder; 1 dB points over supply and temperature; ESD ratings and the netlist of each port."],
        ["Conditions", "Typical; worst with the highest TX power and the lowest 1 dB points over 0 to 70 C; the same at the local temperature clamp."],
        ["Limits of the model", f"Small-signal levels: once a stage compresses the levels after it are overstated; the isolation, the PA's off-state gain and the leakage delay are not on the board. TX is the maxima at {F['ov_tx_max_t']} C with the splitter bound: the PA is then past its 1 dB point and is taken at its typical 1 dB output point ({F['ov_pa_out_high']} dBm); its saturated power is unpublished, so the worst case is a lower bound."]],
        "m_board_ports.png", "The antenna ports and the parts behind them on the board.",
        "analysis/33_rf_chain/overload.py, overdata.py; overload.json")]
    block_diagram(C.BUILD / "m_calc_overload.png", [
        ("Inputs", [f"TX at the SMA: {F['tx_min25']} / {F['tx_typ']} / {F['ov_tx_high']} dBm (low / typical / high)",
                    f"Isolation {F['iso_placeholder']} dB (placeholder)", f"Gain block input 1 dB point down to {F['u9_ip1_worst']} dBm (3.06 V, 0 to 70 C)",
                    f"LNA absolute maximum +{F['lna_absmax']} dBm"]),
        ("Equations", ["Leak at the port = TX - isolation", "Level at a stage = leak + gain before it", "Margin = input 1 dB point - level",
                       "Isolation for the margin = TX - (1 dB point - gain before) + 3 dB"]),
        ("Values used", [f"Leak at the port {F['leak_typ']} dBm typical, {F['leak_high']} dBm worst", f"U9 margin {F['u9_m_typ']} dB typical, {F['u9_m_worst']} dB worst",
                         f"Isolation for 3 dB: {F['iso_typ']} dB typical, {F['iso_worst']} dB worst ({F['iso_derived']} dB with the mixer's derived 1 dB point)",
                         f"LNA maximum reached at {F['att_absmax']} dB of attenuation"])])
    out.append(fig_slide(t, "Overload: the calculation", "m_calc_overload.png", [
        "The typical margin and isolation are worked by hand in the test; the worst case takes the lowest 1 dB point over the gain block's curves."],
        "analysis/33_rf_chain/overload.json (isolation, rx, rules)"))
    chart_overload(C)
    out.append(fig_slide(t, "Overload: margin of each stage to compression", "m_overload.png", [
        f"The gain block U9 compresses first; at the worst case its margin is {F['u9_m_worst']} dB, past its 1 dB point (item on slide {pos['overload']}). Stages after a compressing one show a small-signal level that is overstated."],
        "analysis/33_rf_chain/overload.json (rx.rx_p1)", width=12.0))
    out.append(steps(t, "Overload: how to run it and view the results", [
        {"head": "Rerun the overload model", "cmd": f"{RUN}/overload.py --show",
         "why": "Writes overload.json and overload.csv; the handover block carries the leakage level and delay with their bounds."},
        {"head": f"What if the antennas give {int(F['iso_worst']) + 1} dB", "cmd": f"./run --native python3 analysis/33_rf_chain/run.py --set tx_rx_isolation_db={int(F['iso_worst']) + 1}",
         "why": "Runs level_plan.py and overload.py alone in build/whatif/ and prints each margin beside the committed one."},
        {"head": "Check the headline", "cmd": f"{TEST} -k \"leakage or isolation or esd\"",
         "why": "The typical margin and isolation by hand, the worst-case 1 dB point from the curves, the LNA rule, the ESD network, the shunt options."}],
        "analysis/33_rf_chain/README.md; tests/test_rf_chain.py"))
    return out


def group_tx(C, pos):
    t = tag(6)
    F, tx = C.F, C.TXJ
    c = tx["cases"]
    out = [what(t, "TX: what was done", [
        ["Question", f"What power reaches the TX SMA, with its uncertainty and over temperature, against the {F['tx_req']} dBm requirement; what harmonics leave; is the PA fed as Qorvo feeds it?"],
        ["Method", "The cascade VCO to SMA in six cases with the PA's and VCO's temperature curves; the source disagreements in quadrature; a harmonic ceiling through the published roll-off; the netlist against both evaluation schematics (tx.py)."],
        ["Parts included", "Pad U12, DC block C300, PA U14 with its pin-9 network C306, C307, R305 and supply FB4, R302, coupler Z1, SMA U15 (boxed); VCO and splitter as in method 1."],
        ["Inputs", "Stage table; PA gain against temperature (p5) and VCO power against temperature (p2), read from graphs; VCO harmonics (p1); Qorvo evaluation schematics; the netlist."],
        ["Conditions", f"Typical at 25 C; minimum and maximum at 25 C; minima at {F['t_hot']} C; minima at the local temperature clamped at {F['tx_clamp']} C; maxima at {F['t_cold']} C."],
        ["Limits of the model", f"The PA's harmonics and its gain above 7.8 GHz are unpublished; the curves end at {F['tx_clamp']} C; the effect of the open pin 9 cannot be given from the sheets."]],
        "m_sch_m6.png", "The PA, its supply and pin-9 network, Z1 and the SMA on the TX sheet.",
        "analysis/33_rf_chain/tx.py, txdata.py; tx.json")]
    block_diagram(C.BUILD / "m_calc_tx.png", [
        ("Inputs", [f"VCO {c['typ']['vco_dbm']:g} dBm typical ({c['min_25']['vco_dbm']:g} minimum; {c['temp_low']['vco_dbm']:g} hot)",
                    f"PA gain {c['typ']['pa_gain_db']:g} dB typical, {c['min_25']['pa_gain_db']:g} to {c['max_25']['pa_gain_db']:g}; {c['temp_low']['pa_gain_db']:g} dB at {F['tx_clamp']} C",
                    f"Splitter {c['typ']['split_db']:.2f} dB, pad {c['typ']['pad_db']:g} dB, DC block {c['typ']['dcblock_db']:g} dB, Z1 through {c['typ']['coupler_db']:g} dB",
                    "Sources that disagree: PA table, graph and vendor file; coupler assumed and simulated"]),
        ("Equations", ["SMA = VCO + splitter + pad + DC block + PA gain + Z1 through", "PA past its 1 dB input point: the linear level is overstated; judged on the PA's 1 dB output power, a floor (exact level unsettled)",
                       "Uncertainty = root sum of squares of the disagreements", "Harmonic ceiling = VCO harmonic + passives (lossless) + PA gain at the curve's end + its reading error"]),
        ("Values used", [f"Typical {F['tx_typ']} dBm +-{F['tx_unc']} dB; requirement {F['tx_req']} dBm", f"Minimum at 25 C {F['tx_min25']} dBm; hot {F['tx_tol_low']} and {F['tx_temp_low']} dBm; with the splitter bound {F['tx_worst']} dBm",
                         f"Maximum {F['tx_tol_high']} dBm ({F['tx_max_w']} W) at {F['t_cold']} C; with the bound {F['tx_bound_high_lin']} dBm linear, the PA compresses first: at least {F['tx_at_pa_p1db_lo']} dBm ({F['tx_at_pa_p1db_lo']} to {F['tx_at_pa_p1db_hi']} at its 1 dB point)",
                         f"Harmonic ceiling {F['h2_dbc']} dBc (2 f0), {F['h3_dbc']} dBc (3 f0)"])])
    out.append(fig_slide(t, "TX: the calculation", "m_calc_tx.png", [
        "The cascade, the hot case, the quadrature and the harmonic ceiling are each worked by hand in the test."],
        "analysis/33_rf_chain/tx.json (cases, uncertainty, harmonics)"))
    chart_harmonics(C)
    out.append(fig_slide(t, "TX: harmonics at the SMA from the VCO", "m_harmonics.png", [
        f"Through the PA's published roll-off the VCO's harmonics stay under {F['h2_dbc']} dBc; the power against the requirement is the item on slide {pos['tx']}, the harmonics on slide {pos['harm']}."],
        "analysis/33_rf_chain/tx.json (harmonics, filter)", width=12.0))
    out.append(steps(t, "TX: how to run it and view the results", [
        {"head": "Rerun the TX model", "cmd": f"{RUN}/tx.py --show",
         "why": "Writes tx.json and tx.csv: power per case, the uncertainty, harmonics, filter needs and the pin-9 check against the netlist."},
        {"head": "What if a 1 dB filter is added", "cmd": "./run --native python3 analysis/33_rf_chain/run.py --set filter_loss_db=1",
         "why": "Runs tx.py alone in build/whatif/ and prints the SMA power in every case beside the committed one."},
        {"head": "Check the headline", "cmd": f"{TEST} -k \"tx_power or hot_case or harmonic\"",
         "why": "The cascade and the hot case by hand, the quadrature, the harmonic ceiling and its limiting case, the pin-9 net."}],
        "analysis/33_rf_chain/README.md; tests/test_rf_chain.py"))
    return out


def build(C, pos):
    """The slides of the Methods section, divider first. Writes the pictures, charts and tables into C.BUILD."""
    pics = make_pictures(C)
    slides = [{"layout": "bullet", "title": "Methods", "bullets": [
        "One group per evaluation: what was done and with which parts, the model, the results, and how to run it."]}]
    slides += group_stage_table(C, pos)
    slides += group_splitter(C, pos)
    slides += group_coupler(C, pos)
    slides += group_receive(C, pos)
    slides += group_overload(C, pos)
    slides += group_tx(C, pos)
    return slides, pics
