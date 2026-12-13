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
    ./run --sim-batch python3 -u analysis/32_sequencing/powerup.py
Options: --review (the two extreme corners, IF off, the board as built: about 15 s; writes build/review/powerup.json,
never sim/), --quick (the same as --review), --jobs N (parallel LTspice runs, default 3, at most 4), --netlist-only
(export the netlist of kicad/, check what the model expects against it, write the netlist of one case to
sim/powerup_case.cir; no simulator). Every case goes through simcache.py (one cache keyed by the netlist's hash), so a
case options.py or port.py also runs (the board as built) is simulated once.
Writes analysis/32_sequencing/sim/powerup.json.

Run time (ana-02 audit). The 200 kHz IF drive is replaced by its peak envelope: a current into the inverting input of each
LT6232 section equal to the peak mixer amplitude over the input resistance (the AC coupling capacitors C9, C16, C37, C38
block any DC on the mixer side), scaled by 5VF as the sine was. Justification: the rails move over 0.1 ms to 100 ms, two to
four orders slower than the 5 us IF period; the input network is flat at 200 kHz (the 10 nF coupling capacitor is 80 ohm
against 1 kohm, the 5 pF feedback capacitor 160 kohm against 10 kohm), so the pins see the sine's peak, and holding the peak
is conservative for the time a pin spends over its limit. The pins are symmetric, so one polarity covers both. With no
200 kHz to resolve, the step is 20 us (the 3V3D ramp, the fastest edge, is 0.14 ms and LTspice shortens the step at every
event), and a case takes a few seconds instead of minutes.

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
import seqdata as D  # noqa: E402
import simcache  # noqa: E402
sys.path.insert(0, str(ROOT / "tools"))
import whatif  # noqa: E402

CURRENTS = ROOT / "analysis" / "31_power" / "sim" / "currents.json"
OUT = whatif.data_dir(HERE) / "sim" / "powerup.json"
REVIEW_OUT = HERE / "build" / "review" / "powerup.json"
MAX_JOBS = simcache.MAX_JOBS

# ---- models of this folder (powerup_sim.py stays the same code as the 1-RX copy) ------------------------------------------
# BUCK with the maximum duty cycle (LMR51420 DMAX 98 % typical, p.6): in dropout the output follows DMAX x VIN.
BUCKD = """.subckt BUCKD in out params: vset=3.81 tss=4m uvr=3.89 uvf=3.58 ilim=3.5 eff=0.9 dmax=0.98
Vone one 0 1
Suv one ena in 0 SWUV
Rg ena 0 1k
.model SWUV SW(Ron=1 Roff=1G Vt={(uvr+uvf)/2} Vh={(uvr-uvf)/2})
Cr r 0 1u
Rr r 0 100Meg
Bq 0 r I=limit((V(ena)-0.4)*10,0,1)*limit((1-V(r))*1000,0,1)*1u/{tss}-limit((0.6-V(ena))*10,0,1)*V(r)/1
Etgt tgt 0 VALUE={min(vset*min(V(r),1),dmax*max(V(in),0))}
Bo 0 so I=limit((V(tgt)-V(so))/50m,0,{ilim})
Vsn so out 0
Bin in 0 I=limit((V(ena)-0.4)*10,0,1)*V(out)*I(Vsn)/{eff}/max(V(in),1)
.ends
"""
# TPS3808 with a smooth stop of its delay timer (the step if() of powerup_sim.TPS3808 makes LTspice cut its step at every
# sample once the timer is full); the same thresholds, delay and output.
TPS3808S = """.subckt TPS3808S vdd sense rst params: vit=0.84 hys=0.01 td=20m vpor=0.8 ron=750 tsr=20u
Vone one 0 1
Ss one sok sense 0 SWS
Rso sok 0 1k
.model SWS SW(Ron=1 Roff=1G Vt={vit*(1+hys/2)} Vh={max(vit*hys/2,1u)})
Bok ok 0 V=if(V(sok)>0.5,1,0)*if(V(vdd)>{vpor},1,0)
Bokd okd 0 V=min(V(ok),delay(V(ok),{tsr}))
Ct tm 0 1u
Btm 0 tm I=if(V(okd)>0.5,1u/{td}*limit((1.02-V(tm))*100,0,1),-V(tm))
Bas as 0 V=if(V(tm)<1,1,0)*if(V(vdd)>{vpor},1,0)
Srst rst 0 as 0 SWR
.model SWR SW(Ron={ron} Roff=1G Vt=0.5 Vh=0.1)
.ends
"""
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


LD_T90_MS = S.fig23_t90_ms()       # Figure 23's reference, typical, 0.18 ms: the sheet gives no spread (no 0.1 / 0.3 ms ends)
MAXSTEP_US = 20.0


def params(**kw) -> dict:
    """One case. `corner` (fast / typ / slow) sets, unless given, `capk` (rail capacitance min / typ / max), `adjk` (the
    corner of each adjustable LD39200 from startup.adj_corners: fast / typ / slow / vf_min / vf_max) and `tssk` (U21's
    soft-start capacitor min / typ / max): mixed corners set them apart. `tps` is U50, `tps2` U51 (each with its own
    threshold, hysteresis and delay); `pon` adds DS181 Table 6's power-on currents; `c_adapter_uF` hangs the adapter's bulk
    capacitance on 12 V (a slow fall at removal); `if_amp` is the peak mixer amplitude of the IF envelope."""
    # the typical buck soft start is the sheet's typical tSS (ti-lmr51420 p5: 3.2 / 4.0 / 5.4 ms), the value Figure 9-4 is
    # drawn at (ana-02 audit; it was the minimum, 3.2 ms); the power corners set their own (powerup_sim.power_cases)
    tss_typ = D.LMR_TSS_MS[1]
    p = dict(tss17=tss_typ, tss18=tss_typ, tss19=tss_typ, uvr=P.UVLO_RISE[0], uvf=P.UVLO_FALL[0], tr12=D.TR12_MS, ton=80.0,
             ld_t90=LD_T90_MS, von=P.EN_VIL, vpgmin=1.25, if_amp=0.0, diode="typ", ro=P.RO_U6, ipu=P.IRPU[1],
             ty2=0.0, y2_vstart=P.U6_VDD_MIN, t_off=T_OFF_MS, tstop=T_STOP_MS, maxstep_us=MAXSTEP_US, fix="none",
             bat="typ", u39="nosink", iavdd="typ", ctl="pullup", corner="typ", capk=None, adjk=None, tssk=None,
             pon=False, c_adapter_uF=0.0, dmax=D.LMR_DMAX,
             tps=dict(vit=P.TPS_VIT[1], hys=P.TPS_HYS[1], td_ms=P.TPS_TD_MS[1]),
             tps2=dict(vit=D.TPS38_VIT["G18"], hys=P.TPS_HYS[1], td_ms=P.TPS_TD_MS[1]), timeout_s=400, opts="method=gear")
    p.update(kw)
    p["capk"] = p["capk"] or CAPK[p["corner"]]
    p["adjk"] = p["adjk"] or p["corner"]
    p["tssk"] = p["tssk"] or p["corner"]
    return p


def corners():
    """The eight power corners of rx1-05: U17 and U18 soft start fast / slow, the LDO flag fast / slow (UVLO, the LD39200 EN
    threshold, the LP5907 turn-on; powerup_sim.power_cases). The LD39200 reference is Figure 23's typical in both (no
    spread is published). The fast side takes the smallest capacitances and the fastest divider corner, the slow side the
    largest and the slowest (startup.adj_corners, every sign combination); mixed corners (main()) set them apart."""
    return [(nm, dict(kw, ld_t90=LD_T90_MS, corner="fast" if nm.endswith("f") else "slow")) for nm, kw in P.power_cases()]


CAPK = {"fast": "min", "typ": "typ", "slow": "max"}      # rail capacitance corner of each start-up corner


def pin_block(L, name, node, cpf):
    L += ["C%s %s 0 %gp" % (name, node, cpf * 1e12), "D%su %s v3v0 DCL" % (name, node), "D%sd 0 %s DCL" % (name, node)]


def if_chain(L, tag, vcm, ia, ib, v, env_amp=0.0):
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
    if env_amp:
        # the IF's peak envelope: each side carries half the differential peak, into the inverting input through Rin + Rs
        L += ["Benv%s 0 inv%s I=%.6g*min(max(V(v5f),0)/5,1)" % (ia, ia, 0.5 * env_amp / (v[r_in_a] + rs)),
              "Benv%s inv%s 0 I=%.6g*min(max(V(v5f),0)/5,1)" % (ib, ib, 0.5 * env_amp / (v[r_in_b] + rs))]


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
    cap = S.rail_caps_uF(inp, p["capk"])
    if p["pon"]:          # DS181 Table 6 (p.8): the minimum current each supply must deliver at power-on, on top of the load
        loads = dict(loads)
        loads["1V0"] += (D.FPGA_ICCINT_ON + D.FPGA_ICCBRAM_ON) * 1e-3
        loads["1V8"] += D.FPGA_ICCAUX_ON * 1e-3
        loads["3V3D"] += D.FPGA_ICCO_ON * D.FPGA_VCCO_BANKS * 1e-3
    k = p["ld_t90"] * 1e3 / fit["t90_us"]
    td, tau = fit["td_us"] * k, fit["tau_us"] * k
    is_, rs_ = P.DIODES[p["diode"]]
    ld = lambda vo: "PARAMS: vnom=%g td=%gu tau=%gu von=%g voff=%g vdo=%g ilim=%g vpgmin=%g" % (
        vo, td, tau, p["von"], P.EN_VIL, P.VDO, P.ILIM_LDO, p["vpgmin"])
    iav = ia[p["iavdd"]] * 1e-3
    adj = lambda reg, vin, en, out, pg: S.ldo_adj_lines(reg, inp["ldo_adj"][reg], p["adjk"], fit, p, vin, en, out, pg,
                                                       ld_t90_ms=p["ld_t90"])
    tps = inp["tps"]
    bk = lambda ref, rail, tss: "X%s v12 %s BUCKD PARAMS: vset=%g tss=%gm uvr=%g uvf=%g ilim=%g dmax=%g" % (
        ref, P.NODE[rail], P.NOM[rail], tss, p["uvr"], p["uvf"], P.ILIM_BUCK, p["dmax"])
    L = ["* ana-02: 2-RX power-up / 12 V removal as built, LTC2292 on U8, LP5907-3.0 on U20 and U39, corner %s (C %s, "
         "dividers %s)" % (corner, p["capk"], p["adjk"]),
         BUCKD, P.LD39, S.LD39ADJ, S.TPS7A49, TPS3808S, ".include lp5907.lib", ".lib LTC2.lib",
         "Vs v12s 0 PWL(0 0 %gm 12)" % p["tr12"], "Rs12 v12s v12x 50m", "S12 v12x v12 toff 0 SW12",
         "Vtoff toff 0 PWL(0 1 %gm 1 %gm 0)" % (p["t_off"], p["t_off"] + 0.001),
         ".model SW12 SW(Ron=1m Roff=1G Vt=0.5 Vh=0.1)", "C12 v12 0 %gu" % cap["12V"]]
    if p["c_adapter_uF"]:
        L += ["* the adapter's bulk capacitance (assumed, seqdata.ADAPTER_C_UF) stays on 12 V when the mains goes: a slow fall",
              "Cadapt v12 0 %gu" % p["c_adapter_uF"]]
    L += ["* 12 V direct load: R25 and D3 (the LED branch)", "Rl12 v12 0 %g" % (12.0 / loads["12V"]),
         "* U21 (10V): TPS7A4901, IN and EN on 12 V; the output follows the NR/SS reference, exponential with tau in "
         "proportion to C95 (fitted to Figure 20, p10)",
         "XU21 v12 v10 TPS7A49 PARAMS: vset=%g tau=%gm vinmin=%g vdo=%g ilim=%g" % (
             tps["vout_typ_v"], tps["tau_s"][p["tssk"]] * 1e3, S.VIN_MIN_TPS, S.VDO_TPS[0], S.ILIM_TPS),
         "C10v v10 0 %gu" % cap["10V"], "R10v v10 0 %g" % (tps["vout_typ_v"] / loads["10V"]),
         bk("U17", "1V0", p["tss17"]), bk("U18", "3V8", p["tss18"]), bk("U19", "5V6", p["tss19"]),
         "C1v0 v1v0 0 %gu" % cap["1V0"], "C3v8 v3v8 0 %gu" % cap["3V8"], "C5v6 v5v6 0 %gu" % cap["5V6"],
         "R1v0 v1v0 0 %g" % (P.NOM["1V0"] / loads["1V0"]), "R3v8 v3v8 0 %g" % (P.NOM["3V8"] / loads["3V8"]),
         "R5v6 v5v6 0 %g" % (P.NOM["5V6"] / loads["5V6"]),
         "* U22 (5V): LD39200 adjustable, IN and EN on 5V6 (R43 / R44 divider, C96 OUT to ADJ); FB13 feeds 5VF",
         "C5v v5v 0 %gu" % cap["5V"], "R5v v5v 0 %g" % (5.0 / loads["5V"])] + adj("U22", "v5v6", "v5v6", "v5v", "pg22") + [
         "* U20 (3V0 of the RF chain) and U39 (3V0 of the ADC): LP5907-3.0, IN and EN on 3V8"]
    if p.get("u21_body"):
        b = D.U21_BODY
        L += ["* U21 reverse path (variant, seqdata.U21_BODY assumed): a body diode OUT to IN; the sheet gives only the +0.3 V "
              "OUT-to-IN limit (p5)", "Dbody21 v10 v12 DBODY21",
              ".model DBODY21 D(Is=%g N=%g Rs=%g Cjo=0)" % (b["Is"], b["N"], b["Rs"])]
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
          "XU50 v3v8 v1v0 en23 TPS3808S PARAMS: vit=%g hys=%g td=%gm vpor=%g" % (p["tps"]["vit"], p["tps"]["hys"], p["tps"]["td_ms"], P.TPS_VPOR),
          "XU51 v3v8 v1v8 pg23 TPS3808S PARAMS: vit=%g hys=%g td=%gm vpor=%g" % (p["tps2"]["vit"], p["tps2"]["hys"], p["tps2"]["td_ms"], P.TPS_VPOR),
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
          "* the IF: its peak envelope (module docstring), not the 200 kHz sine; the mixer sources stay at 5VF",
          "Bctl ctl 0 V=0"]
    # chain 2 -> channel A (U45 A out /ADC2- via R41, R99 to AINA-; U45 B out /ADC2+ via R42, R97 to AINA+)
    if_chain(L, "2", "vcmb", "A", "B", v, p["if_amp"])
    # chain 1 -> channel B (U45 C out /ADC1- via R63, R98 to AINB-; U45 D out /ADC1+ via R64, R100 to AINB+)
    if_chain(L, "1", "vcma", "C", "D", v, p["if_amp"])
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
            "V(v5v) V(v10) V(v3v0r) V(adj22) V(adj23) V(adj24) I(DadjU22) I(DadjU23) I(DadjU24) "
            + " ".join("V(%s)" % n for n in sorted(set(pins.values())))
            + " " + " ".join("I(D%s%s)" % (n, s) for n in pins for s in ("u", "d"))
            + "".join(" I(Db%s)" % n for n in bat) + (" I(Dbody21)" if p.get("u21_body") else ""))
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
    sim = simcache.run(text, None, ton_us=p["ton"], timeout=p["timeout_s"])
    low = {k.lower(): np.asarray(x, dtype=float) for k, x in sim.items() if k not in ("log_warn", "meas")}
    t = np.abs(low["t"])
    wave = lambda name: low[name.lower()]
    names = ("v12", "v3v8", "v5v6", "v1v0", "v3v0", "v3v3a", "v1v8", "v3v3d", "pg23", "en23", "vcma", "vcmb",
             "v5v", "v10", "v3v0r", "adj22", "adj23", "adj24")
    w = {n: wave("V(%s)" % n) for n in names + tuple(sorted(set(pins.values())))}
    t_off = p["t_off"] * 1e-3
    res = {"params": dict(p), "pins": {}, "bat_ma": {}, "rails": {}, "falls": {}, "adj": {}}
    for nm, node in pins.items():
        res["pins"][nm] = pin_metrics(t, w[node], w["v3v0"], wave("I(D%su)" % nm), wave("I(D%sd)" % nm), t_off)
        res["pins"][nm]["kind"] = PINS[nm][1]
    dt = np.diff(t, prepend=t[0])
    # ADJ of U22, U23, U24 below ground (audit item 7): the lowest voltage, the clamp diode's peak current and the time below
    # the -0.3 V absolute minimum (st-ld39200-datasheet p.5), at power-up and at removal
    for reg in ("U22", "U23", "U24"):
        va, ida = w["adj" + reg[1:]], wave("I(Dadj%s)" % reg)       # anode on GND: positive = the clamp conducting
        res["adj"][reg] = {ph: {"min_v": float(va[m].min()), "i_clamp_peak_ma": float(max(ida[m].max(), 0.0) * 1e3),
                                "t_below_us": float(dt[m][va[m] < D.LD_VADJ_ABS[0]].sum() * 1e6)}
                           for ph, m in (("up", t < t_off), ("down", t >= t_off))}
    for n in bat:
        i = wave("I(Db%s)" % n)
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
    res["log_warn"] = bool(sim["log_warn"])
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
        # the whole power-up, 0 to 120 ms, for the timing diagram (rails and the two supervisor outputs)
        g = np.arange(0.0, 120.0001, 0.25)
        tr = {"t_ms": g.round(3).tolist()}
        for n in ("v12", "v3v8", "v5v6", "v1v0", "v1v8", "v3v3d", "v3v3a", "v3v0", "v5v", "en23", "pg23"):
            tr[n] = np.interp(g, t * 1e3, w[n]).round(4).tolist()
        res["traces"]["full"] = tr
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
    s["adj"] = c["adj"]
    s["corner"] = {k: c["params"][k] for k in ("corner", "capk", "adjk", "tssk", "pon", "c_adapter_uF", "tr12")}
    s["sup"] = {"u50": dict(c["params"]["tps"]), "u51": dict(c["params"]["tps2"])}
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


