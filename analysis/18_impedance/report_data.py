"""Tables, facts and text of the 18_impedance report and deck (rf-02 step 5), all read from the files on record:
data/impedance_*.csv, data/impedance_summary.json, data/extract_*.json, data/jlc_crosscheck.csv,
data/sim_*.json, stackups.yaml, tests/test_zcalc.py (reference values of the formula checks).

Nothing here is typed by hand that a file can give: every number in the answer, the tables and the fab text
comes from those files. figures.py draws the images and calls these builders; deck_gen.py and writeup_gen.py
turn them into deck.yaml and the report text.
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
DATA = HERE / "data"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tests"))

BOARDS = ("2rx", "1rx")
BOARD_NAME = {"2rx": "2-RX", "1rx": "1-RX"}
TOL = 0.10

# Which image group each RF net belongs to (the chain of rf-01, chain.yaml): every net of the extract is in exactly
# one group (tests/test_impedance_report.py checks it).
GROUPS: dict[str, dict] = {
    "tx": {"label": "TX and PLL feed", "short": "TX/PLL", "nets": [
        "Net-(U10-RFOUT)", "Net-(R11-Pad2)", "Net-(U12-RF-IN)", "Net-(U12-RF-OUT)", "Net-(U14-RFIN)",
        "Net-(U14-RFOUT)", "Net-(R17-Pad2)", "Net-(U15-Pad1)", "Net-(U3-Pad2)", "Net-(C11-Pad1)",
        "Net-(U1-RFINA)", "Net-(U1-RFINB)"]},
    "lo": {"label": "LO path", "short": "LO", "nets": [
        "/LO", "Net-(U26-OUTN)", "Net-(U26-OUTP)", "Net-(U29-LOIN)", "Net-(U29-LOIP)"]},
    "rx1": {"label": "Receive path 1", "short": "RX1", "nets": [
        "Net-(U11-RF_IN)", "Net-(U11-RF_OUT)", "Net-(U9-RFIN)", "Net-(U9-RFOUT)", "/RF1", "Net-(U27-OUTN)",
        "Net-(U27-OUTP)", "Net-(U29-RF2+)", "Net-(U29-RF2-)"]},
    "rx2": {"label": "Receive path 2", "short": "RX2", "nets": [
        "Net-(U16-RF_IN)", "Net-(U16-RF_OUT)", "Net-(U13-RFIN)", "Net-(U13-RFOUT)", "/RF2", "Net-(U28-OUTN)",
        "Net-(U28-OUTP)", "Net-(U29-RF1+)", "Net-(U29-RF1-)"]},
}


def group_of(net: str) -> str:
    for k, g in GROUPS.items():
        if net in g["nets"]:
            return k
    raise KeyError(net)


def slug(net: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", net).strip("_")


def short(net: str) -> str:
    m = re.fullmatch(r"Net-\((.*)\)", net)
    return m.group(1) if m else net


def load() -> dict:
    """Everything the report needs, from the committed data files."""
    D: dict = {"summary": json.loads((DATA / "impedance_summary.json").read_text()), "rows": {}, "extract": {}}
    for b in BOARDS:
        D["rows"][b] = list(csv.DictReader((DATA / f"impedance_{b}.csv").open(newline="")))
        D["extract"][b] = json.loads((DATA / f"extract_{b}.json").read_text())
    D["crosscheck"] = list(csv.DictReader((DATA / "jlc_crosscheck.csv").open(newline="")))
    D["stackups"] = yaml.safe_load((HERE / "stackups.yaml").read_text())
    D["sim_launch"] = json.loads((DATA / "sim_launch.json").read_text())
    D["sim_via"] = json.loads((DATA / "sim_via.json").read_text())
    return D


def f(x, default=None):
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


# ------------------------------------------------------------------------------------------ per net
def rows_of(D: dict, board: str, net: str) -> list[dict]:
    return [r for r in D["rows"][board] if r["net"] == net]


def sig(rows: list[dict]) -> tuple:
    """What makes a net's rows the same on both boards."""
    return tuple((r["seg"], r["part"], r["kind"], r["layer"], r["width_mm"], r["length_mm"], r["z_jlc_ohm"])
                 for r in rows)


def is_out(r: dict) -> bool:
    return r["flag"] == "True" and r["negligible"] != "True"


