"""par-16 step 4: power-up and 12 V removal of the AD9238 on the 2-RX board, RT9013-30 on U39 at AVDD 3.0 V.

The rx1-05 method (analysis/15_rx1_powerup/powerup_sim.py, chosen_sim.py, clock_sim.py): an LTspice transient of the
whole power tree with every AD9238 input that something drives, checked against its absolute maximum, AGND - 0.3 V to
AVDD + 0.3 V (adi-ad9238-datasheet p.7 Table 5), while AVDD (3V0, U39) rises and falls; the pass mark is the clamp
current: no more than the 10 uA logic input current of p.6 Table 3 into the AD9238's own clamp diodes.

Runs in the fmcw3-sim image, from the repo root (reads sim/powerup_board.json, written natively by powerup_board.py):
    ./run --sim sh -c "xvfb-run -a python3 -u analysis/20_adc_2rx_apply/powerup.py"
Options: --quick (two corners of the main set, no sweeps), --jobs N (parallel LTspice runs, default 10),
--verdict-only (recompute the verdict of the stored sim/powerup.json, no simulator: ./run --native python3 ...).
Writes analysis/20_adc_2rx_apply/sim/powerup.json; the step 10 report reads it without the simulator.

The circuit is kicad/ (2-RX, the par-12 / par-17 state, sim/powerup_board.json) with the par-16 change as the
directive and par-15 set it (option A2, the user 2026-12-02):
  U17, U18, U19   LMR51420 behavioural (powerup_sim.BUCK), as rx1-05
  U39 (3V0)       RT9013-30 behavioural (RT9013 below), IN and EN on /3V8 (U39.1, U39.3): richtek-rt9013-datasheet
                  p.3 (VIN 2.2 to 5.5 V, VOUT +/-2 %, ILIM 0.5 / 0.6 / 0.85 A, dropout 250 / 400 mV at 500 mA),
                  p.4 (EN VIL 0.6 V max, VIH 1.6 V min), p.1 (turn-on under 40 us), p.5 (start-up plot, about 15 us),
                  p.2 (block diagram: a PMOS pass device and an output pull-down switched by POR/EN; its resistance is
                  not given). No Richtek SPICE model is on file.
  U24 (3V3A)      LD39200, EN on /3V8 (U24.6): on the 2-RX 3V3A is not ordered after 3V0 (the 1-RX rx1-seq change is
                  1-RX only)
  U23 (1V8)       LD39200, EN node Net-(U23-EN): R308 10k to /3V8 and the U50 TPS3808G09 RESET (par-12)
  U25 (3V3D)      LD39200, EN node Net-(U23-PG): R104 10k to /3V8, the U23 PG and the U51 TPS3808G18 RESET (par-12)
  U22 (5V)        mixer IF pull-up rail, as rx1-05 (instant, 0.25 V dropout under 5V6)
  U45 A..D        LT6231 subcircuit (LTC2.lib) on /3V3A, two identical IF chains (C9/C16/C13/L12/L13 and
                  C37/C38/C36/L14/L15, 1k / 10k / 5p), each biased by its own 1k / 1k divider from 3V0 with 2.2 uF +
                  2 x 100 nF (par-15 VCM proposal on /ADC_VCMA and /ADC_VCMB); R97..R100 49.9 ohm, C163..C168 100 pF
  AD9238 inputs   VIN+_A, VIN-_A (R97, R99 from U45 B, A), VIN+_B, VIN-_B (R100, R98 from U45 D, C): 7 pF each (p.4)
                  CLK_A, CLK_B: both on /ADC_CLK (U6 CLK2 on 3V3D through FB1, RO 20 ohm, R15), 2 pF each (p.6)
                  OEB_A, OEB_B, PDWN_A, PDWN_B: U30 B2, P1, B1, N2 directly (par-15 pin map, A2); PUDC_B is tied low
                  (R70 0 ohm), so before configuration each pin is pulled up to VCCO (3V3D) by 90 to 330 uA
                  (amd-ds181-artix7-datasheet p.3); 2 pF each (p.6)
                  each with a clamp diode to AVDD and to AGND at the pin (p.14 Figures 29 and 31; OEB and PDWN are not
                  drawn, the same structure is assumed)
  Straps          DFS, DCS, MUX_SELECT (A2: high) on AVDD; SENSE, SHARED_REF on AGND: tied to a rail, never outside it
  AVDD load       191.7 mA typ / 232.7 mA bound at 40 MSPS (analysis/16_adc_2rx/sim/power.json), constant resistance
  3V0 caps        par-15 placement: C222 becomes the 10 uF, C223, C224, C24, C27 0.1 uF, C249 1 uF: 11.4 uF; today's
                  2.4 uF as a sweep. 3V3D gains the DRVDD 10 uF + 0.1 uF (C1004, C1003): 82.67 uF
Fix sets:
  none     R15 33 ohm, no diode (the 2-RX as it would be with the AD9238 and nothing else)
  chosen   F3a (R15 68 ohm, 680 ohm CLK to GND) and F4e (BAT54C, bat54c.py fit, an anode on every driven pin:
           VIN+_A, VIN-_A, VIN+_B, VIN-_B, CLK, PDWN_A, PDWN_B, OEB_A, OEB_B; cathodes on 3V0)
  strap    as chosen, with OEB_A, OEB_B, PDWN_A, PDWN_B tied to AGND (no FPGA drive, no diode on them); not taken:
           the user (2026-12-02) keeps the four pins FPGA-driven, the chosen set (decision() records it)
  f4e      (sweep only) the F4e diodes with R15 33 ohm and no R997: is F3a needed once the diodes are there?
Sets: main = 8 power corners x mixer IF zero / full scale x U39 pull-down none / 30 ohm x none, chosen, strap; the
sweeps run on the fastest and slowest corner with the IF at zero (the main set shows what the IF changes) and both U39
modes. Steady state at 40 MSPS: CLK (both inputs on the net) for R15 33 ohm, F3a, F3a + BAT54C and BAT54C alone, at
nominal and +/-2 % / +/-5 % supplies; one control pin held high (pulled up or driven) with and without a BAT54C.
Assumptions, each a corner or a sweep: A1 the AD9238 clamp Is / Rs (weak, typ, strong, as rx1-05); A2 the RT9013 turn-on
level (EN VIH 1.6 V, or the 2.2 V operating minimum) and time (15 or 40 us); A3 the RT9013 output pull-down (none, or
30 ohm while disabled) and its PMOS body diode from OUT to IN (Is 1e-11, Rs 0.3 ohm, as rx1-05 A9); A4 the FPGA
control pins: pulled up (90 / 330 uA, before configuration) for the transients, or driven high through 40 ohm (an
LVCMOS33 output, assumed); A5 constant-resistance loads; A6 the LD39200 PG at low VIN (VPGMIN sweep); A7 the 12 V
rise time (1 ms) and an instant removal; A8 the clock held high in the slow transients (rx1-05 A8).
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
os.environ.setdefault("RX1_PU_WORK", "/tmp/par16_powerup_sim")
sys.path.insert(0, str(ROOT / "analysis" / "15_rx1_powerup"))
import powerup_sim as P  # noqa: E402
import bat54c  # noqa: E402

BOARD = HERE / "sim" / "powerup_board.json"
POWER = ROOT / "analysis" / "16_adc_2rx" / "sim" / "power.json"
CURRENTS = ROOT / "analysis" / "12_rail_loads" / "sim" / "currents.json"
OUT = HERE / "sim" / "powerup.json"

# ---- datasheet numbers (manifest id, PDF page) ------------------------------------------------------------------
ABS_OVER = 0.3                 # AD9238 inputs AGND - 0.3 V to AVDD + 0.3 V (adi-ad9238-datasheet p.7 Table 5)
C_VIN, C_LOGIC = 7e-12, 2e-12  # analog input capacitance (p.4 Table 1), logic input capacitance (p.6 Table 3)
I_LOGIC_MAX = 10e-6            # logic input current +/-10 uA (p.6 Table 3): the pass mark for clamp current
VIH_MIN, VIL_MAX = 2.0, 0.8    # p.6 Table 3
V_THR = 1.4                    # middle of VIL max and VIH min (the sheet gives no threshold)
CLK_PW_MIN_NS = 6.2            # AD9238BST-65 CLK pulse width high and low, min (p.6 Table 4)
F_CLK_MHZ = 40.0               # the 2-RX sample rate (adc.vhd, par-15)
DVDD_AVDD_MAX = 3.9            # AVDD to DRVDD -3.9 to +3.9 V (p.7)
RT_TOL = 0.02                  # RT9013 output accuracy (richtek-rt9013-datasheet p.3)
RT_ILIM = (0.5, 0.6, 0.85)     # current limit, VIN 2.7 to 5.5 V (p.3)
RT_RON = (0.5, 0.8)            # dropout 250 typ / 400 max mV at 500 mA (p.3) as a resistance
RT_EN_VIL, RT_EN_VIH = 0.6, 1.6        # EN logic low max, high min (p.4)
RT_VIN_MIN = 2.2                       # operating input minimum (p.3)
RT_T90_US = (15.0, 40.0)               # start-up: about 15 us in the p.5 plot; "less than 40 us" (p.1)
RT_RDIS = 30.0                         # the output pull-down of the p.2 block diagram: resistance not given, assumed
LD_TOL = 0.02                          # LD39200 accuracy (st-ld39200-datasheet p.7)
RO_FPGA_HIGH = 40.0                    # an LVCMOS33 output driving high (assumed)
T_OFF_MS, T_STOP_MS = 80.0, 115.0      # U50 td 28 ms + U51 td 28 ms in series (as rx1-05 F1d)
F3A = dict(r15=68.0, rsh=680.0)
FIXSETS = ("none", "chosen", "strap")
VIN_PINS = {"vinpa": "pinpa", "vinna": "pinna", "vinpb": "pinpb", "vinnb": "pinnb"}
CLK_PINS = {"clka": "clk", "clkb": "clk"}
CTL_PINS = {"oeba": "oeba", "oebb": "oebb", "pdwna": "pdwna", "pdwnb": "pdwnb"}
PIN_LABEL = {"vinpa": "VIN+_A", "vinna": "VIN-_A", "vinpb": "VIN+_B", "vinnb": "VIN-_B", "clka": "CLK_A",
             "clkb": "CLK_B", "oeba": "OEB_A", "oebb": "OEB_B", "pdwna": "PDWN_A", "pdwnb": "PDWN_B"}
PIN_NO = {"vinpa": 2, "vinna": 3, "vinpb": 15, "vinnb": 14, "clka": 63, "clkb": 18, "oeba": 59, "oebb": 22,
          "pdwna": 60, "pdwnb": 21}             # adi-ad9238-datasheet p.9 Table 6
BAT_NODES = ("pinpa", "pinna", "pinpb", "pinnb", "clk", "pdwna", "pdwnb", "oeba", "oebb")


def board() -> dict:
    return json.loads(BOARD.read_text())


def avdd_ma() -> dict:
    a = json.loads(POWER.read_text())["ad9238"]
    return {"typ": a["avdd_typ_mA"], "bound": a["avdd_bound_mA"]}


def caps(b: dict) -> dict:
    """Lumped capacitance per rail, uF: the board, with the par-16 changes of par-15's placement."""
    c = {k: v["uF"] for k, v in b["caps_uF"].items()}
    out = {k: c[k] for k in ("12V", "3V8", "5V6", "1V0", "3V3A", "1V8", "3V3D")}
    # 3V0: C222 1 uF -> 10 uF (route.py PLACE: "C222 as the 10 uF"); C223, C224, C24, C27, C249 stay
    out["3V0"] = round(c["3V0"] - 1.0 + 10.0, 4)
    out["3V0_today"] = c["3V0"]
    out["3V3D"] = round(c["3V3D"] + 10.0 + 0.1, 4)        # DRVDD C1004 10 uF and C1003 0.1 uF (route.py)
    return out


