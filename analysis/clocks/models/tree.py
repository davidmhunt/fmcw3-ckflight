"""CLK-05 and CLK-06: the clock tree Y2, U6, the FPGA, the ADC and the ADF4158 reference as fitted, and the clock jitter against the ADC's SNR.

The tree (netlist, sheet /clock/ and /fpga/adc/):

  Y2 TG2520SMN (40 MHz clipped sine, 0.8 Vpp min) -- C308 10 nF -- U6 PL133-37 FIN
  U6 CLK0 -- R13 33 -- /FPGA_CLK -- U30 N11 (bank 14, an MRCC pin; LVCMOS33, VCCO on 3V3D)
  U6 CLK1 -- R16 33 -- /ADF_CLK_REF -- U1 REFIN (pin 9, 10 pF, a CMOS input with threshold AVDD/2)
  U6 CLK2 -- R15 33 -- /ADC_CLK -- U8 CLKA (pin 8) and CLKB (pin 9), and through R21 33 U8 MUX (pin 21)
  U6 VDD and Y2 Vcc -- FB1 (BLM18PG181SN1D) -- 3V3D;  U8 VDD (pins 7, 10, 18, 63) on the ADC 3V0 rail, U8 MODE by R91 4.7 k / R92 10 k

Level.  The loads are CMOS inputs, so the settled high level is U6's own supply (the leakage drop over the 33 ohm is millivolts) and the low level is
0 V: the level at each pin is the rail `power.yaml` gives U6's VDD pin, `rail_voltage_at_pin`, typ, min and max (the ambient case, including FB1's drop).
The limit each pin sets comes from its own sheet: the input levels (VIH, VIL) and the absolute maximum, which for the ADC clock pins is `VDD + 0.3 V`
with VDD the ADC's own rail (N4), for the ADF4158 REFIN `VDD + 0.3 V` on 3V3A, for the FPGA `VCCO + 0.55 V`.
The two rails are independent regulators, so the worst case pairs U6's rail at its maximum with the load's rail at its minimum.

Edge.  U6's output is taken as a linear driver: its resistance follows from the sheet's rise time into 15 pF (2 ns typ, 3 ns max, 10 to 90 %), tr = 2.2 R C, so
R = 61 ohm typ and 91 ohm max; with the 33 ohm series resistor and the load capacitance the edge at the pin is tr = 2.2 (Rdrv + Rs) C. The lumped model
holds while the line is short against the edge (A-LINE); the board's trace length is not read here.

Jitter.  The clock's time jitter at the ADC is the root sum of squares of Y2 (the phase-noise chart of the TG2520SMN sheet, integrated over 1 kHz to the
ADC's Nyquist 20 MHz) and U6 (additive jitter 80 fs, a 12 kHz to 20 MHz band); the ADC's own aperture jitter of 0.2 ps is already in its SNR.
SNR_jitter = -20 log10 (2 pi f_in t_j) (the ADC sheet p15). The sheet gives the ADC's SNR at 5 MHz only (71.4 dB typ), so it is the reference at 2 and 3 MHz.
Nothing here is imported from a sibling domain.
"""
from __future__ import annotations

import math
import pathlib
import sys
from typing import Any

import numpy as np
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import analysis_kit as AK  # noqa: E402
from analysis._shared import netlist as NL  # noqa: E402
from . import phase_noise as PN  # noqa: E402

LTC = "adi-ltc2293-2292-2291-datasheet"
ADF = "adi-adf4158-datasheet"
PL = "microchip-pl133-37-datasheet"
TG = "epson-tg2520smn-datasheet"
XIL = "amd-ds181-artix7-datasheet"
CAP = "dk-cl05b103kb5nnnc"
POWER_YAML = ROOT / "analysis" / "_shared" / "handover" / "power.yaml"

TABLE = AK.Constants()
c = TABLE.const