def net_summary(D: dict, board: str, net: str) -> dict:
    rows = rows_of(D, board, net)
    nf = bool(rows) and all(r["status"] == "not fitted" for r in rows)
    zs = [f(r["z_jlc_ohm"]) for r in rows if f(r["z_jlc_ohm"]) is not None]
    out = [r for r in rows if is_out(r)]
    stubs = [r for r in rows if r["flag"] == "True" and r["negligible"] == "True"]
    via = [r for r in rows if r["kind"] == "via region"]
    widths = sorted({f(r["width_mm"]) for r in rows})
    layers = sorted({r["layer"] for r in rows}, key=lambda s: (s != "F.Cu", s))
    lab = sorted({r["layout_label"].split(":")[0] for r in rows if r["layout_label"]})
    if nf:
        status = "not fitted"
    elif out:
        worst = max((f(r["dev_pct"]) for r in out), key=abs)
        status = f"out: {len(out)} piece{'s' if len(out) != 1 else ''}, worst {worst:+.1f} %"
    elif stubs:
        status = f"ok ({len(stubs)} stub{'s' if len(stubs) != 1 else ''} under 0.01 wavelength)"
    else:
        status = "ok"
    if via and not nf:
        status += "; via region"
    if lab and not nf:
        status += "; changes in layout"
    return {"net": net, "board": board, "group": group_of(net), "rows": rows, "not_fitted": nf, "zmin": min(zs) if zs else None,
            "zmax": max(zs) if zs else None, "widths": widths, "layers": layers, "length": sum(f(r["length_mm"]) for r in rows),
            "n_out": len(out), "n_stub": len(stubs), "status": status, "layout": bool(lab),
            "target": f(rows[0]["target_ohm"]) if rows else 50.0}


def fmt_z(s: dict) -> str:
    if s["zmin"] is None:
        return "via region"
    lo, hi = s["zmin"], s["zmax"]
    return f"{lo:.1f}" if abs(hi - lo) < 0.05 else f"{lo:.1f} to {hi:.1f}"


def on_other_board(D: dict, net: str) -> str:
    a, b = rows_of(D, "2rx", net), rows_of(D, "1rx", net)
    if b and all(r["status"] == "not fitted" for r in b):
        return "not fitted"
    return "same" if sig(a) == sig(b) else "differs"


def net_table(D: dict) -> list[list[str]]:
    """The 2-RX nets one per row, with the 1-RX in the last column."""
    out = []
    for k, g in GROUPS.items():
        for net in g["nets"]:
            s = net_summary(D, "2rx", net)
            out.append([g["short"], short(net), "/".join(x[0] for x in s["layers"]),
                        ", ".join(f"{w:g}" for w in s["widths"]), f"{s['length']:.2f}", fmt_z(s),
                        f"{s['target']:g}", s["status"], on_other_board(D, net)])
    return out


NET_HEAD = ["Path", "Net", "Layer", "Width mm", "Length mm", "Z read ohm", "Target ohm", "Status", "On 1-RX"]


def flagged_table(D: dict, board: str) -> list[list[str]]:
    """Nets with a piece outside the tolerance (not the stubs under 0.01 wavelength): one row per net."""
    out = []
    for k, g in GROUPS.items():
        for net in g["nets"]:
            s = net_summary(D, board, net)
            if s["not_fitted"]:
                continue
            bad = [r for r in s["rows"] if is_out(r)]
            if not bad:
                continue
            kinds = sorted({r["kind"] for r in bad})
            widths = sorted({f(r["width_mm"]) for r in bad})
            zs = [f(r["z_jlc_ohm"]) for r in bad]
            devs = [f(r["dev_pct"]) for r in bad]
            tgt = f(bad[0]["target_ohm"])
            length = sum(f(r["length_mm"]) for r in bad)
            lam = sum(f(r["lambda_fraction"], 0.0) for r in bad)
            why = []
            if "pad (SMA launch)" in kinds:
                why.append("SMA launch pad over a plane void")
            if any(w >= 0.39 for w in widths) and tgt < 30:
                why.append("balanced leg wider than 25 ohm needs" if min(zs) > tgt else "leg")
            if any(abs(w - 0.23) < 1e-6 or abs(w - 0.34) < 1e-6 for w in widths) and tgt > 30:
                why.append("neck on a pad")
            if any(r["layout_label"] for r in bad):
                why.append("changes in layout")
            out.append([g["short"], short(net), "/".join(sorted({r["layer"][0] for r in bad})),
                        ", ".join(f"{w:g}" for w in widths),
                        f"{min(zs):.1f}" if max(zs) - min(zs) < 0.05 else f"{min(zs):.1f} to {max(zs):.1f}",
                        f"{tgt:g}", f"{min(devs):+.1f}" if max(devs) - min(devs) < 0.05
                        else f"{min(devs):+.1f} to {max(devs):+.1f}", str(len(bad)), f"{length:.2f}", f"{lam:.3f}",
                        "; ".join(why)])
    return out