def load_table() -> dict:
    """Typical load per rail, A: analysis/12_rail_loads 2rx rows, U8 replaced by the AD9238 (power.json)."""
    d = json.loads(CURRENTS.read_text())["boards"]["2rx"]["rows"]
    ad = {r["path"][-1]: r for r in json.loads(POWER.read_text())["changed_rows"]["ad9238"] if r["ref"] == "U8"}
    out = {"1V0": 155e-3 + 4e-3 + 6e-6}

    def tot(pred):
        return sum(r["typ"] for r in d if r["typ"] is not None and pred(r)) * 1e-3

    out["1V8"] = tot(lambda r: r["path"][-1] == "U23")
    out["3V3A"] = tot(lambda r: r["path"][-1] == "U24" and r["ref"] != "U45")
    out["3V3D"] = tot(lambda r: r["path"][-1] == "U25" and r["ref"] != "U8") + ad["U25"]["typ"] * 1e-3
    out["3V8"] = tot(lambda r: r["rail"] == "3V8" and r["path"][-1] in ("3V8", "U20") and r["ref"] != "R104")
    out["5V6"] = tot(lambda r: r["rail"] == "5V6")
    return out


# ---- the RT9013 behavioural model ---------------------------------------------------------------------------------
RT9013 = """.subckt RT9013 in out params: vnom=3.0 von=1.6 voff=0.6 t90=40u ron=0.8 ilim=0.6 rdis=1G
* EN is tied to IN (U39.3 on /3V8): the part runs from IN > von and stops below voff
Vone one 0 1
Sen one enb in 0 SWEN
Ren enb 0 1k
.model SWEN SW(Ron=1 Roff=1G Vt={(von+voff)/2} Vh={max((von-voff)/2,1m)})
* start-up: the target rises with 90 % at t90 (single exponential), the pass device is a one-way current
Rt enb r {t90/2.302585/1u}
Cr r 0 1u
Etgt tgt 0 VALUE={vnom*min(V(r),1)}
Bo in out I=limit(V(enb),0,1)*limit(min((V(tgt)-V(out))/20m,(V(in)-V(out))/{ron}),0,{ilim})
* PMOS body diode, OUT to IN (Is, Rs assumed as rx1-05 A9)
Dbody out in DBODY
.model DBODY D(Is=1e-11 N=1 Rs=0.3 Cjo=0)
* output pull-down while disabled (p.2 block diagram; resistance assumed)
Sdis out 0 0 enb SWDIS
.model SWDIS SW(Ron={rdis} Roff=1G Vt=-0.5 Vh=0.01)
.ends
"""


def params(**kw) -> dict:
    p = dict(tss17=3.2, tss18=3.2, tss19=3.2, uvr=P.UVLO_RISE[0], uvf=P.UVLO_FALL[0], tr12=1.0, ld_t90=P.T90_LD_MS[0],
             von=P.EN_VIL, vpgmin=1.25, if_amp=0.0, diode="typ", ro=P.RO_U6, ipu=P.IRPU[1], ty2=0.0,
             y2_vstart=P.U6_VDD_MIN, t_off=T_OFF_MS, tstop=T_STOP_MS, maxstep_us=5.0, fix="none", bat="typ",
             u39="nodis", rt_von=RT_EN_VIH, rt_voff=RT_EN_VIL, rt_t90=RT_T90_US[0], rt_ron=RT_RON[1], rt_ilim=RT_ILIM[1],
             iavdd="typ", c3v0="par15", ctl="pullup", tps=dict(vit=P.TPS_VIT[1], hys=P.TPS_HYS[1], td_ms=P.TPS_TD_MS[1]),
             tps2=dict(vit=1.67, hys=P.TPS_HYS[1], td_ms=P.TPS_TD_MS[1]), timeout_s=400, opts="method=gear")
    p.update(kw)
    return p


def corners():
    """The eight power corners of rx1-05 (U17 and U18 soft start fast / slow, the LDOs fast / slow); the RT9013 follows
    the LDO end: fast = on from EN VIH 1.6 V in 15 us, slow = from the 2.2 V operating minimum in 40 us."""
    out = []
    for nm, kw in P.power_cases():
        slow = nm.endswith("ldos")
        kw = dict(kw)
        kw.pop("ton", None)
        kw.update(rt_von=RT_VIN_MIN if slow else RT_EN_VIH, rt_voff=(RT_VIN_MIN - 0.1) if slow else RT_EN_VIL,
                  rt_t90=RT_T90_US[1 if slow else 0])
        out.append((nm, kw))
    return out


def pin_block(L, name, node, cpf):
    L += ["C%s %s 0 %gp" % (name, node, cpf * 1e12), "D%su %s v3v0 DCL" % (name, node), "D%sd 0 %s DCL" % (name, node)]


def mixer_chain(L, tag, vcm, ia, ib, oa, ob, ctl):
    """One IF chain (rx1-05 network): mixer pair pulled to 5VF, L, C across, 10 nF, 1k into the inverting input of two
    LT6231 sections, 10k // 5p feedback, + input on the channel's VCM node."""
    rs = P.RS_IF
    L += ["Esp%s sp%s v5f %s 0 0.5" % (tag, tag, ctl), "Esn%s sn%s v5f %s 0 -0.5" % (tag, tag, ctl),
          "Rsp%s sp%s mp%s %.4f" % (tag, tag, tag, rs), "Rsn%s sn%s mn%s %.4f" % (tag, tag, tag, rs),
          "Ln%s mn%s fn%s 2.2u" % (tag, tag, tag), "Lp%s mp%s fp%s 2.2u" % (tag, tag, tag),
          "Cx%s fn%s fp%s 2.2n" % (tag, tag, tag), "Cn%s fn%s an%s 10n" % (tag, tag, tag),
          "Cp%s fp%s ap%s 10n" % (tag, tag, tag),
          "Rin%s an%s inv%s 1k" % (tag, tag, ia), "Rip%s ap%s inv%s 1k" % (tag, tag, ib),
          "Rf%s inv%s out%s 10k" % (ia, ia, ia), "Cf%s inv%s out%s 5p" % (ia, ia, ia),
          "Rf%s inv%s out%s 10k" % (ib, ib, ib), "Cf%s inv%s out%s 5p" % (ib, ib, ib),
          "XU45%s %s inv%s out%s v3v3a 0 LT6231" % (ia, vcm, ia, ia),
          "XU45%s %s inv%s out%s v3v3a 0 LT6231" % (ib, vcm, ib, ib)]