# ------------------------------------------------------------------------------------------------ the sheets
# LTC2292 (U8)
ADC_ABS_OVER_VDD_V = c("ltc2292_dig_in_abs_over_vdd_v", 0.3, LTC, 2, "Digital Input Voltage -0.3 V to (VDD + 0.3 V) (absolute maximum)", symbol="Digital Input Voltage")
ADC_VIH_V = c("ltc2292_clk_vih_v", 2.0, LTC, 4, "LOGIC INPUTS (CLK, OE, SHDN, MUX): VIH High Level Input Voltage 2 V min, VDD = 3 V", symbol="High Level Input Voltage")
ADC_VIL_V = c("ltc2292_clk_vil_v", 0.8, LTC, 4, "LOGIC INPUTS (CLK, OE, SHDN, MUX): VIL Low Level Input Voltage 0.8 V max, VDD = 3 V", symbol="Low Level Input Voltage")
ADC_IIN_A = c("ltc2292_clk_iin_a", 10e-6, LTC, 4, "LOGIC INPUTS: IIN Input Current VIN = 0 V to VDD, -10 to 10 uA", symbol="Input Current")
ADC_CIN_F = c("ltc2292_clk_cin_f", 3e-12, LTC, 4, "LOGIC INPUTS: CIN Input Capacitance 3 pF (Note 7)", symbol="Input Capacitance")
ADC_FS_MAX_HZ = c("ltc2292_fs_max_hz", 40e6, LTC, 5, "fs Sampling Frequency, LTC2292 1 to 40 MHz (Note 9)", symbol="Sampling Frequency")
ADC_T_DCS_ON_NS = c("ltc2292_t_pulse_dcs_on_ns", 5.0, LTC, 5, "tL CLK Low Time, Duty Cycle Stabilizer On, 5 ns min (tH the same)", symbol="CLK Low Time")
ADC_T_DCS_OFF_NS = c("ltc2292_t_pulse_dcs_off_ns", 11.8, LTC, 5, "tL CLK Low Time, Duty Cycle Stabilizer Off, LTC2292 11.8 ns min (tH the same)", symbol="CLK Low Time")
ADC_JITTER_PS = c("ltc2292_aperture_jitter_ps", 0.2, LTC, 3, "tJITTER Sample-and-Hold Acquisition Delay Time Jitter 0.2 psRMS", symbol="Acquisition Delay Time Jitter")
ADC_SNR_5MHZ_DB = c("ltc2292_snr_5mhz_db", 71.4, LTC, 3, "SNR Signal-to-Noise Ratio, 5 MHz input, LTC2292 typ 71.4 dB (AIN = -1 dBFS)", symbol="Signal-to-Noise Ratio")
# PL133-37 (U6)
U6_TR_TYP_NS = c("pl133_tr_typ_ns", 2.0, PL, 3, "Output Rise Time, 15 pF load, 10/90 % VDD, 3.3 V: 2 ns typ", symbol="Output Rise Time")
U6_TR_MAX_NS = c("pl133_tr_max_ns", 3.0, PL, 3, "Output Rise Time, 15 pF load, 10/90 % VDD, 3.3 V: 3 ns max", symbol="Output Rise Time")
U6_DUTY_MIN = c("pl133_duty_min_pct", 45.0, PL, 3, "Duty Cycle 45 / 50 / 55 %, input duty cycle 50 %", symbol="Duty Cycle")
U6_FIN_MIN_VPP = c("pl133_fin_min_vpp_3v3_50mhz", 0.1, PL, 3, "Input (FIN) Signal Amplitude, internally AC coupled, 3.3 V < 50 MHz: 0.1 V pp min", symbol="Signal Amplitude")
U6_FIN_MIN_150_VPP = c("pl133_fin_min_vpp_150mhz", 0.8, PL, 3, "Input (FIN) Signal Amplitude, internally AC coupled, < 150 MHz, VDD = 2.5 and 3.3 V: 0.8 V pp min", symbol="Signal Amplitude")
U6_ABS_OVER_VDD_V = c("pl133_vi_abs_over_vdd_v", 0.5, PL, 3, "Input Voltage Range VI -0.5 to VDD + 0.5 V; Output Voltage Range VO -0.5 to VDD + 0.5 V", symbol="Input Voltage Range")
U6_JITTER_100_FS = c("pl133_additive_jitter_100mhz_fs", 80.0, PL, 4, "Additive Phase Jitter 80 fs, VDD = 3.3 V, 100 MHz, offset 12 kHz to 20 MHz", symbol="Additive Phase Jitter")
# TG2520SMN (Y2)
Y2_VPP_MIN = c("tg2520smn_vpp_min_v", 0.8, TG, 1, "Output level Vpp 0.8 V min, peak to peak, load 10 kohm // 10 pF", symbol="Output level")
Y2_LOAD_R = c("tg2520smn_load_r_ohm", 10e3, TG, 1, "Output load Load_R 9 / 10 / 11 kohm", symbol="Output load")
Y2_LOAD_C = c("tg2520smn_load_c_f", 10e-12, TG, 1, "Output load Load_C 9 / 10 / 11 pF", symbol="Output load")
Y2_CC_MIN_F = c("tg2520smn_cc_min_f", 10e-9, TG, 1, "Output load Cc 0.01 uF min, DC-cut capacitor attached externally to the out pin", symbol="DC-cut capacitor")
Y2_SYM_MIN = c("tg2520smn_sym_min_pct", 45.0, TG, 1, "Symmetry SYM 45 / 50 / 55 % at the GND level (DC-cut)", symbol="Symmetry")
Y2_FTOL_REFLOW = c("tg2520smn_ftol_reflow_ppm", 1.5, TG, 1, "Frequency tolerance after 2 reflows -1.5 to +1.5 x10^-6", symbol="Frequency tolerance")
Y2_FTC = c("tg2520smn_ftc_ppm", 0.5, TG, 1, "Frequency / temperature characteristics -0.5 to +0.5 x10^-6, -40 to +85 C, reference +25 C", symbol="Frequency / temperature")
# C308 (CL05B103KB5NNNC)
C308_TOL = c("cl05b103_tol", 0.10, CAP, 1, "CAP, 10 nF, 50 V, +-10 %, X7R, 0402; capacitance tolerance +-10 %", symbol="tolerance")
C308_TC = c("cl05b103_tc", 0.15, CAP, 2, "Temperature Characteristics X7R (-55 to 125 C, capacitance change within +-15 %)", symbol="Temperature")
# ADF4158 (U1)
REFIN_SENS_VPP = c("adf4158_refin_sens_vpp", 0.4, ADF, 4, "REFIN Input Sensitivity 0.4 V p-p min to AVDD, biased at AVDD/2", symbol="REFIN Input Sensitivity")
REFIN_CIN_F = c("adf4158_refin_cin_f", 10e-12, ADF, 4, "REFIN Input Capacitance 10 pF max", symbol="REFIN Input Capacitance")
REFIN_IIN_A = c("adf4158_refin_iin_a", 100e-6, ADF, 4, "REFIN Input Current +-100 uA max", symbol="REFIN Input Current")
REFIN_ABS_OVER_VDD_V = c("adf4158_refin_abs_over_vdd_v", 0.3, ADF, 7, "REFIN, RFIN to GND -0.3 V to VDD + 0.3 V (absolute maximum)", symbol="REFIN")
# XC7A100T (U30)
FPGA_VIH_V = c("xc7a_lvcmos33_vih_v", 2.0, XIL, 9, "Table 8 SelectIO DC input levels, LVCMOS33: VIH min 2.000 V", symbol="LVCMOS33")
FPGA_VIL_V = c("xc7a_lvcmos33_vil_v", 0.8, XIL, 9, "Table 8 SelectIO DC input levels, LVCMOS33: VIL max 0.8 V", symbol="LVCMOS33")
FPGA_ABS_OVER_VCCO_V = c("xc7a_vin_abs_over_vcco_v", 0.55, XIL, 1, "Table 1 I/O input voltage (HR I/O banks) -0.4 V to VCCO + 0.55 V", symbol="I/O input voltage")
FPGA_CIN_F = c("xc7a_cin_f", 8e-12, XIL, 3, "CIN die input capacitance at the pad 8 pF max (Table 2 note 2)", symbol="CIN")

