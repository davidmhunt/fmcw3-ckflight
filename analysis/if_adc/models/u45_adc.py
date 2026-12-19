"""IFA-05: the loop of the IF amplifier U45 into its real load, the common mode at the converter and the settling of the track phase.

Three results, all from the netlist's own parts (`models/if_network.py`) with U45 as the LT6231 subcircuit of LTspice's `LTC2.lib` (same die as the LT6232):

  loop gain and phase margin (`sim/u45_loop.cir`, `sim/u45_loop.py`): a 0 V source with an AC test voltage is put in series with each amplifier's feedback
      path (R39/C39 for U45C, R40/C40 for U45D; Middlebrook voltage injection, the loop stays closed at DC): `T = -V(out) / V(fb)`. The load behind R98/R100 is the
      converter's input as Figure 2 of the sheet draws it: 15 ohm in series with each input, 1 pF at the node and, while CLK is low, 4 pF behind the sampling switch
      (the switch's own on-resistance is on no sheet: 0 to 100 ohm is swept on top of the 15 ohm). Differential drive (the signal) and common-mode drive are both run.
      The Middlebrook injection assumes the output impedance of the amplifier is small against the feedback network (49.9 ohm and U45's closed-loop output impedance
      against 10 kohm + 5 pF), which holds; the other leg's loop stays closed.
  track-phase settling (`sim/adc_settle.cir`, `sim/adc_settle.py`): the converter's input circuit with a clocked switch: the sampling capacitors are charged to the previous
      sample (a differential step of `dv` from the pin's final value) while CLK is high, connected through 15 ohm + the switch to the pins while CLK is low (the track time of the stabilizer-on mode the MODE strap selects, 12.5 ns: half a 40 MHz period, the
      stabilizer holds a constant 50 % internal duty cycle, ltc2292 p21; the 11.8 ns minimum of ltc2292 p5 is for the stabilizer OFF and does not apply, the 5 ns on-minimum is the least input low time accepted), and the differential voltage left on them when the switch opens is the settling residual, in converter LSBs. It is linear in `dv`
      (a memory term: a gain and phase error of a tone, `kappa * (1 - exp(-j w T))`, not distortion, unless the switch resistance moves with the signal, which is unknown).
  common mode at the converter (datasheet arithmetic): the converter's VCM output +-25 mV (p4), U45's input bias current through the 10 kohm feedback resistor and its offset
      voltage, each against the converter's input common-mode range 1.0 to 1.9 V (p3); the differential DC offset from bias-current and offset-voltage match.
"""
from __future__ import annotations

import hashlib
import json
import math
import pathlib
from typing import Any

from analysis.if_adc import inputs as IN
from analysis.if_adc.models import if_network as N
from analysis._shared.parts import lt6232 as OPA
from analysis._shared.parts import ltc2292 as ADC

HERE = pathlib.Path(__file__).resolve().parent
LOOP_DIR = HERE.parent / "sim" / "u45_loop"
SETTLE_DIR = HERE.parent / "sim" / "adc_settle"
LSB_V = 2 * ADC.VIN_MAX_V / 2 ** ADC.RESOLUTION_BITS
R_SERIES = ADC.RON_OHM                      # ltc2292 p16 Figure 2: 15 ohm in series with each input (typical, no tolerance on the figure)
C_PAR_F, C_SAMPLE_F = ADC.CPARASITIC_PF * 1e-12, ADC.CSAMPLE_PF * 1e-12
TL_TRACK_NS = ADC.DCS_INTERNAL_DUTY / IN.adc_clock()["adc_sample_rate_hz"] * 1e9   # ns, track time with the duty cycle stabilizer ON (the board: MODE at 2/3 VDD): half a 40 MHz period, 12.5 ns (ltc2292 p5 typ, p21)
RON_SW_SWEEP = (0.0, 15.0, 30.0, 60.0, 100.0)      # ohm, the switch's own resistance on top of the 15 ohm: no sheet value, range assumed and flagged
LOOP_CLASSES = ("Rin", "Rfb", "Cfb", "Radc", "Cadc")   # tolerance classes that move the loop (the rest sit ahead of the summing node)
_V45 = IN.rail_v("U45", "3V3A")
RAILS_3V3A = (_V45["min"], _V45["typ"], _V45["max"])    # power.yaml rail_voltage_at_pin for U45 V+: min, typ, max
PM_LIMIT_DEG = 45.0                          # a stability reference: 45 degrees is the usual lowest phase margin of a design review (no spec for it)
SETTLE_TOL_LSB = 0.5
SETTLE_CYCLES = 60
SETTLE_STEADY_LSB = 0.05                     # cycle-to-cycle change of the residual under which the periodic state is reached
F_IF_MAX_HZ = 2e6