def netlist(p: dict, loads: dict, fit: dict, cap: dict, ia: dict) -> str:
    k = p["ld_t90"] * 1e3 / fit["t90_us"]
    td, tau = fit["td_us"] * k, fit["tau_us"] * k
    is_, rs_ = P.DIODES[p["diode"]]
    ld = lambda v: "PARAMS: vnom=%g td=%gu tau=%gu von=%g voff=%g vdo=%g ilim=%g vpgmin=%g" % (
        v, td, tau, p["von"], P.EN_VIL, P.VDO, P.ILIM_LDO, p["vpgmin"])
    c3v0 = cap["3V0"] if p["c3v0"] == "par15" else cap["3V0_today"]
    iav = ia[p["iavdd"]] * 1e-3
    rdis = RT_RDIS if p["u39"] == "dis" else 1e9
    L = ["* par-16 step 4: 2-RX power-up / 12 V removal, AD9238 with U39 RT9013-30",
         P.BUCK, P.LD39, P.TPS3808, RT9013, ".lib LTC2.lib",
         "Vs v12s 0 PWL(0 0 %gm 12)" % p["tr12"], "Rs12 v12s v12x 50m", "S12 v12x v12 toff 0 SW12",
         "Vtoff toff 0 PWL(0 1 %gm 1 %gm 0)" % (p["t_off"], p["t_off"] + 0.001),
         ".model SW12 SW(Ron=1m Roff=1G Vt=0.5 Vh=0.1)", "C12 v12 0 %gu" % cap["12V"], "Rl12 v12 0 1G",
         "XU17 v12 v1v0 BUCK PARAMS: vset=%g tss=%gm uvr=%g uvf=%g ilim=%g" % (P.NOM["1V0"], p["tss17"], p["uvr"], p["uvf"], P.ILIM_BUCK),
         "XU18 v12 v3v8 BUCK PARAMS: vset=%g tss=%gm uvr=%g uvf=%g ilim=%g" % (P.NOM["3V8"], p["tss18"], p["uvr"], p["uvf"], P.ILIM_BUCK),
         "XU19 v12 v5v6 BUCK PARAMS: vset=%g tss=%gm uvr=%g uvf=%g ilim=%g" % (P.NOM["5V6"], p["tss19"], p["uvr"], p["uvf"], P.ILIM_BUCK),
         "C1v0 v1v0 0 %gu" % cap["1V0"], "C3v8 v3v8 0 %gu" % cap["3V8"], "C5v6 v5v6 0 %gu" % cap["5V6"],
         "R1v0 v1v0 0 %g" % (P.NOM["1V0"] / loads["1V0"]), "R3v8 v3v8 0 %g" % (P.NOM["3V8"] / loads["3V8"]),
         "R5v6 v5v6 0 %g" % (P.NOM["5V6"] / loads["5V6"]),
         "* U39 RT9013-30, IN and EN on 3V8",
         "XU39 v3v8 v3v0 RT9013 PARAMS: vnom=3.0 von=%g voff=%g t90=%gu ron=%g ilim=%g rdis=%g" % (
             p["rt_von"], p["rt_voff"], p["rt_t90"], p["rt_ron"], p["rt_ilim"], rdis),
         "C3v0 v3v0 0 %gu" % c3v0,
         "* U24 3V3A (EN on 3V8), U23 1V8 (EN: R308 to 3V8, U50 RESET), U25 3V3D (EN: R104 to 3V8, U23 PG, U51 RESET)",
         "R308 v3v8 en23 10k", "R104 v3v8 pg23 10k",
         "XU24 v3v8 v3v8 v3v3a pg24 LD39 " + ld(3.3), "XU23 v3v8 en23 v1v8 pg23 LD39 " + ld(1.8),
         "XU25 v3v8 pg23 v3v3d pg25 LD39 " + ld(3.3),
         "XU50 v3v8 v1v0 en23 TPS3808 PARAMS: vit=%g hys=%g td=%gm vpor=%g" % (p["tps"]["vit"], p["tps"]["hys"], p["tps"]["td_ms"], P.TPS_VPOR),
         "XU51 v3v8 v1v8 pg23 TPS3808 PARAMS: vit=%g hys=%g td=%gm vpor=%g" % (p["tps2"]["vit"], p["tps2"]["hys"], p["tps2"]["td_ms"], P.TPS_VPOR),
         "C3v3a v3v3a 0 %gu" % cap["3V3A"], "C1v8 v1v8 0 %gu" % cap["1V8"], "C3v3d v3v3d 0 %gu" % cap["3V3D"],
         "R3v3a v3v3a 0 %g" % (3.3 / loads["3V3A"]), "R1v8 v1v8 0 %g" % (1.8 / loads["1V8"]),
         "R3v3d v3v3d 0 %g" % (3.3 / loads["3V3D"]),
         "* AVDD: the AD9238 (constant resistance) and one 1k / 1k VCM divider per channel",
         "Ravdd v3v0 0 %g" % (3.0 / iav),
         "RVA1 v3v0 vcma 1k", "RVA2 vcma 0 1k", "CVA1 vcma 0 2.2u", "CVA2 vcma 0 100n", "CVA3 vcma 0 100n",
         "RVB1 v3v0 vcmb 1k", "RVB2 vcmb 0 1k", "CVB1 vcmb 0 2.2u", "CVB2 vcmb 0 100n", "CVB3 vcmb 0 100n",
         "Bv5f v5f 0 V=min(max(V(v5v6)-%g,0),5)" % P.VDO,
         "Bctl ctl 0 V=%g*sin(2*pi*%g*time)*min(V(v5f)/5,1)" % (p["if_amp"], P.F_IF)]
    # chain 2 (IF2, U45 A/B, VCMB) -> channel A: U45A out /ADC2- -> R99 -> VIN-_A; U45B out /ADC2+ -> R97 -> VIN+_A
    mixer_chain(L, "2", "vcmb", "A", "B", "", "", "ctl")
    # chain 1 (IF1, U45 C/D, VCMA) -> channel B: U45C out /ADC1- -> R98 -> VIN-_B; U45D out /ADC1+ -> R100 -> VIN+_B
    mixer_chain(L, "1", "vcma", "C", "D", "", "", "ctl")
    L += ["R99 outA pinna 49.9", "R97 outB pinpa 49.9", "R98 outC pinnb 49.9", "R100 outD pinpb 49.9",
          "C165 pinna 0 100p", "C163 pinpa 0 100p", "C164 pinpa pinna 100p",
          "C166 pinnb 0 100p", "C168 pinpb 0 100p", "C167 pinpb pinnb 100p",
          ".model DCL D(Is=%g N=1 Rs=%g Cjo=0)" % (is_, rs_)]
    for nm, node in VIN_PINS.items():
        pin_block(L, nm, node, C_VIN)
    for nm, node in CLK_PINS.items():
        pin_block(L, nm, node, C_LOGIC)
    ctl_driven = p["fix"] != "strap"
    if ctl_driven:
        for nm, node in CTL_PINS.items():
            pin_block(L, nm, node, C_LOGIC)
            if p["ctl"] == "pullup":
                L.append("Rpu%s v3v3d %s %g" % (nm, node, 3.3 / p["ipu"]))
            else:            # driven high by the FPGA output as soon as VCCO is there
                L.append("Rdr%s v3v3d %s %g" % (nm, node, RO_FPGA_HIGH))
    f3a = p["fix"] in ("chosen", "strap")
    r15 = F3A["r15"] if f3a else 33.0
    L += ["Bf3d f3d 0 V=limit((V(v3v3d)-%g)*50,0,1)" % p["y2_vstart"],
          "Bosc osc 0 V=delay(V(f3d),%gm)*limit((V(v3v3d)-%g)*50,0,1)" % (p["ty2"], P.U6_VDD_MIN),
          "Bclks clks 0 V=V(v3v3d)*V(osc)", "Rou clks u6o %g" % p["ro"], "R15 u6o clk %g" % r15]
    if f3a:
        L.append("R997 clk 0 %g" % F3A["rsh"])
    bat = []
    if p["fix"] != "none":
        bm = P.bat_models()[p["bat"]]
        L.append(bat54c.spice_model("DBAT", bm))
        bat = [n for n in BAT_NODES if ctl_driven or n not in CTL_PINS.values()]
        L += ["Db%s %s v3v0 DBAT" % (n, n) for n in bat]
    pins = dict(VIN_PINS, **CLK_PINS, **(CTL_PINS if ctl_driven else {}))
    save = (".save V(v12) V(v3v8) V(v5v6) V(v1v0) V(v3v0) V(v3v3a) V(v1v8) V(v3v3d) V(pg23) V(en23) V(vcma) V(vcmb) "
            + " ".join("V(%s)" % n for n in sorted(set(pins.values())))
            + " " + " ".join("I(D%s%s)" % (n, s) for n in pins for s in ("u", "d"))
            + "".join(" I(Db%s)" % n for n in bat))
    L += [".options plotwinsize=0 gmin=1e-12 abstol=1e-10 " + p["opts"], save,
          ".tran 0 %gm 0 %gus" % (p["tstop"], p["maxstep_us"]), ".end", ""]
    return "\n".join(L), pins, bat