ADC_JITTER_S = ADC_JITTER_PS * 1e-12      # s
U6_JITTER_100_S = U6_JITTER_100_FS * 1e-15  # s
KB_TAU = 2.2                      # 10 to 90 % of a first-order step: ln 9
F_CLK_HZ = 40e6                   # the 40 MHz of Y2, the ADC clock and REFIN (docs/firmware-asbuilt.md)
TPD_PS_MM = 6.0                   # propagation delay of microstrip on FR4, ps/mm (A-TPD, order of magnitude)

ASSUMPTIONS = [
    {"id": "A-LEVEL", "what": "the settled high level at each pin is U6's own supply (VDD pin 5 via FB1, `power.yaml` rail_voltage_at_pin, ambient case) and the "
     "low level 0 V; CMOS inputs draw microamps, so the drop over the 33 ohm is under 4 mV (ADF REFIN +-100 uA, ADC +-10 uA per pin) and is added",
     "why": "the sheet gives VOH only into 12 mA (2.4 V min); into a CMOS input the output goes to the rail"},
    {"id": "A-RAILS", "what": "U6's rail and the load's rail are independent regulators: the worst case pairs U6 at its maximum with the load rail at its minimum "
     "(ambient case of `power.yaml`)", "why": "FB1 bead and 3V3D are separate from 3V0 and 3V3A; the finding N4 pairs them the same way"},
    {"id": "A-DRV", "what": "U6 is a linear driver whose resistance follows from the sheet's rise time into 15 pF: R = tr / (2.2 x 15 pF), 61 ohm typ and 91 ohm max", "why":
     "the sheet gives no output impedance; its layout note (p2) quotes a typical 20 ohm CMOS buffer, so this is the larger, slower reading"},
    {"id": "A-LINE", "what": "each clock net is a lumped RC (a 33 ohm series resistor and the pin capacitance); no trace capacitance, no transmission line, no "
     "overshoot or ring is added. The lumped model holds for a trace shorter than about tr / (6 x %g ps/mm) = 55 mm at 2 ns; the traces' length is not read in this "
     "domain" % TPD_PS_MM, "why": "layout geometry belongs to the layout domain; the abs-max rows are therefore the settled level and a ring would add to it"},
    {"id": "A-FIN", "what": "U6's FIN input impedance is not on the sheet, so the load Y2 sees (10 kohm // 10 pF on its own sheet) and the level at FIN behind C308 "
     "are not computed; the check is Y2's 0.8 Vpp minimum against FIN's minimum amplitude", "why": "no figure to read"},
    {"id": "A-DUTY", "what": "the duty cycle at U6's outputs is its 45 to 55 % (p3, input duty 50 %); Y2's own symmetry of 45 to 55 % is not added because the sheets "
     "do not say how a clipped sine's asymmetry crosses U6's input threshold (a linear stack-up, 40 %, is shown as a bound)", "why": "no model of U6's input stage"},
    {"id": "A-ADCSNR", "what": "the ADC's SNR at 2 and 3 MHz is taken as its 5 MHz value, 71.4 dB typ (p3); the sheet's SNR-against-input-frequency plot is not digitised", "why":
     "the SNR of a converter falls with input frequency, so at 2 and 3 MHz this is the conservative reading"},
    {"id": "A-JBAND", "what": "the clock jitter that adds noise to a tone is integrated over 1 kHz to the ADC's Nyquist 20 MHz; Y2's chart ends at 5 MHz (held flat "
     "above, A-Y2 of phase_noise) and U6's 80 fs is for 12 kHz to 20 MHz at 100 MHz, used as it stands at 40 MHz", "why":
     "offsets below 1 kHz are slow wander that an FFT bin does not see; the lower edge moves the Y2 figure by under 1 %"},
]


