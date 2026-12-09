"""ana-02 step 1: power-up and 12 V removal of the 2-RX board as built (LTC2292 on U8, LP5907-3.0 on U39).

One runner for the 2-RX, from its own netlist. It moves the rail and supervisor model of
analysis/20_adc_2rx_apply/powerup.py (the par-16 AD9238 / RT9013 fallback record, not the board) and replaces
what was specific to the AD9238 with the LTC2292 of the board:
  pins and limits   the LTC2292 pins of powerup_board.ADC_PINS, each with its limit from
                    adi-ltc2293-2292-2291-datasheet (LIMITS below, page cited per number)
  U39 (3V0)         the TI LP5907-3.0 model of powerup_sim.py (as the 1-RX), IN and EN on /3V8
  VCM               the LTC2292 VCMA / VCMB outputs (1.5 V, 4 ohm, p.4) with the capacitors on those nets
  loads             analysis/31_power/sim/currents.json (ana-01), the LTC2292 VDD row for 3V0
  components        every R, C and L value and every connection comes from the export of kicad/ through
                    powerup_board.py (analysis/31_power/netlist.py); a mismatch stops the run

The method is rx1-05 / par-16: an LTspice transient of the whole power tree with every LTC2292 input that
something drives, while 3V0 (the LTC2292 VDD) rises and falls, and the pin voltage and clamp current against the
limits. Steps 2 to 4 of ana-02 add the as-built regulator start-up, the derated capacitors and the corner set;
this file is the model they build on.

Two commands, from the repo root (the sim image has LTspice but no kicad-cli, so the export of kicad/ is
written natively first, to sim/netlist.json, and read from there in the image):
    ./run --native python3 analysis/32_sequencing/powerup.py --netlist-only
    ./run --sim sh -c "xvfb-run -a python3 -u analysis/32_sequencing/powerup.py"
Options: --quick (two corners, no sweeps), --jobs N (parallel LTspice runs, default 10),
--netlist-only (export the netlist of kicad/, check what the model expects against it, write the netlist of one
case to sim/powerup_case.cir; no simulator).
Writes analysis/32_sequencing/sim/powerup.json.

Fix sets (options of ana-02 step 6, none applied to the board):
  none     the board as built
  chosen   F3a (R15 68 ohm and 680 ohm CLK to GND) and F4e (BAT54C from every driven pin to 3V0)
  (step 6, port.py: also f3a, f4e and en, the 3V0 enables of U24 and U23, alone and in pairs, and all three: FIX_FLAGS)
Assumptions, each a corner or a sweep: A1 the clamp diodes of the LTC2292 inputs (weak / typ / strong Is, Rs: the
sheet gives the clamps only in words, Note 3 p.5); A3 the LP5907 output cannot sink (body diode to IN, Is 1e-11,
Rs 0.3 ohm) or follows the TI model; A4 the FPGA control pins pulled up (90 / 330 uA, before configuration) or
driven high through 40 ohm; A5 constant-resistance loads; A6 the LD39200 PG at low VIN; A7 the 12 V rise
time (1 ms) and an instant removal; A8 the clock held high in the slow transients; A9 VCM follows 3V0 / 2 up to
1.5 V (the sheet gives no VCM start-up).
"""
from __future__ import annotations

import json
import math
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
os.environ.setdefault("RX1_PU_WORK", "/tmp/ana02_sequencing_sim")
sys.path.insert(0, str(HERE))
import powerup_sim as P  # noqa: E402
import powerup_board as B  # noqa: E402
import startup as S  # noqa: E402
import bat54c  # noqa: E402

CURRENTS = ROOT / "analysis" / "31_power" / "sim" / "currents.json"
OUT = HERE / "sim" / "powerup.json"
DS = "adi-ltc2293-2292-2291-datasheet"

# ---- LTC2292 limits: written first in limits.py (ana-02 step 3), (value, manifest id, PDF page, what) -----------------
import importlib.util as _ilu  # noqa: E402
_spec = _ilu.spec_from_file_location("seq32_limits", HERE / "limits.py")
LIM = _ilu.module_from_spec(_spec)
sys.modules["seq32_limits"] = LIM            # a dataclass or a pickle of it finds the module by this name
_spec.loader.exec_module(LIM)
LIMITS = LIM.LTC2292
ABS_OVER = LIMITS["abs_over_v"][0]
C_AIN, C_LOGIC = LIMITS["c_ain_f"][0], LIMITS["c_logic_f"][0]
I_CLAMP = {"analog": LIMITS["i_clamp_analog_a"][0], "clock": LIMITS["i_clamp_logic_a"][0],
           "control": LIMITS["i_clamp_logic_a"][0]}
VIH_MIN, VIL_MAX = LIMITS["vih_min_v"][0], LIMITS["vil_max_v"][0]
V_THR = 0.5 * (VIH_MIN + VIL_MAX)         # the sheet gives no threshold: the middle of VIL max and VIH min
CLK_PW_MIN_NS = LIMITS["clk_pw_min_ns"][0]
F_CLK_MHZ = 40.0                          # Y2 40 MHz (netlist value of Y2, analysis/31_power currents.F_ADC)
RO_FPGA_HIGH = 40.0                       # an LVCMOS33 output driving high (assumed)
# Removal time and end of the run. U50 (td up to 28 ms) releases U23, the 1V8 rise takes R45 x C97 (up to 52 ms to 90 %,
# startup.py), then U51 (td up to 28 ms) releases U25: 3V3D is up at about 115 ms in the slowest corner, so the 12 V is
# removed at 150 ms (rx1-05 removed it at 80 ms, with no bypass capacitor on U23).
T_OFF_MS, T_STOP_MS = 150.0, 185.0
F3A = dict(r15=68.0, rsh=680.0)
FIXSETS = ("none", "chosen")
# ana-02 step 6: the three fixes carried from the 1-RX, each alone and in combination (none applied to the board)
#   f3a  R15 68 ohm and a 680 ohm shunt on the CLK node
#   f4e  a BAT54C half from each driven LTC2292 pin node to 3V0
#   en   U24 EN and U23 EN fed from 3V0 through 10k (R308 moves its pull-up end from 3V8 to 3V0, a new 10k for U24)
FIX_FLAGS = {"none": (), "chosen": ("f3a", "f4e"), "f3a": ("f3a",), "f4e": ("f4e",), "en": ("en",),
             "en_f4e": ("en", "f4e"), "en_f3a": ("en", "f3a"), "all": ("f3a", "f4e", "en")}