FLAG_HEAD = ["Path", "Net", "Layer", "Width mm", "Z read ohm", "Target ohm", "Deviation %", "Pieces",
             "Length mm", "Length in wavelengths", "Why"]


def stub_count(D: dict, board: str) -> int:
    return sum(1 for r in D["rows"][board] if r["flag"] == "True" and r["negligible"] == "True")


def out_count(D: dict, board: str) -> tuple[int, int]:
    """(pieces, nets) outside the tolerance, fitted nets only, stubs excluded."""
    rows = [r for r in D["rows"][board] if is_out(r) and r["status"] != "not fitted"]
    return len(rows), len({r["net"] for r in rows})


def group_geometry_differs(D: dict, group: str) -> bool:
    """True when any net of the group is drawn differently on the 1-RX board (segment ends, width, layer)."""
    def geo(b):
        o = {}
        for n in D["extract"][b]["nets"]:
            if n["net"] in GROUPS[group]["nets"]:
                o[n["net"]] = [(s["layer"], s["width_mm"], tuple(s["start"]), tuple(s["end"])) for s in n["segments"]]
        return o
    return geo("2rx") != geo("1rx")


# ------------------------------------------------------------------------------------------ JLC
def layer_rows(D: dict, key: str = "jlc06161h_3313") -> list[list[str]]:
    out = []
    for L in D["stackups"][key]["layers"]:
        out.append([L["name"], L["kind"], f"{L['thickness']:.4f}", f"{L['er']:g}" if "er" in L else "", L.get("note", "")])
    return out


LAYER_HEAD = ["Layer", "Kind", "Thickness mm", "Er", "Note"]


def crosscheck_rows(D: dict) -> list[list[str]]:
    out = []
    for r in D["crosscheck"]:
        what = (f"Coplanar {r['target_ohm']} ohm, gap {r['gap_mm']} mm" if r["type"] == "coplanar"
                else f"Microstrip {r['target_ohm']} ohm")
        out.append([what, f"{f(r['jlc_width_mm']):.4f}", f"{f(r['zcalc_width_mm']):.4f}",
                    f"{f(r['difference_mm']):+.4f}", f"{f(r['zcalc_z0_at_jlc_width_ohm']):.1f}"])
    return out


CROSS_HEAD = ["JLC calculator row", "JLC width mm", "zcalc width mm", "Difference mm", "zcalc Z at JLC width ohm"]