# ------------------------------------------------------------------------------------------------ inputs
def rails() -> dict[str, dict[str, float]]:
    """Typ, min and max supply at each pin that matters, from `power.yaml` rail_voltage_at_pin."""
    pw = yaml.safe_load(POWER_YAML.read_text())
    rows = pw["quantities"]["rail_voltage_at_pin"]["value"]

    def pick(part: str, group: str) -> dict[str, float]:
        for r in rows:
            if r["part"] == part and r["pin_group"].startswith(group):
                return dict(typ=r["typ_v"], min=r["min_v"], max=r["max_v"], abs_max=r["abs_max_v"], rail=r["rail"], group=r["pin_group"])
        raise KeyError((part, group))

    return dict(u6=pick("U6", "VDD"), y2=pick("Y2", "Vcc"), adc=pick("U8", "VDD"), adf=pick("U1", "AVDD"), fpga=pick("U30", "VCCO"))


def netlist_facts() -> dict[str, Any]:
    """The values this model reads from the netlist, and the connections it relies on (asserted)."""
    nl = NL.read()
    assert nl.net("U6", "3") == nl.net("C308", "2") and nl.net("Y2", "3") == nl.net("C308", "1"), "Y2 OUT -- C308 -- U6 FIN"
    assert nl.net("U6", "4") == nl.net("R13", "2") and nl.net("R13", "1") == nl.net("U30", "N11"), "CLK0 -- R13 -- U30 N11"
    assert nl.net("U6", "1") == nl.net("R16", "2") and nl.net("R16", "1") == nl.net("U1", "9"), "CLK1 -- R16 -- U1 REFIN"
    assert nl.net("U6", "6") == nl.net("R15", "2"), "CLK2 -- R15"
    assert nl.net("R15", "1") == nl.net("U8", "8") == nl.net("U8", "9") == nl.net("R21", "2"), "R15 -- U8 CLKA, CLKB and R21"
    assert nl.net("R21", "1") == nl.net("U8", "21"), "R21 -- U8 MUX"
    assert nl.net("R91", "2") == nl.net("U8", "60") == nl.net("R92", "1") and nl.net("R91", "1") == nl.net("U8", "7"), "MODE divider on the ADC 3V0 rail"
    assert nl.net("R92", "2") == "GND"
    return dict(r13=nl.r("R13"), r15=nl.r("R15"), r16=nl.r("R16"), r21=nl.r("R21"), r91=nl.r("R91"), r92=nl.r("R92"), c308=NL.farads(nl.comps["C308"]["value"]),
                c308_mpn=nl.comps["C308"]["mpn"])


# ------------------------------------------------------------------------------------------------ the arithmetic
def driver_ohm(tr_ns: float) -> float:
    return tr_ns * 1e-9 / (KB_TAU * 15e-12)


def edge_ns(r_drv: float, r_series: float, c_load: float) -> float:
    """10 to 90 % rise time of a first-order edge at the pin."""
    return KB_TAU * (r_drv + r_series) * c_load * 1e9


def periodic_wave(vdd: float, tau_s: float, duty: float = 0.5, period_s: float = 1.0 / F_CLK_HZ, n: int = 400) -> dict[str, list[float]]:
    """Steady-state first-order response of a rail-to-rail square wave through an RC: time (ns) and volts over one period."""
    th, tl = duty * period_s, (1 - duty) * period_s
    a, b = math.exp(-th / tau_s), math.exp(-tl / tau_s)
    # lo = hi * b at the end of the low phase and hi = V (1 - a) + lo * a at the end of the high phase, so lo = V (1 - a) b / (1 - a b)
    lo = vdd * (1 - a) * b / (1 - a * b)
    hi = vdd * (1 - a) + lo * a
    t = np.linspace(0, period_s, n)
    v = np.where(t <= th, vdd + (lo - vdd) * np.exp(-t / tau_s), hi * np.exp(-(t - th) / tau_s))
    return dict(t_ns=(t * 1e9).tolist(), v=v.tolist(), v_lo=float(lo), v_hi=float(hi))


def y2_jitter(f_lo: float = 1e3, f_hi: float = 20e6) -> dict[str, float]:
    """Y2's time jitter over an offset band from its phase-noise chart: sigma^2 = 2 integral L df (one-sided L, two sidebands)."""
    f = np.logspace(math.log10(f_lo), math.log10(f_hi), 4001)
    lin = 10 ** (PN.y2_dbc(f) / 10.0)
    var = 2.0 * float(np.trapezoid(lin, f))
    rad = math.sqrt(var)
    return dict(rad=rad, s=rad / (2 * math.pi * F_CLK_HZ), band=(f_lo, f_hi))


def snr_jitter_db(f_in: float, t_j: float) -> float:
    return -20 * math.log10(2 * math.pi * f_in * t_j)


def snr_sum_db(*snr_db: float) -> float:
    return -10 * math.log10(sum(10 ** (-s / 10.0) for s in snr_db))


# ------------------------------------------------------------------------------------------------ rows
def _row(case: str, key: str, name: str, value: Any, unit: str, limit: str, page: int | None, status: str, note: str, **extra) -> dict:
    return dict(case=case, id=key, field=name, value=value, unit=unit, limit=limit, page=page, status=status, note=note, **extra)