R_EN24 = 10e3                              # the U24 enable resistor of the fix (1-RX R993), 0402WGF1002TCE
PINS = {k: (v[0], v[2]) for k, v in B.ADC_PINS.items()}     # key -> (label, kind)
NODE_OF = {"ainpa": "pinpa", "ainna": "pinna", "ainpb": "pinpb", "ainnb": "pinnb", "clka": "clk", "clkb": "clk",
           "mux": "mux", "oea": "oea", "oeb": "oeb", "shdna": "shdna", "shdnb": "shdnb"}
BAT_NODES = ("pinpa", "pinna", "pinpb", "pinnb", "clk", "oea", "oeb", "shdna", "shdnb")
CTL_NODES = {k: NODE_OF[k] for k in ("oea", "oeb", "shdna", "shdnb")}


def vals(nl=None) -> dict:
    """Numeric values of the parts the model uses, from the export (ohm, farad, henry)."""
    nl = nl or B.read()
    out = {}
    for ref in B.EXPECT_PARTS:
        v = nl.comps[ref]["value"]
        if ref[0] == "R":
            out[ref] = B.NLM.ohms(v)
        elif ref[0] == "C" and re.match(r"^\s*[0-9]", v):
            out[ref] = B.NLM.farads(v)
        elif ref[0] == "L":
            out[ref] = B.NLM.henries(v)
    return out


def caps_on_net(nl, net: str) -> list:
    """Capacitances (F) of the capacitors from `net` to GND, from the export."""
    out = []
    for ref, pin in nl.nets[net]:
        if ref.startswith("C") and re.match(r"^\s*[0-9]", nl.comps[ref]["value"]) \
                and nl.byref[ref].get("2" if pin == "1" else "1") == "GND":
            out.append(B.NLM.farads(nl.comps[ref]["value"]))
    return out


def load_table(nl=None, which="typ") -> dict:
    """Load per rail, A, from analysis/31_power/sim/currents.json (ana-01). A rail's load is the sum of the rows
    whose last path element is its regulator; 3V8 takes the loads on 3V8 itself and through U20 (the LP5907 of the
    RF chain), without the pull-ups R308 and R104 (modelled as resistors) and the U45 amplifiers (modelled)."""
    rows = json.loads(CURRENTS.read_text())["rows"]
    k = which

    def tot(pred):
        return sum((r[k] if r[k] is not None else (r["typ"] or 0.0)) for r in rows
                   if (r["typ"] is not None or r["max"] is not None) and pred(r)) * 1e-3

    out = {"1V0": (155e-3 + 4e-3) + tot(lambda r: r["path"] == ["1V0"] and r["ref"] != "U30")}   # ICCINTQ + ICCBRAMQ
    out["1V8"] = tot(lambda r: r["path"][-1] == "U23")
    out["3V3A"] = tot(lambda r: r["path"][-1] == "U24" and r["ref"] != "U45")
    out["3V3D"] = tot(lambda r: r["path"][-1] == "U25")
    out["3V0"] = tot(lambda r: r["path"][-1] == "U39")
    # step 2: every regulator is a model now, so each rail carries its own loads: U20 (3V0RF), U22 (5V), U21 (10V)
    out["3V0RF"] = tot(lambda r: r["path"][-1] == "U20")
    out["3V8"] = tot(lambda r: r["rail"] == "3V8" and r["path"][-1] == "3V8" and r["ref"] not in ("R104", "R308"))
    out["5V"] = tot(lambda r: r["path"][-1] == "U22")
    out["5V6"] = tot(lambda r: r["rail"] == "5V6" and r["path"][-1] == "5V6")
    out["10V"] = tot(lambda r: r["path"][-1] == "U21")
    out["12V"] = tot(lambda r: r["path"] == ["12V"])
    return out


def avdd_ma() -> dict:
    """LTC2292 VDD current at 40 Msps, both channels: typ and max (p.5, the ana-01 row of U8 on U39)."""
    rows = json.loads(CURRENTS.read_text())["rows"]
    r = [x for x in rows if x["ref"] == "U8" and x["path"][-1] == "U39"][0]
    return {"typ": r["typ"], "max": r["max"]}


def amp_fs_v(v: dict) -> float:
    """Mixer differential amplitude that drives the LTC2292 to full scale: +/-1 V peak (SENSE at VDD) divided by the
    IF amplifier gain, R29 / (R26 + the mixer source resistance), from the netlist values."""
    gain = v["R29"] / (v["R26"] + P.RS_IF)
    return LIMITS["full_scale_diff_peak_v"][0] / gain


def params(**kw) -> dict:
    p = dict(tss17=3.2, tss18=3.2, tss19=3.2, uvr=P.UVLO_RISE[0], uvf=P.UVLO_FALL[0], tr12=1.0, ton=80.0,
             ld_t90=P.T90_LD_MS[0], von=P.EN_VIL, vpgmin=1.25, if_amp=0.0, diode="typ", ro=P.RO_U6, ipu=P.IRPU[1],
             ty2=0.0, y2_vstart=P.U6_VDD_MIN, t_off=T_OFF_MS, tstop=T_STOP_MS, maxstep_us=5.0, fix="none",
             bat="typ", u39="nosink", iavdd="typ", ctl="pullup", corner="typ",
             tps=dict(vit=P.TPS_VIT[1], hys=P.TPS_HYS[1], td_ms=P.TPS_TD_MS[1]),
             tps2=dict(vit=1.67, hys=P.TPS_HYS[1], td_ms=P.TPS_TD_MS[1]), timeout_s=400, opts="method=gear")
    p.update(kw)
    return p


def corners():
    """The eight power corners of rx1-05: U17 and U18 soft start fast / slow, the LDOs and the LP5907 turn-on fast /
    slow (powerup_sim.power_cases). Step 2 adds the as-built part of each corner: the fast side takes the smallest
    capacitances (rails, bypass and soft-start capacitors) and the smallest R1 of the dividers, the slow side the
    largest (startup.py)."""
    return [(nm, dict(kw, corner="fast" if nm.endswith("f") else "slow")) for nm, kw in P.power_cases()]


CAPK = {"fast": "min", "typ": "typ", "slow": "max"}      # rail capacitance corner of each start-up corner


def pin_block(L, name, node, cpf):
    L += ["C%s %s 0 %gp" % (name, node, cpf * 1e12), "D%su %s v3v0 DCL" % (name, node), "D%sd 0 %s DCL" % (name, node)]


