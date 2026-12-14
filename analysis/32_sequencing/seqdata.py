"""Every datasheet constant and every stated assumption of the sequencing analysis, once (ana-02 audit).

A constant is defined here, or in analysis/31_power/datasheet.py when the power analysis already has it, with the manifest id
of its sheet and the PDF page it is read from. The models (startup.py, timing.py, powerup.py) and tests/test_sequencing.py
import the names from here, so a changed figure changes the model and the test together; what the tests then check is the
equation or a second method. `SRC[name]` is `(manifest id, page, what the sheet says)`; an assumption is registered with
`assume()` and its reason, not a page.

Not here: the limits the results are judged against (limits.py, written first), the LTC2292 pin figures (limits.LTC2292)
and the shared 1-RX models of powerup_sim.py, which keep their own copy (they are the record of analysis/15_rx1_powerup).
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def _ds31():
    if "ana01_datasheet" in sys.modules:
        return sys.modules["ana01_datasheet"]
    spec = importlib.util.spec_from_file_location("ana01_datasheet", ROOT / "analysis" / "31_power" / "datasheet.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules["ana01_datasheet"] = m
    spec.loader.exec_module(m)
    return m


DS31 = _ds31()
SRC: dict = {}
ASSUMED: dict = {}


def const(name, value, sheet, page, what):
    assert isinstance(page, int) and page >= 1, name
    SRC[name] = (sheet, page, what)
    return value


def reuse(name):
    """A constant of analysis/31_power/datasheet.py, with its source, under the same name."""
    SRC[name] = DS31.SRC[name]
    return getattr(DS31, name)


def assume(name, value, why):
    ASSUMED[name] = why
    return value


LD, TPS38, LMR, TPS = "st-ld39200-datasheet", "ti-tps3808-datasheet", "ti-lmr51420-datasheet", "ti-tps7a49-datasheet"
DS181, UG475, CAP = "amd-ds181-artix7-datasheet", "amd-ug475-pkg-pinout", "dk-cl05a474kp5nnnc"

# ---- LD39200 (DS10079 Rev 3) ------------------------------------------------------------------------------------------
LD_VADJ = reuse("LD_VADJ")                                         # 0.5 V
LD_VOUT_TOL = reuse("LD_VOUT_TOL")                                 # VADJ +-2 % over TJ -40 to 125 C
LD_VDO = reuse("LD_VDO")
LD_VADJ_ABS = const("LD_VADJ_ABS", (-0.3, 2.0), LD, 5, "Table 3 absolute maximum VADJ -0.3 to 2 V")
LD_IADJ = const("LD_IADJ", 100e-9, LD, 6, "Table 5 IADJ 100 nA (typical column; no maximum, direction not stated)")
LD_ISC = const("LD_ISC", 3.5, LD, 7, "Table 5 ISC 3.5 A typical at VOUT 0 (no minimum or maximum; Table 6 p8 the same; "
                                     "section 6.1 p9: the current is held at the limit, typically 3.5 A)")
LD_EN = const("LD_EN", (0.5, 1.2), LD, 7, "Table 5 VEN logic low 0.5 V max, logic high 1.2 V min")
LD_PG = const("LD_PG", (0.92, 0.80), LD, 7, "Table 5 PG rising 0.92 x VOUT, falling 0.8 x VOUT (typical only)")
LD_PG_VOL = const("LD_PG_VOL", (0.4, 6e-3), LD, 7, "Table 5 PG low 0.4 V max at 6 mA")
LD_FIG23 = const("LD_FIG23", dict(vin=3.7, vout=3.3, iout=0.1, cout_uf=10.0), LD, 13,
                 "Figure 23 start-up without CBYP: VIN 3.7 V, VOUT 3.3 V, 100 mA, CIN = COUT = 10 uF; one typical curve, "
                 "no spread (read into ld39200_fig23.csv, fitted by powerup_sim.fit_ld39200: 0.18 ms to 90 %)")
LD_REVERSE = const("LD_REVERSE", "no reverse current OUT to IN; disabled: a few uA sunk from OUT", LD, 9, "section 6.5")

# ---- TPS3808 (SBVS050N) -----------------------------------------------------------------------------------------------
TPS38_VIT = const("TPS38_VIT", {"G09": 0.84, "G18": 1.67}, TPS38, 3, "Table 4-1 threshold voltage of the fixed versions")
TPS38_VIT_TOL = const("TPS38_VIT_TOL", 0.015, TPS38, 6, "6.5 VIT accuracy +-1.5 % for VIT <= 3.3 V, TJ -40 to 125 C")
TPS38_HYS = const("TPS38_HYS", (0.0, 0.01, 0.025), TPS38, 6,
                  "6.5 VHYS fixed versions 1 % typ, 2.5 % max of VIT (no minimum: 0 is taken)")
TPS38_TD_MS = const("TPS38_TD_MS", (12.0, 20.0, 28.0), TPS38, 7, "6.6 td with CT open 12 / 20 / 28 ms")
TPS38_VPOR = const("TPS38_VPOR", 0.8, TPS38, 6, "6.5 VPOR 0.8 V max")
TPS38_TSR_US = const("TPS38_TSR_US", 20.0, TPS38, 7, "6.6 SENSE to RESET delay 20 us")
TPS38_RON = assume("TPS38_RON", 750.0, "RESET low-side resistance from VOL 0.3 V at 0.4 mA (p6), the model's value")

# ---- LMR51420 (SLUSEF6C) ---------------------------------------------------------------------------------------------
LMR_TSS_MS = const("LMR_TSS_MS", (3.2, 4.0, 5.4), LMR, 5, "7.5 tSS internal fixed soft start 3.2 / 4.0 / 5.4 ms")
LMR_UVLO_R = const("LMR_UVLO_R", (3.89, 4.5), LMR, 5, "7.5 VIN UVLO rising 3.89 typ, 4.5 max")
LMR_UVLO_F = const("LMR_UVLO_F", (3.35, 3.58), LMR, 5, "7.5 VIN UVLO falling 3.35 min, 3.58 typ")
LMR_DMAX = const("LMR_DMAX", 0.98, LMR, 6, "7.6 DMAX 98 % typical (= tON-MAX / (tON-MAX + tOFF-MIN), note 2)")
LMR_ILIM = reuse("LMR_ILIM")
LMR_VOUT_REG = const("LMR_VOUT_REG", (-0.015, 0.025), LMR, 6, "7.6 VOUT regulation -1.5 / +2.5 % (PFM)")
LMR_VFB = reuse("LMR_VFB")

# ---- TPS7A4901 ---------------------------------------------------------------------------------------------------------
TPS_TSS_PER_NF_MS = const("TPS_TSS_PER_NF_MS", 1.4, TPS, 12, "equation 1: tSS (ms) = 1.4 x CNR/SS (nF); typical, no spread")
# ana-02 audit: the start-up model of record is fitted to Figure 20 (an exponential reference, tau proportional to CNR/SS),
# not equation 1's linear ramp (which ends where Figure 20 is about 99 % up): the points are tps7a49_fig20.csv, read from
# the figure (5 ms/div, 112 px/div; VOUT 0 to its 1.2 V end), fitted by startup.fit_fig20().
TPS_FIG20 = const("TPS_FIG20", dict(cnr_nf=10.0, vout_v=1.2, csv="tps7a49_fig20.csv"), TPS, 10,
                  "Figure 20 capacitor-programmable soft start: CNR/SS 10 nF, VOUT 1.2 V, VIN 3 V, 100 mA, COUT 10 uF")
TPS_REVERSE = const("TPS_REVERSE", 0.3, TPS, 5, "6.1 absolute maximum OUT pin to IN pin -36 to +0.3 V; the sheet states no "
                    "reverse current and draws no body diode (Functional Block Diagram p12: a 'Pass Device' only)")
U21_BODY = assume("U21_BODY", dict(Is=1e-11, N=1.0, Rs=0.3),
                  "a reverse path OUT to IN through the pass device's body diode, as the LP5907 wrapper's DBODY: the sheet's "
                  "+0.3 V OUT-to-IN limit implies a junction but gives no current; run as a variant beside the model with none")
TPS_VFB = reuse("TPS_VFB")
TPS_VIN_OP = reuse("TPS_VIN_OP")
TPS_VDO = reuse("TPS_VDO")
TPS_ILIM = const("TPS_ILIM", 0.309, TPS, 6, "6.5 ICL current limit 309 mA typical")

# ---- XC7A100T (DS181 v1.27.1) ------------------------------------------------------------------------------------------
FPGA_ICCINTQ = reuse("FPGA_ICCINTQ")
FPGA_ICCBRAMQ = reuse("FPGA_ICCBRAMQ")
FPGA_ICCINT_ON = reuse("FPGA_ICCINT_ON")                           # + 170 mA
FPGA_ICCBRAM_ON = reuse("FPGA_ICCBRAM_ON")                         # + 60 mA
FPGA_ICCAUX_ON = const("FPGA_ICCAUX_ON", 40.0, DS181, 8, "Table 6 power-on ICCAUXMIN = ICCAUXQ + 40 mA (XC7A100T)")
FPGA_ICCO_ON = const("FPGA_ICCO_ON", 40.0, DS181, 8, "Table 6 power-on ICCOMIN = ICCOQ + 40 mA per bank (XC7A100T)")
FPGA_VCCO_BANKS = const("FPGA_VCCO_BANKS", 5, UG475, 38,
                        "FTG256 XC7A100T: banks 0, 14, 15, 34 and 35 bonded, all on /3V3D on this board (23 VCCO balls)")

# ---- capacitors with no DC-bias curve on file (the audit's bounded derating) --------------------------------------------
X5R_TCC = reuse("X5R_TCC")                                         # +-15 % over -55 to 85 C (the class limit)
X5R_MAX_C = reuse("X5R_MAX_C")
CAP_TOL_LETTER = reuse("CAP_TOL_LETTER")
CL05_X5R = const("CL05_X5R", 0.15, CAP, 2, "CL05A474KP5NNNC: X5R, -55 to 85 C, capacitance change within +-15 %; "
                                            "capacitance measured at 1 kHz, 1 Vrms after heat treatment (the tolerance point)")
CAP_RATED_V = {}
for _mpn, _v, _what in (("CL05A474KP5NNNC", 10.0, "470 nF 10 V X5R 0402"), ("CL05B104KO5NNNC", 16.0, "100 nF 16 V X7R 0402"),
                        ("CL05C100JB5NNNC", 50.0, "10 pF 50 V C0G 0402"), ("CL10A105KB8NNNC", 50.0, "1 uF 50 V X5R 0603"),
                        ("CL10A475KO8NNNC", 16.0, "4.7 uF 16 V X5R 0603"), ("CL31A476MPHNNNE", 10.0, "47 uF 10 V X5R 1206"),
                        ("CL32A107MPVNNNE", 10.0, "100 uF 10 V X5R 1210"), ("CL21A106KAYNNNE", 25.0, "10 uF 25 V X5R 0805"),
                        ("CL05B103KB5NNNC", 50.0, "10 nF 50 V X7R 0402")):
    CAP_RATED_V[_mpn] = const("CAP_V_" + _mpn, _v, "dk-" + _mpn.lower(), 1, "page 1 description: " + _what)
CAP_BIAS_CURVE_ID = "samsung-cl21a106kaynnne-sheet"
CAP_BIAS_RULE = assume("CAP_BIAS_RULE", dict(scale=2.0, cap=0.80, rated_ref_v=25.0),
                       "A part with no DC-bias curve on file loses at most twice what the one curve on file "
                       "(CL21A106KAYNNNE, 0805 25 V X5R, analysis/31_power/dcbias_cl21a106.csv) loses at the same fraction of "
                       "its rated voltage, and never more than 80 % of its value. Smaller cases and thinner dielectrics lose "
                       "more than the 0805 part at the same field, which the factor 2 covers; the 80 % cap is the largest "
                       "loss of the curve itself (at 2/3 of its rating it has lost 77 %). The bound is a range, not a figure: "
                       "the vendor curve of each part settles it (finding).")
CAP_MAX_RULE = assume("CAP_MAX_RULE", "nominal x (1 + tolerance), no DC-bias loss",
                      "the physical maximum of a class II part: its tolerance is set at 25 C after heat treatment, where X5R "
                      "is near the top of its temperature curve (the sheet's example X5R curve, CL05A474KP5NNNC p12 section "
                      "2-5), so the +15 % class figure is a bound below 25 C the capacitance does not reach above nominal; "
                      "DC bias only lowers it")

# ---- the 12 V input --------------------------------------------------------------------------------------------------
ADAPTER_C_UF = assume("ADAPTER_C_UF", 1000.0,
                      "the output capacitance of a 12 V wall adapter switched off at the wall (not on file: a typical "
                      "12 V 2 A adapter has 680 to 2200 uF): it stays on the jack and the board discharges it")
TR12_MS = assume("TR12_MS", 1.0, "the 12 V rise time at plug-in (not on file; analysis/31_power hot plug for the edge)")
I12_PRIMARY_HOLDUP_MS = assume("I12_PRIMARY_HOLDUP_MS", 0.0,
                               "the adapter's own hold-up after the wall is switched off is not counted (it only delays "
                               "the fall)")


def table():
    rows = [(k, v[0], v[1], v[2]) for k, v in SRC.items()]
    rows += [(k, "assumption", "", w) for k, w in ASSUMED.items()]
    return rows


if __name__ == "__main__":
    for r in table():
        print("%-22s %-32s %-4s %s" % r)