# ------------------------------------------------------------------------------------------------------------------ the shared circuit
def _node(n: str) -> str:
    if n == "0":
        return "0"
    return "n" + "".join(ch if ch.isalnum() else "_" for ch in n.replace("+", "p").replace("-", "m").replace("/", "_"))


def channel_lines(spec: dict[str, Any], break_loops: bool) -> tuple[list[str], dict[str, Any]]:
    """Netlist lines of the channel's passives and U45's two amplifiers for the signs in `spec['signs']`, the mixer side AC-quiet, with the feedback opened for the loop gain when asked."""
    circ = N.build(spec["channel"])
    P = {**N.typical_params(), **spec["signs"], "rout": spec["rout"] if spec["rout"] != "open" else 1e9}
    cn = N._canon(circ, spice=True)
    els = N.elements(circ, P, spice=True)
    amps = [{**a, "out": cn(a["out"]), "inm": cn(a["inm"]), "inp": cn(a["inp"])} for a in circ["amps"]]
    fb_nodes: dict[str, str] = {}
    lines: list[str] = []
    for el in els:
        n1, n2 = el["n1"], el["n2"]
        if break_loops and el["name"][0] in "RC" and el["name"] in {e["name"] for e in circ["elements"] if e["cls"] in ("Rfb", "Cfb")}:
            for a in amps:
                if {n1, n2} == {a["out"], a["inm"]}:
                    fb = f"fb_{a['name']}"
                    fb_nodes[a["name"]] = _node(fb)
                    n1, n2 = (fb if n1 == a["out"] else n1), (fb if n2 == a["out"] else n2)
        if el["kind"] == "V":
            lines.append(f"{el['name']} {_node(n1)} {_node(n2)} 0")
        else:
            lines.append(f"{el['name']} {_node(n1)} {_node(n2)} {N._eng(el['value'])}")
    for a in amps:
        lines.append(f"X{a['name']} {_node(a['inp'])} {_node(a['inm'])} {_node(a['out'])} {_node(cn('/3V3A'))} 0 LT6231")
    info = {"amps": amps, "pins": (_node(cn(circ["adc"][0])), _node(cn(circ["adc"][1]))), "fb": fb_nodes, "vcm": _node(cn("/ADC_VCMA" if spec["channel"] == "RX1" else "/ADC_VCMB")),
            "v3v3a": _node(cn("/3V3A")), "v5vf": _node(cn("/mixer/5VF")), "circ": circ}
    return lines, info


def rail_lines(spec: dict[str, Any], info: dict[str, Any], vcm: float | None = None) -> list[str]:
    return [f"VCC {info['v3v3a']} 0 {spec['v3v3a']}", f"V5VF {info['v5vf']} 0 5.0", f"VVCM {info['vcm']} 0 {ADC.VCM_OUT_TYP_V if vcm is None else vcm}"]


def load_lines(info: dict[str, Any], state: str, ron_sw: float) -> list[str]:
    """The converter's input as ltc2292 Figure 2 draws it, for the loop gain: 15 ohm and 1 pF at each pin, plus the 4 pF behind the switch while tracking."""
    L = []
    for tag, pin in zip("pm", info["pins"]):
        L += [f"RS{tag} {pin} x{tag} {R_SERIES:g}", f"CP{tag} x{tag} 0 {C_PAR_F:.4g}"]
        if state == "track":
            L += [f"RW{tag} x{tag} s{tag} {max(ron_sw, 1e-3):g}", f"CS{tag} s{tag} 0 {C_SAMPLE_F:.4g}"]
    return L