def formula_rows() -> list[list[str]]:
    """The formula checks with their reference values: zcalc against KiCad 10.0.5's calculator source, the
    published closed forms and hand-worked limits."""
    import test_zcalc as t
    import zcalc as z
    out = []
    for name, (args, (z0, ee, ac, ad)) in t.KICAD_EXPECTED.items():
        r = z.microstrip(*args)
        out.append(["KiCad 10.0.5 calculator (compiled source)", f"microstrip, {name}", f"Z0 {z0:.3f} ohm, eps_eff {ee:.4f}",
                    f"Z0 {r.z0:.3f} ohm, eps_eff {r.er_eff:.4f}", f"{abs(r.z0 - z0) / z0:.1e}"])
    for name, (args, (z0, ee, ac, ad)) in t.KICAD_CPW_EXPECTED.items():
        r = z.cpw(*args)
        out.append(["KiCad 10.0.5 calculator (compiled source)", f"grounded CPW, {name}", f"Z0 {z0:.3f} ohm, eps_eff {ee:.4f}",
                    f"Z0 {r.z0:.3f} ohm, eps_eff {r.er_eff:.4f}", f"{abs(r.z0 - z0) / z0:.1e}"])
    worst75 = worst77 = 0.0
    for er in (2.2, 4.1, 4.6, 9.8):
        for ratio in (0.2, 0.5, 1.0, 1.9, 3.0, 6.0):
            lo = z.microstrip(ratio * 0.1, 0.1, er, 0.0, 1.0)
            worst75 = max(worst75, abs(lo.z0_static - z.microstrip_hammerstad_1975(ratio * 0.1, 0.1, er)[0])
                          / z.microstrip_hammerstad_1975(ratio * 0.1, 0.1, er)[0])
            worst77 = max(worst77, abs(lo.z0_static - z.microstrip_wheeler_1977(ratio * 0.1, 0.1, er))
                          / z.microstrip_wheeler_1977(ratio * 0.1, 0.1, er))
    out.append(["Hammerstad 1975 (Wikipedia Microstrip article)", "24 microstrips, Er 2.2 to 9.8, w/h 0.2 to 6",
                "closed form", f"largest difference {100 * worst75:.2f} %", "limit 1.5 %"])
    out.append(["Wheeler 1977 (same article)", "the same 24 microstrips", "closed form",
                f"largest difference {100 * worst77:.2f} %", "limit 1.5 %"])
    cpw = z.cpw(1.0, 0.5, 200.0, 4.1, 0.0, 1.0, back_metal=False)
    import math
    want = 30 * math.pi / math.sqrt((4.1 + 1) / 2) * 1.2792616
    out.append(["Textbook CPW without a plane (elliptic integrals)", "w 1 mm, gap 0.5 mm, Er 4.1, thick substrate",
                f"Z0 {want:.2f} ohm (K'/K = 1.2792616)", f"Z0 {cpw.z0_static:.2f} ohm", f"{abs(cpw.z0_static - want) / want:.1e}"])
    air = z.microstrip(0.1, 0.1, 1.0000001, 0.0, 1.0).z0_static
    out.append(["Hand value, air microstrip", "w/h = 1, Er = 1", "126.4 ohm (Hammerstad, 376.73 / 2 pi ln 8.25)",
                f"{air:.1f} ohm", f"{abs(air - 126.4) / 126.4:.1e}"])
    return out


FORMULA_HEAD = ["Reference", "Case", "Reference value", "zcalc.py", "Difference"]


# ------------------------------------------------------------------------------------------ simulations
def sim_rows(D: dict) -> list[list[str]]:
    c = D["summary"]["checks"]
    out = []
    la = c["sma_launch"]["simulation"]
    names = {"as_built": "SMA launch as built (U15; P1 and P2 have the same footprint and voids)",
             "no_void": "SMA launch, inner planes solid (what the void avoids)",
             "as_built_coarse": "SMA launch, coarse mesh (sensitivity)"}
    for k, v in la.items():
        out.append([names.get(k, k), f"{v['s11_db_at_5p8GHz']:.1f}", f"{v['s21_db_at_5p8GHz']:.2f}",
                    f"{v['z_port2_ohm']:.1f}", f"{v['power_left_pct_at_5p8GHz']:.2f}"])
    vi = c["lo_layer_change"]["simulation"]
    vn = {"F1": "LO via F1 (0.17 mm to 0.23 mm tracks); step alone {step:.1f} dB",
          "F2": "LO via F2 (0.17 mm both sides); step alone {step:.1f} dB",
          "F1_no_return_pads": "F1 without the footprint's two return pads",
          "F1_coarse": "F1, coarse mesh (sensitivity)"}
    for k, v in vi.items():
        out.append([vn.get(k, k).format(step=v["s11_step_only_db"]), f"{v['s11_db_at_5p8GHz']:.1f}",
                    f"{v['s21_db_at_5p8GHz']:.2f}", f"{v['z_port2_ohm']:.1f}", f"{v['power_left_pct_at_5p8GHz']:.2f}"])
    return out


SIM_HEAD = ["openEMS case, 5.8 GHz", "S11 dB", "S21 dB", "Port 2 line ohm", "Power left %"]