TWO = ("u17f_u18f_ldof", "u17s_u18s_ldos")


def sup_kw(end50: int, end51: int) -> dict:
    """U50 and U51 at the given ends (0 early: lowest threshold, no hysteresis, 12 ms; 2 late: highest, 2.5 %, 28 ms), each
    on its own (the audit: the two delays are separate parameters)."""
    return dict(tps=dict(vit=P.TPS_VIT[end50], hys=P.TPS_HYS[end50], td_ms=P.TPS_TD_MS[end50]),
                tps2=dict(vit=D.TPS38_VIT["G18"] * P.TPS_VIT[end51] / P.TPS_VIT[1], hys=P.TPS_HYS[end51],
                          td_ms=P.TPS_TD_MS[end51]))


def jobs_of(review: bool = False, sup_only: bool = False) -> list:
    """(set, tag, params, save_traces) of every case. --review: the two extreme corners, IF off, the board as built."""
    amp_fs = amp_fs_v(vals())
    cs = corners()
    cd = dict(cs)
    if review:
        return [("main", "%s_if0_nosink_none" % nm, params(**cd[nm], u39="nosink", fix="none"), True) for nm in TWO]
    J = []
    for nm, kw in cs:
        for ifn, amp in (("if0", 0.0), ("iffs", amp_fs)):
            for mode in ("nosink", "ti"):
                for fx in FIXSETS:
                    tr = mode == "nosink" and nm in TWO and fx == "none"
                    J.append(("main", "%s_%s_%s_%s" % (nm, ifn, mode, fx), params(**kw, if_amp=amp, u39=mode, fix=fx), tr))
    # ana-02 step 4: the supervisor ends against the fast and the slow power corner; "early" releases as soon as the sheet
    # allows, "late" as late; supEL / supLE take U50 and U51 at opposite ends (the audit). They join 'main'.
    SJ = []
    for sn, (e50, e51) in {"supE": (0, 0), "supL": (2, 2), "supEL": (0, 2), "supLE": (2, 0)}.items():
        for nm in TWO:
            for mode in ("nosink", "ti"):
                for fx in FIXSETS:
                    SJ.append(("main", "%s_%s_if0_%s_%s" % (sn, nm, mode, fx),
                               params(**dict(cd[nm], **sup_kw(e50, e51)), u39=mode, fix=fx), False))
    if sup_only:
        return SJ
    J += SJ
    # the audit's mixed corners (capacitance and divider corner apart from the speed flag), the power-on currents of DS181
    # Table 6, the slow 12 V fall of an unplugged adapter, and the lowest final 1V8 against the latest U51 (item 2).
    extra = {"mixC": [("u17f_u18f_ldof", dict(capk="max", adjk="slow", tssk="slow")),
                      ("u17s_u18s_ldos", dict(capk="min", adjk="fast", tssk="fast"))],
             "pon": [(nm, dict(pon=True)) for nm in TWO],
             "wall": [(nm, dict(c_adapter_uF=D.ADAPTER_C_UF, tstop=T_OFF_MS + 120.0)) for nm in TWO],
             "vfmin": [("u17s_u18s_ldos", dict(adjk="vf_min", **sup_kw(1, 2))),
                       ("u17s_u18s_ldos", dict(adjk="vf_min"))]}
    for sn, lst in extra.items():
        for i, (nm, kw2) in enumerate(lst):
            for fx in FIXSETS:
                J.append(("x_" + sn, "%s%s_if0_nosink_%s" % (nm, "" if i == 0 or lst[0][0] != nm else "_b", fx),
                          params(**dict(cd[nm], **kw2), u39="nosink", fix=fx), sn == "wall" and fx == "none"))
    variants = [("clamp_weak", dict(diode="weak")), ("clamp_strong", dict(diode="strong")),
                ("bat_weak", dict(bat="weak")), ("bat_strong", dict(bat="strong")),
                ("avdd_max", dict(iavdd="max")), ("ipu_90ua", dict(ipu=P.IRPU[0])), ("ctl_high", dict(ctl="high")),
                ("y2_late", dict(ty2=P.T_Y2_MS, y2_vstart=2.97))]
    for vn, kw2 in variants:
        for nm in TWO:
            for mode in ("nosink", "ti"):
                for fx in FIXSETS:
                    J.append(("sweep_" + vn, "%s_if0_%s_%s" % (nm, mode, fx),
                              params(**cd[nm], u39=mode, fix=fx, **kw2), False))
    return J