def if_chain(L, tag, vcm, ia, ib, v):
    """One IF chain (the network of the opamp_amp sheet): mixer pair pulled to 5VF, 2.2 uH, 2.2 nF across, 10 nF,
    1k into the inverting input of two LT6232 sections, 10k // 5p feedback, + input on the channel's VCM net.
    Chain 2 is L12 / L13 / U45 A, B; chain 1 is L14 / L15 / U45 C, D."""
    r1, r2, c_x, c_n, c_p, r_in_a, r_in_b, r_f_a, r_f_b, c_f_a, c_f_b, ind_n, ind_p = (
        ("R26", "R28", "C13", "C9", "C16", "R26", "R28", "R29", "R30", "C33", "C34", "L12", "L13") if tag == "2" else
        ("R31", "R38", "C36", "C37", "C38", "R31", "R38", "R39", "R40", "C39", "C40", "L14", "L15"))
    rs = P.RS_IF
    L += ["Esp%s sp%s v5f ctl 0 0.5" % (tag, tag), "Esn%s sn%s v5f ctl 0 -0.5" % (tag, tag),
          "Rsp%s sp%s mp%s %.4f" % (tag, tag, tag, rs), "Rsn%s sn%s mn%s %.4f" % (tag, tag, tag, rs),
          "%s mn%s fn%s %g" % (ind_n, tag, tag, v[ind_n]), "%s mp%s fp%s %g" % (ind_p, tag, tag, v[ind_p]),
          "%s fn%s fp%s %g" % (c_x, tag, tag, v[c_x]), "%s fn%s an%s %g" % (c_n, tag, tag, v[c_n]),
          "%s fp%s ap%s %g" % (c_p, tag, tag, v[c_p]),
          "Rin%s an%s inv%s %g" % (tag, tag, ia, v[r_in_a]), "Rip%s ap%s inv%s %g" % (tag, tag, ib, v[r_in_b]),
          "Rf%s inv%s out%s %g" % (ia, ia, ia, v[r_f_a]), "Cf%s inv%s out%s %g" % (ia, ia, ia, v[c_f_a]),
          "Rf%s inv%s out%s %g" % (ib, ib, ib, v[r_f_b]), "Cf%s inv%s out%s %g" % (ib, ib, ib, v[c_f_b]),
          "XU45%s %s inv%s out%s v3v3a 0 LT6231" % (ia, vcm, ia, ia),
          "XU45%s %s inv%s out%s v3v3a 0 LT6231" % (ib, vcm, ib, ib)]


def lp5907_lines(ref: str, vout: str, mode: str) -> list:
    """U20 or U39: LP5907-3.0 with IN and EN on 3V8 (pins 1 and 3 of both, powerup_board.EXPECT_PINS). `ti` is the
    model as supplied; `nosink` follows it with a one-way element and the pass device's body diode (A3)."""
    if mode == "ti":
        return ["X%s v3v8 v3v8 %s nc%s 0 LP5907_3P0_TRANS" % (ref, vout, ref[1:])]
    i = "v%si" % ref[1:]
    return ["* %s 'nosink': the TI model drives %s; a real LDO cannot sink current, and the body diode takes the output "
            "down to 3V8 + Vf (Is, Rs assumed, A3)" % (ref, i),
            "X%s v3v8 v3v8 %s nc%s 0 LP5907_3P0_TRANS" % (ref, i, ref[1:]), "C%si %s 0 1n" % (ref[1:], i),
            "Bidl%s %s %s I=max(0,V(%s)-V(%s))/50m" % (ref[1:], i, vout, i, vout),
            "Dbody%s %s v3v8 DBODY" % (ref[1:], vout), ".model DBODY D(Is=1e-11 N=1 Rs=0.3 Cjo=0)"]