def pin_metrics(t, v, avdd, iu, idn, t_off):
    out = {}
    for ph, m in (("up", t < t_off), ("down", t >= t_off)):
        tt, vv, aa = t[m], v[m], avdd[m]
        over = vv - (aa + ABS_OVER)
        ia = np.maximum(iu[m], idn[m])
        dt = np.diff(tt, prepend=tt[0])
        k = int(np.argmax(over))
        out[ph] = {"peak_v": float(vv.max()), "min_v": float(vv.min()), "over_v": float(over.max()),
                   "t_over_ms": float(tt[k] * 1e3), "avdd_at_over_v": float(aa[k]),
                   "t_over_us": float(dt[over > 0].sum() * 1e6), "under_v": float(vv.min() + ABS_OVER),
                   "i_adc_ma": float(ia.max() * 1e3), "t_above_10ua_us": float(dt[ia > I_LOGIC_MAX].sum() * 1e6)}
    return out


def first_cross(t, y, thr, rising=True, t0=0.0):
    return P.first_cross(t, y, thr, rising, t0)


def case_result(tag, p, loads, fit, cap, ia, save_traces=False) -> dict:
    text, pins, bat = netlist(p, loads, fit, cap, ia)
    raw, log = P.run(text, tag, timeout=p["timeout_s"])
    t = P.time_axis(raw)
    names = ("v12", "v3v8", "v5v6", "v1v0", "v3v0", "v3v3a", "v1v8", "v3v3d", "pg23", "en23", "vcma", "vcmb")
    w = {n: P.wave(raw, "V(%s)" % n) for n in names + tuple(sorted(set(pins.values())))}
    t_off = p["t_off"] * 1e-3
    res = {"params": {k: v for k, v in p.items()}, "pins": {}, "bat_ma": {}, "rails": {}, "falls": {}}
    for nm, node in pins.items():
        res["pins"][nm] = pin_metrics(t, w[node], w["v3v0"], P.wave(raw, "I(D%su)" % nm), P.wave(raw, "I(D%sd)" % nm), t_off)
    dt = np.diff(t, prepend=t[0])
    for n in bat:
        i = P.wave(raw, "I(Db%s)" % n)
        res["bat_ma"][n] = {ph: {"peak_ma": float(i[m].max() * 1e3), "min_ma": float(i[m].min() * 1e3),
                                 "t_above_1ma_us": float(dt[m][i[m] > 1e-3].sum() * 1e6)}
                            for ph, m in (("up", t < t_off), ("down", t >= t_off))}
    for r, node in P.NODE.items():
        y, v = w[node], P.NOM[r]
        res["rails"][r] = {"t_start_ms": P._ms(first_cross(t, y, 0.1 * v)), "t_up90_ms": P._ms(first_cross(t, y, 0.9 * v)),
                           "v_settled": float(np.interp(t_off - 1e-3, t, y))}
        res["falls"][r] = {"t_fall90_ms": P._ms(first_cross(t, y, 0.9 * v, False, t_off)),
                           "t_fall10_ms": P._ms(first_cross(t, y, 0.1 * v, False, t_off))}
    d = w["v3v3d"] - w["v1v8"]
    res["vcco_minus_vccaux_max_v"] = float(d.max())
    res["avdd_minus_dvdd_max_v"] = float(np.max(np.abs(w["v3v0"] - w["v3v3d"])))
    res["t_u23_en_ms"] = P._ms(first_cross(t, w["en23"], P.EN_VIH))
    res["t_1v0_vit_ms"] = P._ms(first_cross(t, w["v1v0"], p["tps"]["vit"] * (1 + p["tps"]["hys"])))
    res["t_u25_en_ms"] = P._ms(first_cross(t, w["pg23"], P.EN_VIH))
    res["t_1v8_vit_ms"] = P._ms(first_cross(t, w["v1v8"], p["tps2"]["vit"] * (1 + p["tps2"]["hys"])))
    res["log_warn"] = bool(re.search(r"timestep too small|singular matrix", log, re.I))
    res["adc_clamp_ok"] = all(res["pins"][n][ph]["i_adc_ma"] * 1e-3 < I_LOGIC_MAX for n in pins for ph in ("up", "down"))
    if save_traces:
        tn = 400
        res["traces"] = {}
        for ph, (t0, t1) in (("up", (0.0, 8.0)), ("down", (p["t_off"] - 0.5, p["t_off"] + 6.0))):
            g = np.linspace(t0, t1, tn)
            tr = {"t_ms": g.round(4).tolist()}
            for n in ("v12", "v3v8", "v5v6", "v3v0", "v3v3a", "v3v3d", "v1v8", "v1v0") + tuple(sorted(set(pins.values()))):
                tr[n] = np.interp(g, t * 1e3, w[n]).round(4).tolist()
            for n in bat:
                tr["ib_" + n] = np.interp(g, t * 1e3, P.wave(raw, "I(Db%s)" % n) * 1e3).round(4).tolist()
            res["traces"][ph] = tr
    return res


def summary(c) -> dict:
    s = {"adc_clamp_ok": c["adc_clamp_ok"], "log_warn": c["log_warn"],
         "vcco_minus_vccaux_max_v": c["vcco_minus_vccaux_max_v"], "avdd_minus_dvdd_max_v": c["avdd_minus_dvdd_max_v"]}
    for ph in ("up", "down"):
        s[ph] = {n: {k: c["pins"][n][ph][k] for k in ("peak_v", "over_v", "under_v", "i_adc_ma", "t_above_10ua_us", "t_over_us")}
                 for n in c["pins"]}
        s[ph]["bat_ma"] = {n: v[ph]["peak_ma"] for n, v in c["bat_ma"].items()}
    s["t_up90_ms"] = {r: c["rails"][r]["t_up90_ms"] for r in c["rails"]}
    s["t_start_ms"] = {r: c["rails"][r]["t_start_ms"] for r in c["rails"]}
    s["t_fall10_ms"] = {r: c["falls"][r]["t_fall10_ms"] for r in c["falls"]}
    s["v_settled"] = {r: c["rails"][r]["v_settled"] for r in c["rails"]}
    for k in ("t_u23_en_ms", "t_1v0_vit_ms", "t_u25_en_ms", "t_1v8_vit_ms"):
        s[k] = c[k]
    return s


# ---- steady state: CLK with both clock inputs on /ADC_CLK, and the FPGA control pins --------------------------------
CLK_FIXES = {"before": dict(r15=33.0, rsh=0.0, bat=False), "f3a": dict(r15=68.0, rsh=680.0, bat=False),
             "f3a_bat": dict(r15=68.0, rsh=680.0, bat=True), "bat": dict(r15=33.0, rsh=0.0, bat=True)}
TOL_PAIRS = (("nom", 0.0, 0.0), ("hi2", 0.02, -0.02), ("lo2", -0.02, 0.02), ("hi5", 0.05, -0.05), ("lo5", -0.05, 0.05))