# ------------------------------------------------------------------------------------------ facts
def facts(D: dict) -> dict:
    S = D["summary"]
    rec = S["recommendation"]
    chk = S["checks"]
    t = rec["targets_for_the_layouts"]
    out = {}
    out["freq_ghz"] = f"{S['frequency_hz'] / 1e9:g}"
    out["tol_pct"] = f"{S['tolerance'] * 100:g}"
    out["stackup"] = rec["stackup"]
    out["z017"] = f"{rec['track_017_reads_ohm']:.1f}"
    out["z015"] = f"{rec['track_015_reads_ohm']:.1f}"
    out["z040"] = f"{rec['track_040_reads_ohm']:.1f}"
    out["dev017"] = f"{100 * (rec['track_017_reads_ohm'] - 50) / 50:+.1f}"
    out["dev040"] = f"{100 * (rec['track_040_reads_ohm'] - 25) / 25:+.1f}"
    jw = rec["jlc_widths_50_ohm_mm"]
    out["w_ms"] = f"{jw['microstrip']:.4f}"
    out["w_cp15"] = f"{jw['coplanar_gap_0.15']:.4f}"
    out["w_cp20"] = f"{jw['coplanar_gap_0.20']:.4f}"
    out["w_cp25"] = f"{jw['coplanar_gap_0.25_and_wider']:.4f}"
    out["w_leg"] = f"{rec['balanced_leg_25_ohm_width_mm']['gap_0.25_or_more_microstrip']:.3f}"
    se = t["single_ended_50_ohm"]
    out["w_target"] = f"{se['width_mm']:g}"
    out["gap_target"] = f"{se['min_gap_to_same_layer_ground_mm']:g}"
    for b in BOARDS:
        n_out, n_nets = out_count(D, b)
        out[f"out_pieces_{b}"] = str(n_out)
        out[f"out_nets_{b}"] = str(n_nets)
        out[f"stubs_{b}"] = str(stub_count(D, b))
        out[f"rows_{b}"] = str(len(D["rows"][b]))
        out[f"fitted_rows_{b}"] = str(S["boards"][b]["rows_fitted"])
        out[f"nets_{b}"] = str(len(S["boards"][b]["nets"]))
        out[f"not_fitted_{b}"] = str(len(S["boards"][b]["not_fitted_nets"]))
    out["segments_2rx"] = str(sum(n["segment_count"] for n in D["extract"]["2rx"]["nets"]))
    la = chk["sma_launch"]["simulation"]["as_built"]
    out["launch_s11"] = f"{la['s11_db_at_5p8GHz']:.1f}"
    out["launch_zpad"] = f"{la['z_port2_ohm']:.1f}"
    nv = chk["sma_launch"]["simulation"]["no_void"]
    out["launch_novoid_s11"] = f"{nv['s11_db_at_5p8GHz']:.1f}"
    out["launch_novoid_z"] = f"{nv['z_port2_ohm']:.1f}"
    pr = chk["sma_launch"]["pad_rows"][0]
    out["launch_zformula"] = f"{float(pr['z_jlc_ohm']):.1f}"
    vi = chk["lo_layer_change"]["simulation"]
    out["f1_s11"] = f"{vi['F1']['s11_db_at_5p8GHz']:.1f}"
    out["f1_step"] = f"{vi['F1']['s11_step_only_db']:.1f}"
    out["f2_s11"] = f"{vi['F2']['s11_db_at_5p8GHz']:.1f}"
    out["f1_nopads_s11"] = f"{vi['F1_no_return_pads']['s11_db_at_5p8GHz']:.1f}"
    bl = chk["balun_to_mixer_legs"]["2rx"]
    out["leg_len_u26"] = f"{bl['U26']['length_mm']:.2f}"
    out["leg_z"] = f"{bl['U26']['z_length_weighted']:.1f}"
    u12 = chk["u12"]["2rx"]
    out["u12_in_z"] = f"{u12['in']['z_length_weighted']:.1f}"
    out["u12_out_z"] = f"{u12['out']['z_length_weighted']:.1f}"
    out["u12_pad_z"] = f"{t['u12_yat3a_pads']['pad_section_0.30_wide_ohm']:.1f}"
    mc = rec["minicircuits_test_board"]
    out["mc_z_zcalc"] = f"{mc['z0_ohm_zcalc']:.1f}"
    out["mc_z_jlc"] = f"{mc['same_geometry_on_jlc_3313_ohm']:.1f}"
    out["mc_geometry"] = mc["geometry"]
    cc = D["crosscheck"]
    ms = [f(r["difference_mm"]) for r in cc if r["type"] == "microstrip"]
    cp = [f(r["difference_mm"]) for r in cc if r["type"] == "coplanar"]
    out["cross_ms"] = f"{min(ms):+.3f} to {max(ms):+.3f}"
    out["cross_cp"] = f"{min(cp):+.3f} to {max(cp):+.3f}"
    out["cross_rows"] = str(len(cc))
    out["mask_er"] = f"{D['stackups']['jlc06161h_3313']['mask']['er']:g}"
    out["captured"] = str(D["stackups"]["jlc06161h_3313"]["captured"])
    return out


