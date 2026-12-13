"""The method pictures of the RF chain deck (ana-03 step 7, cut down in ana-13 step 3): charts, calculation diagrams and small tables.

Called by figures.py (`draw(C)`: C is the namespace of figures.py with the stored model results) after the models have run: nothing
here computes a result of the analysis. The slides that show these files are laid out by tools/deckkit.py from review.yaml (the
evaluations, in the order of docs/design-review-decks.md); this module draws only what the builder cannot: the block diagrams show
each calculation with the values the model used (read from the committed JSON and CSV files, never typed in), and the charts are
the method view of an evaluation (corners, sweeps, field-solve curves). The schematic crops and board pictures of the six
evaluations are drawn by the builder from review.yaml; SCH below holds the crops of the passives writeup (writeup.md).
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


def _power_methods():
    """block_diagram of analysis/31_power/methods.py, loaded under its own name (both folders have a methods.py)."""
    spec = importlib.util.spec_from_file_location("power_methods", REPO / "analysis" / "31_power" / "methods.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


block_diagram = _power_methods().block_diagram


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


def d1(x):
    return f"{float(x):.1f}"


# ===================================================================================== pictures of the passives writeup
SCH = {
    # the parts the six LTspice benches of passives.py stand for (sim/passives.asc), by the sheet they are on
    "p1": ("tx", ["R9", "R11", "R12", "U12", "C300", "U3", "C11"],
           "TX sheet, boxed: splitter R9 R11 R12 (bench split), pad U12 (pad3), C300 and C11 (dc10), LO pad U3 (pad6)"),
    "p2": ("rx1", ["C48", "L1", "L2", "C46", "C42"],
           "Receive sheet 1, boxed: C48 (bench sh05), L1 (chk99), L2 (ind06), C46 and C42 (dc18)"),
    "p3": ("mixer", ["C109", "C110", "C111", "C112"],
           "Mixer sheet, boxed: the 10 pF DC blocks C109 to C112 (bench dc10)"),
}


def make_pictures(C):
    import pictures as pic
    sch = C.REPO / "kicad" / "fmcw3.kicad_sch"
    cache = C.BUILD / "geom" / "pdf_2rx"
    for key, (_sheet, refs, title) in SCH.items():
        pic.sch_crop(sch, refs, C.BUILD / f"m_sch_{key}.png", cache, title=title)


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


# ===================================================================================== the calculation diagrams and small tables
def diagram_stage_table(C):
    F = C.F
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
    chart_levels(C)


def diagram_splitter(C):
    F, sp = C.F, C.SPJ
    inp = sp["inputs"]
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
    chart_splitter(C)
    rows = [[f"{r['pin_min_ohm']:g}", r["termination"], f"{r['tx_min_db']:.1f} to {r['tx_max_db']:.1f}", f"{r['spread_db']:.1f}"]
            for r in sp["termination"] if r["pin_min_ohm"] in (0.0, 50.0, 100.0, 500.0)]
    write_csv(C.BUILD / "m_termination.csv", ["Pin impedance at least (ohm)", "Termination", "TX arm (dB)", "Spread (dB)"], rows)


def diagram_coupler(C):
    cp = C.CPJ
    chart_coupler_geometry(C)
    chart_coupler_curves(C)
    rows = []
    for case in ("bare", "bare_coarse", "bare_fine", "mask_thin", "mask_thick"):
        sp = cp["cases"][case]["spots"]["5.80"]
        # directivity to whole dB: its mesh spread is over 1 dB (coupler.json uncertainty.mesh_spread_directivity_db_5p8)
        rows.append([case.replace("_", " "), f"{cp['cases'][case]['setup']['mesh_step_mm']:g}", d1(sp["coupling_db"]), f"{sp['directivity_db']:.0f}",
                     f"{sp['through_loss_db']:.2f}"])
    write_csv(C.BUILD / "m_coupler.csv", ["Case", "Mesh (mm)", "Coupling at 5.8 GHz (dB)", "Directivity (dB)", "Through loss with line (dB)"], rows)


def diagram_receive(C):
    F, rx = C.F, C.RXJ
    typ = rx["paths"]["rx_p1"]["typ"]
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
    chart_rx(C)


def diagram_overload(C):
    F = C.F
    block_diagram(C.BUILD / "m_calc_overload.png", [
        ("Inputs", [f"TX at the SMA: {F['tx_min25']} / {F['tx_typ']} / {F['ov_tx_high']} dBm (low / typical / high)",
                    f"Isolation {F['iso_placeholder']} dB (placeholder)", f"Gain block input 1 dB point down to {F['u9_ip1_worst']} dBm (3.06 V, 0 to 70 C)",
                    f"LNA absolute maximum +{F['lna_absmax']} dBm"]),
        ("Equations", ["Leak at the port = TX - isolation", "Level at a stage = leak + gain before it", "Margin = input 1 dB point - level",
                       "Isolation for the margin = TX - (1 dB point - gain before) + 3 dB"]),
        ("Values used", [f"Leak at the port {F['leak_typ']} dBm typical, {F['leak_high']} dBm worst", f"U9 margin {F['u9_m_typ']} dB typical, {F['u9_m_worst']} dB worst",
                         f"Isolation for 3 dB: {F['iso_typ']} dB typical, {F['iso_worst']} dB worst ({F['iso_derived']} dB with the mixer's derived 1 dB point)",
                         f"LNA maximum reached at {F['att_absmax']} dB of attenuation"])])
    chart_overload(C)


def diagram_tx(C):
    F, tx = C.F, C.TXJ
    c = tx["cases"]
    block_diagram(C.BUILD / "m_calc_tx.png", [
        ("Inputs", [f"VCO {c['typ']['vco_dbm']:g} dBm typical ({c['min_25']['vco_dbm']:g} minimum; {c['temp_low']['vco_dbm']:g} hot)",
                    f"PA gain {c['typ']['pa_gain_db']:g} dB typical, {c['min_25']['pa_gain_db']:g} to {c['max_25']['pa_gain_db']:g}; {c['temp_low']['pa_gain_db']:g} dB at {F['tx_clamp']} C",
                    f"Splitter {c['typ']['split_db']:.2f} dB, pad {c['typ']['pad_db']:g} dB, DC block {c['typ']['dcblock_db']:g} dB, Z1 through {c['typ']['coupler_db']:g} dB",
                    "Sources that disagree: PA table, graph and vendor file; coupler assumed and simulated"]),
        ("Equations", ["SMA = VCO + splitter + pad + DC block + PA gain + Z1 through", "PA past its 1 dB input point: the linear level is overstated; judged on the PA's 1 dB output power, a floor (exact level unsettled)",
                       "Uncertainty of the typical (network) = half spreads over the uncertain typicals in quadrature, plus the table gain one-sided", "Harmonic ceiling = VCO harmonic + passives (lossless) + PA gain at the curve's end + its reading error"]),
        ("Values used", [f"Typical {F['tx_typ']} dBm +-{F['tx_unc']} dB (up to {F['tx_unc_table']} dB higher on the table gain); requirement {F['tx_req']} dBm", f"Minimum at 25 C {F['tx_min25']} dBm; hot {F['tx_tol_low']} and {F['tx_temp_low']} dBm; with the splitter bound {F['tx_worst']} dBm",
                         f"Maximum {F['tx_tol_high']} dBm ({F['tx_max_w']} W) at {F['t_cold']} C; with the bound {F['tx_bound_high_lin']} dBm linear, the PA compresses first: at least {F['tx_at_pa_p1db_lo']} dBm ({F['tx_at_pa_p1db_lo']} to {F['tx_at_pa_p1db_hi']} at its 1 dB point)",
                         f"Harmonic ceiling {F['h2_dbc']} dBc (2 f0), {F['h3_dbc']} dBc (3 f0)"])])
    chart_harmonics(C)


def draw(C):
    """Every picture, chart, diagram and small table the deck's Methods section shows, written into C.BUILD."""
    make_pictures(C)
    for fn in (diagram_stage_table, diagram_splitter, diagram_coupler, diagram_receive, diagram_overload, diagram_tx):
        fn(C)