def clk_netlist(v3d, v3v0, fix, duty=0.5, edge_ns=2.0, bat="typ", diode="typ"):
    f = CLK_FIXES[fix]
    per = 1e3 / F_CLK_MHZ
    tr = edge_ns / 0.8
    pw = duty * per - tr
    is_, rs_ = P.DIODES[diode]
    L = ["* par-16 step 4 CLK steady state", "V3V0 v3v0 0 %g" % v3v0, "V3D v3d 0 %g" % v3d,
         "Vpls pls 0 PULSE(0 1 0 %gn %gn %gn %gn)" % (tr, tr, pw, per), "Bclks clks 0 V=V(v3d)*V(pls)",
         "Rou clks u6o %g" % P.RO_U6, "R15 u6o clk %g" % f["r15"]]
    if f["rsh"]:
        L.append("R997 clk 0 %g" % f["rsh"])
    L.append(".model DCL D(Is=%g N=1 Rs=%g Cjo=0)" % (is_, rs_))
    for nm in CLK_PINS:
        pin_block(L, nm, "clk", C_LOGIC)
    save = "V(clk) I(Dclkau) I(Dclkad) I(Dclkbu) I(Dclkbd)"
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
    v = P.wave(raw, "V(clk)")
    per = 1.0 / (F_CLK_MHZ * 1e6)
    m = t >= t[-1] - 5 * per
    tt, vv = t[m], v[m]
    hi, lo = float(vv.max()), float(vv.min())
    r, f = crossings(tt, vv, V_THR, True), crossings(tt, vv, V_THR, False)
    wh = [float(f[f > a][0] - a) for a in r if (f > a).any()]
    wl = [float(r[r > a][0] - a) for a in f if (r > a).any()]
    i_adc = np.maximum.reduce([P.wave(raw, "I(D%s)" % n)[m] for n in ("clkau", "clkad", "clkbu", "clkbd")])
    out = {"hi_v": hi, "lo_v": lo, "limit_v": v3v0 + ABS_OVER, "over_v": hi - (v3v0 + ABS_OVER),
           "pw_high_ns": float(np.mean(wh) * 1e9), "pw_low_ns": float(np.mean(wl) * 1e9),
           "adc_clamp_peak_ua": float(i_adc.max() * 1e6), "vih_ok": bool(hi >= VIH_MIN), "vil_ok": bool(lo <= VIL_MAX)}
    out["pw_min_ns"] = min(out["pw_high_ns"], out["pw_low_ns"])
    out["pw_ok"] = bool(out["pw_min_ns"] >= CLK_PW_MIN_NS)
    out["clamp_ok"] = bool(out["adc_clamp_peak_ua"] * 1e-6 < I_LOGIC_MAX)
    if has_bat:
        ib = P.wave(raw, "I(Dbclk)")[m]
        out.update(bat_peak_ma=float(ib.max() * 1e3), bat_mean_ua=float(np.trapezoid(ib, tt) / (tt[-1] - tt[0]) * 1e6))
    return out


def ctl_netlist(v3d, v3v0, drive, bat, diode="typ", batm="typ"):
    """One FPGA control pin (OEB or PDWN) held high: pulled up (330 or 90 uA at VCCO 3.3 V) or driven (40 ohm)."""
    is_, rs_ = P.DIODES[diode]
    r = {"pullup330": 3.3 / P.IRPU[1], "pullup90": 3.3 / P.IRPU[0], "high": RO_FPGA_HIGH}[drive]
    L = ["* par-16 step 4 control pin high", "V3V0 v3v0 0 %g" % v3v0, "V3D v3d 0 %g" % v3d,
         "Rdr v3d ctl %g" % r, ".model DCL D(Is=%g N=1 Rs=%g Cjo=0)" % (is_, rs_)]
    pin_block(L, "ctl", "ctl", C_LOGIC)
    save = "V(ctl) I(Dctlu)"
    if bat:
        L += [bat54c.spice_model("DBAT", P.bat_models()[batm]), "Dbctl ctl v3v0 DBAT"]
        save += " I(Dbctl)"
    L += [".save " + save, ".options plotwinsize=0 gmin=1e-12", ".tran 0 2u 0 10n", ".end", ""]
    return "\n".join(L)


# ---- verdicts -------------------------------------------------------------------------------------------------------
def pin_verdicts(sets: dict, steady: dict) -> dict:
    """Per driven pin: worst clamp current and over-voltage without any fix ('none') and with the chosen set, over the
    main set; F4e is needed on a pin when 'none' puts 10 uA or more into its clamp in any main case."""
    out = {}
    for pin in PIN_LABEL:
        row = {"label": PIN_LABEL[pin], "pin_no": PIN_NO[pin]}
        for fx in FIXSETS:
            sub = [s for tag, s in sets["main"].items() if tag.endswith("_" + fx)]
            have = [s for s in sub if pin in s["up"]]
            if not have:
                row[fx] = None
                continue
            row[fx] = {ph: {"i_adc_ma": max(s[ph][pin]["i_adc_ma"] for s in have),
                            "over_v": max(s[ph][pin]["over_v"] for s in have),
                            "under_v": min(s[ph][pin]["under_v"] for s in have)} for ph in ("up", "down")}
        n = row["none"]
        row["needs_f4e"] = bool(n and max(n["up"]["i_adc_ma"], n["down"]["i_adc_ma"]) * 1e-3 >= I_LOGIC_MAX)
        c = row["chosen"]
        row["chosen_ok"] = bool(c and max(c["up"]["i_adc_ma"], c["down"]["i_adc_ma"]) * 1e-3 < I_LOGIC_MAX)
        out[pin] = row
    by = lambda fx, st="main": {r["supply"]: r for r in steady["clk"] if r["fix"] == fx and r["set"] == st}
    before, bat_only, f3ab = by("before"), by("bat"), by("f3a_bat")

    def worst(fx, supply):
        """The highest CLK level over AVDD + 0.3 V for a fix at a supply end, over every BAT54C model and clamp end."""
        rows = [r for r in steady["clk"] if r["fix"] == fx and r["supply"] == supply]
        r = max(rows, key=lambda r: r["over_v"])
        return {"over_v": r["over_v"], "set": r["set"], "bat_model": r["bat_model"], "adc_clamp": r["adc_clamp"],
                "adc_clamp_peak_ua": r["adc_clamp_peak_ua"], "bat_mean_ua": r.get("bat_mean_ua"),
                "bat_peak_ma": r.get("bat_peak_ma")}
    # F3a is needed when, without it, the CLK high level goes over AVDD + 0.3 V at the +/-2 % supply ends of the
    # regulators (RT9013 and LD39200 accuracy): with R15 33 ohm alone, and with the F4e diode alone at any BAT54C end
    w_before, w_bat, w_f3ab = (worst(fx, "hi2") for fx in ("before", "bat", "f3a_bat"))
    out["_f3a"] = {"needed": bool(w_before["over_v"] > 0 and w_bat["over_v"] > 0),
                   "needed_without_diode": bool(w_before["over_v"] > 0),
                   "needed_with_diode": bool(w_bat["over_v"] > 0),
                   "worst_hi2": {"before": w_before, "bat": w_bat, "f3a_bat": w_f3ab},
                   "worst_hi5": {fx: worst(fx, "hi5") for fx in ("before", "bat", "f3a_bat")},
                   "before_over_v": {k: r["over_v"] for k, r in before.items()},
                   "before_clamp_ua": {k: r["adc_clamp_peak_ua"] for k, r in before.items()},
                   "bat_only_over_v": {k: r["over_v"] for k, r in bat_only.items()},
                   "bat_only_bat_mean_ua": {k: r.get("bat_mean_ua") for k, r in bat_only.items()},
                   "bat_only_bat_peak_ma": {k: r.get("bat_peak_ma") for k, r in bat_only.items()},
                   "f3a_bat_over_v": {k: r["over_v"] for k, r in f3ab.items()},
                   "why": "CLK_A and CLK_B (one net) take the U6 3V3D swing through R15 33 ohm: the high level is at "
                          "AVDD + 0.3 V at nominal supplies and over it at 3V3D +2 % with 3V0 -2 %; the BAT54C alone "
                          "(no R997 divider) clamps it at 3V0 plus its forward drop, which at the Table 7 VF maximum "
                          "is over the limit too, and it conducts on every clock high"}
    nf = sets.get("sweep_no_f3a", {})
    if nf:
        out["_f3a"]["removal_without_f3a"] = {
            "i_adc_ma_max": max(s[ph][n]["i_adc_ma"] for s in nf.values() for ph in ("up", "down")
                                for n in s[ph] if n != "bat_ma"),
            "bat_clk_peak_ma": max(s["down"]["bat_ma"]["clk"] for s in nf.values())}
    # every set: does it pass (no 10 uA into the AD9238 clamps), and the worst pin, phase and current, per fix set
    sv = {}
    for sname, tags in sets.items():
        for fx in FIXSETS + ("f4e",):
            sub = {t: s for t, s in tags.items() if t.endswith("_" + fx)}
            if not sub:
                continue
            ph, pin, tag, i = max(((ph, n, t, s[ph][n]["i_adc_ma"]) for t, s in sub.items() for ph in ("up", "down")
                                   for n in s[ph] if n != "bat_ma"), key=lambda x: x[3])
            bat = [v for s in sub.values() for ph_ in ("up", "down") for v in s[ph_]["bat_ma"].values()]
            sv["%s %s" % (sname, fx)] = {"n": len(sub), "n_ok": sum(s["adc_clamp_ok"] for s in sub.values()),
                                          "worst_pin": pin, "worst_phase": ph, "worst_case": tag,
                                          "worst_i_adc_ua": i * 1e3, "bat_peak_ma": max(bat) if bat else None,
                                          "worst_over_v": max(s[p][n]["over_v"] for s in sub.values() for p in ("up", "down")
                                                              for n in s[p] if n != "bat_ma")}
    out["_sets"] = sv
    # the control pins strapped to AGND instead of driven by U30 (par-15 pin map, A2): what it removes
    ctl = steady["ctl"]
    hi = [r for r in ctl if r["supply"] == "hi2" and not r["bat"]]
    out["_straps"] = {
        "pins": [PIN_LABEL[p] for p in CTL_PINS], "balls_freed": ["B2", "P1", "B1", "N2"],
        "bat_anodes": {"driven": len(BAT_NODES), "strapped": len(BAT_NODES) - len(CTL_PINS)},
        "bat54c_parts": {"driven": math.ceil(len(BAT_NODES) / 2), "strapped": math.ceil((len(BAT_NODES) - len(CTL_PINS)) / 2)},
        "driven_high_hi2_over_v_max": max(r["over_v"] for r in hi),
        "driven_high_hi2_i_adc_ua_max": max(r["i_adc_ua"] for r in hi),
        "driven_high_with_bat_bat_ma_max": max(r["i_bat_ma"] for r in ctl if r["bat"]),
        "strap_set_ok": all(v["n_ok"] == v["n"] for k, v in sv.items() if k == "main strap"),
        "cost": "no per-channel power-down from the FPGA (standby 2 mW against 600 mW running, adi-ad9238-datasheet "
                "p.4) and no output high-Z (OEB, p.9 Table 6); the four U30 outputs and their constraints go"}
    return out