# --------------------------------------------------------------------------------------------------------------------- loop gain jobs
def loop_specs() -> list[dict[str, Any]]:
    base = {"channel": "RX1", "signs": {c: 0 for c in LOOP_CLASSES}, "rout": N.R_OUT_SHEET, "v3v3a": RAILS_3V3A[1], "mode": "dm", "state": "track", "ron_sw": 0.0}
    out = [{**base, "name": "typ", "curve": True}]
    out += [{**base, "name": "cm", "mode": "cm", "curve": True}, {**base, "name": "hold", "state": "hold"}, {**base, "name": "ron100", "ron_sw": 100.0},
            {**base, "name": "rout120", "rout": N.R_OUT_STATES[0]}, {**base, "name": "rout_open", "rout": "open"}]
    for v in RAILS_3V3A:
        for bits in range(2 ** len(LOOP_CLASSES)):
            sg = {c: (1 if (bits >> i) & 1 else -1) for i, c in enumerate(LOOP_CLASSES)}
            out.append({**base, "name": f"c{v:g}_" + "".join("p" if sg[c] > 0 else "m" for c in LOOP_CLASSES), "signs": sg, "v3v3a": v})
    return out


def spec_vcm(spec: dict[str, Any]) -> float:
    return ADC.VCM_OUT_TYP_V