EST_CASE_S = 6.0          # measured cold seconds per case (simcache), for the printed estimate


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--netlist-only", action="store_true", help="write sim/powerup_case.cir; no simulator")
    ap.add_argument("--review", action="store_true", help="two extreme corners, IF off -> build/review/powerup.json")
    ap.add_argument("--quick", action="store_true", help="the same as --review (never writes sim/)")
    ap.add_argument("--supervisor", action="store_true", help="only the supervisor-end cases, added to sim/powerup.json")
    ap.add_argument("--jobs", type=int, default=3, help="parallel LTspice runs (default 3, at most 4)")
    a = ap.parse_args(argv)
    if a.netlist_only:
        return main_netlist_only()
    review = a.review or a.quick
    sup_only = a.supervisor
    jobs = max(1, min(MAX_JOBS, a.jobs))
    out_path = REVIEW_OUT if review else OUT
    import time as _time
    t_start = _time.time()
    nl, inp, vcm_c, v = build_inputs()
    loads, ia, fit = load_table(nl), avdd_ma(), P.fit_ld39200()
    amp_fs = amp_fs_v(v)
    import timing
    timing.show(timing.compute())          # the analytic pre-screen first; LTspice confirms it
    J = jobs_of(review, sup_only)
    n_cached = sum(1 for _, _, p_, _ in J if simcache.cached(netlist(p_, loads, fit, inp, ia, v, vcm_c)[0], p_["ton"]))
    print("powerup: %d cases (%d cached), %d jobs: about %.0f s" % (
        len(J), n_cached, jobs, EST_CASE_S * (len(J) - n_cached) / jobs), flush=True)

    def one(job):
        sname, tag, p, tr = job
        c = case_result("a02_%s_%s" % (sname, tag), p, loads, fit, inp, ia, v, vcm_c, save_traces=tr)
        s = summary(c)
        worst = lambda ph: max(s[ph][n]["i_adc_ma"] for n in c["pins"] if n in PINS and PINS[n][1] == "analog")
        wover = lambda ph: max(s[ph][n]["over_v"] for n in c["pins"])
        print("%-18s %-36s analog clamp mA up %8.3g down %8.3g | over V up %+.3f down %+.3f | 3V0 %.3f" % (
            sname, tag, worst("up"), worst("down"), wover("up"), wover("down"), s["v_settled"]["3V0"]), flush=True)
        return sname, tag, c, s

    done = simcache.pmap(one, J, jobs)

    def never_up(s) -> bool:
        """The analytic answer: the case's final 1V8 is below its U51 release level, so 3V3D cannot come up (a finding)."""
        cc = inp["ldo_adj"]["U23"]["corners"][s["corner"]["adjk"]]
        return cc["vf"] < s["sup"]["u51"]["vit"] * (1 + s["sup"]["u51"]["hys"])

    def case_checks(sname, tag, s):
        v3 = s["v_settled"]["3V0"]
        up = s["t_up90_ms"]["3V3D"] is not None and s["t_up90_ms"]["3V3D"] < T_OFF_MS
        out = [("%s %s: 3V0 settles at 3.0 V within the LP5907 +/-2 %% (%.3f V)" % (sname, tag, v3), abs(v3 - 3.0) < 0.06, "check"),
               ("%s %s: 3V8 settles at its set voltage (%.3f V)" % (sname, tag, s["v_settled"]["3V8"]),
                abs(s["v_settled"]["3V8"] - P.NOM["3V8"]) < 0.1, "check"),
               ("%s %s: no simulator timestep or matrix warning" % (sname, tag), not s["log_warn"], "check")]
        if never_up(s):
            out.append(("%s %s: 3V3D does not come up, as the hand margin says (final 1V8 below the U51 release): a finding, "
                        "not a model failure" % (sname, tag), not up, "finding"))
        else:
            out.append(("%s %s: 3V3D comes up before the removal" % (sname, tag), up, "check"))
        return out

    if sup_only:                                   # --supervisor: add the supervisor-end cases to the stored result
        res = json.loads(OUT.read_text())
        bad = []
        for sname, tag, c, s in done:
            res["sets"].setdefault(sname, {})[tag] = s
            for w_, ok, kind in case_checks(sname, tag, s):
                res["checks"].append({"what": w_, "ok": bool(ok), "kind": kind})
                if not ok:
                    bad.append(tag)
        res["verdict"] = pin_verdicts(res["sets"], res["steady"])
        OUT.write_text(json.dumps(res, separators=(",", ":"), default=float))
        print("supervisor cases: %d, failing checks: %s" % (len(done), bad))
        return 1 if bad else 0

    if review:
        res = {"source": "analysis/32_sequencing/powerup.py --review", "sets": {}, "cases": {}, "t_off_ms": T_OFF_MS}
        for sname, tag, c, s in done:
            res["sets"].setdefault(sname, {})[tag] = s
            res["cases"][tag] = {"params": c["params"], "traces": c["traces"]}
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(res, separators=(",", ":"), default=float))
        for sname, tag, c, s in done:
            print("%-28s 90 %% at 1V0 %.2f, 1V8 %.2f, 3V3D %s ms" % (tag, s["t_up90_ms"]["1V0"], s["t_up90_ms"]["1V8"],
                                                                     s["t_up90_ms"]["3V3D"]))
        print("review: %.1f s wall, %s; wrote %s" % (_time.time() - t_start, simcache.summary(), out_path))
        return 0

    sup = {pn: (3.3 * (1 + a), 3.0 * (1 + b_)) for pn, a, b_ in TOL_PAIRS}
    SJ = [("clk", "main", pn, fx) for pn in sup for fx in CLK_FIXES]

    def one_ss(j):
        _, sname, pn, fx = j
        v3d, v3v0 = sup[pn]
        raw, _ = simcache.run_raw(clk_netlist(v3d, v3v0, fx, v), timeout=240)
        r = clk_measure(raw, v3v0, CLK_FIXES[fx]["bat"])
        r.update(set=sname, supply=pn, v3v3d=v3d, v3v0=v3v0, fix=fx)
        return r

    clk = simcache.pmap(one_ss, SJ, jobs)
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
        chk += case_checks(sname, tag, s)
    for r in clk:
        chk.append(("CLK %s %s: pulse widths add to the period (%.2f ns)" % (r["fix"], r["supply"],
                    r["pw_high_ns"] + r["pw_low_ns"]), abs(r["pw_high_ns"] + r["pw_low_ns"] - 25.0) < 0.1, "check"))
    res["checks"] = [{"what": w_, "ok": bool(ok), "kind": kind} for w_, ok, kind in chk]
    res["run"] = {"cases": len(J) + len(SJ), "wall_s": _time.time() - t_start, "cache": simcache.summary(), "jobs": jobs}
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(res, separators=(",", ":"), default=float))
    bad = [w_ for w_, ok, _ in chk if not ok]
    for w_ in bad:
        print("CHECK FAIL", w_)
    print("checks: %d pass, %d fail (%d findings among the checks)" % (len(chk) - len(bad), len(bad),
                                                                        sum(1 for x in chk if x[2] == "finding")))
    print("wrote %s; %.0f s wall; %s" % (out_path, _time.time() - t_start, simcache.summary()))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