# ---- the user's choice for the control pins (2026-12-02) -------------------------------------------------------------
CTL_BALLS = {"oeba": "B2", "oebb": "P1", "pdwna": "B1", "pdwnb": "N2"}     # par-15 A2 pin map (U30 balls)
FPGA_DRIVE_MA = (4, 8, 12, 16)  # LVCMOS33 drive strengths in HR banks (amd-ds181-artix7-datasheet p.10 Table 8 Note 4)
FPGA_VOH_DROP = 0.4             # LVCMOS33 VOH min VCCO - 0.4 V at IOH = the drive strength (p.9 Table 8)
FPGA_BANK_MA = 200.0            # a total of 200 mA per bank should not be exceeded (p.3 Table 2 Note 8)
AVDD_OP = (2.7, 3.6)            # AD9238 AVDD operating range (adi-ad9238-datasheet p.4 Table 1)
P_FULL_PDWN_MW = (1.0, 12.0)    # both channels powered down: 1 mW clocks static, 12 mW clocks running (p.18)
T_WAKE_MS = 5.0                 # wake-up from full power-down with discharged REFT/REFB caps, about 5 ms (p.18)
R_VCM_DIV = 2000.0              # one 1k / 1k VCM divider per channel on 3V0 (par-15)
VT_25C = 0.025693               # kT/q at 25 C


def bat_vf(i_a: float, m: dict) -> float:
    """BAT54C forward drop at current i_a (A) for a bat54c.py fit m (Is, N, Rs), 25 C."""
    return m["N"] * VT_25C * math.log(i_a / m["Is"] + 1.0) + i_a * m["Rs"]


def backfeed_3v0(v3d: float, m: dict, n_high: int = 4, p_adc_mw: float = P_FULL_PDWN_MW[0]) -> dict:
    """3V0 when n_high control pins are driven high through their BAT54C while both channels are powered down: the
    RT9013 cannot sink, so 3V0 rises until the diode current equals the 3V0 load (the two VCM dividers and the AD9238
    in full power-down, as a resistance). The U30 output is a 40 ohm source (RO_FPGA_HIGH, assumed)."""
    r_adc = 3.0 ** 2 / (p_adc_mw * 1e-3)
    g = 2.0 / R_VCM_DIV + 1.0 / r_adc                      # 3V0 load conductance
    lo, hi = 0.0, v3d
    for _ in range(200):                                   # bisection on 3V0: diode current in = load current out
        v = 0.5 * (lo + hi)
        ilo, ihi = 0.0, max(v3d - v, 0.0) / RO_FPGA_HIGH
        for _ in range(100):                               # per-pin current: v3d - i*Ro - Vf(i) = v
            i = 0.5 * (ilo + ihi)
            if i <= 0 or v3d - i * RO_FPGA_HIGH - bat_vf(i, m) > v:
                ilo = i
            else:
                ihi = i
        i = 0.5 * (ilo + ihi)
        if n_high * i > g * v:
            lo = v
        else:
            hi = v
    return {"v3v0": v, "i_pin_ma": i * 1e3, "i_load_ma": g * v * 1e3, "p_adc_mw": p_adc_mw, "v3v3d": v3d,
            "n_high": n_high}


def decision(res: dict) -> dict:
    """The user's choice (2026-12-02): OEB_A, OEB_B, PDWN_A, PDWN_B stay driven by U30 (par-15 A2 pin map), each with
    a BAT54C anode (F4e), the firmware drives all four low at start-up. What it costs and what the FPGA sees."""
    v, ctl = res["verdict"], res["steady"]["ctl"]
    st = v["_straps"]
    hi_bat = [r for r in ctl if r["drive"] == "high" and r["bat"]]
    pu_bat = [r for r in ctl if r["drive"].startswith("pullup") and r["bat"]]
    by_sup = {s: max(r["i_bat_ma"] for r in hi_bat if r["supply"] == s) for s in sorted({r["supply"] for r in hi_bat})}
    worst = max(hi_bat, key=lambda r: r["i_bat_ma"])
    i_max = worst["i_bat_ma"]
    drop = worst["v3v3d"] - worst["v_pin"]
    m = res["bat54c"]["typ"]
    bf = {s: backfeed_3v0(v3d, m) for s, v3d in (("nom", 3.3), ("hi2", 3.3 * 1.02), ("hi5", 3.3 * 1.05))}
    bf_clk = backfeed_3v0(3.3 * 1.05, m, p_adc_mw=P_FULL_PDWN_MW[1])
    main_chosen = v["_sets"]["main chosen"]
    return {
        "date": "2026-12-02", "by": "the user",
        "choice": "driven",
        "pins": {PIN_LABEL[p]: {"pin_no": PIN_NO[p], "u30_ball": CTL_BALLS[p]} for p in CTL_PINS},
        "why": "future flexibility: per-channel power-down and output high-Z from the firmware",
        "bat_anodes": st["bat_anodes"]["driven"], "bat54c_parts": st["bat54c_parts"]["driven"],
        "bat_nodes": [PIN_LABEL.get(n, n) for n in ("vinpa", "vinna", "vinpb", "vinnb")] + ["CLK (/ADC_CLK)"]
                     + [PIN_LABEL[p] for p in ("pdwna", "pdwnb", "oeba", "oebb")],
        "f3a_needed": v["_f3a"]["needed"],
        "main_chosen_ok": "%d/%d" % (main_chosen["n_ok"], main_chosen["n"]),
        "firmware": "drives OEB_A, OEB_B, PDWN_A, PDWN_B low from start-up (outputs enabled, both channels on)",
        "driven_low": "pin at 0 V: inside the limit with no diode current (the BAT54C is reverse biased by 3V0; its "
                      "reverse leakage, 0.37 uA typ at 25 C, is sunk by the U30 output)",
        "pre_config": {
            "fpga": "PUDC_B is tied low (R70 0 ohm), so from power-up until DONE every U30 I/O, these four included, "
                    "is an input with its pull-up on: 90 to 330 uA to VCCO 3V3D (amd-ds181-artix7-datasheet p.3 "
                    "Table 3 IRPU)",
            "adc": "OEB high: both output buses high-Z (no contention with U30, adi-ad9238-datasheet p.9 Table 6); "
                   "PDWN high: both channels in full power-down, references off, 1 mW with the clocks static, "
                   "12 mW with the clocks running (p.18; U6 runs from 3V3D)",
            "bat_ma_max": max(r["i_bat_ma"] for r in pu_bat),
            "pin_over_v_max": max(r["over_v"] for r in pu_bat),
            "after_done": "the firmware drives the four pins low; the ADC wakes in about %g ms (REFT/REFB "
                          "caps discharged, p.18): discard the first %g ms of samples" % (T_WAKE_MS, T_WAKE_MS)},
        "driven_high": {
            "when": "only if the firmware powers a channel down or sets an output bus high-Z",
            "bat_ma_by_supply": by_sup, "bat_ma_max": i_max, "worst_supply": worst["supply"],
            "pin_over_v_max": max(r["over_v"] for r in hi_bat), "u30_drop_v": drop,
            "u30_model": "a 40 ohm source (RO_FPGA_HIGH, assumed); BAT54C typical fit",
            "drive_strengths_ma": list(FPGA_DRIVE_MA),
            "drive_min_ma": min(d for d in FPGA_DRIVE_MA if d >= i_max),
            "drive_note": "LVCMOS33 IOH is guaranteed at VOH = VCCO - 0.4 V (p.9 Table 8): with DRIVE 12 or 16 mA the "
                          "%.1f mA the diode takes at 3V3D +5 %% / 3V0 -5 %% is inside the output's rating; at DRIVE 8 "
                          "or 4 the output sags and the diode takes less (self-limiting, the pin only goes lower). "
                          "Constrain the four pins to DRIVE 12 (the Vivado default, ug471 not on file) or 16" % i_max,
            "bank_ma_all_four": 4 * i_max, "bank_ma_limit": FPGA_BANK_MA,
            "backfeed_3v0": bf, "backfeed_3v0_clock_running": bf_clk, "avdd_op_v": list(AVDD_OP),
            "backfeed_ok": all(AVDD_OP[0] <= b["v3v0"] <= AVDD_OP[1] for b in bf.values()),
            "backfeed_note": "with both channels powered down 3V0 carries only the VCM dividers and the AD9238 standby, "
                             "and the RT9013 cannot sink: four pins driven high lift 3V0 until the diodes carry just "
                             "that load (hand model, BAT54C typical fit, not simulated); it stays inside AVDD 2.7 to "
                             "3.6 V (p.4) and the pins stay at 3V0 plus one diode drop. Model-free bound: 3V0 cannot pass "
                             "3V3D (3.465 V at +5 %), below the 3.6 V AVDD maximum, whatever the diode"},
        "single_channel_pdwn": "DCS is strapped on and CLK_A / CLK_B share /ADC_CLK: with DCS enabled the clock of an "
                               "independently powered-down channel must be stopped, or the active channel distorts "
                               "significantly (adi-ad9238-datasheet p.18). On this board PDWN_A or PDWN_B alone is "
                               "therefore not clean while the other channel samples; both together (full standby) is",
    }