def netlist(p: dict, loads: dict, fit: dict, inp: dict, ia: dict, v: dict, vcm_c: dict):
    """The whole tree as built. `inp` is startup.load_inputs() (derated capacitances, divider and bypass values of the
    adjustable LD39200, TPS7A4901); p["corner"] (fast / typ / slow) picks the capacitance, the R1 x CBYP of each
    adjustable LD39200 and the soft-start time of U21."""
    corner = p["corner"]
    flags = FIX_FLAGS[p["fix"]]
    en3v0 = "en" in flags
    cap = S.rail_caps_uF(inp, CAPK[corner])
    k = p["ld_t90"] * 1e3 / fit["t90_us"]
    td, tau = fit["td_us"] * k, fit["tau_us"] * k
    is_, rs_ = P.DIODES[p["diode"]]
    ld = lambda vo: "PARAMS: vnom=%g td=%gu tau=%gu von=%g voff=%g vdo=%g ilim=%g vpgmin=%g" % (
        vo, td, tau, p["von"], P.EN_VIL, P.VDO, P.ILIM_LDO, p["vpgmin"])
    iav = ia[p["iavdd"]] * 1e-3
    adj = lambda reg, vin, en, out, pg: S.ldo_adj_lines(reg, inp["ldo_adj"][reg], corner, fit, p, vin, en, out, pg,
                                                       ld_t90_ms=p["ld_t90"])
    tps = inp["tps"]
    L = ["* ana-02 step 2: 2-RX power-up / 12 V removal as built, LTC2292 on U8, LP5907-3.0 on U20 and U39, corner " + corner,
         P.BUCK, P.LD39, S.LD39ADJ, S.TPS7A49, P.TPS3808, ".include lp5907.lib", ".lib LTC2.lib",
         "Vs v12s 0 PWL(0 0 %gm 12)" % p["tr12"], "Rs12 v12s v12x 50m", "S12 v12x v12 toff 0 SW12",
         "Vtoff toff 0 PWL(0 1 %gm 1 %gm 0)" % (p["t_off"], p["t_off"] + 0.001),
         ".model SW12 SW(Ron=1m Roff=1G Vt=0.5 Vh=0.1)", "C12 v12 0 %gu" % cap["12V"],
         "* 12 V direct load: R25 and D3 (the LED branch)", "Rl12 v12 0 %g" % (12.0 / loads["12V"]),
         "* U21 (10V): TPS7A4901, IN and EN on 12 V; the output ramps with the NR/SS capacitor C95 (tSS = 1.4 ms/nF)",
         "XU21 v12 v10 TPS7A49 PARAMS: vset=%g tss=%gm vinmin=%g vdo=%g ilim=%g" % (
             tps["vout_typ_v"], tps["tss_s"][corner] * 1e3, S.VIN_MIN_TPS, S.VDO_TPS[0], S.ILIM_TPS),
         "C10v v10 0 %gu" % cap["10V"], "R10v v10 0 %g" % (tps["vout_typ_v"] / loads["10V"]),
         "XU17 v12 v1v0 BUCK PARAMS: vset=%g tss=%gm uvr=%g uvf=%g ilim=%g" % (P.NOM["1V0"], p["tss17"], p["uvr"], p["uvf"], P.ILIM_BUCK),
         "XU18 v12 v3v8 BUCK PARAMS: vset=%g tss=%gm uvr=%g uvf=%g ilim=%g" % (P.NOM["3V8"], p["tss18"], p["uvr"], p["uvf"], P.ILIM_BUCK),
         "XU19 v12 v5v6 BUCK PARAMS: vset=%g tss=%gm uvr=%g uvf=%g ilim=%g" % (P.NOM["5V6"], p["tss19"], p["uvr"], p["uvf"], P.ILIM_BUCK),
         "C1v0 v1v0 0 %gu" % cap["1V0"], "C3v8 v3v8 0 %gu" % cap["3V8"], "C5v6 v5v6 0 %gu" % cap["5V6"],
         "R1v0 v1v0 0 %g" % (P.NOM["1V0"] / loads["1V0"]), "R3v8 v3v8 0 %g" % (P.NOM["3V8"] / loads["3V8"]),
         "R5v6 v5v6 0 %g" % (P.NOM["5V6"] / loads["5V6"]),
         "* U22 (5V): LD39200 adjustable, IN and EN on 5V6 (R43 / R44 divider, C96 OUT to ADJ); FB13 feeds 5VF",
         "C5v v5v 0 %gu" % cap["5V"], "R5v v5v 0 %g" % (5.0 / loads["5V"])] + adj("U22", "v5v6", "v5v6", "v5v", "pg22") + [
         "* U20 (3V0 of the RF chain) and U39 (3V0 of the ADC): LP5907-3.0, IN and EN on 3V8"]
    L += lp5907_lines("U20", "v3v0r", p["u39"]) + ["C3v0r v3v0r 0 %gu" % cap["3V0RF"], "R3v0r v3v0r 0 %g" % (3.0 / loads["3V0RF"])]
    L += lp5907_lines("U39", "v3v0", p["u39"])
    L += ["C3v0 v3v0 0 %gu" % cap["3V0"],
          "* U24 3V3A (EN on 3V8), U23 1V8 (EN: R308 to 3V8, U50 RESET), U25 3V3D (EN: R104 to 3V8, U23 PG, U51 RESET)",
          "R308 %s en23 %g" % ("v3v0" if en3v0 else "v3v8", v["R308"]), "R104 v3v8 pg23 %g" % v["R104"]]
    if en3v0:
        L += ["* fix en: U24 EN through a new 10k from 3V0; R308 above is returned to 3V0 (the U23 EN pull-up)",
              "Ren24 v3v0 en24 %g" % R_EN24]
    L += adj("U24", "v3v8", "en24" if en3v0 else "v3v8", "v3v3a", "pg24") + adj("U23", "v3v8", "en23", "v1v8", "pg23")
    L += ["* U25 (3V3D): fixed LD39200PU33R, SENSE on OUT, no bypass capacitor; the start-up of Figure 23",
          "XU25 v3v8 pg23 v3v3d pg25 LD39 " + ld(3.3),
          "XU50 v3v8 v1v0 en23 TPS3808 PARAMS: vit=%g hys=%g td=%gm vpor=%g" % (p["tps"]["vit"], p["tps"]["hys"], p["tps"]["td_ms"], P.TPS_VPOR),
          "XU51 v3v8 v1v8 pg23 TPS3808 PARAMS: vit=%g hys=%g td=%gm vpor=%g" % (p["tps2"]["vit"], p["tps2"]["hys"], p["tps2"]["td_ms"], P.TPS_VPOR),
          "C3v3a v3v3a 0 %gu" % cap["3V3A"], "C1v8 v1v8 0 %gu" % cap["1V8"], "C3v3d v3v3d 0 %gu" % cap["3V3D"],
          "R3v3a v3v3a 0 %g" % (3.3 / loads["3V3A"]), "R1v8 v1v8 0 %g" % (1.8 / loads["1V8"]),
          "R3v3d v3v3d 0 %g" % (3.3 / loads["3V3D"]),
          "* LTC2292 VDD (3V0): the converter as a constant resistance, the MODE divider R91 / R92",
          "Ravdd v3v0 0 %g" % (3.0 / iav), "R91 v3v0 mode %g" % v["R91"], "R92 mode 0 %g" % v["R92"],
          "* VCMA, VCMB: LTC2292 outputs, 1.5 V behind 4 ohm (A9: they follow 3V0 / 2 up to 1.5 V), with the board's capacitors",
          "Bvcm vcmx 0 V=limit(0.5*V(v3v0),0,%g)" % LIMITS["vcm_v"][0],
          "Rvcma vcmx vcma %g" % LIMITS["vcm_rout_ohm"][0], "Rvcmb vcmx vcmb %g" % LIMITS["vcm_rout_ohm"][0]]
    for nm, cs in vcm_c.items():
        L += ["CV%s%d vcm%s 0 %g" % (nm, i, nm, c) for i, c in enumerate(cs)]
    L += ["* 5VF: the 5V rail of U22 through FB13 (BLM18PG181, DCR ignored)", "Bv5f v5f 0 V=min(max(V(v5v),0),5)",
          "Bctl ctl 0 V=%g*sin(2*pi*%g*time)*min(V(v5f)/5,1)" % (p["if_amp"], P.F_IF)]
    # chain 2 -> channel A (U45 A out /ADC2- via R41, R99 to AINA-; U45 B out /ADC2+ via R42, R97 to AINA+)
    if_chain(L, "2", "vcmb", "A", "B", v)
    # chain 1 -> channel B (U45 C out /ADC1- via R63, R98 to AINB-; U45 D out /ADC1+ via R64, R100 to AINB+)
    if_chain(L, "1", "vcma", "C", "D", v)
    L += ["R41 outA adcA- 1m", "R42 outB adcA+ 1m", "R63 outC adcB- 1m", "R64 outD adcB+ 1m",
          "R99 adcA- pinna %g" % v["R99"], "R97 adcA+ pinpa %g" % v["R97"],
          "R98 adcB- pinnb %g" % v["R98"], "R100 adcB+ pinpb %g" % v["R100"],
          "C165 pinna 0 %g" % v["C165"], "C163 pinpa 0 %g" % v["C163"], "C164 pinpa pinna %g" % v["C164"],
          "C166 pinnb 0 %g" % v["C166"], "C168 pinpb 0 %g" % v["C168"], "C167 pinpb pinnb %g" % v["C167"],
          ".model DCL D(Is=%g N=1 Rs=%g Cjo=0)" % (is_, rs_)]
    ctl_driven = True
    for nm, (_, kind) in PINS.items():
        pin_block(L, nm, NODE_OF[nm], C_AIN if kind == "analog" else C_LOGIC)
    for nm, node in CTL_NODES.items():
        if p["ctl"] == "pullup":
            L.append("Rpu%s v3v3d %s %g" % (nm, node, 3.3 / p["ipu"]))
        else:
            L.append("Rdr%s v3v3d %s %g" % (nm, node, RO_FPGA_HIGH))
    f3a = "f3a" in flags
    r15 = p.get("r15_ohm") or (F3A["r15"] if f3a else v["R15"])
    L += ["Bf3d f3d 0 V=limit((V(v3v3d)-%g)*50,0,1)" % p["y2_vstart"],
          "Bosc osc 0 V=delay(V(f3d),%gm)*limit((V(v3v3d)-%g)*50,0,1)" % (p["ty2"], P.U6_VDD_MIN),
          "Bclks clks 0 V=V(v3v3d)*V(osc)", "Rou clks u6o %g" % p["ro"], "R15 u6o clk %g" % r15,
          "R21 clk mux %g" % v["R21"]]
    if f3a:
        L.append("R997 clk 0 %g" % (p.get("rsh_ohm") or F3A["rsh"]))
    bat = []
    if "f4e" in flags:
        L.append(bat54c.spice_model("DBAT", P.bat_models()[p["bat"]]))
        bat = list(BAT_NODES)
        L += ["Db%s %s v3v0 DBAT" % (n, n) for n in bat]
    pins = {nm: NODE_OF[nm] for nm in PINS}
    save = (".save V(v12) V(v3v8) V(v5v6) V(v1v0) V(v3v0) V(v3v3a) V(v1v8) V(v3v3d) V(pg23) V(en23) V(vcma) V(vcmb) "
            "V(v5v) V(v10) V(v3v0r) "
            + " ".join("V(%s)" % n for n in sorted(set(pins.values())))
            + " " + " ".join("I(D%s%s)" % (n, s) for n in pins for s in ("u", "d"))
            + "".join(" I(Db%s)" % n for n in bat))
    L += [".options plotwinsize=0 gmin=1e-12 abstol=1e-10 " + p["opts"], save,
          ".tran 0 %gm 0 %gus" % (p["tstop"], p["maxstep_us"]), ".end", ""]
    return "\n".join(L), pins, bat