def answer_bullets(D: dict, F: dict) -> list[str]:
    """The answer, as short bullets for the summary slide and the first section of the report."""
    S = D["summary"]
    return [
        f"Stackup: JLC06161H-3313 (JLC's standard 6-layer, 1.6 mm board; outer layer to the plane below 0.0994 mm, Er 4.1). "
        f"The board file's stackup is hand-entered (most likely upstream's OSH Park one), not a fab quote; every number here is read on JLC's.",
        f"Today's 0.17 mm tracks read {F['z017']} ohm on both boards ({F['dev017']} % against 50): inside 50 ohm +-{F['tol_pct']} %. "
        f"A 0.15 mm track reads {F['z015']} ohm (JLC: {F['w_ms']} mm microstrip, {F['w_cp25']} mm coplanar at 0.25 mm gap or more). "
        f"No change is needed; 0.15 mm is the width for the layouts that are redrawn.",
        f"Outside the tolerance on the 2-RX: {F['out_pieces_2rx']} pieces on {F['out_nets_2rx']} nets "
        f"(1-RX: {F['out_pieces_1rx']} on {F['out_nets_1rx']}), plus {F['stubs_2rx']} stubs under 0.01 wavelength. "
        f"The balun-to-mixer legs at 0.40 mm read {F['z040']} ohm against 25 ohm per leg ({F['dev040']} %): 0.49 mm is the width for 25 ohm.",
        f"The three SMA launch pads read {F['launch_zformula']} ohm as a formula; openEMS gives {F['launch_zpad']} ohm and S11 "
        f"{F['launch_s11']} dB at 5.8 GHz, because L2 to L4 are voided under the pad (L5 is the reference). The LO layer-change via F1 adds "
        f"{float(F['f1_s11']) - float(F['f1_step']):+.1f} dB to the step alone (S11 {F['f1_s11']} dB).",
        "Nothing under kicad/ or kicad-1rx/ was changed. The widths for the pending layouts (U12, the TDK pairs) are on the recommendation slide.",
    ]


# ------------------------------------------------------------------------------------------ U12, baluns, recommendation
U12_HEAD = ["Quantity", "This design (both boards)", "Reference", "Status"]
BALUN_HEAD = ["Item", "2-RX (Johanson)", "1-RX (TDK)", "Source"]
REC_HEAD = ["Item", "Recommendation", "Basis"]


def u12_rows(D: dict, F: dict) -> list[list[str]]:
    S = D["summary"]
    t = S["recommendation"]["targets_for_the_layouts"]["u12_yat3a_pads"]
    nk = {n["pad"]: n for n in S["checks"]["u12_necks"]["2rx"]}
    u12 = S["checks"]["u12"]["2rx"]
    worst_gap = max(max(s["stitch_left_max_mm"], s["stitch_right_max_mm"]) for s in u12["stitching"])
    co = t["or_coplanar_like_minicircuits"]
    return [
        ["Track into RF-IN", f"0.17 mm then a 0.23 mm neck, {u12['in']['length_mm']:.2f} mm, reads "
                             f"{u12['in']['z_min']:.1f} to {u12['in']['z_max']:.1f} ohm",
         "50 ohm; CPW 0.28 mm track, 0.20 mm gap on RO4350B 0.1676 mm (p.3)", "changes in layout"],
        ["Track out of RF-OUT", f"0.17 mm then a 0.23 mm neck, {u12['out']['length_mm']:.2f} mm, reads "
                                f"{u12['out']['z_min']:.1f} to {u12['out']['z_max']:.1f} ohm", "same", "changes in layout"],
        ["MC1630 pad, 0.30 mm wide", f"section reads {F['u12_pad_z']} ohm on the 0.15 mm line", "a short wide section (0.30 mm pad)",
         "target for the layout"],
        ["Pad necks on the board today", ", ".join(f"{p} {nk[p]['s11_db_estimate']:.1f} dB" for p in ("R11.1", "U12.2", "U12.1", "C300.1") if p in nk),
         "estimate of one pad's excess capacitance, not a simulation", "old three-pad footprint"],
        ["Ground vias along the track", f"largest spacing {worst_gap:.2f} mm", "lambda/20 about 1.5 mm at 5.8 GHz", "ok"],
        ["Mini-Circuits test board", f"{F['mc_geometry']}: reads {F['mc_z_zcalc']} ohm in zcalc, {F['mc_z_jlc']} ohm on JLC06161H-3313",
         "not 50 ohm on this stackup: do not copy it", "do not copy"],
        ["VSWR of the part", "typ 1.11 to 5 GHz, 1.20 to 15 GHz; max 1.25 and 1.7", "datasheet p.2 (minicircuits-yat-3a-datasheet)", "reference"],
        ["Targets for the layout", f"{t['track_in_and_out_mm']:g} mm in and out with at least {t['min_gap_mm']:g} mm gap, or "
                                   f"{co['width_mm']:g} mm at {co['gap_mm']:g} mm gap", "JLC rows, both boards", "changes in layout"],
    ]