def main_verdict() -> int:
    """--verdict-only: recompute the verdict of the stored sim/powerup.json (no simulator)."""
    res = json.loads(OUT.read_text())
    res["verdict"] = pin_verdicts(res["sets"], res["steady"])
    res["decision"] = decision(res)
    OUT.write_text(json.dumps(res, separators=(",", ":"), default=float))
    print(json.dumps({k: v for k, v in res["verdict"].items() if k.startswith("_")}, indent=1, default=float))
    print(json.dumps(res["decision"], indent=1, default=float))
    return 0


def main() -> int:
    if "--verdict-only" in sys.argv:
        return main_verdict()
    quick = "--quick" in sys.argv
    jobs = int(sys.argv[sys.argv.index("--jobs") + 1]) if "--jobs" in sys.argv else 10
    P.setup_wine()
    P.WORK.mkdir(parents=True, exist_ok=True)
    b = board()
    cap, loads, ia = caps(b), load_table(), avdd_ma()
    fit = P.fit_ld39200()
    adc = json.loads(P.ADC_IN.read_text())["cases"]["rx1"]
    amp_fs = 1.0 / 10 ** (adc["gain_db_at"]["200000"] / 20)
    cs = corners()
    if quick:
        cs = [c for c in cs if c[0] in ("u17f_u18f_ldof", "u17s_u18s_ldos")]
    cd = dict(cs)
    two = ("u17f_u18f_ldof", "u17s_u18s_ldos")
    J = []           # (set, tag, params, traces)
    for nm, kw in cs:
        for ifn, amp in (("if0", 0.0), ("iffs", amp_fs)):
            for mode in ("nodis", "dis"):
                for fx in FIXSETS:
                    tr = ifn == "iffs" and mode == "dis" and nm in two and fx in ("none", "chosen")
                    J.append(("main", "%s_%s_%s_%s" % (nm, ifn, mode, fx),
                              params(**kw, if_amp=amp, maxstep_us=0.4 if amp else 5.0, u39=mode, fix=fx), tr))
    if not quick:
        variants = [("clamp_weak", dict(diode="weak"), ("none", "chosen")),
                    ("clamp_strong", dict(diode="strong"), ("none", "chosen", "strap")),
                    ("bat_weak", dict(bat="weak"), ("chosen", "strap")),
                    ("bat_weak_clamp_strong", dict(bat="weak", diode="strong"), ("chosen", "strap")),
                    ("bat_strong", dict(bat="strong"), ("chosen", "strap")),
                    ("avdd_bound", dict(iavdd="bound"), ("none", "chosen", "strap")),
                    ("c3v0_today", dict(c3v0="today"), ("none", "chosen", "strap")),
                    ("ipu_90ua", dict(ipu=P.IRPU[0]), ("none", "chosen")),
                    ("ctl_high", dict(ctl="high"), ("none", "chosen")),
                    ("rt_ilim_min_ron_typ", dict(rt_ilim=RT_ILIM[0], rt_ron=RT_RON[0]), ("none", "chosen")),
                    ("vpgmin_2p0", dict(vpgmin=2.0), ("none", "chosen")),
                    ("vpgmin_2p8", dict(vpgmin=2.8), ("none", "chosen")),
                    ("y2_late", dict(ty2=P.T_Y2_MS, y2_vstart=2.97), ("none", "chosen")),
                    ("no_f3a", dict(), ("f4e",))]
        for vn, kw2, fxs in variants:
            for nm in two:
                for mode in ("nodis", "dis"):
                    for fx in fxs:
                        J.append(("sweep_" + vn, "%s_if0_%s_%s" % (nm, mode, fx),
                                  params(**cd[nm], if_amp=0.0, maxstep_us=5.0, u39=mode, fix=fx, **kw2), False))

    def one(job):
        sname, tag, p, tr = job
        c = case_result("p16_%s_%s" % (sname, tag), p, loads, fit, cap, ia, save_traces=tr)
        s = summary(c)
        low = min(s[ph][n]["under_v"] for ph in ("up", "down") for n in c["pins"])
        if low < 0.25:           # the rx1-05 stall guard: redo once with a smaller step, keep the redo, mark it
            p2 = dict(p, maxstep_us=p["maxstep_us"] * 0.75)
            c2 = case_result("p16_%s_%s_redo" % (sname, tag), p2, loads, fit, cap, ia, save_traces=tr)
            s2 = summary(c2)
            print("%-22s %-36s dip %.3f V below AGND; redone: %.3f V" % (
                sname, tag, 0.3 - low, 0.3 - min(s2[ph][n]["under_v"] for ph in ("up", "down") for n in c2["pins"])), flush=True)
            c, s = c2, s2
            s["redone_first_dip_v"] = low - 0.3
        worst = lambda ph: max(s[ph][n]["i_adc_ma"] for n in c["pins"]) * 1e3
        wover = lambda ph: max(s[ph][n]["over_v"] for n in c["pins"])
        print("%-22s %-36s ADC clamp uA up %8.3g down %8.3g | over V up %+.3f down %+.3f | 3V0 %.3f | %s" % (
            sname, tag, worst("up"), worst("down"), wover("up"), wover("down"), s["v_settled"]["3V0"],
            "OK" if s["adc_clamp_ok"] else "CLAMP CURRENT"), flush=True)
        return sname, tag, c, s

    with ThreadPoolExecutor(max_workers=jobs) as ex:
        done = list(ex.map(one, J))

    # steady state
    sup = {pn: (3.3 * (1 + a), 3.0 * (1 + b_)) for pn, a, b_ in TOL_PAIRS}
    SJ = []
    for pn in sup:
        for fx in CLK_FIXES:
            SJ.append(("clk", "main", pn, fx, 0.5, 2.0, "typ", "typ"))
        if not quick:
            for duty in (0.45, 0.55):
                SJ.append(("clk", "duty", pn, "f3a_bat", duty, 2.0, "typ", "typ"))
            for edge in (1.0, 3.0):
                SJ.append(("clk", "edge", pn, "f3a_bat", 0.5, edge, "typ", "typ"))
            for bm in ("weak", "strong"):
                SJ.append(("clk", "bat_" + bm, pn, "f3a_bat", 0.5, 2.0, bm, "typ"))
                SJ.append(("clk", "bat_" + bm, pn, "bat", 0.5, 2.0, bm, "typ"))
            for fx in ("before", "f3a_bat", "bat"):
                SJ.append(("clk", "clamp_strong", pn, fx, 0.5, 2.0, "typ", "strong"))
            SJ.append(("clk", "bat_weak_clamp_strong", pn, "bat", 0.5, 2.0, "weak", "strong"))
            SJ.append(("clk", "bat_weak_clamp_strong", pn, "f3a_bat", 0.5, 2.0, "weak", "strong"))
        for drive in ("pullup330", "pullup90", "high"):
            for bat in (False, True):
                for diode in ("typ", "strong"):
                    SJ.append(("ctl", drive, pn, bat, diode))

    def one_ss(j):
        if j[0] == "clk":
            _, sname, pn, fx, duty, edge, bm, diode = j
            v3d, v3v0 = sup[pn]
            tag = "p16clk_%s_%s_%s_d%d_e%d_%s_%s" % (sname, pn, fx, round(duty * 100), round(edge * 10), bm, diode)
            raw, _ = P.run(clk_netlist(v3d, v3v0, fx, duty, edge, bm, diode), tag, timeout=240)
            r = clk_measure(raw, v3v0, CLK_FIXES[fx]["bat"])
            r.update(set=sname, supply=pn, v3v3d=v3d, v3v0=v3v0, fix=fx, duty_in=duty, edge_in_ns=edge,
                     bat_model=bm if CLK_FIXES[fx]["bat"] else None, adc_clamp=diode)
            return "clk", r
        _, drive, pn, bat, diode = j
        v3d, v3v0 = sup[pn]
        tag = "p16ctl_%s_%s_%s_%s" % (drive, pn, "bat" if bat else "nobat", diode)
        raw, _ = P.run(ctl_netlist(v3d, v3v0, drive, bat, diode), tag, timeout=120)
        v = float(P.wave(raw, "V(ctl)")[-1])
        r = {"drive": drive, "supply": pn, "v3v3d": v3d, "v3v0": v3v0, "bat": bat, "adc_clamp": diode, "v_pin": v,
             "over_v": v - (v3v0 + ABS_OVER), "i_adc_ua": float(P.wave(raw, "I(Dctlu)")[-1] * 1e6)}
        if bat:
            r["i_bat_ma"] = float(P.wave(raw, "I(Dbctl)")[-1] * 1e3)
        r["clamp_ok"] = bool(r["i_adc_ua"] * 1e-6 < I_LOGIC_MAX)
        return "ctl", r

    with ThreadPoolExecutor(max_workers=jobs) as ex:
        ss = list(ex.map(one_ss, SJ))
    steady = {"clk": [r for k, r in ss if k == "clk"], "ctl": [r for k, r in ss if k == "ctl"]}
    for r in steady["clk"]:
        if r["set"] == "main":
            print("CLK %-8s %-4s hi %.3f V (%+.3f over AVDD+0.3) clamp %.3g uA pw %.2f/%.2f ns" % (
                r["fix"], r["supply"], r["hi_v"], r["over_v"], r["adc_clamp_peak_ua"], r["pw_high_ns"], r["pw_low_ns"]), flush=True)
    for r in steady["ctl"]:
        print("CTL %-9s %-4s bat %-5s clamp %-6s pin %.3f V (%+.3f) ADC %.3g uA%s" % (
            r["drive"], r["supply"], r["bat"], r["adc_clamp"], r["v_pin"], r["over_v"], r["i_adc_ua"],
            (" BAT %.3g mA" % r["i_bat_ma"]) if r["bat"] else ""), flush=True)

    res = {"source": "analysis/20_adc_2rx_apply/powerup.py", "board": "analysis/20_adc_2rx_apply/sim/powerup_board.json",
           "fit": fit, "loads_a": loads, "caps_uf": cap, "avdd_ma": ia, "if_amp_fs_v": amp_fs,
           "t_off_ms": T_OFF_MS, "tstop_ms": T_STOP_MS, "f3a": F3A, "fixsets": list(FIXSETS),
           "rt9013": {"tol": RT_TOL, "ilim_a": RT_ILIM, "ron_ohm": RT_RON, "en_vil": RT_EN_VIL, "en_vih": RT_EN_VIH,
                      "vin_min": RT_VIN_MIN, "t90_us": RT_T90_US, "rdis_ohm_assumed": RT_RDIS},
           "ad9238": {"abs_over_v": ABS_OVER, "c_vin_pf": C_VIN * 1e12, "c_logic_pf": C_LOGIC * 1e12,
                      "i_logic_max_ua": I_LOGIC_MAX * 1e6, "clk_pw_min_ns": CLK_PW_MIN_NS, "vih_min": VIH_MIN,
                      "vil_max": VIL_MAX, "avdd_drvdd_max_v": DVDD_AVDD_MAX},
           "pins": {k: {"label": PIN_LABEL[k], "pin_no": PIN_NO[k]} for k in PIN_LABEL},
           "bat54c": P.bat_models(), "adc_clamp": {k: {"Is": v[0], "Rs": v[1]} for k, v in P.DIODES.items()},
           "sets": {}, "cases": {}, "steady": steady, "checks": []}
    for sname, tag, c, s in done:
        res["sets"].setdefault(sname, {})[tag] = s
        if "traces" in c:
            res["cases"][tag] = {"params": c["params"], "traces": c["traces"]}
    res["verdict"] = pin_verdicts(res["sets"], steady)
    res["decision"] = decision(res)
    chk = []
    for sname, tag, c, s in done:
        v3 = s["v_settled"]["3V0"]
        chk.append(("%s %s: 3V0 settles at 3.0 V within the RT9013 +/-2 %% (%.3f V)" % (sname, tag, v3), abs(v3 - 3.0) < 0.06))
        chk.append(("%s %s: 3V8 settles at its set voltage (%.3f V)" % (sname, tag, s["v_settled"]["3V8"]),
                    abs(s["v_settled"]["3V8"] - P.NOM["3V8"]) < 0.1))
        chk.append(("%s %s: 3V3D comes up before the removal (%s ms)" % (sname, tag, s["t_up90_ms"]["3V3D"]),
                    s["t_up90_ms"]["3V3D"] is not None and s["t_up90_ms"]["3V3D"] < T_OFF_MS))
        chk.append(("%s %s: no simulator timestep or matrix warning" % (sname, tag), not s["log_warn"]))
        low = min(s[ph][n]["under_v"] for ph in ("up", "down") for n in c["pins"]) - 0.3
        chk.append(("%s %s: no pin dips below AGND by more than 50 mV (%.3f V)" % (sname, tag, low), low > -0.05))
        if c["params"]["vpgmin"] == 1.25 and s["t_u23_en_ms"] and s["t_1v0_vit_ms"]:
            d = s["t_u23_en_ms"] - s["t_1v0_vit_ms"]
            chk.append(("%s %s: U23 EN released %.2f ms after 1V0 passes VIT (td 20 ms)" % (sname, tag, d), abs(d - 20.0) < 0.5))
    for r in steady["clk"]:
        if r["fix"] in ("f3a", "before") and r["supply"] == "nom" and r["set"] == "main":
            div = 3.3 * (680.0 / (680.0 + 68.0 + P.RO_U6) if r["fix"] == "f3a" else 1.0)
            ok = abs(r["hi_v"] - div) < 0.03 if r["fix"] == "f3a" else r["hi_v"] <= 3.3 + 1e-3
            chk.append(("CLK %s nominal high level %.3f V against %.3f V by hand" % (r["fix"], r["hi_v"], div), ok))
        chk.append(("CLK %s %s %s: pulse widths add to the period (%.2f ns)" % (r["set"], r["fix"], r["supply"],
                    r["pw_high_ns"] + r["pw_low_ns"]), abs(r["pw_high_ns"] + r["pw_low_ns"] - 25.0) < 0.1))
    res["checks"] = [{"what": w_, "ok": bool(ok)} for w_, ok in chk]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, separators=(",", ":"), default=float))
    bad = [w_ for w_, ok in chk if not ok]
    for w_ in bad:
        print("CHECK FAIL", w_)
    v = res["verdict"]
    for pin in PIN_LABEL:
        r = v[pin]
        f = lambda fx: ("up %.3g / down %.3g uA, over %+.3f / %+.3f V" % (
            r[fx]["up"]["i_adc_ma"] * 1e3, r[fx]["down"]["i_adc_ma"] * 1e3, r[fx]["up"]["over_v"], r[fx]["down"]["over_v"])
            if r[fx] else "strapped")
        print("PIN %-7s none: %s | chosen: %s | strap: %s | needs F4e %s" % (r["label"], f("none"), f("chosen"), f("strap"),
                                                                           r["needs_f4e"]))
    print("F3a needed: %s %s" % (v["_f3a"]["needed"], v["_f3a"]["before_over_v"]))
    print("checks: %d pass, %d fail" % (len(chk) - len(bad), len(bad)))
    print("wrote %s (%d LTspice runs, %d reruns), %.2f MB" % (OUT.relative_to(ROOT), P._RUN["n"], P._RUN.get("retries", 0),
                                                             OUT.stat().st_size / 1e6))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