def clamp_ok(kind: str, i_a: float):
    """True / False against the stated clamp current of the pin kind; None where the sheet states none."""
    lim = I_CLAMP[kind]
    return None if lim is None else bool(i_a < lim)


def pin_metrics(t, vv_all, avdd, iu, idn, t_off):
    out = {}
    for ph, m in (("up", t < t_off), ("down", t >= t_off)):
        tt, vv, aa = t[m], vv_all[m], avdd[m]
        over = vv - (aa + ABS_OVER)
        ia = np.maximum(iu[m], idn[m])
        dt = np.diff(tt, prepend=tt[0])
        k = int(np.argmax(over))
        out[ph] = {"peak_v": float(vv.max()), "min_v": float(vv.min()), "over_v": float(over.max()),
                   "t_over_ms": float(tt[k] * 1e3), "avdd_at_over_v": float(aa[k]),
                   "t_over_us": float(dt[over > 0].sum() * 1e6), "under_v": float(vv.min() + ABS_OVER),
                   "i_adc_ma": float(ia.max() * 1e3)}
    return out


NODE_ALL = dict(P.NODE, **{"5V": "v5v", "10V": "v10", "3V0RF": "v3v0r"})       # rail -> node, with the step-2 rails


def case_result(tag, p, loads, fit, inp, ia, v, vcm_c, save_traces=False) -> dict:
    text, pins, bat = netlist(p, loads, fit, inp, ia, v, vcm_c)
    raw, log = P.run(text, tag, ton_us=p["ton"], timeout=p["timeout_s"])
    t = P.time_axis(raw)
    names = ("v12", "v3v8", "v5v6", "v1v0", "v3v0", "v3v3a", "v1v8", "v3v3d", "pg23", "en23", "vcma", "vcmb",
             "v5v", "v10", "v3v0r")
    w = {n: P.wave(raw, "V(%s)" % n) for n in names + tuple(sorted(set(pins.values())))}
    t_off = p["t_off"] * 1e-3
    res = {"params": dict(p), "pins": {}, "bat_ma": {}, "rails": {}, "falls": {}}
    for nm, node in pins.items():
        res["pins"][nm] = pin_metrics(t, w[node], w["v3v0"], P.wave(raw, "I(D%su)" % nm), P.wave(raw, "I(D%sd)" % nm), t_off)
        res["pins"][nm]["kind"] = PINS[nm][1]
    dt = np.diff(t, prepend=t[0])
    for n in bat:
        i = P.wave(raw, "I(Db%s)" % n)
        res["bat_ma"][n] = {ph: {"peak_ma": float(i[m].max() * 1e3), "min_ma": float(i[m].min() * 1e3),
                                 "t_above_1ma_us": float(dt[m][i[m] > 1e-3].sum() * 1e6)}
                            for ph, m in (("up", t < t_off), ("down", t >= t_off))}
    for r, node in NODE_ALL.items():
        y, vr = w[node], S.NOM[r]
        res["rails"][r] = {"t_start_ms": P._ms(P.first_cross(t, y, 0.1 * vr)), "t_up90_ms": P._ms(P.first_cross(t, y, 0.9 * vr)),
                           "t_up01_ms": P._ms(P.first_cross(t, y, 0.01 * vr)),
                           "v_settled": float(np.interp(t_off - 1e-3, t, y))}
        res["falls"][r] = {"t_fall90_ms": P._ms(P.first_cross(t, y, 0.9 * vr, False, t_off)),
                           "t_fall10_ms": P._ms(P.first_cross(t, y, 0.1 * vr, False, t_off))}
    res["vdd_max_v"] = float(w["v3v0"].max())
    res["vcco_minus_vccaux_max_v"] = float((w["v3v3d"] - w["v1v8"]).max())
    res["vdd_minus_ovdd_max_v"] = float(np.max(np.abs(w["v3v0"] - w["v3v3d"])))
    # DS181 p.8: VCCO - VCCAUX above 2.625 V, time per power cycle (up and down together; limits.time_above_ms)
    tt_ms = t * 1e3
    res["t_vcco_vccaux_above_ms"] = float(LIM.time_above_ms(tt_ms, w["v3v3d"], w["v1v8"]))
    res["t_vcco_vccaux_above_up_ms"] = float(LIM.time_above_ms(tt_ms[t < t_off], w["v3v3d"][t < t_off], w["v1v8"][t < t_off]))
    res["t_3v0_en_ms"] = P._ms(P.first_cross(t, w["v3v0"], P.EN_VIH))      # 3V0 reaches the LD39200 EN high level
    res["t_3v0_vil_ms"] = P._ms(P.first_cross(t, w["v3v0"], P.EN_VIL))     # ... and the low level (the model's start point)
    res["t_u23_en_ms"] = P._ms(P.first_cross(t, w["en23"], P.EN_VIH))
    res["t_1v0_vit_ms"] = P._ms(P.first_cross(t, w["v1v0"], p["tps"]["vit"] * (1 + p["tps"]["hys"])))
    res["t_u25_en_ms"] = P._ms(P.first_cross(t, w["pg23"], P.EN_VIH))
    res["t_1v8_vit_ms"] = P._ms(P.first_cross(t, w["v1v8"], p["tps2"]["vit"] * (1 + p["tps2"]["hys"])))
    res["log_warn"] = bool(re.search(r"timestep too small|singular matrix", log, re.I))
    res["analog_clamp_ok"] = all(clamp_ok("analog", res["pins"][n][ph]["i_adc_ma"] * 1e-3)
                                 for n in pins if PINS[n][1] == "analog" for ph in ("up", "down"))
    if save_traces:
        g_n = 400
        res["traces"] = {}
        for ph, (t0, t1) in (("up", (0.0, 8.0)), ("down", (p["t_off"] - 0.5, p["t_off"] + 6.0))):
            g = np.linspace(t0, t1, g_n)
            tr = {"t_ms": g.round(4).tolist()}
            for n in ("v12", "v3v8", "v5v6", "v3v0", "v3v3a", "v3v3d", "v1v8", "v1v0") + tuple(sorted(set(pins.values()))):
                tr[n] = np.interp(g, t * 1e3, w[n]).round(4).tolist()
            res["traces"][ph] = tr
    return res