def loop_deck(spec: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    lines, info = channel_lines(spec, break_loops=True)
    L = [f"* if_adc IFA-05: U45 loop gain, {spec['name']} ({spec['channel']}), {spec['mode']} drive, converter input in {spec['state']} state, 3V3A {spec['v3v3a']} V",
         "* U45 is the LT6232 quad; LTspice's LTC2.lib holds the LT6231 of the same die. A 0 V source with an AC test voltage sits in series with each feedback path (Middlebrook voltage",
         "* injection, the loop stays closed at DC: T = -V(out) / V(fb) with fb the feedback network's side); the mixer side is AC-quiet (Norton source at its output resistance behind the pull-ups)."]
    L += lines
    L += rail_lines(spec, info) + load_lines(info, spec["state"], spec["ron_sw"])
    sign = {a["leg"]: (1 if (spec["mode"] == "cm" or a["leg"] == "+") else -1) for a in info["amps"]}
    for a in info["amps"]:
        fb = info["fb"][a["name"]]
        L.append(f"Vinj_{a['name']} {fb} {_node(a['out'])} DC 0 AC {sign[a['leg']]}")
    L += [".lib LTC2.lib", ".ac dec 50 1k 1G", ".save " + " ".join(f"V({_node(a['out'])}) V({info['fb'][a['name']]})" for a in info["amps"]), ".end", ""]
    return "\n".join(L), {"amps": [{"name": a["name"], "out": _node(a["out"]), "fb": info["fb"][a["name"]]} for a in info["amps"]]}


def job_key(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def loop_jobs() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for spec in loop_specs():
        txt, nodes = loop_deck(spec)
        k = job_key(txt.split("\n", 1)[1])
        for j in out:
            if j["key"] == k:
                j["names"].append(spec["name"])
                break
        else:
            out.append({"key": k, "names": [spec["name"]], "spec": spec, "deck": txt, "nodes": nodes, "keep": ["spec"], "curve": bool(spec.get("curve"))})
    return out


# ----------------------------------------------------------------------------------------------------------------------- settling jobs
def settle_specs() -> list[dict[str, Any]]:
    fs = IN.adc_clock()["adc_sample_rate_hz"]
    tone_step = lambda f: 2 * ADC.VIN_MAX_V * math.sin(math.pi * f / fs)  # noqa: E731  largest sample-to-sample change of a full-scale tone
    base = {"channel": "RX1", "signs": {c: 0 for c in LOOP_CLASSES}, "rout": N.R_OUT_SHEET, "v3v3a": RAILS_3V3A[1], "ron_sw": 15.0, "tl_ns": TL_TRACK_NS, "dv": tone_step(2e6), "fs": fs}
    out = [{**base, "name": "typ_2m"}]
    out += [{**base, "name": f"ron{r:g}_fs", "ron_sw": r, "dv": 2 * ADC.VIN_MAX_V} for r in RON_SW_SWEEP]
    out += [{**base, "name": "dv_3m", "dv": tone_step(3e6)}, {**base, "name": "dv_1v", "dv": 1.0}, {**base, "name": "dv_fs", "dv": 2 * ADC.VIN_MAX_V}]
    slow = {c: (1 if c in ("Radc", "Cadc", "Rfb", "Cfb") else -1) for c in LOOP_CLASSES}      # series resistor and the pin capacitors at their high tolerance, the amplifier's gain highest
    out += [{**base, "name": "corner", "signs": slow, "tl_ns": TL_TRACK_NS, "v3v3a": RAILS_3V3A[0], "ron_sw": 100.0},
            {**base, "name": "corner_3m", "signs": slow, "tl_ns": TL_TRACK_NS, "v3v3a": RAILS_3V3A[0], "ron_sw": 100.0, "dv": tone_step(3e6)},
            {**base, "name": "corner_typ_ron", "signs": slow, "tl_ns": TL_TRACK_NS, "v3v3a": RAILS_3V3A[0]},
            {**base, "name": "rail_low", "v3v3a": RAILS_3V3A[0]}, {**base, "name": "rail_high", "v3v3a": RAILS_3V3A[2]}]
    return out


def settle_deck(spec: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    lines, info = channel_lines(spec, break_loops=False)
    t_ns = 1e9 / spec["fs"]
    tl, tp = spec["tl_ns"], t_ns
    th = tp - tl - 0.2
    vcm = ADC.VCM_OUT_TYP_V
    L = [f"* if_adc IFA-05: track-phase settling, {spec['name']} ({spec['channel']}): previous sample {spec['dv']:.4g} V differential from the pin's final value, track {tl:g} ns of {tp:g} ns, 15 ohm + {spec['ron_sw']:g} ohm switch, 4 pF",
         "* CLK low = track (the switch connects the pins to the sampling capacitors), CLK high = hold (the capacitors are charged to the previous sample); the residual is the differential",
         "* capacitor voltage when the switch opens, the pins' final value being zero differential. The gate and the CLK are 0 at t = 0, so the .op is a tracked, settled state (no uic)."]
    L += lines + rail_lines(spec, info)
    L += [f"Vclk clk 0 PULSE(0 1 {tl:g}n 0.1n 0.1n {th:.4g}n {tp:g}n)", "Bclkb clkb 0 V=1-V(clk)", ".model SWT SW(Ron=1 Roff=1G Vt=0.5 Vh=0)".replace("Ron=1 ", f"Ron={max(spec['ron_sw'], 1e-3):g} "),
          ".model SWP SW(Ron=1 Roff=1G Vt=0.5 Vh=0)"]
    for tag, pin, sgn in zip("pm", info["pins"], (1, -1)):
        L += [f"RS{tag} {pin} x{tag} {R_SERIES:g}", f"CP{tag} x{tag} 0 {C_PAR_F:.4g}", f"ST{tag} x{tag} s{tag} clkb 0 SWT", f"CS{tag} s{tag} 0 {C_SAMPLE_F:.4g}",
              f"SP{tag} s{tag} pre{tag} clk 0 SWP", f"VPRE{tag} pre{tag} 0 {vcm + sgn * spec['dv'] / 2:.6g}"]
    L += [".lib LTC2.lib", f".tran 0 {SETTLE_CYCLES * tp:g}n 0 0.05n", ".options plotwinsize=0 numdgt=7 reltol=1e-5 vntol=1e-9 abstol=1e-12",
          f".save V(sp) V(sm) V({info['pins'][0]}) V({info['pins'][1]}) V(clk)", ".end", ""]
    return "\n".join(L), {"cap_p": "sp", "cap_m": "sm", "pin_p": info["pins"][0], "pin_m": info["pins"][1], "tl_ns": tl, "period_ns": tp}


def settle_jobs() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for spec in settle_specs():
        txt, nodes = settle_deck(spec)
        k = job_key(txt.split("\n", 1)[1])
        for j in out:
            if j["key"] == k:
                j["names"].append(spec["name"])
                break
        else:
            out.append({"key": k, "names": [spec["name"]], "spec": spec, "deck": txt, "nodes": nodes, "keep": ["spec"], "cycles": SETTLE_CYCLES})
    return out


def describe_loop(spec: dict[str, Any]) -> str:
    sg = ", ".join(f"{c} {'+' if spec['signs'][c] > 0 else '-' if spec['signs'][c] < 0 else '0'}" for c in LOOP_CLASSES)
    rout = "open" if spec["rout"] == "open" else f"{spec['rout']:g} ohm"
    return f"tolerances {sg}; 3V3A {spec['v3v3a']} V; mixer R_out {rout}; {spec['mode']} drive; converter {spec['state']} state, switch {spec['ron_sw']:g} ohm"


def describe_settle(spec: dict[str, Any]) -> str:
    sg = ", ".join(f"{c} {'+' if spec['signs'][c] > 0 else '-' if spec['signs'][c] < 0 else '0'}" for c in LOOP_CLASSES)
    return f"step {spec['dv']:.3f} V, track {spec['tl_ns']:g} ns, switch {spec['ron_sw']:g} ohm on top of the 15 ohm, 3V3A {spec['v3v3a']} V, tolerances {sg}"


# ------------------------------------------------------------------------------------------------------------------------- results
def _cached(d: pathlib.Path, key: str) -> dict[str, Any] | None:
    p = d / f"{key}.json"
    return json.loads(p.read_text()) if p.is_file() else None


def common_mode() -> dict[str, Any]:
    """Pin common mode and offset by datasheet arithmetic: VCM output tolerance, the bias current through the 10 kohm feedback resistor, offset voltage; the amplifier's input range."""
    rfb = N.build("RX1")["elements"]
    r_fb = next(e["value"] for e in rfb if e["name"] == "R39")
    ib_typ, ib_max = OPA.IB_TYP_UA * 1e-6, OPA.IB_MAX_UA * 1e-6
    vos = OPA.VOS_MAX_UV * 1e-6
    typ = ADC.VCM_OUT_TYP_V
    lo = ADC.VCM_OUT_MIN_V - ib_max * r_fb - vos
    hi = ADC.VCM_OUT_MAX_V + ib_max * r_fb + vos
    return {"typ_v": typ, "typ_shift_v": ib_typ * r_fb, "worst_lo_v": lo, "worst_hi_v": hi, "r_fb_ohm": r_fb, "adc_cm_range_v": (ADC.VIN_CM_MIN_V, ADC.VIN_CM_MAX_V),
            "amp_cm_range_v": (OPA.VCM_3V3_MIN_V, OPA.VCM_3V3_MAX_V), "amp_input_v_lo": ADC.VCM_OUT_MIN_V, "amp_input_v_hi": ADC.VCM_OUT_MAX_V,
            "diff_offset_typ_v": OPA.IB_MATCH_TYP_UA * 1e-6 * r_fb + OPA.VOS_MATCH_TYP_UV * 1e-6,
            "diff_offset_max_v": OPA.IB_MATCH_MAX_UA * 1e-6 * r_fb + OPA.VOS_MATCH_MAX_UV * 1e-6, "adc_offset_max_v": ADC.OFFSET_ERR_MAX_MV * 1e-3}


def analyse() -> dict[str, Any]:
    loops, missing_l = {}, []
    for j in loop_jobs():
        r = _cached(LOOP_DIR, j["key"])
        if r is None:
            missing_l.append("+".join(j["names"]))
            continue
        for nm in j["names"]:
            loops[nm] = r
    sets, missing_s = {}, []
    for j in settle_jobs():
        r = _cached(SETTLE_DIR, j["key"])
        if r is None:
            missing_s.append("+".join(j["names"]))
            continue
        for nm in j["names"]:
            sets[nm] = r
    return {"loops": loops, "settles": sets, "missing": missing_l + missing_s, "cm": common_mode(), "lsb_v": LSB_V}


def loop_summary(a: dict[str, Any]) -> dict[str, Any]:
    """Phase margin: typical, and the least over the corners; the unity-gain frequency and gain margin of the worst."""
    L = a["loops"]
    dm = {k: r for k, r in L.items() if r["spec"]["mode"] == "dm"}

    def pm(r):
        return min(x["pm_deg"] for x in r["amps"].values() if x["pm_deg"] is not None)
    worst_name, worst = min(dm.items(), key=lambda kv: pm(kv[1]))
    corners = {k: r for k, r in dm.items() if k.startswith("c")}
    return {"typ": L["typ"], "typ_pm_deg": pm(L["typ"]), "worst_name": worst_name, "worst": worst, "worst_pm_deg": pm(worst), "n_corners": len(corners),
            "cm_pm_deg": pm(L["cm"]), "hold_pm_deg": pm(L["hold"]), "ron100_pm_deg": pm(L["ron100"]), "rout120_pm_deg": pm(L["rout120"]), "rout_open_pm_deg": pm(L["rout_open"]),
            "min_gm_db": min(x["gm_db"] for r in dm.values() for x in r["amps"].values() if x["gm_db"] is not None), "pm_all": {k: pm(r) for k, r in dm.items()},
            "fc_typ_hz": min(x["fc_hz"] for x in L["typ"]["amps"].values()), "fc_worst_hz": min(x["fc_hz"] for x in worst["amps"].values())}


def settle_summary(a: dict[str, Any]) -> dict[str, Any]:
    S = a["settles"]

    def res_lsb(r):
        return abs(r["residual_v"][-1]) / LSB_V
    for r in S.values():
        r["steady"] = max(abs(r["residual_v"][-k] - r["residual_v"][-k - 1]) for k in range(1, 4)) / LSB_V < SETTLE_STEADY_LSB
    t2m = S["typ_2m"]
    worst_name, worst = max(((k, r) for k, r in S.items() if abs(r["spec"]["dv"] - t2m["spec"]["dv"]) < 1e-9), key=lambda kv: res_lsb(kv[1]))
    fs_name, fs_worst = max(((k, r) for k, r in S.items() if abs(r["spec"]["dv"] - 2 * ADC.VIN_MAX_V) < 1e-9), key=lambda kv: res_lsb(kv[1]))
    d3 = S["dv_3m"]
    return {"typ": t2m, "typ_lsb": res_lsb(t2m), "worst_name": worst_name, "worst": worst, "worst_lsb": res_lsb(worst), "fs_typ_lsb": res_lsb(S["dv_fs"]), "fs_worst_name": fs_name, "fs_worst": fs_worst, "fs_worst_lsb": res_lsb(fs_worst),
            "dv_3m_lsb": res_lsb(d3), "dv_3m_worst_lsb": res_lsb(S["corner_3m"]), "worst_3m_spec": S["corner_3m"]["spec"], "ron_sweep": {r: res_lsb(S[f"ron{r:g}_fs"]) for r in RON_SW_SWEEP}, "all_steady": all(r["steady"] for r in S.values()),
            "kappa_typ": abs(t2m["residual_v"][-1]) / t2m["spec"]["dv"], "kappa_fs": abs(S["dv_fs"]["residual_v"][-1]) / S["dv_fs"]["spec"]["dv"], "kappa_1v": abs(S["dv_1v"]["residual_v"][-1]) / S["dv_1v"]["spec"]["dv"],
            "dv_typ": t2m["spec"]["dv"], "dv_3m": d3["spec"]["dv"]}