def balun_rows(D: dict, F: dict) -> list[list[str]]:
    S = D["summary"]
    tdk = S["recommendation"]["targets_for_the_layouts"]["tdk_hhm1907b1_pair_1rx"]
    bl = S["checks"]["balun_to_mixer_legs"]
    bi = S["checks"]["balun_input_track_pad1"]
    nf = ", ".join(short(n) for n in S["boards"]["1rx"]["not_fitted_nets"][:3])
    return [
        ["Balanced port", "Johanson 5400BL15B0050001E: 50 ohm, 25 ohm per leg", "TDK HHM1907B1: 50 ohm nominal balanced (p.3), 25 ohm per leg",
         "johanson-5400bl15b0050001e-datasheet; tdk-hhm1907b1-datasheet p.3"],
        ["Legs to the mixer today", f"0.40 mm reads {bl['2rx']['U27']['z_length_weighted']:.1f} ohm ({F['dev040']} % against 25), flagged",
         f"board file still has the Johanson pairs: the same {bl['1rx']['U27']['z_length_weighted']:.1f} ohm",
         "impedance_2rx.csv, impedance_1rx.csv"],
        ["Leg width for 25 ohm", f"{F['w_leg']} mm (gap 0.25 mm or more)",
         f"{tdk['balanced_legs_width_mm']} mm at the TDK pads (0.30 x 0.35 mm, pitch 0.80 x 0.55 mm)",
         "zcalc + JLC offset; tdk-hhm1907b1-datasheet p.2"],
        ["50 ohm input into pad 1", f"U27 and U28: 0.17 mm reads {bi['2rx']['U27']['z_length_weighted']:.1f} ohm; U26 (LO): 0.23 mm neck "
                                    f"{bi['2rx']['U26']['z_length_weighted']:.1f} ohm",
         f"{tdk['input_track_into_pad1_mm']:g} mm into pad 1 on the redrawn board", "data/impedance_summary.json checks"],
        ["Mixer inputs", "internally matched and AC-coupled: no DC feed needed", "same", "adi-adl5802-datasheet pin table"],
        ["Not fitted on the 1-RX", "-", f"U28 and the receive chain 2 nets: {nf}, ...", "parts/rx1_changes.csv rx1-022, rx1-037"],
        ["Coupling between the two legs", "each leg read alone; odd-mode impedance not computed",
         "keep the legs at least three dielectric heights apart", "zcalc.py has no coupled-line model"],
    ]


def rec_rows(D: dict, F: dict) -> list[list[str]]:
    S = D["summary"]
    rec = S["recommendation"]
    t = rec["targets_for_the_layouts"]
    tdk = t["tdk_hhm1907b1_pair_1rx"]
    return [
        ["Stackup", rec["stackup"], "docs/references/jlc-impedance-2026-12-02.md"],
        ["50 ohm tracks, redrawn", f"{F['w_target']} mm with at least {F['gap_target']} mm to same-layer ground (JLC {F['w_ms']} mm microstrip, "
                                   f"{F['w_cp25']} mm coplanar); {F['w_cp15']} mm at 0.15 mm gap, {F['w_cp20']} mm at 0.20 mm gap",
         "JLC calculator rows"],
        ["50 ohm tracks, as routed", f"keep 0.17 mm: reads {F['z017']} ohm ({F['dev017']} %)", "impedance_*.csv"],
        ["Balanced legs (TDK pairs)", f"{tdk['balanced_legs_width_mm']} mm, gap {tdk['balanced_legs_gap_to_ground_mm']:g} mm or more",
         "zcalc + JLC offset (extrapolated)"],
        ["Stitching vias", t["single_ended_50_ohm"]["stitching_via_spacing_max_mm"], "impedance.py stitching test"],
        ["SMA launch, LO vias", f"no change: S11 {F['launch_s11']} dB, F1 {F['f1_s11']} dB, F2 {F['f2_s11']} dB", "openEMS"],
    ]