def summary(c) -> dict:
    s = {"analog_clamp_ok": c["analog_clamp_ok"], "log_warn": c["log_warn"], "vdd_max_v": c["vdd_max_v"],
         "vcco_minus_vccaux_max_v": c["vcco_minus_vccaux_max_v"], "vdd_minus_ovdd_max_v": c["vdd_minus_ovdd_max_v"]}
    for ph in ("up", "down"):
        s[ph] = {n: {k: c["pins"][n][ph][k] for k in ("peak_v", "over_v", "under_v", "i_adc_ma", "t_over_us")}
                 for n in c["pins"]}
        s[ph]["bat_ma"] = {n: x[ph]["peak_ma"] for n, x in c["bat_ma"].items()}
    s["t_up90_ms"] = {r: c["rails"][r]["t_up90_ms"] for r in c["rails"]}
    s["t_start_ms"] = {r: c["rails"][r]["t_start_ms"] for r in c["rails"]}
    s["t_up01_ms"] = {r: c["rails"][r]["t_up01_ms"] for r in c["rails"]}
    s["t_fall90_ms"] = {r: c["falls"][r]["t_fall90_ms"] for r in c["falls"]}
    s["t_vcco_vccaux_above_ms"] = c["t_vcco_vccaux_above_ms"]
    s["t_vcco_vccaux_above_up_ms"] = c["t_vcco_vccaux_above_up_ms"]
    s["t_fall10_ms"] = {r: c["falls"][r]["t_fall10_ms"] for r in c["falls"]}
    s["v_settled"] = {r: c["rails"][r]["v_settled"] for r in c["rails"]}
    for k in ("t_u23_en_ms", "t_1v0_vit_ms", "t_u25_en_ms", "t_1v8_vit_ms", "t_3v0_en_ms", "t_3v0_vil_ms"):
        s[k] = c[k]
    return s


# ---- steady state: CLK with CLKA, CLKB (and MUX behind R21) on /ADC_CLK ---------------------------------------------
CLK_FIXES = {"before": dict(r15=None, rsh=0.0, bat=False), "f3a": dict(r15=68.0, rsh=680.0, bat=False),
             "f3a_bat": dict(r15=68.0, rsh=680.0, bat=True), "bat": dict(r15=None, rsh=0.0, bat=True)}
TOL_PAIRS = (("nom", 0.0, 0.0), ("hi2", 0.02, -0.02), ("lo2", -0.02, 0.02), ("hi5", 0.05, -0.05), ("lo5", -0.05, 0.05))


def clk_netlist(v3d, v3v0, fix, v, duty=0.5, edge_ns=2.0, bat="typ", diode="typ"):
    f = CLK_FIXES[fix]
    per = 1e3 / F_CLK_MHZ
    tr = edge_ns / 0.8
    pw = duty * per - tr
    is_, rs_ = P.DIODES[diode]
    L = ["* ana-02 step 1 CLK steady state", "V3V0 v3v0 0 %g" % v3v0, "V3D v3d 0 %g" % v3d,
         "Vpls pls 0 PULSE(0 1 0 %gn %gn %gn %gn)" % (tr, tr, pw, per), "Bclks clks 0 V=V(v3d)*V(pls)",
         "Rou clks u6o %g" % P.RO_U6, "R15 u6o clk %g" % (f["r15"] or v["R15"]), "R21 clk mux %g" % v["R21"]]
    if f["rsh"]:
        L.append("R997 clk 0 %g" % f["rsh"])
    L.append(".model DCL D(Is=%g N=1 Rs=%g Cjo=0)" % (is_, rs_))
    for nm in ("clka", "clkb"):
        pin_block(L, nm, "clk", C_LOGIC)
    pin_block(L, "mux", "mux", C_LOGIC)
    save = "V(clk) V(mux) I(Dclkau) I(Dclkad) I(Dclkbu) I(Dclkbd) I(Dmuxu) I(Dmuxd)"
    if f["bat"]:
        L += [bat54c.spice_model("DBAT", P.bat_models()[bat]), "Dbclk clk v3v0 DBAT"]
        save += " I(Dbclk)"
    L += [".save " + save, ".options plotwinsize=0 gmin=1e-12 method=gear",
          ".tran 0 %gn 0 0.02n" % (12 * per), ".end", ""]
    return "\n".join(L)


def crossings(t, y, thr, rising):
    s = (y[:-1] < thr) & (y[1:] >= thr) if rising else (y[:-1] > thr) & (y[1:] <= thr)
    idx = np.nonzero(s)[0]
    return t[idx] + (t[idx + 1] - t[idx]) * (thr - y[idx]) / (y[idx + 1] - y[idx])