def _load_specs(nf: dict[str, Any], rl: dict[str, dict[str, float]]) -> dict[str, dict[str, Any]]:
    """Each load of U6: its series resistor, capacitance, input levels, absolute-maximum rule, leakage and the rail that sets the rule."""
    return {
        "fpga": dict(name="U30 N11 (FPGA_CLK)", out="CLK0", rs=nf["r13"], c=FPGA_CIN_F, vih=FPGA_VIH_V, vil=FPGA_VIL_V, abs_over=FPGA_ABS_OVER_VCCO_V,
                     rail=rl["fpga"], rail_name="VCCO (3V3D)", abs_page=1, abs_sheet="XC7A100T DS181 Table 1 p1: VIN max VCCO + 0.55 V", i_leak=0.0,
                     lvl_page=9, lvl_sheet="DS181 Table 8 p9, LVCMOS33", c_note="die input capacitance 8 pF max (DS181 p3); package pin parasitics not added"),
        "adc": dict(name="U8 CLKA, CLKB and MUX (ADC_CLK)", out="CLK2", rs=nf["r15"], c=3 * ADC_CIN_F, vih=ADC_VIH_V, vil=ADC_VIL_V, abs_over=ADC_ABS_OVER_VDD_V,
                    rail=rl["adc"], rail_name="VDD (ADC 3V0)", abs_page=2, abs_sheet="LTC2292 p2: digital input voltage -0.3 V to VDD + 0.3 V", i_leak=ADC_IIN_A,
                    lvl_page=4, lvl_sheet="LTC2292 p4 (VDD = 3 V)", c_note="3 pF per pin: CLKA and CLKB on the net, MUX behind R21 33 ohm taken as lumped (9 pF)"),
        "refin": dict(name="U1 REFIN (ADF_CLK_REF)", out="CLK1", rs=nf["r16"], c=REFIN_CIN_F, vih=None, vil=None, abs_over=REFIN_ABS_OVER_VDD_V,
                      rail=rl["adf"], rail_name="AVDD (3V3A)", abs_page=7, abs_sheet="ADF4158 p7: REFIN to GND -0.3 V to VDD + 0.3 V", i_leak=REFIN_IIN_A,
                      lvl_page=4, lvl_sheet="ADF4158 p4: 0.4 Vpp min, biased at AVDD/2 (threshold AVDD/2, p8)", c_note="10 pF max (p4)"),
    }