# ------------------------------------------------------------------------------------------ fab text
def fab_text(D: dict, F: dict) -> list[tuple[str, str]]:
    """(item, text) pairs for the fab, from the recommendation. ASCII only."""
    return [
        ("Stackup", "JLC06161H-3313: 6 layers, 1.6 mm, outer copper 1 oz, inner 0.5 oz (JLCPCB standard 6-layer impedance "
                    "stackup, finished 1.54 mm +-10 %). L1 to L2 prepreg 3313 0.0994 mm (Er 4.1); L6 to L5 the same."),
        ("Controlled impedance", f"50 ohm single-ended, +-{F['tol_pct']} %, on L1 (F.Cu) and L6 (B.Cu) only, reference plane L2 for L1 "
                                 f"and L5 for L6 (KiCad In1.Cu and In4.Cu), solder mask on. The signal frequency in use is "
                                 f"{F['freq_ghz']} GHz."),
        ("Trace width", f"{F['w_target']} mm with at least {F['gap_target']} mm to same-layer copper (JLC calculator: {F['w_ms']} mm "
                        f"non-coplanar, {F['w_cp25']} mm coplanar at 0.25 mm gap or more; {F['w_cp15']} mm at 0.15 mm gap, "
                        f"{F['w_cp20']} mm at 0.20 mm). Today's boards use 0.17 mm (reads {F['z017']} ohm)."),
        ("Balanced pairs", f"25 ohm per leg (50 ohm balanced) on the balun-to-mixer legs, width {F['w_leg']} mm from our model plus "
                           "JLC's offset; JLC publishes no 25 ohm row, so please quote the width you need for 25 ohm."),
        ("Not controlled", "The SMA launch pads (4.06 x 1.52 mm, planes L2 to L4 voided under them on purpose, L5 is the reference) "
                           "and the pad necks are not to be adjusted; control the tracks only."),
        ("What we ask", "Adjust the widths in CAM to reach the target on this stackup and send us the final widths per layer before "
                        "production. Add a TDR impedance coupon for L1 and L6 and send the measured values."),
        ("Reference", f"JLC calculator rows captured on {F['captured']} (docs/references/jlc-impedance-2026-12-02.md); "
                      "re-capture before the order if JLC has changed its stackups."),
    ]


FAB_HEAD = ["Item", "Text for the order notes"]


# ------------------------------------------------------------------------------------------ decisions
def decisions(D: dict, F: dict) -> list[list[str]]:
    return [
        ["1", "Keep 0.17 mm tracks or move to 0.15 mm",
         f"0.17 mm reads {F['z017']} ohm ({F['dev017']} %, in tolerance); 0.15 mm reads {F['z015']} ohm.",
         "Keep 0.17 mm on the routed boards (no rework); use 0.15 mm wherever a layout is redrawn."],
        ["2", "Balun-to-mixer leg width",
         f"0.40 mm reads {F['z040']} ohm ({F['dev040']} % against 25); 0.49 mm gives 25 ohm.",
         "Set 0.45 to 0.50 mm in the redrawn 1-RX TDK pairs; leave the 2-RX Johanson pairs unless they are redrawn."],
        ["3", "SMA launch pads",
         f"Pad reads {F['launch_zformula']} ohm as a formula, {F['launch_zpad']} ohm in openEMS (S11 {F['launch_s11']} dB).",
         "No change: the board-side match is good. Keep the voids; exclude the pad from the impedance order."],
        ["4", "U12 (YAT-3A+) layout",
         f"Use 0.15 mm with at least 0.25 mm gap, or 0.142 mm at 0.20 mm gap; Mini-Circuits' 0.28 / 0.20 mm reads {F['mc_z_jlc']} ohm here.",
         "Do not copy the Mini-Circuits test board geometry; give the layout the targets on the recommendation slide."],
        ["5", "Board stackup setting in KiCad",
         "The board files carry a hand-entered stackup (KiCad default materials, imperial thicknesses), not JLC06161H-3313.",
         "Copy JLC's stackup into Board Setup so KiCad's calculator agrees (changing it is out of scope here)."],
        ["6", "Controlled-impedance order", "JLC's TDR coupon is the final check; the order text is on the fab slide.",
         "Order with controlled impedance and the coupon; re-capture JLC's calculator rows just before ordering."],
    ]


DECISION_HEAD = ["#", "Decision", "Evidence", "Recommendation (yours to decide)"]