def clk_measure(raw, v3v0, has_bat):
    t = P.time_axis(raw)
    vv_all = P.wave(raw, "V(clk)")
    per = 1.0 / (F_CLK_MHZ * 1e6)
    m = t >= t[-1] - 5 * per
    tt, vv = t[m], vv_all[m]
    hi, lo = float(vv.max()), float(vv.min())
    r, f = crossings(tt, vv, V_THR, True), crossings(tt, vv, V_THR, False)
    wh = [float(f[f > a][0] - a) for a in r if (f > a).any()]
    wl = [float(r[r > a][0] - a) for a in f if (r > a).any()]
    i_adc = np.maximum.reduce([P.wave(raw, "I(D%s)" % n)[m] for n in ("clkau", "clkad", "clkbu", "clkbd", "muxu", "muxd")])
    out = {"hi_v": hi, "lo_v": lo, "limit_v": v3v0 + ABS_OVER, "over_v": hi - (v3v0 + ABS_OVER),
           "pw_high_ns": float(np.mean(wh) * 1e9), "pw_low_ns": float(np.mean(wl) * 1e9),
           "adc_clamp_peak_ua": float(i_adc.max() * 1e6), "vih_ok": bool(hi >= VIH_MIN), "vil_ok": bool(lo <= VIL_MAX)}
    out["pw_min_ns"] = min(out["pw_high_ns"], out["pw_low_ns"])
    out["pw_ok"] = bool(out["pw_min_ns"] >= CLK_PW_MIN_NS)
    if has_bat:
        ib = P.wave(raw, "I(Dbclk)")[m]
        out.update(bat_peak_ma=float(ib.max() * 1e3), bat_mean_ua=float(np.trapezoid(ib, tt) / (tt[-1] - tt[0]) * 1e6))
    return out


# ---- verdicts ---------------------------------------------------------------------------------------------------------
def pin_verdicts(sets: dict, steady: dict) -> dict:
    """Per LTC2292 pin: worst clamp current and over-voltage without any fix ('none') and with the chosen set over the
    main set, and the verdict where a clamp current is stated (the analog pins); the other pins carry the number and
    `criterion: open`."""
    out = {}
    for pin, (label, no, kind) in B.ADC_PINS.items():
        row = {"label": label, "pin_no": no, "kind": kind,
               "i_clamp_limit_ma": None if I_CLAMP[kind] is None else I_CLAMP[kind] * 1e3}
        for fx in FIXSETS:
            sub = [s for tag, s in sets.get("main", {}).items() if tag.endswith("_" + fx)]
            have = [s for s in sub if pin in s["up"]]
            row[fx] = None if not have else {
                ph: {"i_adc_ma": max(s[ph][pin]["i_adc_ma"] for s in have),
                     "over_v": max(s[ph][pin]["over_v"] for s in have),
                     "under_v": min(s[ph][pin]["under_v"] for s in have)} for ph in ("up", "down")}
        n = row["none"]
        row["none_ok"] = None if not n else clamp_ok(kind, max(n["up"]["i_adc_ma"], n["down"]["i_adc_ma"]) * 1e-3)
        c = row["chosen"]
        row["chosen_ok"] = None if not c else clamp_ok(kind, max(c["up"]["i_adc_ma"], c["down"]["i_adc_ma"]) * 1e-3)
        row["criterion"] = "stated" if I_CLAMP[kind] is not None else "open"
        out[pin] = row
    by = lambda fx, st="main": {r["supply"]: r for r in steady.get("clk", []) if r["fix"] == fx and r["set"] == st}
    out["_clk"] = {"before_over_v": {k: r["over_v"] for k, r in by("before").items()},
                   "f3a_bat_over_v": {k: r["over_v"] for k, r in by("f3a_bat").items()},
                   "bat_only_over_v": {k: r["over_v"] for k, r in by("bat").items()}}
    return out


# ---- runner ---------------------------------------------------------------------------------------------------------
def build_inputs():
    """Everything the model reads from the board, with the check that the netlist is what the model expects."""
    nl = B.read()
    bad = B.verify(nl)
    if bad:
        raise SystemExit("the netlist differs from what the model expects:\n  " + "\n  ".join(bad))
    inp = S.load_inputs()           # derated capacitances, dividers and bypass capacitors (startup.py)
    vcm_c = {"a": caps_on_net(nl, "/ADC_VCMA"), "b": caps_on_net(nl, "/ADC_VCMB")}
    v = vals(nl)
    return nl, inp, vcm_c, v


def main_netlist_only() -> int:
    nl, inp, vcm_c, v = build_inputs()
    loads, ia, fit = load_table(nl), avdd_ma(), P.fit_ld39200()
    p = params(if_amp=amp_fs_v(v), fix="chosen")
    text, pins, bat = netlist(p, loads, fit, inp, ia, v, vcm_c)
    f = HERE / "sim" / "powerup_case.cir"
    f.parent.mkdir(exist_ok=True)
    f.write_text(text)
    print("loads A:", {k: round(x, 4) for k, x in loads.items()})
    print("caps uF (typ):", {k: round(x, 3) for k, x in S.rail_caps_uF(inp, "typ").items()})
    print("VCM caps F:", vcm_c, " IF full scale at the mixer: %.4f V" % amp_fs_v(v))
    print("wrote %s: %d lines, %d pins, %d BAT54C" % (f.relative_to(ROOT), len(text.splitlines()), len(pins), len(bat)))
    return 0