def analyse() -> dict[str, Any]:
    nf = netlist_facts()
    rl = rails()
    u6 = rl["u6"]
    loads = _load_specs(nf, rl)
    out: dict[str, Any] = dict(assumptions=ASSUMPTIONS, netlist=nf, rails=rl, rows=[], traces={}, levels={}, edges={}, jitter={})
    rows = out["rows"]

    # ---- Y2 into U6
    case = "tree@y2_u6"
    f_tol = (Y2_FTOL_REFLOW + Y2_FTC) * 1e-6
    slew = math.pi * F_CLK_HZ * Y2_VPP_MIN
    rows.append(_row(case, "fin_amp", "Y2 output amplitude against U6's FIN minimum", Y2_VPP_MIN, "Vpp", f">= {U6_FIN_MIN_VPP:g} Vpp at 3.3 V below 50 MHz (PL133-37 p3); "
                     f"{U6_FIN_MIN_150_VPP:g} Vpp is the row for 150 MHz", 3, "pass", f"Y2 gives 0.8 Vpp min (TG2520SMN p1) into its 10 kohm // 10 pF test load: {Y2_VPP_MIN / U6_FIN_MIN_VPP:.0f} x the 40 MHz "
                     f"requirement at 3.3 V (it just meets the 0.8 Vpp row of the 150 MHz range). Slew through zero at 0.8 Vpp: {slew / 1e6:.0f} V/us. "
                     "FIN's input impedance is not given, so the level behind C308 is not computed (A-FIN)", typ=Y2_VPP_MIN, worst=Y2_VPP_MIN, corner="Y2 minimum amplitude", margin=Y2_VPP_MIN - U6_FIN_MIN_VPP))
    cmin = nf["c308"] * (1 - C308_TOL) * (1 - C308_TC)
    rows.append(_row(case, "c308_dc_cut", "C308 DC-cut capacitor against Y2's minimum Cc", round(cmin * 1e9, 2), "nF", f">= {Y2_CC_MIN_F * 1e9:g} nF (TG2520SMN p1, Cc 0.01 uF min)", 1,
                     "flag", f"C308 is {nf['c308'] * 1e9:g} nF ({nf['c308_mpn']}, +-{C308_TOL * 100:g} % tolerance p1, a further +-{C308_TC * 100:g} % over -55 to 125 C p2 of the X7R sheet): "
                     f"{cmin * 1e9:.2f} nF at the worst corner, {(1 - cmin / Y2_CC_MIN_F) * 100:.0f} % below the sheet's minimum, and the nominal part sits exactly at it. "
                     "Its reactance at 40 MHz is under 1 ohm either way, so no level effect is expected; the sheet gives no reason for the minimum, and DC bias is not on this sheet",
                     typ=nf["c308"] * 1e9, worst=round(cmin * 1e9, 2), corner="-10 % tolerance, -15 % temperature", margin=cmin - Y2_CC_MIN_F, limit_kind="min"))
    rows.append(_row(case, "y2_supply", "Y2 supply at its pin", u6["max"], "V", "2.66 to 3.465 V (TG2520SMN p1)", 1,
                     "pass" if rl["y2"]["min"] >= 2.66 and rl["y2"]["max"] <= 3.465 else "fail",
                     f"{rl['y2']['min']:.3f} to {rl['y2']['max']:.3f} V at the pin via FB1 (`power.yaml`, ambient case): margin {3.465 - rl['y2']['max']:.3f} V to the top",
                     typ=rl["y2"]["typ"], worst=rl["y2"]["max"], corner="3V3D at +2 %", margin=3.465 - rl["y2"]["max"]))
    rows.append(_row(case, "y2_ftol_vs_adc_fs", "Y2's highest frequency against the ADC's 40 MHz sampling limit", round(F_CLK_HZ * (1 + f_tol) / 1e6, 6), "MHz",
                     f"<= {ADC_FS_MAX_HZ / 1e6:g} MHz (LTC2292 p5, fs max)", 5, "flag",
                     f"nominal 40 MHz is the limit itself; the TCXO's tolerance after reflow (+-{Y2_FTOL_REFLOW:g} ppm, p1) and over temperature (+-{Y2_FTC:g} ppm) puts it up to "
                     f"{f_tol * 1e6:.1f} ppm ({F_CLK_HZ * f_tol:.0f} Hz) above the sheet's maximum; the sheet states no margin above fs max, so this is outside the printed "
                     "limit by a few ppm (full budget in CLK-08)", typ=F_CLK_HZ / 1e6, worst=round(F_CLK_HZ * (1 + f_tol) / 1e6, 6),
                     corner="+1.5 ppm after reflow, +0.5 ppm over temperature", margin=ADC_FS_MAX_HZ - F_CLK_HZ * (1 + f_tol), limit_kind="max"))

    # ---- U6 to each load: level, edge
    drv = {"typ": driver_ohm(U6_TR_TYP_NS), "max": driver_ohm(U6_TR_MAX_NS)}
    out["driver_ohm"] = drv
    for key, ld in loads.items():
        case = f"tree@{key}"
        r_ld = ld["rail"]
        leak = ld["i_leak"] * ld["rs"]
        hi_typ, hi_max = u6["typ"], u6["max"]
        lim_typ = r_ld["typ"] + ld["abs_over"]
        lim_min = r_ld["min"] + ld["abs_over"]
        margin_typ, margin_worst = lim_typ - hi_typ, lim_min - hi_max
        status = "fail" if margin_worst < 0 else "pass"
        extra_note = ""
        if key == "adc":
            extra_note = (" N4: with the ADC 3V0 rail at its nominal the pin limit is 3.300 V and U6's high level is 3.2996 V, a margin of a third of a millivolt; the sheet gives "
                          "no clamp or input structure, so how much current flows above the limit is not known (the 33 ohm limits it to about "
                          f"{max(hi_max - lim_min, 0) / (nf['r15'] + drv['typ']) * 1e3:.1f} mA if a clamp to VDD conducted there)")
        out["levels"][key] = dict(load=ld["name"], high_typ=hi_typ, high_min=u6["min"], high_max=hi_max, low=0.0, limit_typ=lim_typ, limit_min=lim_min,
                                  margin_typ=margin_typ, margin_worst=margin_worst, vih=ld["vih"], vil=ld["vil"], rail=r_ld)
        rows.append(_row(case, "level_abs", f"{ld['name']}: high level against absolute maximum", round(hi_max, 3), "V",
                         f"<= {ld['rail_name']} + {ld['abs_over']:g} V = {lim_min:.3f} V at the load rail's minimum, {lim_typ:.3f} V typ ({ld['abs_sheet']})", ld["abs_page"], status,
                         f"U6 {ld['out']} high {u6['typ']:.4f} V typ, {u6['max']:.3f} V max (U6 VDD on 3V3D via FB1); the load's rail {r_ld['typ']:.3f} V typ, {r_ld['min']:.3f} V min. "
                         f"Margin {margin_typ * 1e3:+.1f} mV typ, {margin_worst * 1e3:+.0f} mV worst case (U6 rail at its maximum, load rail at its minimum, A-RAILS)." + extra_note,
                         typ=round(hi_typ, 4), worst=round(hi_max, 3),
                         corner=f"U6 rail {(u6['max'] / u6['typ'] - 1) * 100:+.0f} %, load rail {(r_ld['min'] / r_ld['typ'] - 1) * 100:+.1f} % (its rated minimum {r_ld['min']:.2f} V)", margin=round(margin_worst, 4), margin_typ=round(margin_typ, 4),
                         limit_kind="max"))
        if ld["vih"] is not None:
            hi_min = u6["min"] - leak
            m_hi, m_lo = hi_min - ld["vih"], ld["vil"] - 0.0
            rows.append(_row(case, "level_vih", f"{ld['name']}: input levels", round(hi_min, 3), "V",
                             f"VIH >= {ld['vih']:g} V, VIL <= {ld['vil']:g} V ({ld['lvl_sheet']})", ld["lvl_page"], "pass" if m_hi > 0 and m_lo > 0 else "fail",
                             f"high {hi_min:.3f} V at U6's minimum rail (margin {m_hi:.2f} V), low 0 V (margin {m_lo:.2f} V)", typ=round(u6["typ"], 4), worst=round(hi_min, 3),
                             corner="U6 rail -2 %", margin=round(m_hi, 3), limit_kind="min"))
        else:
            amp_min = u6["min"] - leak
            rows.append(_row(case, "level_swing", f"{ld['name']}: swing against the sensitivity", round(amp_min, 3), "Vpp",
                             f">= {REFIN_SENS_VPP:g} Vpp, biased at AVDD/2 (ADF4158 p4)", 4, "pass" if amp_min > REFIN_SENS_VPP else "fail",
                             f"rail-to-rail {amp_min:.2f} Vpp at U6's minimum rail, {amp_min / REFIN_SENS_VPP:.1f} x the minimum; the switching threshold AVDD/2 is "
                             f"{r_ld['min'] / 2:.2f} to {r_ld['max'] / 2:.2f} V against a swing of 0 to {u6['min']:.2f} V",
                             typ=round(u6["typ"], 3), worst=round(amp_min, 3), corner="U6 rail -2 %", margin=round(amp_min - REFIN_SENS_VPP, 3), limit_kind="min"))
            sw_max = u6["max"]
            rows.append(_row(case, "level_swing_max", f"{ld['name']}: swing against the sensitivity range's upper end (AVDD)", round(sw_max, 3), "Vpp",
                             f"<= AVDD = {r_ld['min']:.2f} V at the rail's minimum (ADF4158 p4: 0.4 Vpp min to AVDD max)", 4, "fail" if sw_max > r_ld["min"] else "pass",
                             f"the sheet gives the REFIN sensitivity as a range, 0.4 Vpp to AVDD; U6 swings 0 to {sw_max:.3f} V at its maximum rail, {sw_max - r_ld['min']:+.3f} V against "
                             f"AVDD at its minimum {r_ld['min']:.2f} V (A-RAILS), so the swing is over the sheet's stated maximum (N4); the same pairing as the absolute-maximum row, "
                             "judged here against the sensitivity range instead",
                             typ=u6["typ"], worst=round(sw_max, 3), corner="U6 rail at its maximum, AVDD at its rated minimum", margin=round(r_ld["min"] - sw_max, 3), limit_kind="max"))
            rows.append(_row(case, "rail_vs_recommended", "U1 AVDD against the ADF4158's recommended maximum (the reference swings to U6's rail, not to AVDD)", r_ld["max"], "V",
                             "AVDD 2.7 to 3.3 V (ADF4158 p4 header)", 4, "flag" if r_ld["max"] > 3.3 else "pass",
                             f"3V3A runs {r_ld['min']:.2f} to {r_ld['max']:.2f} V at the pin, above the sheet's 3.3 V; recorded by the power domain, listed here because REFIN is driven from "
                             "3V3D and its threshold is AVDD/2", typ=r_ld["typ"], worst=r_ld["max"], corner="3V3A at +2 %", margin=3.3 - r_ld["max"], limit_kind="max"))
        # edge
        c_ld = ld["c"]
        tr = {k: edge_ns(r, ld["rs"], c_ld) for k, r in drv.items()}
        out["edges"][key] = dict(tr_typ_ns=tr["typ"], tr_max_ns=tr["max"], c=c_ld, rs=ld["rs"], tau_typ_ns=(drv["typ"] + ld["rs"]) * c_ld * 1e9, tau_max_ns=(drv["max"] + ld["rs"]) * c_ld * 1e9)
        half = 0.5 / F_CLK_HZ * 1e9
        out["traces"][key] = {k: periodic_wave(u6["typ"], (drv[k] + ld["rs"]) * c_ld) for k in drv}
        rows.append(_row(case, "edge", f"{ld['name']}: rise time 10 to 90 %", round(tr["max"], 2), "ns",
                         f"no sheet limit on the edge at the pin; it has to reach 90 % within the half period, {half:g} ns", None, "pass" if tr["max"] < half else "fail",
                         f"{tr['typ']:.2f} ns typ, {tr['max']:.2f} ns max = (U6 {drv['typ']:.0f} / {drv['max']:.0f} ohm + {ld['rs']:g} ohm) x {c_ld * 1e12:.0f} pF x 2.2 "
                         f"({ld['c_note']}); {tr['max'] / half * 100:.0f} % of the half period, so the wave reaches both rails each cycle. Lumped, no trace (A-LINE)",
                         typ=round(tr["typ"], 2), worst=round(tr["max"], 2), corner="U6 driver at the sheet's 3 ns", margin=round(half - tr["max"], 2)))
    # ---- ADC clock pulse width, the MODE pin
    case = "tree@adc"
    nfk = nf
    ratio = nfk["r92"] / (nfk["r91"] + nfk["r92"])
    levels = {0.0: "GND: offset binary, DCS off", 1 / 3: "1/3 VDD: offset binary, DCS on", 2 / 3: "2/3 VDD: 2's complement, DCS on", 1.0: "VDD: 2's complement, DCS off"}
    near = min(levels, key=lambda k: abs(k - ratio))
    dcs_on = near in (1 / 3, 2 / 3)
    out["adc_mode"] = dict(ratio=ratio, nearest=near, text=levels[near], dcs_on=dcs_on)
    rows.append(_row(case, "mode_dcs", "U8 MODE pin: clock duty cycle stabiliser state", round(ratio, 4), "of VDD", "GND, 1/3, 2/3 or VDD (LTC2292 pin 60 description, p12)", 12, "pass",
                     f"R91 {nfk['r91'] / 1e3:g} k and R92 {nfk['r92'] / 1e3:g} k divide the ADC 3V0 to {ratio:.3f} VDD, nearest 2/3 VDD: 2's complement, duty cycle stabiliser ON. "
                     "The sheet gives no threshold window around 2/3, so the divider's 0.013 offset is not judged", typ=round(ratio, 4), worst=round(ratio, 4), corner="nominal resistors"))
    per_ns = 1e9 / F_CLK_HZ
    t_lo = per_ns * U6_DUTY_MIN / 100.0
    t_stack = per_ns * (U6_DUTY_MIN - (50 - Y2_SYM_MIN)) / 100.0
    t_lim = ADC_T_DCS_ON_NS if dcs_on else ADC_T_DCS_OFF_NS
    rows.append(_row(case, "pulse_width", "ADC clock: shortest high or low time", round(t_lo, 2), "ns",
                     f">= {ADC_T_DCS_ON_NS:g} ns with the stabiliser on, {ADC_T_DCS_OFF_NS:g} ns with it off (LTC2292 p5, tL and tH)", 5, "pass" if t_lo >= t_lim else "fail",
                     f"{per_ns:g} ns period at U6's 45 to 55 % duty cycle (p3): {t_lo:.2f} ns, {t_lo - t_lim:+.2f} ns against the limit that applies "
                     f"({'on' if dcs_on else 'off'}). With the stabiliser off it would be {t_lo - ADC_T_DCS_OFF_NS:+.2f} ns (a fail): the 2/3 setting is what makes it pass. "
                     f"Adding Y2's own 45 % symmetry linearly (A-DUTY) gives {t_stack:.1f} ns, still inside the stabiliser's {ADC_T_DCS_ON_NS:g} ns",
                     typ=per_ns / 2, worst=round(t_lo, 2), corner="duty 45 %", margin=round(t_lo - t_lim, 2), limit_kind="min", bound_stacked_ns=round(t_stack, 2)))

    # ---- CLK-06 jitter
    j_y2 = y2_jitter()
    j_y2_5m = y2_jitter(1e3, 5e6)
    j_u6 = U6_JITTER_100_S
    j_clk = math.hypot(j_y2["s"], j_u6)
    out["jitter"] = dict(y2_s=j_y2["s"], y2_5mhz_s=j_y2_5m["s"], y2_rad=j_y2["rad"], u6_s=j_u6, clock_s=j_clk, adc_s=ADC_JITTER_S, total_s=math.hypot(j_clk, ADC_JITTER_S), snr={})
    case = "jitter@adc"
    rows.append(_row(case, "clock_jitter", "Y2 and U6 clock jitter at the ADC, 1 kHz to 20 MHz", round(j_clk * 1e15, 1), "fs rms",
                     f"no requirement; the clock is not the limit while the jitter-limited SNR stays above the ADC's {ADC_SNR_5MHZ_DB:g} dB (LTC2292 p3); aperture jitter {ADC_JITTER_S * 1e12:g} ps", 3,
                     "pass" if snr_jitter_db(3e6, math.hypot(j_clk, ADC_JITTER_S)) > ADC_SNR_5MHZ_DB else "fail",
                     f"Y2 {j_y2['s'] * 1e15:.0f} fs ({j_y2_5m['s'] * 1e15:.0f} fs within the chart's own 5 MHz; the rest is the held floor, A-JBAND), U6 {j_u6 * 1e15:.0f} fs, root sum "
                     f"{j_clk * 1e15:.0f} fs = {j_clk / ADC_JITTER_S * 100:.0f} % of the ADC's own", typ=round(j_clk * 1e15, 1), worst=round(j_clk * 1e15, 1), corner="typical sheet values, 25 C",
                     margin=round((ADC_JITTER_S - j_clk) * 1e15, 1)))
    for f_in, label in ((2e6, "2 MHz (REQ-02)"), (3e6, "3 MHz (stretch)")):
        s_clk = snr_jitter_db(f_in, j_clk)
        s_adc_j = snr_jitter_db(f_in, ADC_JITTER_S)
        s_tot_now = snr_sum_db(ADC_SNR_5MHZ_DB, s_clk)
        s_all_j = snr_jitter_db(f_in, math.hypot(j_clk, ADC_JITTER_S))
        deg = ADC_SNR_5MHZ_DB - s_tot_now
        out["jitter"]["snr"][f_in] = dict(clock_only=s_clk, adc_aperture_only=s_adc_j, with_clock=s_tot_now, jitter_limit_total=s_all_j, degradation_db=deg)
        rows.append(_row(case, f"snr_{int(f_in / 1e6)}mhz", f"Jitter-limited SNR at {label}", round(s_clk, 1), "dB",
                         f"the ADC's own SNR {ADC_SNR_5MHZ_DB:g} dB typ at 5 MHz (LTC2292 p3, A-ADCSNR); SNR_jitter = -20 log (2 pi f t_j) (p15)", 15,
                         "pass" if s_all_j > ADC_SNR_5MHZ_DB else "fail",
                         f"clock alone {s_clk:.1f} dB, the ADC's aperture jitter alone {s_adc_j:.1f} dB, all three {s_all_j:.1f} dB; the clock lowers the ADC's {ADC_SNR_5MHZ_DB:g} dB "
                         f"by {deg:.3f} dB to {s_tot_now:.2f} dB. The jitter limit is {s_all_j - ADC_SNR_5MHZ_DB:.0f} dB above the converter's SNR, so the converter's own noise sets it, not the clock",
                         typ=round(s_clk, 1), worst=round(s_clk, 1), corner="typical sheet values", margin=round(s_clk - ADC_SNR_5MHZ_DB, 1), degradation_db=round(deg, 3)))
    out["tr_driver"] = drv
    return out


if __name__ == "__main__":
    res = analyse()
    for r in res["rows"]:
        print(f"{r['status']:5s} {r['case']:12s} {r['id']:18s} {r['value']} {r['unit']}  {r['note'][:170]}")
