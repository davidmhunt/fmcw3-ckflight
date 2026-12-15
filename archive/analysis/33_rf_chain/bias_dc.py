#!/usr/bin/env python3
"""ana-03 audit survey: every bias network of the RF chain as a DC operating point, in LTspice and by hand.

Seven benches, each a supply, the board's bead, choke or resistor, its decoupling, and the part's pin drawn as a current
sink of its datasheet current (the parts publish no DC model; the currents and rails are rows of data/corners.yaml):

  vco    /3V0 - FB3 - U10 VCC (C26, C28), Icc of U10
  pa     /5V - FB4 - U14 VCC2/VCC3 (C302, C303, C304 + R303) - R302 27 ohm - U14 VCC1 (C301); the stage currents
  gain   /3V0 - FB5 - U9 VCC (C44, C179, C180) - L1 - U9 RFOUT (the output stage's current); U13 the same
  lna    /3V0 - FB6 - C49 node - L2 - U11 VCC; and R22 100 ohm - U11 V_ENABLE (its input current); U16 the same
  mixer  /5V - FB13 - 5VF (C162), U29 VPOS current; R49 2 kohm - VSET (the pin's 675 ohm and two diodes of p24, behavioural)
  ifleg  5VF - R51 49.9 ohm - IF1+ with the 100 ohm inside U29 to 5VF and the leg current; R52 to R54 the same
  paen   FPGA output - /PA_EN with R300 1 kohm and the LED D5 + R301 1 kohm to ground, the PA_EN input current

Two corners: k = 0 typical, k = 1 worst for the pin voltages (rails low, resistances and currents high). The pin
voltages are judged against the parts' recommended range and absolute maximum.

    ./run uv run python analysis/33_rf_chain/bias_dc.py [--check]     sim/bias_dc.cir, sim/bias_dc.asc, sim/bias_dc.json
    ./run --sim-batch python3 analysis/33_rf_chain/bias_dc_sim.py     LTspice runs both, sim/bias_dc_op.json

Open the schematic: ./run --sim-gui ltspice analysis/33_rf_chain/sim/bias_dc.asc, Run (.op), then hover a node (or View,
SPICE Error Log for the operating point). Probe V(u14_vcc1) (expect about 4.4 V typical), V(u11_ven) (about 2.7 V) and
V(u9_rfout) (about 2.99 V). Set `.param k=1` for the worst corner.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
SIM = HERE / "sim"
CORNERS = yaml.safe_load((HERE / "data" / "corners.yaml").read_text())["factors"]
USED = set()
VT = 0.025852
LED = dict(i_s=1e-20, n=1.8)          # a red 0603 LED (KT-0603R): about 1.84 V at 1.5 mA


def K(name, end="typ"):
    USED.add(name)
    return float(CORNERS[name][end])


def params() -> dict:
    """name: (typical, worst) of each varied value, from the corner table."""
    return {
        "v3": (K("rail_3v0_v"), K("rail_3v0_v", "lo")),
        "v5": (K("rail_5v_v"), K("rail_5v_v", "lo")),
        "rfb": (K("bead_dcr_ohm"), K("bead_dcr_ohm", "hi")),
        "rfb4": (K("fb4_dcr_ohm"), K("fb4_dcr_ohm", "hi")),
        "rch": (K("choke_dcr_ohm"), K("choke_dcr_ohm", "hi")),
        "ivco": (K("vco_icc_ma") * 1e-3, K("vco_icc_ma", "hi") * 1e-3),
        "ipa1": (K("pa_i_vcc1_ma") * 1e-3, K("pa_i_vcc1_ma", "hi") * 1e-3),
        "ipa23": ((K("pa_icc_ma") - K("pa_i_vcc1_ma")) * 1e-3, (K("pa_icc_ma", "hi") - K("pa_i_vcc1_ma", "hi")) * 1e-3),
        "itrf": (K("trf_icc_ma") * 1e-3, K("trf_icc_ma", "hi") * 1e-3),
        "ilna": (K("lna_icc_ma") * 1e-3, K("lna_icc_ma", "hi") * 1e-3),
        "ien": (K("lna_ien_ma") * 1e-3, K("lna_ien_ma", "hi") * 1e-3),
        "imix": (K("mixer_icc_ma") * 1e-3, K("mixer_icc_ma", "hi") * 1e-3),
        "ileg": (K("mixer_leg_ma") * 1e-3, K("mixer_leg_ma", "hi") * 1e-3),
        "voh": (K("fpga_voh_v"), K("fpga_voh_v", "lo")),
    }


FIXED = {"r302": 27.0, "r22": 100.0, "r49": 2000.0, "rvset": 675.0, "vdiodes": 1.4, "r51": 49.9, "rint": 100.0,
         "r300": 1000.0, "r301": 1000.0, "ipaen": 100e-6}
# FIXED from the netlist (R302, R22, R49, R51, R300, R301: tests/test_rf_survey.py checks them) and the sheets:
# rvset, vdiodes adi-adl5802-datasheet p24 (VSET pin about 675 ohm in series with two diodes); rint p24 (100 ohm loads);
# ipaen qorvo-qpa9501-datasheet p2 (PA Enable Current 100 uA max).

# Each bench: a row of items left to right, then branch rows that start from a named node.
# ("src", inst, param, node) | ("ser", inst, value, node) | ("cap", inst, value) | ("snub", c_inst, c_val, r_inst, r_val)
# ("cur", inst, param) | ("pin", r_inst, r_val, v_inst, v_val) | ("rto", inst, value, node) | ("led", inst, model)
BENCHES = [
    ("vco", "VCO U10 supply", [("src", "V3V0a", "v3", "rail_vco"), ("ser", "RFB3", "rfb", "u10_vcc"), ("cap", "C26", "10u"),
                               ("cap", "C28", "10n"), ("cur", "IU10", "ivco")], []),
    ("pa", "PA U14 supplies", [("src", "V5Va", "v5", "rail_pa"), ("ser", "RFB4", "rfb4", "u14_vcc2"), ("cap", "C302", "100n"),
                               ("cap", "C303", "10u"), ("snub", "C304", "220p", "R303", "2"), ("cur", "IU14_23", "ipa23")],
     [("u14_vcc2", [("ser", "R302", "r302", "u14_vcc1"), ("cap", "C301", "100n"), ("cur", "IU14_1", "ipa1")])]),
    ("gain", "Gain block U9 supply (U13 the same)", [("src", "V3V0b", "v3", "rail_gb"), ("ser", "RFB5", "rfb", "u9_vcc"),
                                                     ("cap", "C44", "10p"), ("cap", "C179", "10n"), ("cap", "C180", "100p"),
                                                     ("ser", "RL1", "rch", "u9_rfout"), ("cur", "IU9", "itrf")], []),
    ("lna", "LNA U11 supply and enable (U16 the same)", [("src", "V3V0c", "v3", "rail_lna"), ("ser", "RFB6", "rfb", "c49_node"),
                                                         ("cap", "C49", "100n"), ("ser", "RL2", "rch", "u11_vcc"), ("cur", "IU11", "ilna")],
     [("c49_node", [("ser", "R22", "r22", "u11_ven"), ("cur", "IU11_EN", "ien")])]),
    ("mixer", "Mixer U29 supply and VSET", [("src", "V5Vb", "v5", "rail_mix"), ("ser", "RFB13", "rfb", "mix_5vf"), ("cap", "C162", "10u"),
                                            ("cur", "IU29", "imix")],
     [("mix_5vf", [("ser", "R49", "r49", "u29_vset"), ("pin", "RU29_VSET", "rvset", "VU29_D", "vdiodes")]),
      ("mix_5vf", [("ser", "R51", "r51", "if1p"), ("rto", "RU29_INT", "rint", "mix_5vf"), ("cur", "IU29_OP", "ileg")])]),
    ("paen", "PA enable /PA_EN", [("src", "VFPGA", "voh", "pa_en"), ("res", "R300", "r300"), ("led", "D5", "LEDR"),
                                  ("cur", "IU14_EN", "ipaen")], []),
]


def val(v, p):
    """The value text of a netlist element: a parameter name becomes {name}."""
    if v in p or v in FIXED:
        return "{%s}" % v
    return v


# ------------------------------------------------------------------------------------------------ netlist
def netlist() -> str:
    p = params()
    out = ["* ana-03 audit survey: DC operating points of the RF chain's bias networks (bias_dc.py writes this file)",
           "* board reference designators; a part's pin is a current sink of its datasheet current; k=0 typical, k=1 worst",
           ".param k=0"]
    for n, (t, w) in p.items():
        out.append(f".param {n}_t={t:.6g} {n}_w={w:.6g} {n}={{{n}_t+k*({n}_w-{n}_t)}}")
    for n, v in FIXED.items():
        out.append(f".param {n}={v:.6g}")
    out.append(f".model LEDR D(Is={LED['i_s']:g} N={LED['n']:g})")
    k = 0
    for name, title, row, branches in BENCHES:
        out.append(f"* {name}: {title}")
        for start, items in [(None, row)] + branches:
            node = start
            for it in items:
                kind = it[0]
                if kind == "src":
                    out.append(f"{it[1]} {it[3]} 0 {val(it[2], p)}")
                    node = it[3]
                elif kind == "ser":
                    out.append(f"{it[1]} {node} {it[3]} {val(it[2], p)}")
                    node = it[3]
                elif kind in ("cap", "res"):
                    out.append(f"{it[1]} {node} 0 {val(it[2], p)}")
                elif kind == "cur":
                    out.append(f"{it[1]} {node} 0 {val(it[2], p)}")
                elif kind == "snub":
                    mid = f"{it[1].lower()}_mid"
                    out.append(f"{it[1]} {node} {mid} {it[2]}")
                    out.append(f"{it[3]} {mid} 0 {it[4]}")
                elif kind == "pin":
                    mid = f"{it[1].lower()}_mid"
                    out.append(f"{it[1]} {node} {mid} {val(it[2], p)}")
                    out.append(f"{it[3]} {mid} 0 {val(it[4], p)}")
                elif kind == "rto":
                    out.append(f"{it[1]} {node} {it[3]} {val(it[2], p)}")
                elif kind == "led":
                    out.append(f"{it[1]} {node} d5_k {it[2]}")
                    out.append(f"R301 d5_k 0 {{r301}}")
    out += [".op", ".end", ""]
    return "\n".join(out)


# ------------------------------------------------------------------------------------------------ schematic (.asc)
def schematic() -> str:
    """The same circuit drawn left to right with wires: one row per bench (branches below it), the supply on the left,
    the series parts along the row, the decoupling and the part's pin dropping to ground."""
    p = params()
    W, L = [], []          # wires, other lines
    y0 = 96
    pitch = 112

    def gnd(x, y):
        L.append(f"FLAG {x} {y} 0")

    def wire(x1, y1, x2, y2):
        if (x1, y1) != (x2, y2):
            W.append(f"WIRE {x1} {y1} {x2} {y2}")

    def sym(kind, x, y, rot, inst, value):
        L.append(f"SYMBOL {kind} {x} {y} {rot}")
        L.append(f"SYMATTR InstName {inst}")
        L.append(f"SYMATTR Value {value}")

    row_y = y0
    for name, title, row, branches in BENCHES:
        L.append(f"TEXT 32 {row_y - 56} Left 2 ;{name}: {title}")
        for bi, (start, items) in enumerate([(None, row)] + branches):
            yl = row_y              # the node line of this row
            x = 64
            if start is not None:
                L.append(f"FLAG {x} {yl} {start}")
            for it in items:
                kind = it[0]
                if kind == "src":
                    sym("voltage", x, yl - 16, "R0", it[1], val(it[2], p))
                    gnd(x, yl + 80)
                    L.append(f"FLAG {x} {yl} {it[3]}")
                    wire(x, yl, x + 32, yl)
                    x += 32
                elif kind == "ser":
                    sym("res", x + 96 + 16, yl - 16, "R90", it[1], val(it[2], p))
                    wire(x, yl, x + 16, yl)
                    x += 96
                    L.append(f"FLAG {x} {yl} {it[3]}")
                elif kind in ("cap", "res"):
                    wire(x, yl, x + pitch // 2, yl)
                    x += pitch // 2
                    if kind == "cap":
                        sym("cap", x - 16, yl, "R0", it[1], val(it[2], p))
                        gnd(x, yl + 64)
                    else:
                        sym("res", x - 16, yl - 16, "R0", it[1], val(it[2], p))
                        gnd(x, yl + 80)
                elif kind == "snub":
                    wire(x, yl, x + pitch // 2, yl)
                    x += pitch // 2
                    sym("cap", x - 16, yl, "R0", it[1], it[2])
                    sym("res", x - 16, yl + 48, "R0", it[3], it[4])
                    gnd(x, yl + 144)
                elif kind == "cur":
                    wire(x, yl, x + pitch // 2, yl)
                    x += pitch // 2
                    sym("current", x, yl, "R0", it[1], val(it[2], p))
                    gnd(x, yl + 80)
                elif kind == "pin":
                    wire(x, yl, x + pitch // 2, yl)
                    x += pitch // 2
                    sym("res", x - 16, yl - 16, "R0", it[1], val(it[2], p))
                    sym("voltage", x, yl + 64, "R0", it[3], val(it[4], p))
                    gnd(x, yl + 160)
                elif kind == "rto":
                    wire(x, yl, x + pitch // 2, yl)
                    x += pitch // 2
                    sym("res", x - 16, yl - 112, "R0", it[1], val(it[2], p))
                    L.append(f"FLAG {x} {yl - 96} {it[3]}")
                    wire(x, yl - 16, x, yl)
                elif kind == "led":
                    wire(x, yl, x + pitch // 2, yl)
                    x += pitch // 2
                    sym("LED", x - 16, yl, "R0", it[1], it[2])
                    sym("res", x - 16, yl + 48, "R0", "R301", "{r301}")
                    gnd(x, yl + 144)
            row_y += 288
        row_y += 48
    head = ["Version 4", f"SHEET 1 1400 {row_y + 200}"]
    directives = [".param k=0"] + [f".param {n}_t={t:.6g} {n}_w={w:.6g} {n}={{{n}_t+k*({n}_w-{n}_t)}}" for n, (t, w) in p.items()] + \
        [f".param {n}={v:.6g}" for n, v in FIXED.items()] + [f".model LEDR D(Is={LED['i_s']:g} N={LED['n']:g})", ".op"]
    texts = [f"TEXT 900 {64 + 32 * i} Left 2 !{d}" for i, d in enumerate(directives)]
    texts.append(f"TEXT 900 {64 + 32 * len(directives)} Left 2 ;k=0 typical, k=1 worst (rails low, resistances and currents high)")
    return "\n".join(head + W + L + texts) + "\n"


# ------------------------------------------------------------------------------------------------ hand solution
def led_branch(v):
    """Current of D5 + R301 from node voltage v (bisection on the diode law)."""
    if v <= 0:
        return 0.0
    lo, hi = 0.0, v / FIXED["r301"]
    for _ in range(200):
        i = (lo + hi) / 2
        vd = LED["n"] * VT * math.log(i / LED["i_s"] + 1)
        if vd + i * FIXED["r301"] > v:
            hi = i
        else:
            lo = i
    return (lo + hi) / 2


def solve(k: int) -> dict:
    """Every node voltage and branch current by hand (Ohm's law along each tree; the IF leg by its two resistors in
    parallel; the VSET pin by the divider of R49 and the pin's 675 ohm above its 1.4 V of diodes)."""
    p = {n: v[k] for n, v in params().items()}
    f = FIXED
    n = {}
    n["u10_vcc"] = p["v3"] - p["rfb"] * p["ivco"]
    i_pa = p["ipa1"] + p["ipa23"]
    n["u14_vcc2"] = p["v5"] - p["rfb4"] * i_pa
    n["u14_vcc1"] = n["u14_vcc2"] - f["r302"] * p["ipa1"]
    n["u9_vcc"] = p["v3"] - p["rfb"] * p["itrf"]
    n["u9_rfout"] = n["u9_vcc"] - p["rch"] * p["itrf"]
    n["c49_node"] = p["v3"] - p["rfb"] * (p["ilna"] + p["ien"])
    n["u11_vcc"] = n["c49_node"] - p["rch"] * p["ilna"]
    n["u11_ven"] = n["c49_node"] - f["r22"] * p["ien"]
    # mixer: 5VF carries VPOS, the VSET divider and the one IF leg the bench draws (the board has four; whether the
    # sheet's supply current already holds the output stage's current is not stated)
    v5f = p["v5"]
    for _ in range(50):
        i_vset = (v5f - f["vdiodes"]) / (f["r49"] + f["rvset"])
        i_tot = p["imix"] + i_vset + p["ileg"]
        v5f = p["v5"] - p["rfb"] * i_tot
    n["mix_5vf"] = v5f
    n["u29_vset"] = v5f - f["r49"] * i_vset
    r_par = f["r51"] * f["rint"] / (f["r51"] + f["rint"])
    n["if1p"] = v5f - p["ileg"] * r_par
    # PA_EN: the FPGA's output is the source (no output resistance)
    v = p["voh"]
    n["pa_en"] = v
    i_led = led_branch(v)
    cur = {"i_fpga_pa_en_a": v / f["r300"] + i_led + f["ipaen"], "i_led_a": i_led,
           "i_r302_a": p["ipa1"], "p_r302_w": f["r302"] * p["ipa1"] ** 2,
           "i_r51_a": (v5f - n["if1p"]) / f["r51"], "p_r51_w": (v5f - n["if1p"]) ** 2 / f["r51"],
           "i_r22_a": p["ien"], "i_fb13_a": p["imix"] + i_vset, "i_fb4_a": i_pa}
    return {"nodes": {a: round(b, 5) for a, b in n.items()}, "currents": {a: round(b, 6) for a, b in cur.items()}}


# pin limits (recommended range and absolute maximum), each with its sheet
PINS = {
    "u10_vcc": dict(part="U10 VCC", rec=(2.75, 3.25), abs_max=3.5, src="adi-hmc431lp4-datasheet p1 (Vcc 2.75 to 3.25 V plotted, p3 abs max 3.5 V)"),
    "u14_vcc2": dict(part="U14 VCC2/VCC3", rec=(3.15, 5.5), abs_max=6.0, src="qorvo-qpa9501-datasheet p2 (3.15 to 5.5 V; device voltage 6.0 V)"),
    "u14_vcc1": dict(part="U14 VCC1", rec=(3.15, 5.5), abs_max=6.0, src="qorvo-qpa9501-datasheet p2"),
    "u9_vcc": dict(part="U9 VCC (pin 1)", rec=(3.0, 3.45), abs_max=3.6, src="ti-trf37a73-datasheet p4"),
    "u9_rfout": dict(part="U9 RFOUT (pin 7, through L1)", rec=(3.0, 3.45), abs_max=3.6, src="ti-trf37a73-datasheet p4"),
    "u11_vcc": dict(part="U11 VCC", rec=(2.8, 5.0), abs_max=5.5, src="skyworks-sky65404-datasheet p2"),
    "u11_ven": dict(part="U11 V_ENABLE", rec=(2.5, 3.5), abs_max=5.0, src="skyworks-sky65404-datasheet p3 Table 3 (VENABLE_H 2.5 to 3.5 V), p2 (5.0 V)"),
    "mix_5vf": dict(part="U29 VPOS", rec=(4.75, 5.25), abs_max=5.5, src="adi-adl5802-datasheet p3, p5"),
    "if1p": dict(part="U29 IF outputs (DC bias)", rec=(4.75, 5.25), abs_max=5.5, src="adi-adl5802-datasheet p3 Output Interface DC Bias Voltage 4.75 to 5.25 V"),
    "pa_en": dict(part="U14 PA_EN", rec=(1.8, 5.0), abs_max=6.0, src="qorvo-qpa9501-datasheet p2 (high state 1.8 V to VCC1)"),
}


def compute() -> dict:
    t, w = solve(0), solve(1)
    pins = {}
    for node, lim in PINS.items():
        vt, vw = t["nodes"][node], w["nodes"][node]
        lo, hi = lim["rec"]
        pins[node] = dict(lim, typ_v=vt, worst_v=vw, margin_low_v=round(min(vt, vw) - lo, 4),
                          margin_low_pct=round(100 * (min(vt, vw) - lo) / lo, 2), margin_abs_v=round(lim["abs_max"] - max(vt, vw), 4))
    # the PA detector (calculated: one resistor and one capacitor): R304 27.4 kohm || C305 220 pF on U14 DET, R18 0 ohm to
    # /DET_OUT, the FPGA's pin C7 (IO_L5P_T0_AD13P_35, an XADC auxiliary input, 0 to 1 V unipolar)
    det = {"tau_us": round(27.4e3 * 220e-12 * 1e6, 3), "v_no_rf_v": [0.25, 0.35, 0.40], "v_22dbm_v": 0.68,
           "xadc_full_scale_v": 1.0, "margin_22dbm_v": round(1.0 - 0.68, 3),
           "src": "qorvo-qpa9501-datasheet p2 Detector Voltage (no RF 0.25 / 0.35 / 0.40 V, 0.68 V at Pout 22 dBm); "
                  "amd-ds181-artix7-datasheet XADC unipolar input 0 to 1 V; datasheets/files/amd/xc7a100tftg256pkg.txt pin C7"}
    return {"what": "DC operating points of the RF chain's bias networks (ana-03 audit survey)", "typ": t, "worst": w,
            "detector": det,
            "pins": pins, "params": {n: list(v) for n, v in params().items()}, "fixed": FIXED,
            "factors_used": sorted(USED),
            "note": "worst: rails at their low end, bead and choke DCR at their maximum, currents at their maximum; "
                    "the PA supply's 4.05 V dip at enable (analysis 35) is a transient, judged in survey_cascade.py's compression row"}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    files = {SIM / "bias_dc.cir": netlist(), SIM / "bias_dc.asc": schematic(),
             SIM / "bias_dc.json": json.dumps(compute(), indent=1, sort_keys=True) + "\n"}
    if a.check:
        bad = [p.name for p, txt in files.items() if not p.exists() or p.read_text() != txt]
        print("bias_dc files differ: " + ", ".join(bad) if bad else "bias_dc files current", file=sys.stderr if bad else sys.stdout)
        return 1 if bad else 0
    for pth, txt in files.items():
        pth.write_text(txt)
    res = json.loads(files[SIM / "bias_dc.json"])
    for node, v in res["pins"].items():
        print(f"{v['part']:32s} typ {v['typ_v']:.3f} worst {v['worst_v']:.3f} V  rec {v['rec']}  margin low {v['margin_low_v']:+.3f} V ({v['margin_low_pct']:+.1f} %)")
    print(json.dumps(res["worst"]["currents"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