def main() -> int:
    if "--netlist-only" in sys.argv:
        return main_netlist_only()
    quick = "--quick" in sys.argv
    jobs = int(sys.argv[sys.argv.index("--jobs") + 1]) if "--jobs" in sys.argv else 10
    P.setup_wine()
    P.WORK.mkdir(parents=True, exist_ok=True)
    nl, inp, vcm_c, v = build_inputs()
    loads, ia, fit = load_table(nl), avdd_ma(), P.fit_ld39200()
    amp_fs = amp_fs_v(v)
    cs = corners()
    two = ("u17f_u18f_ldof", "u17s_u18s_ldos")
    if quick:
        cs = [c for c in cs if c[0] in two]
    cd = dict(cs)
    J = []
    for nm, kw in cs:
        for ifn, amp in (("if0", 0.0), ("iffs", amp_fs)):
            for mode in ("nosink", "ti"):
                for fx in FIXSETS:
                    tr = ifn == "iffs" and mode == "nosink" and nm in two
                    J.append(("main", "%s_%s_%s_%s" % (nm, ifn, mode, fx),
                              params(**kw, if_amp=amp, maxstep_us=0.4 if amp else 5.0, u39=mode, fix=fx), tr))
    # ana-02 step 4: the ends of the supervisor delay (TPS3808 td 12 / 28 ms, threshold and hysteresis at their ends) against
    # the fast and the slow power corner; "early" releases as soon as the sheet allows, "late" as late. They join 'main'.
    supd = {"supE": (P.TPS_TD_MS[0], P.TPS_VIT[0], P.TPS_HYS[0]), "supL": (P.TPS_TD_MS[2], P.TPS_VIT[2], P.TPS_HYS[2])}
    SJ_SUP = []
    for sn, (td_, vit_, hys_) in supd.items():
        for nm in two:
            for mode in ("nosink", "ti"):
                for fx in FIXSETS:
                    kw_ = dict(cd[nm], tps=dict(vit=vit_, hys=hys_, td_ms=td_),
                               tps2=dict(vit=1.67 * vit_ / P.TPS_VIT[1], hys=hys_, td_ms=td_))
                    SJ_SUP.append(("main", "%s_%s_if0_%s_%s" % (sn, nm, mode, fx),
                                   params(**kw_, if_amp=0.0, maxstep_us=5.0, u39=mode, fix=fx), False))
    sup_only = "--supervisor" in sys.argv
    if sup_only:
        J = []
    J += SJ_SUP
    if not quick and not sup_only:
        variants = [("clamp_weak", dict(diode="weak")), ("clamp_strong", dict(diode="strong")),
                    ("bat_weak", dict(bat="weak")), ("bat_strong", dict(bat="strong")),
                    ("avdd_max", dict(iavdd="max")), ("ipu_90ua", dict(ipu=P.IRPU[0])), ("ctl_high", dict(ctl="high")),
                    ("y2_late", dict(ty2=P.T_Y2_MS, y2_vstart=2.97))]
        for vn, kw2 in variants:
            for nm in two:
                for mode in ("nosink", "ti"):
                    for fx in FIXSETS:
                        J.append(("sweep_" + vn, "%s_if0_%s_%s" % (nm, mode, fx),
                                  params(**cd[nm], if_amp=0.0, maxstep_us=5.0, u39=mode, fix=fx, **kw2), False))

    def one(job):
        sname, tag, p, tr = job
        c = case_result("a02_%s_%s" % (sname, tag), p, loads, fit, inp, ia, v, vcm_c, save_traces=tr)
        s = summary(c)
        worst = lambda ph: max(s[ph][n]["i_adc_ma"] for n in c["pins"] if n in PINS and PINS[n][1] == "analog")
        wover = lambda ph: max(s[ph][n]["over_v"] for n in c["pins"])
        print("%-18s %-36s analog clamp mA up %8.3g down %8.3g | over V up %+.3f down %+.3f | 3V0 %.3f" % (
            sname, tag, worst("up"), worst("down"), wover("up"), wover("down"), s["v_settled"]["3V0"]), flush=True)
        return sname, tag, c, s

    with ThreadPoolExecutor(max_workers=jobs) as ex:
        done = list(ex.map(one, J))

    if sup_only:                                   # --supervisor: add the supervisor-end cases to the stored result
        res = json.loads(OUT.read_text())
        bad = []
        for sname, tag, c, s in done:
            res["sets"].setdefault(sname, {})[tag] = s
            ok = (abs(s["v_settled"]["3V0"] - 3.0) < 0.06 and s["t_up90_ms"]["3V3D"] is not None
                  and s["t_up90_ms"]["3V3D"] < T_OFF_MS and not s["log_warn"])
            res["checks"].append({"what": "%s %s: settles, 3V3D up before the removal, no warning" % (sname, tag), "ok": bool(ok)})
            if not ok:
                bad.append(tag)
        res["verdict"] = pin_verdicts(res["sets"], res["steady"])
        OUT.write_text(json.dumps(res, separators=(",", ":"), default=float))
        print("supervisor cases: %d, failing checks: %s" % (len(done), bad))
        return 1 if bad else 0

    sup = {pn: (3.3 * (1 + a), 3.0 * (1 + b_)) for pn, a, b_ in TOL_PAIRS}
    SJ = [("clk", "main", pn, fx) for pn in sup for fx in CLK_FIXES]

    def one_ss(j):
        _, sname, pn, fx = j
        v3d, v3v0 = sup[pn]
        raw, _ = P.run(clk_netlist(v3d, v3v0, fx, v), "a02clk_%s_%s_%s" % (sname, pn, fx), timeout=240)
        r = clk_measure(raw, v3v0, CLK_FIXES[fx]["bat"])
        r.update(set=sname, supply=pn, v3v3d=v3d, v3v0=v3v0, fix=fx)
        return r

    with ThreadPoolExecutor(max_workers=jobs) as ex:
        clk = list(ex.map(one_ss, SJ))
    steady = {"clk": clk}
    res = {"source": "analysis/32_sequencing/powerup.py", "board": B.facts(nl), "fit": fit, "loads_a": loads,
           "caps_uf": {k: S.rail_caps_uF(inp, k) for k in ("min", "typ", "max")}, "avdd_ma": ia, "if_amp_fs_v": amp_fs, "t_off_ms": T_OFF_MS, "tstop_ms": T_STOP_MS,
           "f3a": F3A, "fixsets": list(FIXSETS),
           "limits": {k: {"value": x[0], "source": x[1], "page": x[2], "what": x[3]} for k, x in LIMITS.items()},
           "bat54c": P.bat_models(), "adc_clamp": {k: {"Is": x[0], "Rs": x[1]} for k, x in P.DIODES.items()},
           "sets": {}, "cases": {}, "steady": steady, "checks": []}
    for sname, tag, c, s in done:
        res["sets"].setdefault(sname, {})[tag] = s
        if "traces" in c:
            res["cases"][tag] = {"params": c["params"], "traces": c["traces"]}
    res["verdict"] = pin_verdicts(res["sets"], steady)
    chk = []
    for sname, tag, c, s in done:
        v3 = s["v_settled"]["3V0"]
        chk.append(("%s %s: 3V0 settles at 3.0 V within the LP5907 +/-2 %% (%.3f V)" % (sname, tag, v3), abs(v3 - 3.0) < 0.06))
        chk.append(("%s %s: 3V8 settles at its set voltage (%.3f V)" % (sname, tag, s["v_settled"]["3V8"]),
                    abs(s["v_settled"]["3V8"] - P.NOM["3V8"]) < 0.1))
        chk.append(("%s %s: 3V3D comes up before the removal" % (sname, tag),
                    s["t_up90_ms"]["3V3D"] is not None and s["t_up90_ms"]["3V3D"] < T_OFF_MS))
        chk.append(("%s %s: no simulator timestep or matrix warning" % (sname, tag), not s["log_warn"]))
    for r in clk:
        chk.append(("CLK %s %s: pulse widths add to the period (%.2f ns)" % (r["fix"], r["supply"],
                    r["pw_high_ns"] + r["pw_low_ns"]), abs(r["pw_high_ns"] + r["pw_low_ns"] - 25.0) < 0.1))
    res["checks"] = [{"what": w_, "ok": bool(ok)} for w_, ok in chk]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, separators=(",", ":"), default=float))
    bad = [w_ for w_, ok in chk if not ok]
    for w_ in bad:
        print("CHECK FAIL", w_)
    print("checks: %d pass, %d fail" % (len(chk) - len(bad), len(bad)))
    print("wrote %s (%d LTspice runs)" % (OUT.relative_to(ROOT), P._RUN["n"]))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
